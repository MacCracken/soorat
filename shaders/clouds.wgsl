// Clouds with depth, seen from the ground (soorat 2.6.0, Cyrius only: ADR 0002 #109): a layer between two heights, as
// thick at each place as the cover map and a noise say, lit by the sun and the sky.
//
// **How dense a cloud is at a point is badal's formula** (its architecture/math.md, "Clouds as Bodies"), here as in the
// shadows that model.wgsl and hair.wgsl take from it, and as in a game that works out how much sun a place gets.
//
// - fs_march: in a picture of fewer pixels, along each pixel's ray through the layer in so many steps, never more. Where
//   a step lies is another place in each frame, and the picture that the frames before made is moved to where its clouds
//   are now: so a few steps do for many.
// - fs_lay: what came of it over the full picture, where no thing stands before the clouds.
//
// The light scattered towards the eye: each step's share of the sun's light, less what the cloud between it and the sun
// takes, by two lobes of Henyey and Greenstein's; and for light that is scattered many times the same again, half as
// much, twice as far in and less to the front, and once more (Wrenninge, Kulla and Lundqvist, "Oz: The Great and
// Volumetric", 2013).

const PI: f32 = 3.14159265358979323846;
const LARGEST_HALF: f32 = 65504.0;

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

struct CloudView {
    view_proj: mat4x4<f32>,        // what the camera sees
    before: mat4x4<f32>,           // and saw in the frame before
    eye: vec3<f32>,
    known: f32,                    // 1: there is a frame before
    ahead: vec3<f32>,              // the way it looks, of length 1
    _unused: f32,
    size: vec2<f32>,               // the picture's, in pixels
    small: vec2<f32>,              // and the smaller one's
    jitter: vec2<f32>,             // where in its pixels this frame looks, from their middle
    horizon: f32,                  // sr_depth_scale's two numbers
    reach: f32,
    gone: vec2<f32>,               // how far the wind has moved the clouds since the frame before
    frame: u32,
    coarse: u32,                   // how many pixels of the picture, each way, one of the smaller one is
}

@group(0) @binding(0) var<uniform> clouds: CloudUniforms;
@group(0) @binding(1) var<uniform> view: CloudView;
@group(0) @binding(2) var t_cloud_cover: texture_2d<f32>;
@group(0) @binding(3) var s_cloud_cover: sampler;
@group(0) @binding(4) var t_noise: texture_2d_array<f32>;
@group(0) @binding(5) var s_noise: sampler;
@group(0) @binding(6) var t_depth: texture_depth_2d;
@group(0) @binding(7) var t_light: texture_2d<f32>;      // the frame before's clouds, or for fs_lay this one's: their light,
@group(0) @binding(8) var s_light: sampler;              // and a: how much of what is behind them is seen
@group(0) @binding(9) var t_far: texture_2d<f32>;        // how long the way through the layer was to the thing that
                                                         // ended it, or 0 without one; and how many frames are in
                                                         // them: none where a thing stands before the clouds

@vertex
fn vs_main(@builtin(vertex_index) vertex: u32) -> @builtin(position) vec4<f32> {
    return vec4<f32>(f32(vertex / 2u) * 4.0 - 1.0, f32(vertex % 2u) * 4.0 - 1.0, 0.0, 1.0);
}

// The way from the eye through the place `uv` of the picture (0 to 1, down), of length 1: as sky.wgsl has it.
fn ray_at(uv: vec2<f32>) -> vec3<f32> {
    let x = uv.x * 2.0 - 1.0;
    let y = 1.0 - uv.y * 2.0;
    let by_row = transpose(view.view_proj);
    let middle = cross(by_row[0].xyz, by_row[1].xyz);
    let ray = middle - x * cross(by_row[3].xyz, by_row[1].xyz) + y * cross(by_row[3].xyz, by_row[0].xyz);
    return normalize(select(ray, -ray, dot(by_row[3].xyz, middle) < 0.0));
}

// Between which distances the ray `ray` is within the layer; none when the first isn't below the second.
fn within(ray: vec3<f32>) -> vec2<f32> {
    let low = clouds.base - view.eye.y;
    let high = clouds.top - view.eye.y;
    if abs(ray.y) < 1e-6 {
        return select(vec2<f32>(1.0, 0.0), vec2<f32>(0.0, clouds.reaches), low < 0.0 && high > 0.0);
    }
    let a = low / ray.y;
    let b = high / ray.y;
    return vec2<f32>(max(min(a, b), 0.0), min(max(a, b), clouds.reaches));
}

// How far along the ray `ray` the thing is that the picture's pixel `at` has.
fn thing_at(at: vec2<i32>, ray: vec3<f32>) -> f32 {
    let depth = textureLoad(t_depth, clamp(at, vec2<i32>(0), vec2<i32>(view.size) - 1), 0);
    if depth >= 1.0 {
        return 1e9;
    }
    return view.reach / (depth - view.horizon) / max(dot(ray, view.ahead), 1e-6);
}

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

