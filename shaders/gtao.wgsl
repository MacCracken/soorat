// Ambient occlusion from the horizons around each pixel: how much of the light from all sides gets to it (soorat 2.6.0,
// Cyrius only: ADR 0002 #106), after Jimenez, Wu, Pesce and Jarabo, "Practical Realtime Strategies for Accurate
// Indirect Occlusion" (2016).
//
// - fs_occlusion: for a few planes through the way to the eye, how far up the depths around the pixel reach on both
//   sides within the radius. Between those two horizons the sky is open, and how much of its light that is, by the
//   cosine to the normal, is an integral with an answer: no sampling of it, and so little noise.
// - fs_smooth: the mean over 4 × 4 pixels of one surface, over which the planes' directions are spread evenly; and from
//   a coarser picture the full one.

const PI: f32 = 3.14159265358979323846;

// 1 over how high above a surface, by its sine, something counts wholly.
const RISE: f32 = 16.0;

struct Gtao {
    ray: vec4<f32>,                // from a place in the picture to one before the camera: see place_of
    shift: vec2<f32>,
    horizon: f32,                  // sr_depth_scale's two numbers; without perspective the depth at 0 and metres a depth
    reach: f32,
    size: vec2<f32>,               // the picture's, in pixels
    radius: f32,                   // in metres
    strength: f32,
    pixels: f32,                   // how many pixels a metre is at one metre, or everywhere without perspective
    flat_rays: u32,                // 1: a camera without perspective
    slices: u32,
    steps: u32,
    coarse: u32,                   // 1, or 2: fs_occlusion's picture has half the pixels to each side
    frame: u32,
    _pad0: u32,
    _pad1: u32,
}

@group(0) @binding(0) var<uniform> gtao: Gtao;
@group(0) @binding(1) var t_depth: texture_depth_2d;
@group(0) @binding(2) var t_normal: texture_2d<f32>;
@group(0) @binding(3) var t_occlusion: texture_2d<f32>;    // fs_smooth's: what fs_occlusion made

@vertex
fn vs_main(@builtin(vertex_index) vertex: u32) -> @builtin(position) vec4<f32> {
    return vec4<f32>(f32(vertex / 2u) * 4.0 - 1.0, f32(vertex % 2u) * 4.0 - 1.0, 0.0, 1.0);
}

// The place before the camera (x right, y up, z to the eye) of the depth `depth` in the middle of the pixel `at`.
fn place_of(at: vec2<i32>, depth: f32) -> vec3<f32> {
    let ndc = ((vec2<f32>(at) + 0.5) / gtao.size * 2.0 - 1.0) * vec2<f32>(1.0, -1.0);
    if gtao.flat_rays == 1u {
        let away = (depth - gtao.horizon) * gtao.reach;
        return vec3<f32>(ndc * gtao.ray.xy + gtao.ray.zw * away + gtao.shift, -away);
    }
    let away = gtao.reach / (depth - gtao.horizon);
    return vec3<f32>((ndc * gtao.ray.xy + gtao.ray.zw) * away + gtao.shift, -away);
}

fn normal_at(at: vec2<i32>) -> vec3<f32> {
    let n = textureLoad(t_normal, at, 0).xyz * 2.0 - 1.0;
    return n * inverseSqrt(max(dot(n, n), 1e-12));
}

// An angle from its cosine, to within 0.0003 (a polynomial of Hastings' kind).
fn angle_of(x: f32) -> f32 {
    let a = min(abs(x), 1.0);
    let y = sqrt(1.0 - a) * (1.5707288 + a * (-0.2121144 + a * (0.0742610 - 0.0187293 * a)));
    return select(y, PI - y, x < 0.0);
}

// Which pixel of the full picture the pixel `at` of a coarser one looks at: another of its four in each frame.
fn looked_at(at: vec2<i32>) -> vec2<i32> {
    if gtao.coarse == 1u {
        return at;
    }
    let k = gtao.frame % 4u;
    return min(at * 2 + vec2<i32>(i32(k & 1u), i32((k ^ (k >> 1u)) & 1u)), vec2<i32>(gtao.size) - 1);
}

