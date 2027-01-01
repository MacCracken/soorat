// Model shader: a glTF 2.0 model's surfaces and bones (soorat 2.1.2, Cyrius only: ADR 0002 #90).
//
// - vs_main, vs_skinned: a mesh in its place, or one bent by its joints first.
// - fs_main: pbr.wgsl's lights, shadow map and image-based lighting, with a material's five pictures (base colour,
//   metalness and roughness, normal, occlusion, emission), its alpha mode, and surfaces seen from behind.
// - vs_shadow, vs_shadow_skinned: the same meshes for the shadow map; fs_shadow leaves out what a picture cuts out.
// - fs_solid, fs_cut: the same meshes' depths alone, to come before fs_main (2.4.0; #101).
// - fs_normal: the same meshes' normals as the camera sees them, for ssao.wgsl (2.3.0; #96).
//
// The light functions are pbr.wgsl's. The GGX denominator is never 0 (roughness is at least 0.04), so nothing is added
// to it.

const PI: f32 = 3.14159265358979323846;
const MAX_LIGHTS: u32 = 8u;
const MAX_SHADOW_TILES: u32 = 128u;
const MAX_JOINTS: u32 = 128u;

const LIGHT_DIRECTIONAL: f32 = 0.0;
const LIGHT_POINT: f32 = 1.0;
const LIGHT_SPOT: f32 = 2.0;

// The largest finite number of a 16-bit float.
const LARGEST_HALF: f32 = 65504.0;

const ALPHA_OPAQUE: u32 = 0u;
const ALPHA_MASK: u32 = 1u;

// MaterialUniforms.normal_parts for a picture of BC5's two channels.
const NORMAL_XY: u32 = 2u;

// ── Uniforms ────────────────────────────────────────────────────────────────

struct CameraUniforms {
    view_proj: mat4x4<f32>,
    model: mat4x4<f32>,
    camera_pos: vec4<f32>,
    normal_matrix_0: vec4<f32>,
    normal_matrix_1: vec4<f32>,
    normal_matrix_2: vec4<f32>,
}

struct GpuLight {
    position_type: vec4<f32>,
    direction_range: vec4<f32>,
    color_intensity: vec4<f32>,
    spot_params: vec4<f32>,        // z: its first tile of the shadow atlas and one; 0: none
}

struct LightArrayUniforms {
    ambient: vec4<f32>,
    light_count: vec4<f32>,
    lights: array<GpuLight, 8>,
}

struct ShadowUniforms {
    light_view_proj: mat4x4<f32>,
    shadow_map_size: vec4<f32>,
}

struct CascadeUniforms {
    splits: vec4<f32>,             // how far each cascade reaches, as a depth in the view; below 0: there is none
    matrices: array<mat4x4<f32>, 4>,
}

struct ShadowTile {
    view_proj: mat4x4<f32>,        // what its light sees
    place: vec4<f32>,              // where it is in the atlas: its corner, its width and its height (0 to 1)
}

// The clouds, as clouds.wgsl has them (2.6.0; ADR 0002 #109).
struct CloudUniforms {
    origin: vec2<f32>,             // where the cover map's first cell is, x and z, in metres
    spacing: vec2<f32>,            // from one cell to the next
    drift: vec2<f32>,              // how far the wind has moved the clouds
    base: f32,
    top: f32,
    to_sun: vec3<f32>,             // of length 1, y up
    extinction: f32,               // how much light a metre of cloud takes, in 1/m; 0: there are no clouds
    sun: vec3<f32>,                // the sun's light
    reaches: f32,                  // how far away clouds are drawn, in metres
    sky: vec3<f32>,                // the light from all sides
    metres: f32,                   // after how many the noise repeats
    shape: u32,                    // CLOUD_*
    steps: u32,
    light_steps: u32,
    noise: u32,                    // 1: there is one
}

const CLOUD_SHEET: u32 = 0u;
const CLOUD_DOME: u32 = 1u;
const CLOUD_ROLLS: u32 = 2u;
const CLOUD_WISP: u32 = 3u;

struct JointUniforms {
    joint_count: vec4<f32>,
    joints: array<mat4x4<f32>, 128>,
}

struct CasterUniforms {
    light_view_proj: mat4x4<f32>,
    model: mat4x4<f32>,
}

struct MaterialUniforms {
    base_color_factor: vec4<f32>,
    emissive_factor: vec3<f32>,
    alpha_cutoff: f32,
    metallic: f32,
    roughness: f32,
    normal_scale: f32,
    occlusion_strength: f32,
    alpha_mode: u32,
    normal_parts: u32,             // NORMAL_XY: the normal picture has x and y alone (the pipeline says so)
    _pad0: f32,
    _pad1: f32,
}