// How much of its greatest width a cloud fills at the share h of its height.
fn cloud_profile(h: f32) -> f32 {
    switch clouds.shape {
        case CLOUD_SHEET: { return 1.0; }
        case CLOUD_DOME: { return 1.0 - h * h; }
        case CLOUD_ROLLS: { return 1.0 - h * h * h * h; }
        case CLOUD_WISP: { return 4.0 * h * (1.0 - h); }
        default: {
            let s = clamp(5.0 * h - 3.0, 0.0, 1.0);
            return 0.5 + 0.5 * s * s * (3.0 - 2.0 * s);
        }
    }
}

// The noise at a place, which the wind moves with the clouds: between two of its slices, which lie over one another.
fn noise_at(place: vec3<f32>) -> f32 {
    let at = vec3<f32>(place.x - clouds.drift.x, place.y, place.z - clouds.drift.y) / clouds.metres;
    let count = i32(textureNumLayers(t_noise));
    let level = at.y * f32(count) - 0.5;
    let below = floor(level);
    let i = ((i32(below) % count) + count) % count;
    let a = textureSampleLevel(t_noise, s_noise, at.xz, i, 0.0).r;
    let b = textureSampleLevel(t_noise, s_noise, at.xz, (i + 1) % count, 0.0).r;
    return mix(a, b, level - below);
}

// How much light a metre of cloud takes at a place within the layer. The noise counts as far as one sees, also where its
// grains are smaller than a pixel: each frame looks at another of them, and the mean of what is seen is what counts.
// With the mean of the cloud in place of it, all gaps would close: a hundredth of a dense cloud is dense.
fn extinction_at(place: vec3<f32>) -> f32 {
    let h = clamp((place.y - clouds.base) / (clouds.top - clouds.base), 0.0, 1.0);    // rounding may put it beside
    let c = cloud_cover(place.xz) * cloud_profile(h);
    if c <= 0.0 {
        return 0.0;
    }
    var full = c;
    if c < 1.0 && clouds.noise == 1u {
        let edge = min(0.125, 2.0 * min(c, 1.0 - c));
        full = clamp(0.5 + (noise_at(place) - (1.0 - c)) / edge, 0.0, 1.0);
    }
    return clouds.extinction * full;
}

// The optical depth between a place in the clouds and the sun: in light_steps pieces, the nearest the shortest.
fn depth_to_sun(place: vec3<f32>) -> f32 {
    if clouds.to_sun.y <= 0.0 {
        return 1e9;
    }
    let way = min((clouds.top - place.y) / clouds.to_sun.y, 1e6);
    let n = f32(clouds.light_steps);
    var depth = 0.0;
    for (var i = 0u; i < clouds.light_steps; i++) {
        let from_there = f32(i) * f32(i) / (n * n);
        let to_there = f32(i + 1u) * f32(i + 1u) / (n * n);
        let middle = place + clouds.to_sun * (way * 0.5 * (from_there + to_there));
        depth += extinction_at(middle) * way * (to_there - from_there);
    }
    return depth;
}

// The share of light that goes on in a direction whose cosine to its old one is c, for each steradian.
fn lobe(c: f32, g: f32) -> f32 {
    let d = 1.0 + g * g - 2.0 * g * c;
    return (1.0 - g * g) / (4.0 * PI * d * sqrt(d));
}

// The frame before's clouds between their pixels, by Catmull and Rom's spline, as taa.wgsl's `finished`: a mean of four
// would blur them a little more in each frame.
fn clouds_before(at: vec2<f32>) -> vec4<f32> {
    let base = floor(at - 0.5) + 0.5;
    let f = at - base;
    let w0 = f * (-0.5 + f * (1.0 - 0.5 * f));
    let w1 = 1.0 + f * f * (-2.5 + 1.5 * f);
    let w2 = f * (0.5 + f * (2.0 - 1.5 * f));
    let w3 = f * f * (-0.5 + 0.5 * f);
    let w12 = w1 + w2;
    let size = vec2<f32>(textureDimensions(t_light));
    let p0 = (base - 1.0) / size;
    let p12 = (base + w2 / w12) / size;
    let p3 = (base + 2.0) / size;
    let sum = textureSampleLevel(t_light, s_light, p12, 0.0) * (w12.x * w12.y)
        + textureSampleLevel(t_light, s_light, vec2<f32>(p0.x, p12.y), 0.0) * (w0.x * w12.y)
        + textureSampleLevel(t_light, s_light, vec2<f32>(p3.x, p12.y), 0.0) * (w3.x * w12.y)
        + textureSampleLevel(t_light, s_light, vec2<f32>(p12.x, p0.y), 0.0) * (w12.x * w0.y)
        + textureSampleLevel(t_light, s_light, vec2<f32>(p12.x, p3.y), 0.0) * (w12.x * w3.y);
    let all = w12.x * w12.y + (w0.x + w3.x) * w12.y + w12.x * (w0.y + w3.y);
    return clamp(sum / all, vec4<f32>(0.0), vec4<f32>(vec3<f32>(LARGEST_HALF), 1.0));
}

