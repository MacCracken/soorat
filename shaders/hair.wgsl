// Hair shader: rows of points, each row a hair, as ribbons that face whoever looks (soorat 2.3.0, Cyrius only: ADR 0002
// #95).
//
// - vs_hair: two triangles for each piece between two points of a hair. The points are read from a storage buffer, so
//   there are no vertex and no index buffers.
// - fs_hair_depth: which parts of the ribbons are there, and how far away. It comes first, so that fs_hair has only to
//   work out what is seen: most of a head's hairs lie behind others.
// - fs_hair: the light of hair (Kajiya and Kay, "Rendering Fur with Three Dimensional Textures", 1989; or that of
//   single fibres, below) from the lights, the shadow map or cascades and the light from all sides that model.wgsl has.
//   Behind the first hair light fades and doesn't stop.
// - vs_hair_shadow, fs_hair_shadow: the same ribbons for a shadow map, facing the light.
//
// **Thin hairs.** A hair is mostly narrower than a pixel. It is then drawn a pixel wide, and just that part of it is
// kept which it is really broad: `kept`.

const PI: f32 = 3.14159265358979323846;
const MAX_LIGHTS: u32 = 8u;
const MAX_SHADOW_TILES: u32 = 128u;

const LIGHT_DIRECTIONAL: f32 = 0.0;
const LIGHT_POINT: f32 = 1.0;
const LIGHT_SPOT: f32 = 2.0;

// The largest finite number of a 16-bit float.
const LARGEST_HALF: f32 = 65504.0;

// ── Uniforms ────────────────────────────────────────────────────────────────