@group(0) @binding(0) var<uniform> camera: CameraUniforms;
@group(0) @binding(1) var<uniform> light_array: LightArrayUniforms;
@group(0) @binding(2) var<uniform> shadow_uniforms: ShadowUniforms;
@group(0) @binding(3) var<uniform> joint_palette: JointUniforms;
@group(0) @binding(4) var<uniform> cascades: CascadeUniforms;
@group(0) @binding(5) var t_cascade_0: texture_depth_2d;
@group(0) @binding(6) var t_cascade_1: texture_depth_2d;
@group(0) @binding(7) var t_cascade_2: texture_depth_2d;
@group(0) @binding(8) var t_cascade_3: texture_depth_2d;
@group(0) @binding(9) var<uniform> shadow_tiles: array<ShadowTile, 128>;
@group(0) @binding(10) var t_shadow_atlas: texture_depth_2d;
@group(0) @binding(11) var t_open: texture_2d<f32>;    // how much of the light from all sides gets to a pixel (2.6.0)
@group(0) @binding(12) var<uniform> clouds: CloudUniforms;
@group(0) @binding(13) var t_cloud_cover: texture_2d<f32>;
@group(0) @binding(14) var s_cloud_cover: sampler;

// The shadow map's own group 0: what throws the shadow, and the same joints.
@group(0) @binding(0) var<uniform> caster: CasterUniforms;

@group(1) @binding(0) var<uniform> material: MaterialUniforms;
@group(1) @binding(1) var t_base_color: texture_2d<f32>;
@group(1) @binding(2) var s_base_color: sampler;
@group(1) @binding(3) var t_metallic_roughness: texture_2d<f32>;
@group(1) @binding(4) var s_metallic_roughness: sampler;
@group(1) @binding(5) var t_normal: texture_2d<f32>;
@group(1) @binding(6) var s_normal: sampler;
@group(1) @binding(7) var t_occlusion: texture_2d<f32>;
@group(1) @binding(8) var s_occlusion: sampler;
@group(1) @binding(9) var t_emissive: texture_2d<f32>;
@group(1) @binding(10) var s_emissive: sampler;

@group(2) @binding(0) var t_shadow_map: texture_depth_2d;
@group(2) @binding(1) var s_shadow_map: sampler_comparison;

@group(3) @binding(0) var t_irradiance: texture_cube<f32>;
@group(3) @binding(1) var s_irradiance: sampler;
@group(3) @binding(2) var t_prefiltered: texture_cube<f32>;
@group(3) @binding(3) var s_prefiltered: sampler;
@group(3) @binding(4) var t_brdf_lut: texture_2d<f32>;
@group(3) @binding(5) var s_brdf_lut: sampler;

// ── Vertices ────────────────────────────────────────────────────────────────

struct VertexInput {
    @location(0) position: vec3<f32>,
    @location(1) normal: vec3<f32>,
    @location(2) tex_coords: vec2<f32>,
    @location(3) color: vec4<f32>,
}

// The tangent (location 4) isn't read: the fragment stage works its own out, so both kinds of mesh look alike.
struct SkinnedVertexInput {
    @location(0) position: vec3<f32>,
    @location(1) normal: vec3<f32>,
    @location(2) tex_coords: vec2<f32>,
    @location(3) color: vec4<f32>,
    @location(5) joints: vec4<u32>,
    @location(6) weights: vec4<f32>,
}

struct VertexOutput {
    @invariant @builtin(position) clip_position: vec4<f32>,    // the same in every pipeline: see fs_solid
    @location(0) world_position: vec3<f32>,
    @location(1) world_normal: vec3<f32>,
    @location(2) tex_coords: vec2<f32>,
    @location(3) color: vec4<f32>,
    @location(4) shadow_coords: vec4<f32>,
}

struct Bent {
    position: vec3<f32>,
    normal: vec3<f32>,
}

// A vertex bent by its joints: the weighted mean of their matrices moves the position, and its inverse transpose the
// normal (as cofactors, the determinant's sign put back, so that it needs no division). A joint past the palette has no
// part in it; a vertex with no part of any joint stays where it is.
fn bend(position: vec3<f32>, normal: vec3<f32>, joints: vec4<u32>, weights: vec4<f32>) -> Bent {
    let count = min(u32(joint_palette.joint_count.x), MAX_JOINTS);
    var m = mat4x4<f32>();
    var total = 0.0;
    for (var i = 0u; i < 4u; i++) {
        let w = weights[i];
        let j = joints[i];
        if w > 0.0 && j < count {
            m += joint_palette.joints[j] * w;
            total += w;
        }
    }
    if total <= 0.0 {
        return Bent(position, normal);
    }
    let a = m[0].xyz;
    let b = m[1].xyz;
    let c = m[2].xyz;
    let bc = cross(b, c);
    var n = bc * normal.x + cross(c, a) * normal.y + cross(a, b) * normal.z;
    if dot(a, bc) < 0.0 {
        n = -n;
    }
    if dot(n, n) == 0.0 {
        n = normal;
    }
    return Bent((m * vec4<f32>(position, 1.0)).xyz / total, normalize(n));
}

