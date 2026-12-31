// Filters an environment for image-based lighting (soorat 2.3.0, Cyrius only: ADR 0002 #97): a picture of one face of
// a cube, each pixel what comes to a surface that looks its way.
//
// - kind 0: a mirror. The environment itself, by its own mip levels where it is finer.
// - kind 1: a rough surface, as pbr.wgsl and model.wgsl take it apart (Karis, "Real Shading in Unreal Engine 4", 2013):
//   seen straight on (the eye, the normal and the mirrored ray in one line), light from l counts D(h) · (n · l), with D
//   the GGX distribution of the roughness and h half way between l and n.
// - kind 2: a matt surface: light from l counts n · l.
//
// The sum goes over all texels of one mip level of the environment, by how much of the sky each covers: nothing is
// left to chance, and nothing is missed. It is divided by the sum of the weights, so an even sky stays as bright as it
// is.

struct Prefilter {
    face: u32,
    kind: u32,
    side: f32,                     // the picture's, in pixels
    level: f32,                    // of the environment
    source: u32,                   // that level's side, in texels
    alpha2: f32,                   // the roughness to the power of 4
    _pad0: f32,
    _pad1: f32,
}

@group(0) @binding(0) var<uniform> job: Prefilter;
@group(0) @binding(1) var t_environment: texture_cube<f32>;
@group(0) @binding(2) var s_even: sampler;          // between texels and levels
@group(0) @binding(3) var s_texel: sampler;         // one texel of one level

@vertex
fn vs_main(@builtin(vertex_index) vertex: u32) -> @builtin(position) vec4<f32> {
    return vec4<f32>(f32(vertex / 2u) * 4.0 - 1.0, f32(vertex % 2u) * 4.0 - 1.0, 0.0, 1.0);
}

// The place (u to the right, v down, −1 to 1) of the cube's face `face` (+X, −X, +Y, −Y, +Z, −Z), on a cube around 0.
fn on_cube(face: u32, u: f32, v: f32) -> vec3<f32> {
    switch face {
        case 0u: { return vec3<f32>(1.0, -v, -u); }
        case 1u: { return vec3<f32>(-1.0, -v, u); }
        case 2u: { return vec3<f32>(u, 1.0, v); }
        case 3u: { return vec3<f32>(u, -1.0, -v); }
        case 4u: { return vec3<f32>(u, -v, 1.0); }
        default: { return vec3<f32>(-u, -v, -1.0); }
    }
}

@fragment
fn fs_prefilter(@builtin(position) position: vec4<f32>) -> @location(0) vec4<f32> {
    let n = normalize(on_cube(job.face, position.x / job.side * 2.0 - 1.0, position.y / job.side * 2.0 - 1.0));
    if job.kind == 0u {
        return vec4<f32>(textureSampleLevel(t_environment, s_even, n, job.level).rgb, 1.0);
    }
    let texel = 2.0 / f32(job.source);
    // Summed row by row, then face by face: adding a hundred thousand small numbers to a large one would lose them.
    var light = vec4<f32>(0.0);
    for (var face = 0u; face < 6u; face++) {
        var of_face = vec4<f32>(0.0);
        for (var y = 0u; y < job.source; y++) {
            var of_row = vec4<f32>(0.0);
            for (var x = 0u; x < job.source; x++) {
                let place = on_cube(face, (f32(x) + 0.5) * texel - 1.0, (f32(y) + 0.5) * texel - 1.0);
                let nearer = inverseSqrt(dot(place, place));
                let l = place * nearer;
                let away = n - l;
                let less = 0.5 * dot(away, away);               // 1 − n · l, without the loss of subtracting them
                if less < 1.0 {
                    var weight = (1.0 - less) * nearer * nearer * nearer;
                    if job.kind == 1u {
                        let spread = 0.5 * less + job.alpha2 * (1.0 - 0.5 * less);
                        weight /= spread * spread;
                    }
                    let texel_light = textureSampleLevel(t_environment, s_texel, place, job.level).rgb;
                    of_row += vec4<f32>(texel_light, 1.0) * weight;
                }
            }
            of_face += of_row;
        }
        light += of_face;
    }
    return vec4<f32>(light.rgb / light.a, 1.0);
}
