// Hair shader: rows of points, each row a hair, as ribbons that face whoever looks (soorat 2.3.0, Cyrius only: ADR 0002
// #95).
//
// - vs_hair: two triangles for each piece between two points of a hair. The points are read from a storage buffer, so
//   there are no vertex and no index buffers.
// - fs_hair_depth: which parts of the ribbons are there, and how far away. It comes first, so that fs_hair has only to
//   work out what is seen: most of a head's hairs lie behind others.
// - fs_hair: the light of hair (Kajiya and Kay, "Rendering Fur with Three Dimensional Textures", 1989) from the lights,
//   the shadow map or cascades and the light from all sides that model.wgsl has. Behind the first hair light fades and
//   doesn't stop.
// - vs_hair_shadow, fs_hair_shadow: the same ribbons for a shadow map, facing the light.
//
// **Thin hairs.** A hair is mostly narrower than a pixel. It is then drawn a pixel wide, and just that part of it is
// kept which it is really broad: `kept`.

const PI: f32 = 3.14159265358979323846;
const MAX_LIGHTS: u32 = 8u;

const LIGHT_DIRECTIONAL: f32 = 0.0;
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
}

struct GpuLight {
    position_type: vec4<f32>,
    direction_range: vec4<f32>,
    color_intensity: vec4<f32>,
    spot_params: vec4<f32>,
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
    _pad0: f32,
}

@group(0) @binding(0) var<uniform> camera: HairCameraUniforms;
@group(0) @binding(1) var<uniform> light_array: LightArrayUniforms;
@group(0) @binding(2) var<uniform> shadow_uniforms: ShadowUniforms;
@group(0) @binding(4) var<uniform> cascades: CascadeUniforms;
@group(0) @binding(5) var t_cascade_0: texture_depth_2d;
@group(0) @binding(6) var t_cascade_1: texture_depth_2d;
@group(0) @binding(7) var t_cascade_2: texture_depth_2d;
@group(0) @binding(8) var t_cascade_3: texture_depth_2d;

// The shadow map's own group 0.
@group(0) @binding(0) var<uniform> caster: HairCasterUniforms;

@group(1) @binding(0) var<storage, read> hair_rows: array<vec4<f32>>;     // x, y, z and how broad the hair is there
@group(1) @binding(1) var<uniform> look: HairLook;

@group(2) @binding(0) var t_shadow_map: texture_depth_2d;

@group(3) @binding(0) var t_irradiance: texture_cube<f32>;
@group(3) @binding(1) var s_irradiance: sampler;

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
// hair begins elsewhere, so that several in one pixel cover it together.
fn kept(position: vec4<f32>, hair: u32, steep: u32, cover: f32, samples: f32) -> u32 {
    let row = u32(select(position.x, position.y, steep == 1u));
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

struct HairFragment {
    @location(0) color: vec4<f32>,
    @builtin(sample_mask) mask: u32,
}

// The nearest part of all ribbons, of those parts that are there.
@fragment
fn fs_hair_depth(in: HairVertex) -> @builtin(sample_mask) u32 {
    return kept(in.clip_position, in.hair, in.steep, in.cover, camera.picture.w);
}

// With t along the hair, l to the light and e to the eye:
// - its colour, color/π · sin(t, l): a hair straight across the light is as bright as a surface that faces it;
// - its shine, max(0, sin(t, l)·sin(t, e) − cos(t, l)·cos(t, e))^hardness: where the light leaves at the angle at which
// it
//   came, all around the hair.
//
// The light from all sides is the irradiance of the hair's four sides, on the average, which makes a white hair under a
// white sky as bright as the sky, as a white surface is. sin(t, l) over all directions gives the same light where it
// doesn't change within less than a right angle, but π times as much of it: Kajiya and Kay's hair has no dark side. So
// a sky made of lamps would be that much brighter on hair than the same sky as a map.
@fragment
fn fs_hair(in: HairVertex) -> HairFragment {
    // The depth alone doesn't say that this hair is what fs_hair_depth left here: something else can lie as deep.
    let mask = kept(in.clip_position, in.hair, in.steep, in.cover, camera.picture.w);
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
    var light = color * sky * light_array.ambient.a;

    let cos_e = dot(t, e);
    let sin_e = sqrt(max(1.0 - cos_e * cos_e, 0.0));
    let light_count = u32(light_array.light_count.x);
    for (var i = 0u; i < light_count && i < MAX_LIGHTS; i++) {
        let l = reaching(light_array.lights[i], in.world_position);
        let cos_l = dot(t, l.xyz);
        let sin_l = sqrt(max(1.0 - cos_l * cos_l, 0.0));
        let mirrored = clamp(sin_l * sin_e - cos_l * cos_e, 0.0, 1.0);
        var part = color / PI * sin_l + look.shine_color * look.shine * pow(mirrored, look.hardness);
        part *= light_array.lights[i].color_intensity.rgb * light_array.lights[i].color_intensity.a * l.w;
        // The first light, when it is a directional one, is what the shadow map is for.
        if i == 0u && light_array.lights[0].position_type.w == LIGHT_DIRECTIONAL {
            part *= first_fading(in.world_position, 1.0 / in.clip_position.w);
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
    if kept(in.clip_position, in.hair, in.steep, in.cover, 1.0) == 0u {
        discard;
    }
}
