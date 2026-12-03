# scripts/oracle: the golden corpus and its correctness reference

**No Rust is built or run here** ([ADR 0003](../../docs/adr/0003-correctness-is-the-oracle.md)). Rust 1.2.0 in
[`rust-old/`](../../rust-old/) is the functionality reference: it says what each function does. It is **not** the
oracle, and its outputs are never the expected value. **The oracle is correctness**: each expected output is the
function's mathematics evaluated exactly (or at high precision for roots and transcendentals) and rounded once to the
output type, or, for non-numeric behaviour, what the governing specification requires.

**Where the corpus stands (2026-11-18).** The Rust generator that recorded `tests/golden/*.tsv` (`src/m_*.rs`, a
cargo crate driving `rust-old/`) is deleted; its source is in git history at `3fee87b`. The rows it wrote are still
the corpus, so today most expected values are still **Rust's outputs**, with the correct value swapped in only where
a side table says so (`.e.tsv`, `.cr.tsv`, `.r.tsv`). That is the defect ADR 0003 removes: module by module, the
expected outputs are re-derived from the correctness reference (`validate.py`), the inputs kept, and every row where
Rust's recorded value is wrong is listed as a Rust defect. The tracking is in `docs/development/handoff.md`.

```sh
python3 -I -B scripts/oracle/validate.py .                                         # re-derive every row; check the side tables
python3 -I -B scripts/oracle/validate.py . --write                                 # (re)write the .e.tsv, .cr.tsv and .r.tsv side tables
python3 -I -B scripts/oracle/gen_layout.py . [--check]                              # (re)write src/layout.cyr, tests/layout_probe.cyr, golden/layout.tsv
python3 -I -B scripts/oracle/gen_tables.py . [--check]                              # (re)write src/tables_data.cyr
python3 -I -B scripts/oracle/gen_gltf.py . [--check]                                # (re)write tests/golden/gltf/spec_*
cyrius test --bounds tests/parity.tcyr                                             # replay the corpus against the port
```

## Rules

- **`rust-old/` is never edited, and never deleted until the port is finished.** It is read for functionality only.
- **Rust may be wrong.** A row's expected value comes from the correctness reference, never from Rust. Where Rust's
  recorded output disagrees, the reference is checked first (a defect there is fixed in the reference); a confirmed
  disagreement is a Rust defect, recorded as an ADR 0002 row. Rust 1.2.x is never released to change the corpus.
- **The output is deterministic.** Two runs give byte-identical files: inputs from fixed grids and seeded xorshift64,
  no timestamp, no hash-map order.
- **Every header records the platform** where a row depends on it (glibc's libm, for the rows that document where
  glibc misrounds).
- **Modules arrive with their milestone**, with their inputs built and their outputs derived in Python here.

The modules below were recorded by the deleted Rust generator; each is re-derived from the correctness reference in
turn.

