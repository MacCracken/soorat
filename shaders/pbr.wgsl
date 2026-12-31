// PBR mesh shader — Cook-Torrance/GGX/Fresnel-Schlick.
// Multi-light support (up to 8), shadow mapping on primary directional.
// Ported from prakash (f64 CPU) to WGSL (f32 GPU).
// Rust 1.2.0's but for two lines (soorat 2.2.0; ADR 0002 #92): nothing is added to the GGX denominator, and the colour
// is held at what a 16-bit float can be; and for its shadows: the first light's can come from cascades (2.3.0; #94),
// each light can have its own in an atlas (2.4.0; #99), and no surface shades itself (2.4.0; #100).

const PI: f32 = 3.14159265358979323846;
const MAX_LIGHTS: u32 = 8u;
const MAX_SHADOW_TILES: u32 = 128u;

// Light type discriminators (matches lights.rs LightType enum)
const LIGHT_DIRECTIONAL: f32 = 0.0;
const LIGHT_POINT: f32 = 1.0;
const LIGHT_SPOT: f32 = 2.0;

// The largest finite number of a 16-bit float.
const LARGEST_HALF: f32 = 65504.0;

// ── Uniforms ────────────────────────────────────────────────────────────────

struct CameraUniforms {
    view_proj: mat4x4<f32>,
    model: mat4x4<f32>,
    camera_pos: vec4<f32>,
    // Inverse-transpose of upper-left 3x3 of model matrix for correct normals.
    // Stored as 3 vec4s (mat3 with padding) for uniform alignment.
    normal_matrix_0: vec4<f32>,
    normal_matrix_1: vec4<f32>,
    normal_matrix_2: vec4<f32>,
}

struct GpuLight {
    position_type: vec4<f32>,      // xyz = pos/dir, w = light type (0/1/2)
    direction_range: vec4<f32>,    // xyz = dir (spot), w = range
    color_intensity: vec4<f32>,    // rgb + intensity in alpha
    spot_params: vec4<f32>,        // x = inner cone cos, y = outer cone cos, z = its first shadow tile + 1 (0: none)
}

struct LightArrayUniforms {
    ambient: vec4<f32>,            // rgb + intensity in alpha
    light_count: vec4<f32>,        // x = count
    lights: array<GpuLight, 8>,
}

struct MaterialUniforms {
    base_color_factor: vec4<f32>,
    metallic: f32,
    roughness: f32,
    _pad0: f32,
    _pad1: f32,
}

struct ShadowUniforms {
    light_view_proj: mat4x4<f32>,
    shadow_map_size: vec4<f32>,    // x = size
}

struct CascadeUniforms {
    splits: vec4<f32>,             // how far each cascade reaches, as a depth in the view; below 0: there is none
    matrices: array<mat4x4<f32>, 4>,
}

struct ShadowTile {
    view_proj: mat4x4<f32>,        // what its light sees
    place: vec4<f32>,              // where it is in the atlas: its corner, its width and its height (0 to 1)
}

@group(0) @binding(0) var<uniform> camera: CameraUniforms;
@group(0) @binding(1) var<uniform> light_array: LightArrayUniforms;
@group(0) @binding(2) var<uniform> material: MaterialUniforms;
@group(0) @binding(3) var<uniform> shadow_uniforms: ShadowUniforms;
@group(0) @binding(4) var<uniform> cascades: CascadeUniforms;
@group(0) @binding(5) var t_cascade_0: texture_depth_2d;
@group(0) @binding(6) var t_cascade_1: texture_depth_2d;
@group(0) @binding(7) var t_cascade_2: texture_depth_2d;
@group(0) @binding(8) var t_cascade_3: texture_depth_2d;
@group(0) @binding(9) var<uniform> shadow_tiles: array<ShadowTile, 128>;
@group(0) @binding(10) var t_shadow_atlas: texture_depth_2d;

@group(1) @binding(0) var t_base_color: texture_2d<f32>;
@group(1) @binding(1) var s_base_color: sampler;

@group(2) @binding(0) var t_shadow_map: texture_depth_2d;
@group(2) @binding(1) var s_shadow_map: sampler_comparison;

