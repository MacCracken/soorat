// Decal shader: pictures on whatever is there (soorat 2.6.0, Cyrius only: ADR 0002 #107).
//
// This text goes behind model.wgsl's, in one module with it (src/decal.cyr), for its lights, shadows and the light from
// all sides.
//
// - vs_decal: the far sides of each decal's box, so that a camera inside of it sees it as well.
// - fs_decal: where in the box what is already drawn there lies, by its depth; what the picture has at that place; and
//   its light. What comes out is added to the picture and what is there is multiplied, both in one step:
//   new = light + there · what is left.
//
// Places are worked out from a point before the camera and not from the world's middle: how one pixel's place differs
// from the next one's is what says which way a surface faces, and a kilometre out 32 bits of a place have no room for
// that.

const DECAL_COLOR: u32 = 1u;
const DECAL_NORMAL: u32 = 2u;
const DECAL_ROUGHNESS: u32 = 4u;
const DECAL_MIRRORED: u32 = 8u;

struct Decal {
    to_world_0: vec4<f32>,         // the box' matrix, by rows
    to_world_1: vec4<f32>,
    to_world_2: vec4<f32>,
    to_box_0: vec4<f32>,           // and its inverse
    to_box_1: vec4<f32>,
    to_box_2: vec4<f32>,
    place: vec4<f32>,              // its part of the pictures: u and v of the upper left corner and of the lower right
    color: vec4<f32>,
    strength: f32,
    roughness: f32,
    metallic: f32,
    normal_scale: f32,
    steepest: f32,                 // the cosine of the angle between the surface and the box at which it is gone
    parts: u32,                    // DECAL_*
    _pad0: u32,
    _pad1: u32,
}

struct DecalView {
    view_proj: mat4x4<f32>,
    back: mat4x4<f32>,             // from the picture to places as seen from `origin`
    right: vec4<f32>,              // the camera's axes, in the world
    up: vec4<f32>,
    to_eye: vec4<f32>,
    eye: vec4<f32>,                // where it is, from `origin`; w 1: it has perspective
    origin: vec4<f32>,             // a place near the camera, in the world
    size: vec2<f32>,               // the picture's, in pixels
    normals: f32,                  // 1: there is a picture of the normals
    normal_parts: f32,             // how many numbers the decals' normal picture has, 3 or 2; 0: there is none
}

@group(1) @binding(0) var<storage, read> decals: array<Decal>;
@group(1) @binding(1) var<uniform> decal_view: DecalView;
@group(1) @binding(2) var t_decal_color: texture_2d<f32>;
@group(1) @binding(3) var t_decal_normal: texture_2d<f32>;
@group(1) @binding(4) var t_decal_rough: texture_2d<f32>;
@group(1) @binding(5) var s_decal: sampler;
@group(1) @binding(6) var t_scene_depth: texture_depth_2d;
@group(1) @binding(7) var t_scene_normal: texture_2d<f32>;

struct DecalVertex {
    @builtin(position) clip_position: vec4<f32>,
    @location(0) @interpolate(flat) decal: u32,
}

// The corners of a cube's twelve triangles, each corner three bits (x, y, z): counter-clockwise from outside.
const CORNERS: array<u32, 36> = array<u32, 36>(
    0u, 4u, 6u, 0u, 6u, 2u,        // −X: corner bits are 1 x, 2 y, 4 z
    1u, 3u, 7u, 1u, 7u, 5u,        // +X
    0u, 1u, 5u, 0u, 5u, 4u,        // −Y
    2u, 6u, 7u, 2u, 7u, 3u,        // +Y
    0u, 2u, 3u, 0u, 3u, 1u,        // −Z
    4u, 5u, 7u, 4u, 7u, 6u,        // +Z
);

@vertex
fn vs_decal(@builtin(vertex_index) vertex: u32, @builtin(instance_index) decal: u32) -> DecalVertex {
    // A mirrored box has its corners the other way round.
    var k = vertex;
    if (decals[decal].parts & DECAL_MIRRORED) != 0u {
        k = vertex / 3u * 3u + 2u - vertex % 3u;
    }
    var corners = CORNERS;
    let c = corners[k];
    let in_box = vec4<f32>(f32(c & 1u) - 0.5, f32((c >> 1u) & 1u) - 0.5, f32(c >> 2u) - 0.5, 1.0);
    let world = vec3<f32>(
        dot(decals[decal].to_world_0, in_box),
        dot(decals[decal].to_world_1, in_box),
        dot(decals[decal].to_world_2, in_box),
    );
    var clip = decal_view.view_proj * vec4<f32>(world, 1.0);
    // A box that reaches past the end of what is drawn would lose its far sides there, and with them all of the decal.
    // So all of its corners go to that end.
    let by_row = transpose(decal_view.view_proj);
    let past = by_row[2] - by_row[3];
    let corner = vec3<f32>(
        dot(past.xyz, vec3<f32>(decals[decal].to_world_0.x, decals[decal].to_world_1.x, decals[decal].to_world_2.x)),
        dot(past.xyz, vec3<f32>(decals[decal].to_world_0.y, decals[decal].to_world_1.y, decals[decal].to_world_2.y)),
        dot(past.xyz, vec3<f32>(decals[decal].to_world_0.z, decals[decal].to_world_1.z, decals[decal].to_world_2.z)),
    );
    let middle = vec3<f32>(decals[decal].to_world_0.w, decals[decal].to_world_1.w, decals[decal].to_world_2.w);
    if dot(past, vec4<f32>(middle, 1.0)) + 0.5 * dot(abs(corner), vec3<f32>(1.0)) >= 0.0 {
        clip.z = clip.w;
    }
    return DecalVertex(clip, decal);
}

