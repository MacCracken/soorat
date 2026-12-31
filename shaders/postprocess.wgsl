// Full-screen post-processing shader.
// Tone mapping (Reinhard/ACES) + bloom composite, then colour grading (soorat 2.2.0; ADR 0002 #91). With the grading
// neutral, which it is until it is set, the shader is Rust 1.2.0's.

struct PostProcessUniforms {
    // x = exposure, y = bloom_threshold, z = bloom_intensity, w = tone_map_mode (0=Reinhard, 1=ACES)
    params: vec4<f32>,
}

// How the finished picture is changed. The pipeline fills it: hue_shift in sixths of a turn, from 0 to 6; changes 1
// when any of it does something; encodes 1 when the target turns linear light into sRGB as it stores.
struct ColorGrading {
    brightness: f32,
    contrast: f32,
    saturation: f32,
    vibrance: f32,
    hue_shift: f32,
    vignette: f32,
    changes: u32,
    encodes: u32,
}

@group(0) @binding(0) var t_input: texture_2d<f32>;
@group(0) @binding(1) var s_input: sampler;
@group(0) @binding(2) var<uniform> uniforms: PostProcessUniforms;
@group(0) @binding(3) var<uniform> grading: ColorGrading;

// Bloom texture (optional — if not bound, bloom_intensity should be 0)
@group(1) @binding(0) var t_bloom: texture_2d<f32>;
@group(1) @binding(1) var s_bloom: sampler;

struct VertexOutput {
    @builtin(position) position: vec4<f32>,
    @location(0) tex_coords: vec2<f32>,
}

@vertex
fn vs_main(@builtin(vertex_index) vertex_index: u32) -> VertexOutput {
    var out: VertexOutput;
    let x = f32(i32(vertex_index) / 2) * 4.0 - 1.0;
    let y = f32(i32(vertex_index) % 2) * 4.0 - 1.0;
    out.position = vec4<f32>(x, y, 0.0, 1.0);
    out.tex_coords = vec2<f32>((x + 1.0) / 2.0, (1.0 - y) / 2.0);
    return out;
}

fn aces_filmic(x: vec3<f32>) -> vec3<f32> {
    let a = 2.51;
    let b = 0.03;
    let c = 2.43;
    let d = 0.59;
    let e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), vec3<f32>(0.0), vec3<f32>(1.0));
}

fn srgb_encode(x: vec3<f32>) -> vec3<f32> {
    let low = x * 12.92;
    let high = 1.055 * pow(max(x, vec3<f32>(0.0031308)), vec3<f32>(1.0 / 2.4)) - 0.055;
    return select(high, low, x <= vec3<f32>(0.0031308));
}

fn srgb_decode(x: vec3<f32>) -> vec3<f32> {
    let low = x / 12.92;
    let high = pow((max(x, vec3<f32>(0.04045)) + 0.055) / 1.055, vec3<f32>(2.4));
    return select(high, low, x <= vec3<f32>(0.04045));
}

fn unit(x: vec3<f32>) -> vec3<f32> {
    return clamp(x, vec3<f32>(0.0), vec3<f32>(1.0));
}

// The colour c turned by `sixths` sixths of the colour wheel, its largest and its smallest channel kept: a turn of the
// hue in HSL, which leaves lightness and saturation, and those are of the largest and the smallest alone.
fn turned(c: vec3<f32>, sixths: f32) -> vec3<f32> {
    let largest = max(max(c.r, c.g), c.b);
    let range = largest - min(min(c.r, c.g), c.b);
    if range <= 0.0 {
        return c;
    }
    var h = (c.r - c.g) / range + 4.0;
    if largest == c.r {
        h = (c.g - c.b) / range;
    } else if largest == c.g {
        h = (c.b - c.r) / range + 2.0;
    }
    let k = vec3<f32>(5.0, 3.0, 1.0) + h + sixths;
    let w = k - 6.0 * floor(k / 6.0);
    return vec3<f32>(largest) - range * unit(min(w, 4.0 - w));
}

// The picture's own colour `shown`, at tex_coords, changed as `grading` says. All of it is done on the colours as a
// screen gets them (encoded, 0 to 1), one step after the other, each cut off to 0 to 1.
fn graded(shown: vec3<f32>, tex_coords: vec2<f32>) -> vec3<f32> {
    if grading.changes == 0u {
        return shown;
    }
    let grey = vec3<f32>(0.299, 0.587, 0.114);
    var c = unit(shown);
    if grading.encodes == 1u {
        c = srgb_encode(c);
    }
    c = unit(c + grading.brightness);
    let middle = 128.0 / 255.0;
    c = unit((c - middle) * grading.contrast + middle);
    var y = dot(c, grey);
    c = unit(y + grading.saturation * (c - y));
    // Vibrance: more for a pale colour than for a strong one.
    y = dot(c, grey);
    let largest = max(max(c.r, c.g), c.b);
    let strong = (largest - min(min(c.r, c.g), c.b)) / max(largest, 1e-6);
    c = unit(y + (1.0 + grading.vibrance * (1.0 - strong)) * (c - y));
    if grading.hue_shift != 0.0 {
        c = turned(c, grading.hue_shift);
    }
    // Vignette: by the distance from the middle, 1 in the corners. The input has the picture's proportions.
    let size = vec2<f32>(textureDimensions(t_input));
    let off = (tex_coords - 0.5) * size;
    c = unit(c * (1.0 - grading.vignette * (4.0 * dot(off, off) / dot(size, size))));
    if grading.encodes == 1u {
        c = srgb_decode(c);
    }
    return c;
}

@fragment
fn fs_main(in: VertexOutput) -> @location(0) vec4<f32> {
    var color = textureSample(t_input, s_input, in.tex_coords).rgb;

    // Add bloom
    let bloom_intensity = uniforms.params.z;
    if bloom_intensity > 0.0 {
        let bloom = textureSample(t_bloom, s_bloom, in.tex_coords).rgb;
        color += bloom * bloom_intensity;
    }

    let exposure = uniforms.params.x;
    let tone_map_mode = u32(uniforms.params.w);

    // Apply exposure
    color = color * exposure;

    // Tone mapping
    if tone_map_mode == 1u {
        color = aces_filmic(color);
    } else {
        color = color / (color + vec3<f32>(1.0));
    }

    return vec4<f32>(graded(color, in.tex_coords), 1.0);
}

// Simple pass-through for when bloom group isn't bound
@fragment
fn fs_no_bloom(in: VertexOutput) -> @location(0) vec4<f32> {
    var color = textureSample(t_input, s_input, in.tex_coords).rgb;

    let exposure = uniforms.params.x;
    let tone_map_mode = u32(uniforms.params.w);

    color = color * exposure;

    if tone_map_mode == 1u {
        color = aces_filmic(color);
    } else {
        color = color / (color + vec3<f32>(1.0));
    }

    return vec4<f32>(graded(color, in.tex_coords), 1.0);
}