fn placed(position: vec3<f32>, normal: vec3<f32>, tex_coords: vec2<f32>, color: vec4<f32>) -> VertexOutput {
    var out: VertexOutput;
    let world_pos = camera.model * vec4<f32>(position, 1.0);
    out.clip_position = camera.view_proj * world_pos;
    out.world_position = world_pos.xyz;
    out.world_normal = normalize(vec3<f32>(
        dot(camera.normal_matrix_0.xyz, normal),
        dot(camera.normal_matrix_1.xyz, normal),
        dot(camera.normal_matrix_2.xyz, normal),
    ));
    out.tex_coords = tex_coords;
    out.color = color;
    out.shadow_coords = shadow_uniforms.light_view_proj * world_pos;
    return out;
}

@vertex
fn vs_main(in: VertexInput) -> VertexOutput {
    return placed(in.position, in.normal, in.tex_coords, in.color);
}

@vertex
fn vs_skinned(in: SkinnedVertexInput) -> VertexOutput {
    let v = bend(in.position, in.normal, in.joints, in.weights);
    return placed(v.position, v.normal, in.tex_coords, in.color);
}

// ── PBR functions ───────────────────────────────────────────────────────────

fn fresnel_schlick(f0: vec3<f32>, cos_theta: f32) -> vec3<f32> {
    let ct = clamp(cos_theta, 0.0, 1.0);
    return f0 + (vec3<f32>(1.0) - f0) * pow(1.0 - ct, 5.0);
}

fn fresnel_schlick_roughness(f0: vec3<f32>, cos_theta: f32, roughness: f32) -> vec3<f32> {
    let ct = clamp(cos_theta, 0.0, 1.0);
    let max_reflect = max(vec3<f32>(1.0 - roughness), f0);
    return f0 + (max_reflect - f0) * pow(1.0 - ct, 5.0);
}

fn distribution_ggx(n_dot_h: f32, roughness: f32) -> f32 {
    let a = roughness * roughness;
    let a2 = a * a;
    let ndh = clamp(n_dot_h, 0.0, 1.0);
    let denom = ndh * ndh * (a2 - 1.0) + 1.0;
    return a2 / (PI * denom * denom);
}

fn geometry_schlick_ggx(n_dot_v: f32, roughness: f32) -> f32 {
    let r = roughness + 1.0;
    let k = (r * r) / 8.0;
    let ndv = clamp(n_dot_v, 0.0, 1.0);
    return ndv / (ndv * (1.0 - k) + k + 1e-7);
}

fn geometry_smith(n_dot_v: f32, n_dot_l: f32, roughness: f32) -> f32 {
    return geometry_schlick_ggx(n_dot_v, roughness) * geometry_schlick_ggx(n_dot_l, roughness);
}

// ── Shadow sampling (PCF 3x3) ───────────────────────────────────────────────

// How a surface slants where a light sees it, for what its shadow map is compared with a texel to the side of a place:
// there the surface lies deeper or nearer, and has to be taken so, or one that slants would shade itself.
//
// `slope` is how much deeper it lies a whole map's width to the right and height down, by its vertices' `normal`. That
// is right wherever these are its plane's. On the flat pieces of something round they aren't: so every depth is taken
// nearer, by `less`, as far as the slope of the `plane` through this pixel and the next ones differs from the first.
// That one is rough where a pixel is small beside how far away the origin or the triangle's corners are, so no more
// than 2 metres down for each across are believed. `less` also has what a depth may be off that comes from a place in
// the world, in f32.
struct Slant {
    slope: vec2<f32>,
    less: f32,
}

fn slant(
    view_proj: mat4x4<f32>,
    light_clip: vec4<f32>,
    world_pos: vec3<f32>,
    normal: vec3<f32>,
    plane: vec3<f32>,
    texel_size: vec2<f32>,
) -> Slant {
    let ndc = light_clip.xyz / light_clip.w;
    let by_row = transpose(view_proj);
    // How the light's picture changes with the place in the world, times w: to the right, down, and deeper. The last is
    // the first two times a plane's slope, and something along its normal.
    let right = 0.5 * (by_row[0].xyz - ndc.x * by_row[3].xyz);
    let down = -0.5 * (by_row[1].xyz - ndc.y * by_row[3].xyz);
    let deeper = by_row[2].xyz - ndc.z * by_row[3].xyz;
    let across = cross(right, down);
    let to_right = cross(deeper, down);
    let to_down = cross(right, deeper);
    // A plane that is seen from its edge has no slope. It is dark there, too.
    let edge_1 = dot(across, normal);
    let edge_2 = dot(across, plane);
    let first = vec2<f32>(dot(to_right, normal), dot(to_down, normal)) / select(edge_1, 1e20, edge_1 == 0.0);
    let second = vec2<f32>(dot(to_right, plane), dot(to_down, plane)) / select(edge_2, 1e20, edge_2 == 0.0);
    let size = length(deeper);
    let steep = 2.0 * size * inverseSqrt(max(min(dot(right, right), dot(down, down)), 1e-20));
    let differs = min(abs(second - first), vec2<f32>(steep));
    // Two steps of an f32 for each number that z is made of. (What w is made of is off the same way, in perspective.)
    let far = abs(world_pos.x) + abs(world_pos.y) + abs(world_pos.z);
    let rounding = 4.8e-7 * (1.74 * far * size / light_clip.w + 1.0);
    return Slant(clamp(first, vec2<f32>(-1e4), vec2<f32>(1e4)), dot(differs, texel_size) + rounding);
}