// Where what the pixel `at` shows is, from decal_view.origin; and how far before the camera (clip space's w).
fn seen_at(at: vec2<i32>, depth: f32) -> vec4<f32> {
    let ndc = ((vec2<f32>(at) + 0.5) / decal_view.size * 2.0 - 1.0) * vec2<f32>(1.0, -1.0);
    let place = decal_view.back * vec4<f32>(ndc, depth, 1.0);
    return vec4<f32>(place.xyz, 1.0) / place.w;
}

// x made as long as 1, or 0 where it has no length.
fn unit(x: vec3<f32>) -> vec3<f32> {
    return x * inverseSqrt(max(dot(x, x), 1e-30));
}

// How the place changes from the pixel `at` to the next one along `step`: by the neighbour on that side or the other,
// whichever is as far away as this one is, for the other is something else.
fn change(at: vec2<i32>, step: vec2<i32>, depth: f32, place: vec3<f32>) -> vec3<f32> {
    let last = vec2<i32>(decal_view.size) - 1;
    let ahead = min(at + step, last);
    let behind = max(at - step, vec2<i32>(0));
    let z1 = textureLoad(t_scene_depth, ahead, 0);
    let z0 = textureLoad(t_scene_depth, behind, 0);
    if (abs(z1 - depth) <= abs(z0 - depth) && any(ahead != at)) || all(behind == at) {
        return seen_at(ahead, z1).xyz - place;
    }
    return place - seen_at(behind, z0).xyz;
}

fn brightness(c: vec3<f32>) -> f32 {
    return dot(c, vec3<f32>(0.2126, 0.7152, 0.0722));
}

// The light that a white, matt surface at `at` with the normal n sends back.
fn white_light(at: Place, n: vec3<f32>, v: vec3<f32>, open: f32) -> f32 {
    let s = Surface(n, v, max(dot(n, v), 0.001), vec3<f32>(0.0), vec3<f32>(1.0), 0.0, 1.0);
    let sky = textureSampleLevel(t_irradiance, s_irradiance, n, 0.0).rgb * light_array.ambient.a * open;
    return brightness(lamp_light(at, s) + sky);
}

