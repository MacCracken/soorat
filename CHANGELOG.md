# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed
- **The oracle is correctness, not Rust** ([ADR 0003](docs/adr/0003-correctness-is-the-oracle.md), 2026-11-18).
  `rust-old/` stays the functionality reference: never edited, kept until the port is finished. Its outputs are
  never the expected value, and a disagreement with the correct value is a Rust defect (an ADR 0002 row). This
  supersedes the oracle wording of the entries below.
  - **No Rust in the test path.** Deleted the Rust corpus generator (`scripts/oracle/{Cargo.toml,Cargo.lock,src/}`),
    the Rust renderer (`scripts/render_ref/{Cargo.toml,Cargo.lock,src/}`) and the Rust M0 probes
    (`scripts/probes/rust/`), about 12,900 lines of Rust. Also removed the gate's `cargo run` step and CI's six
    `oracle-*` jobs.
  - **`math` re-derived from correctness** (Part 0b). `tests/golden/math.tsv`'s outputs are now each formula's exact
    value rounded once to f32, computed by `validate.py`'s `math_reference` with no floating point. All 1,436 rows
    are class A, and `math.e.tsv` is removed.
  - Rust 1.2.0 was wrong on 1,149 of the 1,436 rows: 4,493 of 15,638 outputs, by up to 796 ulp. Its `normalize3`
    and `normal_to_basis` return zeros for (1e30, 1e30, 1e30) (ADR 0002 #32).
  - The port was already correct on all 15,638 outputs, and needed no change.
  - **`color` re-derived from correctness** (Part 0c). `tests/golden/color.tsv` comes from `validate.py`'s
    `color_reference`, with Rec. 709's exact luma weights (ADR 0003's constants rule). Its 3,397 recorded rows are
    class A, plus 42 emitted rows for ties, cancellations, signed zeros, subnormals and special values.
  - Rust 1.2.0 was wrong on 239 of the recorded rows (ADR 0002 #33): `to_rgba8` on 97 (254 bytes off by 1),
    `luminance` on 71 (up to 2 ulp) and `lerp` on 71 (up to 4 ulp).
  - **The port's colours are now correct.**
    - `to_rgba8` scales in f64 and rounds half away from zero.
    - `luminance` and `lerp` round once through the new `src/crsum.cyr`, which gives the correctly rounded f32 of an
      exact sum of f64 products (an f64 fast path with an error bound, and an exact path that settles ties by
      error-free summation).
  - Until their own modules are re-derived, `env`, `acoustic_render` and `animation` keep Rust's f32 colour path
    (`PART0` markers).
  - **`lights` re-derived from correctness** (Part 0c). Its spot cones' cosines come from `validate.py`'s
    `cos_f32_ref`, a decimal cosine with no libm. `lights.cr.tsv` is folded in, and 11 emitted rows were added.
  - Rust 1.2.0's glibc `cosf` was wrong on 28 rows (ADR 0002 #34).
  - **The port's cone cosines are now provably correctly rounded:** `_sr_cr_cosf` (new `src/crf32.cyr`) replaces
    `ganita_f32_cos`. It narrows kimiya's correctly rounded f64 cosine, and when that f64 is itself an f32 midpoint,
    it takes crmath's accurate path.
  - Probe P13 (`scripts/probes/math/p13_cosf_mid.tcyr`) scanned all 2,139,095,040 non-negative finite f32 values
    and found 4 such arguments. For 2 of them plain narrowing would be wrong. All 4 are emitted rows.
  - **`tables` re-derived from correctness** (Part 0c). The sRGB curves now use IEC 61966-2-1's exact constants
    (exponents 12/5 and 5/12), and the decode table uses each byte's exact b / 255. `tables.cr.tsv` is folded in,
    and 44 emitted rows were added.
  - Rust 1.2.0 was wrong on 3,255 of 5,108 recorded sRGB rows (up to 7 ulp) and on 214 of the table's 256 entries
    (ADR 0002 #35). Its f16 conversions are right.
  - **The port's sRGB curves are now correct.** It works in f64 with exact knees and exact linear pieces, and
    narrows ganita's power once. Probe P14 (`scripts/probes/math/p14_srgb_pow.tcyr`, with `p14_check.py`) checked
    every f32 argument of both powers. It found 15 arguments where narrowing is wrong, which `_SR_SRGB_EXC_*` now
    corrects.
  - `src/tables_data.cyr` is regenerated from the corrected row. `env` keeps Rust's table and encoder (`PART0`)
    until it is re-derived.
  - **`color_optics` re-derived from correctness** (Part 0c). `validate.py`'s `color_optics_reference` evaluates
    Tanner Helland's fit, with his published coefficients, in decimal, and the wavelength approximation exactly. Its
    1,704 recorded rows are class A, plus 58 emitted rows: midpoints, branch edges and near-ties.
    - ADR 0003 gained the composition rule. `from_temperature` is `from_prakash` of prakash's f64 `Rgb`, so the
      correct value is the exact channel rounded to f64, then narrowed.
    - Rust 1.2.0 was wrong on 3 recorded rows (ADR 0002 #36): green 1 ulp low at 13,600, 19,600 and 34,700 K, from
      prakash's green exponent −0.07551484937, where the fit has −0.0755148492.
  - **The port is unchanged and calls prakash 2.15.2**, which has the same exponent. Its f64 is not correctly rounded:
    probe P15 (`scripts/probes/math/p15_prakash_rgb.tcyr`) measured up to 9 ulp for temperature, 353 where the blue
    fit cancels, and 2 for wavelength.
    - Two prakash issues are filed: the exponent (ledger L26) and correct rounding (L27).
    - The 7 rows they change are named `Color::from_*_prakash` and pending until prakash ships the fixes; the other
      1,755 pass.
  - **`sprite` re-derived from correctness** (Part 0c). `validate.py`'s `sprite_reference` rounds every
    coordinate once from its exact value. A quad position is (kx·cos θ − ky·sin θ) + (x + w/2), or its y twin, with
    decimal sin and cos at a precision raised until the rounding is decided. The 638 recorded rows are class A, plus
    15 emitted rows; `sprite.cr.tsv` is folded in.
    - Rust 1.2.0 was wrong on 649 of the 9,280 recorded quad positions, by up to 53 ulp where a corner's terms
      cancel, and on 1 `center` row (ADR 0002 #37). Its `from_pixel_rect`, `bounds` and orderings are right.
  - **The port's quads are now correctly rounded** (`src/batch.cyr`). Each position takes an f64 evaluation with a
    proven bound, from a plain-f64 sin and cos over crmath's sin/cos(i/256) table. Probe P17
    (`scripts/probes/math/p17_quad_sincos.tcyr`) checked that kernel on every f32 it serves: within 5·2^-53 of the
    exact value. Where the bound spans two f32s, an exact `crsum` sum with crmath's
    triple-double sin and cos decides; `crsum` now takes up to 16 terms. A zero rotation is a sum of two f32 values.
    - The one gap is an exact value within 2^-130 of the products of an f32 midpoint, where a position can be 1 ulp
      off (plan §5). None is known.
    - Probe P16 (`scripts/probes/math/p16_quad_ties.py`, `p16_quad.tcyr`, `p16_check.py`) found near-ties 2^-33 ulp
      from a midpoint, where narrowing the f64 corner is wrong. It also checked 160,000 random positions, all correct.
    - `center` now sums in f64. `from_pixel_rect` settles in integers an f64 quotient that is an f32 midpoint, which
      needs an atlas side above 2^29.
    - Speed: `pipeline/batch_to_vertices_100` 8.89 → 5.81 µs (−35 %) and `_1000` 90.0 → 58.3 µs (−35 %), since a
      zero rotation is x or one f32 addition. `batch_to_vertices_rotated_100` 17.4 → 17.2 µs (−1 %), 9.8× Rust: the
      shared per-sprite products and bounds, and the table kernel, pay for the exact rounding.
  - **`text` re-derived from correctness** (Part 0c). `validate.py`'s `text_reference` takes a glyph's size as
    glyph_width·scale and its x as x + i·glyph_width·scale, each exact and rounded once, and its UVs from the integer
    cell. The 479 recorded rows are class A, plus 13 emitted rows.
    - Rust 1.2.0 was right on every recorded row, but its f32 sequence is not right in general (ADR 0002 #38). On the
      emitted rows, positions come out 1 ulp off, an overflowing width makes the first glyph's x NaN, and its
      `glyph_uv` inherits `from_pixel_rect`'s midpoint misrounding.
  - **The port's text placement is now correctly rounded** (`src/text.cyr`'s `_sr_text_pos`): x + n·scale rounded
    once through `crsum`, n = i·glyph_width split into 29-bit limbs above 2^29.
    - A new extra bench, `text/draw_text_40` (`tests/text.bcyr`; Rust has none): a 40-character line 4.25 → 5.38 µs
      (+27 %), the exact sum's cost.
  - **`debug` and `debug_collider` re-derived from correctness** (Part 0c). `validate.py`'s `debug_reference` takes a
    circle's angle i of n as exactly 2πi/n (TAU is 2π) and rounds each vertex c + r·cos or c + r·sin once: rational at
    Niven angles (0, ±1/2, ±1), decimal elsewhere. A grid's count is the exact ceiling, and impetus's f64 dimensions
    combine with the position exactly. 12 emitted rows; both `.cr.tsv` files are folded in.
    - Rust 1.2.0 was wrong on 36 of 118 circle, sphere and capsule rows and 17 of 60 collider rows (ADR 0002 #39).
      Its circles do not close (the sine of f32 2π is 1.7·10^-7). On emitted rows its grid count is short.
  - **The port's debug geometry is now correctly rounded** (`src/debug_geom.cyr`, `src/debug_collider.cyr`). Circle
    vertices are two-phase, as the quads are, with the table kernel now shared as `_sr_sc_kernel`. Niven angles go
    through `crsum`, the grid count is an exact ceiling, and capsule and collider sums are exact. Probe P18
    (`scripts/probes/math/p18_circle_ties.py`) found vertices 2^-34 to 2^-37 ulp from a midpoint, kept as emitted
    rows.
    - Speed: `debug_draw/wire_sphere_100` 152 → 207 µs (+36 %, 8.6× Rust), `grid_10x10` 931 → 886 ns (−5 %),
      `wire_box_100` unchanged.
  - **`primitives` re-derived from correctness** (Part 0c). `validate.py`'s `primitives_reference` takes π exactly,
    so the sphere's φ = π·y/rings, θ = 2π·x/segments and the cylinder's angle 2π·i/segments, and rounds each normal,
    position and UV once. sin and cos are rational at Niven angles and decimal elsewhere. 7 emitted rows;
    `primitives.e.tsv` is retired.
    - Rust 1.2.0 was wrong on every sphere and cylinder row (12,704 and 2,596 outputs) and on 3 of 7 planes
      (ADR 0002 #40). The class-E port, with Rust's f32 π, was wrong on as many.
  - **The port's primitives are now correctly rounded** (`src/primitives.cyr`). The plane and UVs are integer
    quotients, and the cylinder uses `_sr_circ_pos`. The sphere's normals are correctly rounded products
    (`_sr_trig_prod`), and each position is exactly half its normal. Probe P19
    (`scripts/probes/math/p19_sphere_ties.py`) scanned spheres up to 64 × 64 for normals near f32 midpoints.
    - Speed: `primitives/sphere_32x16` 24.4 → 29.7 µs (+22 %, 5.1× Rust).
  - **`viz` re-derived from correctness** (Part 0c), all but `heightfield_mesh` (with `terrain`, next).
    `validate.py`'s `viz_reference` takes `unit_t`, `signed_t` and `magnitude_t` as exact quotients, rounded once and
    clamped; `unit_t`'s guard compares the exact range with f64::EPSILON. The heatmap's edges o + i·d and
    o + (i + 1)·d, and its UVs i/n, are each rounded once. 43 emitted rows (probe P20's 20 ties, 18 hand-built
    normalizations, 5 heatmaps). `viz.e.tsv` keeps only `heightfield_mesh`'s rows (`rederive_module`'s new `keep`).
    - Rust 1.2.0 was right on every recorded normalization, but its f64 quotient, narrowed, rounds twice (ADR 0002
      #41). It misrounds 11–44 % of P20's constructed inputs. Its guard misreads a range of 2^-52 + 2^-1074, and a range
      past f64's largest gives 0 or NaN. Its heatmaps are wrong on 3 of 6 recorded rows, and their cells need not share
      edges (112 gaps on a 16 × 16 grid).
  - **The port's `viz` is now correctly rounded** (`src/viz.cyr`). `_sr_viz_t` is two-phase: an f64 quotient with a
    proven bound, then candidate steps decided by an exact sign. The heatmap's edges are `_sr_text_pos`'s exact sums
    and its UVs `_sr_uv_div`, computed once per column. No gap remains.
  - **`src/crsum.cyr`: an exact accumulator for f64 products** (`_sr_xs_*`): 134 32-bit limbs in units of 2^-2148,
    exact over the whole f64 range, subnormals included, where TwoSum and TwoProduct fail at the range's ends.
    `tests/viz.tcyr` tests it on subnormal and near-overflow products.
    - Speed: `thermo/grid_32x32` 165 → 174 µs and `acoustic/pressure_slice_32x32` 179 → 189 µs (+5.5 %). A first cut
      cost +67 %; caching each column's edges and a bit test in the fast path recovered it.
  - **`heightfield_mesh` and `terrain` re-derived from correctness** (Part 0c; M3 part a now all correct values).
    `validate.py`'s `heightfield_ref` and `terrain_ref` round each position, normal and UV once: the normal
    c/√(1 + s² + s'²) from the slopes over the exact heights and span, with the guard on the exact span.
    `generate_terrain`'s f32 `HeightField` and heights h·scale are its own intermediates, so it is exact end to end
    (vertex i at −world/2 + i·world/cells). 19 emitted rows (probe P21's normals near f32 midpoints, overflowing
    slopes, spacing and world-size edge cases); `viz.e.tsv` and `terrain.e.tsv` are retired.
    - Rust 1.2.0 was wrong on 5 of 7 height fields and 5 of 6 terrains (ADR 0002 #42); its normals overflow f32 to
      (NaN, 0, 0) or (0, 0, 0). The previous f64-once port was wrong on 2 terrains (951 outputs), from Rust's f32
      spacing and heights. A height past the largest f32 is now y = +∞ with a finite slope, where Rust drew 0.
  - **The port's height fields and terrain are now correctly rounded** (`src/viz.cyr`'s `_sr_hf_build`, shared by
    `sr_heightfield_mesh` and `sr_generate_terrain`). Each normal component is two-phase: f64 with a bound tested on
    its bits, then the exact sign of the component² − m², a degree-6 polynomial. A component is never an f32
    midpoint, so no gap remains.
  - **`src/crsum.cyr`:** `_sr_xs_prodn` adds exact products of up to 12 factors to the accumulator, and `_sr_step32`
    is the midpoint stepper `viz`'s quotients, the terrain's positions and the normals share.
    - Speed: `terrain/generate_32x32` 95 → 98 µs, `generate_256x256` 5.74 → 5.98 ms (+3–4 %, 8.0–8.4× Rust);
      `acoustic/mode_pattern_32x32` and `fluid/shallow_water_64x64` +1–2 %. A first cut cost 24–29 %; precomputing
      each axis's factor and inlining the slopes and bit tests recovered it.
  - **`animation` re-derived from correctness, part 1 of 3** (Part 0c): `bracket`, `interpolate_keyframes`,
    `local_transform` and the copies. `validate.py`'s `animation_reference` rounds t from (time − ta)/(tb − ta)
    exactly (its guard on the exact span), the lerp from that exact t (the bracket is the function's own step), and
    each local-transform entry from math's exact `compose_trs`. 17 emitted rows (probe P22). slerp, the rotation
    tracks, the world transforms, the joint matrices and `sample` wait for parts 2 and 3 (`rederive_module`'s
    `keep`, again); their `animation.e.tsv` rows take the exact bracket and lerp.
    - Rust 1.2.0 was wrong on 83 of 380 lerps (up to 144 ulp) and 58 of 60 local transforms, and on brackets in
      general (ADR 0002 #43). Its f32 gives 0 for a 1 − 2(y² + z²) of 9.3·10^-10.
  - **The port's brackets, lerps and `compose_trs` are now correctly rounded** (`src/animation.cyr`,
    `src/math.cyr`). The lerp is two-phase over four exact products; `compose_trs` is two-phase per entry, so
    `math`'s `compose_trs` is now proven, not only measured. Rust's partition point always gives ta ≤ time < tb, so
    t never needs its clamp (P22).
    - Speed: `math/compose_trs` 49 → 180 ns (its bound check; no Rust bench), `animation/sample_rotation_64x32`
      37.8 → 40.2 µs.
  - **`animation` re-derived from correctness, part 2 of 3** (Part 0c): `world_transforms(_resolved)` and
    `compute_joint_matrices`. `validate.py`'s `world_out` multiplies the exact local matrices down each chain in dyadic
    rationals and rounds once. 22 emitted rows.
    - Rust 1.2.0 was wrong on 13 of 14 recorded rows of each function (ADR 0002 #44). The f64-once port was right on
      them but not on a translation that cancels under a 2^-30 rotation, or a sum 2^-60 past a midpoint.
  - **The port's joint chains are now correctly rounded, in three tiers** (`src/animation.cyr`): the f64 chain with
    rigorous norm bounds per affine block and an exact-zero mask; a double-double chain; exact dyadic numbers
    (`src/crsum.cyr`'s new `_sr_bn_*`, ±∞ and NaN by IEEE 754). The exact tier was the maintainer's choice over a
    recorded gap. On random 64-joint chains the double-double tier decides everything the f64 one leaves.
    - Speed: `animation/compute_joints_64` 17.6 → 41.5 µs (2.35×, about 36× Rust, outside plan §11's band).
  - **`animation` re-derived from correctness, part 3** (Part 0c): `slerp` and `interpolate_rotation`. `validate.py`'s
    `slerp_exact` takes the formula on exact values, with bracket's exact t for rotation tracks (its own step):
    Fractions where the weights' ratio is rational (nlerp; t = 0, ½, 1; c = 0 or ½ with 2t an integer), decimal at
    growing precision elsewhere. All 471 `slerp` and 385 `interpolate_rotation` rows are class A, with 25 emitted rows
    (probe P23's cancellations, exact and signed zeros, the guard's edge, t = 10^6). Clip sampling waits for part 4.
    Rust 1.2.0 was wrong on 283 slerps and 129 rotation tracks (ADR 0002 #45).
  - **The port's slerp is now correctly rounded** (`src/animation.cyr`; plan §5 for the transcendental branch):
    - the rational branches in f64 with a bound, then exact dyadic midpoint comparisons;
    - the transcendental branch in f64 with correctly rounded `acos` and `sin` and rigorous bounds, then the new
      arbitrary precision in `src/crsum.cyr` (`_sr_mp_*`: π/2, sin, cos, acos, 1/d) at 128, 320 and 1100 bits; past
      that an undecided output is taken as its tie, which is right for every exact tie;
    - rotation tracks take bracket's exact t.
    - Speed: `animation/sample_rotation_64x32` 39.8 → 54.5 µs (about 16× Rust).
  - **`animation` re-derived from correctness, part 4** (Part 0c): `AnimationClip::sample`, so all of `animation`.
    `validate.py`'s `sample_exact` wraps the time at its exact value (time − ⌊time/d⌋·d, sample's own step) and
    interpolates exactly there. All 64 rows are class A, with 3 emitted wraps (to 2 − 2^-30, 2 − 2^-149 and
    1 + 2^-24), and `animation.e.tsv` is removed. Rust 1.2.0's f32 `rem_euclid` rounds the wrap, even to the duration
    itself; it is wrong on 23 recorded rows (ADR 0002 #46). `check_anim` and the Rust models only it used are removed;
    `animation_reference` derives the copies and constants itself.
  - **`fluid_render` re-derived from correctness** (Part 0c, M5): `validate.py`'s `fluid_render_reference`, exact end
    to end (pravash's values exact, the casts, the heat map and `heightfield_mesh` the functions' own steps, pravash's
    `speed()` at its correctly rounded value). 20 emitted rows (probe P27). Rust 1.2.0 was wrong on 120 of 143 recorded
    rows and the previous f64-once port on 75 (ADR 0002 #52); `fluid_render.e.tsv` is removed.
  - **The port's fluid renderers are now correct** (`src/fluid_render.cyr`): exact corners, normals and heat-map
    channels, the speed corrected only where the colour needs it, and the water's dx and heights exact through
    `src/viz.cyr`'s height-field builder, which gains a common height scale. **Changed:** a shallow-water dx past f32's
    range now builds its mesh (vertices at ±∞) where it returned none. `fluid/particles_quads_1000` 280 → 319 µs,
    `fluid/particles_billboards_1000` 258 → 453 µs, `fluid/shallow_water_64x64` 451 → 488 µs.
  - **Part 0 is closed** (Part 0f, 2026-12-03): every expected output in the corpus is the correct value. That is
    28,249 rows in 29 modules, all class A, 1,274 of them emitted for edges and near-ties.
    - **`constants` re-derived from its declarations:** `validate.py`'s `constants_table`. An integer is its
      declaration evaluated exactly (`65_535 * WORKGROUP_SIZE`; `u32::MAX / 4` truncating), and an f32 field is its
      decimal literal rounded once. `check_constants` also finds each declaration in `rust-old/src`, and fails on a
      public constant without a row. Rust 1.2.0 was right on all 18 rows. tests/parity.tcyr now replays
      `MAX_SPRITES_PER_BATCH` and `UvRect::FULL`, both ported at M2 but never dispatched, so only `MAX_PARTICLES` (M8)
      is pending.
    - **Every header names its reference:** `constants.tsv`'s header named the deleted cargo generator and glibc;
      now, like all 29 headers, it names `validate.py` (or `gen_layout.py` for `layout`).
    - **Removed:** `validate.py`'s last side-table code (the writer and the platform header it read).
    - **Removed (the leftovers, port-parity §6.27):** `validate.py`'s 12 dead items and `rederive_module`'s `keep`
      (the models the probes import stay); tests/parity_core.cyr's other classes, side-table loading, measured and
      accepted outcomes and shadow comparisons (1,240 → 696 lines), with the replay files' four stub hooks. The
      harness now fails a row of another class and a module whose side table reappears. Every module's outcome is
      unchanged, and `validate.py --write` leaves the corpus byte-identical.
    - **Rewritten:** `validate.py`'s docstring and `scripts/oracle/README.md` describe the correctness reference
      alone, and every module row there is current. Plan §5 has one corpus class (A); B, C, E, R and B-img are
      retired. The plan's, state's and port-parity's generator-era passages carry their supersession inline, and
      the README and CONTRIBUTING no longer call Rust 1.2.0 the oracle or ask contributors to run it.
  - **`gltf` re-derived from the glTF 2.0 specification** (Part 0e; ADR 0002 #62): `validate.py`'s `GlModel`, an
    independent model of the specification (its JSON schemas, enums closed by the Properties Reference, and the
    prose's MUSTs). By the user's decision every invalid asset is refused, as far as a MUST is decidable exactly from
    the JSON and binary data; a valid one reads per the specification (implicit flat normals, COLOR_0, data URLs,
    normalized integers c/k rounded once, a matrix decomposed with every step exact). `scripts/oracle/gen_gltf.py`
    writes 298 fixtures (58 valid, 240 invalid, each breaking one MUST) beside the 146 recorded, of which 9 are valid:
    888 rows. Rust 1.2.0 was right on 163 of its 292 rows (105 invalid documents loaded, 13 panics, 6 valid ones
    refused, 5 read otherwise). `gltf.cr.tsv` is retired.
  - **The port's glTF verdicts are the specification's** (Part 0e; ADR 0002 #62; `src/gltf_check.cyr`, new in the
    `gltf` profile): the JSON text, the schema with every index in range, and the prose's checks over the document and
    its data, JSON numbers exact on their decimal text; the GLB container per §4.4; `data:` URL buffers decoded; data
    a loader needs from an external file, and a joint below a non-joint below a joint, refused. **Changed:** the loaders
    refuse the invalid documents Rust loaded (and panicked on), and load the valid ones it refused. tests/gltf.tcyr
    checks the specification's verdicts. The `gltf/load_rich` and `gltf/load_float_stress`
    benches measured fixtures that are now invalid: they are `gltf/load_spec_ok` and `gltf/load_spec_float_stress`.
    Against HEAD's port on the same documents: `gltf/load_spec_ok` 200 → 252 µs, `gltf/load_spec_float_stress` 11.2 →
    12.4 ms (the checks' cost).
  - **The port's glTF reading is the specification's** (Part 0e; ADR 0002 #62; `src/gltf.cyr`), each value its exact
    value rounded once:
    - implicit flat normals, through crsum's exact sign at a near-tie;
    - COLOR_0;
    - normalized integers as c/k;
    - a JSON number, an integer too, as its binary64, then f32;
    - a clip's duration over every channel with a node;
    - an image's `data:` URL, decoded.

    **Changed:**
    - a primitive without NORMAL gets flat normals and three vertices per triangle (Rust gave (0, 1, 0));
    - COLOR_0 gives the vertex colour (Rust: white);
    - a normalized integer is c/k rounded once (Rust: c · f32(1/k), off on 126 of the 256 bytes);
    - a `data:` URL image is its bytes (Rust: empty);
    - a clip on a skipped channel lasts to its last key.

    `validate.py`'s `data:` URL parsing follows RFC 2397 and RFC 3986/3987 strictly (`;base64` needs its `;`, the
    media type isn't trimmed, `%` takes exactly two hex digits, and a non-ASCII character stands for its UTF-8 bytes),
    with a fixture for each fix. Against HEAD, interleaved: `gltf/load_spec_ok` unchanged (570 → 569 µs under load
    average 17). New, on a quiet machine: `gltf/flat_normal_1000` 329 µs and `gltf/flat_normal_near_tie` 8.3 µs (the
    exact path's first cut took 475 µs under load, 19.5 µs after).
  - **A matrix joint is decomposed exactly** (Part 0e; ADR 0002 #62; `src/gltf.cyr`): the scale (√A_0, √A_1, σ√A_2)
    and Shepperd's quaternion of the normalized columns, each output its exact value rounded once.
    - **How:** f64 with error bounds first. Then exact decisions: the scales and the comparison of two entries in exact
      sums of f32 products, and the trace's sign and the quaternion's roundings by exact signs in
      Q(√A_0, √A_1, √A_2) on big numbers. The determinant's sign, which the checks use too, now takes f64 first.
    - **Changed:** Rust took `Transform::decomposed`'s f32 chain.
    - **Result:** the port passes all 876 `gltf` rows but bayan's 12. `tests/gltf_pending.txt` and its harness hook are
      deleted.
    - **Speed:** against HEAD, interleaved on a quiet machine:
      - `gltf/decompose_matrix_joints` (new): 2.39 → 3.69 µs for ten matrices;
      - `gltf/decompose_near_tie` (new): 0.24 → 91.6 µs, the exact path, which runs only for a component within about
        2^-45 of an f32 midpoint;
      - `gltf/load_spec_ok` and `gltf/load_spec_float_stress`: unchanged (231 → 232 µs, 11.29 → 11.32 ms).
  - **`json` re-derived from RFC 8259 and serde's derive** (Part 0e): `validate.py`'s `json_reference`, each number
    through bayan's typed result (an integer exactly, a float the binary64 nearest it) then `as f32`. Rust 1.2.0 was
    right on all 297 recorded rows; 2 emitted rows pin the number reading; no port change.
  - **`render_graph` re-derived from its documented contract** (Part 0e): `validate.py`'s `render_graph_reference`,
    each order checked as a topological order of the enabled passes (a cycle's closing edge skipped). Rust 1.2.0 was
    right on all 435 rows; no port change.
  - **`lod` re-derived from correctness** (Part 0e; ADR 0002 #61): `select_from_positions` compares the exact squared
    distance with each threshold, where Rust's f32 sequence can land on the other side (6 emitted rows; Rust right on
    all 300 recorded). The port sums in f64 within a bound and takes crsum's exact sign for a near-tie.
    `lod/select_from_positions_1000` (new) 37.2 → 40.2 µs.
  - **The GPU layouts re-derived from WGSL's layout rules** (Part 0d): `gen_layout.py` checks `src/layout.cyr`'s table
    against an independent model, WGSL's memory layout of each type's shader struct (and the uniform address space's
    constraints) or its vertex attributes' formats, self-tested on the WGSL specification's example, and writes
    `tests/golden/layout.tsv` from it. Rust 1.2.0 was right on all 19 types; only the generated headers change.
  - **`pbr_optics` re-derived from correctness** (Part 0c, M4; ADR 0002 #60): `validate.py`'s `pbr_optics_reference`.
    Through ADR 0003's composition rule, F0 is prakash 1.2.0's ((1 − n)/(1 + n))² rounded once to f64 and narrowed,
    and a LUT byte the exact quantization of prakash 2.15.2's integration rounded once to f64 (evaluated as decimal
    intervals). 18 emitted rows. Rust 1.2.0 was right on all 50 recorded `from_ior` rows and wrong on 4 of the 18
    emitted (its three-rounding f64), and wrong on 49 of 64 LUT rows (#27's remap); the previous port on the same 4.
    **Part 0c is complete**: every re-derived module holds the correct value, and `pbr_optics.r.tsv` is retired.
  - **The port's F0 and LUT bytes are exact** (`src/pbr_optics.cyr`): `_sr_ior_to_f0` returns F0 correctly rounded to
    f64 (the formula within a bound, else exact steps on big numbers), and `_sr_lut_q8` rounds the exact x·255.
    `pbr/from_ior_256` (new) 5.9 → 8.1 µs; `pbr/brdf_lut_32x32_256` unchanged.
  - **`acoustic_render`'s decay curves re-derived from correctness** (Part 0c, M5): `validate.py`'s `decay_exact`
    (τ = RT60/(6 ln 10) with ln 10 exact, so each factor is 10^(−6t/RT60); t, E, its floor, log10 E, the clamp, the
    early share and the lerp the function's own steps). 50 emitted rows (probe P30). Rust 1.2.0 was wrong on 116 of
    124 recorded rows and the previous f64-once port on 91 (ADR 0002 #59). `acoustic_render` is now class A
    throughout, and `acoustic_render.e.tsv` is retired.
  - **The port's decay curves are exact** (`src/acoustic_render.cyr`): x and a rational y (one 10^x term or equal
    exponents) as exact quotients, a rational colour (f = 0, 1, ½, aₑ, or aₑ/(aₑ + aₗ·10^k) for an integer k) exactly
    (an exact crsum sum, f64 within a bound, else big numbers), a transcendental y or colour from correctly rounded exp and log10 in f64 within a bound, else
    triple-doubles within 2^-120. **Changed:** the colour is a·f + b·(1 − f) exactly where Rust's f32
    a + (b − a)·(1 − f) cancelled. `acoustic/coupled_decay_100` 30.7 → 61.1 µs
    (2.0×: the bounds and exact tiers around the same correctly rounded exp and log10).
  - **`validate.py`'s decay rounding** (`_dc_rn32`): a negative value on an f32 midpoint to f64 precision now takes
    the exact rounding; it went to even (`ulp_step` steps bits, so the neighbour it checked lay the wrong way).
  - **`acoustic_render`'s directivity balloons re-derived from correctness** (Part 0c, M5): `validate.py`'s
    `balloon_exact` (π exact; the normalization, the lookup's acos and distances and the band mean exact). 36 emitted
    rows. Rust 1.2.0 was wrong on 49 of 51 recorded rows and the previous f64-once port on 49 (ADR 0002 #58);
    `acoustic_render.e.tsv` keeps the decays' 114 rows.
  - **The port's balloons are exact** (`src/acoustic_render.cyr`): the sphere's exact directions, positions from f64
    within a bound or big numbers, rational direction products (¾, ¼) named exactly so a position on an f32 midpoint
    rounds to even, the nearest azimuth by exact signs, the heat map of the exact band mean. `acoustic/balloon_32x64`
    1.73 → 1.39 ms.
  - **`acoustic_render`'s room modes re-derived from correctness** (Part 0c, M5): `validate.py`'s
    `mode_pattern_exact`. The HeightField and the heights are the function's own intermediates, as `generate_terrain`'s,
    and the colour comes from the exact sample. 24 emitted rows (probe P30). Rust 1.2.0 was wrong on 65 of 69 recorded
    rows and the previous f64-once port on 58 (ADR 0002 #57); `acoustic_render.e.tsv` keeps the balloons' and decays'
    163 rows.
  - **The port's room modes are exact** (`src/acoustic_render.cyr`): terrain's exact vertex positions, y the exact
    v·height_scale rounded once, the normals over the exact heights, the heat map of the exact v/2 + ½. A negative value
    that rounds to −0 now colours blue (0, 0, +0), in room modes and in pressure slices. `acoustic/mode_pattern_32x32`
    155 → 181 µs; the water and terrain unchanged within noise.
  - **The height-field normals hold for any f64 heights** (`src/viz.cyr`, ADR 0002 #57): the exact path is big
    numbers (`_sr_hf_exact`), and a vertex whose f64 slopes pass 2^500, or a mesh whose slope factor is below 2^-1000,
    takes it at once. The water gains 6 emitted rows (probe P27); `terrain` and `heightfield_mesh` are unchanged.
  - **`acoustic_render`'s portals re-derived from correctness** (Part 0c, M5): `validate.py`'s `portal_exact`
    (`normal_to_basis`'s two normalizations exact). 5 emitted rows. Rust 1.2.0 was wrong on 206 of 219 recorded rows;
    the previous f64-once port on none (ADR 0002 #56).
  - **The port's portals are exact** (`src/acoustic_render.cyr`): Rust's order in f64 within a bound, else the exact
    sign of a rational part plus two radical terms on big numbers. `acoustic/portal` 315 → 702 ns (2.2×; the first exact
    cut ran 2.3 µs before a per-axis bound, the exact tiers and `_sr_xq_narrow`).
  - **`acoustic_render`'s ray paths and pressure slices re-derived from correctness** (Part 0c, M5):
    `validate.py`'s `ray_exact` and `pressure_slice_exact` (each colour channel, edge and height exact, rounded once).
    7 emitted rows (probe P30). Rust 1.2.0 was wrong on 203 of 289 recorded rows and the previous f64-once port on 186
    (ADR 0002 #55); `acoustic_render.e.tsv` keeps the other four functions' 434 rows.
  - **The port's ray colours and pressure slices are now correct** (`src/acoustic_render.cyr`), on thermo's
    exact-quotient helpers, which moved to `src/viz.cyr` as `_sr_xq_*` (shared by `thermo_render` and
    `acoustic_render`; thermo's rows unchanged). `acoustic/ray_paths_64x8` 78.5 → 129 µs, `acoustic/pressure_slice_32x32` 188 → 168 µs.
  - **`thermo_render`'s networks and flux arrows re-derived from correctness** (Part 0c, M5), so all of
    `thermo_render`: `validate.py`'s `network_exact` (node i at angle 2πi/n exactly, TAU being 2π under the constants
    rule) and `flux_exact` (|q| = √(qx² + qy²) exactly). 30 emitted rows (probe P29). Rust 1.2.0 was wrong on 86 of 96
    recorded rows and the previous f64-once port on 71 (ADR 0002 #54); `thermo_render.e.tsv` is removed.
  - **The port's thermal networks and flux arrows are now correct** (`src/thermo_render.cyr`): nodes through
    `src/debug_geom.cyr`'s exact circle path (its 2^-130 gap, plan §5) and colours as the profile's; flux coordinates
    B + W/√R and heat-map channels in f64 with a bound, else by exact signs of squares of big numbers. **Changed:** a
    network's angle is 2πi/n, not 2π_f32·i/n (positions move by up to ~1.7·10^-7 relative). `thermo/flux_32x32` 207 → 321 µs, `thermo/network_32` 14.9 → 16.2 µs.
  - **`thermo_render`'s grids, profiles and cycle diagrams re-derived from correctness** (Part 0c, M5):
    `validate.py`'s `thermo_render_reference`, exact end to end from ushma's f64 values (the casts, the f32 steps,
    `unit_t`, the heat map, `with_alpha` and `xz_heatmap_mesh` the functions' own steps). 43 emitted rows (probe P28).
    Rust 1.2.0 was wrong on 111 of 140 recorded rows and the previous f64-once port on 65 (ADR 0002 #53);
    `thermo_render.e.tsv` keeps only the network's and the flux's 84 rows, which wait for their bite.
  - **The port's thermal grids, profiles and cycle diagrams are now correct** (`src/thermo_render.cyr`): each edge,
    sample, colour channel, alpha and diagram point in f64 with a bound, else bisected on the exact sign of a sum of
    products against each midpoint (`_sr_th_round`, over f64's whole range). `src/viz.cyr`'s heat-map mesh takes its
    edges from a function (`_sr_xz_mesh`), so ushma's f64 origin and spacing stay exact. **Changed:** where f64
    overflowed into ∞ − ∞ or 0·∞ (an infinite origin beside a spacing past f64's largest, a zero direction times an
    overflowing k·dx), the value is now ±∞ or finite, not NaN. `thermo/grid_32x32` 175 → 157 µs, `thermo/profile_100`
    9.4 → 15.7 µs, and the new `thermo/cycle_2x100` 25.6 µs (18.6 µs for the previous port, measured side by side).
  - **M5's `acoustic`, `thermo` and `fluid` re-derived from correctness** (Part 0c): `validate.py`'s
    `m5_core_reference` builds every token (the heat map exact, one exact operation per channel; the defaults Rust's
    decimal literals rounded once). Rust 1.2.0 and the port were right on all 101 recorded rows; 27 emitted rows add
    the heat map's band edges to `thermo` and `fluid`.
  - **`shadow`'s cascade splits re-derived from correctness** (Part 0c, M4): `validate.py`'s `splits_exact` rounds
    each split's exact value once (i/n exact), by an exact comparator. 12 emitted rows (probe P26: near-ties at
    λ = 2^-149, exact ties, counts 97, 100 and 300, extreme ranges). Rust 1.2.0 was wrong on 806 of 3,502 recorded
    rows, and the previous f64-once port on 81, where near's share of 2^-138 decides a midpoint (ADR 0002 #51).
    `shadow.e.tsv` is removed: every `shadow` function is class A.
  - **The port's cascade splits are now correct** (`src/shadow_math.cyr`): `f64_pow`'s estimate certified and
    corrected by one Newton step (`_sr_sp_root`), the split in f64 with a bound, else bisection on an exact
    comparator (`_sr_sp_cmp`: W's sign or a rational R in `src/crsum.cyr`'s accumulator; otherwise far^p·K^q against
    near^p·|W|^q at doubling precision, exact in the end). `shadow/cascade_splits_4`: 705 → 868 ns.
  - **`shadow`'s directional matrices re-derived from correctness** (Part 0c, M4): `validate.py`'s
    `directional_exact` (normalize cancels |d|, so each entry is z/√W for exact z and W; the z translation by an exact
    comparator; IEEE 754's zeros on the exact values). 34 emitted rows: probe P25's up switch within 2^-55 of
    0.99f32, |d| within 2^-70 of 1e-10f32 and near-midpoints, and hand-built zeros, ties, cancellations, guards and
    infinities. Rust 1.2.0 was wrong on 712 of 1,448 recorded rows (ADR 0002 #50); `shadow.e.tsv` keeps only the
    splits.
  - **The port's directional matrices are now correct** (`src/shadow_math.cyr`): the numerators exact in f64, each
    entry in f64 with a bound, else `_sr_dl_round` bisects on exact signs (`src/crsum.cyr`'s accumulator); the guards
    and the up switch exact. `tests/shadow_math.tcyr` drives every entry down the exact path on 1,000 seeded matrices.
    `shadow/directional_matrix`: 115 → 228 ns; `shadow/directional_matrix_centered`: 108 → 241 ns.
  - **`shadow`'s point lights, atlas and defaults re-derived from correctness** (Part 0c, M4): `validate.py`'s
    `shadow_reference` (Rust's operation structure on exact values, IEEE 754's specials where they enter). 9 emitted
    rows. Rust 1.2.0 was wrong on 31 point-light rows and 334 atlas UV rows (ADR 0002 #49).
  - **The port's point-light faces and atlas UVs are now correct** (`src/shadow_math.cyr`): each face entry exact
    (0, ±1, ±p_k, or a quotient through `_sr_rq32`), the UVs `_sr_rq32` of exact integer quotients.
  - **`env`'s mip chain re-derived from correctness** (Part 0c, M4): each level the exact average of the exactly
    decoded texels, encoded once (`validate.py`'s `env_chain_exact`); 13 emitted rows (probe P24's levels near a
    threshold, ties, signed zeros, NaN), and `env.cr.tsv` is removed. Rust 1.2.0 was right on the 20 recorded chains
    and wrong on 6 emitted ones (ADR 0002 #48).
  - **The port's mip chain is now correct** (`src/env_cpu.cyr`): f16 levels as exact integers, sRGB colour levels in
    f64 with a bound and a fallback through the new `_sr_mp_root5` (`src/crsum.cyr`) that always ends, alpha exact.
    Rust's f32-sequence sRGB helpers are removed. `env/face_mip_chain_128_srgb`: 1.44 → 1.46 ms.
  - **`pbr_material` and `env` (but its mip chain) re-derived from correctness** (Part 0c, M4). `validate.py`'s
    `env_reference` decodes the exact b / 255, encodes the byte of the exact srgb(l) (IEC 61966-2-1's exact
    constants; half away from zero), and box-filters (a + b + c + d)/4 exactly; `pbr_material`'s fields are copies.
    4 emitted rows. Rust 1.2.0 was wrong on 4 decode, 28 encode and 10 downsample rows (ADR 0002 #47); `pbr_material`
    was right.
  - **The port's face codecs and box filter are now correct** (`src/env_cpu.cyr`): `tables`' correct decode table,
    255 exact encode thresholds (`src/tables_data.cyr`'s `_SR_SRGB8_ENC`, generated by `gen_tables.py` and re-checked
    exactly by `tests/env_cpu.tcyr`), `color`'s exact alpha byte, and `_sr_cr_sum_f32` for the box filter. The mip
    chain keeps Rust's sequence until its bite.
  - **The port's clip sampling wraps its time exactly** (`src/animation.cyr`): an exact f64 pair (`_sr_wrap_time`)
    through the bracket (`_sr_bracket_w`: exact comparisons, t by the new `_sr_rq32`), the lerp (`_sr_lerp_w`) and
    slerp. An f32 time keeps its paths.
  - `validate.py`'s decimal π stops its series once a term is below the working precision. The value is the same, and
    `validate.py` takes 22 s instead of 30.8 s.
- **The Cyrius port begins** (2.0.0; plan `docs/development/soorat-port-plan.md`, ADRs 0001 and 0002).
  - **M0 step 1** ran 11 probes, recorded in `docs/development/port-parity.md` §1, with their sources in
    `scripts/probes/`.
  - **M0 step 2** ran `cyrius port`. The Rust 1.2.0 crate (`Cargo.toml`, `src/`, `tests/`, `benches/`,
    `examples/`, `supply-chain/`, the bench history) moved to **`rust-old/`**. It is frozen as the oracle and
    never edited.
  - The repository root is now the Cyrius project: `cyrius.cyml`, `src/main.cyr`, `tests/soorat.*`.
- **CI** checks both trees: a Cyrius job (`cyrius deps --locked`, build, test, `audit`) and the oracle's Rust
  jobs, now in `rust-old/`. The Rust coverage job is dropped, since the oracle no longer changes.
- **Release:** `release.yml` is now the Cyrius workflow. It matches `N.N.N` tags only and **no longer publishes
  to crates.io**, so a future tag can't republish the frozen Rust crate.
- `scripts/version-bump.sh` bumps `VERSION` only; `cyrius.cyml` reads it. `scripts/bench-history.sh`
  re-measures the oracle in `rust-old/`.

### Performance
- **Part 0c, `color`** (correctness costs time): `color/lerp` 39 → 83 ns, now 79× Rust, outside plan §11's 10–50×
  band; `color/luminance` 11 → 29 ns, 38× Rust.

### Added
- **The port's M0 machinery** (steps 3–8, 2026-11-15; port plan §4):
  - **`scripts/oracle/`**: the golden generator, driving the `rust-old/` oracle. It writes `tests/golden/{constants,layout,math}.tsv` (1,473 rows) with the new f32 token `g:`. Two runs are byte-identical, and `--check` refuses another platform.
  - **`scripts/oracle/validate.py`** re-derives every math row bit for bit without Rust, and writes `math.e.tsv`: 1,149 class-E rows where Rust's formula in f64, rounded once, beats Rust's f32 output.
  - **`tests/parity.tcyr`**, `parity_core.cyr` and `ulp.cyr`: the replay harness, from pravash, with f32 tokens, class E and correctly rounded rows. It runs under `cyrius test`.
  - **`scripts/render_ref/`**: the class-G render corpus, `tests/golden/render/` (12 scenes from 1.2.0's public API, adapter-pinned, byte-deterministic).
  - **`scripts/surface_parity.py`, `rust_test_ledger.py`, `bench_record.py`, `doc_examples.py`, `upstream_ledger.py`**, with `docs/development/rust-test-ledger.md` and `docs/benchmarks-rust-v-cyrius.md` (generated), and a `port-tooling` CI job.
  - **ADR 0002 row 16:** correctly rounded f32 transcendentals.
- **M1 parts a–c, the first ported modules** (port plan §7; measurements in `docs/development/port-parity.md` §2):
  - **error** — `SR_ERR_*` codes for `RenderError`'s variants, with their names and messages (`src/error.cyr`).
  - **log** — `tracing`'s events on sakshi (`src/log.cyr`; ADR 0002 row 17: field values come later).
  - **math** — `math_util`, computed in f64 and rounded once (D4 rule b, `src/math.cyr`). All 1,436 golden rows
    pass: 287 identical to Rust, and 1,149 bit-identical to the f64-once value, which beats Rust's f32 result.
  - **mathx** — Rust's f32 `clamp` (−0 kept), `round` (half away from zero) and saturating `as u8`.
  - **layout** — the 19 GPU types, generated by `scripts/oracle/gen_layout.py` and measured on the compiled
    structs: all 19 match Rust's sizes and offsets.
  - **color** — everything but the `optics` half and serde (`src/color.cyr`). All 3,397 rows are identical to Rust.
  - **lights**, **lod** — all 1,836 rows pass. On the 28 spot-light cone cosines where glibc's `cosf` misrounds,
    the port gives the correctly rounded value (`tests/golden/lights.cr.tsv`).
  - 58 Rust tests ported (`tests/{error,math,color,layout,lights,lod,integration}.tcyr`); benchmark twins for
    `color/*` and `vertex/bytemuck_cast_100`, and `math/*` extras (`tests/{math,color}.bcyr`, `bench-history.csv`).
  - `dist/soorat.cyr`, the bundle `cyrius distlib` writes from `[lib]`; CI checks it is current, runs
    `cyrius test --bounds`, and checks the generated layouts.
- **M1 part d: f16 and sRGB** (`src/tables.cyr`; `src/tables_data.cyr`, generated from the oracle by
  `scripts/oracle/gen_tables.py`). These are `environment`'s crate-private conversions, which M4's face encoding
  calls. Four `environment` tests are ported (`tests/tables.tcyr`), with `tables/*` benches (`tests/tables.bcyr`).
  All 5,215 golden rows pass:
  - f16 ⇄ f32 is identical to Rust on every subnormal half, every exponent's mantissa edges and every rounding
    midpoint ± 1 ulp;
  - sRGB is identical except on the 3 rows where glibc's `powf` misrounds, where the port gives the correctly rounded
    value (`tests/golden/tables.cr.tsv`);
  - the 256-entry decode table is Rust's own.
- **M1 part b2: colour's `optics` half and serde, both opt-in.** M1 is complete: every M1 public item and every M1
  Rust test is ported.
  - **`optics`** (`src/color_optics.cyr`) — `SrColor_from_prakash`, `to_prakash`, `from_temperature` and
    `from_wavelength` over an optional prakash 2.15.2 (`[features] optics`), bundled by the new `[lib.optics]`
    profile as `dist/soorat-optics.cyr` (ADR 0002 #18). All 1,704 golden rows match Rust's, replayed by their own
    harness (`tests/parity_features.tcyr`) so the core replay compiles without prakash. `to_prakash` writes into the
    caller's `Rgb` and allocates nothing; `from_temperature` and `from_wavelength` leave prakash's 24-byte `Rgb` on
    the bump heap per call (filed at prakash, ledger L21).
  - **serde** (`src/json.cyr`) — `SrColor_to_json` and `SrColor_from_json` on bayan, bundled by the new
    `[lib.serde]` profile as `dist/soorat-serde.cyr` (ADR 0002 #19). Every one of serde_json's documents reads back
    to Rust's bits (177 rows); three documents bayan's tree can't read yet are pending rows (bayan's open issues).
    Opt-in because including bayan grows a binary by ~372 KB (49 KB → 421 KB measured).
  - Cyrius-only `SR_ERR_DESERIALIZE` (12). 5 Rust tests ported (`tests/color.tcyr`, `tests/color_optics.tcyr`);
    `json/*` and `color_optics/*` benches.
  - CI resolves `cyrius deps --locked --features optics` and checks all three bundles.
- **M2 part a: sprites and batches** (`src/sprite.cyr`, `src/batch.cyr`; ADR 0002 #20).
  - `UvRect`, `Sprite` (builders mutate in place), `SpriteBatch` (freelist-backed, stable `sort_by_z`).
  - `batch_to_vertices` and its `_into` / `_u32` forms, quads straight into caller buffers or a frame arena.
  - 638 golden rows pass. The u16 limit batches are FNV-1a digests, truncation included. On the one rotated batch
    where glibc's `sinf`/`cosf` misround, the port gives the correctly rounded corners.
  - `UvRect` and `Sprite` JSON in the serde profile: 117 more `json` rows pass.
  - 38 Rust tests ported (all of `sprite.rs`, `pipeline.rs`'s 16 batch tests, 7 integration tests).
  - 13 bench twins (`sprite/*`, `pipeline/batch_to_vertices_*`, `vertex/quad_generation_100`).
- **M2 part b: text, UI and debug geometry.** M2 is complete.
  - `src/text.cyr` (`BitmapFont`, `TextBatch`, UTF-8 text: ADR 0002 #21), `src/ui.cyr` (`UiPanel`, `UiLabel`
    borrowing its text, `UiBatch`) and `src/debug_geom.cyr` (`LineBatch` and its wire shapes).
  - **`physics-debug`** (`src/debug_collider.cyr`): `LineBatch::collider` over an optional impetus 2.0.0, bundled by
    the new `[lib.physics-debug]` profile (ADR 0002 #22). `tests/parity_optics.tcyr` became
    `tests/parity_features.tcyr`, replaying every optional feature's rows.
  - 690 golden rows pass (`text` 479, `debug` 151, `debug_collider` 60), one through its correctly rounded row.
  - 31 Rust tests ported; `debug_draw/*` twins.
- **M3 part a: primitives, viz and terrain** (`src/primitives.cyr`, `src/viz.cyr`, `src/terrain.cyr`; ADR 0002 #23).
  - `sr_cube`, `sr_sphere`, `sr_plane`, `sr_cylinder`; the visualization helpers (`unit_t` and kin, heat and signed
    colour maps, XZ heatmaps, height fields, lattice indices), with Rust's closures as a function and a context
    pointer; `sr_generate_terrain` and `sr_flat_heightmap`. Meshes go into the caller's `SrMeshData` from the
    caller's allocator; `material_index: None` is `SR_MATERIAL_NONE`.
  - 637 golden rows pass (`primitives` 28, `viz` 599, `terrain` 10). The geometry is f64 rounded once (D4 rule b),
    and 36 rows match that value where Rust's f32 differs: by up to 70 ulp on cylinders, 33 on spheres, 2 on
    height-field and terrain normals.
  - All 37 Rust tests ported (`tests/{primitives,viz,terrain}.tcyr`, a winding check in `tests/support.cyr`);
    `terrain/*` and `primitives/sphere_32x16` twins (`tests/geom.bcyr`). `create_terrain_mesh` moved to M6 (GPU).

- **M3 part b: animation** (`src/animation.cyr`; ADR 0002 #24), all but the glTF loader (part c).
  - `SrJoint`, `SrSkeleton`, `SrJointUniforms_default` / `_set_joints`, `SrKeyframe`, `SrAnimationChannel`,
    `SrAnimationClip` and `SrAnimationClip_sample`; brackets (Rust's binary search, so unsorted tracks match too),
    linear and rotation interpolation, `sr_slerp`, `sr_build_keyframes`, local and world transforms.
  - Joint chains accumulate in f64 and round once per joint. On the 64-joint chain, Rust's f32 leaf is 183 ulp from
    that value.
  - **CUBICSPLINE plays back as the glTF cubic Hermite spline** (ADR 0002 #13): channels keep their interpolation mode
    and keys their tangents (`sr_interpolate_cubic`). Rust 1.x drops the tangents and plays linearly.
  - 1,777 golden rows pass (`tests/golden/animation.tsv`), 520 as class E. 19 of 21 Rust tests ported, with Cyrius-only
    tests for the spline (class R), fmod and crmath (`tests/animation.tcyr`); `animation/*` twins (`tests/animation.bcyr`).
- **`src/crmath.cyr`**: correctly rounded f64 `sin` and `acos`, vendored from kimiya 2.0.1 by `scripts/vendor_crmath.py`
  (29 functions, 26 MPFR tables; `--check` against `../kimiya`). It is upstream ledger L1's stand-in, due at M5 and
  needed now: ganita's `acos` is up to 2 ulp from glibc's on 21.8 % of a dense grid. One slerp row, whose weights
  cancel to exactly 0, showed it. Every binary that includes soorat carries its tables (+20.2 KB); one that reaches
  slerp also carries its code (+36.6 KB in all).
- **`_sr_f32_fmod`**: Rust's f32 `%`, exact on the integer significands, for `rem_euclid` (ledger L22).
- `scripts/oracle/validate.py` re-derives every animation row, emulating Rust 1.100's `partition_point` and glibc's
  f32 trigonometry within 1 ulp. Its f64 reference now uses its own correctly rounded `sin` and `acos` (80-digit
  decimal arithmetic) rather than glibc's.

- **M3 part c: the glTF loader**, the opt-in `gltf` profile (`src/gltf.cyr`, `dist/soorat-gltf.cyr`; ADR 0002 #25). M3
  is complete.
  - `sr_load_gltf_meshes` and `sr_load_gltf_animations` load GLB and JSON-text glTF on bayan's tree into the caller's
    allocator. They decode through an arena reset per call, so the global heap does not grow across loads.
  - Every verdict is gltf-json 1.4.1's, its schema transcribed field by field. That includes serde's `null` and
    default rules, indices taken `as u32`, every enum, and the accessor, primitive, camera, texture and root hooks.
  - The reader follows gltf's: views and strides, sparse accessors (gltf's merge), normalized integers, and a matrix
    joint decomposed in f32. CUBICSPLINE keys keep their tangents.
  - 292 golden rows over 146 fixtures (`tests/golden/gltf/`): 266 identical, 1 correctly rounded, 25 named under
    ADR 0002 #14 (where Rust panics, or bayan's verdict differs from serde_json's).
  - `scripts/oracle/validate.py` re-derives all 117 accepted documents from the fixture bytes.
  - All 5 `gltf_loader.rs` tests and `animation.rs`'s 2 loader tests ported (`tests/gltf.tcyr`, `tests/animation.tcyr`),
    with tests for each ADR #14 input. `gltf/*` load-time benches (`tests/gltf.bcyr`).
  - `Model` and `load_model` moved to M6 (GPU). bayan's differences are noted on its open issues, and its nesting cap
    is filed (ledger L23).
  - The profile costs a binary ~479 KB (bayan's tables 372 KB): opt-in, as serde is.

- **M4 part a: shadow math** (`src/shadow_math.cyr`; ADR 0002 #26).
  - `sr_directional_light_matrix(_at)`, `sr_compute_practical_splits`, `SrPointShadowMap_new`, the atlas tile math
    (`sr_atlas_columns`, `sr_tile_viewport(_in)`, `sr_tile_uv(_in)`), the uniforms' defaults, `SR_MAX_CASCADES` and
    `SR_DEFAULT_SHADOW_MAP_SIZE`.
  - The matrices and splits are computed in f64 and rounded once. 6,972 golden rows pass, 1,539 as class E. Where an
    intermediate overflows f32, Rust's results are infinite or NaN and these stay finite.
  - All 23 `shadow.rs` tests ported (`tests/shadow_math.tcyr`); the four `shadow/*` twins (`tests/shadow.bcyr`).
  - The depth maps, the pass and the cascaded and atlas textures stay in M7.

- **M4 part b: environment's CPU half and the PBR material** (`src/env_cpu.cyr`, `src/pbr_material.cyr`,
  `src/pbr_optics.cyr`; ADR 0002 #27).
  - The cube faces' sRGB and f16 codecs, the 2×2 box downsample, the CPU mip chain and `sr_mip_level_count`.
  - `SrMaterialUniforms_default`, `_dielectric` and `_metal`.
  - In the `optics` profile, `SrMaterialUniforms_from_ior` (prakash 1.2.0's F0, as Rust computes it) and
    `sr_generate_brdf_lut`.
  - **The BRDF LUT is prakash 2.15.2's, not Rust 1.2.0's** (ADR 0002 #27). `sr_generate_brdf_lut` calls
    `pbr_integrate_brdf_lut`, whose split sum uses the image-based-lighting geometry remap (k = α/2) where 1.2.0 used
    the direct-lighting one. 1,557 of 2,048 bytes of a 32² LUT change, by up to 229. At low roughness, scale + bias
    now stays near 1 at every n·v; 1.2.0's fell to 9/255 at grazing angles.
  - 380 golden rows pass (`env` 197, `pbr_material` 69, `pbr_optics` 114 in the features harness). The 49 LUTs that
    differ from Rust's are class R: `validate.py` evaluates 2.15.2's formula independently and writes
    `tests/golden/pbr_optics.r.tsv`, which the harness reads as a new side table (`.r.tsv`, *accepted (R)*).
  - 10 Rust tests ported (`tests/env_cpu.tcyr`, `tests/pbr_material.tcyr`), with a test that threshold encoding
    matches the direct one, and one that pins the LUT's scale + bias at low roughness.
  - Extras `env/face_mip_chain_128_srgb` and `pbr/brdf_lut_32x32_256` (`tests/env.bcyr`). `create_brdf_lut_texture`
    moved to M6.

- **M4 part c: the render graph** (`src/render_graph.cyr`; ADR 0002 #28).
  - `SrRenderGraph_new`, `_default`, `_drop`, `_add_pass`, `_add_dependency`, `_set_enabled`, `_execution_order`,
    `_get_pass`, `_pass_count`, `_enabled_count`, `_forward` and `_forward_with_effects`; `SrRenderPassNode` and the
    `SR_PASS_TYPE_*` constants.
  - soorat's own CPU code, not mabda's `rg_*`, which records GPU work rather than ordering named passes. The graph is
    freelist-owned, names are copied (pointer, length) bytes, and the order is Rust's depth-first search made
    iterative: no recursion and no allocation at any depth.
  - 435 golden rows (`tests/golden/render_graph.tsv`), scripts of the public calls, all identical. `validate.py`
    re-derives each with an independent model.
  - All 10 `render_graph.rs` tests ported (`tests/render_graph.tcyr`), with Cyrius-only tests of a 3,000-pass chain,
    the search's scratch, copied names and freed memory. Extras `render_graph/build_forward_with_effects` and
    `render_graph/order_forward_with_effects` (`tests/render_graph.bcyr`).

- **M5 part a: the acoustic types and line renderers** (`src/acoustic.cyr`; the new `acoustics` profile,
  `src/acoustic_render.cyr` on goonj 2.3.2; ADR 0002 #29).
  - `SrAcousticColorMode`, `SrAcousticVisParams`, `SrDecayCurveParams` and their defaults, and `sr_acoustic_heat_map`,
    in `[lib]`, as Rust compiles them without the feature.
  - `sr_ray_paths_to_lines`, `sr_portal_to_lines` and `sr_coupled_decay_to_lines` on goonj's Cyrius types (f64), drawn
    into an `SrLineBatch`. Positions are computed in f64 and rounded once; the decay's exp and log10 are correctly
    rounded, from `src/crmath_ext.cyr` (kimiya 2.0.1's, ~33 KB of tables, so in the profile only).
  - 637 golden rows: `acoustic` 81 (A) and `acoustic_render` 556 (E, 410 accepted through `acoustic_render.e.tsv`), all
    passing; `validate.py` re-derives each. The acoustic rows have their own replay, `tests/parity_acoustics.tcyr`.
  - 20 of `acoustic_render.rs`'s 35 tests ported (`tests/acoustic_render.tcyr`), with Cyrius-only layout, NaN-band and
    curve-range tests. Extras `acoustic/ray_paths_64x8`, `acoustic/portal` and `acoustic/coupled_decay_100`.
  - goonj and hisab cost a binary ~329 KB; CI resolves `--features optics,physics-debug,acoustics`.

- **M5 part c: the thermal renderers** (`src/thermo.cyr`; the new `thermo` profile, `src/thermo_render.cyr` on ushma
  2.0.0; ADR 0002 #30).
  - `SrThermalColorMode`, `SrThermalVisParams`, `SrCycleDiagramParams`, their defaults and `sr_thermal_heat_map`, in
    `[lib]`.
  - `sr_thermal_grid_to_mesh`, `sr_temperature_profile_to_lines`, `sr_cycle_diagram_to_lines`,
    `sr_thermal_network_to_lines` and `sr_heat_flux_to_arrows` on ushma's Cyrius types; positions in f64, rounded
    once; the network's circle with correctly rounded cos and sin.
  - 248 golden rows: `thermo` 12 (A) and `thermo_render` 236 (E, 189 accepted), all passing, with their own replay
    (`tests/parity_thermo.tcyr`). All 24 `thermo_render.rs` tests ported. Extras `thermo/grid_32x32`,
    `thermo/flux_32x32`, `thermo/network_32` and `thermo/profile_100`.
  - `src/crmath.cyr` gained kimiya's correctly rounded `cos` (from `src/crmath_ext.cyr`, which keeps `exp` and
    `log10`).
  - ushma, with hisab and bayan, costs a binary ~712 KB; CI resolves
    `--features optics,physics-debug,acoustics,thermo`.

- **M5 part d: the fluid renderers** (`src/fluid.cyr`; the new `fluids` profile, `src/fluid_render.cyr` on pravash
  2.0.1; ADR 0002 #31).
  - `SrFluidColorMode`, `SrParticleColorParams`, its default and `sr_fluid_heat_map`, in `[lib]`.
  - `sr_particles_to_quads`, `sr_particles_to_billboards` and `sr_shallow_water_to_mesh` on pravash's Cyrius types;
    positions and normals in f64, rounded once; a particle's colour value in f64, narrowed once.
  - 151 golden rows: `fluid` 8 (A) and `fluid_render` 143 (E, 117 accepted), all passing, with their own replay
    (`tests/parity_fluids.tcyr`). All 15 `fluid_render.rs` tests ported. Extras `fluid/particles_quads_1000`,
    `fluid/particles_billboards_1000` and `fluid/shallow_water_64x64`.
  - pravash, with the bayan and thread leaves it uses, costs a binary ~457 KB; CI resolves
    `--features optics,physics-debug,acoustics,thermo,fluids`. Its 81.5 KB of static data per including compile is
    filed with pravash (L25).

- **M5 part b: the acoustic meshes**, completing `acoustic_render` (ADR 0002 #29).
  - `sr_pressure_map_slice`, `sr_mode_pattern_to_mesh` and `sr_directivity_balloon_to_mesh`, into an `SrMeshData` from
    the caller's allocator through viz's builders; vertices in f64, rounded once.
  - The balloon's gain lookup (which azimuth and elevation) follows Rust's f32 sequence, its sin, cos and acos
    correctly rounded to f32. In f64, f32 π's sine at the bottom pole (−8.7e-8) made neighbouring pole vertices break
    an azimuth tie differently, a jagged pole that failed Rust's own outward-winding test.
  - `src/crmath_exp.cyr` became `src/crmath_ext.cyr` (and briefly held `cos`, which part c moved to `src/crmath.cyr`).
  - 196 golden rows (154 accepted E); `acoustic_render` is 752, all passing. The remaining 15 `acoustic_render.rs`
    tests ported (all 35 now). Extras `acoustic/pressure_slice_32x32`, `acoustic/mode_pattern_32x32` and
    `acoustic/balloon_32x64`.

- **M5 is complete, and with it the CPU track (M0–M5).** The five parity harnesses and the three renderer test files
  gave the same outcome for every row on x86_64 ELF, aarch64 and x86_64 PE (port-parity §6.9).
  - **`em_render` follows in 2.1.0 (D7).** bijli 2.0.0, whose M7 carries the types it reads, has not shipped, so
    2.0.0 goes without the `em` feature. Its 37 Rust tests and 15 public items are deferred in the ledgers.

- **M4 is complete.** The profiler and capabilities moved to M6: Rust soorat re-exports mabda 1.0's types for both, and
  mabda becomes a dependency there. mabda 4.2.0's profiler lacks pass timings and times an unbegun frame from clock
  zero, filed in mabda (ledger L24).
- **M6 begins: mabda 4.5.0 as the `gpu` profile's dependency** (2026-12-03; ADR 0002 #63).
  - `[deps.mabda]` at tag 4.5.0, **optional behind the new `gpu` feature**: the GPU half will be the `[lib.gpu]` profile,
    its sources including mabda themselves and its tests in their own files. The maintainer chose this over a plain
    dependency, which is prepended to every compile: probe P12 found mabda and its leaves add 2,208 B of static data,
    putting the fluids replay 256 B over the 128 KiB advisory. `cyrius deps --features …,gpu` vendors `lib/mabda.cyr`
    and `lib/hashmap.cyr`; the gate resolves with `gpu`.
  - **Probe P12** (`scripts/probes/bundle/run.sh p12`, port-parity §1.25): 0 warnings; production binary 999,640 B,
    602,328 B with DCE; mabda's static data 1,608 B; no name of mabda's clashes with `src/`, the profiles' dependencies
    or soorat's leaves.
  - **Class G's correctness reference is decided** (ADR 0003 #7): analytic scenes bit for bit, and lit scenes at sample
    pixels against the shading formula evaluated exactly, within a tolerance derived from WGSL's accuracy rules.
  - **M6 part a, first bite: the `[lib.gpu]` profile, compute and render targets** (port-parity §7.1).
    `dist/soorat-gpu.cyr` is the core plus `src/compute.cyr`, which includes mabda after mmap, dynlib and sakshi.
    `sr_create_storage_buffer(_empty)` keep Rust's usage (COPY_SRC only when not read-only) and `create_buffer_init`'s
    padded size; the filled one takes the queue, since mabda's wgpu route has no writable mapped range at creation
    (ADR 0002 #64). The re-exported mabda items (ComputePipeline, PingPongBuffer, the workgroup and dispatch helpers,
    RenderTarget and its builder) are mabda's own in one namespace (ADR 0002 #3). tests/compute.tcyr: 9 of Rust's 11
    tests and soorat's own, 29 assertions.
  - **M6 part a, second bite: Texture, TextureCache and the GPU harness** (port-parity §7.2; ADR 0002 #65).
    - **`scripts/gpu_test.sh`** builds and runs `tests/gpu_*.cyr` on the device, the way mabda's consumers are built
      (cycc object, mabda's pinned launcher and static wgpu-native), logging to `build/logs/` first; each check sits in
      a validation error scope. A dev-box gate: CI can't run it.
    - **`src/texture.cyr`**: `SrTexture` (Rust's sRGB and linear RGBA8 formats and usage, its checks in its order, the
      device's limit 8192: L28, filed in mabda) with `from_bytes` on **chitra 1.4.1**, which joins the `gpu` feature
      (probe P31: +14,504 B of static data, about +192 KB with DCE; the maintainer's decision); `SrTextureCache` on
      soorat's own open-addressing table (the stdlib's u64 map can't hold key 0); the two mabda 1.0 helpers mabda 4.5.0
      lacks, `sr_create_default_sampler` and `sr_copy_texture_to_texture`. `CubemapTexture` is mabda's own cube texture
      (`gpu_texture_create_cube`, a face upload per layer), as the other re-exports are; `from_pixel_buffer` (the `ranga`
      profile) comes later in M6.
    - **Tests:** tests/texture.tcyr, all 5 of Rust's tests and soorat's own (70 assertions); tests/gpu_texture.cyr on the
      Radeon (38 assertions: every constructor, a PNG decoded and two inputs refused, the sprite bind group, the cache,
      a padded storage buffer read back, a texture copy read back byte for byte). Three mutations each fail it.
    - **Speed:** `texture/cache_lookup_1000` (new) 18.2–19.2 µs for 1,000 hits; not yet in a recorded run (the machine
      was loaded).
  - **M6 part a, third bite: `Texture::from_pixel_buffer` and the `ranga` profile** (port-parity §7.3; ADR 0002 #66).
    `[lib.ranga]` is the `gpu` profile plus `src/texture_ranga.cyr` on ranga 2.4.0 (probe P32: +1,112 B of static data,
    about 10 KB with DCE). Rust's RGBA8-only check, then `from_rgba`; tests/texture_ranga.tcyr refuses the other five
    formats, tests/gpu_ranga.cyr uploads an RGBA8 buffer on the device. The feature is ranga's implicit one
    (`--features gpu,ranga`): cyrius 6.7.18 never activates a dependency through an explicit feature of its own name,
    filed as L29. **Part a is complete.**
  - **M6: `Material`** (port-parity §7.4; ADR 0002 #67): `src/material.cyr` in `[lib.gpu]` and `[lib.ranga]`, a mesh's
    base-colour texture, colour factor and bind group, owned; `new` and `default_material`. tests/material.tcyr (Rust's
    one test, as the struct's layout) and tests/gpu_material.cyr on the device (10 assertions).
  - **M6 part a reworked onto mabda's @public API** (port-parity §7.5; ADR 0002 #64–#67; the maintainer's call). Every
    GPU function takes mabda's GpuContext and nothing in `src/` calls mabda's `@internal` wgpu layer, so the GPU half runs
    on wgpu, native AMD and native NVIDIA alike. Textures are sampleable mabda textures with a mabda sampler (no `view`
    field: mabda's record holds it); `copy_texture_to_texture` is mabda's `gpu_texture_copy_rect`; the storage buffers
    lose their queue parameter and labels. The GPU tests use public calls too and now read every upload back byte for
    byte (37 + 8 + 12 assertions on the Radeon).
  - **M6 part b, first bite: the sprite pipeline** (port-parity §7.6; ADR 0002 #68, #69). `src/sprite_pipeline.cyr` in
    `[lib.gpu]` and `[lib.ranga]`, on mabda's public render tier: `SrSpritePipeline` (`new`,
    `texture_bind_group_layout`, `update_projection`, `draw`, `draw_with_buffers`, `draw_batched`, `draw_into_pass`),
    `SrSpriteBuffers` (×1.5 growth), `SrFrameStats` and `SrSpriteBatchDrawParams`. The draws return 0 or SR_ERR_OTHER
    and write their statistics at `out`, where Rust's can't fail (wgpu panics).
    - **Shaders:** Rust's `sprite.wgsl` is in `shaders/`, verbatim, embedded as `SR_WGSL_SPRITE` (`[embed]`, carried by
      both GPU profiles). `scripts/gpu_test.sh` generates the same embed module for the GPU programs, and
      `gen_layout.py`'s cross-check reads soorat's shaders where they're ported.
    - **A Rust defect** (#68): `update_projection` skipped only a zero or negative size, so a NaN size wrote a NaN matrix
      and an infinite one a degenerate matrix. The port skips any side that is not a positive finite f32.
    - **Class G's first scenes** (ADR 0003 #7, analytic): every pixel against an integer model of the definitions
      (coverage by pixel centres; channels of 0 and 1, which every conversion maps exactly; alpha 0 or 1). A 48 × 40
      scene through `draw_batched` (two cached textures and the fallback, z order against push order, overlap, alpha 0,
      edge clipping), the clear alone, draws loading the target, `draw_into_pass` in the caller's pass, and Rust's
      tinted quad on its sRGB target. Rust's `sprite_grid` scene needs the sampled half's tolerance (sRGB, translucent
      blends).
    - **Tests:** tests/sprite_pipeline.tcyr (Rust's 2 tests and soorat's own, 45 assertions: every projection entry
      exact over 14 sizes, 8 refusals), tests/gpu_sprite.cyr on the Radeon (Rust's 3 smoke tests and the scenes, 76
      assertions). 17 mutations each fail it.
  - **M6 part b, second bite: the line pipeline and the depth buffer** (port-parity §7.7; ADR 0002 #70).
    `src/line_pipeline.cyr` (`SrLinePipeline`: `new`, `update_view_proj`, `draw`, `draw_into_pass`; `SrLineVertex_layout`,
    mabda's line preset) and `src/mesh_pipeline.cyr`'s `SrDepthBuffer` (a mabda Depth32Float target; `new` clamps a
    zero side to 1, `resize` keeps the old target when refused), in both GPU profiles; Rust's `line.wgsl` verbatim in
    `shaders/` (`SR_WGSL_LINE`). Line draws upload straight from the batch's array.
    - **Class G:** every pixel of the line scenes against an integer model: axis-aligned lines through pixel centres
      with their ends past the edges (every line rasterization rule covers the same pixels there), the depth test with
      writes off (a line behind the cleared ½, a later line winning at a crossing, the buffer reading back ½), alpha 0,
      `draw_into_pass`, and the identity view-projection of a new pipeline.
    - **Tests:** tests/line_pipeline.tcyr (Rust's `line_vertex_layout`, read back from mabda's pipeline descriptor; 16
      assertions), tests/mesh_pipeline.tcyr (Rust's `depth_buffer_format`; 9), tests/gpu_line.cyr on the Radeon (28).
      15 mutations each fail it.
  - **M6 part b, third bite (a): the mesh pipeline's CPU half** (port-parity §7.8; ADR 0002 #71). `src/mesh_uniforms.cyr`
    in the core library: `SrCameraUniforms_set_model` and the `Default`s of CameraUniforms, LightUniforms and
    ShadowPassUniforms.
    - **A Rust defect:** set_model's normal matrix was an f32 sequence (cross products, det, 1/det, products) with an
      f32 det against the 1e-10 threshold. It was wrong on 115 of 139 rows, and an f32 det overflow zeroed the whole
      matrix. Each entry is now the exact cofactor over the exact det rounded once, or the cofactor when |det| ≤
      1e-10f32, compared exactly: f64 with a proven bound, else exact signs and bisection.
    - **A new golden module, `mesh`:** 142 rows from `validate.py`'s `mesh_reference`, replayed by tests/parity.tcyr
      (the corpus is 28,391 rows in 30 modules).
    - **Tests:** tests/mesh_uniforms.tcyr (Rust's 13 CPU tests; 600 matrices with every fast path off; 25 assertions).
      20 mutations each fail the replay or the tests.
    - **Speed:** `mesh/set_model_1000` (new) about 330 ns a matrix (first cut 573 ns; the fast path is now inline).
  - **M6 part b, third bite (b): Mesh and MeshPipeline** (port-parity §7.9; ADR 0002 #72). `src/mesh_pipeline.cyr`
    gains `SrMesh`, `SrMeshDrawParams` and the PBR `SrMeshPipeline`, with Rust's four bind groups, culling, blending
    and depth (Less, written, cleared to 1 by each draw). Rust's `pbr.wgsl` is verbatim in `shaders/`
    (`SR_WGSL_PBR`). `create_shadow_bind_group` moves to M7 with its `ShadowMap`. The sprite, line and mesh pipelines
    now share `_sr_uniform_buffer` and `_sr_pass_begin`.
    - **Class G:** black image-based lighting and no lights make pbr.wgsl's colour an exact 0, so coverage,
      back-face culling, depth (an alpha-0 quad in front hides the one behind), `draw_into_pass`, a camera moved by
      exact pixels and a material at alpha 0 are checked at every pixel.
    - **Tests:** tests/mesh_pipeline.tcyr (21 assertions), tests/gpu_mesh.cyr on the Radeon (36). 16 mutations each
      fail it.
  - **M6 part b, third bite (c): class G's lit scenes** (port-parity §7.10; ADR 0003 #7). The specifications' sources
    show that WGSL's accuracy table governs the shader's arithmetic and Vulkan governs the formats, but nothing bounds
    the interpolation of vertex outputs. The maintainer chose to design the lit scenes around it, with one stated
    assumption: an interpolated value lies within 2^-20 of the exact one.
    - **`scripts/oracle/gen_lit.py`** (new; CI checks it) derives, by an exact interval evaluation of pbr.wgsl's lit
      path with each operation widened by its WGSL rule, the f16 values a conforming device may write. It writes
      `tests/lit_cases.cyr`, and each range must hold the formula's exact value and a plain f32 run.
    - **tests/gpu_lit.cyr** (new): five cases (dielectric, metal, half-metal, grazing Fresnel, the roughness floor) on
      an rgba16float target; every pixel inside its 3–4-value range on the Radeon (30 assertions). 10 mutations, 5 in
      the port and 5 in the reference, each fail it. **Part b is complete.**
  - **M6's rest** (port-parity §7.11; ADR 0002 #73–#75):
    - **`src/gpu_error.cyr`** (new): `sr_error_from_gpu(code)` maps mabda's GPU_ERR_* codes as Rust's
      `From<GpuError>`: five kinds keep theirs, none is SR_ERR_NONE, and every other code is SR_ERR_OTHER.
    - **mabda's own types:** Rust re-exports mabda 1.0's profiler, capability record, WebGPU limits and instance
      buffer. In 2.0 they are mabda's own functions, and the Rust tests run on them: tests/mabda_reexports.tcyr
      (error.rs's 5, vertex.rs's 2, instancing.rs's 4; 24 assertions) and tests/profiler.tcyr (8; 13 assertions).
    - **`src/capabilities.cyr`** (new): `SrSooratCapabilities_meets_soorat_requirements(caps)` (a function, since
      Cyrius can't implement a trait for mabda's record) and `sr_check_soorat_uniforms(out)` with eight
      `SrUniformCheck` records; tests/capabilities.tcyr (4 Rust tests, 18 assertions).
    - **`sr_create_terrain_mesh`** uploads `sr_generate_terrain`'s mesh from the caller's arena. tests/gpu_mesh.cyr
      reads it back byte for byte.
    - **Combined profiles** (the maintainer's decision): a function that needs two optional features lives in a
      profile that combines them, with a bridge file and Rust's signature. **`[lib.gpu-optics]`** is `gpu` plus the
      optics modules and `src/pbr_optics_gpu.cyr`, which holds `sr_create_brdf_lut_texture`; tests/gpu_optics.cyr (12
      assertions) reads the LUT's texels back and samples it as linear data. **`[lib.gpu-gltf]`** is `gpu` plus the
      glTF modules and `src/gltf_model.cyr`, which holds `SrModel` and `sr_load_model`: Ok, or Err(MODEL), Err(TEXTURE)
      or Err(OTHER), and an unreadable image is a white pixel. tests/gltf_model.tcyr and tests/gpu_model.cyr (20
      assertions) use the new fixtures in `tests/data/`. Each GPU program holds about 64 KB of static data.
    - integration.rs's `texture_cache_workflow` is in tests/texture.tcyr.
  - **M6's close** (port-parity §7.12): the gate; all nine GPU programs on the Radeon (265 assertions); 19 test files
    give identical per-function results on x86_64 ELF, aarch64 and x86_64 PE. **M6 is complete**: 102 of 102 surface
    items and all 60 portable Rust tests.
  - **M7 begins** (port-parity §8). The maintainer decided its class G: the 2^-20 design extends to shadow lookups and
    depth, IBL scenes are built so the colour can't depend on a varying normal, and skinning is the shader and its
    compile test, since Rust 1.2.0 has no skinned pipeline (ADR 0003 #7).
  - **M7 part a: shadow's GPU half** (port-parity §8.1; ADR 0002 #76). **`src/shadow.cyr`** (new, in every GPU
    profile): `SrShadowMap`, the depth-only `SrShadowPipeline` (`shaders/shadow.wgsl` verbatim, embedded as
    `SR_WGSL_SHADOW`), `SrCascadedShadowMap`, `SrShadowAtlas` and `SrMeshPipeline_create_shadow_bind_group`.
    - **Tests:** tests/shadow.tcyr (21 assertions, no device) and tests/gpu_shadow.cyr on the Radeon (55). Every texel
      of the shadow pass is checked against WebGPU's biased fragment depth, including the slope bias. 11 of 12
      mutations fail it; the constant bias lies inside the interpolation allowance and can't be seen.
  - **M7 part b: environment's GPU half** (port-parity §8.2; ADR 0002 #77). **`src/environment.cyr`** (new, in every
    GPU profile): `SrEnvironmentMap` (`from_faces` sRGB, `from_faces_hdr`, `solid_color`; each face's CPU mip chain from
    `sr_face_mip_chain`) and `SrIblBindGroup` (`new`, `layout`). The IBL layout's entries are now one helper,
    `_sr_ibl_layout_fill`, shared with the mesh pipeline's group 3.
    - **Tests:** tests/environment.tcyr (environment.rs's two type tests; 13 assertions) and tests/gpu_environment.cyr
      on the Radeon (38): every face and level read back exactly, the refusals, the sRGB format shown by sampling, and
      both layouts' groups drawn with. 10 of 11 mutations fail it; the 11th is equivalent.
  - **M7 part c: class G's shadowed and IBL scenes, Rust's smoke tests, the skinned shader** (port-parity §8.3; ADR 0002
    #78, ADR 0003 #7).
    - **`scripts/oracle/gen_lit.py`** derives two more scenes: the shadowed receiver (`gls_ranges`: lit pixels in case
      0's range, shadowed ones within ±2^-23 of 0, as signed f16) and the IBL sphere (`gib_case`: metallic 1 and 0,
      roughness 1, uniform maps, one colour per case).
    - **tests/gpu_lit.cyr** checks both on the Radeon (58 assertions); 8 of 8 mutations, 4 in the port and 4 in the
      reference, fail it.
    - **tests/gpu_pbr.cyr** (new) ports Rust's `pbr_mesh_with_shadow_and_ibl_renders` and
      `skinned_pbr_shader_compiles_for_backend` (18 assertions); `shaders/pbr_skinned.wgsl` is embedded for the test
      only.
  - **M7's close** (port-parity §8.4): the gate; all twelve GPU programs on the Radeon (404 assertions); M7's CPU test
    files identical on x86_64 ELF, aarch64 and x86_64 PE. **M7 is complete**: 39 of 39 surface items and all 4 Rust
    tests.
  - **M8 begins** (port-parity §9). The maintainer decided its class G: the post chain by uniform regions, SSAO by a
    flat unoccluded plane, PNG and BMP decoded back exactly and JPEG as the vendored encoder's own output; the
    selah-typed screenshot functions go in a `[lib.screenshot]` profile after a probe (ADR 0003 #7).
  - **M8 part a: hdr and postprocess** (port-parity §9.1; ADR 0002 #79).
    - **`src/post_uniforms.cyr`** (new, core): BloomUniforms and PostProcessUniforms' constructors and ToneMapMode.
      **`src/hdr.cyr`** and **`src/postprocess.cyr`** (new, every GPU profile): HdrFramebuffer, BloomPipeline and
      PostProcessPipeline, over `shaders/bloom.wgsl` and `shaders/postprocess.wgsl` verbatim.
    - **Golden module `post`** (new, 67 rows): BloomUniforms' texel size is the exact 1/width rounded once, where Rust
      rounds the width first past 2^24.
    - **`scripts/oracle/gen_post.py`** (new; CI checks it) derives the post chain's ranges; tests/gpu_post.cyr checks
      them on the Radeon (46 assertions) with Rust's composite test; 11 of 12 mutations fail it. tests/hdr.tcyr and
      tests/postprocess.tcyr hold Rust's 12 unit tests.
  - **M8 part b: ssao** (port-parity §9.2; ADR 0002 #80). **`src/ssao.cyr`** (new, every GPU profile): SsaoPipeline
    over `shaders/ssao.wgsl` verbatim; SsaoUniforms' constructors in `src/post_uniforms.cyr`, with golden rows. mabda
    has no single-channel format, so the occlusion renders into Rgba8 or Rgba16Float (L30, filed in mabda).
    tests/gpu_post.cyr adds class G's flat unoccluded plane (every pixel 1 within an f16 step) and Rust's
    `post_processing_and_debug_pipelines_build_and_run` (71 assertions in all); tests/ssao.tcyr holds Rust's 4 tests.
  - **M8 part c: gpu_particles** (port-parity §9.3; ADR 0002 #81). **`src/particle_params.cyr`** (new, core: the
    Defaults, `SR_MAX_PARTICLES`, the instance conversion) and **`src/gpu_particles.cyr`** (new, every GPU profile:
    GpuParticleSystem on mabda's compute tier over `shaders/gpu_particles.wgsl` verbatim). The `MAX_PARTICLES` golden row,
    pending since M0, now replays. tests/gpu_particles.cyr checks six particles after five steps against ranges
    `gen_post.py` derives, and Rust's two particle smoke tests (38 assertions); tests/gpu_particles.tcyr holds Rust's 5
    tests. 8 of 8 mutations fail it.
  - **M8 part d: the screenshot core** (port-parity §9.4; ADR 0002 #82). **`src/screenshot.cyr`** (new, every GPU
    profile): ScreenshotFormat, `sr_encode_pixels`, `sr_capture_render_target`, `sr_save_to_file`, encoding through
    selah 1.0.1's encoders vendored as **`src/selah_enc.cyr`** by the new **`scripts/vendor_selah_enc.py`** (D8's
    stand-in for L9; probe P34: +17 KB of static data). mabda reads no texture's size back, so the capture takes it
    from its caller (L31, filed in mabda).
    - **`scripts/oracle/check_screenshots.py`** (new; CI and the gate): stdlib PNG and BMP decoders and a JPEG structure
      check validate the 24 fixtures in `tests/golden/screenshot/`, which tests/screenshot.tcyr's encodings must equal
      (Rust's 7 core tests with them). tests/gpu_screenshot.cyr checks captures on the Radeon.
  - **M8 part e: probe P33, selah as the screenshot profile's dependency** (port-parity §1.29;
    `scripts/probes/bundle/run.sh p33`). selah 1.0.1's bundle adds 163,264 B of static data to a soorat compile, and on
    soorat's own leaves the compile holds 177,256 B, so it alone exceeds the compiler's 128 KiB advisory. Of that,
    113,376 B is `sandhi`, the HTTP client for selah's daimon and hoosh clients, which none of the six selah-typed
    functions reaches.
    - The gpu,ranga compile holds 82,344 B. With the bundle it holds 224,704 B. With the bundle less its HTTP and
      daimon modules it holds 116,872 B, under the advisory.
    - Filed **L32** in selah (a bundle without the HTTP client) and **L33** in sigil (six byte buffers declared as i64
      slots: 89,600 B reserved for 11,200).
    - The maintainer had selah fixed by a patch release. **selah 1.0.2** ships `dist/selah-core.cyr` without the
      network clients, and **probe P35** (port-parity §1.30) measures it at +54,776 B of static data. A gpu,ranga
      compile with it holds 116,728 B, under the advisory.
  - **M8 part e: the `screenshot` profile** (port-parity §9.5; ADR 0002 #83).
    - **`src/screenshot_selah.cyr`** (new; `[lib.screenshot]` = `gpu` plus it; the `screenshot` feature,
      `[deps.selah]` 1.0.2's core bundle) holds `sr_to_selah_format`, `sr_capture_screenshot`,
      `sr_capture_screenshot_region`, `sr_annotate_capture`, `sr_redact_capture`, `sr_copy_to_clipboard`, and
      `sr_screenshot_free` for the SlScreenshot record a capture returns (a version 4 id per RFC 9562, the time,
      the source).
    - **Tests:** tests/screenshot_selah.tcyr (Rust's 3 tests, 28 assertions: what the bridge passes to selah survives
      exactly; a redaction blackens exactly its pixel bounds). tests/gpu_screenshot_selah.cyr runs on the Radeon (19
      assertions): captures and regions equal the encodings of their pixels, the region's Rect is exact, and bad
      regions are refused.
    - **Mutation:** 9 of 12 mutations fail a test, and the 3 survivors are equivalent.
    - **Ledgers:** all 10 of screenshot.rs's Rust tests are ported, and only M9's 15 are pending. Surface: 734 ported,
      34 pending. L32 is shipped. L34 is appended to selah's cyrius spawn issue: x86_64-agnos lacks three names selah's
      spawn calls, and AGNOS is not among soorat's targets.
  - **M8's close** (port-parity §9.6).
    - **The gate** is clean, and all 16 GPU programs pass on the Radeon (539 assertions).
    - **Three targets:** M8's seven CPU test files, the parity harness among them, print identical output on x86_64
      ELF, aarch64 and x86_64 PE.
    - **The last bench twin:** `screenshot/encode_png_256`, tests/screenshot.bcyr. It takes 9.02 ms against Rust's
      461.65 µs: half is selah's row filter (data point on L9) and half is sankoch's deflate (L35, data point on selah's
      sankoch issue). All 35 Rust benches are twinned. The owed extras `texture/cache_lookup_1000` and
      `mesh/set_model_1000` are recorded.
    - **M8 is complete:** all 35 Rust tests are ported.
  - **M9 begins** (port-parity §10). The maintainer decided:
    - **sRGB stores** are checked within 0.6 of the exact byte (Direct3D 11.3's FLOAT → SRGB bound). This decides the
      presented frame, `examples/basic.rs`'s grid (not the corpus `sprite_grid` scene, which also needs decode and blend bounds: pending, corrected at part d).
    - **The end-to-end test and the example** take their Wayland window from mabda's MB5 client, as a support bundle
      (**L36**, filed in mabda).
    - **drm** comes only in a `[lib.drm]` profile (ADR 0003 #7).
  - **M9 part a: WindowConfig** (port-parity §10.1; ADR 0002 #84).
    - **`src/window_config.cyr`** (new, core): SrWindowConfig and its defaults, `new`, `aspect_ratio`, `present_mode`
      and `SrWindowConfig_eq`. `fullscreen` isn't carried (D5).
    - **Its serde_json form** is in `src/json.cyr`: serde_json's escapes, and serde's derive on reading.
    - **Golden module `window`** (new, 55 rows). The aspect ratio is the exact quotient rounded once; Rust rounds each
      side first and is an ulp off on 6 rows past 2^24.
    - **25 `WindowConfig` documents in `json`**, two waiting on bayan.
    - **Tests:** tests/window_config.tcyr holds window.rs's 8 tests and `window_config_integration` (30 assertions).
  - **M9 part b: drm** (port-parity §10.2; ADR 0002 #85).
    - **Probe P36** (§1.31) measured agnodrm 1.8.1's core bundle at +1,464 B of static data and about 11 KB with DCE.
    - **`src/drm.cyr`** (new; the `drm` feature and `[lib.drm]`, over the core) holds SrDriverVersion, SrCardInfo,
      `sr_list_cards`, `sr_driver_version` and `sr_supports_prime`. Results go in the caller's allocator.
    - **Filed in agnodrm:** **L37** (its queries leak 376 B a round onto the bump heap) and **L38** (its bundle doesn't
      compile off Linux; soorat includes it on Linux only and gives Rust's non-Linux answers elsewhere).
    - **Tests:** tests/drm.tcyr holds drm.rs's 6 tests (16 assertions). The kernel is the oracle: sysfs for the cards
      and drivers, and the test's own uapi ioctls for the version and PRIME. It passes on x86_64, aarch64 and PE.
    - **Mutation:** 7 of 10 mutations fail it. Every Rust test is now ported or accounted for.
  - **M9 part c: the surface glue** (port-parity §10.3; ADR 0002 #86).
    - **`src/surface.cyr`** (new, the GPU profiles): SrWindow and SrSurfaceConfig, `SrWindow_new_with_gpu`, `_resize`,
      `_current_texture`, `_format`, `_size` and `_drop`, on mabda's Wayland surfaces. The application passes its
      wl_display and wl_surface and the surface's size (D5). The format is Rust's: the first sRGB, else the first.
    - **Differs from Rust:** a refused resize keeps the surface's size, where Rust stores the refused one.
    - **Filed in mabda:** **L39** (the surface lives on the context: one window per GpuContext, and a surface that
      fails to configure can't be released) and **L40** (no alpha-mode accessor or choice; formats without a mabda id).
    - **`_sr_info`** (src/log.cyr): Rust's one INFO event, "window surface configured".
    - **Tests:** tests/surface.tcyr (70 assertions) runs mabda's public surface calls against fake backend slots:
      Rust's rules applied by hand to each case. 18 of 19 mutations fail it. Every public item of M9 is ported.
  - **mabda 4.5.1** (port-parity §10.4; ADR 0002 #86). At the maintainer's request mabda shipped L36, L39 and L40 as
    a patch release, checked on hardware from Hyprland (20 of 20).
    - **`[deps.mabda]` 4.5.0 → 4.5.1.**
    - **`SrWindow` makes a surface of its own** (`gpu_surface_wayland_new`): any number of windows per context, as
      Rust. It configures the first alpha mode the surface lists, as Rust (`SrSurfaceConfig.alpha_mode`, new), and
      releases the surface on every failure. The L39 and L40 workarounds are gone.
    - **Still different from Rust:** a refused resize keeps the size, and a format mabda has no id for (now only
      RGBA16Unorm) is skipped.
    - **Tests:** tests/surface.tcyr, 80 assertions (two windows on one context, RGB10A2, every failure releasing).
      18 of 19 mutations fail it; the survivor is equivalent.
  - **M9 part d: the end-to-end frame and the example** (port-parity §10.5; ADR 0002 #87; ADR 0003 #7 corrected).
    - **Decided:** the presented frame is `basic.rs`'s grid. The corpus's `sprite_grid` scene, which ADR 0003 had
      wrongly equated with it, stays pending: it needs sRGB-decode and blend bounds. mabda's client bundle comes from
      the pinned tag (`scripts/gpu_test.sh`), never a `[deps.mabda]` module.
    - **`scripts/oracle/gen_grid.py`** (new): the grid's colours and each channel's sRGB bytes, derived. Written to
      `tests/grid_cases.cyr`, and checked in CI.
    - **`tests/gpu_grid.cyr`** (new, 19): the grid offscreen at 1280 × 720 in RGBA8 and BGRA8 sRGB, every pixel within
      its bytes.
    - **`tests/gpu_window.cyr`** (new): `SrWindow` on a real Wayland window, the grid presented and read back, a
      resize, a second window on the context. It skips without a compositor.
    - **`examples/basic.cyr`** (new): Rust's `basic.rs` ported, on the shipped bundle and mabda's client.
    - **`scripts/gpu_test.sh`:** `--example NAME` builds and runs `examples/NAME.cyr`; the client bundle from the tag.
    - **The device suite on mabda 4.5.1:** 18 programs, 559 assertions.
    - **From Hyprland:** the window test passed 27 of 27 (BGRA8 sRGB, Opaque, the presented grid within its bytes at
      1260 × 1400 and at half size, a second window); the example ran until its window was closed, exit 0.
  - **M9's close** (port-parity §10.6): the gate is clean; the device suite passes 18 programs, 559 assertions; M9's
    four CPU test files give identical output on x86_64, aarch64 and PE.
    - **M9 is complete:** every public item and every Rust test through M9 is ported or accounted for (768 items
      ported, 430 tests). The corpus `sprite_grid` scene stays pending on two undecided bounds.

### Fixed (M6)
- **`face_mip_chain`'s NaN sign depended on the CPU** (ADR 0002 #48). An f16 level whose taps include a NaN, or both
  infinities, was summed in f64. IEEE 754 leaves a NaN's sign open, and x86 makes ∞ + −∞ a −NaN where ARM makes it a
  +NaN, so aarch64 wrote 0x7E00 where x86 wrote 0xFE00. The reference, `validate.py`, summed in Python floats and had
  the same flaw. Both now use integer logic with a fixed rule: the first NaN tap gives its sign, +∞ with −∞ gives +NaN,
  and otherwise the result is the infinity. Four emitted `env` rows pin the rule, and the corpus is 28,395 rows.

### Fixed (M5)
- The water's normals (`sr_shallow_water_to_mesh`, through `src/viz.cyr`'s height-field builder) took pravash's f64
  heights and dx as if f32-sized. A slope past 2^511 squared to ∞ and one whose factor underflowed read 0 (normals of 0
  for 0.7071 and 3.0·10^-19), a subnormal factor's few bits put slopes off by more than 16 ulps, and subnormal heights
  beside a near-tie put a term of the exact comparator below its fixed-range accumulator, which wrote below its stack
  buffer and crashed. The comparator is big numbers now, with no range to leave (ADR 0002 #57).
- Seven top-level byte buffers were declared `var g[N]`, which reserves N i64 slots, 8 × their N bytes: the colour
  constants, identity matrix, full UV rect, sRGB decode table (`scripts/oracle/gen_tables.py`), cube faces, XZ quad
  indices and the circle trig table. They are `u8[N]` now: 38,472 bytes less static data in every binary, which also
  keeps the acoustics replay under the compiler's 128 KiB static-data advisory.
- `validate.py` wrote class-E rows into Rust's row's token structure, so an output whose length the f64 formula
  changes (a heat flux of 1e30, which Rust's f32 skips as non-finite) kept Rust's length. It writes a fresh token list
  now; the existing side tables were byte-identical.
- The replay harness's three file-name buffers (`tests/parity_core.cyr`) were bare `var g[128]`, 1 KB each; they
  are `u8[128]`, which keeps the fluids replay under the 128 KiB advisory.

### Performance (M4)
- `_sr_debug` checks sakshi's level before measuring its message, where it ran `strlen` on every call. DEBUG is off by
  default. `render_graph/order_forward_with_effects` 371 → 319 ns (−14 %, two runs each).
- sRGB face encoding: the byte comes from 255 encode thresholds, found once with the correctly rounded path, instead of
  a correctly rounded `pow` per channel. The bytes are identical. `env/face_mip_chain_128_srgb` 5.0 → 1.4 ms (−72 %).

### Performance (M3)
- sphere: each column's `cos θ` and `sin θ` computed once, not once per ring (the same values).
  `primitives/sphere_32x16` 68.1 → 24.8 µs (−64 %). Every golden row is unchanged.
- joint chains: a joint's TRS matrix multiplied from locals, not stored and reloaded (the same values).
  `animation/compute_joints_16` 4.66 → 4.25 µs (−9 %), `compute_joints_64` 18.6 → 17.0 µs (−9 %),
  `compute_joints_64_unsorted` 20.0 → 18.1 µs (−9 %).
- slerp's correctly rounded `acos` and `sin` cost about 68 ns a call more than ganita's:
  `animation/sample_rotation_64x32` 20.6 µs with ganita's (one golden row fails), 38.1 µs correctly rounded (all pass).

### Performance (M2)
- debug geometry: each line's two vertices written inline, and a circle's `sin`/`cos` table cached for its segment
  count (the same values). `debug_draw/wire_box_100` 52.5 → 23.6 µs (−55 %), `wire_sphere_100` 566 → 153 µs (−73 %),
  `grid_10x10` 2.13 → 0.93 µs (−56 %). Every golden row is unchanged.
- sprite quads: the centre and half extents in one call. `pipeline/batch_to_vertices_1000` 94 → 88 µs (−7 %).

### Performance
- color: one typed f32 helper per formula instead of a ganita call per operation. `color/lerp` 75 → 37 ns (−51 %),
  `luminance` 20 → 11 (−45 %), `to_array` 11 → 5 (−55 %), `from_rgba8` 27 → 15 (−44 %), `from_hex` 30 → 19
  (−37 %). Every golden row is unchanged.
- math: straight-line f64 locals. `mul_mat4` 294 → 115 ns (−61 %), `look_at` 116 → 75 (−35 %), `normalize3`
  29 → 17 (−41 %). Every golden row is unchanged.

### Fixed
- `scripts/oracle/validate.py` wrote `normal_to_basis`'s class-E outputs as one `v:6` sequence instead of the golden
  row's two `v:3`, so the harness could never match them. It now keeps the golden row's structure.
- `scripts/rust_test_ledger.py` took a one-line helper (`fn f(k): i64 { … }`) to end at the next `}` line, and so
  reported it as an uncalled test group.
- `cyrius port`'s scaffold defects, repaired as cyrius issue 2026-11-08 describes:
  - CLAUDE.md, the roadmap and the CI workflows, which the port overwrote, are restored or merged;
  - `cyrius.cyml` reads `version = "${file:VERSION}"` instead of `0.1.0`;
  - `bench` is added to `[test] stdlib`;
  - the stubs are documented, so `cyrius audit` passes.

## [1.2.0] - 2026-11-15

**The final Rust release**, and the oracle for the Cyrius port (`docs/development/soorat-port-plan.md`, D1 and D2). It is a minor release because it adds public API: `PostProcessPipeline::set_bloom`/`clear_bloom`, `PostProcessUniforms::with_bloom_intensity` and the hidden `oracle` feature.

### Added
- **oracle** (hidden, non-default `oracle` feature): read-only hooks for the Cyrius port's golden-value generator (`docs/development/soorat-port-plan.md`, D1). They expose the crate-private helpers behind the public API: `math_util` and `viz`; animation's keyframe bracket, interpolation, slerp, sampler pairing and joint transforms; environment's sRGB/f16 conversions, sRGB decode table, face encode/decode, downsample and mip chain; the shadow atlas tile math; and the mesh normal matrix. **Not public API**: the module is `#[doc(hidden)]`, carries no stability promise and is not part of `full`. `tests/oracle.rs` (18 tests) checks that each hook agrees with the public path it backs, and that calling the hooks changes no public output.
- **postprocess**: `PostProcessPipeline::set_bloom` and `clear_bloom`, and `PostProcessUniforms::with_bloom_intensity`. They make the bloom composite (`fs_main` and bind group 1) reachable; see Fixed.
- 22 new tests (479 → 501 with all features): 18 oracle-hook tests, 2 GPU regression tests (damping, bloom) and 2 unit tests (bloom intensity, free surface). No benchmarked CPU path changed apart from the joint-matrix refactor (A/B under Changed).

### Changed
- `Skeleton::compute_joint_matrices` now goes through the extracted `animation::world_transforms` and `local_transform`, and environment maps build their mips through `face_mip_chain` and `srgb8_decode_table`. These are the same functions the oracle exposes. Output is unchanged, bit for bit. Speed is unchanged too: a same-machine A/B run of the old and new code, three alternating runs each, gave `compute_joints_16` 285–288 ns before and 275–286 ns after, `compute_joints_64` 1.10–1.18 µs before and 1.12–1.16 µs after, and `compute_joints_64_unsorted` 1.43–1.49 µs before and 1.42–1.49 µs after.

### Fixed
- The environment-map box downsample panicked on a zero size or a short input (unreachable from the public API, which validates both) → it returns an empty image.
- **Particle damping depended on the frame rate.** The compute shader multiplied velocity by `damping` once per step, so at 30 fps velocity decayed half as much per second as at 60 fps. `SimParams::damping` is now the factor per 1/60 s reference step, applied as `damping^(delta_time · 60)`, which is identical at 60 Hz. A GPU regression test fails on the old shader (x = 0.01667 against the expected 0.00833 at dt = 1/30).
- **Bloom was never composited.** `PostProcessPipeline` built only the `fs_no_bloom` entry point, so `BloomPipeline` output could not reach the image. Binding a bloom texture with `set_bloom` now switches to `fs_main`, which adds `bloom × intensity` before exposure and tone mapping. Without one, rendering is unchanged. A GPU test checks 0 → 0.5 → 0 as bloom is bound and cleared.

### Performance
- No performance change. The release run (2026-11-15T21:19Z) sits a median 7 % above the morning's final 1.1.0 run across all 35 benchmarks. That includes code untouched since then (`color/from_hex` +8 %, `shadow/directional_matrix` +10 %, `screenshot/encode_png_256` +15 %), so the shift is machine state, not code. The one benchmarked path this release touched (joint matrices) showed no difference in a same-machine A/B run (see Changed).

### Documentation
- **Known limitation, decided 2026-11-15:** glTF `CUBICSPLINE` samplers keep each key's value and drop its tangents, so playback between keys is linear (slerp for rotations). Values at key times are exact. A fix needs tangent storage in `Keyframe`/`AnimationChannel`, which would break their public struct literals, so Hermite interpolation lands in the Cyrius port (soorat 2.0, port plan ADR 0002 #13). `load_gltf_animations` documents this.
- `fluid_render::shallow_water_to_mesh`: pravash's `height` is the surface elevation η (depth is `height − ground`), so the mesh is already the free surface over any bathymetry. The 1.1.0 roadmap item "render `ground + height`" was wrong and is withdrawn; a regression test locks in the correct behaviour.

## [1.1.0] - 2026-11-15

### Changed

#### Language & dependencies (2026-11)
- **MSRV 1.89 → 1.100** (`rust-version = "1.100"`); edition 2024 remains the latest edition. selah 0.30 already requires 1.100, and impetus/pravash/bijli/ushma require 1.99.
- **Dependencies updated to latest compatible**: wgpu 29.0.1 → 29.0.4, ranga 0.29 → 1.0 (`PixelBuffer` accessors), selah 0.29 → 0.30, pollster 0.4 → 1.0, hisab 1.3 → 1.4, impetus 1.3 → 1.4, pravash 1.2 → 1.3, goonj 1.1 → 1.4.3, bijli 1.1 → 1.2, ushma 1.3 → 1.4, uuid 1.23 → 1.29, chrono 0.4.44 → 0.4.45; patch/minor floors raised for the rest.
- **wgpu stays on 29.x** — mabda 1.0.0 (the final Rust mabda) requires `wgpu ^29`; see `docs/development/dependency-watch.md`.
- **`hisab` is now optional** — only `acoustics` uses it, so the default build no longer pulls hisab/glam.
- `image` gains the `bmp` codec — `ScreenshotFormat::Bmp` previously failed at runtime unless another crate enabled it.
- `deny.toml` checks the all-features graph; stale `paste` advisory ignore and unused license allowances removed; `ttf-parser` (unmaintained, via winit → sctk-adwaita) ignored with justification.
- CI: clippy/test/doc/coverage on all features, macOS on `full`, new MSRV (1.100) job.

#### Behavior (2026-11 audit)
- **Visualization grids must be backed by their data** — a grid whose `product(dims)` exceeds its value count now yields an empty mesh (with a warning) instead of zero-filling, so output size stays proportional to input size.
- **Signed color modes are centred on zero** (`v / max|v|`) instead of on the data's midpoint — zero now always renders black (EM `Signed`, acoustic `SignedPressure`).
- **EM `Magnitude` mode colors `|v|`** (it colored the signed value, so −1 and +1 differed).
- **Field lines share one normalization** across all lines (weak lines no longer look as hot as strong ones).
- **Radiation patterns are looked up by azimuth φ** (bijli's NF2FF angles), with wrap-around, and the in-plane pattern fades toward the poles (previously looked up by polar θ, losing half the pattern).
- **Coupled decay curves fall** from 0 dB at `origin` (they rose as energy decayed).
- **Acoustic ray segments** are colored by the energy they carry (full energy to the first bounce).
- Shadow pass uses an explicit regular light view + `Face::Back` (same triangles rendered as before; the previous mirrored basis made `Face::Front` act as back-face culling).
- `RenderGraph::add_pass` with an existing name updates that pass instead of orphaning a duplicate.
- `SpriteBuffers` grow geometrically (×1.5) and cap at `MAX_SPRITES_PER_BATCH`.
- `DepthBuffer` textures are also `TEXTURE_BINDING` (sampleable, e.g. for SSAO).

#### Attributes (Sprint 2)
- `#[must_use]` added to ~50 pure functions across 17 files.
- `#[inline]` added to ~15 hot-path functions.
- `#[non_exhaustive]` added to `AnimationProperty` enum.
- `#[deprecated]` added to `Material` re-export (use `MaterialUniforms` for PBR).

#### Observability (Sprint 2)
- `tracing::debug!` spans added to 22 functions across 12 files (all pipelines, glTF loading, screenshot, DRM, particles, render graph).

### Added
- `shadow::directional_light_matrix_at(direction, center, extent, near, far)` — shadow frustum centred on a point (the existing function is anchored at the world origin, now documented).
- `Texture::from_rgba_linear` — `Rgba8Unorm` upload for non-color data (LUTs, normal/roughness maps).
- `Color::to_rgba8` — clamped, rounded 8-bit conversion.
- `GpuParticleSystem::live_count`, `GpuParticleSystem::capacity`, `gpu_particles::MAX_PARTICLES`.
- `tests/shaders.rs` — naga parse + validation of all 9 WGSL shaders (no GPU needed; first time `pbr_skinned.wgsl` is compiled anywhere).
- `tests/gpu_smoke.rs` — builds every pipeline and renders offscreen frames on a real adapter (skips without one).
- In-memory GLB fixtures for loader tests; winding checks for every mesh generator.
- Docs: `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, `docs/development/threat-model.md`, `docs/development/dependency-watch.md`.
- 71 new tests (408 → 479 with all features); 6 new benchmarks.

#### Tests (Sprint 3)
- 34 new tests (374 → 408): math edge cases (9), div-by-zero regression (6), error conversion (5), render graph cycles (1), animation crash (3), primitive zero-input (3), feature-gated adversarial (5), additional edge cases (2).

### Performance

Baseline `86ffcb6` (2026-11-15T05:07Z) vs final audit run (2026-11-15T05:48Z), same machine/toolchain. Untouched benchmarks varied by up to ~±15% between runs, so only changes well beyond that band are listed.

- terrain/generate_32x32: 16.05 µs → 11.87 µs (−26%) — shared height-field builder precomputes sanitized heights once instead of 5 bounds-checked lookups per vertex.
- terrain/generate_64x64: 60.84 µs → 45.52 µs (−25%).
- animation/compute_joints_16: 380.74 ns → 277.16 ns (−27%) — single-pass world/joint matrix construction on the sorted fast path.
- animation/compute_joints_64: 1.56 µs → 1.10 µs (−29%).
- shadow/directional_matrix: 24.08 ns → 19.01 ns (−21%) — `proj · view` built directly instead of a general 4×4 multiply (also covers the new centred variant, 19.82 ns).
- New baselines: terrain/generate_256x256 701.75 µs, animation/compute_joints_64_unsorted 1.43 µs, animation/sample_rotation_64x32 3.13 µs (slerp + binary search), primitives/sphere_32x16 5.18 µs, screenshot/encode_png_256 403.21 µs.

### Fixed

#### Rendering correctness (2026-11 audit)
- **Normal matrix uploaded transposed** — `CameraUniforms::set_model` produced M⁻¹ instead of M⁻ᵀ, so rotated meshes were lit as if rotated the opposite way (a +X normal under a 90° Z rotation became −Y).
- **Environment-map mips were never written** — cubemaps allocated a full mip chain but uploaded only mip 0; wgpu zero-fills the rest, so specular IBL went black for roughness ≥ 0.25 and irradiance darkened when minified. Mip chains are now generated on the CPU (2×2 box filter in linear space, sRGB and f16 aware).
- **BRDF LUT uploaded as sRGB** — sampling decoded the linear scale/bias, making specular IBL 2–4× too dark; now `Rgba8Unorm` with a bilinear sampler.
- **Inward-facing meshes** (culled by back-face culling): `primitives::sphere`, cylinder caps, every viz heatmap (acoustic, EM 2D/3D, thermal), SPH particle quads, directivity and radiation balloons.
- **SSAO** reconstructed the centre pixel's view position with Y flipped.
- **Shadow lookups**: per-fragment perspective divide (perspective light matrices were wrong), `textureSampleCompareLevel` instead of `textureSampleCompare` after non-uniform early returns (rejected by WebGPU/Tint).
- **Skinned shader**: weights renormalized; tangents transformed by the model matrix and re-orthogonalized.
- **`SpritePipeline::draw_batched` overran its index buffer** for batches above 16,383 sprites (wgpu validation panic); now clamped and logged.
- **`WindowConfig::fullscreen` was ignored**.
- Sprite/line projection uniforms initialized to an all-zero matrix (documented as identity).

#### Animation (2026-11 audit)
- Rotation channels were lerped component-wise (non-unit quaternions shrank/sheared joints mid-blend) → shortest-path slerp.
- `STEP` and `CUBICSPLINE` samplers were ignored; cubic-spline outputs (3 per key) were paired with the wrong times.
- Channels targeting non-joint nodes animated joint 0.
- Joints listed before their parents (allowed by glTF) were treated as roots; cycles are now broken safely.
- Negative times wrapped incorrectly; NaN times produced NaN poses.

#### Robustness / untrusted input (2026-11 audit)
- glTF: unchecked `offset + length` for image buffer views; primitives with out-of-range indices (GPU out-of-bounds reads) or non-triangle modes are skipped.
- Textures larger than the device's `max_texture_dimension_2d` returned a wgpu validation panic → `RenderError::Texture`.
- Visualization: NaN/±inf samples panicked the heat map in debug builds (`Color::new` assert) or produced NaN colors; unbounded segment counts; unchecked grid products; stale/zero `max_magnitude` produced arrows up to 10¹⁶ long; thermal alpha outside [0, 1]; shallow-water meshes with NaN normals or panics on inconsistent public fields, and a dx/2 centring error.
- Zero-size `DepthBuffer`/`HdrFramebuffer`/`ShadowMap`/`ShadowAtlas`/`GpuParticleSystem` (e.g. minimized window) tripped wgpu validation → clamped to 1.
- `ShadowAtlas`/`tile_viewport`/`tile_uv` divided by zero when `tile_size > size`.
- Cascade splits produced NaN for `far ≤ 0` or NaN inputs.
- `GpuParticleSystem` read back past its buffer when `particle_count` exceeded capacity, and could exceed the dispatch limit.
- `UvRect::from_pixel_rect` / `BitmapFont::glyph_uv` integer overflow; terrain vertex-count overflow; terrain edge normals used a halved slope.
- `BloomPipeline::new` discarded the pipeline error (now logged).

#### Correctness (Sprint 1)
- **Eliminated all `expect()`/`assert_eq!()` in library code** — 15 panic sites across 8 files converted to `Result` propagation.
- **PBR specular denominator** — clamped entire `4.0 * NdotV * NdotL` denominator to prevent specular spikes at grazing angles.
- **Shadow coord z check** — objects behind shadow light now correctly marked as lit (`coords.z < 0.0`).
- **Animation parent-joint logic** — broken `any(|_| false)` replaced with correct parent search in glTF skeleton loading.
- **`from_ior()` dead parameter** — computed Fresnel reflectance (F0) now stored for shader access.
- **`flatten_mat4` doc** — corrected to reflect column-major flatten (no transpose).
- **Division-by-zero guards** — `UvRect::from_pixel_rect`, `BloomUniforms::new`, `BitmapFont::glyph_uv`, cascade splits, terrain generation.
- **Checked integer casts** — `batch.rs` u16/u32 indices, `mesh_pipeline.rs` index count, `terrain.rs` saturating_add.
- **NaN guard** — `vector_field_to_arrows` now skips non-finite magnitudes.

#### Code Quality (Sprint 2)
- **Extracted shared viz helpers** — `visualization_heat_map()`, `signed_value_color()`, `normal_to_basis()` deduplicated from 4→1 copies.
- **TextureCache triple lookup** — replaced `contains_key`×2 + `get` with single `entry()` call.
- **Error chain preservation** — `From<mabda::GpuError>` now uses `format!("{other:#}")` for full context.
- **gltf_loader label allocation** — `format!()` in loop replaced with reusable `write!` buffer.

## [1.0.0] - 2026-03-29

### Added

#### Core
- `Window` struct — winit window + wgpu surface, `run()` event loop, resize handling.
- `Window::new_with_gpu()` — multi-window support sharing a `GpuContext`.
- `GpuContext` / `GpuContextBuilder` — GPU device lifecycle delegated to mabda.
- `FrameProfiler` — CPU frame timing with EMA smoothing, FPS counter, per-pass timing.
- `FrameProfiler::with_alpha()` — configurable EMA smoothing factor.
- `GpuTimestamps` — wgpu timestamp queries for per-pass GPU timing (feature-detected).
- `GpuCapabilities` — adapter name, backend, feature/limit queries, `meets_requirements()`.
- `RenderError` enum with `#[non_exhaustive]` — Model, Screenshot variants.
- `Color` type with constants, hex/rgba8 constructors, lerp, wgpu conversion.
- `Vertex2D`, `Vertex3D`, `SkinnedVertex3D` — bytemuck Pod/Zeroable vertex types.
- `math_util` — shared matrix/vector operations (pub(crate)).

#### 2D Sprites
- `SpritePipeline` — WGSL shader, orthographic projection, alpha blending.
- `SpritePipeline::draw_batched()` — multi-texture draw, one call per texture group.
- `SpritePipeline::draw_with_buffers()` — zero per-frame GPU allocation via `SpriteBuffers`.
- `Sprite` with builder API, `SpriteBatch` with z-sort, `UvRect` for atlas regions.
- `FrameStats` (draw_calls, triangles, sprites) returned from all draw methods.
- `batch_to_vertices_u32()` — u32 index path, no sprite count limit.

#### Textures
- `Texture` — `from_bytes` (PNG/JPEG), `from_color`, `from_rgba`, `white_pixel`.
- `TextureCache` — single HashMap with `get_or_load()` lazy loading.
- `RenderTarget` / `RenderTargetBuilder` — offscreen framebuffer with `read_pixels()`.

#### 3D PBR Rendering
- `MeshPipeline` — PBR shader (Cook-Torrance/GGX/Fresnel-Schlick via prakash).
- Multi-light PBR — up to 8 lights (directional, point, spot) per draw call.
- `CameraUniforms` — view_proj, model, camera_pos, inverse-transpose normal matrix.
- `Mesh`, `Material`, `MaterialUniforms` — GPU vertex/index buffers, PBR material helpers.
- `SkinnedVertex3D` + `pbr_skinned.wgsl` — vertex skinning + tangent-space normal mapping.
- BRDF LUT precomputation via prakash (feature: `optics`).

#### glTF Loading
- `gltf_loader::load_model()` — zero-copy buffer borrowing, embedded textures.
- `animation::load_gltf_animations()` — skins, joints, animation channels.

#### Shadows
- `ShadowMap` + `ShadowPipeline` — depth-only pass, PCF 3x3 soft shadows.
- `CascadedShadowMap` — 1–4 cascades with practical split scheme.
- `ShadowAtlas` — single depth texture subdivided into tiles for multiple lights.
- `PointShadowMap` — 6-face cube shadow maps for point lights.

#### Lighting
- `GpuLight` — directional, point, and spot light types.
- `LightArrayUniforms` — up to 8 lights with ambient color.
- `EnvironmentMap` + `IblBindGroup` — image-based lighting.

#### Animation
- `Skeleton`, `Joint`, `AnimationClip`, `JointUniforms` — 128-joint skinned animation.

#### Debug Rendering
- `LinePipeline` + `LineBatch` — wireframe lines, shapes, grid, collider outlines.

#### Post-Processing
- `PostProcessPipeline` — Reinhard + ACES filmic tone mapping.
- `HdrFramebuffer` — Rgba16Float render target for linear HDR.
- `BloomPipeline` — threshold → separable 9-tap Gaussian blur (H/V passes).
- `SsaoPipeline` — screen-space ambient occlusion with hemisphere sampling.

#### World / UI / Text
- `TerrainConfig` + `generate_terrain()` — heightmap → mesh with computed normals.
- `BitmapFont` + `TextBatch` — monospace glyph atlas.
- `UiPanel`, `UiLabel`, `UiBatch` — screen-space overlay rendering.

#### Instanced Rendering + Compute + LOD
- `InstanceBuffer` — GPU instance buffer with 1.5× exponential growth.
- `ComputePipeline` + `PingPongBuffer` — compute dispatch utilities.
- `GpuParticleSystem` — GPU-driven particle simulation.
- `LodChain`, `TerrainLod` — distance-based mesh/resolution selection.
- `RenderGraph` — topological pass ordering with cycle detection.

#### Fluid Rendering (pravash integration)
- `particles_to_quads()`, `particles_to_billboards()`, `shallow_water_to_mesh()`.
- `FluidColorMode` — Solid, Velocity, Density, Pressure coloring.
- Feature flag: `fluids`.

#### Acoustic Visualization (goonj integration)
- `ray_paths_to_lines()` — acoustic ray paths with energy-based color fading.
- `pressure_map_slice()` — XZ-plane pressure heatmaps.
- `mode_pattern_to_mesh()` — standing wave height-field meshes.
- `portal_to_lines()` — wireframe portals with normal arrows.
- `directivity_balloon_to_mesh()` — gain-deformed sphere meshes.
- `coupled_decay_to_lines()` — double-slope energy decay curves.
- Feature flag: `acoustics`.

#### Electromagnetism Visualization (bijli integration)
- `field_slice_2d_to_mesh()` / `field_slice_3d_to_mesh()` — FDTD field heatmaps.
- `field_lines_to_lines()` — magnitude-colored field line polylines.
- `charges_to_lines()` — wireframe charge spheres (red=positive, blue=negative).
- `radiation_pattern_to_mesh()` — far-field polar balloon with gain-based deformation.
- `vector_field_to_arrows()` — arrow glyphs with 4-line arrowheads.
- Feature flag: `em`.

#### Thermodynamics Visualization (ushma integration)
- `thermal_grid_to_mesh()` — temperature heatmaps with temperature or alpha-blend coloring.
- `temperature_profile_to_lines()` — heat-mapped 1D profile line strips.
- `cycle_diagram_to_lines()` — T-s and P-v cycle diagrams.
- `thermal_network_to_lines()` — circular node-link diagrams.
- `heat_flux_to_arrows()` — 2D heat flux arrow glyphs.
- Feature flag: `thermo`.

#### Screenshot (selah integration)
- `capture_screenshot()`, `capture_screenshot_region()` — GPU readback to `selah::Screenshot`.
- `annotate_capture()`, `redact_capture()` — annotation and PII redaction bridges.
- `copy_to_clipboard()` — Wayland/X11 clipboard via selah.
- Feature flag: `screenshot`.

#### Integration
- `egui_bridge` — salai editor viewport integration.
- `Texture::from_pixel_buffer()` — ranga PixelBuffer support (feature: `ranga`).
- `LineBatch::collider()` — impetus ColliderShape wireframes (feature: `physics-debug`).

#### Safety & Correctness
- Zero `unwrap()`/`panic!()` in library code — all fallible paths return `Result`.
- Integer overflow protection via `checked_mul()`/`saturating_mul()` in buffer calculations.
- Zero-size validation on textures, render targets, projections.
- Cycle detection in render graph topological sort.
- Division-by-zero guards on all projection/transform functions.

#### Attributes
- `#[must_use]` on all pure functions.
- `#[inline]` on hot-path functions.
- `#[non_exhaustive]` on all public enums.

#### Observability
- `tracing` spans on all GPU resource creation and cache operations.
- Warnings on degenerate matrices, zero-size resources, graph cycles.

## [0.24.3] - 2026-03-25

Initial tagged release — core rendering, PBR pipeline, shadows, post-processing,
fluid/acoustic visualization, screenshot capture, audit hardening. See git history
for detailed pre-release changes.
