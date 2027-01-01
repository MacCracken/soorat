// Temporal anti-aliasing: the frames of a moving picture, each looked at from a little beside the last one, made into
// one without steps and crawling edges (soorat 2.6.0, Cyrius only: ADR 0002 #105).
//
// For each pixel: which way what is there has moved since the frame before (motion.wgsl's and hair_motion.wgsl's
// picture, or for what stands still the camera's own movement, by its depth); what the finished picture had at that
// place; and the mean of both, where this frame counts as much as each of the up to 16 before it.
//
// What the finished picture had is let go in three ways. Where it wasn't yet seen (past the picture's edge, or hidden
// by something nearer) it has no part. Where the colours have changed it is brought back to what this frame has around
// the pixel. And it is forgotten when the caller says so.
//
// **Things thinner than a pixel.** A wire is in one frame's sample and not in the next four, and what such a frame has
// around the pixel doesn't know of it. So each pixel also keeps by how much its samples vary, and what varies so isn't
// taken for a change. What counts is a sample that jumps and the next one that jumps back: a wire is hit and missed
// again, while a shadow that goes by, one bar of a railing's after the other, stays for a few frames each. It works best
// while the camera stands still; while it turns, a wire a quarter of a pixel broad keeps half its light. When the camera
// moves sideways, near things pass in front of far ones, which looks the same for a few frames and would leave a trail:
// so it counts for less, the faster something near would pass there, and such a wire all but goes.
//
// What can't be told from a wire is what is there for one single frame, over and over: of a light that flashes so three
// quarters show, and a quarter lasts on; and bars that go by so fast leave up to a third.

struct Resolve {
    back: mat4x4<f32>,             // from this frame's picture to clip space of the frame before (sr_reprojection)
    jitter: vec2<f32>,             // by how much this frame's picture is moved, in pixels
    size: vec2<f32>,               // the picture's, in pixels
    horizon: f32,                  // sr_depth_scale's two numbers
    reach: f32,
    most: f32,                     // the frames that count at the most
    known: f32,                    // 1: there is a frame before
    frame: u32,                    // this frame's number
    _pad0: u32,
    _pad1: u32,
    _pad2: u32,
}

@group(0) @binding(0) var<uniform> resolve: Resolve;
@group(0) @binding(1) var t_now: texture_2d<f32>;
@group(0) @binding(2) var t_depth: texture_depth_2d;
@group(0) @binding(3) var t_motion: texture_2d<f32>;
@group(0) @binding(4) var t_history: texture_2d<f32>;    // a: how many frames are in it
@group(0) @binding(5) var s_even: sampler;
@group(0) @binding(6) var t_away: texture_2d<f32>;       // how far away each pixel was, how much its samples vary, the
                                                         // largest jump back that is in that, and the last sample;
                                                         // the signs of the two in the middle: see `jumped`

const LARGEST_HALF: f32 = 65504.0;

// How much nearer than it should be, as a part of that, may have been seen at a place for it to count as the same one.
const SAME: f32 = 0.03125;

// How many times the colours' spread around a pixel the finished one may be off their mean.
const WIDE: f32 = 1.25;

// The frames that count where the picture moves by a pixel or more from one to the next: each reads the finished picture
// between its pixels, which blurs it a little.
const MOST_MOVING: f32 = 5.0;

// How many jumps back as large as the largest make that a pixel's samples vary: from the first number on they do a
// little, and from the second on as much as the jumps say.
const ONCE: f32 = 1.2;
const AGAIN: f32 = 1.7;

// The depth of something near, as a part of the horizon's: 50 times as far away as the nearest that is drawn.
const NEAR: f32 = 0.98;

@vertex
fn vs_main(@builtin(vertex_index) vertex: u32) -> @builtin(position) vec4<f32> {
    return vec4<f32>(f32(vertex / 2u) * 4.0 - 1.0, f32(vertex % 2u) * 4.0 - 1.0, 0.0, 1.0);
}