fn sample_shadow(light_clip: vec4<f32>, world_pos: vec3<f32>, normal: vec3<f32>, plane: vec3<f32>) -> f32 {
    if light_clip.w <= 0.0 {
        return 1.0;
    }
    let ndc = light_clip.xyz / light_clip.w;
    let coords = vec3<f32>(ndc.x * 0.5 + 0.5, -ndc.y * 0.5 + 0.5, ndc.z);
    if coords.x < 0.0 || coords.x > 1.0 || coords.y < 0.0 || coords.y > 1.0 || coords.z > 1.0 || coords.z < 0.0 {
        return 1.0;
    }
    let shadow_size = max(shadow_uniforms.shadow_map_size.x, 512.0);
    let texel_size = 1.0 / shadow_size;
    let lies = slant(shadow_uniforms.light_view_proj, light_clip, world_pos, normal, plane, vec2<f32>(texel_size));
    let depth = coords.z - lies.less;
    var shadow = 0.0;
    for (var x: i32 = -1; x <= 1; x++) {
        for (var y: i32 = -1; y <= 1; y++) {
            let offset = vec2<f32>(f32(x), f32(y)) * texel_size;
            let beside = min(depth + dot(lies.slope, offset), 1.0);
            shadow += textureSampleCompareLevel(t_shadow_map, s_shadow_map, coords.xy + offset, beside);
        }
    }
    return shadow / 9.0;
}

// ── Shadow cascades (soorat 2.3.0: ADR 0002 #94) ────────────────────────────

// How much light comes to a place (texture coordinates and a depth) on a surface that slants as `lies` says in
// the shadow map `map`: sample_shadow's 3 × 3 taps.
fn sample_cascade(map: texture_depth_2d, coords: vec3<f32>, lies: Slant) -> f32 {
    let texel_size = 1.0 / vec2<f32>(textureDimensions(map));
    let depth = coords.z - lies.less;
    var shadow = 0.0;
    for (var x: i32 = -1; x <= 1; x++) {
        for (var y: i32 = -1; y <= 1; y++) {
            let offset = vec2<f32>(f32(x), f32(y)) * texel_size;
            let beside = min(depth + dot(lies.slope, offset), 1.0);
            shadow += textureSampleCompareLevel(map, s_shadow_map, coords.xy + offset, beside);
        }
    }
    return shadow / 9.0;
}

// The same from the cascades, for a place `depth` away from the camera (as clip space's w has it): from the first one
// that reaches so far and has the place in its map. A place in none of them is lit.
fn sample_cascades(world_pos: vec3<f32>, depth: f32, normal: vec3<f32>, plane: vec3<f32>) -> f32 {
    for (var i = 0u; i < 4u; i++) {
        if depth <= cascades.splits[i] {
            let light_clip = cascades.matrices[i] * vec4<f32>(world_pos, 1.0);
            let ndc = light_clip.xyz / light_clip.w;
            let coords = vec3<f32>(ndc.x * 0.5 + 0.5, -ndc.y * 0.5 + 0.5, ndc.z);
            if light_clip.w > 0.0 && all(coords >= vec3<f32>(0.0)) && all(coords <= vec3<f32>(1.0)) {
                let texel_size = 1.0 / vec2<f32>(textureDimensions(t_cascade_0));    // they are all of one size
                let lies = slant(cascades.matrices[i], light_clip, world_pos, normal, plane, texel_size);
                switch i {
                    case 0u: { return sample_cascade(t_cascade_0, coords, lies); }
                    case 1u: { return sample_cascade(t_cascade_1, coords, lies); }
                    case 2u: { return sample_cascade(t_cascade_2, coords, lies); }
                    default: { return sample_cascade(t_cascade_3, coords, lies); }
                }
            }
        }
    }
    return 1.0;
}

// The first light's shadow: from the cascades when the pipeline was given some, else from the one shadow map.
fn first_shadow(light_clip: vec4<f32>, world_pos: vec3<f32>, depth: f32, normal: vec3<f32>, plane: vec3<f32>) -> f32 {
    if cascades.splits.x < 0.0 {
        return sample_shadow(light_clip, world_pos, normal, plane);
    }
    return sample_cascades(world_pos, depth, normal, plane);
}

// ── Shadows of lamps (soorat 2.4.0: ADR 0002 #99) ───────────────────────────

// Which of a point light's six tiles has what is `v` away from the light: +X, −X, +Y, −Y, +Z, −Z.
fn side_of(v: vec3<f32>) -> u32 {
    let a = abs(v);
    if a.x >= a.y && a.x >= a.z {
        return select(0u, 1u, v.x < 0.0);
    }
    if a.y >= a.z {
        return select(2u, 3u, v.y < 0.0);
    }
    return select(4u, 5u, v.z < 0.0);
}

