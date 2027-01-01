// Sky shader: an environment map behind everything (soorat 2.6.0, Cyrius only: ADR 0002 #104).
//
// - vs_sky: one triangle over the whole picture, as far away as there is, and for each corner the way that a ray of the
//   camera takes there. That way is linear in the place in the picture, so what lies between the corners is exact.
// - fs_sky: the environment that way, as model.wgsl's mirrors see it.

// The largest finite number of a 16-bit float.
const LARGEST_HALF: f32 = 65504.0;

struct SkyUniforms {
    view_proj: mat4x4<f32>,
    light: vec3<f32>,              // what the environment is multiplied by
    level: f32,                    // its mip level: 0 sharp
}

@group(0) @binding(0) var<uniform> sky: SkyUniforms;
@group(0) @binding(1) var t_sky: texture_cube<f32>;
@group(0) @binding(2) var s_sky: sampler;

struct SkyVertex {
    @builtin(position) clip_position: vec4<f32>,
    @location(0) ray: vec3<f32>,
}

// With r0, r1 and r3 the first three numbers of the matrix' rows, what is seen at (x, y) lies along a d with
// (r0 − x · r3) · d = 0 and (r1 − y · r3) · d = 0: along their cross product, which is the one below. Of its two ends the
// right one is where w grows, or where the depth does, for a camera without perspective.
@vertex
fn vs_sky(@builtin(vertex_index) vertex: u32) -> SkyVertex {
    let x = f32(vertex / 2u) * 4.0 - 1.0;
    let y = f32(vertex % 2u) * 4.0 - 1.0;
    let by_row = transpose(sky.view_proj);
    let middle = cross(by_row[0].xyz, by_row[1].xyz);
    let ray = middle - x * cross(by_row[3].xyz, by_row[1].xyz) + y * cross(by_row[3].xyz, by_row[0].xyz);
    let away = select(by_row[2].xyz, by_row[3].xyz, any(by_row[3].xyz != vec3<f32>(0.0)));
    var out: SkyVertex;
    out.clip_position = vec4<f32>(x, y, 1.0, 1.0);
    out.ray = select(ray, -ray, dot(away, middle) < 0.0);
    return out;
}

@fragment
fn fs_sky(in: SkyVertex) -> @location(0) vec4<f32> {
    let seen = textureSampleLevel(t_sky, s_sky, in.ray, sky.level).rgb * sky.light;
    return vec4<f32>(min(seen, vec3<f32>(LARGEST_HALF)), 1.0);
}