struct HairCameraUniforms {
    view_proj: mat4x4<f32>,
    model: mat4x4<f32>,
    camera_pos: vec4<f32>,
    normal_matrix_0: vec4<f32>,
    normal_matrix_1: vec4<f32>,
    normal_matrix_2: vec4<f32>,
    picture: vec4<f32>,            // its size in pixels, how much broader the model makes a hair, samples in a pixel
    turn: vec4<u32>,               // x: by how much this frame's pattern of thin hairs is moved (2.6.0); 0: as ever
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

struct HairCasterUniforms {
    light_view_proj: mat4x4<f32>,
    model: mat4x4<f32>,
    picture: vec4<f32>,            // as HairCameraUniforms', of the shadow map
}

struct HairLook {
    root_color: vec3<f32>,
    variation: f32,
    tip_color: vec3<f32>,
    fade: f32,
    shine_color: vec3<f32>,
    shine: f32,
    hardness: f32,
    hairs: u32,
    points: u32,
    fiber: f32,                    // how wide a single hair spreads its shine, in radians; 0: Kajiya and Kay's light
}

@group(0) @binding(0) var<uniform> camera: HairCameraUniforms;
@group(0) @binding(1) var<uniform> light_array: LightArrayUniforms;
@group(0) @binding(2) var<uniform> shadow_uniforms: ShadowUniforms;
@group(0) @binding(4) var<uniform> cascades: CascadeUniforms;
@group(0) @binding(5) var t_cascade_0: texture_depth_2d;
@group(0) @binding(6) var t_cascade_1: texture_depth_2d;
@group(0) @binding(7) var t_cascade_2: texture_depth_2d;
@group(0) @binding(8) var t_cascade_3: texture_depth_2d;
@group(0) @binding(9) var<uniform> shadow_tiles: array<ShadowTile, 128>;
@group(0) @binding(10) var t_shadow_atlas: texture_depth_2d;
@group(0) @binding(12) var<uniform> clouds: CloudUniforms;
@group(0) @binding(13) var t_cloud_cover: texture_2d<f32>;
@group(0) @binding(14) var s_cloud_cover: sampler;

// The shadow map's own group 0.
@group(0) @binding(0) var<uniform> caster: HairCasterUniforms;

@group(1) @binding(0) var<storage, read> hair_rows: array<vec4<f32>>;     // x, y, z and how broad the hair is there
@group(1) @binding(1) var<uniform> look: HairLook;

@group(2) @binding(0) var t_shadow_map: texture_depth_2d;

@group(3) @binding(0) var t_irradiance: texture_cube<f32>;
@group(3) @binding(1) var s_irradiance: sampler;
@group(3) @binding(2) var t_prefiltered: texture_cube<f32>;
@group(3) @binding(3) var s_prefiltered: sampler;

// ── Ribbons ─────────────────────────────────────────────────────────────────

struct Ribbon {
    clip_position: vec4<f32>,
    place: vec3<f32>,
    along: vec3<f32>,
    cover: f32,                    // how much of the ribbon the hair is
    down: f32,                     // 0 at the root, 1 at the end
    steep: u32,                    // 1: it runs more down the picture than across it
}

fn unit_or_zero(v: vec3<f32>) -> vec3<f32> {
    let len2 = dot(v, v);
    if len2 == 0.0 {
        return vec3<f32>(0.0);
    }
    return v * inverseSqrt(len2);
}

// Corner `vertex` of the hair `hair` (4 for each piece, all in one strip), as whoever `view_proj` belongs to sees it,
// near or far, in perspective or not.
//
// The ribbon goes to both sides of the hair, across it and across the way to the eye. Which way that is, and how many
// pixels a metre is there, the matrix says: `across` and `up` are how the place in the picture changes with the place
// in the world (times w²), and what is across both of them runs to the eye.
//
// Two pieces that meet share their corners, on the line that halves the angle between them, as far out as each keeps
// its breadth. That is no further than √2 halves of it: where a hair turns back by more than a right angle, its pieces
// lie on one another and meet across the turn. So what the strip puts between two pieces has no area, and nor has a
// piece between two points in one place at the end of a hair.
fn ribbon(vertex: u32, hair: u32, view_proj: mat4x4<f32>, model: mat4x4<f32>, picture: vec4<f32>) -> Ribbon {
    var out: Ribbon;
    out.clip_position = vec4<f32>(0.0, 0.0, 0.0, 1.0);
    let piece = vertex / 4u;
    if hair >= look.hairs || piece + 1u >= look.points {
        return out;
    }
    let ends = vertex % 4u >= 2u;
    let i = piece + u32(ends);
    let at = hair * look.points + i;
    let own = hair_rows[at];
    var before = vec3<f32>(0.0);
    var after = vec3<f32>(0.0);
    if i > 0u {
        before = (model * vec4<f32>(own.xyz - hair_rows[at - 1u].xyz, 0.0)).xyz;
    }
    if i + 1u < look.points {
        after = (model * vec4<f32>(hair_rows[at + 1u].xyz - own.xyz, 0.0)).xyz;
    }

    let world_pos = model * vec4<f32>(own.xyz, 1.0);
    let clip = view_proj * world_pos;
    let by_row = transpose(view_proj);
    let across = by_row[0].xyz * clip.w - by_row[3].xyz * clip.x;
    let up = by_row[1].xyz * clip.w - by_row[3].xyz * clip.y;
    // cross(across, up) without the factor w in it, which would turn the way to the eye round behind the eye.
    let sight = unit_or_zero(cross(by_row[0].xyz, by_row[1].xyz) * clip.w + cross(by_row[1].xyz, by_row[3].xyz) * clip.x
        + cross(by_row[3].xyz, by_row[0].xyz) * clip.y);

    let side_before = unit_or_zero(cross(before, sight));
    let side_after = unit_or_zero(cross(after, sight));
    var first = side_before;
    var second = side_after;
    if dot(first, first) == 0.0 {
        first = second;
    }
    if dot(second, second) == 0.0 {
        second = first;
    }
    let turns_back = dot(first, second) < 0.0;
    if turns_back {
        first = -first;
    }
    let side = (first + second) / (1.0 + dot(first, second));
    var sign = -1.0;
    if vertex % 2u == 1u {
        sign = 1.0;
    }
    if turns_back && ends {
        sign = -sign;
    }

    // How many pixels a metre is across the hair.
    let pixels_x = across * (0.5 * picture.x);
    let pixels_y = up * (0.5 * picture.y);
    let runs = unit_or_zero(cross(sight, side));
    let pixels = length(cross(pixels_x, pixels_y))
        / (clip.w * clip.w * length(vec2<f32>(dot(pixels_x, runs), dot(pixels_y, runs))));
    var broad = max(own.w * picture.z, 0.0);
    out.cover = 1.0;
    if clip.w > 0.0 {
        out.cover = min(broad * pixels, 1.0);
        broad = max(broad, 1.0 / pixels);
    }

    let offset = side * (sign * 0.5 * broad);
    out.clip_position = clip + view_proj * vec4<f32>(offset, 0.0);
    out.place = world_pos.xyz + offset;
    out.along = before + after;
    out.down = f32(i) / f32(look.points - 1u);
    out.steep = u32(abs(dot(pixels_y, after)) > abs(dot(pixels_x, after)));
    return out;
}

// Which samples of a pixel a hair keeps that covers the part `cover` of it, as a mask. As many of the `samples` there
// are as that part says, rounded up in some rows and down in others: a row's threshold is the golden ratio times its
// number, which over any run of rows comes out right to within three. Rows are counted along the hair (columns, for one
// that lies). So it doesn't matter where across the picture the hair is, and it doesn't flicker when it moves. Each
// hair begins elsewhere, so that several in one pixel cover it together. `turn` moves the pattern on from one frame to
// the next, for pictures that are averaged over frames.
fn kept(position: vec4<f32>, hair: u32, steep: u32, cover: f32, samples: f32, turn: u32) -> u32 {
    let row = u32(select(position.x, position.y, steep == 1u)) + turn;
    let threshold = f32((row * 2654435769u + hair * 3242174889u) >> 8u) / 16777216.0;
    let count = u32(min(clamp(cover, 0.0, 1.0) * samples + threshold, samples));
    if samples < 2.0 {
        return count;
    }
    // One of four: the rest of the pattern says which samples, too.
    let begin = (row * 2447445414u + hair * 2654435769u) >> 30u;
    return ((((1u << count) - 1u) * 17u) >> begin) & 15u;
}

struct HairVertex {
    @invariant @builtin(position) clip_position: vec4<f32>,
    @location(0) world_position: vec3<f32>,
    @location(1) along: vec3<f32>,
    @location(2) @interpolate(linear) cover: f32,    // evenly over the picture, as a breadth over a distance runs
    @location(3) down: f32,
    @location(4) @interpolate(flat) hair: u32,
    @location(5) @interpolate(flat) steep: u32,
}

@vertex
fn vs_hair(@builtin(vertex_index) vertex: u32, @builtin(instance_index) hair: u32) -> HairVertex {
    let r = ribbon(vertex, hair, camera.view_proj, camera.model, camera.picture);
    var out: HairVertex;
    out.clip_position = r.clip_position;
    out.world_position = r.place;
    out.along = r.along;
    out.cover = r.cover;
    out.down = r.down;
    out.hair = hair;
    out.steep = r.steep;
    return out;
}

// ── Light ───────────────────────────────────────────────────────────────────

// Where a light is from a place, as a unit vector, and what of its light comes so far (model.wgsl's lights).
fn reaching(light: GpuLight, world_pos: vec3<f32>) -> vec4<f32> {
    let light_type = light.position_type.w;
    if light_type == LIGHT_DIRECTIONAL {
        return vec4<f32>(-normalize(light.position_type.xyz), 1.0);
    }
    let to_light = light.position_type.xyz - world_pos;
    let distance = length(to_light);
    let l = to_light / max(distance, 1e-7);
    var attenuation = 1.0 / (distance * distance + 1.0);
    let range = light.direction_range.w;
    if range > 0.0 {
        let ratio = clamp(1.0 - pow(distance / range, 4.0), 0.0, 1.0);
        attenuation = ratio * ratio / (distance * distance + 1.0);
    }
    if light_type == LIGHT_SPOT {
        let cos_angle = dot(-l, normalize(light.direction_range.xyz));
        let inner_cos = light.spot_params.x;
        let outer_cos = light.spot_params.y;
        let spot_factor = clamp((cos_angle - outer_cos) / (inner_cos - outer_cos + 1e-7), 0.0, 1.0);
        attenuation *= spot_factor * spot_factor;
    }
    return vec4<f32>(l, attenuation);
}

// How much light comes to a place in the shadow map `map` (texture coordinates and a depth), which is a metre further
// off for each `per_metre`: e^(−fade · d) of it, d metres behind the first thing in the light's way. Over the texels,
// and by the weights, of model.wgsl's 3 × 3 taps.
fn fading(map: texture_depth_2d, coords: vec3<f32>, per_metre: f32) -> f32 {
    let size = vec2<i32>(textureDimensions(map));
    let at = coords.xy * vec2<f32>(size) - 0.5;
    let corner = floor(at);
    let part = at - corner;
    var light = 0.0;
    for (var y: i32 = 0; y < 4; y++) {
        for (var x: i32 = 0; x < 4; x++) {
            let texel = clamp(vec2<i32>(corner) + vec2<i32>(x - 1, y - 1), vec2<i32>(0), size - 1);
            var weight = 1.0;
            if x == 0 { weight = 1.0 - part.x; }
            if x == 3 { weight = part.x; }
            if y == 0 { weight *= 1.0 - part.y; }
            if y == 3 { weight *= part.y; }
            let behind = max(coords.z - textureLoad(map, texel, 0), 0.0);
            light += weight * exp(-look.fade * behind / max(per_metre, 1e-20));
        }
    }
    return light / 9.0;
}

// A place in the shadow map of the light `matrix`: its texture coordinates, its depth, and how much deeper a metre is
// (the light's matrices are orthographic, as sr_directional_light_matrix makes them). Outside the map that last is −1.
fn in_map(matrix: mat4x4<f32>, world_pos: vec3<f32>) -> vec4<f32> {
    let light_clip = matrix * vec4<f32>(world_pos, 1.0);
    let ndc = light_clip.xyz / light_clip.w;
    let coords = vec3<f32>(ndc.x * 0.5 + 0.5, -ndc.y * 0.5 + 0.5, ndc.z);
    if light_clip.w > 0.0 && all(coords >= vec3<f32>(0.0)) && all(coords <= vec3<f32>(1.0)) {
        return vec4<f32>(coords, length(vec3<f32>(matrix[0].z, matrix[1].z, matrix[2].z)));
    }
    return vec4<f32>(-1.0);
}

// How much of the first light comes to a place `depth` away from the camera: from the cascades when the pipeline was
// given some, else from the one shadow map (model.wgsl's first_shadow, but fading).
fn first_fading(world_pos: vec3<f32>, depth: f32) -> f32 {
    if cascades.splits.x < 0.0 {
        let at = in_map(shadow_uniforms.light_view_proj, world_pos);
        if at.w >= 0.0 {
            return fading(t_shadow_map, at.xyz, at.w);
        }
        return 1.0;
    }
    for (var i = 0u; i < 4u; i++) {
        if depth <= cascades.splits[i] {
            let at = in_map(cascades.matrices[i], world_pos);
            if at.w >= 0.0 {
                switch i {
                    case 0u: { return fading(t_cascade_0, at.xyz, at.w); }
                    case 1u: { return fading(t_cascade_1, at.xyz, at.w); }
                    case 2u: { return fading(t_cascade_2, at.xyz, at.w); }
                    default: { return fading(t_cascade_3, at.xyz, at.w); }
                }
            }
        }
    }
    return 1.0;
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

// How much of the light `light` comes to a place in the world, by its own tiles of the shadow atlas: fading, as
// `fading` has it, over the texels and by the weights of model.wgsl's own_shadow. A tile's depth z tells how far away
// from the light it is, w (the light's clip space has it), as z = a + b/w; where the light has no perspective, w is 1
// and a metre is as deep everywhere.
fn own_fading(light: GpuLight, world_pos: vec3<f32>) -> f32 {
    let found = in_tile(light, world_pos);
    if found.at.z < 0.0 {
        return 1.0;
    }
    let tile = shadow_tiles[found.tile];
    let by_row = transpose(tile.view_proj);
    let ahead = by_row[3].xyz;
    let flat_view = dot(ahead, ahead) == 0.0;
    let a = dot(by_row[2].xyz, ahead) / max(dot(ahead, ahead), 1e-20);
    let b = by_row[2].w - a * by_row[3].w;
    let w = dot(ahead, world_pos) + by_row[3].w;
    let away = length(world_pos - light.position_type.xyz);

    let size = vec2<f32>(textureDimensions(t_shadow_atlas));
    let first = vec2<i32>(round(tile.place.xy * size));
    let last = first + vec2<i32>(round(tile.place.zw * size)) - 1;
    let at = (tile.place.xy + found.at.xy * tile.place.zw) * size - 0.5;
    let corner = floor(at);
    let part = at - corner;
    var reaches = 0.0;
    for (var y: i32 = 0; y < 4; y++) {
        for (var x: i32 = 0; x < 4; x++) {
            let texel = clamp(vec2<i32>(corner) + vec2<i32>(x - 1, y - 1), first, last);
            var weight = 1.0;
            if x == 0 { weight = 1.0 - part.x; }
            if x == 3 { weight = part.x; }
            if y == 0 { weight *= 1.0 - part.y; }
            if y == 3 { weight *= part.y; }
            let depth = textureLoad(t_shadow_atlas, texel, 0);
            var behind = 0.0;
            if depth < min(found.at.z, 1.0) {
                if flat_view {
                    behind = (found.at.z - depth) / max(length(by_row[2].xyz), 1e-20);
                } else {
                    behind = away * (1.0 - b / (depth - a) / w);
                }
            }
            reaches += weight * exp(-look.fade * max(behind, 0.0));
        }
    }
    return reaches / 9.0;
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

// ── The light of single hairs (soorat 2.4.0: ADR 0002 #102) ─────────────────
//
// A hair is a fibre of glass with colour in it (Marschner and others, "Light Scattering from Human Hair Fibers", 2003;
// n = 1.55). Light leaves it in three ways, each around the whole hair at about the angle at which it came: thrown back
// at its surface (R: white), through it (TT: the bright rim of hair before a light), and thrown back at its far side
// (TRT: a second, coloured shine). The scales of a hair lie like tiles on a roof, 2 degrees askew, which turns the
// first light towards the root and the second towards the end: so on a head the first shine is seen a little nearer to
// the ends, and the second nearer to the roots. Around the hair the shares are the short formulas of Karis ("Physically
// Based Hair Shading in Unreal", 2016), but for how far light goes within it, which is worked out: a hair's `color` is
// what is left of white light that has gone straight through its middle. All of it together is within a tenth of what
// the geometry of such a fibre gives (scripts/oracle/gen_hair.py).

const FIBER_TILT: f32 = 0.035;
const FIBER_F0: f32 = 0.046520569;             // ((1 − n)/(1 + n))²

// How much a surface of glass throws back that light meets at an angle whose cosine is `x`.
fn thrown_back(x: f32) -> f32 {
    return FIBER_F0 + (1.0 - FIBER_F0) * pow(1.0 - clamp(x, 0.0, 1.0), 5.0);
}

// A bell of area 1 and width `width`.
fn bell(x: f32, width: f32) -> f32 {
    return exp(-0.5 * x * x / (width * width)) / (2.5066283 * width);
}

// What an angle between the light's and the eye's inclination makes of a fibre: the cosine of half of it, how the
// surface bends light that comes aslant (1/n′, by which a ray's distance from the middle shrinks), and how much longer
// the way through is.
struct Aslant {
    half_cos: f32,
    bend: f32,
    longer: f32,
}

fn aslant(sin_l: f32, sin_e: f32, cos_l: f32, cos_e: f32) -> Aslant {
    let half_cos = sqrt(clamp(0.5 + 0.5 * (cos_l * cos_e + sin_l * sin_e), 0.0, 1.0));
    let safe = max(half_cos, 0.01);
    return Aslant(half_cos, 1.0 / (1.19 / safe + 0.36 * safe), inverseSqrt(1.0 - (1.0 - half_cos * half_cos) / 2.4025));
}

// What goes through (TT) and what is thrown back inside (TRT) of light that leaves at the angle `cos_phi` around the
// hair from where it came, without how it is spread.
fn gone_through(a: Aslant, cos_phi: f32, color: vec3<f32>) -> vec3<f32> {
    let off_middle = (1.0 + a.bend * (0.6 - 0.8 * cos_phi)) * sqrt(max(0.5 + 0.5 * cos_phi, 0.0));
    let f = thrown_back(a.half_cos * sqrt(max(1.0 - off_middle * off_middle, 0.0)));
    let way = sqrt(max(1.0 - off_middle * off_middle * a.bend * a.bend, 0.0)) * a.longer;
    return (1.0 - f) * (1.0 - f) * pow(color, vec3<f32>(way));
}

fn gone_twice(a: Aslant, color: vec3<f32>) -> vec3<f32> {
    let f = thrown_back(a.half_cos * 0.5);
    let way = 2.0 * sqrt(1.0 - 0.75 * a.bend * a.bend) * a.longer;
    return (1.0 - f) * (1.0 - f) * f * pow(color, vec3<f32>(way));
}

// What a hair sends to the eye of light from one direction: the sines and cosines of how much the light's way and the
// eye's incline towards the hair's end, and the cosine of the angle between the two.
fn fiber_light(sin_l: f32, sin_e: f32, cos_l: f32, cos_e: f32, l_dot_e: f32, color: vec3<f32>) -> vec3<f32> {
    let a = aslant(sin_l, sin_e, cos_l, cos_e);
    let cos_phi = clamp((l_dot_e - sin_l * sin_e) / max(cos_l * cos_e, 1e-4), -1.0, 1.0);
    let sum = sin_l + sin_e;
    let first = bell(sum + 2.0 * FIBER_TILT, 2.0 * look.fiber) * 0.25 * sqrt(0.5 + 0.5 * cos_phi)
        * thrown_back(sqrt(max(0.5 + 0.5 * l_dot_e, 0.0)));
    let through = bell(sum - FIBER_TILT, look.fiber) * exp(-3.65 * cos_phi - 3.98);
    let second = bell(sum - 3.0 * FIBER_TILT, 4.0 * look.fiber) * exp(17.0 * cos_phi - 16.78);
    return look.shine_color * first + through * gone_through(a, cos_phi, color) + second * gone_twice(a, color);
}

// The map of all that is around, blurred over a cone around `d` about as wide as `spread` (radians) around the hair and
// `width` along it.
fn around(d: vec3<f32>, spread: f32, width: f32) -> vec3<f32> {
    let rough = sqrt(0.5 * sqrt(spread * width));
    return textureSampleLevel(t_prefiltered, s_prefiltered, d, min(rough, 1.0) * 4.0).rgb;
}

// The same light from all sides at once: for each of the three from the middle of where it comes from, the first from
// both sides of the eye. `across` is the unit vector across the hair on the eye's side, `beside` that across both.
fn fiber_sky(
    t: vec3<f32>,
    across: vec3<f32>,
    beside: vec3<f32>,
    sin_e: f32,
    cos_e: f32,
    color: vec3<f32>,
) -> vec3<f32> {
    let sin_1 = clamp(-sin_e - 2.0 * FIBER_TILT, -1.0, 1.0);
    let sin_2 = clamp(-sin_e + FIBER_TILT, -1.0, 1.0);
    let sin_3 = clamp(-sin_e + 3.0 * FIBER_TILT, -1.0, 1.0);
    let cos_1 = sqrt(1.0 - sin_1 * sin_1);
    let cos_2 = sqrt(1.0 - sin_2 * sin_2);
    let cos_3 = sqrt(1.0 - sin_3 * sin_3);
    let left = t * sin_1 + (across * 0.5 + beside * 0.8660254) * cos_1;
    let right = t * sin_1 + (across * 0.5 - beside * 0.8660254) * cos_1;
    // What is thrown back is what `thrown_back` gives on the average over all directions around the hair; of the rest,
    // twice as much of itself is lost to the other two.
    let a = aslant(-sin_e, sin_e, cos_e, cos_e);
    let first = FIBER_F0 + (1.0 - FIBER_F0) * exp(a.half_cos * (0.9 * a.half_cos - 4.6));
    let enters = (1.0 - first) * (1.0 - first);
    let through = enters * pow(color, vec3<f32>(a.longer));
    let second = enters * first * pow(color, vec3<f32>(2.0 * sqrt(1.0 - 0.75 * a.bend * a.bend) * a.longer));
    return look.shine_color * first * 0.5
            * (around(left, 0.6, 2.0 * look.fiber) + around(right, 0.6, 2.0 * look.fiber))
        + through * around(t * sin_2 - across * cos_2, 0.52, look.fiber)
        + second * around(t * sin_3 + across * cos_3, 0.24, 4.0 * look.fiber);
}

struct HairFragment {
    @location(0) color: vec4<f32>,
    @builtin(sample_mask) mask: u32,
}

// The nearest part of all ribbons, of those parts that are there.
@fragment
fn fs_hair_depth(in: HairVertex) -> @builtin(sample_mask) u32 {
    return kept(in.clip_position, in.hair, in.steep, in.cover, camera.picture.w, camera.turn.x);
}

// With t along the hair, l to the light and e to the eye:
// - its colour, color/π · sin(t, l): a hair straight across the light is as bright as a surface that faces it;
// - its shine, max(0, sin(t, l)·sin(t, e) − cos(t, l)·cos(t, e))^hardness: where the light leaves at the angle at which
// it
//   came, all around the hair.
//
// Where the look has a `fiber`, the share `shine` of the light is that of single hairs instead (fiber_light), and what
// is left of it that colour, for light that has gone through many.
//
// The light from all sides is the irradiance of the hair's four sides, on the average, which makes a white hair under a
// white sky as bright as the sky, as a white surface is. sin(t, l) over all directions gives the same light where it
// doesn't change within less than a right angle, but π times as much of it: Kajiya and Kay's hair has no dark side. So
// a sky made of lamps would be that much brighter on hair than the same sky as a map.
@fragment
fn fs_hair(in: HairVertex) -> HairFragment {
    // The depth alone doesn't say that this hair is what fs_hair_depth left here: something else can lie as deep.
    let mask = kept(in.clip_position, in.hair, in.steep, in.cover, camera.picture.w, camera.turn.x);
    if mask == 0u {
        discard;
    }
    let t = unit_or_zero(in.along);
    let e = normalize(camera.camera_pos.xyz - in.world_position);
    // By another multiplier than `kept`'s: with the same one, a row would keep just the hairs of one lightness.
    let own = f32((in.hair * 1376312589u) >> 8u) / 16777216.0;
    let color = mix(look.root_color, look.tip_color, clamp(in.down, 0.0, 1.0))
        * (1.0 + look.variation * (2.0 * own - 1.0));

    // Two directions across the hair and across each other.
    let a = unit_or_zero(cross(t, select(vec3<f32>(1.0, 0.0, 0.0), vec3<f32>(0.0, 1.0, 0.0), abs(t.x) > 0.7)));
    let b = cross(t, a);
    let sky = (textureSampleLevel(t_irradiance, s_irradiance, a, 0.0).rgb
        + textureSampleLevel(t_irradiance, s_irradiance, -a, 0.0).rgb
        + textureSampleLevel(t_irradiance, s_irradiance, b, 0.0).rgb
        + textureSampleLevel(t_irradiance, s_irradiance, -b, 0.0).rgb) * 0.25;
    let cos_e = dot(t, e);
    let sin_e = sqrt(max(1.0 - cos_e * cos_e, 0.0));
    let single = look.fiber > 0.0;
    var light = color * sky * light_array.ambient.a;
    if single {
        light *= 1.0 - look.shine;
        if light_array.ambient.a > 0.0 {
            let across = select(a, (e - t * cos_e) / max(sin_e, 1e-6), sin_e > 0.001);
            light += look.shine * light_array.ambient.a * fiber_sky(t, across, cross(t, across), cos_e, sin_e, color);
        }
    }
    let light_count = u32(light_array.light_count.x);
    for (var i = 0u; i < light_count && i < MAX_LIGHTS; i++) {
        let l = reaching(light_array.lights[i], in.world_position);
        let cos_l = dot(t, l.xyz);
        let sin_l = sqrt(max(1.0 - cos_l * cos_l, 0.0));
        var part = color / PI * sin_l;
        if single {
            part = (1.0 - look.shine) * part
                + look.shine * fiber_light(cos_l, cos_e, sin_l, sin_e, dot(l.xyz, e), color);
        } else {
            let mirrored = clamp(sin_l * sin_e - cos_l * cos_e, 0.0, 1.0);
            part += look.shine_color * look.shine * pow(mirrored, look.hardness);
        }
        part *= light_array.lights[i].color_intensity.rgb * light_array.lights[i].color_intensity.a * l.w;
        // A light with a tile of the shadow atlas has its shadow there. Without one the first light, when it is a
        // directional one, is what the shadow map is for.
        if light_array.lights[i].spot_params.z > 0.0 {
            part *= own_fading(light_array.lights[i], in.world_position);
        } else if i == 0u && light_array.lights[0].position_type.w == LIGHT_DIRECTIONAL {
            part *= first_fading(in.world_position, 1.0 / in.clip_position.w);
        }
        if i == 0u && light_array.lights[0].position_type.w == LIGHT_DIRECTIONAL {
            part *= sun_through_clouds(in.world_position);
        }
        light += part;
    }

    return HairFragment(vec4<f32>(min(light, vec3<f32>(LARGEST_HALF)), 1.0), mask);
}

// ── Shadow map ──────────────────────────────────────────────────────────────

struct HairShadowVertex {
    @builtin(position) clip_position: vec4<f32>,
    @location(0) @interpolate(linear) cover: f32,
    @location(1) @interpolate(flat) hair: u32,
    @location(2) @interpolate(flat) steep: u32,
}

@vertex
fn vs_hair_shadow(@builtin(vertex_index) vertex: u32, @builtin(instance_index) hair: u32) -> HairShadowVertex {
    let r = ribbon(vertex, hair, caster.light_view_proj, caster.model, caster.picture);
    return HairShadowVertex(r.clip_position, r.cover, hair, r.steep);
}

// A hair narrower than a texel shades just as many of them as it is broad.
@fragment
fn fs_hair_shadow(in: HairShadowVertex) {
    if kept(in.clip_position, in.hair, in.steep, in.cover, 1.0, 0u) == 0u {
        discard;
    }
}