// IBL (Image-Based Lighting) — optional, group 3
@group(3) @binding(0) var t_irradiance: texture_cube<f32>;
@group(3) @binding(1) var s_irradiance: sampler;
@group(3) @binding(2) var t_prefiltered: texture_cube<f32>;
@group(3) @binding(3) var s_prefiltered: sampler;
@group(3) @binding(4) var t_brdf_lut: texture_2d<f32>;
@group(3) @binding(5) var s_brdf_lut: sampler;

// ── Vertex I/O ──────────────────────────────────────────────────────────────

struct VertexInput {
    @location(0) position: vec3<f32>,
    @location(1) normal: vec3<f32>,
    @location(2) tex_coords: vec2<f32>,
    @location(3) color: vec4<f32>,
}

struct VertexOutput {
    @builtin(position) clip_position: vec4<f32>,
    @location(0) world_position: vec3<f32>,
    @location(1) world_normal: vec3<f32>,
    @location(2) tex_coords: vec2<f32>,
    @location(3) color: vec4<f32>,
    @location(4) shadow_coords: vec4<f32>,
}

@vertex
fn vs_main(in: VertexInput) -> VertexOutput {
    var out: VertexOutput;
    let world_pos = camera.model * vec4<f32>(in.position, 1.0);
    out.clip_position = camera.view_proj * world_pos;
    out.world_position = world_pos.xyz;

    // Use inverse-transpose normal matrix for correct normals under non-uniform scale
    let nm0 = camera.normal_matrix_0.xyz;
    let nm1 = camera.normal_matrix_1.xyz;
    let nm2 = camera.normal_matrix_2.xyz;
    out.world_normal = normalize(vec3<f32>(
        dot(nm0, in.normal),
        dot(nm1, in.normal),
        dot(nm2, in.normal),
    ));

    out.tex_coords = in.tex_coords;
    out.color = in.color;

    // Shadow coords from primary directional light
    let light_pos = shadow_uniforms.light_view_proj * world_pos;
    // Light clip-space position; divided per fragment in sample_shadow().
    out.shadow_coords = light_pos;

    return out;
}

// ── PBR Functions (ported from prakash::pbr) ────────────────────────────────

fn fresnel_schlick(f0: vec3<f32>, cos_theta: f32) -> vec3<f32> {
    let ct = clamp(cos_theta, 0.0, 1.0);
    return f0 + (vec3<f32>(1.0) - f0) * pow(1.0 - ct, 5.0);
}

// Roughness-aware Fresnel for IBL ambient (Epic/UE4 variant).
// At grazing angles on rough surfaces, reduces specular reflection to avoid halo artifacts.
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
    // Never 0: roughness is at least 0.04. Rust 1.2.0 adds 1e-7, beside which PI * denom * denom is not large on a smooth
    // surface: its highlight came out thousands of times too dark.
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

// ── Shadow sampling (PCF 3x3) ──────────────────────────────────────────────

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
    // Behind a perspective light's projection: treat as lit.
    if light_clip.w <= 0.0 {
        return 1.0;
    }
    // Perspective divide per fragment (identity for orthographic lights), then
    // NDC → texture space (y flipped, depth already in wgpu's [0, 1]).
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
            // Level variant: no implicit derivatives, so it is valid after the
            // non-uniform early returns above (WGSL uniformity / WebGPU).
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

    // Compute light direction and attenuation
    var l: vec3<f32>;
    var attenuation = 1.0;

    if light_type == LIGHT_DIRECTIONAL {
        l = -normalize(light.position_type.xyz);
    } else {
        // Point or Spot
        let to_light = light.position_type.xyz - world_pos;
        let distance = length(to_light);
        l = to_light / max(distance, 1e-7);

        // Range-based attenuation
        let range = light.direction_range.w;
        if range > 0.0 {
            let ratio = clamp(1.0 - pow(distance / range, 4.0), 0.0, 1.0);
            attenuation = ratio * ratio / (distance * distance + 1.0);
        } else {
            attenuation = 1.0 / (distance * distance + 1.0);
        }

        // Spot cone falloff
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

    // Cook-Torrance specular
    let d = distribution_ggx(n_dot_h, roughness);
    let f = fresnel_schlick(f0, h_dot_v);
    let g = geometry_smith(n_dot_v, n_dot_l, roughness);
    let specular = (d * g) * f / max(4.0 * n_dot_v * n_dot_l, 0.001);

    // Energy conservation
    let k_s = f;
    let k_d = (vec3<f32>(1.0) - k_s) * (1.0 - metallic);
    let diffuse = k_d * albedo / PI;

    let radiance = color * intensity * attenuation;
    return (diffuse + specular) * radiance * n_dot_l;
}