// Whether the clouds that the smaller picture has at `q` go for a way through the layer that a thing ends after `long`, or
// nothing does when `long` is 0: not where a thing stands before them, and not where a much nearer or further one ends
// them, as at the edge of a mountain in them.
fn goes_for(q: vec2<i32>, long: f32) -> bool {
    let there = textureLoad(t_far, q, 0);
    return there.g > 0.0 && there.r <= 1.5 * long && long <= 1.5 * there.r;
}

// What the frame before has at the place `at`, in pixels, for a way of the length `long`, and how many frames are in it;
// none where nothing there goes for it. Beside a thing, or the edge of one, it is only the mean of those next to the
// place that do: what the others have would come into the sky from there, a pixel further in each frame.
struct Before {
    light: vec4<f32>,
    frames: f32,
}

fn frame_before(at: vec2<f32>, long: f32) -> Before {
    let first = vec2<i32>(floor(at - 0.5));
    let f = at - 0.5 - floor(at - 0.5);
    let last = vec2<i32>(textureDimensions(t_far)) - 1;
    var all_go = true;
    var sum = vec4<f32>(0.0);
    var frames = 0.0;
    var weight = 0.0;
    for (var i = 0; i < 16; i++) {
        let o = vec2<i32>(i % 4, i / 4) - 1;
        let q = clamp(first + o, vec2<i32>(0), last);
        if !goes_for(q, long) {
            all_go = false;
            continue;
        }
        if all(o >= vec2<i32>(0)) && all(o <= vec2<i32>(1)) {
            let w = select(1.0 - f.x, f.x, o.x == 1) * select(1.0 - f.y, f.y, o.y == 1);
            sum += w * textureLoad(t_light, q, 0);
            frames += w * textureLoad(t_far, q, 0).g;
            weight += w;
        }
    }
    if weight < 1e-3 {
        return Before(vec4<f32>(0.0), 0.0);
    }
    if all_go {
        return Before(clouds_before(at), frames / weight);
    }
    return Before(sum / weight, frames / weight);
}

// c as the picture can hold it, rounded up or down as often as it is near to either: taa.wgsl says why.
fn stored(c: vec4<f32>, position: vec4<f32>) -> vec4<f32> {
    let n = u32(position.x) * 3242174889u + u32(position.y) * 2447445414u + view.frame * 2654435769u;
    let threshold = 1024u + (((n ^ (n >> 15u)) * 2246822519u) >> 16u) * 6144u / 65536u;
    return bitcast<vec4<f32>>((bitcast<vec4<u32>>(c) + threshold) & vec4<u32>(0xFFFFE000u));
}

struct Marched {
    @location(0) light: vec4<f32>,
    @location(1) far: vec4<f32>,
}