// The tile of the light `light` that has a place in the world, and where it is in there: x and y from 0 to 1 and its
// depth (above 1 past the far end, where what stands before that still throws its shadow). A place in none, or one that
// is nearer to the light than its shadows begin, has a depth below 0.
struct InTile {
    tile: u32,
    at: vec3<f32>,
    light_clip: vec4<f32>,
}

fn in_tile(light: GpuLight, world_pos: vec3<f32>) -> InTile {
    let nowhere = InTile(0u, vec3<f32>(-1.0), vec4<f32>(0.0));
    var tile = u32(light.spot_params.z) - 1u;
    let is_point = light.position_type.w == LIGHT_POINT;
    if is_point {
        tile += side_of(world_pos - light.position_type.xyz);
    }
    if tile >= MAX_SHADOW_TILES {
        return nowhere;
    }
    let light_clip = shadow_tiles[tile].view_proj * vec4<f32>(world_pos, 1.0);
    if light_clip.w <= 0.0 {
        return nowhere;
    }
    let ndc = light_clip.xyz / light_clip.w;
    let at = vec3<f32>(ndc.x * 0.5 + 0.5, -ndc.y * 0.5 + 0.5, ndc.z);
    // The six sides of a point light have every place between them, also one that rounding puts just past an edge.
    if !is_point && (any(at.xy < vec2<f32>(0.0)) || any(at.xy > vec2<f32>(1.0))) {
        return nowhere;
    }
    return InTile(tile, at, light_clip);
}

// How much of the light `light` comes to a place in the world past what stands in its way, by its own tiles of the
// shadow atlas: sample_shadow's 3 × 3 taps, none of them outside its tile.
fn own_shadow(light: GpuLight, world_pos: vec3<f32>, normal: vec3<f32>, plane: vec3<f32>) -> f32 {
    let found = in_tile(light, world_pos);
    if found.at.z < 0.0 {
        return 1.0;
    }
    let place = shadow_tiles[found.tile].place;
    let texel_size = 1.0 / vec2<f32>(textureDimensions(t_shadow_atlas));
    let first = place.xy + 0.5 * texel_size;
    let last = place.xy + place.zw - 0.5 * texel_size;
    let lies = slant(
        shadow_tiles[found.tile].view_proj,
        found.light_clip,
        world_pos,
        normal,
        plane,
        texel_size / place.zw,
    );
    let depth = found.at.z - lies.less;
    let middle = place.xy + found.at.xy * place.zw;
    var shadow = 0.0;
    for (var x: i32 = -1; x <= 1; x++) {
        for (var y: i32 = -1; y <= 1; y++) {
            let coords = clamp(middle + vec2<f32>(f32(x), f32(y)) * texel_size, first, last);
            let beside = min(depth + dot(lies.slope, (coords - middle) / place.zw), 1.0);
            shadow += textureSampleCompareLevel(t_shadow_atlas, s_shadow_map, coords, beside);
        }
    }
    return shadow / 9.0;
}

// ── Clouds before the sun (soorat 2.6.0: ADR 0002 #109) ──────────────────────

// The share of the sky that clouds cover over a place, by the cover map (badal's map: past its edges it goes on as its
// mirror image, and the sampler does that).
fn cloud_cover(at: vec2<f32>) -> f32 {
    let size = vec2<f32>(textureDimensions(t_cloud_cover));
    let uv = ((at - clouds.drift - clouds.origin) / clouds.spacing + 0.5) / size;
    return clamp(textureSampleLevel(t_cloud_cover, s_cloud_cover, uv, 0.0).r, 0.0, 1.0);
}

// How much cloud there is above the share h of its height, for each metre of it: the integral of cloud_profile from h to
// 1.
fn cloud_above(h: f32) -> f32 {
    let rest = 1.0 - h;
    switch clouds.shape {
        case CLOUD_SHEET: { return rest; }
        case CLOUD_DOME: { return rest * rest * (2.0 + h) / 3.0; }
        case CLOUD_ROLLS: { return rest * rest * (4.0 + h * (3.0 + h * (2.0 + h))) / 5.0; }
        case CLOUD_WISP: { return rest * rest * (2.0 + 4.0 * h) / 3.0; }
        default: {
            if h <= 0.6 {
                return 0.65 - 0.5 * h;
            }
            if h >= 0.8 {
                return rest;
            }
            let s = 5.0 * h - 3.0;
            return (7.0 + s * (-2.0 + s * s * (s - 2.0))) / 20.0;
        }
    }
}

