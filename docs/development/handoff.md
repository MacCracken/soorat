# Agent hand-over — soorat (2026-11-18)

For the next agent picking this repository up. Read this first, then `CLAUDE.md` (the rules) and
[ADR 0003](../adr/0003-correctness-is-the-oracle.md) (the oracle). The [port plan](soorat-port-plan.md) is still the
milestone map (§7 milestones, §8 mabda's render tier, §10 the upstream ledger, §14 tracking), but wherever it makes
Rust's output the expectation (D1, D4 rule a, §5's classes), ADR 0003 overrides it. Keep this file current when you
hand over. `CHANGELOG.md` stays the record of what changed.

## The direction: read this before touching anything

We are porting **away from Rust to Cyrius**.
- **`rust-old/` is the functionality reference**: it says *what* to port (the surface, the behaviour, the tests). It
  is **never edited** and **never deleted until the port is finished**.
- **It is not the oracle. Rust may be wrong.** The oracle is **accuracy and correctness**.
  - An expected value is the function's mathematics evaluated exactly and rounded once, or for non-numeric behaviour,
    what its specification requires.
  - Rust's recorded output is never the expected value.
- **No Rust in the test path**: no `cargo`, no Rust crates in `scripts/`, no Rust jobs in CI.
- **Do this repository's job on its own terms.** Sibling repositories answer factual questions (a tag, an API, a
  filed issue). They do not decide soorat's method; don't copy another port's approach.

## Where things stand