@fragment
fn fs_decal(in: DecalVertex) -> @location(0) vec4<f32> {
    let d = decals[in.decal];
    let at = vec2<i32>(in.clip_position.xy);
    let depth = textureLoad(t_scene_depth, at, 0);
    let seen = seen_at(at, depth);
    let place = seen.xyz;
    let middle = vec3<f32>(d.to_world_0.w, d.to_world_1.w, d.to_world_2.w);
    let from_middle = place + (decal_view.origin.xyz - middle);
    let in_box = vec3<f32>(
        dot(d.to_box_0.xyz, from_middle),
        dot(d.to_box_1.xyz, from_middle),
        dot(d.to_box_2.xyz, from_middle),
    );
    if depth >= 1.0 || any(abs(in_box) > vec3<f32>(0.5)) {
        discard;
    }

    // Which way the surface faces: by the pixels beside this one, and by the picture of the normals where there is one.
    let dpx = change(at, vec2<i32>(1, 0), depth, place);
    let dpy = change(at, vec2<i32>(0, 1), depth, place);
    let to_eye = select(decal_view.to_eye.xyz, decal_view.eye.xyz - place, decal_view.eye.w == 1.0);
    let v = normalize(to_eye);
    let plane = normalize(cross(dpy, dpx));
    var facing = plane;
    if decal_view.normals == 1.0 {
        let n = textureLoad(t_scene_normal, at, 0).xyz * 2.0 - 1.0;
        facing = normalize(decal_view.right.xyz * n.x + decal_view.up.xyz * n.y + decal_view.to_eye.xyz * n.z);
    }

    // The picture is seen from above the box: u along its x, v along its z. Along steep sides it would be drawn out.
    let above = normalize(d.to_box_1.xyz);
    let fades = clamp((dot(plane, above) - d.steepest) / clamp(1.0 - d.steepest, 1e-4, 0.125), 0.0, 1.0);
    let strength = clamp(d.strength, 0.0, 1.0) * fades;
    if strength <= 0.0 {
        discard;
    }
    let across = d.place.zw - d.place.xy;
    let uv = d.place.xy + (in_box.xz + 0.5) * across;
    let dux = vec2<f32>(dot(d.to_box_0.xyz, dpx), dot(d.to_box_2.xyz, dpx)) * across;
    let duy = vec2<f32>(dot(d.to_box_0.xyz, dpy), dot(d.to_box_2.xyz, dpy)) * across;
    let color_texel = textureSampleGrad(t_decal_color, s_decal, uv, dux, duy);
    let normal_texel = textureSampleGrad(t_decal_normal, s_decal, uv, dux, duy);
    let rough_texel = textureSampleGrad(t_decal_rough, s_decal, uv, dux, duy);

    // Its bumps: x along the box' x, and y against its z, which is up in the picture; the other way where the decal has
    // its part of the picture from right to left or from below.
    var n = facing;
    let bumpy = (d.parts & DECAL_NORMAL) != 0u && decal_view.normal_parts > 0.0;
    if bumpy {
        var bump = normal_texel.xyz * 2.0 - 1.0;
        if decal_view.normal_parts == 2.0 {
            bump.z = sqrt(max(1.0 - dot(bump.xy, bump.xy), 0.0));
        }
        bump = vec3<f32>(select(bump.xy, -bump.xy, across < vec2<f32>(0.0)), bump.z);
        let along_x = vec3<f32>(d.to_world_0.x, d.to_world_1.x, d.to_world_2.x);
        let along_z = vec3<f32>(d.to_world_0.z, d.to_world_1.z, d.to_world_2.z);
        let t = unit(along_x - facing * dot(along_x, facing));
        let b = unit(along_z - facing * dot(along_z, facing));
        n = normalize(t * (bump.x * d.normal_scale * strength) - b * (bump.y * d.normal_scale * strength)
            + facing * bump.z);
    }

    let world = decal_view.origin.xyz + place;
    let lies = Place(world, shadow_uniforms.light_view_proj * vec4<f32>(world, 1.0), seen.w, facing, plane);
    let open = open_at(in.clip_position);
    var light = vec3<f32>(0.0);
    var left = 1.0;
    let roughness = max(d.roughness * select(1.0, rough_texel.g, (d.parts & DECAL_ROUGHNESS) != 0u), 0.04);
    let covers = select(0.0, clamp(color_texel.a * d.color.a, 0.0, 1.0) * strength, (d.parts & DECAL_COLOR) != 0u);
    if bumpy && covers < 1.0 {
        // What is below isn't known but for how bright it is: it is as much brighter as white would be. Where there is no
        // light it stays as it is, for it glows by itself.
        let was = white_light(lies, facing, v, open);
        left = select(1.0, clamp(white_light(lies, n, v, open) / was, 0.0, 4.0), was > 0.0);
    }
    let n_dot_v = max(dot(n, v), 0.001);
    let r = reflect(-v, n);
    let prefiltered = textureSampleLevel(t_prefiltered, s_prefiltered, r, roughness * 4.0).rgb;
    let brdf = textureSampleLevel(t_brdf_lut, s_brdf_lut, vec2<f32>(n_dot_v, roughness), 0.0).rg;
    let irradiance = textureSampleLevel(t_irradiance, s_irradiance, n, 0.0).rgb;
    if covers > 0.0 {
        let albedo = color_texel.rgb * d.color.rgb;
        let metallic = d.metallic * select(1.0, rough_texel.b, (d.parts & DECAL_ROUGHNESS) != 0u);
        let s = Surface(n, v, n_dot_v, mix(vec3<f32>(0.04), albedo, metallic), albedo, metallic, roughness);
        light = covers * (lamp_light(lies, s) + sky_light(s, irradiance, prefiltered, brdf, open));
        left *= 1.0 - covers;
    } else if (d.parts & (DECAL_COLOR | DECAL_ROUGHNESS)) == DECAL_ROUGHNESS {
        // A wet film: only its shine, and what that throws back doesn't get to what is below.
        let s = Surface(n, v, n_dot_v, vec3<f32>(0.04), vec3<f32>(0.0), 0.0, roughness);
        light = strength * (lamp_light(lies, s) + sky_light(s, irradiance, prefiltered, brdf, open));
        left *= 1.0 - strength * brightness(fresnel_schlick_roughness(s.f0, n_dot_v, roughness));
    }
    return vec4<f32>(min(light, vec3<f32>(LARGEST_HALF)), left);
}