// Colours are averaged as a tone map shows them, 0 to 1, or a single bright point would outweigh all around it.
fn shown(c: vec3<f32>) -> vec3<f32> {
    return c / (1.0 + max(c.r, max(c.g, c.b)));
}

fn light_of(s: vec3<f32>) -> vec3<f32> {
    return s / max(1.0 - max(s.r, max(s.g, s.b)), 1.0 / 65536.0);
}

// Brightness and two differences of colour: along these axes the colours around a pixel lie closest together.
fn to_axes(c: vec3<f32>) -> vec3<f32> {
    return vec3<f32>(dot(c, vec3<f32>(0.25, 0.5, 0.25)), 0.5 * (c.r - c.b), dot(c, vec3<f32>(-0.25, 0.5, -0.25)));
}

fn from_axes(a: vec3<f32>) -> vec3<f32> {
    return vec3<f32>(a.x - a.z + a.y, a.x + a.z, a.x - a.z - a.y);
}

// A colour that is none (not a number, or below 0) would stay in the picture for ever.
fn sound(c: vec3<f32>) -> vec3<f32> {
    return select(vec3<f32>(0.0), min(c, vec3<f32>(LARGEST_HALF)), c >= vec3<f32>(0.0));
}

// c as the picture can hold it: 16-bit floats, which have 13 binary digits less. Many cards cut those off when they
// store, and cut from one frame to the next the picture would get darker and darker; rounded to the nearest it would
// stop short of a colour that it comes to in small steps. So each is rounded up or down as often as it is near to
// either, by a threshold that changes from pixel to pixel and from frame to frame; what is within an eighth of a step
// goes to the nearest, so that an even colour stays one.
fn stored(c: vec3<f32>, position: vec4<f32>) -> vec3<f32> {
    let n = u32(position.x) * 3242174889u + u32(position.y) * 2447445414u + resolve.frame * 2654435769u;
    let threshold = 1024u + (((n ^ (n >> 15u)) * 2246822519u) >> 16u) * 6144u / 65536u;
    return bitcast<vec3<f32>>((bitcast<vec3<u32>>(c) + threshold) & vec3<u32>(0xFFFFE000u));
}

// How far away something of the depth `depth` is. Without perspective a depth is a distance already; what counts is how
// many times as far one thing is as another.
fn away_of(depth: f32) -> f32 {
    if depth >= 1.0 {
        return LARGEST_HALF;
    }
    if resolve.reach == 0.0 {
        return 1.0 + 1024.0 * depth;
    }
    return clamp(resolve.reach / (depth - resolve.horizon), 0.0, LARGEST_HALF);
}

// The finished picture between its pixels, by Catmull and Rom's spline, which keeps it sharp where a mean of four
// pixels would blur it a little more in each frame. Five looks at it do: the corners count for next to nothing.
fn finished(at: vec2<f32>) -> vec3<f32> {
    let base = floor(at - 0.5) + 0.5;
    let f = at - base;
    let w0 = f * (-0.5 + f * (1.0 - 0.5 * f));
    let w1 = 1.0 + f * f * (-2.5 + 1.5 * f);
    let w2 = f * (0.5 + f * (2.0 - 1.5 * f));
    let w3 = f * f * (-0.5 + 0.5 * f);
    let w12 = w1 + w2;
    let p0 = (base - 1.0) / resolve.size;
    let p12 = (base + w2 / w12) / resolve.size;
    let p3 = (base + 2.0) / resolve.size;
    let sum = vec4<f32>(textureSampleLevel(t_history, s_even, p12, 0.0).rgb, 1.0) * (w12.x * w12.y)
        + vec4<f32>(textureSampleLevel(t_history, s_even, vec2<f32>(p0.x, p12.y), 0.0).rgb, 1.0) * (w0.x * w12.y)
        + vec4<f32>(textureSampleLevel(t_history, s_even, vec2<f32>(p3.x, p12.y), 0.0).rgb, 1.0) * (w3.x * w12.y)
        + vec4<f32>(textureSampleLevel(t_history, s_even, vec2<f32>(p12.x, p0.y), 0.0).rgb, 1.0) * (w12.x * w0.y)
        + vec4<f32>(textureSampleLevel(t_history, s_even, vec2<f32>(p12.x, p3.y), 0.0).rgb, 1.0) * (w12.x * w3.y);
    return max(sum.rgb / sum.a, vec3<f32>(0.0));
}