- **Rust 1.2.0** (tag `1.2.0`) is frozen in `rust-old/` as the functionality reference.
- **The Cyrius port (2.0.0) has M0–M5 ported: the whole CPU track** (last commit `f183f77`, "balloons").
  - **What "passing" means today is not yet correctness everywhere.** The corpus (29 golden modules) holds 26,975
    rows recorded from Rust by a Rust generator, plus 1,134 that Part 0 emitted. With Parts 0c to 0e complete, only
    the 18 rows of `constants` still expect **Rust's outputs**. The other 28,091 expect the correct value:
    - the 1,436 `math` rows, re-derived (0b);
    - the 3,439 `color` rows, re-derived (0c), 42 of them emitted;
    - the 1,077 `lights` rows, re-derived (0c), 11 of them emitted;
    - the 5,259 `tables` rows, re-derived (0c), 44 of them emitted;
    - the 1,762 `color_optics` rows, re-derived (0c), 58 of them emitted, and 7 of them pending on prakash;
    - the 653 `sprite` rows, re-derived (0c), 15 of them emitted;
    - the 492 `text` rows, re-derived (0c), 13 of them emitted;
    - the 163 `debug` and 60 `debug_collider` rows, re-derived (0c), 12 of them emitted;
    - the 35 `primitives` rows, re-derived (0c), 7 of them emitted;
    - the 654 `viz` rows, re-derived (0c), 55 of them emitted;
    - the 17 `terrain` rows, re-derived (0c), 7 of them emitted;
    - the 1,844 `animation` rows, re-derived (0c), 67 emitted;
    - the 69 `pbr_material` and 214 `env` rows, re-derived (0c), 17 emitted;
    - the 7,027 `shadow` rows, re-derived (0c), 55 emitted;
    - the 82 `acoustic`, 24 `thermo` and 22 `fluid` rows, re-derived (0c), 27 emitted;
    - the 169 `fluid_render` rows, re-derived (0c), 26 emitted;
    - the 309 `thermo_render` rows, re-derived (0c), 73 emitted;
    - the 875 `acoustic_render` rows, re-derived (0c), 123 emitted;
    - the 132 `pbr_optics` rows, re-derived (0c), 18 emitted;
    - the 19 `layout` rows, from WGSL's layout rules (0d);
    - the 435 `render_graph` rows, from its documented contract, the 776 `lod` rows, 6 emitted, and the 299 `json`
      rows, 2 emitted (0e);
    - the 748 `gltf` rows, from the glTF 2.0 specification (0e, ADR 0002 #62), 456 emitted. The port still mirrors
      gltf-json: it passes 399, and 337 are pending in `tests/gltf_pending.txt` until its spec-loader bites; 12 wait
      on bayan.
    - No side table is left: no class C (`.cr.tsv`), E (Rust's formula in f64 with its f32 constants) or R (an adopted
      formula's table).
    - So for those 18 rows "all pass" means that the port reproduces Rust.
    - Probe P2 found Rust's f32 matrix math correctly rounded on only 37–78 % of its outputs.
    - Re-deriving the corpus from correctness is **Part 0** below, and it comes before M6.
  - The Rust-test ledger counts 502 tests: 316 ported, 28 n/a, 40 deferred and 118 pending (M6 64, M7 4, M8 35, M9
    15). This is functionality, and it stays.
  - Surface: 499 of 912 public items ported. Benches: 34 of 35 Rust benches twinned, plus 36 extras. The Rust
    column is recorded data; no Rust runs.
- **`em_render` follows in 2.1.0 (D7).** Its tests and items are `deferred` in both ledgers.
- **mabda: 4.4.0 and 4.5.0 have shipped** (tag 4.5.0 is `506c2cf`; mabda's main is at `d90d61b` "handoff
  clearout"). On 2026-11-18 soorat's GPU probes passed against 4.5.0 (the logs are in
  `scripts/probes/gpu/build/logs/`):
  - P6/MB1 builds the pipelines, checks the error cases and draws;
  - P6/MB2-5 passes 8 of 8 with soorat's shaders;
  - P7 uploads, and reads back with `bytes_match=1`;
  - P8 runs 100,000 frames at a flat 109.9 MB RSS and 0 B a frame.
- **P12 is set up but not measured:** `scripts/probes/bundle/p12_mabda450/` (mabda 4.5.0 as a `[deps.mabda]`
  dependency). It has its consumer, `tests/p12_mabda.tcyr`, committed in `c137b6f`. Its binary and static-data cost
  is not recorded yet. That measurement is step 2 of M6.
- **Committed by the maintainer:** Part 0a and 0b (`c137b6f`, `9b95cb5`), and 0c's `color` (`413a573`), `lights`
  (`2aab2ef`), `tables` (`358e5b5`), `color_optics` (`0d64c7e`), `sprite` (`73ee854`), `text` (`2500ba5`), `debug`
  (`556a4f7`), `primitives` (`70f4573`), `viz` (`2528699`), `terrain` (`d1cd765`) and `animation`'s four
  bites (`2023aa4`: brackets, linear interpolation, local transforms; `f09dcbb`: world transforms, joint matrices;
  `d177fcf`: slerp, rotation tracks; `9b92f5f`: clip sampling's time wrap), and M4's first three bites
  (`87ecb2b`: `pbr_material`, `env`'s codecs and box filter; `4ae7c79`: `env`'s mip chain; `822a54f`: `shadow`'s
  point lights, atlas UVs and defaults; `f1893b0`: `shadow`'s directional matrices; `3279b10`: its cascade splits),
  and M5's first bite (`6f35c72`: `acoustic`, `thermo` and `fluid`).
- **Uncommitted in this tree:** M5's second bite (ADR 0002 #52): `fluid_render` exact.
  - `src/fluid_render.cyr`: `_sr_fl_add2`, `_sr_fl_add3`, `_sr_fl_mul32`, `_sr_fl_safe`, `_sr_fl_spcmp`,
    `_sr_fl_speed` (pravash's speed at its correct value), `_sr_fl_heat` (the heat map of an exact quotient),
    `_sr_fl_heat_fast` (the velocity colour certified from pravash's estimate); the three renderers rewritten.
  - `src/viz.cyr`: `_sr_hf_build` takes a common height scale (`sp[4]`, 1 for `heightfield_mesh` and
    `src/terrain.cyr`), through `_sr_hf_rule`, `_sr_hf_axis`, `_sr_hf_sgn` and the new `_sr_hf_zsign`.
  - `validate.py`: `_rn64_sqrt`, `fl_speed`, `heat_exact`, `fl_color`, `_fl_sum`, `quads_exact`, `boards_exact`,
    `water_exact`, `fluid_render_reference`, `P27_*` and `fluid_render_extra_rows`; `check_fluid` on
    `rederive_module` (the class-E models kept for probe P27); `fluid_render.e.tsv` retired.
  - Probe P27 (`scripts/probes/math/p27_fluid.py`); `tests/fluid_render.tcyr` (the speed tie; the spacing past f32 now
    builds its mesh); `tests/parity_fluids.tcyr`'s header; the golden files; the docs; a bench record (2026-12-02,
    `6f35c72+wip`).
- **Committed in `6f35c72`:** M5's first bite: `acoustic`, `thermo` and `fluid` re-derived (no source change; Rust
  right on every row): `validate.py`'s `m5_core_reference`, `_lit32`, `_c4` and `m5_heat_extra`.
- **Committed in `3279b10`:** M4's fifth bite (ADR 0002 #51): `shadow`'s cascade splits.
  - `src/shadow_math.cyr`: `sr_compute_practical_splits` exact (`_sr_sp_slack` = 2^-49; `_sr_sp_frexp`,
    `_sr_sp_pow`, `_sr_sp_root` certify `f64_pow`'s R), its comparator (`_sr_sp_cmp`, `_sr_sp_w`, `_sr_sp_term`,
    `_sr_sp_rational`, `_sr_sp_iroot`, `_sr_sp_cmp_mp`, `_sr_sp_wbig`, `_sr_sp_powr`, `_sr_sp_trel`,
    `_sr_sp_bsign`), rounded by the directional bite's `_sr_dl_round`.
  - `validate.py`: `splits_sanitize`, `splits_cmp`, `splits_exact`, `P26_ROWS`; `check_shadow` is a plain
    `rederive_module` (`SHADOW_KEEP` and `check_shadow_kept` removed), so `shadow.e.tsv` is retired.
  - Probe P26 (`scripts/probes/math/p26_splits.py`); `tests/shadow_math.tcyr`'s `test_sp_exact`; `tests/parity.tcyr`'s
    header; the golden files; the docs; a bench record (2026-12-02, `f1893b0+wip`).
- **Committed in `f1893b0`:** M4's fourth bite (ADR 0002 #50): `shadow`'s directional matrices.
  - `src/shadow_math.cyr`: `sr_directional_light_matrix_at` exact (the numerators e, g, d in f64; each entry in f64
    with a bound, `_sr_dl_slack` = 2^-49), its exact path (`_sr_dl_short`, `_sr_dl_switch`, `_sr_dl_mono`,
    `_sr_dl_build`, `_sr_dl_cmp_zw`, `_sr_dl_round`, `_sr_dl_slow`, `_sr_dl_ty`, `_sr_dl_cmp_t`, `_sr_dl_tctx`,
    `_sr_dl_zero_inner`, `_sr_dl_tz_sign`, `_sr_dl_tz`) and `_sr_dl_f64` (a non-finite direction, Rust's operations).
  - `validate.py`: `directional_exact` (`_zsgnf`, `_t2_cmp`, `_sqrt_q`, `_t2_inner_sign`), `P25_*` and
    `P25_HAND` in `shadow_extra_rows`; `SHADOW_KEEP` is the splits alone, so `shadow.e.tsv` holds 796 rows.
  - Probe P25 (`scripts/probes/math/p25_directional.py`); `tests/shadow_math.tcyr`'s `test_dl_exact` (the slack
    widened to 2^-20 on 1,000 seeded matrices); the golden files; the docs; and a bench record (2026-12-02,
    `822a54f+wip`), the first since `d1cd765`: it covers `animation`'s parts 2–4 and M4's four bites.
- **Committed in `822a54f`:** M4's third bite (ADR 0002 #49): `shadow`'s point-light faces, atlas UVs and
  defaults. `src/shadow_math.cyr`'s `SrPointShadowMap_new` (exact entries through `_sr_rq32`; `_sr_pt_sv`,
  `_sr_unit_sign`, `_sr_pt_dot`, `_sr_pt_sgn`) and `sr_tile_uv_in`; `validate.py`'s `shadow_reference`,
  `point_shadow_exact` (`_xa`, `_xm`), `shadow_extra_rows`, `check_shadow` on `rederive_module` with
  `keep=SHADOW_KEEP` (`check_shadow_kept` for the directional matrices and splits, with `shadow.e.tsv`).
- **Committed in `4ae7c79`:** M4's second bite (ADR 0002 #48): `env`'s exact mip chain. `src/env_cpu.cyr`'s chain
  section (`_sr_ch_*`, `_sr_f16_from_n`), `src/crsum.cyr`'s `_sr_mp_root5`, `src/tables_data.cyr`'s f64 tables
  (`_SR_SRGB8_DEC64`, `_SR_SRGB8_THR64`, from `gen_tables.py`), the `rs` paths and Rust's f32-sequence sRGB helpers
  removed (`tables.cyr`, `color.cyr`); `validate.py`'s `env_chain_exact` (`check_env` with no `keep`;
  `env.cr.tsv` retired), probe P24 (`scripts/probes/math/p24_chain_ties.py`), `tests/env_cpu.tcyr`'s
  `test_chain_exact`.
- **Committed in `87ecb2b`:** M4's first bite (ADR 0002 #47): `pbr_material` re-derived (copies; Rust right),
  and `env`'s `decode_face`, `encode_face`, `downsample` and `mip_level_count`. `src/env_cpu.cyr` decodes through
  `_sr_srgb8_decode`, encodes by `_SR_SRGB8_ENC`'s exact thresholds (new in `src/tables_data.cyr`, written by
  `gen_tables.py` from `validate.py`'s `srgb8_encode_thresholds`), alpha by `_sr_color_q8`, and box-filters with
  `_sr_cr_sum_f32`; the mip chain keeps Rust's sequence through `_rs`/`rs` paths (`PART0(env chain)`).
  `validate.py`: `env_reference`, `env_extra_rows`, `check_env` on `rederive_module` with `keep=("face_mip_chain",)`
  (`check_env_kept`), `pbr_material_reference`. `tests/env_cpu.tcyr` checks every threshold exactly.
- **Committed in `9b92f5f`:** `animation`'s fourth bite (clip sampling's exact time wrap; ADR 0002 #46):
  `src/animation.cyr`'s `_sr_wrap_time`, `_sr_bracket_w` (the time an exact f64 pair; `_sr_key_le`, `_sr_time_le`),
  `_sr_rq32` and `_sr_rq_cmp`, `_sr_lerp_w`, `_sr_rot_bracket`, `_sr_cubic_bracket`; `validate.py`'s `sample_exact`
  and `sample_extra_rows` (`check_anim`, `ANIM_KEEP` and the Rust models only they used removed;
  `animation.e.tsv` retired); `tests/animation.tcyr`'s `test_time_pairs`; the golden files and the docs.
- **Committed in `d177fcf`:** `animation`'s third bite (slerp and rotation tracks; ADR 0002 #45): `src/crsum.cyr`'s
  arbitrary precision (`_sr_mp_*`), `src/animation.cyr`'s slerp tiers, probe P23.
- **Committed in `f09dcbb` (for reference):** `animation`'s second bite (world transforms, joint matrices; ADR 0002 #44):
  - `src/crsum.cyr`: exact dyadic numbers (`_sr_bn_*`: 26-bit limbs and an exponent, ±∞ and NaN);
  - `src/animation.cyr`: the bounded f64 chain (`_sr_local64_rec`, `_sr_mul64_aff`, `_sr_rec_step`, `_sr_nz_mul`,
    `_sr_world_round`, `_sr_joint_round`, `_sr_mul64_f32`), the double-double tier (`_sr_dd_*`) and the exact one
    (`_sr_bn_world`, `_sr_bn_local`, `_sr_bn_matmul`, …); the old `_sr_compose_trs64`, `_sr_mul64_trs` and
    `_sr_mul64_round` are gone, and the scratch is 25,728 bytes;
  - `validate.py`'s `world_exact`, `world_out`, `_xr_*`, `_skel_tokens` and `world_extra_rows`; the world functions
    left `ANIM_KEEP`;
  - `tests/animation.tcyr`'s dyadic-number and chain-tier tests;
  - ADR 0002 #44 (and #4), plan §5, port-parity §4.4 and §4.6;
  - `tests/golden/animation.tsv` (1,816 rows) and `animation.e.tsv` (437), `CHANGELOG.md`, `state.md`, the oracle
    README, `tests/parity.tcyr`'s header, this file, and the regenerated `dist/` bundles.

## Part 0: correctness becomes the oracle (before M6)

This is large, so take small bites (CLAUDE.md, *Task Sizing*), each gated.

- **0a. Rust out of the test path: done 2026-11-18.**
  - Deleted `scripts/oracle/{Cargo.toml,Cargo.lock,src/}` (the generator, 22 `.rs` files),
    `scripts/render_ref/{Cargo.toml,Cargo.lock,src/}` (the Rust renderer) and `scripts/probes/rust/` (the M0
    probes, whose results are in port-parity.md). They are recoverable from `3fee87b`.
  - Removed the gate's `cargo run` step and CI's six `oracle-*` jobs. `rust-old/` is untouched.
- **0b. `math`, end to end: done 2026-11-18.**
  - `validate.py`'s `math_reference` derives every output with no floating point.
    - The f32 inputs are exact `Fraction`s.
    - Every output is a rational z or z / √W.
    - `round_sqrt_f32` rounds √(z²/W) to f32 by integer arithmetic.
    - The sign of an exact zero follows IEEE 754's rules, and the two NaN-input rows follow its special-value
      rules.
    - The rounding was checked on 23,015 values with a known f32.
  - `validate.py . --write` rewrote `math.tsv`'s outputs (inputs and notes kept) as class A, and removed
    `math.e.tsv`. The check fails when a row differs from the reference.
  - **Rust 1.2.0 was wrong on 1,149 of the 1,436 rows** (4,493 of 15,638 outputs, by up to 796 ulp). Its
    `normalize3` and `normal_to_basis` of (1e30, 1e30, 1e30) return zeros. This is ADR 0002 #32, with the
    per-function table in port-parity §2.1.
  - **The port's f64-once method is correctly rounded on all 15,638 outputs**, so no port change and no bound were
    needed. The harness shows ulp 0 on every `math` output.
  - **The pattern for 0c:**
    - write a `<module>_reference` and a `check_<module>` like `check_math`;
    - `--write` the rows;
    - measure Rust and the port against it;
    - record Rust's defects as an ADR 0002 row and the table in port-parity;
    - then delete the module's Rust-emulation path in `validate.py`, once no other module uses it. Today the shadow,
      geometry and animation re-derivations still call `normalize3`/`look_at` with `r32`.
- **0c. The other numeric modules, a few per bite, in milestone order.** Where the port reproduces Rust's f32
  sequence (D4 rule a: `color`, the quantized outputs), change the port to the correct value wherever they differ.
  - **`color`: done 2026-11-18.**
    - Rust was wrong on 239 rows: `to_rgba8` on 97 (bytes off by 1), `luminance` on 71 (up to 2 ulp) and `lerp` on
      71 (up to 4 ulp). This is ADR 0002 #33, with the table in port-parity §2.1.
    - **ADR 0003's constants rule** came out of it. A standard's constants take their exact value, so Rec. 709's
      weights are 2126/10000. A threshold the code chose (1e-10, 0.99) is a definition, in its declared type.
    - **The port changed:** `to_rgba8` scales in f64. `luminance` and `lerp` go through the new `src/crsum.cyr`,
      which gives the correctly rounded f32 of an exact sum of f64 products.
    - **Why the helper:** f64 alone misses exact ties. Rec. 709's weights over 10,000 put about 3 luminances in
      10^5 on an f32 midpoint.
    - **42 emitted rows** (`ADR 0003:` notes) pin the helper's exact path: ties, cancellations, signed zeros,
      subnormals, the largest f32 and special values.
    - **Cost:** `color/lerp` 39 → 83 ns (79× Rust, **outside plan §11's 10–50× band**), `color/luminance` 11 → 29 ns
      (38×). The maintainer decides whether the band moves or `lerp` needs more work.
  - **Rust's colour path, kept by modules not yet re-derived** (the `PART0` markers), each to switch to the correct
    function in its own bite:
    - `env`: `_sr_color_q8_f32seq`, for the face bytes;
    - `acoustic_render`: `_sr_color_lerp_f32seq`, for the ray and decay colours;
    - `animation`: `_sr_f32_lerp`, for the linear tracks.
  - **`math` is measured, not proven** (a follow-up for the maintainer):
    - its f64 methods had 0 misses on 20,000 random inputs per function, beyond the corpus, but an exact value
      within about 2^-29 ulp of a midpoint could still round wrong;
    - `compose_trs` is now proven (the `animation` bite made it two-phase, as `local_transform` needs);
    - `mul_mat4`, `cross` and the dot products are sums of exact products, so `_sr_cr_sum_f32` can make them
      provably correct.
  - **The pattern**, extending 0b's: a `<module>_reference`, and a `check_<module>` that calls
    `rederive_module(module, expected, derive, extra)`; emitted rows for what the recorded grid misses; port
    changes where the reference disagrees.
  - **`lights`: done 2026-11-18.**
    - Rust (glibc `cosf`) was wrong on 28 spot rows, 1 ulp each (ADR 0002 #34).
    - The reference's cosine is `cos_f32_ref`: decimal, no libm, its precision growing with the argument.
    - The port's is `_sr_cr_cosf` (`src/crf32.cyr`): kimiya's correctly rounded f64 cosine narrowed, with crmath's
      accurate path when the f64 is an f32 midpoint.
    - **Probe P13** scanned every non-negative finite f32 and found 4 such arguments (port-parity §1.8). For 2 of
      them narrowing alone would be wrong. They are emitted rows, so `_sr_cr_cosf` is proven, not just measured.
    - `lights.cr.tsv` is folded in.
  - **`tables`: done 2026-11-19.**
    - The sRGB curves now take IEC 61966-2-1's exact constants, under ADR 0003's constants rule. The knees are
      exact, and the exponents are 12/5 and 5/12, where Rust has an f32 `1.0 / 2.4`.
    - Rust was wrong on 3,255 of 5,108 sRGB rows (up to 7 ulp) and on 214 of the decode table's 256 entries
      (ADR 0002 #35). Its f16 conversions are right.
    - The reference rounds each power with no floating point (v > m exactly when A^12 > m^5).
    - The port works in f64 and narrows ganita's `pow` once.
    - **Probe P14** ran both powers on every f32 argument and flagged those within 2^-38 of a midpoint. That is 128
      times ganita's estimated worst error; the sampled worst was 2^-46.8. `p14_check.py` settled the flagged ones
      exactly, and found 15 exceptions, all ≥ 10^10, which `_SR_SRGB_EXC_*` corrects.
    - The proof rests on ganita's f64 `pow` staying within 2^-38 of exact (port-parity §1.9).
    - 0d's `tables_data.cyr` is done too: it is regenerated from the corrected row.
    - `env` keeps Rust's table and encoder: `_sr_srgb8_decode_f32seq` and `_sr_linear_to_srgb_f32seq`, both
      `PART0`, with `validate.py`'s `_srgb8_table` to match.
  - **No module calls ganita's f32 sin or cos any more** (`sprite` and `debug` replaced them; see below). Under ADR
    0003 a vertex is its whole formula rounded once, so a correctly rounded `sinf` alone is not the method.
    `tables.cyr`'s ganita `pow` rests on probe P14.
  - **`color_optics`: done 2026-11-19.**
    - The port calls prakash, so ADR 0003 gained the **composition rule**. A function that passes another library's
      typed result through soorat's own step is correct when that step is applied to the library's correct result.
      Here that is the exact channel rounded to f64 (prakash's `Rgb`), then narrowed.
    - The reference evaluates Tanner Helland's fit with his published coefficients, in decimal, and the wavelength
      approximation exactly. The constants rule now covers a published fit's coefficients.
    - **Rust was wrong on 3 of 1,704 recorded rows** (ADR 0002 #36): green 1 ulp low at 13,600, 19,600 and
      34,700 K. All 3 are prakash's green exponent above 6,600 K, −0.07551484937 where the fit has −0.0755148492.
    - The port still calls prakash 2.15.2, which has the same exponent, and the code is unchanged. Two prakash issues
      are filed: the exponent (ledger L26) and correctly rounded f64 results (L27).
    - **Probe P15** measured prakash's f64 at up to 9 ulp for temperature (353 where the blue fit cancels near
      1,905 K) and 2 for wavelength. Narrowing hides that except near f32 midpoints (port-parity §1.10).
    - **58 emitted rows:** `from_prakash` midpoints and edges, every branch edge's f64 neighbours, exact midpoint
      ties on each linear piece, and near-ties of each fit branch. The port is right on all of them but 4 (2 for
      each prakash issue).
    - **7 rows wait on prakash**, named `Color::from_temperature_prakash` (6) and `Color::from_wavelength_prakash`
      (1) and pending in tests/parity_features.tcyr, as json's bayan rows are. They are named from `validate.py`'s
      `_co_exponent_changes` and `PRAKASH_ROUNDING_PENDING`. When a prakash release fixes either issue: pin it,
      empty that rule, rerun `validate.py . --write`, and the rows replay under their own names.
  - **`sprite`: done 2026-11-20.**
    - **The reference** (`sprite_reference`) rounds every coordinate once from its exact value. A quad position is
      (kx·cos θ − ky·sin θ) + (x + w/2), or its y twin. Its sin and cos come from decimal, at a precision raised until
      the rounding is decided (`quad_positions_ref`). Zeros take IEEE 754's signs on the formula's operations, and a
      rotation of ±0 takes Rust's (0, 1).
    - **Rust was wrong on 649 of the 9,280 recorded positions**, in 50 of the 60 batches, by up to 53 ulp where a
      corner's terms cancel. It was also wrong on 1 `center` row: it rounds w/2 first (ADR 0002 #37). Its
      `from_pixel_rect`, `bounds` and orderings are right.
    - **The port changed.**
      - `src/batch.cyr` takes each position in two phases. First an f64 evaluation with a proven bound, from crmath's
        fast sin and cos (one reduction). Where that bound spans two f32s, an exact `crsum` sum with crmath's
        triple-double sin and cos decides; `crsum` now takes up to 16 terms. A zero rotation is a sum of two f32
        values: x itself or one addition.
      - `center` sums in f64. `from_pixel_rect` settles in integers an f64 quotient that is exactly an f32 midpoint;
        that needs an atlas side above 2^29.
    - **The method's one gap** (plan §5): an exact value within 2^-130 of the products of an f32 midpoint can be
      1 ulp off. None is known. Closing it for every input needs an unbounded-precision third phase.
    - **Probe P16** (port-parity §1.11):
      - P16a's lattice search found corners 2^-31 to 2^-33 ulp from a midpoint, 5 of the 8 kept among those where
        narrowing the f64 is wrong;
      - P16b's 160,000 random positions are all correct. The accurate path took 9,326 of them, nearly all where the
        terms cancel.
    - **15 emitted rows**, with a mutation check that each guarded path is needed (port-parity §3.1).
    - **Speed** (port-parity §3.2): `batch_to_vertices_100` 8.89 → 5.81 µs (4.9× Rust), `_1000` 90.0 → 58.3 µs, and
      the rotated batch 17.4 → 17.2 µs (9.8×), all inside plan §11's 4–10× band.
      - The fast path's sin and cos are a plain-f64 kernel over crmath's sin/cos(i/256) table (`_sr_quad_sincos`).
        It uses only IEEE `+ − ×`, so its bits are the same on every target. Probe P17 checked it against crmath's
        correctly rounded sin and cos on every f32 it serves: within 5·2^-53 (port-parity §1.12).
      - Recorded in `bench-history.csv` with the `text` bite's run (2026-12-01, `73ee854+wip`): 5.64 µs and 16.83 µs.
  - **`text`: done 2026-12-01.**
    - **The reference** (`text_reference`) takes a glyph's size as glyph_width·scale and its x as
      x + i·glyph_width·scale, each exact and rounded once, with IEEE 754's zero signs. Its UVs are the integer cell
      over the atlas size, as `from_pixel_rect`'s.
    - **Rust was right on all 479 recorded rows**, but its f32 sequence (`glyph_width as f32 * scale`, then
      `x + i as f32 * char_w`) is not right in general (ADR 0002 #38). The emitted rows show three failures:
      - lines where positions are 1 ulp off;
      - overflowing widths, where its first glyph's x is NaN;
      - `glyph_uv` cells that inherit `from_pixel_rect`'s midpoint misrounding.
    - **The port changed:** `_sr_text_pos` rounds x + n·scale once through `crsum`, with n = i·glyph_width split
      into 29-bit limbs above 2^29. Two emitted rows (`_text_limb_ties`) are glyph widths whose product with the scale
      rounds in f64 to an f32 midpoint, so a single f64 product fails them. A mutation check fails 6 rows with Rust's
      sequence and the 2 limb rows with a single product.
    - **Speed:** no Rust bench exists, so `tests/text.bcyr` adds the extra `text/draw_text_40`. A 40-character line
      takes 4.25 → 5.38 µs measured back to back, about 28 ns more a glyph for the exact sum (5.66 µs in the recorded
      run).
    - **Bench record:** the full suite ran clean twice on core 4 (within 5.5 % of each other, and outside the changed
      benches within 7 % of the last record but two). That run, 2026-12-01 at `73ee854+wip`, is in
      `bench-history.csv` and covers the `sprite` bite too.
  - **`debug` and `debug_collider`: done 2026-12-01.**
    - **The reference** (`debug_reference`) takes circle angle i of n as exactly 2πi/n (TAU is 2π, the constants
      rule). A vertex c + r·cos or c + r·sin is rounded once: rational at the angles Niven's theorem allows (0, ±1/2,
      ±1; an exact zero is +0, as Rust's `sin 0 = 0.0`), decimal elsewhere. A grid's count is the exact ceiling of
      half_extent / spacing. The collider's f64 dimensions combine with the position exactly.
    - **Rust was wrong** on 36 of 118 circle, sphere and capsule rows (1,065 outputs) and on 17 of 60 collider rows
      (ADR 0002 #39). Its circles never close: sin of f32 2π is 1.7·10^-7, not 0. On emitted grids its count is
      short: 0.3 / 0.1 gives 3 lines a side, not 4.
    - **The port changed.**
      - Circles are two-phase, as the quads are. The fast path takes the angle (π/2)·m/n as a double-double and
        `_sr_sc_kernel`, now shared with `batch.cyr`. The accurate path is crmath's triple-double. Niven angles are
        exact, through `crsum`.
      - The grid count is the exact ceiling (TwoProduct), and i·spacing is rounded once.
      - Capsule and collider sums are exact (`_sr_dg_sum`).
    - **Probe P18** found circle vertices 2^-34 to 2^-37 ulp from a midpoint. On 3 of the 4 kept, narrowing the
      correctly rounded f64 product is wrong (port-parity §1.13).
    - **12 emitted rows**, with a mutation check. Without the accurate path, 2 near-tie rows fail. Without the exact
      path, the 2 opposite-parity Niven rows fail. With Rust's count, 2 grid rows fail.
    - **Speed:** `wire_sphere_100` 152 → 207 µs (8.6× Rust), `grid_10x10` 931 → 886 ns, `wire_box_100` unchanged.
      The angle table moved from static data to the freelist: at 6 KB it took one harness past the 128 KiB advisory.
      The full suite ran clean twice (within 5 %) and is recorded in `bench-history.csv` (2026-12-01, `2500ba5+wip`).
  - **`primitives`: done 2026-12-01.**
    - **The reference** (`primitives_reference`) takes π exactly, so the sphere's φ = π·y/rings, θ = 2π·x/segments
      and the cylinder's angle 2π·i/segments. Each value is rounded once: sin and cos are rational at Niven angles and
      decimal elsewhere, and the sphere's products are decimal to the precision that decides them.
    - **Rust was wrong** on every sphere and cylinder row and on 3 planes (ADR 0002 #40). So was the class-E port,
      which used Rust's f32 π.
    - **The port changed.** The plane's coordinates and every UV are integer quotients (`_sr_uv_div`). The cylinder
      uses `debug_geom`'s `_sr_circ_pos`. The sphere's normals are correctly rounded products (`_sr_trig_prod`:
      exact, then f64 with a bound, then triple-double summed exactly), and each position is exactly half its
      normal.
    - **Rational products** of irrational factors (sin 18°·cos 36° = 1/4) are short dyadics, never f32 midpoints, so
      no exact algebra is needed.
    - **Probe P19** scanned spheres up to 64 × 64. Its closest normals sit 2^-22.1 ulp from a midpoint
      (`sphere(37, 64)`), inside the fast-path band, but no product needs the accurate path to narrow right; plan
      §5 records the gap.
    - **7 emitted rows.** Speed: `sphere_32x16` 24.4 → 29.7 µs (5.1× Rust), and 31.5 µs inside the full suite.
      Its runs were noisy, so none was recorded then. `viz`'s recorded run (`70f4573+wip`) includes it: 31.7 µs.
  - **`viz`: done 2026-12-01** (`heightfield_mesh` followed with `terrain`).
    - **The reference** (`viz_reference`) takes each normalization's quotient exactly and rounds it once, then
      clamps. `unit_t`'s guard compares the exact range with f64::EPSILON. Infinite bounds follow IEEE 754 on the
      exact terms. The heatmap's edges are o + i·d and o + (i + 1)·d, and its UVs i/n, each rounded once.
    - **Rust was right on every recorded normalization**, but wrong in general (ADR 0002 #41). Its f64 quotient,
      narrowed, rounds twice: probe P20 builds misrounding inputs on 11–44 % of its tries. Its guard misreads a range
      of 2^-52 + 2^-1074, and a range past f64's largest gives 0 or NaN. Its heatmaps are wrong on 3 of 6 recorded
      rows, and their cells need not share edges.
    - **The port changed.** `_sr_viz_t` is two-phase: an f64 quotient with a proven bound, tested on its bits, then
      candidate steps decided by an exact sign. That sign comes from a new accumulator in `src/crsum.cyr`: 134
      32-bit limbs in units of 2^-2148, exact for any finite f64 products, where TwoSum and TwoProduct fail at the
      range's ends. There is no gap and no plan §5 bound. The heatmap uses `_sr_text_pos` and `_sr_uv_div`, once per
      column.
    - **43 emitted rows**, with mutation checks: 21 rows fail without the exact path, 1 with the f64 range in the
      guard, and 2 with a single f64 edge. A subnormal input can only change a viz comparison by its sign (the guard
      keeps the range above 2^-52), so `tests/viz.tcyr` tests the accumulator on subnormal products directly.
    - **Speed:** a first cut cost +67 % on `thermo/grid_32x32`. Caching each column's edges, a bit test in the fast
      path, and inline finiteness checks brought it to 165 → 174 µs, and `acoustic/pressure_slice_32x32` to
      179 → 189 µs (+5.5 %, interleaved runs). The full suite ran clean twice and is recorded (`70f4573+wip`).
  - **`heightfield_mesh` and `terrain`: done 2026-12-01** (M3 part a is now all correct values).
    - **The reference** (`heightfield_ref`, `terrain_ref`) rounds each output once: positions o + i·d (the terrain's
      −world/2 + i·world/cells), slopes over the exact heights and span (the guard on the exact span), normal
      components c/√(1 + s² + s'²) by `_out`, UVs i/(n − 1). `generate_terrain`'s f32 `HeightField` and heights
      h·scale are its own intermediates, so it is exact end to end: a height past the largest f32 gives y = +∞ with
      its slope finite, where Rust draws 0.
    - **Rust was wrong** on 5 of 7 height fields and 5 of 6 terrains (ADR 0002 #42). Its normals overflow f32, to
      (NaN, 0, 0) or (0, 0, 0). The previous port (f64 once, Rust's f32 fields) was right on the height fields but
      wrong on 2 terrains (951 outputs).
    - **The port changed.** One builder (`_sr_hf_build`) serves both. Positions and UVs come from exact sums once per
      column or row. Slopes are (h[lo] − h[hi])·(c/(k·d)), with c/(k·d) and the guard computed once per axis. Each
      normal component is two-phase, f64 then `_sr_step32` with the exact sign of the component² − m², a degree-6
      polynomial summed by `_sr_xs_prodn`.
    - **No gap.** A component is never an f32 midpoint (4^j − M² ≡ 3 mod 4 is no sum of two squares), so the exact
      sign always decides, and there is no plan §5 bound.
    - **Probe P21** builds two-sample fields whose normal lies 2^-30 to 2^-36 ulp from a midpoint; the f64
      evaluation narrows about 10 % of them wrong.
    - **19 emitted rows**, with mutation checks: 6 fail without the exact path, 1 with a strict guard, 2 with the
      terrain's heights rounded to f32, 1 with a single f64 edge, 2 with the polynomial's cross term wrong.
    - **Speed:** a first cut cost 24–29 %. Precomputing each axis's factor and inlining the slopes and the bit tests
      brought it to +3–4 % on the terrains (5.74 → 5.98 ms at 256 × 256) and +1–2 % on M5's height fields. The full
      suite ran clean twice and is recorded (`70f4573+wip`, 2026-12-01T20:36Z).
  - **`animation`, part 1 of 3: done 2026-12-01** (brackets, linear interpolation, local transforms).
    - **The reference** (`animation_reference`) rounds `bracket`'s t from the exact quotient, and the lerp from the
      exact t: the bracket is the function's own step, so its rounded t is no input. `local_transform` is math's
      exact `compose_trs`.
    - **Rust was wrong** on 83 lerps (up to 144 ulp) and 58 local transforms, and on brackets in general (probe P22;
      ADR 0002 #43). A 1 − 2(y² + z²) of 9.3·10^-10 is 0 in its f32.
    - **The port changed.** t is `_sr_viz_t`'s. The lerp is (va·(tb − time) + vb·(time − ta))/(tb − ta), two-phase
      with `_sr_step32`. `compose_trs` is two-phase per entry, which proves `math`'s too.
    - **Rust's partition point never brackets outside ta ≤ time < tb** (P22 checks every small track), so t needs no
      clamp. The port keeps the clamp branches as defensive code.
    - **17 emitted rows**; mutation checks fail 3, 2, 3, 109 and 1 rows for the lerp's fast candidate, the guard, the
      f32 t, the f32 lerp and an f64 `compose_trs`.
    - **Kept as recorded** (`rederive_module`'s `keep`): slerp, `interpolate_rotation`, the world transforms, the
      joint matrices and `sample`. Their `animation.e.tsv` model is the port's interim method (the exact bracket
      and lerp, slerp in f64), via `check_anim`'s `only`.
    - **Speed:** `math/compose_trs` 49 → 180 ns (its bound check), `sample_rotation_64x32` 37.8 → 40.2 µs. Recorded
      (`d1cd765+wip`).
  - **`animation`, part 2 of 3: done 2026-12-01** (world transforms, joint matrices; the maintainer chose the exact
    fallback over a recorded gap).
    - **The reference** (`world_out`) multiplies the exact local matrices down each chain in dyadic rationals (Rust's
      f32 world[parent] is the function's own step) and rounds once.
    - **Rust was wrong** on 13 of 14 recorded rows of each function (ADR 0002 #44). The f64-once port was right on
      them, but not where a translation cancels under a 2^-30 rotation or a sum passes a midpoint by 2^-60.
    - **The port decides in three tiers.** First the f64 chain with rigorous norm bounds on each affine block (‖R‖₂
      from compose_trs's n·Rot(q) + (1 − n)·I) and an exact-zero mask. Entrywise absolute bounds were tried and
      rejected: they grow like √3^depth. Then double-doubles (bounds near 2^-100). Then exact dyadic numbers in
      `src/crsum.cyr`.
    - **Measured:** on random 64-joint chains, the f64 tier leaves 0.03–0.08 % of joints with unit or uniform scales
      and 7–53 % with per-axis scales; the double-double tier decides them all. The exact tier alone cost 9.5 ms per
      per-axis call, the double-double one 252 µs.
    - **22 emitted rows** and mutation checks, plus `tests/animation.tcyr`'s 12-chain comparison with the exact tier.
    - **Speed:** `compute_joints_64` 17.6 → 41.5 µs (2.35×, about 36× Rust, outside plan §11's 5–15×: a decision
      for the maintainer). No full run is recorded: the machine was loaded.
  - **`animation`, part 3: done 2026-12-01** (slerp and rotation tracks).
    - **The reference** (`slerp_exact`): the formula on exact values with t exact (bracket's own step). Where the
      weights' ratio is rational (nlerp; t = 0, ½, 1; c = 0 or ½ with 2t an integer) the output is
      (αa + βb)/|αa + βb|, in Fractions; elsewhere decimal at growing precision.
    - **Rust was wrong** on 283 of 451 recorded slerps and 129 of 380 rotation tracks (ADR 0002 #45). The f64-once
      port was right on the recorded slerps, but not on rotation tracks (bracket's rounded t) or cancellations (P23).
    - **The port:** rational branches in f64 with a bound, then exact dyadic midpoint comparisons (no rational output
      is a midpoint: three squares); transcendental in f64 with bounds, then arbitrary precision at 128/320/1100 bits
      (Ziv), past which an undecided output is taken as its tie (plan §5). The f64 tiers decided 100,000 of 100,000
      random slerps.
    - **25 emitted rows**, mutation checks for each tier, and `tests/animation.tcyr`'s identities, bound checks and
      tier agreement on 240 seeded slerps. The even tie choice is unreachable.
    - **Speed:** `sample_rotation_64x32` 39.8 → 54.5 µs (about 16× Rust; no plan §11 band for it). The first full run
      since `d1cd765` is recorded with M4's fourth bite (2026-12-02, `822a54f+wip`): 56.2 µs here, and
      `compute_joints_64` 42.1 µs (part 2).
  - **`animation`, part 4: done 2026-12-01** (clip sampling's exact time wrap; `animation` is fully re-derived).
    - **The reference** (`sample_exact`): time − ⌊time/d⌋·d exactly (the wrap is sample's own step), then the exact
      interpolation there. Rust's f32 rem_euclid rounds r + d, even to d (ADR 0002 #46). The previous port was right
      on all 61 recorded rows, wrong on the 3 emitted ones.
    - **The port** carries the time as an exact f64 pair (TwoSum(r, d)) through bracket (exact comparisons; t by
      `_sr_rq32`), the lerp (`_sr_lerp_w`) and slerp (n in three parts). An f32 time keeps its paths.
    - **Checks:** 3 emitted rows, `test_time_pairs`, and mutation checks for each use of the low part.
    - **Speed:** not measurable this time (another project's 6-thread job); a control bench moved as much as sample.
  - **M4, bite 1: done 2026-12-01** (`pbr_material`; `env`'s codecs, box filter, `mip_level_count`; ADR 0002 #47).
    Rust was wrong on 4 decode, 28 encode and 10 downsample rows; its encoder byte differs at 170 of 255 exact
    thresholds. No gap. The `env/face_mip_chain_128_srgb` bench still runs Rust's sequence (1.55 ms under load).
  - **M4, bite 2: done 2026-12-01** (`env`'s exact mip chain; ADR 0002 #48). Rust was right on all 20 recorded chain
    rows, wrong on 6 of 13 emitted (probe P24). f16 levels are exact two-limb integers; sRGB colour levels f64 with a
    bound and an arbitrary-precision fallback that always ends (no tie, by Besicovitch), or ⌊X + ½⌋ while every
    byte is ≤ 10; alpha ⌊X + ½⌋. `env/face_mip_chain_128_srgb` 1.44 → 1.46 ms. `env` and `pbr_material` are done.
  - **M4, bite 3: done 2026-12-01** (`shadow`'s point lights, atlas UVs, defaults; ADR 0002 #49). Rust wrong on 31
    point-light, 333 `tile_uv_in` and 1 `tile_uv` rows; the f64-once point faces were right but unproven.
  - **M4, bite 4: done 2026-12-01** (`shadow`'s directional matrices; ADR 0002 #50). Normalizing cancels |d|, so
    every rotation entry and the x and y translations are z/√W for exact z, W; the z translation (−(d·c)/√A −
    near)/(far − near) by a sign split and one squaring. Rust wrong on 712 of 1,448 recorded rows; the f64-once port
    right on all of them but wrong on 27 of 34 emitted (probe P25: the up switch, the zero-length guard, near-
    midpoints). The port: f64 numerators, each entry in f64 with a bound, else `_sr_dl_round` bisects on exact signs
    (`src/crsum.cyr`'s accumulator). The guards and the switch are exact. No gap. `shadow/directional_matrix` 115 →
    228 ns, `_centered` 108 → 241 ns.
  - **M4, bite 5: done 2026-12-01** (`shadow`'s cascade splits; ADR 0002 #51; `shadow` is class A throughout). With
    i/n = p/q, a split's sign against a midpoint is W's (λ = 0 or W ≥ 0), a rational R's exact comparison, or
    far^p·K^q against near^p·|W|^q at doubling precision (exact once it covers the operands). Rust wrong on 806 of
    3,502 recorded rows; the f64-once port on 81 (near's 2^-138 share of a midpoint). The fast path certifies
    `f64_pow` (R0^q against (far/near)^p, one Newton step). No gap. `shadow/cascade_splits_4` 705 → 868 ns.
  - **M5, bite 1: done 2026-12-01** (`acoustic`, `thermo`, `fluid`). The heat map is exact (one exact operation per
    channel), the defaults are literals rounded once; Rust and the port were right on all 101 recorded rows. 27
    emitted edge rows. No ADR 0002 row, no source change.
  - **M5, bite 2: done 2026-12-01** (`fluid_render`; ADR 0002 #52). Exact end to end: the casts, the heat map and
    `heightfield_mesh` are the functions' own steps (so the colour is the heat map of the exact t, and the water's dx
    and heights h·y_scale stay exact), pravash's `speed()` enters correctly rounded. Rust wrong on 120 of 143 recorded
    rows, the f64-once port on 75. Behaviour change: a dx past f32's range builds its mesh (vertices at ±∞). No gap.
    The maintainer confirmed it: a guard tests the exact operand (a cast inside it is the function's own step), as
    `viz`'s range, `terrain`'s finite heights and the directional far − near guard already did. Apply it unasked.
  - **M5, bite 3: done 2026-12-01** (`thermo_render`'s grids, profiles and cycle diagrams; ADR 0002 #53). Exact end
    to end from ushma's f64 values: a grid's edges origin + i·spacing (`src/viz.cyr`'s mesh builder now takes an edge
    function, `_sr_xz_mesh`), its colour the heat map of unit_t's exact quotient or that times alpha, a profile's
    samples and mean place, a diagram's points (the P-v origin origin.x + pv_offset exact). Each in f64 with a bound,
    else bisection on the exact sign of N − m·D for sums of products N and D (`_sr_th_round`). Rust wrong on 111 of
    140 recorded rows, the f64-once port on 65. No gap. `thermo_render.e.tsv` keeps the network's and the flux's 84.
    `thermo/grid_32x32` 175 → 157 µs, `thermo/profile_100` 9.4 → 15.7 µs, `thermo/cycle_2x100` (new) 25.6 µs.
  - **M5, bite 4: done 2026-12-01** (`thermo_render`'s networks and flux arrows; ADR 0002 #54; `thermo_render` is
    class A throughout and `thermo_render.e.tsv` is retired). A network's node i sits at angle 2πi/n exactly (TAU is
    2π under the constants rule, as debug's circles): positions through `src/debug_geom.cyr`'s exact circle path, with
    its 2^-130 gap (plan §5); a cross's ends add one exact term (`_sr_nw_pos`); colours as the profile's mean place.
    Rust's second-line test, cond / max > 0.5 rounded, is already exact (an f64 above max/2 is an ulp above, past the
    rounding boundary). A flux arrow's coordinates are B + W/√R (|q| cancels when unclamped) and its colour the heat
    map of √(|q|²/max²), decided in f64 with a bound or by exact signs of squares of big numbers (`_sr_fx_*`). Rust
    wrong on 86 of 96 recorded rows, the f64-once port on 71 (its angle took f32 π). `thermo/flux_32x32` 207 → 321 µs, `thermo/network_32` 14.9 → 16.2 µs.
  - **M5, bite 5: done 2026-12-01** (`acoustic_render`'s ray paths and pressure slices; ADR 0002 #55). The third
    user of thermo's exact-quotient machinery, so it moved to `src/viz.cyr` as `_sr_xq_*` (the N/D bisection on xs
    signs, o + e·(k·d), the f64 edge `_sr_xq_edge`, the heat map of unit_t's exact quotient `_sr_xq_unit_heat`). A
    ray's colour is start.lerp(end, 1 − Σe/8) per channel, (8b + (a − b)·Σe)/8 exactly, its clamp's ends compared
    exactly; a slice's edges and height are exact from goonj's f64 values and its colour the heat map of the exact
    unit_t. Rust wrong on 203 of 289 recorded rows, the f64-once port on 186. No gap. `acoustic/ray_paths_64x8` 78.5 → 129 µs, `acoustic/pressure_slice_32x32` 188 → 168 µs.
  - **M5, bite 6: done 2026-12-01** (`acoustic_render`'s portals; ADR 0002 #56). `normal_to_basis` is soorat's own step:
    right = r/max(√R, ε) and up = w/(rlen·max(|u|, ε)) with r = n × ref and w = r × n exact, so a coordinate is a
    rational part plus up to two terms k/√s (√R, √(R·N), or ε's floors), signed exactly by two squarings on big numbers
    (`_sr_po_*`). Rust wrong on 206 of 219 recorded rows; the f64-once port right on all of them (its f64 ties land
    exactly). No gap. `acoustic/portal` 315 → 702 ns (2.2×; the first exact cut ran 2.3 µs before a per-axis bound, the
    exact tiers and `_sr_xq_narrow`).
  - **M5, bite 7: done 2026-12-02** (`acoustic_render`'s room modes; ADR 0002 #57). The HeightField and the heights are
    the function's own intermediates, as terrain's: x and z through `_sr_tr_pos` (n − 1 cells), y the exact
    v·height_scale (`_sr_xq_lin`), the normals through `_sr_hf_build` with the height scale as g; the colour the heat
    map of unit_t(v, −1, 1)'s exact quotient, or signed_rgba on v's exact sign (a negative value rounding to −0 is blue,
    the slice's too). Rust wrong on 65 of 69 recorded rows, the f64-once port on 58. goonj's f64 samples (and pravash's
    water heights) broke the height-field builder: f64 slopes past 2^511 overflowed, an underflowed slope factor read 0,
    and subnormal heights put the exact comparator's terms below its accumulator, a write past its stack buffer (the
    water crashed). The exact path is big numbers now (`_sr_hf_exact`), taken at once outside the f64 path's range. No
    gap. `acoustic/mode_pattern_32x32` 155 → 181 µs; the water and terrain unchanged within noise.
  - **M5, bite 8: done 2026-12-02** (`acoustic_render`'s directivity balloons; ADR 0002 #58). π exact; the direction
    as the sphere's; positions in f64 within a bound, else big numbers; a rational product of irrational factors is
    always a k/4 (Niven's cosines or the pentagon pair, Conway and Jones), named exactly by `_sr_bl_drat`, so a
    position on a midpoint rounds to even; the nearest azimuth in f64 with a margin, else by the exact sign of P² −
    cos²m·F, the tie taken when undecided (exact for m = 0 at d·front = 1). Rust wrong on 49 of 51 recorded rows, the
    f64-once port on 49 and all 36 emitted. `acoustic/balloon_32x64` 1.73 → 1.39 ms.
  - **M5, bite 9: done 2026-12-02** (`acoustic_render`'s decay curves; ADR 0002 #59; `acoustic_render` is class A
    throughout and `acoustic_render.e.tsv` is retired). τ = RT60/(6 ln 10) with ln 10 exact makes each factor
    10^(−6t/RT60); t = i·T/(n − 1) exactly. x and a rational y (one 10^x term, or equal exponents: a·10^x + (1 − a)·10^y
    is no power of 10 for dyadic a in (0, 1)) are exact quotients (`_sr_xq_round`); a rational colour (f = 0, 1, ½, aₑ,
    or aₑ/(aₑ + aₗ·10^k) with k an integer, `_sr_dc_kint`) is exact on big numbers (`_sr_dc_chanx`); a transcendental
    y or colour is f64 with correctly rounded exp and log10 within a bound, else triple-doubles within 2^-120
    (`_sr_dc_td`), else the nearest (plan §5's gap). Rust wrong on 116 of 124 recorded rows, the f64-once port on 91.
    The mutation sweep caught two faults in the first cut, both on midpoints: `_sr_dc_round3` decided h ± e in f64
    (e far below h's ulp, so an h on a midpoint went to even whatever m + l said), and the triple-double clamp read
    RN(dn) ≥ 1 for a dn within 2^-54 under 1. It also caught one in `validate.py`'s `_dc_rn32` (a negative value on a
    midpoint to f64 precision took ties to even: `ulp_step` steps bits). `acoustic/coupled_decay_100` 30.7 → 61.1 µs (the first exact cut ran 202 µs:
    rational colours, floors and near-integer k all on big numbers, and the constants recomputed every curve).
  - **`pbr_optics`: done 2026-12-02** (ADR 0002 #60; Part 0c is complete, and `pbr_optics.r.tsv` is retired). Both
    functions pass prakash's typed f64 through soorat's own step, so the composition rule applies: F0 is prakash
    1.2.0's ((1 − n)/(1 + n))² rounded once to f64, then narrowed (`_sr_ior_to_f0`: the f64 formula within 2^-49, else
    exact steps on big numbers); a LUT byte is the exact quantization of prakash 2.15.2's integration rounded to f64
    (`_sr_lut_q8` takes x·255's TwoProduct error on a half). `validate.py` evaluates the LUT as directed-rounding
    decimal intervals (4.5 s for the 64 rows). Rust right on all 50 recorded `from_ior` rows and wrong on 4 of 18
    emitted (its three-rounding f64), the previous port on the same 4; the LUT rows agree with the retired R table. The
    LUT inherits prakash's f64 integration, not correctly rounded (plan §5's gap; no texel of the rows is affected).
    `pbr/from_ior_256` (new) 5.9 → 8.1 µs; the LUT unchanged.
  - **0e, the non-numeric modules** (below): done; the port's glTF spec loader follows, then 0f.
  - Class C rows (`.cr.tsv`): done (`gltf.cr.tsv`, the last, retired by #62).
  - Class R: done (`pbr_optics.r.tsv` retired, #60; the LUT rows hold its formula's exact value).
- **0d. The generated sources taken from Rust's values.**
  - `src/tables_data.cyr`: done in `tables`' bite (2026-11-18): `gen_tables.py` writes the correctly rounded sRGB
    EOTF of each byte and the exact encode thresholds.
  - `src/layout.cyr`: **done 2026-12-02** (port-parity §6.20). `gen_layout.py` checks its table against an
    independent model, WGSL's memory layout of each type's shader struct (with the uniform address space's
    constraints) or its vertex attributes' formats, self-tested on the WGSL specification's layout example and
    cross-checked against rust-old/'s shaders, and writes `tests/golden/layout.tsv` from it. Rust right on all 19
    types. When M6 ports the shaders, point the cross-check at soorat's own. Noticed: mabda 4.5.0's `vertex.cyr`
    header misdescribes SkinnedVertex3D (its preset is right).
- **0e. The non-numeric modules, against their specifications.**
  - `render_graph`: **done 2026-12-02** (port-parity §6.21). `validate.py`'s `render_graph_reference` runs each script
    on the documented contract's model and checks every order as a topological order of the enabled passes (a cycle's
    closing edge skipped; `_rg_contract`, self-tested). Rust right on all 435 rows; no port change.
  - `lod`: **done 2026-12-02** (ADR 0002 #61). `select_from_positions` compares the exact squared distance: the port
    sums in f64 within 2^-50 and takes crsum's exact sign for a near-tie. Rust right on all 300 recorded rows, wrong
    on 4 of 6 emitted. `lod/select_from_positions_1000` (new) 37.2 → 40.2 µs. `text` and `sprite` were re-derived in
    0c, their orderings with them.
  - `json`: **done 2026-12-02** (port-parity §6.21). RFC 8259 for the document, serde's derive for the struct, each
    number through bayan's typed result (an integer exactly, a float the binary64 nearest it) then `as f32`. Rust right
    on all 297 recorded rows; 2 emitted rows pin the number reading; no port change. The `_bayan_` rows stay pending.
  - `gltf`: **the corpus done 2026-12-02** (ADR 0002 #62, port-parity §6.22). `validate.py`'s `GlModel` models the
    glTF 2.0 specification (schemas with enums closed by the Properties Reference, and the prose's MUSTs); the user
    decided that every invalid asset is refused, as far as a MUST is decidable exactly from the JSON and binary data.
    `scripts/oracle/gen_gltf.py` writes 228 fixtures (31 valid, 197 invalid, each breaking one MUST); 748 rows, 78
    loading. Rust right on 163 of its 292 rows. The specification: https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html;
    its schemas: KhronosGroup/glTF, `specification/2.0/schema`.
  - **Next: the port's glTF spec loader**, emptying `tests/gltf_pending.txt` (337 rows) in small bites. After each,
    replay `gltf` with the list emptied (a scratch copy of `tests/parity.tcyr` whose `_par_skip` keeps only `gltf`, and
    of `parity_core.cyr` printing every failure's row) and keep only the rows that still fail.
    1. **The verdicts** (`src/gltf.cyr`'s `_sr_gv_*`, which transcribe gltf-json, become `GlModel`'s checks): `null`
       refused wherever a type goes; an integer written as a decimal accepted (bayan's float node, integral; past 2^53
       every such value is out of range anyway); `extras` any type, `extensions` an object of objects, each extension
       name in `extensionsUsed`, a required one refused; a pre-scan of the JSON chunk for raw control bytes and bad
       UTF-8, which bayan reads (L23); the GLB container (the header's length is the data's, chunk alignment and order,
       the BIN chunk at least `buffers[0].byteLength`, an unknown chunk after BIN ignored); enums closed; then the
       prose rules in `GlModel`'s order (`_refs`, `_asset_and_extensions`, `_buffers`, `_views`, `_accessors` with
       min/max against the data, `_meshes`, `_hierarchy`, `_skins`, `_animations`, `_cameras`, `_materials`).
    2. **The readers**: data URLs (base64); COLOR_0; normalized integers as f64 c/k narrowed, which is c/k rounded
       once for every 8- and 16-bit c (checked exhaustively); implicit flat normals (the cross product is an exact sum
       of 6 f32 products, crsum's; each component c/|c| rounded once: f64 within a bound, else exact); a clip's
       duration over every channel with a node; refusing a joint below a non-joint below a joint, and external buffer
       data.
    3. **The exact decomposition**: comparisons and roundings in Q(√A0, √A1, √A2), as `GlRad` does (signs by
       recursive conjugates on big numbers), behind an f64 path with a bound.
    Then rewrite `tests/gltf.tcyr` to the specification's verdicts and point `tests/gltf.bcyr` at valid fixtures
    (`rich.glb` and `float_stress.glb` are now invalid; `spec_ok.glb` and `spec_float_stress.glb` are not).
- **0f. Close Part 0.**
  - Every TSV header names `validate.py` as its source, with no `cargo` line.
  - Rewrite the classes in plan §5 and the "validate.py" section of `scripts/oracle/README.md`.
  - Remove the Rust-generator wording from `state.md`, `port-parity.md` and the plan, and add a CHANGELOG entry.

## Then M6, the GPU core

1. **Pin mabda 4.5.0, or a newer tag if one exists.** Check `git -C ../mabda tag --sort=-creatordate` and its
   CHANGELOG. 4.5.0 turns about 1,570 integer `var` constants into `const` (S2), and makes the `*_is_*`/`*_has_*`
   predicates return `bool` (S3), so check soorat's calls against both.
2. **Finish P12**: write its test and measure mabda's binary cost and static data. For the static data, add a
   `var _pad: i64[16384];` probe and subtract 131,072 from the reported total. Today's bare test compile has 45,368 B
   under the 128 KiB advisory. Plan the harness layout before writing code, and re-run the name-collision scan,
   including the feature profiles' dependencies.
3. **Decide class G's correctness reference before porting any pixel test.** Rust's renders in
   `tests/golden/render/` are not an oracle (ADR 0003 #7). `scenes.json` and `derive_camera.py` stay as the scene
   definitions. Options to put to the maintainer:
   - scenes whose correct pixels follow analytically (flat fills, exact coverage, known blends);
   - the shading formulas evaluated exactly at sample pixels, with the GPU tolerance stated;
   - a CPU reference rasteriser in `scripts/`.
   The uploads (vertex, index and uniform bytes) are CPU math, so they take the Part 0 reference.
4. **Port M6** (plan §3.1, §7):
   - `texture.rs`, `render_target.rs`, `compute.rs`, then `material.rs`;
   - `pipeline.rs` (sprites), `debug_draw.rs` (lines) and `mesh_pipeline.rs`;
   - `gpu.rs`'s re-export (ADR 0002 #2, #3), and `profiler.rs` and `capabilities.rs` over mabda's `profiler_*` and
     `gpu_caps_*`;
   - `error.rs`'s three `from_gpu_error_*` tests.
5. **Close each part** with the gate, then the docs (state, plan §14, port-parity, CHANGELOG, ADR rows). Close M6
   with the three-target check.

## The maintainer's standing rules

Break none of them.
- **Never commit, push or tag.** Never use the `gh` CLI; curl the GitHub API if you must.
- **Never edit `rust-old/`, and never delete it until the port is finished.**
- **Rust may be wrong.** The expected value comes from correctness, never from Rust's output, and a Rust defect is
  recorded, never fixed by a Rust release.
- **No Rust in the test path.**
- **GPU access goes through mabda only**: no wgpu-native FFI in soorat (D3).
- **Every upstream gap is filed upstream.** Write the issue as a file in the sibling repository's
  `docs/development/issues/`, add a row to plan §10, and put an `UPSTREAM(Ln)` marker at any local stand-in.
  `scripts/upstream_ledger.py --check` verifies the filed paths. When upstream archives an issue, move the row's path
  to `archived/` and say what shipped.
- **Check git, tags and the sibling repositories for facts before asking**, but don't take soorat's method from them.
- **Scope is the maintainer's.** Don't cut, defer or widen work silently. If something can't be done, name it,
  track it, and say so. A dependency update is that update, not a rework.
- **Gates run by the maintainer must log first.** A gate only they can run (a Wayland session, DRM master) must
  write `build/logs/<gate>-<timestamp>.log` before you ask.
- **Expected toolchain notices aren't bugs.** With `[deps.mabda]` at 4.5.0, every command prints
  "./lib/ shadows version-pinned … mabda 4.5.0 (pinned: 4.2.0)". That is intended. Never run
  `cyrius lib sync --full`, which would downgrade it.

## How to verify (the gate)

```bash
cyrius deps --locked --features optics,physics-debug,acoustics,thermo,fluids
cyrius build
cyrius distlib --check                       # 8 bundles: the core and 7 profiles
cyrius test --bounds                         # zero warnings, every file passed
cyrius fmt --check src/*.cyr tests/*.cyr tests/*.tcyr tests/*.bcyr
cyrius audit                                 # directly, not through a pipe
cyrius vet src/main.cyr
python3 -I -B scripts/oracle/validate.py .
python3 -I -B scripts/oracle/gen_layout.py . --check
python3 -I -B scripts/oracle/gen_tables.py . --check
python3 -I -B scripts/surface_parity.py . --check
python3 -I -B scripts/rust_test_ledger.py . --check     # --write after a test or milestone change
python3 -I -B scripts/bench_record.py . --check         # regenerate with no flag after recording
python3 -I -B scripts/upstream_ledger.py . --check
python3 -I -B scripts/doc_examples.py . --check
python3 -I -B scripts/vendor_crmath.py --check
```

- **Lint per file:** `cyrius lint f` must report 0 warnings for every `src/*.cyr` and `tests/*` file. Lines may be at
  most 120 columns.
- **Benches:** run `taskset -c 10 cyrius bench` twice, then record the second run with
  `python3 -I -B scripts/bench_record.py . --append LOG --commit <sha>+wip` and regenerate. A Cyrius-only bench needs
  an `EXTRA` entry in `scripts/bench_record.py`.
- **At a milestone's close, run the three targets.**
  - aarch64: `cyrius test --aarch64 --bounds <files>`, under qemu.
  - x86_64 PE: `cyrius test` has no `--win`. Build a wrapper (`include` `lib/assert.cyr`, `lib/overflow.cyr`,
    `lib/bayan.cyr`, then the test file) with `cyrius build --win --locked --features <that harness's features>`,
    and run it under `wine`.
  - Compare each harness's per-function lines (port-parity §5.7, §6.9).

## Gotchas this arc found

- **Static data.**
  - A top-level bare `var g[N]` is N i64 slots, so write `var g: u8[N]`.
  - Each optional feature has its own replay harness, because no two fit under the 128 KiB advisory together:
    acoustics adds 46.9 KB, thermo 60 KB and fluids (pravash) 81.5 KB. The fluids replay is 3.2 KB under (L25).
- **`cyrius build --features X` resolves only X**, and it rewrites `lib/` and `cyrius.lock` unless you pass
  `--locked`.
  - `thermo` alone picks ushma's hisab 3.4.1 pin (L11).
  - Building with every feature compiles every dependency, and goonj's and pravash's `logging_init` collide (L20).
  - To repair the lock, run `cyrius deps --features optics,physics-debug,acoustics,thermo,fluids`, drop any stale
    commit pins, then confirm with `--locked`.
- **f32 and f64 in Cyrius** (CLAUDE.md has the full rules):
  - Float literals are written as bits.
  - An integer literal passed to an `f32` parameter goes through a variable first.
  - Assign an untyped-return call to an `f64` local before doing arithmetic with it.
  - Typed-pointer casts are helpers that return `*T`.
- **The side tables are being retired.** Until a module is re-derived (Part 0), the harness reads `<module>.e.tsv`,
  `.cr.tsv` and `.r.tsv` over the Rust-recorded rows. Don't add new rows in that form.
- **The scripts read plan §14:** a milestone is done when its Status cell has ✅. Closing one changes the ledgers'
  generated pages, so regenerate `rust-test-ledger.md` and `docs/benchmarks-rust-v-cyrius.md` afterwards.

## Open, and where it is tracked

All of these are rows in plan §10:
- **Open in upstream repositories:**
  - ganita's correctly rounded tier, with `src/crmath*.cyr` standing in (L1), and an fmod (L22);
  - cyrius f32 returns and consts (L8);
  - selah's raw-RGBA encoders (L9);
  - agnodrm's display queries (L10);
  - ushma's hisab pin (L11);
  - the name clashes L18, L19 and L20;
  - prakash's allocation-free colours (L21);
  - bayan's glTF verdicts (L23);
  - pravash's static data (L25).
- **After 2.0:** mabda's native render path (L7, mabda v5.0), and bijli's visualization surfaces with `em_render`
  (L16, 2.1.0).
- **soorat's numbers on open cyrius issues:** `memcpy` word copies (L13), and `cyrius port`'s doc clobbering (L14).
- **A new project:** a shared Wayland window and input library (L15).