// How much of the sun's direct light comes to a place through the clouds: badal's formula (its architecture/math.md,
// "Clouds as Bodies"), which a game works out as well (badal_cloud_layer_optical_depth). Of the ground under a cover c
// the share c lies under cloud; c is read where the ray passes the middle of the cloud above the place.
fn sun_through_clouds(place: vec3<f32>) -> f32 {
    if clouds.extinction <= 0.0 {
        return 1.0;
    }
    if clouds.to_sun.y <= 0.0 {
        return 0.0;
    }
    if place.y >= clouds.top {
        return 1.0;
    }
    let bottom = max(place.y, clouds.base);
    let up = 0.5 * (bottom + clouds.top) - place.y;
    let aside = clamp(up * clouds.to_sun.xz / clouds.to_sun.y, vec2<f32>(-1e6), vec2<f32>(1e6));
    let tall = clouds.top - clouds.base;
    let depth = clouds.extinction * tall * cloud_above((bottom - clouds.base) / tall) / clouds.to_sun.y;
    return 1.0 - cloud_cover(place.xz + aside) * (1.0 - exp(-depth));
}

// ── Ambient occlusion (soorat 2.6.0: ADR 0002 #106) ─────────────────────────

// How much of the light from all sides gets to the pixel at `position`: gtao.wgsl's picture, or one white pixel when the
// pipeline was given none.
fn open_at(position: vec4<f32>) -> f32 {
    return textureLoad(t_open, min(vec2<u32>(position.xy), textureDimensions(t_open) - 1u), 0).r;
}

// ── Lighting ────────────────────────────────────────────────────────────────

fn compute_light_contribution(
    light: GpuLight,
    world_pos: vec3<f32>,
    n: vec3<f32>,
    v: vec3<f32>,
    f0: vec3<f32>,
    albedo: vec3<f32>,
    metallic: f32,
    roughness: f32,
    n_dot_v: f32,
) -> vec3<f32> {
    let light_type = light.position_type.w;
    let color = light.color_intensity.rgb;
    let intensity = light.color_intensity.a;

    var l: vec3<f32>;
    var attenuation = 1.0;

    if light_type == LIGHT_DIRECTIONAL {
        l = -normalize(light.position_type.xyz);
    } else {
        let to_light = light.position_type.xyz - world_pos;
        let distance = length(to_light);
        l = to_light / max(distance, 1e-7);

        let range = light.direction_range.w;
        if range > 0.0 {
            let ratio = clamp(1.0 - pow(distance / range, 4.0), 0.0, 1.0);
            attenuation = ratio * ratio / (distance * distance + 1.0);
        } else {
            attenuation = 1.0 / (distance * distance + 1.0);
        }

        if light_type == LIGHT_SPOT {
            let spot_dir = normalize(light.direction_range.xyz);
            let cos_angle = dot(-l, spot_dir);
            let inner_cos = light.spot_params.x;
            let outer_cos = light.spot_params.y;
            let spot_factor = clamp((cos_angle - outer_cos) / (inner_cos - outer_cos + 1e-7), 0.0, 1.0);
            attenuation *= spot_factor * spot_factor;
        }
    }

    let h = normalize(v + l);
    let n_dot_l = max(dot(n, l), 0.0);
    let n_dot_h = max(dot(n, h), 0.0);
    let h_dot_v = max(dot(h, v), 0.0);

    if n_dot_l <= 0.0 {
        return vec3<f32>(0.0);
    }

    let d = distribution_ggx(n_dot_h, roughness);
    let f = fresnel_schlick(f0, h_dot_v);
    let g = geometry_smith(n_dot_v, n_dot_l, roughness);
    let specular = (d * g) * f / max(4.0 * n_dot_v * n_dot_l, 0.001);

    let k_s = f;
    let k_d = (vec3<f32>(1.0) - k_s) * (1.0 - metallic);
    let diffuse = k_d * albedo / PI;

    let radiance = color * intensity * attenuation;
    return (diffuse + specular) * radiance * n_dot_l;
}

// What a surface is where light meets it: the unit vectors away from it and to the eye, their cosine, and its looks.
struct Surface {
    n: vec3<f32>,
    v: vec3<f32>,
    n_dot_v: f32,
    f0: vec3<f32>,
    albedo: vec3<f32>,
    metallic: f32,
    roughness: f32,
}

// Where a surface is: in the world, as the first light's shadow map has it, how far from the camera (clip space's w),
// its vertices' normal, and a normal of the plane through this pixel and the next ones.
struct Place {
    world_position: vec3<f32>,
    shadow_coords: vec4<f32>,
    depth: f32,
    vertex_normal: vec3<f32>,
    plane: vec3<f32>,
}

// The light of all lamps, each less its shadow.
fn lamp_light(at: Place, s: Surface) -> vec3<f32> {
    var direct = vec3<f32>(0.0);
    let light_count = u32(light_array.light_count.x);
    for (var i = 0u; i < light_count && i < MAX_LIGHTS; i++) {
        var contribution = compute_light_contribution(
            light_array.lights[i],
            at.world_position,
            s.n, s.v, s.f0, s.albedo,
            s.metallic, s.roughness, s.n_dot_v,
        );
        // A light with a tile of the shadow atlas has its shadow there. Without one the first light, when it is a
        // directional one, is what the shadow map is for.
        if light_array.lights[i].spot_params.z > 0.0 {
            if any(contribution != vec3<f32>(0.0)) {
                contribution *= own_shadow(light_array.lights[i], at.world_position, at.vertex_normal, at.plane);
            }
        } else if i == 0u && light_array.lights[0].position_type.w == LIGHT_DIRECTIONAL {
            contribution *= first_shadow(at.shadow_coords, at.world_position, at.depth, at.vertex_normal, at.plane);
        }
        // The first light, when it is a directional one, is the sun that clouds stand before.
        if i == 0u && light_array.lights[0].position_type.w == LIGHT_DIRECTIONAL {
            contribution *= sun_through_clouds(at.world_position);
        }
        direct += contribution;
    }
    return direct;
}

