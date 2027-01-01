# scripts/oracle: the golden corpus and its correctness reference

**No Rust is built or run here** ([ADR 0003](../../docs/adr/0003-correctness-is-the-oracle.md)). Rust 1.2.0 in
[`rust-old/`](../../rust-old/) is the functionality reference: it says what each function does. It is **not** the
oracle, and its outputs are never the expected value. **The oracle is correctness**: each expected output is the
function's mathematics evaluated exactly (or at high precision for roots and transcendentals) and rounded once to the
output type, or, for non-numeric behaviour, what the governing specification requires.

**Where the corpus stands (Part 0 closed, 2026-12-03).** Every expected output in `tests/golden/*.tsv` is the correct
value, class A, compared bit for bit: 29,283 rows in 34 modules (29 at Part 0's close; `mesh` joined at M6, `post` at M8, `window` at M9, `em` and
`em_render` in 2.2.0). Each
module's header names its reference
(`validate.py`, or `gen_layout.py` for `layout`) and how to regenerate it. The Rust generator that first recorded the
corpus (`src/m_*.rs`, a cargo crate driving `rust-old/`) is deleted; its source is in git history at `3fee87b`. Its
inputs stay (ADR 0003 #5: an input is valid whoever chose it), and every row emitted here (marked in its note) is for
the edges and near-ties its grids missed. Rust 1.2.0's defects, module by module, are ADR 0002 #32–#62. No row
waits on a dependency any more (2.1.0).

```sh
python3 -I -B scripts/oracle/validate.py .                # check every row against the reference
python3 -I -B scripts/oracle/validate.py . --write        # rewrite every module's outputs from it
python3 -I -B scripts/oracle/gen_layout.py . [--check]    # src/layout.cyr, tests/layout_probe.cyr, golden/layout.tsv
python3 -I -B scripts/oracle/gen_tables.py . [--check]    # src/tables_data.cyr
python3 -I -B scripts/oracle/gen_gltf.py . [--check]      # tests/golden/gltf/spec_*
python3 -I -B scripts/oracle/gen_lit.py . [--check]       # tests/lit_cases.cyr: class G's lit ranges (M6, M7)
python3 -I -B scripts/oracle/gen_model.py . [--check]     # tests/model_cases.cyr: class G's model pipeline ranges (2.1.2)
python3 -I -B scripts/oracle/gen_hair.py . [--check]      # tests/hair_cases.cyr: class G's hair ranges (2.3.0)
python3 -I -B scripts/oracle/gen_prefilter.py . [--check] # tests/prefilter_cases.cyr: what surfaces make of a sky (2.3.0)
python3 -I -B scripts/oracle/gen_taa.py . [--check]       # tests/taa_cases.cyr: jitter and the way back to the last frame (2.6.0)
python3 -I -B scripts/oracle/gen_post.py . [--check]      # tests/post_cases.cyr: class G's post-chain ranges (M8)
python3 -I -B scripts/oracle/gen_grid.py . [--check]      # tests/grid_cases.cyr: class G's example grid (M9)
python3 -I -B scripts/oracle/gen_sprites.py . [--check]   # tests/sprite_grid_cases.cyr: the corpus sprite scene (2.2.0)
python3 -I -B scripts/oracle/check_screenshots.py . --check # tests/golden/screenshot/: the encodings decoded back (M8)
cyrius test --bounds tests/parity.tcyr                    # replay the corpus against the port
```

## Rules

- **`rust-old/` is never edited, and never deleted until the port is finished.** It is read for functionality only.
- **Rust may be wrong.** A row's expected value comes from the correctness reference, never from Rust. Where Rust's
  recorded output disagrees, the reference is checked first (a defect there is fixed in the reference); a confirmed
  disagreement is a Rust defect, recorded as an ADR 0002 row. Rust 1.2.x is never released to change the corpus.
- **No row is patched by hand.** `--write` rewrites the outputs; a new case is an emitted row, built in Python here.
- **The output is deterministic.** Two runs give byte-identical files: inputs from fixed grids and seeded xorshift64,
  no timestamp, no hash-map order.
- **No expected value depends on the platform.** A transcendental is decimal at a precision raised until the
  rounding is decided; a libm value only seeds a Newton iteration or helps build an input.
- **A row that waits on a dependency** keeps its correct value under its own name, pending in the harness, with an
  upstream request in plan §10. None does since 2.1.0.

Every module is re-derived from the correctness reference. "Rust 1.2.0 was wrong on" counts the recorded rows its
output got wrong; the inputs of those rows are the generator's, the outputs the reference's.

| Module | Milestone | Rows | What |
|---|---|---|---|
| `constants` | M0 | 18 | the public constants: `MAX_*`, `DEFAULT_SHADOW_MAP_SIZE`, `XZ_QUAD_INDICES`, `IDENTITY_MAT4`, the `Color` constants and `UvRect::FULL`. **Re-derived (Part 0f, 2026-12-03)**: class A from `constants_table`, each declaration evaluated exactly (an integer as declared, `u32::MAX / 4` truncating; an f32 field its decimal literal rounded once); the check finds each declaration in `rust-old/src` and a row for every public constant there but the two wgpu `FORMAT`s (M6). Rust 1.2.0 was right on all 18 |
| `layout` | M0 | 19 | size and field offsets of every GPU-facing `#[repr(C)]` type (probe P1). **Re-derived (Part 0d, 2026-12-02)** by `gen_layout.py`'s model: WGSL's memory layout of each type's shader struct, or its vertex attributes' formats. Rust 1.2.0 was right on all 19 |
| `math` | M0 | 1,436 | `math_util` on probe P2's grid: `mul_mat4`, `normalize3`, `cross`, `perspective_90`, `look_at`, `compose_trs`, `normal_to_basis` and `flatten_mat4`. **Re-derived (Part 0b, 2026-11-18)**: class A, every output the correct value from `math_reference`. Rust 1.2.0 was wrong on 1,149 rows (ADR 0002 #32) |
| `color` | M1 | 3,439 | `Color` without its `optics` half: every byte in `from_rgba8`; `to_rgba8` at every k/510 and every halfway point (Rust rounds half away from zero); the colour maps across and beyond their domain, each stop ± 1 ulp, ±0, ±∞, NaN. **Re-derived (Part 0c, 2026-11-18)**: class A from `color_reference`, plus 42 emitted rows for the exact path of `src/crsum.cyr`. Rust 1.2.0 was wrong on 239 rows (ADR 0002 #33) |
| `color_optics` | M1 | 1,762 | `Color`'s `optics` half: `from_prakash` at f32 midpoints and the clamp's edges, `to_prakash`, `from_temperature` every 100 K, `from_wavelength` every 0.5 nm, `n:` for `None`. Replayed by tests/parity_features.tcyr. **Re-derived (Part 0c, 2026-11-19)**: class A from `color_optics_reference` under ADR 0003's composition rule, with Tanner Helland's published coefficients. 58 emitted rows cover midpoints, branch edges and near-ties. Rust 1.2.0 was wrong on 3 rows (ADR 0002 #36). The 7 rows that waited on prakash replay since its 2.16.0 (2.1.0) |
| `json` | M1 | 331 | `Color`, `UvRect`, `Sprite` and (M9) `WindowConfig` from JSON documents: a colour grid, and hand-written documents for serde's derive semantics (unknown and duplicated fields, arrays, integers and decimals at f32's edges); `E:Deserialize` for a refusal. **Re-derived (Part 0e, 2026-12-02)**: class A from `json_reference`, RFC 8259 for the document and serde's derive for the struct, each number through bayan's typed result (an integer exactly, a float the binary64 nearest the decimal) then `as f32`. 2 emitted rows pin the number reading. Rust 1.2.0 was right on all 297 recorded rows. M9 part a added 25 emitted `WindowConfig` rows (`serde_window`: the u32 and bool fields, the title's escapes and UTF-8, lone surrogates; ADR 0002 #84). The 6 rows that waited on bayan replay since its 1.11.2 (soorat 2.1.0), and 2.1.0 added 7 (numbers past i64, u64 and f64's range, repeated keys) |
| `window` | M9 | 55 | `WindowConfig`: the defaults, `new` (titles with escapes and non-ASCII bytes, the u32 edges), `aspect_ratio` and `present_mode`. All emitted (the module is new at M9), class A from `window_reference`: the aspect ratio the exact quotient of the u32 sides rounded once, 1.0 for a zero height. Rust 1.2.0 rounds each side to f32 first and is an ulp off on 6 rows past 2^24 a seeded search finds (ADR 0002 #84) |
| `lights` | M1 | 1,077 | the three light constructors and the light array; `GpuLight::spot`'s cone cosines. **Re-derived (Part 0c, 2026-11-18)**: class A from `lights_reference`, each cosine from `cos_f32_ref` (decimal, no libm); `lights.cr.tsv` is folded in, plus 11 emitted rows for probe P13's midpoint arguments and the range edges. Rust 1.2.0 (glibc `cosf`) was wrong on 28 rows (ADR 0002 #34) |
| `lod` | M1 | 776 | `LodChain` and `TerrainLod`: every threshold ± 1 ulp, NaN, ±∞, empty chains, mismatched lengths (`E:Pipeline`). **Re-derived (Part 0e, 2026-12-02)**: class A from `lod_reference`, `select_from_positions` comparing the exact squared distance. 6 emitted rows near a threshold. Rust 1.2.0 was right on all 770 recorded rows and wrong on 4 of the emitted (ADR 0002 #61) |
| `sprite` | M2 | 653 | `UvRect`, `Sprite`, `sort_by_z`'s permutation, `batch_to_vertices`, and the limit batches as FNV-1a digests. **Re-derived (Part 0c, 2026-11-20)**: class A from `sprite_reference`. Every coordinate, UV and quad position is its exact value rounded once; the quads' sin and cos are decimal, at a precision raised until each rounding is decided (`quad_positions_ref`). `sprite.cr.tsv` is folded in. 15 emitted rows: double-rounding quotients, subnormal ties, rotation-0 sums, cancellations, huge and special rotations, extreme sizes, and probe P16a's near-ties. Rust 1.2.0 was wrong on 649 positions in 50 of its 60 batches, and on 1 `center` row (ADR 0002 #37) |
| `text` | M2 | 492 | glyph rectangles, and the sprites of text and UI batches. **Re-derived (Part 0c, 2026-12-01)**: class A from `text_reference`, every UV, glyph position and size at its exact value rounded once. 13 emitted rows: lines Rust's f32 sequence misrounds, overflowing widths, limb-path midpoints, signed zeros and midpoint UV quotients. Rust 1.2.0 was right on all 479 recorded rows, but not on the emitted ones (ADR 0002 #38) |
| `debug` | M2 | 163 | `LineBatch`'s lines and wire shapes. **Re-derived (Part 0c, 2026-12-01)**: class A from `debug_reference`, circle angles exactly 2πi/n, their sin and cos rational at Niven angles and decimal elsewhere, each coordinate rounded once; the grid's count the exact ceiling. 12 emitted rows: probe P18's near-ties, Niven midpoints, and grid counts Rust's f32 quotient gets wrong. Rust 1.2.0 was wrong on 36 of the 118 circle, sphere and capsule rows (ADR 0002 #39) |
| `debug_collider` | M2 | 60 | `LineBatch::collider` over impetus's shapes (the oracle turned on `physics-debug`). Replayed by tests/parity_features.tcyr. **Re-derived (Part 0c, 2026-12-01)**: class A from `debug_reference`, the f64 dimensions combined with the position exactly. Rust 1.2.0 was wrong on 17 rows (ADR 0002 #39) |
| `primitives` | M3 | 35 | the cube, spheres from 0 × 0 (clamped) to 64 × 32, planes and cylinders up to 100 segments. **Re-derived (Part 0c, 2026-12-01)**: class A from `primitives_reference`, π exact, sin and cos rational at Niven angles and decimal elsewhere, each value rounded once; `primitives.e.tsv` is retired. 7 emitted rows: probe P19's sphere, an exact rational product, Niven-rich meshes and an odd plane. Rust 1.2.0 was wrong on every sphere and cylinder row (ADR 0002 #40) |
| `viz` | M3 | 654 | `unit_t`, `signed_t`, `magnitude_t` on a grid with NaN, ±∞, ±0 and empty ranges; `finite_min_max`, the grid checks, `with_alpha`, `heat_rgba`, `signed_rgba`; XZ heatmaps and height fields with non-finite heights, zero spacing and single rows; `lattice_indices`. **Re-derived (Part 0c, 2026-12-01)**: class A from `viz_reference`, each quotient exact and rounded once, `unit_t`'s guard on the exact range, the heatmap's edges o + i·d and UVs i/n rounded once, the height field's normals c/√(1 + s² + s'²) from the exact slopes (`heightfield_ref`). 55 emitted rows: probe P20's 20 ties, 18 hand-built normalizations (the guard, overflowing ranges, infinite bounds, signed zeros), 5 heatmaps, and 12 height fields (probe P21's normals near midpoints, overflowing slopes, negative and infinite spacings, the span guard, a midpoint edge). Rust 1.2.0 was right on all 480 recorded normalizations but not in general, and wrong on 3 heatmaps and 5 height fields (ADR 0002 #41, #42). `viz.e.tsv` is retired |
| `terrain` | M3 | 17 | `TerrainConfig::default`, `flat_heightmap`; six terrains from 0 × 5 to 32 × 32, one with a short height map and one with a NaN height. **Re-derived (Part 0c, 2026-12-01)**: class A from `terrain_reference`, exact end to end (vertex i at −world/2 + i·world/cells, the heights h·scale exactly). 7 emitted rows: a 7-cell terrain, an exact midpoint vertex, an overflowing height, missing samples under a negative scale, zero and infinite world sizes, and probe P21's normal. Rust 1.2.0 was wrong on 5 of the 6 terrains (ADR 0002 #42). `terrain.e.tsv` is retired |
| `shadow` | M4 | 7,027 | `directional_light_matrix(_at)` (directions across the 0.99 up switch, every guard on both sides), `compute_practical_splits` (sanitized and overflowing inputs), `PointShadowMap::new`; the atlas tile math at its zero and saturation edges, the uniforms' defaults. **Re-derived (Part 0c, 2026-12-01)**: class A from `shadow_reference`. The defaults, the atlas and `PointShadowMap::new` exact (Rust's operation structure, IEEE 754's specials), with 9 emitted rows: Rust 1.2.0 was wrong on 31 point-light and 334 atlas UV rows (ADR 0002 #49). `directional_light_matrix(_at)` from `directional_exact` (normalize cancels \|d\|, so each entry is z/√W for exact z and W, the z translation an exact comparator's), with 34 emitted rows: wrong on 712 of 1,448 recorded rows (#50). `compute_practical_splits` from `splits_exact` (each split rounded once by an exact comparator), with 12 emitted rows: wrong on 806 of 3,502 recorded rows (#51). `shadow.e.tsv` is retired |
| `env` | M4 | 218 | environment's CPU half: `decode_face` (every byte, f16 specials), `encode_face` (linear values at every sRGB byte boundary ± 3 ulps, specials), `downsample` (sizes 0 … 64, short input), `face_mip_chain` (both encodings, sizes 1 … 64), mabda's `mip_level_count`. **Re-derived (Part 0c, 2026-12-01)**: class A from `env_reference` (the exact b / 255's decode, the byte of the exact srgb(l), the exact (a + b + c + d)/4, each mip level the exact average of the exactly decoded texels: `env_chain_exact`), with 17 emitted rows (probe P24's chain levels). Rust 1.2.0 was wrong on 4 decode, 28 encode and 10 downsample rows and 6 emitted chains (ADR 0002 #47, #48). `env.cr.tsv` is retired |
| `pbr_material` | M4 | 69 | `MaterialUniforms::default`, `dielectric`, `metal` (A). **Re-derived (Part 0c, 2026-12-01)** from `pbr_material_reference`: copies and constants, which Rust had right |
| `mesh` | M6 | 142 | `CameraUniforms::set_model` and the uniforms' `Default`s (A), all emitted (set_model is new at M6): `mesh_reference`, each normal-matrix entry the exact cofactor over det rounded once, or the cofactor when |det| ≤ 1e-10f32. Rows: Rust's test matrices, seeded compose_trs and general matrices, the threshold exactly and an ulp either side where f64's det lands across it, quotients and cofactors on and 2^-60 to 2^-70 beside f32 midpoints, an f32 det overflow (Rust's normal matrix is 0) and cofactors that underflow, a det that cancels below f64's bound (402 times off), signed zeros, reflections, ±∞ and NaN dets. Rust 1.2.0's f32 sequence is wrong on 115 of the 139 set_model rows (ADR 0002 #71) |
| `acoustic` | M5 | 82 | `acoustic_heat_map` at its edges, NaN, ±∞ and ±1 ulp around each band; `AcousticVisParams` and `DecayCurveParams` defaults (A). **Re-derived (Part 0c, 2026-12-01)**: class A from `m5_core_reference` (the heat map exact; the defaults Rust's literals rounded once), with 1 emitted row (t = 2^-149); Rust 1.2.0 was right on every row |
| `acoustic_render` | M5 | 879 | the `acoustics` renderers on goonj's types built from f32-representable values: `ray_paths_to_lines` (empty, one and many bounces, NaN, infinite, negative, overflowing and −0 band energies, 200 random), `portal_to_lines` (axis and oblique normals, the 0.99 switch ± 3 ulps, zero and NaN normals, 200 random), `coupled_decay_to_lines` (every guard, step counts 0 … 500, 100 random); the meshes: `pressure_map_slice` (empty, unbacked and out-of-range grids, non-finite values in every mode, 60 random), `mode_pattern_to_mesh` (empty, short, single-column, non-finite, 60 random), `directivity_balloon_to_mesh` (the segment minimums, missing tables, missing and NaN gains, zero and NaN fronts, 40 random). **Re-derived (Part 0c, 2026-12-01 and 12-02)**: class A from `acoustic_render_reference`, each output its exact value rounded once, from goonj's f64 values. Rust 1.2.0 was wrong on 203 of 289 ray-path and slice rows (ADR 0002 #55), 206 of 219 portal rows (#56), 65 of 69 room-mode rows (#57), 49 of 51 balloon rows (#58) and 116 of 124 decay-curve rows (#59). 123 emitted rows. `acoustic_render.e.tsv` is retired. Replayed by tests/parity_acoustics.tcyr |
| `thermo` | M5 | 24 | `thermal_heat_map`; `ThermalVisParams` and `CycleDiagramParams` defaults (A). **Re-derived (Part 0c, 2026-12-01)**: class A from `m5_core_reference`, with 12 emitted heat-map edges; Rust 1.2.0 was right on every row |
| `thermo_render` | M5 | 309 | the `thermo` renderers on ushma 1.4.0's types, any f64 (`f:`): `thermal_grid_to_mesh` (empty, short, out-of-range and NaN values in both modes, equal and NaN bounds, inexact origin and spacing, 40 random), `temperature_profile_to_lines`, `cycle_diagram_to_lines` (non-finite points, degenerate ranges), `thermal_network_to_lines` (missing nodes, short conductances, non-finite values), `heat_flux_to_arrows` (NaN, stale and infinite maxima, f32 overflow), 40 random each. **Grids, profiles and cycle diagrams re-derived (Part 0c, 2026-12-01)**: class A from `thermo_render_reference` (exact end to end from ushma's f64 values: the casts, the f32 steps, unit_t, the heat map, with_alpha and xz_heatmap_mesh the functions' own steps), with 43 emitted rows (probe P28's channel near-ties; edges, samples and points near midpoints; ties, band boundaries, cancellations, zero signs, ranges at f64::EPSILON and past f64's largest, overflowing non-finite terms); Rust 1.2.0 was wrong on 111 of 140 recorded rows, the f64-once port on 65 (ADR 0002 #53). **Networks and flux arrows re-derived (2026-12-01)**: node i at angle 2πi/n exactly (TAU is 2π, the constants rule, as debug's circles), a flux's |q| = √(qx² + qy²) exactly, each coordinate and channel by exact signs; 30 emitted rows (probe P29: P18's circle near-ties as nodes, Niven ties and zeros, a radius ∞; flux channel ties and near-ties, a clamped tip near a midpoint, nearly equal maxima, the f32::EPSILON guard, vectors past f64's √ range and range, an exact zero tip f64 misses, an arm and a subnormal tip by a midpoint, zero signs, non-finite spacing and scale); Rust 1.2.0 was wrong on 86 of 96 recorded rows, the f64-once port on 71 (ADR 0002 #54). `thermo_render.e.tsv` is retired: every row is class A. 309 rows. Replayed by tests/parity_thermo.tcyr |
| `em` | 2.2.0 | 21 | `em_heat_map` at its edges, NaN, ±∞ and ±1 ulp around each band; `EmVisParams::default` (A), all emitted, from `m5_core_reference` |
| `em_render` | 2.2.0 | 122 | the `em` renderers on bijli's types, any f64 (`f:`; a charge's numbers `g:`), all emitted, from `em_render_reference`: `field_slice_2d_to_mesh` and `_3d_to_mesh` (bands' edges, −0, tiny, huge and non-finite values, a weak field), `field_lines_to_lines` (channels beside f32 midpoints, points and magnitudes that aren't finite, subnormal ones), `charges_to_lines`, `radiation_pattern_to_mesh` (angles equally near a column, angles of many turns, next to 0 and beside half a turn, sin² 45° = ½ and sin² 60° = ¾ on midpoints, gains next to none, a radius that cancels), `vector_field_to_arrows` (equal and nearly equal lengths, lengths past f64's range, tips at 0 and on midpoints, vectors beside the angle where the head's axis changes). Replayed by tests/parity_em.tcyr, twice |
| `fluid` | M5 | 22 | `fluid_heat_map` (0, ½, 1, out of range, NaN, an inexact value); `ParticleColorParams::default` (A). **Re-derived (Part 0c, 2026-12-01)**: class A from `m5_core_reference`, with 14 emitted heat-map edges; Rust 1.2.0 was right on every row |
| `fluid_render` | M5 | 169 | the `fluids` renderers on pravash's types, any f64 (`f:`): `particles_to_quads` (no particles, every colour mode, zero and NaN maxima, an inexact speed ratio, odd values in each mode, 40 random), `particles_to_billboards` (no particles, a turned camera, skew and zero bases, odd values in each mode, 40 random), `shallow_water_to_mesh` (one column or row, dx 0, negative, NaN, past and below f32, short heights, non-finite heights, flat and centred surfaces, 30 random). **Re-derived (Part 0c, 2026-12-01)**: class A from `fluid_render_reference` (exact end to end: the casts, the heat map and `heightfield_mesh` the functions' own steps; pravash's `speed()` correctly rounded), with 26 emitted rows (probe P27's near-ties, the heat map's exact branches, zero signs, non-finite and signed y scales, height-field normal ties and subnormal heights). Rust 1.2.0 was wrong on 120 of 143 recorded rows, the f64-once port on 75 (ADR 0002 #52). `fluid_render.e.tsv` is retired. Replayed by tests/parity_fluids.tcyr |
| `render_graph` | M4 | 435 | `RenderGraph` driven by scripts of its public calls (add, depend, enable), with the order, the counts and passes queried along the way: the four starting graphs and changes to the forward ones, Rust's ten tests, cycles, missing and disabled dependencies, escaped names, a 300-pass chain, a 100-pass fan-in and 400 random scripts. **Re-derived (Part 0e, 2026-12-02)**: class A from `render_graph_reference`, a model of the documented contract (a topological order of the enabled passes, a cycle's closing edge skipped), each order also checked against the contract's properties. Rust 1.2.0 was right on all 435 |
| `pbr_optics` | M4 | 132 | the `optics` half: `MaterialUniforms::from_ior` over every IOR edge, and `generate_brdf_lut` at sizes 0 … 32 and 0 … 128 samples. Re-derived (ADR 0003, ADR 0002 #60): F0 and each LUT byte from prakash's formula evaluated exactly and rounded once to f64, then soorat's step; the LUT is prakash's (#27), its class-R table folded in; 18 emitted rows. Replayed by tests/parity_features.tcyr |
| `gltf` | M3 | 1,407 | `load_gltf_meshes`, `load_gltf_animations` and, since 2.1.2, `load_gltf_model` (what it adds to those two: pieces, places, materials, bones; `gl_model_ref`) on 469 fixtures in `tests/golden/gltf/` (a row's input names its file): the 146 recorded (probe P9's 51 and variants) and `gen_gltf.py`'s 323 `spec_*`. Re-derived (ADR 0003, Part 0e, ADR 0002 #62) by `validate.py`'s `GlModel`, a model of the glTF 2.0 specification: a document breaking a MUST decidable from its JSON and binary data is `E:Model`; a valid one reads per the specification. The 12 rows that waited on bayan replay since its 1.11.2 (soorat 2.1.0), and 2.1.0 added 14 on 7 new fixtures |
| `animation` | M3 | 1,844 | `Joint` and `JointUniforms` defaults, `set_joints`; slerp across the 0.9995 switch (each side ± 3 ulp), random and near-switch pairs, degenerate quaternions; brackets, linear and rotation interpolation on 14 tracks (duplicate, unsorted, NaN and infinite times, keys an ulp apart) at every key, midpoint and edge; sampler pairing for every mode; local and world transforms and joint matrices of chains of 1–130 joints, leaf-first, cyclic and random; clip sampling with wrapped, non-finite and huge times, odd durations, STEP rotations and the bench clip. **Re-derived (Part 0c, 2026-12-01)**: class A from `animation_reference`. `bracket`, `interpolate_keyframes`, `local_transform`, the world transforms, the joint matrices and the copies: t and the lerp from the exact quotient, the entries from math's exact `compose_trs`, the chains in exact dyadic rationals; Rust 1.2.0 was wrong on 83 lerps, 58 local transforms and 13 of 14 chains per function (ADR 0002 #43, #44). `slerp` and `interpolate_rotation` from `slerp_exact` (Fractions where the weights' ratio is rational, decimal at growing precision elsewhere): wrong on 283 slerps and 129 rotation tracks (#45). `sample` from `sample_exact` (the time wrapped exactly): wrong on 23 rows (#46). 67 emitted rows (probes P22 and P23, the guard's edge, exact wraps). `animation.e.tsv` is retired |
| `tables` | M1 | 5,259 | `environment`'s f16 and sRGB conversions, through the oracle hooks. f16 ⇄ f32 (A, 64 values a row): every subnormal half, every exponent's mantissa edges, every rounding midpoint ± 1 ulp, NaN payloads. sRGB: dense grids, each knee ± 2 ulp. The 256-entry decode table, which `gen_tables.py` turns into `src/tables_data.cyr`. **Re-derived (Part 0c, 2026-11-19)**: class A from `tables_reference`, the sRGB curves with the standard's exact constants and the table at each byte's exact b / 255; `tables.cr.tsv` is folded in, plus 44 emitted rows (probe P14's 15 exceptions, the overflow edge, the extremes). Rust 1.2.0 was wrong on 3,255 sRGB rows and 214 table entries (ADR 0002 #35). Since 2.1.0 a NaN keeps its payload, as IEEE 754-2019 §6.2.3 asks: 6 rows changed |

## Format 1

Five header lines (the module, `expected:` naming the reference, `regenerate:`, the columns, the row count), then one
row per call:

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

**Class.** Every row is class **A**: exact, bit for bit (an integer equal, NaN matching any NaN). ADR 0003 made the
expected value the correct one, so no tolerance is needed. The format's other classes (B, C, D, E, S) and its side
tables (`.e.tsv`, `.cr.tsv`, `.r.tsv`) came with the sibling ports' harness. soorat retired them in Part 0, and
tests/parity_core.cyr now fails a row of another class and a module whose side table reappears. Where a port method cannot be proven correctly rounded on every input, its gap is
stated in plan §5 ("Method bounds"), and the rows still compare bit for bit. Image parity (class G) gets its own
correctness reference at M6 (ADR 0003 #7): Rust's renders in `tests/golden/render/` are data, not an oracle.

The **note** is a human rendering of the call, for review only; the harness ignores it.

## `validate.py`

**The correctness reference** (ADR 0003). For every module, `validate.py` computes the expected outputs without
floating point: the f32 and f64 inputs as exact rationals (`fractions`), each operation of the function's definition
exact, and each output rounded once to its type (ties to even) by integer arithmetic. A root or a transcendental is
decimal at a precision raised until the rounding is decided (π by Machin's formula, sin and cos by their series, no
libm), or settled by an exact comparison where the value is algebraic. A row with a non-finite input follows IEEE 754's
special-value rules. The definition is the function's own steps; a constant is its declaration (ADR 0003's constants
rule); a dependency's typed result enters at its correct value (the composition rule); a non-numeric output follows
its specification through an independent model (`GlModel` for glTF 2.0, RFC 8259 and serde's derive for `json`, the
documented contract for `render_graph`).

`rederive_module` does the writing. `--write` rewrites each module's outputs (the inputs and notes kept) and appends
its **emitted rows**; the check fails when a row differs from the reference, or when a retired side table reappears.
An emitted row is one whose inputs `validate.py` builds, for a case the recorded grid misses: a tie, a near-tie, a
cancellation, a signed zero. Its note starts `ADR 0003:`, and every write replaces it. `check_constants` also finds
each constant's declaration in `rust-old/src` and a row for every public constant there. `check_math` reports where
the port's method (f64, rounded once) misses the reference: 0 of 15,638 for `math`.

Every module's rows are its, but `layout`'s: `gen_layout.py` writes and checks those. f16 rows are also checked against
Python's IEEE half (`struct` format `e`). A full check takes about 30 s.

## `gen_tables.py`

`src/tables_data.cyr` is generated from `tables.tsv`'s `srgb8_decode_table` row (each byte's exact b / 255 decoded and
rounded once, as `validate.py` writes it), the encode thresholds (`srgb8_encode_thresholds`: entry k − 1 the smallest
f32 whose exact sRGB byte is at least k) and, for the exact mip chain, each byte's exact decode and each threshold as
an f64 within an ulp. They are written as `store32`/`store64` lines that fill static tables at load. `--check` (CI)
fails when the file is stale.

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