@fragment
fn fs_march(@builtin(position) position: vec4<f32>) -> Marched {
    let corner = vec2<i32>(position.xy) * i32(view.coarse);
    let ray = ray_at((position.xy + view.jitter) / view.small);
    var span = within(ray);
    // The furthest thing in the pixel, of all that the full picture has there: clouds go up to it. When all of it is nearer
    // than they are, there is nothing to do.
    let side = i32(view.coarse);
    var thing = 0.0;
    for (var i = 0; i < side * side; i++) {
        thing = max(thing, thing_at(corner + vec2<i32>(i % side, i / side), ray));
    }
    var out = Marched(vec4<f32>(0.0, 0.0, 0.0, 1.0), vec4<f32>(0.0));
    if thing <= span.x || clouds.extinction <= 0.0 {
        return out;
    }
    span.y = min(span.y, thing);
    if span.y <= span.x {
        return out;
    }
    out.far = vec4<f32>(select(0.0, span.y - span.x, span.y == thing), 1.0, 0.0, 0.0);

    // Each pixel of a few has another beginning, and another one in each frame.
    let pattern = fract(52.9829189 * fract(dot(floor(position.xy), vec2<f32>(0.06711056, 0.00583715))));
    let begin = fract(pattern + f32(view.frame % 1024u) * 0.61803399);
    let long = (span.y - span.x) / f32(clouds.steps);
    let c = dot(ray, clouds.to_sun);
    // The phase function's three turns of scattering.
    let p = vec3<f32>(
        mix(lobe(c, 0.8), lobe(c, -0.3), 0.3),
        mix(lobe(c, 0.4), lobe(c, -0.15), 0.3),
        mix(lobe(c, 0.2), lobe(c, -0.075), 0.3),
    );
    var light = vec3<f32>(0.0);
    var through = 1.0;
    var shown = 0.0;
    var far = 0.0;
    var weight = 0.0;
    for (var i = 0u; i < clouds.steps; i++) {
        let t = span.x + (f32(i) + begin) * long;
        let place = view.eye + ray * t;
        let taken = extinction_at(place) * long;
        if taken <= 0.0 {
            continue;
        }
        let over = depth_to_sun(place);
        let sun = clouds.sun * (p.x * exp(-over) + 0.5 * p.y * exp(-0.5 * over) + 0.25 * p.z * exp(-0.25 * over));
        // The sky is brighter above than below.
        let h = (place.y - clouds.base) / (clouds.top - clouds.base);
        var stays = through * (1.0 - exp(-taken));
        through -= stays;
        if through < 0.005 {
            stays += through;
            through = 0.0;
        }
        // They fade towards the end of what is drawn, and hide what is behind them all the same: a dense cloud whose parts
        // let more through there would stay dense until the very end.
        let seen = stays * (1.0 - smoothstep(0.5, 1.0, t / clouds.reaches));
        light += seen * (sun + clouds.sky * (0.5 + 0.5 * h));
        shown += seen;
        far += stays * t;
        weight += stays;
        if through == 0.0 {
            break;
        }
    }
    far = select(0.5 * (span.x + span.y), far / max(weight, 1e-9), weight > 1e-6);
    out.light = vec4<f32>(min(light, vec3<f32>(LARGEST_HALF)), 1.0 - shown);

    // What the frames before have there: the cloud was where the wind hadn't yet moved it from.
    if view.known == 1.0 {
        let middle = view.eye + ray_at(position.xy / view.small) * far;
        let was = view.before * vec4<f32>(middle - vec3<f32>(view.gone.x, 0.0, view.gone.y), 1.0);
        let at = (was.xy / was.w * vec2<f32>(0.5, -0.5) + 0.5) * view.small;
        if was.w > 0.0 && all(at >= vec2<f32>(0.0)) && all(at <= vec2<f32>(textureDimensions(t_far))) {
            let known = frame_before(at, out.far.r);
            let count = min(known.frames + 1.0, 16.0);
            out.light = stored(mix(known.light, out.light, 1.0 / count), position);
            out.far.g = count;
        }
    }
    return out;
}

@fragment
fn fs_lay(@builtin(position) position: vec4<f32>) -> @location(0) vec4<f32> {
    let uv = position.xy / view.size;
    let ray = ray_at(uv);
    let span = within(ray);
    let end = min(span.y, thing_at(vec2<i32>(position.xy), ray));
    if clouds.extinction <= 0.0 || end <= span.x {
        discard;
    }
    let long = select(0.0, end - span.x, end < span.y);
    // Between those of the four pixels around it whose clouds go for this pixel's way. Where none of them does, as on
    // something narrow that stands in the clouds, all around them that have clouds, each as thick as it would be over this
    // pixel's way if it were even: by Beer's law, and the nearer in length the better.
    let at = uv * view.small - 0.5;
    let first = vec2<i32>(floor(at));
    let f = at - floor(at);
    let last = vec2<i32>(textureDimensions(t_far)) - 1;
    var sum = vec4<f32>(0.0);
    var weight = 0.0;
    for (var i = 0; i < 4; i++) {
        let q = clamp(first + vec2<i32>(i % 2, i / 2), vec2<i32>(0), last);
        let w = select(1.0 - f.x, f.x, i % 2 == 1) * select(1.0 - f.y, f.y, i / 2 == 1);
        if goes_for(q, long) {
            sum += w * textureLoad(t_light, q, 0);
            weight += w;
        }
    }
    if weight < 1e-3 {
        sum = vec4<f32>(0.0);
        weight = 0.0;
        for (var i = 0; i < 16; i++) {
            let q = clamp(first + vec2<i32>(i % 4, i / 4) - 1, vec2<i32>(0), last);
            let there = textureLoad(t_far, q, 0);
            if there.g > 0.0 {
                let part = (end - span.x) / max(select(there.r, span.y - span.x, there.r == 0.0), 1e-3);
                let here = textureLoad(t_light, q, 0);
                let seen = pow(max(here.a, 0.005), part);
                let w = 1.0 / (1.0 + 16.0 * abs(log(part)));
                sum += w * vec4<f32>(here.rgb * (1.0 - seen) / max(1.0 - here.a, 1e-3), seen);
                weight += w;
            }
        }
    }
    if weight <= 0.0 {
        discard;
    }
    return sum / weight;
}