// The light from all sides, with the irradiance, the prefiltered light and the split sum's two numbers already read, and
// how much of it gets there.
fn sky_light(s: Surface, irradiance: vec3<f32>, prefiltered: vec3<f32>, brdf: vec2<f32>, open: f32) -> vec3<f32> {
    let k_s_ambient = fresnel_schlick_roughness(s.f0, s.n_dot_v, s.roughness);
    let k_d_ambient = (vec3<f32>(1.0) - k_s_ambient) * (1.0 - s.metallic);
    let diffuse_ibl = k_d_ambient * s.albedo * irradiance;
    let specular_ibl = prefiltered * (k_s_ambient * brdf.x + brdf.y);
    return (diffuse_ibl + specular_ibl) * light_array.ambient.a * open;
}

// ── Normal picture ──────────────────────────────────────────────────────────

// The unit normal ng turned as the normal picture says (texel, 0 to 1 a channel; glTF 2.0 §3.9.3: x along u, y the way
// v shrinks). Of a picture that has x and y alone, z is what makes their direction 1 long (soorat 2.5.0). Those two
// directions on the surface come from how the position (dpx, dpy) and the texture coordinates (dux, duy) change from one
// pixel to the next; where they don't say (no picture, or coordinates that stand still), it is ng.
fn turned(
    ng: vec3<f32>,
    texel: vec3<f32>,
    dpx: vec3<f32>,
    dpy: vec3<f32>,
    dux: vec2<f32>,
    duy: vec2<f32>,
) -> vec3<f32> {
    if material.normal_scale == 0.0 {
        return ng;
    }
    var arrow = texel * 2.0 - 1.0;
    if material.normal_parts == NORMAL_XY {
        arrow.z = sqrt(max(1.0 - dot(arrow.xy, arrow.xy), 0.0));
    }
    return leaning(ng, arrow * vec3<f32>(material.normal_scale, material.normal_scale, 1.0), dpx, dpy, dux, duy);
}

// The unit normal ng turned by m, which is x along u, y the way v shrinks and z along ng, as turned has it.
fn leaning(
    ng: vec3<f32>,
    m: vec3<f32>,
    dpx: vec3<f32>,
    dpy: vec3<f32>,
    dux: vec2<f32>,
    duy: vec2<f32>,
) -> vec3<f32> {
    let det = dux.x * duy.y - duy.x * dux.y;
    if det == 0.0 {
        return ng;
    }
    let along = sign(det) * (dpx * duy.y - dpy * dux.y);
    let up = sign(det) * (dpx * duy.x - dpy * dux.x);
    let flat_along = along - ng * dot(ng, along);
    let len2 = dot(flat_along, flat_along);
    if len2 == 0.0 {
        return ng;
    }
    let t = flat_along * inverseSqrt(len2);
    var b = cross(ng, t);
    if dot(b, up) < 0.0 {
        b = -b;
    }
    return normalize(t * m.x + b * m.y + ng * m.z);
}

// ── Fragments ───────────────────────────────────────────────────────────────

