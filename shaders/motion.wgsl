// Motion shader: where what a mesh shows was in the frame before (soorat 2.6.0, Cyrius only: ADR 0002 #105).
//
// This text goes behind model.wgsl's, in one module with it (src/taa.cyr): the vertices are placed and bent by the same
// functions as for the colours, so that they have the same depths, and then a second time as they were.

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
@group(2) @binding(2) var<uniform> joints_before: JointUniforms;

struct MotionVertex {
    @invariant @builtin(position) clip_position: vec4<f32>,
    @location(0) before: vec4<f32>,
}

// bend's position, by the joints of the frame before.
fn bent_before(position: vec3<f32>, joints: vec4<u32>, weights: vec4<f32>) -> vec3<f32> {
    let count = min(u32(joints_before.joint_count.x), MAX_JOINTS);
    var m = mat4x4<f32>();
    var total = 0.0;
    for (var i = 0u; i < 4u; i++) {
        let w = weights[i];
        let j = joints[i];
        if w > 0.0 && j < count {
            m += joints_before.joints[j] * w;
            total += w;
        }
    }
    if total <= 0.0 {
        return position;
    }
    return (m * vec4<f32>(position, 1.0)).xyz / total;
}

fn was_at(position: vec3<f32>) -> vec4<f32> {
    return motion.view_proj * (model_before * vec4<f32>(position, 1.0));
}

@vertex
fn vs_motion(in: VertexInput) -> MotionVertex {
    let now = placed(in.position, in.normal, in.tex_coords, in.color);
    return MotionVertex(now.clip_position, was_at(in.position));
}

@vertex
fn vs_motion_skinned(in: SkinnedVertexInput) -> MotionVertex {
    let v = bend(in.position, in.normal, in.joints, in.weights);
    let now = placed(v.position, v.normal, in.tex_coords, in.color);
    return MotionVertex(now.clip_position, was_at(bent_before(in.position, in.joints, in.weights)));
}

// How far it has gone since, in pixels (to the right and down), how far away it was then, and a 1 that says so. What was
// behind the camera has come from further off than any picture is wide.
@fragment
fn fs_motion(in: MotionVertex) -> @location(0) vec4<f32> {
    if in.before.w <= 0.0 {
        return vec4<f32>(LARGEST_HALF, LARGEST_HALF, 0.0, 1.0);
    }
    let was = (in.before.xy / in.before.w * vec2<f32>(0.5, -0.5) + 0.5) * motion.size;
    let gone = clamp(in.clip_position.xy - motion.jitter - was, vec2<f32>(-LARGEST_HALF), vec2<f32>(LARGEST_HALF));
    return vec4<f32>(gone, away_before(in.before), 1.0);
}
