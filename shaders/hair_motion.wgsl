// Hair's motion shader: where each hair was in the frame before (soorat 2.6.0, Cyrius only: ADR 0002 #105).
//
// This text goes behind hair.wgsl's, in one module with it (src/taa.cyr): the ribbons are those of the colours, with the
// same depths. What moves is the hair itself, the line within its ribbon.

struct Motion {
    view_proj: mat4x4<f32>,        // what the camera saw in the frame before, its picture not moved
    jitter: vec2<f32>,             // by how much this frame's picture is moved, in pixels
    size: vec2<f32>,               // the picture's, in pixels
    even: f32,                     // 1: a camera without perspective, whose depths are distances
    _pad0: f32,
    _pad1: f32,
    _pad2: f32,
}

// How far away a place of clip space is, as taa.wgsl has it.
fn away_before(place: vec4<f32>) -> f32 {
    return clamp(select(place.w, 1.0 + 1024.0 * place.z / place.w, motion.even == 1.0), 0.0, LARGEST_HALF);
}

// In place of the shadow map and the image-based light, which have no part in this.
@group(2) @binding(0) var<uniform> motion: Motion;
@group(2) @binding(1) var<uniform> model_before: mat4x4<f32>;
@group(3) @binding(0) var<storage, read> rows_before: array<vec4<f32>>;

struct HairMotionVertex {
    @invariant @builtin(position) clip_position: vec4<f32>,
    @location(0) now: vec4<f32>,
    @location(1) before: vec4<f32>,
}

@vertex
fn vs_hair_motion(@builtin(vertex_index) vertex: u32, @builtin(instance_index) hair: u32) -> HairMotionVertex {
    let r = ribbon(vertex, hair, camera.view_proj, camera.model, camera.picture);
    var out: HairMotionVertex;
    out.clip_position = r.clip_position;
    out.now = vec4<f32>(0.0, 0.0, 0.0, 1.0);
    out.before = out.now;
    let i = vertex / 4u + u32(vertex % 4u >= 2u);
    if hair < look.hairs && i < look.points {
        let at = hair * look.points + i;
        out.now = camera.view_proj * (camera.model * vec4<f32>(hair_rows[at].xyz, 1.0));
        out.before = motion.view_proj * (model_before * vec4<f32>(rows_before[at].xyz, 1.0));
    }
    return out;
}

// As motion.wgsl's fs_motion.
@fragment
fn fs_hair_motion(in: HairMotionVertex) -> @location(0) vec4<f32> {
    if in.before.w <= 0.0 || in.now.w <= 0.0 {
        return vec4<f32>(LARGEST_HALF, LARGEST_HALF, 0.0, 1.0);
    }
    let was = in.before.xy / in.before.w;
    let is_now = in.now.xy / in.now.w;
    let gone = (is_now - was) * vec2<f32>(0.5, -0.5) * motion.size - motion.jitter;
    return vec4<f32>(clamp(gone, vec2<f32>(-LARGEST_HALF), vec2<f32>(LARGEST_HALF)), away_before(in.before), 1.0);
}