@fragment
fn fs_main(in: VertexOutput, @builtin(front_facing) front: bool) -> @location(0) vec4<f32> {
    // What needs the neighbouring pixels comes first, before anything branches.
    let base_texel = textureSample(t_base_color, s_base_color, in.tex_coords);
    let rough_texel = textureSample(t_metallic_roughness, s_metallic_roughness, in.tex_coords);
    let normal_texel = textureSample(t_normal, s_normal, in.tex_coords);
    let occlusion_texel = textureSample(t_occlusion, s_occlusion, in.tex_coords);
    let emissive_texel = textureSample(t_emissive, s_emissive, in.tex_coords);
    let dpx = dpdx(in.world_position);
    let dpy = dpdy(in.world_position);
    let dux = dpdx(in.tex_coords);
    let duy = dpdy(in.tex_coords);
    let plane = cross(dpx, dpy);

    let base_color = base_texel * in.color * material.base_color_factor;
    let albedo = base_color.rgb;
    let metallic = material.metallic * rough_texel.b;
    let roughness = max(material.roughness * rough_texel.g, 0.04);

    // From behind, a surface's normals point the other way (glTF 2.0 §3.9.5), the picture's among them.
    let facing = turned(normalize(in.world_normal), normal_texel.rgb, dpx, dpy, dux, duy);
    let n = select(-facing, facing, front);
    let v = normalize(camera.camera_pos.xyz - in.world_position);
    let n_dot_v = max(dot(n, v), 0.001);

    let f0 = mix(vec3<f32>(0.04), albedo, metallic);
    let surface = Surface(n, v, n_dot_v, f0, albedo, metallic, roughness);

    // Image-based light from all sides, less what the occlusion picture says doesn't get there.
    let irradiance = textureSample(t_irradiance, s_irradiance, n).rgb;
    let r = reflect(-v, n);
    let max_mip = 4.0;
    let prefiltered = textureSampleLevel(t_prefiltered, s_prefiltered, r, roughness * max_mip).rgb;
    let brdf = textureSample(t_brdf_lut, s_brdf_lut, vec2<f32>(n_dot_v, roughness)).rg;
    // That picture is of what is solid: what one sees through would get the shade of what is behind it.
    let solid = material.alpha_mode == ALPHA_OPAQUE || material.alpha_mode == ALPHA_MASK;
    let open = (1.0 + material.occlusion_strength * (occlusion_texel.r - 1.0))
        * select(1.0, open_at(in.clip_position), solid);
    let ambient_ibl = sky_light(surface, irradiance, prefiltered, brdf, open);

    var alpha = base_color.a;
    if material.alpha_mode == ALPHA_MASK && alpha < material.alpha_cutoff {
        discard;
    }
    if solid {
        alpha = 1.0;
    }

    let place = Place(in.world_position, in.shadow_coords, 1.0 / in.clip_position.w, in.world_normal, plane);
    let direct = lamp_light(place, surface);

    let emissive = material.emissive_factor * emissive_texel.rgb;

    // Linear HDR: the post-process pipeline makes a picture of it. A mirror's highlight can pass the largest number the
    // HDR target holds, and an infinity there would come out of the tone map as no number at all.
    return vec4<f32>(min(ambient_ibl + direct + emissive, vec3<f32>(LARGEST_HALF)), alpha);
}

// ── Depths first (soorat 2.4.0: ADR 0002 #101) ──────────────────────────────

// What is where, before anything is shaded: fs_main then has only what is seen left to do. For what is solid everywhere.
@fragment
fn fs_solid() {
}

// For a material whose picture cuts it out: fs_main's test.
@fragment
fn fs_cut(in: VertexOutput) {
    let texel = textureSample(t_base_color, s_base_color, in.tex_coords);
    if texel.a * in.color.a * material.base_color_factor.a < material.alpha_cutoff {
        discard;
    }
}

// ── Normals (ADR 0002 #96) ──────────────────────────────────────────────────

// The normals' own group 2: the world as the camera has it.
@group(2) @binding(0) var<uniform> view: mat4x4<f32>;

// The normal fs_main shades with, in the camera's axes (x right, y up, z to the eye), from −1 … 1 to 0 … 1.
@fragment
fn fs_normal(in: VertexOutput, @builtin(front_facing) front: bool) -> @location(0) vec4<f32> {
    let base_texel = textureSample(t_base_color, s_base_color, in.tex_coords);
    let normal_texel = textureSample(t_normal, s_normal, in.tex_coords);
    let dpx = dpdx(in.world_position);
    let dpy = dpdy(in.world_position);
    let dux = dpdx(in.tex_coords);
    let duy = dpdy(in.tex_coords);
    let alpha = base_texel.a * in.color.a * material.base_color_factor.a;
    if material.alpha_mode == ALPHA_MASK && alpha < material.alpha_cutoff {
        discard;
    }
    let facing = turned(normalize(in.world_normal), normal_texel.rgb, dpx, dpy, dux, duy);
    let n = select(-facing, facing, front);
    let seen = normalize((view * vec4<f32>(n, 0.0)).xyz);
    return vec4<f32>(seen * 0.5 + 0.5, 1.0);
}

// ── Shadow map ──────────────────────────────────────────────────────────────

struct ShadowOutput {
    @builtin(position) clip_position: vec4<f32>,
    @location(0) tex_coords: vec2<f32>,
    @location(1) alpha: f32,
}

fn shadow_vertex(position: vec3<f32>, tex_coords: vec2<f32>, alpha: f32) -> ShadowOutput {
    var out: ShadowOutput;
    out.clip_position = caster.light_view_proj * (caster.model * vec4<f32>(position, 1.0));
    out.tex_coords = tex_coords;
    out.alpha = alpha;
    return out;
}

@vertex
fn vs_shadow(in: VertexInput) -> ShadowOutput {
    return shadow_vertex(in.position, in.tex_coords, in.color.a);
}

@vertex
fn vs_shadow_skinned(in: SkinnedVertexInput) -> ShadowOutput {
    return shadow_vertex(bend(in.position, in.normal, in.joints, in.weights).position, in.tex_coords, in.color.a);
}

// For a material whose picture cuts it out: what isn't there throws no shadow.
@fragment
fn fs_shadow(in: ShadowOutput) {
    let texel = textureSample(t_base_color, s_base_color, in.tex_coords);
    if texel.a * in.alpha * material.base_color_factor.a < material.alpha_cutoff {
        discard;
    }
}
