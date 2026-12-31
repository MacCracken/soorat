// Clears one tile of a shadow atlas and leaves the others (soorat 2.4.0, Cyrius only: ADR 0002 #99): one triangle over
// the whole viewport, at the far end. A pass by itself can only clear all of a target.

@vertex
fn vs_clear(@builtin(vertex_index) i: u32) -> @builtin(position) vec4<f32> {
    return vec4<f32>(f32(i & 1u) * 4.0 - 1.0, f32(i >> 1u) * 4.0 - 1.0, 1.0, 1.0);
}