@fragment
fn fs_occlusion(@builtin(position) position: vec4<f32>) -> @location(0) vec4<f32> {
    let small = vec2<u32>(position.xy);
    let at = looked_at(vec2<i32>(small));
    let last = vec2<i32>(gtao.size) - 1;
    let depth = textureLoad(t_depth, at, 0);
    if depth >= 1.0 {
        return vec4<f32>(1.0);
    }
    let place = place_of(at, depth);
    let eye = select(normalize(-place), vec3<f32>(0.0, 0.0, 1.0), gtao.flat_rays == 1u);
    let normal = normal_at(at);

    // The radius in pixels; no more than a third of the picture, where something is close to the eye.
    let wide = gtao.radius * gtao.pixels / select(-place.z, 1.0, gtao.flat_rays == 1u);
    if wide < 1.0 {
        return vec4<f32>(1.0);
    }
    let reaches = min(wide, 0.33 * gtao.size.y);

    // Where the planes and the steps begin: 16 directions over 4 × 4 pixels (a magic square's order, so that
    // neighbours differ much) and four beginnings, moved on from frame to frame by the golden ratio and its like.
    let cell = small % 4u;
    let order = ((cell.x ^ cell.y) & 1u) * 8u + (cell.y & 1u) * 4u + (((cell.x ^ cell.y) >> 1u) & 1u) * 2u + (cell.y >> 1u);
    let turn = fract((f32(order) + 0.5) / 16.0 + f32(gtao.frame % 64u) * 0.61803399);
    let begin = fract(f32((cell.x + 2u * cell.y) % 4u) * 0.25 + 0.125 + f32(gtao.frame % 64u) * 0.75487767);

    var open = 0.0;
    for (var s = 0u; s < gtao.slices; s++) {
        let phi = (f32(s) + turn) * PI / f32(gtao.slices);
        let across = vec2<f32>(cos(phi), sin(phi));
        // The plane has the way to the eye and `across` in it; the normal's part in it leans by `lean` from the eye.
        let level = vec3<f32>(across, 0.0) - eye * dot(across, eye.xy);
        let axis = normalize(cross(level, eye));
        let in_plane = normal - axis * dot(normal, axis);
        let share = length(in_plane);
        let cos_lean = clamp(dot(in_plane, eye) / max(share, 1e-6), -1.0, 1.0);
        let lean = select(-1.0, 1.0, dot(level, in_plane) >= 0.0) * angle_of(cos_lean);

        for (var side = -1.0; side < 2.0; side += 2.0) {
            // The horizon begins where the surface itself ends, a right angle from its normal, and only rises.
            let least = cos(lean + side * 0.5 * PI);
            var highest = least;
            for (var i = 0u; i < gtao.steps; i++) {
                // Close together near the pixel, where small things count, and further apart towards the end.
                let t = (f32(i) + begin) / f32(gtao.steps);
                let off = max(t * t * reaches, f32(i) + 1.0);
                let q = at + vec2<i32>(round(across * vec2<f32>(side, -side) * off));
                if any(q < vec2<i32>(0)) || any(q > last) {
                    break;
                }
                let z = textureLoad(t_depth, q, 0);
                if z >= 1.0 {
                    continue;
                }
                let to_it = place_of(q, z) - place;
                let far = length(to_it);
                // Whole within half the radius, and less and less from there on. And whole from some 4 degrees above the
                // surface: the pixel it is in lies a little beside the plane, and by that an even surface that slants
                // would shade itself.
                let counts = clamp(2.0 - 2.0 * far / gtao.radius, 0.0, 1.0)
                    * clamp(RISE * dot(to_it, normal) / max(far, 1e-6), 0.0, 1.0);
                highest = max(highest, mix(least, dot(to_it, eye) / max(far, 1e-6), counts));
            }
            // The light that comes to the normal between the way to the eye and the horizon.
            let h = lean + clamp(side * angle_of(highest) - lean, -0.5 * PI, 0.5 * PI);
            open += share * 0.25 * (cos(lean) - cos(2.0 * h - lean) + 2.0 * h * sin(lean));
        }
    }
    return vec4<f32>(clamp(open / f32(gtao.slices), 0.0, 1.0));
}

@fragment
fn fs_smooth(@builtin(position) position: vec4<f32>) -> @location(0) vec4<f32> {
    let at = vec2<i32>(position.xy);
    let depth = textureLoad(t_depth, at, 0);
    if depth >= 1.0 {
        return vec4<f32>(1.0);
    }
    let place = place_of(at, depth);
    let normal = normal_at(at);
    let small = vec2<i32>(textureDimensions(t_occlusion)) - 1;
    // What lies off the surface by more than this is another one: a part of the radius, and some two pixels.
    let off = 0.05 * gtao.radius + select(0.002 * -place.z, 2.0 / gtao.pixels, gtao.flat_rays == 1u);
    // 4 × 4 pixels around this one: of a coarser picture those around its place in there.
    let first = select(at, (at - 1) >> vec2<u32>(1u), gtao.coarse == 2u) - 1;
    var sum = 0.0;
    var weight = 0.0;
    for (var i = 0; i < 16; i++) {
        let q = first + vec2<i32>(i % 4, i / 4);
        if any(q < vec2<i32>(0)) || any(q > small) {
            continue;
        }
        let from_there = looked_at(q);
        let z = textureLoad(t_depth, from_there, 0);
        if z >= 1.0 {
            continue;
        }
        let w = clamp(1.0 - abs(dot(place_of(from_there, z) - place, normal)) / off, 0.0, 1.0);
        sum += w * textureLoad(t_occlusion, q, 0).r;
        weight += w;
    }
    // Something too small to have any pixel of its own around it is open.
    let open = select(1.0, sum / max(weight, 1e-6), weight > 1e-3);
    return vec4<f32>(pow(open, gtao.strength));
}