// How far the place (x, y) of this frame's picture, in pixels, at the depth `depth`, has gone since the frame before for
// something that stands still: 2 numbers; then how much further away it was for each metre that it is now, and the depth
// it had.
fn camera_moved(place: vec2<f32>, depth: f32) -> vec4<f32> {
    let before = resolve.back * vec4<f32>((place / resolve.size * 2.0 - 1.0) * vec2<f32>(1.0, -1.0), depth, 1.0);
    if before.w <= 0.0 {
        return vec4<f32>(LARGEST_HALF, LARGEST_HALF, 0.0, 0.0);
    }
    let was = (before.xy / before.w * vec2<f32>(0.5, -0.5) + 0.5) * resolve.size;
    return vec4<f32>(place - resolve.jitter - was, before.w, before.z / before.w);
}

// By how much the samples vary of a pixel that `away` and `frames` are known of.
fn varied(away: vec4<f32>, frames: f32) -> f32 {
    let jumps = 2.0 * abs(away.g) * frames / max(abs(away.b), 1e-12);
    return smoothstep(ONCE, AGAIN, jumps) * sqrt(abs(away.g));
}

struct Resolved {
    @location(0) color: vec4<f32>,
    @location(1) away: vec4<f32>,
}

@fragment
fn fs_resolve(@builtin(position) position: vec4<f32>) -> Resolved {
    let at = vec2<i32>(position.xy);
    let last = vec2<i32>(resolve.size) - 1;
    let own = sound(textureLoad(t_now, at, 0).rgb);
    let now = to_axes(shown(own));

    // The colours around the pixel, and the nearest thing there: an edge moves with what is in front.
    var middle = now;
    var squares = now * now;
    let depth = textureLoad(t_depth, at, 0);
    var nearest = depth;
    var found = at;
    for (var i = 0; i < 9; i++) {
        if i == 4 {
            continue;
        }
        let q = clamp(at + vec2<i32>(i % 3 - 1, i / 3 - 1), vec2<i32>(0), last);
        let z = textureLoad(t_depth, q, 0);
        if z < nearest {
            nearest = z;
            found = q;
        }
        let c = to_axes(shown(sound(textureLoad(t_now, q, 0).rgb)));
        middle += c;
        squares += c * c;
    }
    middle /= 9.0;
    // Less what rounding makes of it where all are the same.
    let spread = sqrt(max(squares / 9.0 * (1.0 - 1e-6) - middle * middle, vec3<f32>(0.0)));

    // Where it was, how far away, and how still it all is.
    let seen = textureLoad(t_motion, found, 0);
    var gone = seen.xy;
    var was_away = seen.z;
    var still = 1.0 - clamp(length(gone), 0.0, 1.0);
    if seen.a < 0.5 {
        let place = vec2<f32>(found) + 0.5;
        let moved = camera_moved(place, select(nearest, resolve.horizon, nearest >= 1.0 && resolve.reach != 0.0));
        gone = moved.xy;
        was_away = min(moved.z * away_of(nearest), LARGEST_HALF);
        if resolve.reach == 0.0 {
            was_away = away_of(moved.w);
        }
        still = 1.0 - clamp(length(camera_moved(place, NEAR * resolve.horizon).xy - gone), 0.0, 1.0);
    }

    var frames = 0.0;
    var kept = now;
    var varies = 0.0;
    var largest = 0.0;
    var sample = now.x;
    var jumped = 0.0;                  // where the last sample jumped to from the one before: 1 up, −1 down, 0 nowhere
    var room = 0.0;                    // by how much the samples around there vary, the most of them
    let from_there = position.xy - gone;
    if resolve.known == 1.0 && all(from_there >= vec2<f32>(0.0)) && all(from_there <= resolve.size) {
        // Hidden by something nearer, if all that was seen around that place was nearer.
        let corner = vec2<i32>(floor(from_there - 0.5));
        var furthest = 0.0;
        for (var i = 0; i < 4; i++) {
            let q = clamp(corner + vec2<i32>(i % 2, i / 2), vec2<i32>(0), last);
            furthest = max(furthest, textureLoad(t_away, q, 0).r);
        }
        if was_away <= furthest * (1.0 + SAME) {
            // What is known of a pixel's samples can't be mixed with its neighbour's, and taken from the nearest it would
            // stay behind while the picture creeps along by less than half a pixel. So one of the four around the place
            // hands it on, another in each frame.
            let way = fract(f32(resolve.frame % 1024u) * vec2<f32>(0.75487767, 0.56984029)) * 0.998 + 0.001;
            let there = clamp(vec2<i32>(floor(from_there - 0.5 + way)), vec2<i32>(0), last);
            frames = textureLoad(t_history, there, 0).a;
            let away = textureLoad(t_away, there, 0);
            varies = abs(away.g);
            largest = abs(away.b);
            sample = away.a;
            jumped = select(0.0, select(1.0, -1.0, away.b < 0.0), away.g < 0.0);
            let part = from_there - 0.5 - vec2<f32>(corner);
            for (var i = 0; i < 4; i++) {
                let o = vec2<i32>(i % 2, i / 2);
                let w = select(1.0 - part.x, part.x, o.x == 1) * select(1.0 - part.y, part.y, o.y == 1);
                if w >= 0.02 {
                    let q = clamp(corner + o, vec2<i32>(0), last);
                    room = max(room, varied(textureLoad(t_away, q, 0), textureLoad(t_history, q, 0).a));
                }
            }
            kept = to_axes(shown(finished(from_there)));
        }
    }
    let count = min(frames + 1.0, mix(resolve.most, MOST_MOVING, clamp(length(gone) * 1.0625 - 0.0625, 0.0, 1.0)));
    var out: Resolved;
    out.color = vec4<f32>(own, count);
    out.away = vec4<f32>(away_of(depth), 0.0, 0.0, now.x);
    if count > 1.0 {
        // Where something passes by it is no variation of what is there.
        let jump = now.x - sample;
        let back = select(0.0, jump * jump, jumped * jump < 0.0);
        // Where it jumps to is kept in the two signs, and so neither number may be 0. Small steps beside what is around
        // the pixel are none.
        let jumps = abs(jump) > 0.5 * max(spread.x, 0.002);
        let vary = max(still * mix(varies, 0.5 * back, 1.0 / count), 2e-7);
        out.away.g = select(vary, -vary, jumps);
        // The largest goes as its part in the mean does, so that `varied` counts how many of them are in there, however
        // long ago they were.
        let most = max(still * max(back, largest * (count - 1.0) / frames), 2e-5);
        out.away.b = select(most, -most, jumps && jump < 0.0);
        let may_be_off = max(max(spread * WIDE, vec3<f32>(still * room)), vec3<f32>(1e-5));
        let off = kept - middle;
        let times = abs(off) / may_be_off;
        kept = middle + off / max(max(times.x, max(times.y, times.z)), 1.0);
        let mean = max(from_axes(mix(kept, now, 1.0 / count)), vec3<f32>(0.0));
        out.color = vec4<f32>(min(stored(light_of(mean), position), vec3<f32>(LARGEST_HALF)), count);
    }
    return out;
}