| Module | Milestone | Rows | What |
|---|---|---|---|
| `constants` | M0 | 18 | public constants (`MAX_*`, `IDENTITY_MAT4`, the `Color` constants, `UvRect::FULL`) and the oracle's `MAX_SEGMENTS`, `MAX_QUADS`, `XZ_QUAD_INDICES`. `validate.py` checks the integers against the literals in `rust-old/src` |
| `layout` | M0 | 19 | size and field offsets of every GPU-facing `#[repr(C)]` type (probe P1). Re-derived (ADR 0003, Part 0d) by `gen_layout.py`'s model: WGSL's memory layout of each type's shader struct, or its vertex attributes' formats |
| `math` | M0 | 1,436 | `math_util` on probe P2's grid: `mul_mat4`, `normalize3`, `cross`, `perspective_90`, `look_at`, `compose_trs`, `normal_to_basis` and `flatten_mat4`. **Re-derived (Part 0b, 2026-11-18)**: class A, every output the correct value from `math_reference`. Rust 1.2.0 was wrong on 1,149 rows (ADR 0002 #32) |
| `color` | M1 | 3,439 | `Color` without its `optics` half: every byte in `from_rgba8`; `to_rgba8` at every k/510 and every halfway point (Rust rounds half away from zero); the colour maps across and beyond their domain, each stop ± 1 ulp, ±0, ±∞, NaN. **Re-derived (Part 0c, 2026-11-18)**: class A from `color_reference`, plus 42 emitted rows for the exact path of `src/crsum.cyr`. Rust 1.2.0 was wrong on 239 rows (ADR 0002 #33) |
| `color_optics` | M1 | 1,762 | `Color`'s `optics` half: `from_prakash` at f32 midpoints and the clamp's edges, `to_prakash`, `from_temperature` every 100 K, `from_wavelength` every 0.5 nm, `n:` for `None`. Replayed by tests/parity_features.tcyr. **Re-derived (Part 0c, 2026-11-19)**: class A from `color_optics_reference` under ADR 0003's composition rule, with Tanner Helland's published coefficients. 58 emitted rows cover midpoints, branch edges and near-ties. Rust 1.2.0 was wrong on 3 rows (ADR 0002 #36). 7 rows wait on prakash as `Color::from_*_prakash`, pending (ledger L26, L27) |
| `json` | M1 | 180 | serde_json 1.0.154 (rust-old's dev-dependency, at its version) reading `Color` documents: its own output for a colour grid, and hand-written ones for serde's derive semantics; `E:Deserialize` for a refusal (A). The three `Color::from_json_bayan_*` rows are pending (ADR 0002 #19) |
| `lights` | M1 | 1,077 | the three light constructors and the light array; `GpuLight::spot`'s cone cosines. **Re-derived (Part 0c, 2026-11-18)**: class A from `lights_reference`, each cosine from `cos_f32_ref` (decimal, no libm); `lights.cr.tsv` is folded in, plus 11 emitted rows for probe P13's midpoint arguments and the range edges. Rust 1.2.0 (glibc `cosf`) was wrong on 28 rows (ADR 0002 #34) |
| `lod` | M1 | 770 | `LodChain` and `TerrainLod`: every threshold ± 1 ulp, NaN, ±∞, empty chains, mismatched lengths (`E:Pipeline`) (A) |
| `sprite` | M2 | 653 | `UvRect`, `Sprite`, `sort_by_z`'s permutation, `batch_to_vertices`, and the limit batches as FNV-1a digests. **Re-derived (Part 0c, 2026-11-20)**: class A from `sprite_reference`. Every coordinate, UV and quad position is its exact value rounded once; the quads' sin and cos are decimal, at a precision raised until each rounding is decided (`quad_positions_ref`). `sprite.cr.tsv` is folded in. 15 emitted rows: double-rounding quotients, subnormal ties, rotation-0 sums, cancellations, huge and special rotations, extreme sizes, and probe P16a's near-ties. Rust 1.2.0 was wrong on 649 positions in 50 of its 60 batches, and on 1 `center` row (ADR 0002 #37) |
| `text` | M2 | 492 | glyph rectangles, and the sprites of text and UI batches. **Re-derived (Part 0c, 2026-12-01)**: class A from `text_reference`, every UV, glyph position and size at its exact value rounded once. 13 emitted rows: lines Rust's f32 sequence misrounds, overflowing widths, limb-path midpoints, signed zeros and midpoint UV quotients. Rust 1.2.0 was right on all 479 recorded rows, but not on the emitted ones (ADR 0002 #38) |
| `debug` | M2 | 163 | `LineBatch`'s lines and wire shapes. **Re-derived (Part 0c, 2026-12-01)**: class A from `debug_reference`, circle angles exactly 2πi/n, their sin and cos rational at Niven angles and decimal elsewhere, each coordinate rounded once; the grid's count the exact ceiling. 12 emitted rows: probe P18's near-ties, Niven midpoints, and grid counts Rust's f32 quotient gets wrong. Rust 1.2.0 was wrong on 36 of the 118 circle, sphere and capsule rows (ADR 0002 #39) |
| `debug_collider` | M2 | 60 | `LineBatch::collider` over impetus's shapes (the oracle turned on `physics-debug`). Replayed by tests/parity_features.tcyr. **Re-derived (Part 0c, 2026-12-01)**: class A from `debug_reference`, the f64 dimensions combined with the position exactly. Rust 1.2.0 was wrong on 17 rows (ADR 0002 #39) |
| `primitives` | M3 | 35 | the cube, spheres from 0 × 0 (clamped) to 64 × 32, planes and cylinders up to 100 segments. **Re-derived (Part 0c, 2026-12-01)**: class A from `primitives_reference`, π exact, sin and cos rational at Niven angles and decimal elsewhere, each value rounded once; `primitives.e.tsv` is retired. 7 emitted rows: probe P19's sphere, an exact rational product, Niven-rich meshes and an odd plane. Rust 1.2.0 was wrong on every sphere and cylinder row (ADR 0002 #40) |
| `viz` | M3 | 654 | `unit_t`, `signed_t`, `magnitude_t` on a grid with NaN, ±∞, ±0 and empty ranges; `finite_min_max`, the grid checks, `with_alpha`, `heat_rgba`, `signed_rgba`; XZ heatmaps and height fields with non-finite heights, zero spacing and single rows; `lattice_indices`. **Re-derived (Part 0c, 2026-12-01)**: class A from `viz_reference`, each quotient exact and rounded once, `unit_t`'s guard on the exact range, the heatmap's edges o + i·d and UVs i/n rounded once, the height field's normals c/√(1 + s² + s'²) from the exact slopes (`heightfield_ref`). 55 emitted rows: probe P20's 20 ties, 18 hand-built normalizations (the guard, overflowing ranges, infinite bounds, signed zeros), 5 heatmaps, and 12 height fields (probe P21's normals near midpoints, overflowing slopes, negative and infinite spacings, the span guard, a midpoint edge). Rust 1.2.0 was right on all 480 recorded normalizations but not in general, and wrong on 3 heatmaps and 5 height fields (ADR 0002 #41, #42). `viz.e.tsv` is retired |
| `terrain` | M3 | 17 | `TerrainConfig::default`, `flat_heightmap`; six terrains from 0 × 5 to 32 × 32, one with a short height map and one with a NaN height. **Re-derived (Part 0c, 2026-12-01)**: class A from `terrain_reference`, exact end to end (vertex i at −world/2 + i·world/cells, the heights h·scale exactly). 7 emitted rows: a 7-cell terrain, an exact midpoint vertex, an overflowing height, missing samples under a negative scale, zero and infinite world sizes, and probe P21's normal. Rust 1.2.0 was wrong on 5 of the 6 terrains (ADR 0002 #42). `terrain.e.tsv` is retired |
| `shadow` | M4 | 7,027 | `directional_light_matrix(_at)` (directions across the 0.99 up switch, every guard on both sides), `compute_practical_splits` (sanitized and overflowing inputs), `PointShadowMap::new` (E); the atlas tile math at its zero and saturation edges, the uniforms' defaults (A). `shadow.e.tsv`: 1,539 rows. **Partly re-derived (Part 0c, 2026-12-01)**: the defaults, the atlas and `PointShadowMap::new` are class A from `shadow_reference` (exact values, Rust's operation structure, IEEE 754's specials), with 9 emitted rows; Rust 1.2.0 was wrong on 31 point-light and 334 atlas UV rows (ADR 0002 #49). **`directional_light_matrix(_at)` too (bite 4)**: class A from `directional_exact` (normalize cancels |d|, so each entry is z/√W for exact z and W, the z translation an exact comparator's), with 34 emitted rows (probe P25's up switch, zero-length guard and near-midpoints, and hand-built zeros, ties, cancellations, guards and infinities); Rust 1.2.0 was wrong on 712 of 1,448 recorded rows (ADR 0002 #50). **`compute_practical_splits` too (bite 5)**: class A from `splits_exact` (each split rounded once by an exact comparator: W's sign, or far^p·K^q against near^p·|W|^q), with 12 emitted rows (probe P26's near-ties, ties, long counts and extremes); Rust 1.2.0 was wrong on 806 of 3,502 recorded rows, the f64-once port on 81 (ADR 0002 #51). `shadow.e.tsv` is retired: every `shadow` function is class A |
| `env` | M4 | 214 | environment's CPU half through the oracle hooks: `decode_face` (every byte, f16 specials; A), `encode_face` (linear values at every sRGB byte boundary ± 3 ulps, specials; C, `env.cr.tsv`), `downsample` (sizes 0 … 64, short input; B), `face_mip_chain` (both encodings, sizes 1 … 64; C/B), mabda's `mip_level_count` (A). **Re-derived (Part 0c, 2026-12-01)**: class A from `env_reference` (the exact b / 255's decode, the byte of the exact srgb(l), the exact (a + b + c + d)/4, each mip level the exact average of the exactly decoded texels: `env_chain_exact`), with 17 emitted rows (probe P24's chain levels); Rust 1.2.0 was wrong on 4 decode, 28 encode and 10 downsample rows and 6 emitted chains (ADR 0002 #47, #48). `env.cr.tsv` is retired |
| `pbr_material` | M4 | 69 | `MaterialUniforms::default`, `dielectric`, `metal` (A). **Re-derived (Part 0c, 2026-12-01)** from `pbr_material_reference`: copies and constants, which Rust had right |
| `acoustic` | M5 | 82 | `acoustic_heat_map` at its edges, NaN, ±∞ and ±1 ulp around each band; `AcousticVisParams` and `DecayCurveParams` defaults (A). **Re-derived (Part 0c, 2026-12-01)**: class A from `m5_core_reference` (the heat map exact; the defaults Rust's literals rounded once), with 1 emitted row (t = 2^-149); Rust 1.2.0 was right on every row |
| `acoustic_render` | M5 | 764 | the `acoustics` renderers on goonj 1.4.3's types built from f32-representable values (E): `ray_paths_to_lines` (empty, one and many bounces, NaN, infinite, negative, overflowing and −0 band energies, 200 random), `portal_to_lines` (axis and oblique normals, the 0.99 switch ± 3 ulps, zero and NaN normals, 200 random), `coupled_decay_to_lines` (every guard, step counts 0 … 500, 100 random); the meshes (part b): `pressure_map_slice` (empty, unbacked and out-of-range grids, non-finite values in every mode, 60 random), `mode_pattern_to_mesh` (empty, short, single-column, non-finite, 60 random), `directivity_balloon_to_mesh` (the segment minimums, missing tables, missing and NaN gains, zero and NaN fronts, 40 random). **Ray paths and pressure slices re-derived (Part 0c, 2026-12-01)**: class A from `acoustic_render_reference` (a ray colour start.lerp(end, 1 − Σe/8) exactly, its clamp's ends exact; a slice's edges, height and the heat map of unit_t's exact quotient from goonj's f64 values), with 7 emitted rows (probe P30: a channel at and 2^-63 either side of a midpoint, the clamp's ends, zeros, overflowing and subnormal energies; band edges, signed zeros, non-finite slices); Rust 1.2.0 was wrong on 203 of 289 recorded rows, the f64-once port on 186 (ADR 0002 #55). **Portals re-derived (2026-12-01)**: `normal_to_basis`'s two normalizations exact, a coordinate a rational part plus up to two terms k/√s signed by two squarings, with 5 emitted rows (rational bases with exact ties, both ε floors, a floor with one radical left, zero signs); Rust 1.2.0 was wrong on 206 of 219 recorded rows, the f64-once port on none (ADR 0002 #56). The other three functions wait for their bites: `acoustic_render.e.tsv`, 228 rows. 764 rows. Replayed by tests/parity_acoustics.tcyr |
| `thermo` | M5 | 24 | `thermal_heat_map`; `ThermalVisParams` and `CycleDiagramParams` defaults (A). **Re-derived (Part 0c, 2026-12-01)**: class A from `m5_core_reference`, with 12 emitted heat-map edges; Rust 1.2.0 was right on every row |
| `thermo_render` | M5 | 309 | the `thermo` renderers on ushma 1.4.0's types, any f64 (`f:`): `thermal_grid_to_mesh` (empty, short, out-of-range and NaN values in both modes, equal and NaN bounds, inexact origin and spacing, 40 random), `temperature_profile_to_lines`, `cycle_diagram_to_lines` (non-finite points, degenerate ranges), `thermal_network_to_lines` (missing nodes, short conductances, non-finite values), `heat_flux_to_arrows` (NaN, stale and infinite maxima, f32 overflow), 40 random each (E). **Grids, profiles and cycle diagrams re-derived (Part 0c, 2026-12-01)**: class A from `thermo_render_reference` (exact end to end from ushma's f64 values: the casts, the f32 steps, unit_t, the heat map, with_alpha and xz_heatmap_mesh the functions' own steps), with 43 emitted rows (probe P28's channel near-ties; edges, samples and points near midpoints; ties, band boundaries, cancellations, zero signs, ranges at f64::EPSILON and past f64's largest, overflowing non-finite terms); Rust 1.2.0 was wrong on 111 of 140 recorded rows, the f64-once port on 65 (ADR 0002 #53). **Networks and flux arrows re-derived (2026-12-01)**: node i at angle 2πi/n exactly (TAU is 2π, the constants rule, as debug's circles), a flux's |q| = √(qx² + qy²) exactly, each coordinate and channel by exact signs; 30 emitted rows (probe P29: P18's circle near-ties as nodes, Niven ties and zeros, a radius ∞; flux channel ties and near-ties, a clamped tip near a midpoint, nearly equal maxima, the f32::EPSILON guard, vectors past f64's √ range and range, an exact zero tip f64 misses, an arm and a subnormal tip by a midpoint, zero signs, non-finite spacing and scale); Rust 1.2.0 was wrong on 86 of 96 recorded rows, the f64-once port on 71 (ADR 0002 #54). `thermo_render.e.tsv` is retired: every row is class A. 309 rows. Replayed by tests/parity_thermo.tcyr |
| `fluid` | M5 | 22 | `fluid_heat_map` (0, ½, 1, out of range, NaN, an inexact value); `ParticleColorParams::default` (A). **Re-derived (Part 0c, 2026-12-01)**: class A from `m5_core_reference`, with 14 emitted heat-map edges; Rust 1.2.0 was right on every row |
| `fluid_render` | M5 | 163 | the `fluids` renderers on pravash 1.3.0's types, any f64 (`f:`): `particles_to_quads` (no particles, every colour mode, zero and NaN maxima, an inexact speed ratio, odd values in each mode, 40 random), `particles_to_billboards` (no particles, a turned camera, skew and zero bases, odd values in each mode, 40 random), `shallow_water_to_mesh` (one column or row, dx 0, negative, NaN, past and below f32, short heights, non-finite heights, flat and centred surfaces, 30 random) (E). **Re-derived (Part 0c, 2026-12-01)**: class A from `fluid_render_reference` (exact end to end: the casts, the heat map and `heightfield_mesh` the functions' own steps; pravash's `speed()` correctly rounded), with 20 emitted rows (probe P27's near-ties, the heat map's exact branches, zero signs, non-finite and signed y scales, P21's normal ties under y_scale −1); Rust 1.2.0 was wrong on 120 of 143 recorded rows, the f64-once port on 75 (ADR 0002 #52). `fluid_render.e.tsv` is retired. Replayed by tests/parity_fluids.tcyr |
| `render_graph` | M4 | 435 | `RenderGraph` driven by scripts of its public calls (add, depend, enable), with the order, the counts and passes queried along the way: the four starting graphs and changes to the forward ones, Rust's ten tests, cycles, missing and disabled dependencies, escaped names, a 300-pass chain, a 100-pass fan-in and 400 random scripts (A). `validate.py` re-derives every row with an independent model |
| `pbr_optics` | M4 | 132 | the `optics` half: `MaterialUniforms::from_ior` over every IOR edge, and `generate_brdf_lut` at sizes 0 … 32 and 0 … 128 samples. Re-derived (ADR 0003, ADR 0002 #60): F0 and each LUT byte from prakash's formula evaluated exactly and rounded once to f64, then soorat's step; the LUT is prakash 2.15.2's (#27), its class-R table folded in; 18 emitted rows. Replayed by tests/parity_features.tcyr |
| `gltf` | M3 | 862 | `load_gltf_meshes` and `load_gltf_animations` on 431 fixtures in `tests/golden/gltf/` (a row's input names its file): the 146 recorded (probe P9's 51 and variants) and `gen_gltf.py`'s 285 `spec_*`. Re-derived (ADR 0003, Part 0e, ADR 0002 #62) by `validate.py`'s `GlModel`, a model of the glTF 2.0 specification: a document breaking a MUST decidable from its JSON and binary data is `E:Model`; a valid one reads per the specification. `_bayan_` rows wait on bayan |
| `animation` | M3 | 1,844 | `Joint` and `JointUniforms` defaults, `set_joints` (A); slerp across the 0.9995 switch (each side ± 3 ulp), random and near-switch pairs, degenerate quaternions (E); brackets, linear and rotation interpolation on 14 tracks (duplicate, unsorted, NaN and infinite times, keys an ulp apart) at every key, midpoint and edge (A, rotation E); sampler pairing for every mode (A); local and world transforms and joint matrices of chains of 1–130 joints, leaf-first, cyclic and random (E); clip sampling with wrapped, non-finite and huge times, odd durations, STEP rotations and the bench clip (E). `animation.e.tsv`: 520 rows. **Partly re-derived (Part 0c, 2026-12-01)**: `bracket`, `interpolate_keyframes`, `local_transform`, the world transforms, the joint matrices and the copies are class A from `animation_reference` (t and the lerp from the exact quotient, the entries from math's exact `compose_trs`, the chains in exact dyadic rationals), with 39 emitted rows (probe P22's brackets, lerp near-ties and cancelling rotations, the guard, a cancelling lerp; chains that cancel, pass or tie a midpoint, exact zeros, ∞, a seeded per-axis chain). Rust 1.2.0 was wrong on 83 lerps, 58 local transforms and 13 of 14 chains per function (ADR 0002 #43, #44). **`slerp` and `interpolate_rotation` too (part 3)**: class A from `slerp_exact` (Fractions where the weights' ratio is rational, decimal at growing precision elsewhere), with 25 emitted rows (probe P23's cancellations, exact and signed zeros, the guard's edge); Rust was wrong on 283 slerps and 129 rotation tracks (#45). **`sample` too (part 4)**: class A from `sample_exact` (the time wrapped exactly), 3 emitted wraps; Rust was wrong on 23 rows (#46). `animation.e.tsv` is retired. 1,844 rows, 67 emitted |
| `tables` | M1 | 5,259 | `environment`'s f16 and sRGB conversions, through the oracle hooks. f16 ⇄ f32 (A, 64 values a row): every subnormal half, every exponent's mantissa edges, every rounding midpoint ± 1 ulp, NaN payloads. sRGB: dense grids, each knee ± 2 ulp. The 256-entry decode table, which `gen_tables.py` turns into `src/tables_data.cyr`. **Re-derived (Part 0c, 2026-11-19)**: class A from `tables_reference`, the sRGB curves with the standard's exact constants and the table at each byte's exact b / 255; `tables.cr.tsv` is folded in, plus 44 emitted rows (probe P14's 15 exceptions, the overflow edge, the extremes). Rust 1.2.0 was wrong on 3,255 sRGB rows and 214 table entries (ADR 0002 #35) |

## Format 1

Five header lines, then one row per call:

```text
fn <TAB> class <TAB> inputs <TAB> outputs <TAB> note
```

**Tokens** (space-separated; `-` for an empty list):

| Token | Meaning |
|---|---|
| `g:<8 hex>` | an **f32** as its bit pattern, lowercase. **soorat's addition**: most of its outputs are GPU data |
| `f:<16 hex>` | an f64 as its bit pattern, lowercase |
| `i:<decimal>` | an integer, or a boolean as 0 / 1 |
| `e:<Enum>.<Variant>` | an enum variant |
| `s:<percent-encoded UTF-8>` | a string: every byte outside 0x21–0x7e, and `%`, as `%XX` (uppercase) |
| `n:` | `None` |
| `E:<Variant>` | `Err(RenderError::<Variant>)`, with the payload not compared |
| `v:<len>` | a sequence; its element tokens follow |

**Classes** (port plan §5):

| Class | Rule |
|---|---|
| **A** | exact; NaN matches any NaN |
| **B** | ≤ 2 ulp, on the 32-bit ordered line for `g:` |
| **C** | the function's ulp bound (`_par_c_bound`); measured until set. Where glibc misrounds, the expectation is the correctly rounded value in `<module>.cr.tsv` (ADR 0002 #16) |
| **D** | relative ≤ 1e-12, or a bound set before the first comparison |
| **E** | *improved* (D4 rule b, ADR 0002 #4). The port evaluates Rust's formula in f64 and rounds once. Where that differs from Rust's f32 outputs, the expectation is the row in `<module>.e.tsv` (`validate.py --write`), compared **bit for bit**, and a pass is *accepted (E)*. Elsewhere it equals Rust's outputs, bit for bit |
| **S** | a solver step from a state: per field, its path's class |

Reference (R) checks are mostly ported tests' own tolerances, not golden rows. The exception was an **adopted**
formula: where the port takes a dependency's corrected formula in place of Rust 1.2.0's (ADR 0002 #27, prakash 2.15.2's
BRDF LUT), `validate.py` wrote `<module>.r.tsv` for the rows whose outputs change, and the harness compared those rows
against it, a pass *accepted (R)*. Part 0c re-derived them from the formula's exact value (#60), and no `.r.tsv`
remains. Image parity (class G) uses its own corpus, `tests/golden/render/` (M0 step 6).

The **note** is a human rendering of the call, for review only; the harness ignores it.

## `validate.py`

**The correctness reference** (ADR 0003). For a re-derived module, `validate.py` computes the expected outputs
without floating point: the f32 inputs as exact rationals (`fractions`), the formula's + − × ÷ exactly, and each
output rounded once to f32 (ties to even) by integer arithmetic. `math` is the first: every output there is a
rational z or z / √W, so `round_sqrt_f32` rounds √(z²/W) exactly, and the sign of an exact zero follows IEEE 754's
rules. A row with a non-finite input follows IEEE 754's special-value rules. `color` is the second (Rec. 709's exact
luma weights, under ADR 0003's constants rule). `lights` is the third: its cosines come from `cos_f32_ref`, a decimal
cosine whose precision grows with the argument (π to 90 + log10|x| digits), rounded once by integer arithmetic.

`rederive_module` does the writing for every re-derived module. `--write` rewrites the module's outputs (the inputs
and notes kept), appends its **emitted rows** and removes its retired side tables. The check fails when a row differs
from the reference. An emitted row is one whose inputs `validate.py` builds, for a case the recorded grid misses: a
tie, a cancellation, a signed zero. Its note starts `ADR 0003:`, and every write replaces it. `keep` names functions
whose rows wait for a later bite (none today): they stay as recorded, with
their side table.
`check_math` also reports where the port's method (f64, rounded once) misses the reference: 0 of 15,638 for `math`.

**The modules not yet re-derived.** Python's floats are IEEE binary64, and an f64 `+ − × ÷ √` of two f32 values
rounded once to f32 **is** the f32 operation (f64 carries more than 2·24 + 2 bits). So, for them, `validate.py`:
- re-derives Rust's f32 rows bit for bit, by evaluating each formula with every intermediate rounded to f32, in
  Rust's order. That checks the generator without Rust;
- derives the class-E outputs: the same formula with the f32 inputs and constants widened exactly, no
  intermediate rounding, and the result rounded once.

It re-derives every module's rows but `layout`'s (gen_layout.py writes and checks those), and checks `constants` against
`rust-old/src`. No side table is left:
- class E: the last, `acoustic_render.e.tsv`, retired with the decay curves (2026-12-02);
- correctly rounded (ADR 0002 #16): the last, `gltf.cr.tsv`, retired with `gltf` (#62); the others are folded into
  their rows (ADR 0003);
- adopted (class R): the last, `pbr_optics.r.tsv`, retired (#60).

A row whose Rust outputs use a glibc f32 transcendental re-derives with that function correctly rounded or 1 ulp off
(per call where the calls are independent), or it fails. f16
rows are checked against Python's IEEE half (`struct` format `e`).

## `gen_tables.py`

`src/tables_data.cyr` is generated from `tables.tsv`'s `srgb8_decode_table` row: Rust's own 256 values, written as
`store32` lines that fill a static table at load. `--check` (CI) fails when it is stale.

## `gen_gltf.py`

The glTF fixtures `tests/golden/gltf/spec_*` are generated, deterministically: valid base documents (one using every
object type, meshes, morph and skinned meshes, a skin with clips, matrix joints, decimals beside f32 midpoints) and
variants, the valid ones pinning the specification's leniencies (an integer written `4.0`, `extras` of any type, a
duplicate key, an unknown chunk, data URLs) and each invalid one written to break one MUST, so a verdict is tested on
its own. Inputs only: `validate.py`'s `GlModel` gives every expected output, and its check fails when a fixture is
stale. `--check` (CI) does the same alone.

## `gen_layout.py`

`src/layout.cyr` is generated: one table of the 19 GPU-facing `#[repr(C)]` types with their fields' Cyrius types
(probe P1's), checked before anything is written against the correct layout (ADR 0003): an independent model, WGSL's
memory layout rules (alignment and size of scalars, vectors, matrices, arrays and structs, and the uniform address
space's constraints) on each type's shader struct (SHADER_STRUCTS), or its vertex attributes' formats packed in order
(VERTEX_FORMATS, each against the shader's `@location` type). The rules are self-tested on the WGSL specification's
layout example, and the declarations against rust-old/'s shaders while they exist. It also writes
`tests/layout_probe.cyr`, which measures each compiled struct with P1's marker technique, so the replay checks what
the compiler lays out rather than the table, and `tests/golden/layout.tsv`, the model's rows. `--check` (CI) fails
when any of the three is stale.
