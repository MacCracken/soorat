// Ground shader: up to four materials that go over into each other, mixed by a picture that lies across the whole
// ground, one channel for each (soorat 2.6.0, Cyrius only: ADR 0002 #108).
//
// This text goes behind model.wgsl's, in one module with it (src/ground.cyr), for its vertices, lights, shadows and the
// light from all sides. Each kind of picture (colours, normals, roughness, heights) is one texture of several layers, a
// material each: four of them in place of sixteen, which no card has to offer beside the shadow maps.

struct GroundLayer {
    color: vec3<f32>,              // what the picture's colour is multiplied by, or the colour where there is none
    metres: f32,                   // after how many the pictures repeat
    roughness: f32,
    metallic: f32,
    normal_scale: f32,
    occlusion_strength: f32,
}

struct GroundUniforms {
    layers: array<GroundLayer, 4>,
    size: vec2<f32>,               // the whole ground's, in metres: what the texture coordinates 0 to 1 go over
    height_depth: f32,             // over what difference in height two materials go over into each other; 0: heights off
    normal_parts: u32,             // NORMAL_XY: the normal pictures have x and y alone
    colors: u32,                   // which materials have a picture of each kind, a bit each
    normals: u32,
    roughs: u32,
    heights: u32,
}

@group(1) @binding(0) var<uniform> ground: GroundUniforms;
@group(1) @binding(1) var t_weights: texture_2d<f32>;
@group(1) @binding(2) var s_weights: sampler;
@group(1) @binding(3) var t_ground_color: texture_2d_array<f32>;
@group(1) @binding(4) var t_ground_normal: texture_2d_array<f32>;
@group(1) @binding(5) var t_ground_rough: texture_2d_array<f32>;
@group(1) @binding(6) var t_ground_height: texture_2d_array<f32>;
@group(1) @binding(7) var s_layers: sampler;

fn has(which: u32, i: u32) -> bool {
    return ((which >> i) & 1u) == 1u;
}

// How much of each material there is at the texture coordinates uv (whose change to the next pixels dux and duy are), 1
// in all: by the weights alone, or with the heights. There each material stands as high as its weight and its height
// together, and only what comes within height_depth of the highest is seen: so sand fills the gaps between stones first,
// and the stones don't shine through it. What has no weight has no part either.
fn shares(uv: vec2<f32>, dux: vec2<f32>, duy: vec2<f32>) -> vec4<f32> {
    var w = textureSampleGrad(t_weights, s_weights, uv, dux, duy);
    let all = w.x + w.y + w.z + w.w;
    if all <= 0.0 {
        return vec4<f32>(1.0, 0.0, 0.0, 0.0);
    }
    w /= all;
    if ground.height_depth <= 0.0 || ground.heights == 0u {
        return w;
    }
    var stands = w + 0.5;
    for (var i = 0u; i < 4u; i++) {
        if has(ground.heights, i) && w[i] > 0.0 {
            let times = ground.size / ground.layers[i].metres;
            stands[i] = w[i]
                + textureSampleGrad(t_ground_height, s_layers, uv * times, i32(i), dux * times, duy * times).r;
        }
    }
    stands = select(vec4<f32>(-1.0), stands, w > vec4<f32>(0.0));
    let highest = max(max(stands.x, stands.y), max(stands.z, stands.w));
    w *= max(stands - highest + ground.height_depth, vec4<f32>(0.0));
    return w / (w.x + w.y + w.z + w.w);
}

@fragment
fn fs_ground(in: VertexOutput) -> @location(0) vec4<f32> {
    let dpx = dpdx(in.world_position);
    let dpy = dpdy(in.world_position);
    let dux = dpdx(in.tex_coords);
    let duy = dpdy(in.tex_coords);
    let plane = cross(dpx, dpy);

    let share = shares(in.tex_coords, dux, duy);
    var albedo = vec3<f32>(0.0);
    var arrow = vec3<f32>(0.0);
    var rough = 0.0;
    var metallic = 0.0;
    var open = 0.0;
    for (var i = 0u; i < 4u; i++) {
        let w = share[i];
        if w <= 0.0 {
            continue;
        }
        let layer = ground.layers[i];
        let times = ground.size / layer.metres;
        let uv = in.tex_coords * times;
        let ux = dux * times;
        let uy = duy * times;
        var color = layer.color;
        if has(ground.colors, i) {
            color *= textureSampleGrad(t_ground_color, s_layers, uv, i32(i), ux, uy).rgb;
        }
        var bump = vec3<f32>(0.0, 0.0, 1.0);
        if has(ground.normals, i) {
            bump = textureSampleGrad(t_ground_normal, s_layers, uv, i32(i), ux, uy).xyz * 2.0 - 1.0;
            if ground.normal_parts == NORMAL_XY {
                bump.z = sqrt(max(1.0 - dot(bump.xy, bump.xy), 0.0));
            }
            bump = vec3<f32>(bump.xy * layer.normal_scale, bump.z);
        }
        var parts = vec3<f32>(1.0);
        if has(ground.roughs, i) {
            parts = textureSampleGrad(t_ground_rough, s_layers, uv, i32(i), ux, uy).rgb;
        }
        albedo += w * color;
        arrow += w * bump;
        open += w * (1.0 + layer.occlusion_strength * (parts.r - 1.0));
        rough += w * layer.roughness * parts.g;
        metallic += w * layer.metallic * parts.b;
    }
    albedo *= in.color.rgb;
    let roughness = max(rough, 0.04);

    let n = leaning(normalize(in.world_normal), arrow, dpx, dpy, dux, duy);
    let v = normalize(camera.camera_pos.xyz - in.world_position);
    let n_dot_v = max(dot(n, v), 0.001);
    let surface = Surface(n, v, n_dot_v, mix(vec3<f32>(0.04), albedo, metallic), albedo, metallic, roughness);

    let irradiance = textureSampleLevel(t_irradiance, s_irradiance, n, 0.0).rgb;
    let prefiltered = textureSampleLevel(t_prefiltered, s_prefiltered, reflect(-v, n), roughness * 4.0).rgb;
    let brdf = textureSampleLevel(t_brdf_lut, s_brdf_lut, vec2<f32>(n_dot_v, roughness), 0.0).rg;
    let sky = sky_light(surface, irradiance, prefiltered, brdf, open * open_at(in.clip_position));
    let place = Place(in.world_position, in.shadow_coords, 1.0 / in.clip_position.w, in.world_normal, plane);
    return vec4<f32>(min(sky + lamp_light(place, surface), vec3<f32>(LARGEST_HALF)), 1.0);
}