// ── Fragment Shader ─────────────────────────────────────────────────────────

@fragment
fn fs_main(in: VertexOutput) -> @location(0) vec4<f32> {
    let tex_color = textureSample(t_base_color, s_base_color, in.tex_coords);
    let plane = cross(dpdx(in.world_position), dpdy(in.world_position));
    let base_color = tex_color * in.color * material.base_color_factor;
    let albedo = base_color.rgb;

    let metallic = material.metallic;
    let roughness = max(material.roughness, 0.04);

    let n = normalize(in.world_normal);
    let v = normalize(camera.camera_pos.xyz - in.world_position);
    let n_dot_v = max(dot(n, v), 0.001);

    let f0 = mix(vec3<f32>(0.04), albedo, metallic);

    // ── IBL Ambient (split-sum approximation) ──────────────────────────────
    // Diffuse IBL: irradiance cubemap sampled by normal
    let irradiance = textureSample(t_irradiance, s_irradiance, n).rgb;
    let k_s_ambient = fresnel_schlick_roughness(f0, n_dot_v, roughness);
    let k_d_ambient = (vec3<f32>(1.0) - k_s_ambient) * (1.0 - metallic);
    let diffuse_ibl = k_d_ambient * albedo * irradiance;

    // Specular IBL: pre-filtered environment map sampled at roughness-based mip level + BRDF LUT
    let r = reflect(-v, n);
    let max_mip = 4.0; // pre-filtered cubemap mip levels (0=mirror, 4=rough)
    let prefiltered = textureSampleLevel(t_prefiltered, s_prefiltered, r, roughness * max_mip).rgb;
    let brdf = textureSample(t_brdf_lut, s_brdf_lut, vec2<f32>(n_dot_v, roughness)).rg;
    let specular_ibl = prefiltered * (k_s_ambient * brdf.x + brdf.y);

    let ambient_ibl = (diffuse_ibl + specular_ibl) * light_array.ambient.a;

    // Fallback: if ambient intensity is 0, IBL contributes nothing
    // If no IBL maps are bound, the cubemap samples return black → graceful fallback

    // ── Direct lighting ──────────────────────────────────────────────────
    var direct = vec3<f32>(0.0);
    let light_count = u32(light_array.light_count.x);

    for (var i = 0u; i < light_count && i < MAX_LIGHTS; i++) {
        var contribution = compute_light_contribution(
            light_array.lights[i],
            in.world_position,
            n, v, f0, albedo,
            metallic, roughness, n_dot_v,
        );

        // A light with a tile of the shadow atlas has its shadow there; else the primary directional light (index 0)
        // has the shadow map.
        if light_array.lights[i].spot_params.z > 0.0 {
            if any(contribution != vec3<f32>(0.0)) {
                contribution *= own_shadow(light_array.lights[i], in.world_position, in.world_normal, plane);
            }
        } else if i == 0u && light_array.lights[0].position_type.w == LIGHT_DIRECTIONAL {
            contribution *= first_shadow(in.shadow_coords, in.world_position, 1.0 / in.clip_position.w,
                in.world_normal, plane);
        }

        direct += contribution;
    }

    let color = ambient_ibl + direct;

    // Output linear HDR — tone mapping handled by PostProcessPipeline
    // A mirror's highlight can pass the largest number the HDR target holds, and an infinity there would come out of the
    // tone map as no number at all.
    return vec4<f32>(min(color, vec3<f32>(LARGEST_HALF)), base_color.a);
}
