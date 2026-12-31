# soorat Rust → Cyrius port plan

> **Decided 2026-11-15: the maintainer took every recommendation in §0.2 (D1–D9).**
> **M0 steps 0 and 1 are done (2026-11-15).** 1.2.0 is tagged and released (`6625dc2`). The probes are recorded in [port-parity.md](port-parity.md) §1. They confirmed the language and the math (P1–P3, P7 and P8). They also found three things the plan didn't have:
> - **dependency name clashes** that stop the full bundle compiling, and in one case give a silently wrong sRGB result (P11, ledger L18–L20);
> - a **render-loop leak** in mabda (P8, L17);
> - mabda's **missing compute** (P6, MB4).
>
> **M0 step 2 is done (2026-11-15).** `cyrius port` moved the 1.2.0 crate to `rust-old/`, and the scaffold defects are repaired (`state.md`).
> - The oracle passes all 501 tests there.
> - The Cyrius scaffold builds, tests and passes `cyrius audit`.
> - CI checks both trees.
> - ADRs 0001 and 0002 are written.
>
> **M0 is complete (2026-11-15).** Steps 3–8 built the manifest, the golden generator and corpus (`scripts/oracle/`, 1,473 rows), the parity harness, the class-G render corpus (`scripts/render_ref/`, 12 scenes), the five tooling scripts in CI, and the baselines.
>
> **M1 parts a–c are done (2026-11-15)**: error, log, math, mathx, layout (generated), colour's core, lights and lod. 6,697 golden rows all pass. The 1,149 class-E rows match the f64-once values bit for bit, and on the 28 spot-cone rows where glibc's `cosf` misrounds, the port gives the correctly rounded value (§14; port-parity §2). `material` moved to M6: it is a GPU object.
>
> **M1 part d is done (2026-11-15)**: f16 ⇄ f32 and the sRGB transfer functions, with the decode table generated from the oracle. All 5,215 `tables` rows pass; on the 3 sRGB rows where glibc's `powf` misrounds, the port gives the correctly rounded value. A correctly rounded `pow` costs about 210–280 ns: a performance item for M4's face encoding (port-parity §2.2).
>
> **M1 is complete (2026-11-15).** Part b2 added colour's `optics` half and serde, both opt-in:
> - **optics:** prakash is an optional dependency behind an `optics` feature, bundled as `dist/soorat-optics.cyr` (ADR 0002 #18). All 1,704 rows agree with Rust, so Cyrius prakash 2.15.2 and Rust prakash 1.2.0 agree once narrowed to f32.
> - **serde:** JSON is the `[lib.serde]` profile on bayan (ADR 0002 #19). It is opt-in because including bayan costs a binary ~372 KB; three bayan-policy rows stay pending.
>
> **M2 is complete (2026-11-15).** Sprites, batches, text, UI and debug geometry pass all 1,445 new golden rows bit for bit (1,328 in four new modules, 117 in `json`; 2 through correctly rounded `sinf`/`cosf` rows). The impetus collider is a third optional profile (`physics-debug`). The 2D loops run 4–11× behind Rust; the `sin`/`cos` cache and the inlined line writes are in port-parity §3.2.
>
> **M3 part a is done (2026-11-15)**: primitives, viz and terrain (ADR 0002 #23). All 637 new golden rows pass, 36 of them as class E. On those rows, Rust's f32 tessellation is up to 70 ulp from the f64-once value, and its height-field normals up to 2 ulp. All 37 Rust tests are ported; the 4 bench twins run 4.3–8.1× Rust (port-parity §4).
>
> **M3 part b is done (2026-11-15)**: animation without its glTF loader (ADR 0002 #24). All 1,777 new golden rows pass, 520 of them as class E; on the 64-joint chain, Rust's f32 joint matrices are 183 ulp from the f64-once value at the leaf (2 at the root). slerp's `acos` and `sin` are correctly rounded (`src/crmath.cyr`, vendored from kimiya 2.0.1: ledger L1), because ganita's `acos` is up to 2 ulp off and one cancelling row exposed it. CUBICSPLINE plays back as the Hermite spline (#13). 19 of 21 Rust tests are ported (the other 2 need the loader); the 4 twins run 11.3–15.3× Rust (port-parity §4.4–4.6).
>
> **M3 is complete (2026-11-15).** Part c is the GLB and glTF loader, `src/gltf.cyr`. It is an opt-in `[lib.gltf]` profile on bayan, because including bayan costs a binary ~372 KB (ADR 0002 #25).
> - **Corpus:** 292 golden rows over 146 fixtures. These are probe P9's 51 fixtures, plus variants for every schema area, sparse accessors, matrix joints, `null`s, wrapping indices and the reader's rules.
> - **Results:** 266 rows match Rust 1.2.0; 1 matches through its correctly rounded decimals; 25 are named under ADR #14 (11 inputs that panic Rust, 4 bayan refusals, 2 strings bayan reads and serde refuses).
> - **Schema checks** are transcribed field by field from gltf-json 1.4.1. *(Part 0e, ADR 0002 #62: the verdicts and reading are now the glTF 2.0 specification's, every invalid asset refused, every output exact and rounded once.)*
> - **Validation:** `validate.py` re-derives all 117 accepted documents independently.
> - **Tests and benches:** all 63 of M3's Rust tests and all 81 of its items are ported, and all 8 twins are recorded (port-parity §4).
>
> **M4 part a is done (2026-11-15)**: shadow's CPU half (`src/shadow_math.cyr`, ADR 0002 #26).
> - **Corpus:** all 6,972 new golden rows pass, 1,539 of them as class E.
> - **Where Rust differs:** its f32 directional matrices are up to 29 ulp from the f64-once values, its splits 18 and its cube faces 3. Where `far / near` or the direction overflows f32, Rust's splits and matrices become infinite or NaN, and f64's stay finite.
> - **pow:** ganita's `pow` matched a correctly rounded one on every split, so none was vendored.
> - **Tests and benches:** all 23 `shadow.rs` tests are ported. The twins run 5.1–5.9× Rust, and the splits 16.8× because of `pow`'s 200 ns (port-parity §5).
>
> **M4 part b is done (2026-11-15)**: environment's CPU half (`src/env_cpu.cyr`: face codecs, box downsample, mip chain, `mip_level_count`) and the PBR material (`src/pbr_material.cyr`, and `src/pbr_optics.cyr` in the `optics` profile).
> - **Corpus:** all 380 new golden rows pass (`env` 197, `pbr_material` 69, `pbr_optics` 114).
> - **The LUT is prakash 2.15.2's** (adopted after part b, ADR 0002 #27). Cyrius prakash 2.15.2 moved the split sum to the image-based-lighting geometry remap, which changes 76 % of the LUT's bytes. The 49 LUTs that differ from Rust's are class R, checked against an independent evaluation of 2.15.2's formula (`pbr_optics.r.tsv`, a new side table), and all match. F0 stays prakash 1.2.0's formula, which Rust computes for any IOR. The LUT is about 5 % slower (65.5 against 62.5 ms, interleaved).
> - **sRGB encoding** now finds its bytes by threshold search instead of a correctly rounded `pow` per channel, which settles M1's open item. A 128² face's mip chain drops from 5.0 to 1.4 ms, with identical bytes.
> - **Tests:** all 10 M4 tests of these modules are ported.
>
> **M4 part c is done (2026-11-15)**: the render graph (`src/render_graph.cyr`, ADR 0002 #28).
> - **Not over mabda's `rg_*`.** mabda's render graph records GPU work (compute, render and copy nodes with the resources they read and write); Rust soorat's orders named passes. So the graph is soorat's own CPU code, with Rust's search made iterative (no recursion, no allocation).
> - **Corpus:** all 435 new golden rows pass (scripts of the public calls), and `validate.py` re-derives each with an independent model.
> - **Tests and benches:** all 10 `render_graph.rs` tests are ported. Ordering `forward_with_effects` takes 327 ns; `_sr_debug` now checks the level before measuring its message (−14 % on that order).
>
> **M4 is complete (2026-11-15).** The profiler and capabilities moved to M6: both re-export mabda's types, and mabda becomes a dependency there. mabda 4.2.0's profiler lacks the pass timings four of the eight profiler tests use, filed as L24 (port-parity §5.5). The gate ran on x86_64 ELF, aarch64 and x86_64 PE, with the same outcome for every row on each (port-parity §5.7).
>
> **M5 part a is done (2026-11-15)**: the acoustic renderers' first half (ADR 0002 #29). `src/acoustic.cyr` holds the producer-free types and heat map; `src/acoustic_render.cyr`, in the new `acoustics` profile on goonj 2.3.2, draws ray paths, portals and coupled decay curves as lines.
> - **Corpus:** all 637 new golden rows pass. The 556 renderer rows are class E: f64 from goonj's f64 values, rounded once, with exp and log10 correctly rounded (`src/crmath_ext.cyr`, vendored from kimiya). 410 differ from Rust's f32 outputs, and all match the independent f64 reference bit for bit.
> - **Static data:** seven top-level byte buffers reserved eight times their size (a bare `var g[N]` is N slots), 38 KB in every binary. They are `u8[N]` now, which also keeps the acoustics harness under the compiler's 128 KiB advisory.
> - **Tests and benches:** 20 of `acoustic_render.rs`'s 35 tests are ported; 512 ray lines take 80.5 µs, the 100-step decay curve 31.2 µs.
>
> **M5 part b is done (2026-11-15)**: the acoustic meshes (pressure slices, room modes, directivity balloons), which complete `acoustic_render` (ADR 0002 #29).
> - **Corpus:** 196 new rows; `acoustic_render` is 752 rows, 564 of them accepted E, all bit-identical to the f64 reference.
> - **The balloon's gain lookup follows Rust's f32 sequence** (D4 rule a: it chooses an index). In f64, f32 π's sin at the bottom pole (−8.7e-8) made neighbouring pole vertices break an azimuth tie differently, and the pole failed Rust's own outward-winding test.
> - **Tests and benches:** all 35 `acoustic_render.rs` tests are ported; a 32 × 64 balloon builds in 1.76 ms.
>
> **M5 part c is done (2026-11-15)**: the thermal renderers (`src/thermo.cyr` in `[lib]`; `src/thermo_render.cyr` in the new `thermo` profile on ushma 2.0.0; ADR 0002 #30).
> - **Corpus:** 248 new rows: `thermo` 12 (A) and `thermo_render` 236 (E, 189 accepted), all bit-identical. ushma's types are f64 on both sides, so the oracle feeds any f64.
> - **ushma costs a binary ~712 KB** (with the bayan its JSON uses), and its test compile 60 KB of static data, so `thermo_render` has its own replay, as acoustics does. `cos` moved into `src/crmath.cyr` (one function on `sin`'s tables), which keeps `src/crmath_ext.cyr`'s 33 KB out of the thermo profile.
> - **validate.py writes class-E rows as fresh token lists**: an f32 overflow Rust guards on (a flux of 1e30) can change an output's length, and the old writer kept Rust's.
> - **Tests and benches:** all 24 `thermo_render.rs` tests are ported; a 32 × 32 flux field draws in 204 µs.
>
> **M5 part d is done (2026-11-15)**: the fluid renderers (`src/fluid.cyr` in `[lib]`; `src/fluid_render.cyr` in the new `fluids` profile on pravash 2.0.1; ADR 0002 #31).
> - **Corpus:** 151 new rows: `fluid` 8 (A) and `fluid_render` 143 (E, 117 accepted), all bit-identical. pravash's types are f64 on both sides, as ushma's are.
> - **pravash costs a binary ~457 KB** (with the bayan and thread leaves it uses), and its test compile 81.5 KB of static data, so `fluid_render` has its own replay, 3.2 KB under the 128 KiB advisory. Of that, an 8 KB trace buffer and a 14.5 KB table only pravash's `ai.cyr` reads ride along unused: filed as L25.
> - **Tests and benches:** all 15 `fluid_render.rs` tests are ported; 1,000 particle quads build in 303 µs, a 64 × 64 water surface in 476 µs.
>
> **M5 is complete (2026-11-15).** The gate ran on x86_64 ELF, aarch64 and x86_64 PE: all five parity harnesses and the three renderer test files gave the same outcome for every row on each (port-parity §6.9). `em_render` follows in 2.1.0 under D7: bijli 2.0.0 has not shipped (bijli's port is at its M5), so 2.0.0 goes without the `em` feature, and its 37 tests and 15 items are deferred in the ledgers.
> - **With M5, the CPU track (M0–M5) is done.** The `ranga` feature cannot be combined with `acoustics` or `thermo` until L18 lands, and `acoustics` with `fluids` warns on `logging_init` until L20 does.
>
> **mabda 4.3.0 and 4.3.1 shipped MB1–MB5 (2026-11-16)**, with L17, L24 and L12, and soorat's GPU probes pass against 4.3.1.
>
> Next: **the GPU track, M6, paused** while the maintainer finishes mabda's 4.4.0 and 4.5.0. The next agent starts from [`handoff.md`](handoff.md).
>
> **Step 0 detail (2026-11-15, committed as `7f3213a`, tagged as 1.2.0).** 1.1.0 was tagged and released on 2026-11-15 (`0a94507`, GitHub release 14:26 UTC) before the oracle work started. The hooks and D2's fixes therefore ship together as **1.2.0**, the final Rust release and the oracle. It is a minor release, not 1.2.0, because it adds public API (`set_bloom`, `clear_bloom`, `with_bloom_intensity` and the `oracle` feature). The maintainer tags 1.2.0.
> - Part 1, the hooks: done, every gate green.
> - Part 2, the fixes: particle damping and the bloom composite are done, each with a GPU regression test. The bathymetry item was not a defect (§6.3). CUBICSPLINE moved to the Cyrius port (ADR 0002 #13, decided 2026-11-15), because the fix needs tangent storage in public types.

> **Plan of record** for porting soorat to Cyrius.
>
> - **Versions.** Rust **1.2.0** is the final Rust release and the functionality reference (ADR 0003: the oracle is correctness, not Rust's outputs). It is 1.1.0 (the 2026-11 audit, released 2026-11-15) plus D1's hidden `oracle` feature and D2's fixes. The Cyrius port ships as **2.0.0**.
> - **Method.** tanmatra's ([ADR 0006](../../../tanmatra/docs/adr/0006-cyrius-port-with-rust-oracle.md)), as adapted by impetus, kimiya, pravash, bijli and selah.
> - **Models.**
>   - **Process: pravash** ([its plan](../../../pravash/docs/development/pravash-port-plan.md)). It is the most recent completed port and close in size: 6.9k code lines against soorat's 7.6k.
>   - **Domain: ranga** ([port mechanics](../../../ranga/docs/development/port-mechanics.md)). It does f32 pixel math and is a GPU consumer of mabda.
>   - **Images: selah**. It defines the ground-truth image classes.
>   - "As pravash", "as ranga" and so on mean: follow that document.
>
> ▶ **The critical path is mabda, not soorat.**
> - mabda 4.2.0 has no general render pipeline: no vertex or index buffers, depth, blending, uniforms in a render pass, `Rgba16Float`, or window surface (§2.1).
> - soorat reaches wgpu **only through mabda** (the maintainer, 2026-11-15), so those gaps can't be bridged with a local stand-in.
> - The plan therefore has three tracks:
>   - **CPU track (M1–M5):** about 60 % of the code. It needs nothing new from mabda.
>   - **mabda render tier (MB1–MB5):** done in mabda's repository (§8).
>   - **GPU track (M6–M9):** each milestone starts when its MB milestone ships.

| Thing | Value | Source |
|---|---|---|
| Rust source | **soorat 1.2.0**, the functionality reference (`rust-old/`, tag `1.2.0` at `6625dc2`). The code-line counts are 1.1.0's; 1.2.0 has **280 public `pub fn`s** (plus 4 in `egui_bridge`) and 912 public items in all (`scripts/surface_parity.py`). 7,649 code lines in `src/` (no tests, comments or blank lines) across 44 modules, 267 `pub fn`s and 15 `#[repr(C)]` GPU-layout types, plus 9 WGSL shaders (1,009 lines) | `VERSION`; count of `src/` |
| Tests (1.2.0) | **502**: 460 unit, 12 integration, 9 GPU smoke (they skip without an adapter), 18 oracle-hook, 2 shader-validation (naga), 1 ignored doc test. The ledger (`docs/development/rust-test-ledger.md`, `scripts/rust_test_ledger.py`): **471 to port**, 28 n/a (the oracle hooks, `egui_bridge`, naga, error text, `Send + Sync`, `GpuContext`), 3 deferred (drm, L10) | `rust-old/src/`, `rust-old/tests/` |
| Benchmarks | 35 criterion benches. History in `bench-history.csv`: a baseline and two post-audit runs (2026-11-15) | `benches/benchmarks.rs` |
| Features | `optics` (prakash), `ranga`, `physics-debug` (impetus), `fluids` (pravash), `acoustics` (goonj + hisab), `em` (bijli), `thermo` (ushma), `screenshot` (selah, uuid, chrono), `drm` (agnosys, git), `full` | `Cargo.toml` |
| Rust health, 2026-11-15 | The P(-1) audit closed with every gate clean: fmt; clippy on all features and on each feature alone; rustdoc; deny; audit; vet. 479 tests pass with all features, and the GPU smoke tests ran on the local AMD GPU | `CHANGELOG.md` 1.1.0 |
| Rust GPU and IO stack | wgpu 29.0.4 directly, plus mabda 1.0.0 (the final Rust mabda); winit 0.30.13; image 0.25.10 (PNG, JPEG, BMP); gltf 1.4.1 | `Cargo.toml` |
| Rust math | **f32 throughout**, because everything is GPU-facing. std f32 methods call host glibc: `sin` 19 calls, `cos` 16, `sqrt` 15, `round` 8 (all u8 quantization), `sin_cos` 4, `powf` 3, `exp` 2, `acos` 2, `ln` 1, `log10` 1. No glam. hisab is used only for goonj's `Vec3` | grep of `src/` |
| Cyrius toolchain | **6.7.18** | `~/.cyrius/versions` |
| mabda | **4.2.0** (Cyrius), with three backends: wgpu-native, native AMD (GFX9) and native NVIDIA (SM75). It pins **cyrius 6.7.5** | [mabda](../../../mabda/README.md) |
| Science dependencies, already Cyrius | prakash 2.15.2, ranga 2.4.0, impetus 2.0.0, pravash 2.0.1, goonj 2.3.2, ushma 2.0.0, selah 1.0.1 and agnodrm 1.8.1, all pinning cyrius 6.7.18. hisab: **3.4.1** in prakash, ushma, pravash and impetus, but **3.5.0** in goonj | each `cyrius.cyml` |
| bijli | Rust 1.2.0. The Cyrius 2.0.0 port is **in progress**: M0–M4 are done and M5 (the FDTD core) is in progress (checked 2026-11-15, at soorat's M5 part d); M6–M8 are open. The visualization types soorat consumes are M7 | [bijli state](../../../bijli/docs/development/state.md) |
| Asset libraries, Cyrius | chitra 1.4.1 (decodes PNG, JPEG, BMP and GIF to RGBA8); bayan 1.11.1 (JSON tree); sankoch (deflate, zlib, crc32; stdlib); kashi 1.3.0 (PSF/BDF/PCF bitmap fonts). **No glTF loader and no windowing library** | each repository |
| Dev hardware | PCI `0x1638`: Cezanne, which RADV reports as RENOIR (gfx90c). This is mabda's HW-verified native-AMD chip | `/sys/class/drm/card1/device/device`; [mabda benchmarks](../../../mabda/docs/benchmarks-rust-v-cyrius.md) |
| Consumers | kiran (its `rendering` feature), salai and joshua. All Rust; none is checked out locally | [agnosticos kiran.md](../../../agnosticos/docs/applications/libs/kiran.md) |
| Waiting on this port | tanmatra and kimiya defer their soorat integration modules "until soorat ports". jantu (Rust) produces soorat-shaped data. mabda's **v5.1 wgpu-retirement gate** requires soorat to run native | [tanmatra plan](../../../tanmatra/docs/development/tanmatra-port-plan.md); [kimiya rust-parity](../../../kimiya/docs/development/rust-parity.md); [mabda roadmap](../../../mabda/docs/development/roadmap.md) §v5.1 |
| Target | **soorat 2.0.0**, Cyrius, carrying everything 1.2.0 does except the not-carried list (§3.2) | this document |

---

## 0. Decisions

### 0.1 Carried from the sibling ports

- **No deferral without a language check.** A Rust feature leaves the 2.0 scope only for a written reason against §1.1: a capability Cyrius lacks, a measured cost, or nothing to test against.
- **The Rust crate is frozen.**
  - 1.2.0 moves to `rust-old/` and is never edited.
  - A generator crate in `scripts/golden/` drives it by path. *(Superseded by ADR 0003: no Rust runs in the test path. The generator is deleted, and `scripts/oracle/validate.py` derives every expected value from correctness.)*
  - If a value 1.2.0 records is wrong, it is fixed in Rust as 1.2.x and the corpus is regenerated (as tanmatra). *(Superseded by ADR 0003: a value Rust 1.2.0 gets wrong is a Rust defect, recorded as an ADR 0002 row; Rust 1.2.x is never released to change the tests.)*
- **No Rust 2.0.** API-shape fixes land in the Cyrius API only, through ADR 0002 ([kimiya's rule](../../../kimiya/handoff/memory/api-fixes-in-cyrius-port-only.md)).
- **Upstream requests never block CPU work** (as pravash §0.1).
  - Every gap in a Cyrius library or the stdlib is filed with soorat's numbers.
  - soorat ships a local stand-in, marked `UPSTREAM(Ln)` and tracked in the ledger (§10).
  - **Exception: the GPU tier.** soorat reaches wgpu only through mabda, so a stand-in for a missing mabda feature would be a wgpu FFI call inside soorat, which is ruled out.
  - The mabda work is therefore **scheduled in this plan** as milestones MB1–MB5, done in mabda's repository (§8). It is not filed and waited on.
- **Performance is measured, not gated.** Every Rust benchmark gets a Cyrius twin, and both columns are recorded in `docs/benchmarks-rust-v-cyrius.md`.
- **Accuracy beats glibc, within D4's scope.** Correctly rounded primitives are used wherever soorat computes in f64. Quantized outputs keep Rust's f32 sequence (D4). *(Superseded by ADR 0003: every output, quantized or not, is its exact value rounded once.)*
- **Tables are generated, never retyped.** tanmatra's audit found 17 of 32 hand-transcribed AME rows wrong. The sRGB table, f16 edge rows and BRDF LUT rows come from the correctness reference (`scripts/oracle/`).

### 0.2 Decided 2026-11-15 (the maintainer took every recommendation)

| # | Question | Decision | Not chosen |
|---|---|---|---|
| ✅ D1 | **Freezing the oracle.** At decision time 1.1.0 was believed uncommitted; it had already been tagged and released, so the hooks ship in 1.2.0 with D2's fixes. The golden generator needs private helpers: `viz`, `math_util`, animation's `slerp` and `bracket`, environment's f16/sRGB/downsample, and shadow's split and basis code | Add a hidden `oracle` feature that re-exports those helpers read-only, plus a test proving they are read-only (as pravash D1). They ship in 1.2.0, the oracle, which the maintainer tags. *(Since ADR 0003, 1.2.0 is the functionality reference, not the oracle, and no generator calls the hooks.)* | — |
| ✅ D2 | **Known value defects in 1.1.0's backlog.** CUBICSPLINE keeps values but drops tangents; particle damping is per step, not scaled by dt; shallow water ignores bathymetry; the bloom composite is unreachable, so bloom output is never used | **Fix all four in Rust 1.2.0 before the freeze** (each is effort S). Otherwise the corpus and the reference renders freeze wrong values that the port must reproduce, then fix again. The API-shaped items (per-draw model uniforms, depth load/clear) become Cyrius-only ADR 0002 rows. The feature-shaped items (GGX-prefiltered mips, cascade selection, node-centred heatmaps) wait until after 2.0 | Port 1.1.0 as it is and fix in 2.x |
| ✅ D3 | **GPU route for 2.0** | **WGSL on mabda's wgpu-native backend.** The nine shaders carry over verbatim. Native AMD and NVIDIA follow once mabda has a render-capable shader path (§13). Two consequences: wgpu-on-AMD is deprecated in mabda 4.0.1 (a one-shot warning; `-D MABDA_AMD_WGPU_STRICT` must stay off), and mabda's v5.1 retirement gate waits on soorat going native | Hand-encoded GFX9 and SM75 shaders for 2.0: 9 × 2 programs, no compiler, and every GPU milestone blocked. SPIR-V on native AMD: the lowerer parses only `GLCompute` and caps a shader at 256 ids |
| ✅ D4 | **Precision policy.** soorat computes in f32 because the GPU does; the Cyrius science crates now hand over f64 | **Three rules.** (a) Quantized or bit-defined outputs (u8 colours, sRGB tables, f16 packing, indices, counts, glyph lookups, UV rects) follow **Rust's f32 sequence exactly**: class A. (b) Geometry and matrices bound for the GPU are **computed in f64 and rounded once to f32** at packing: an ADR 0002 divergence, checked against Rust and against an f64 reference (§5). (c) Science inputs stay f64 until vertex packing. *(Superseded by ADR 0003: every output is its exact value rounded once, checked against the correct value, not Rust's; rule (c) stands.)* | Bit-faithful f32 everywhere ("compute in Rust's precision, not more", ranga): the cheapest parity, but it gives up §6's gains. f64 everywhere: it flips quantized outputs (ranga: f32 `0x3f010101` gave 129 in Rust, 128 in f64) |
| ✅ D5 | **Who owns the window.** mabda's wgpu path already makes the application own the entry point: a C launcher calls `mabda_main(fn_table, preinit)` | **soorat 2.0 owns no window or event loop.** The application passes a mabda `GpuContext` and a surface. A shared Wayland window library is its own project: the `win_*` client exists in four copies, in puka, cyrius-doom, jalwa and thoth | A Wayland client inside soorat, which would be the fifth copy |
| ✅ D6 | **glTF loading** | A soorat-owned `src/gltf.cyr`, built on bayan's JSON tree, `load8/16/32` and chitra for embedded images. It carries exactly 1.1.0's subset and validation: GLB plus embedded buffers, triangles only, index range checks, checked buffer views, skins, LINEAR/STEP/CUBICSPLINE. P9 (port-parity §1.6) widened it: 1.2.0 also loads **JSON-text `.gltf`**, and the `gltf` crate reads **sparse accessors**; bayan carries everything soorat reads (42 of 51 fixtures identical, and the rest are ADR 0002 #14) | A separate glTF package first. Only soorat needs one today; wait for the third instance |
| ✅ D7 | **em_render and bijli** | Port `em_render` in M5 **if bijli 2.0.0 (its M7) has shipped**. Otherwise 2.0.0 ships without the `em` feature and `em_render` follows in 2.1.0. The EM axis-convention fix (roadmap backlog) goes in with it as an ADR 0002 row. **Applied at M5's close (2026-11-15):** bijli 2.0.0 had not shipped, so `em_render` follows in 2.1.0. **2026-12-26:** bijli 2.x is out, 2.1.0 went to the toolchain and the dependencies' repairs, and `em_render` is 2.2.0's. **2026-12-30:** done in 2.2.0, on bijli 2.1.0, with the axes of ADR 0002 #12 | Hold 2.0.0 for bijli, or port against bijli's pre-M7 API |
| ✅ D8 | **Reshaped modules** | `egui_bridge`: **not carried** (Cyrius has no egui; dhancha is retained-mode). `window`: reduced per D5. `drm`: reduced to what agnodrm 1.8.1 offers (device list, driver version, capabilities) until agnodrm adds connector, mode and render-node queries (L10). `screenshot` encoding: a selah request for a public raw-RGBA PNG/JPEG/BMP encoder (L9), with selah's private encoders vendored as the stand-in | Writing new encoders in soorat |
| ✅ D9 | **Shared dependency pins** | M0 probe P4 builds the full bundle on **one hisab** and on cyrius 6.7.18. Alignment requests are filed: the hisab 3.4.1 consumers move to 3.5.x (L11), and mabda's pin moves to 6.7.18 (L12). **soorat itself declares no hisab dependency**, because goonj's `soorat_*` accessors return plain values. *P4 note:* with no root pin, the hisab version follows `[deps]` order, so §4 step 3 must declare goonj before ushma, which resolves 3.5.0. hisab 3.4.1 lacks `hisab_alloc_scope`, which goonj needs. If order-dependence proves fragile, the alternative is pinning 3.5.0 at the root, an amendment to this row | soorat pinning its own hisab |

---

## 1. Porting models, references and the language

**Models.** Copy these and adapt them:
- **pravash 2.0.1** is the template:
  - `scripts/golden/` (the generator crate, glibc header and `validate.py`; soorat's generator and header were deleted by ADR 0003, and `validate.py` became the correctness reference);
  - `tests/parity_core.cyr` and `tests/ulp.cyr`;
  - `scripts/surface_parity.py`, `rust_test_ledger.py`, `bench_record.py`, `doc_examples.py` and `upstream_ledger.py`;
  - `src/mathx.cyr` (Rust-semantics helpers) and its stable merge sort (pravash ledger L9);
  - the CLAUDE.md translation of the Rust principles.
- **ranga 2.4.0** covers f32 practice:
  - get f32 literal bits from rustc, because `f32_from(decimal)` rounds twice;
  - ADR 002, f32 transcendentals at ≤ 2 ulp: 1,419 and 1,830 of 140,608 values differ;
  - mutation testing per module;
  - identity assertions (white → L = 1), which caught bugs that round trips missed.
- **selah 1.0.1** covers image parity: [ADR 0003 "accuracy is the bar"](../../../selah/docs/adr/0003-accuracy-is-the-bar.md), with its B, R and W classes and its known-upstream-defect list.
- **kimiya** covers correctly rounded rows (`*.cr.tsv` from MPFR) and ADR 0002's "noted rows mapped" accounting.
- **impetus 2.0.0** covers correctly rounded `src/crmath.cyr` (ADR 0011).
- **mabda 4.2.0:**
  - [native-migration.md](../../../mabda/docs/guides/native-migration.md);
  - the `programs/*_e2e.cyr` patterns, `wgpu_cube_sample_e2e.cyr` in particular;
  - ADR 004, the C launcher.
- **goonj 2.3.2 and ushma 2.0.0** already ship `src/soorat.cyr`, the producer side of soorat's acoustic and thermal inputs.

**Language and toolchain** (`/home/macro/Repos/cyrius`): `docs/guides/cyrius-guide.md`, `docs/stdlib-reference.md`, `docs/ffi/fncall-abi.md` and `docs/ffi/struct-packing.md`. The f32/u32 field sizes in `struct-packing.md` are stale; the guide's 6.7.10 rule (4 bytes) holds.

**Open upstream issues this port inherits:**
- `cyrius port` clobbers project docs and omits `bench` (`cyrius/docs/development/issues/2026-11-08-…`);
- there is no scoped allocator (S1);
- `memcpy` is a byte loop;
- ganita's correctly rounded tier is still unshipped.

### 1.1 Language review: Cyrius 6.7.18 against soorat's Rust surface

| Rust in soorat | Cyrius 6.7.18 | Where | Verdict |
|---|---|---|---|
| f32 arithmetic and std f32 methods | Native `f32` (`addss` etc.). Operators are **typed by the left operand**: an f32 left operand reads the right operand's low 32 bits, so `x * 2.0` is 0. `fn f(): f32` is refused, so a function returns the bits in an i64. A `const` can't be f32, so use `var`. There are no exponent literals. ganita's f32 tier widens sqrt and the transcendentals to f64, then narrows. There is **no f32 asin/acos** | guide *Types*; `lib/ganita.cyr` 4618–5060 | port. Every mixed expression goes through `f32_from`. `acos` goes through f64 (D4) |
| f64 (D4's rule b) | Builtins within 1 ulp. x87 `exp`/`ln`/`atan` on x86 differ across targets, so use `_f64_*_polyfill` for identical bits. ganita has pow, tan, acos, atan2, hypot and cbrt | guide *Math builtins*; stdlib-reference 1108–1160 | port, with correctly rounded stand-ins (impetus crmath) on paths parity checks |
| `.round()` (8 sites, all `* 255.0` → u8) | `f64_round` rounds **ties to even**; Rust rounds half away from zero | probe | a Rust-semantics `sr_round` in `mathx` (as impetus) |
| `#[repr(C)]` + bytemuck `Pod` (15 types, plus mabda's vertex types) | Packed structs with no padding; f32/u32 fields are 4 bytes since 6.7.10. **No array fields** and no vector-type fields. Structs over 16 bytes pass through a hidden pointer | guide 1676–1736, 1944; a probe built a 96-byte nested struct | nested `SrV4`/`SrM4` structs with explicit `_pad` fields. Every layout is asserted against Rust's `size_of`/`offset_of` rows (class A, probe P1) |
| `bytemuck::cast_slice(&[Vertex])` | raw `alloc` buffers written with `store32` | — | vertex streams as byte buffers with a stride |
| `Result<T, RenderError>`, thiserror | Value-form `Result` (a tag and payload register pair) with `?`. Pitfalls: an 8-byte struct payload read back is treated as an address and segfaults (filed); 16- and 32-byte structs can't ride a `Result`; a `Result` through `callptr` loses its payload | guide *`?` Propagation*; pravash §1.1 | `SR_ERR_*` codes. Matrices (64 B) and colours (16 B) return through out-pointers |
| enums with data | `enum X: stack` takes one field per variant; others box onto the heap | guide *Sum types* | a kind plus a payload struct, as impetus's `ImColliderShape` |
| closures (`xz_heatmap_mesh(grid, \|i\| color)`, `heightfield_mesh`) | Capture by value; at most 5 parameters (3 on Windows); untyped parameters; a **one-word result** | guide *Closures*; fncall-abi *Results* | a function pointer plus a context; the colour is written through an out-pointer |
| generics, traits | monomorphized generics; static traits; `dyn` | ADR 007 | port (soorat uses few) |
| `Vec<T>`, `Vec<f32>` | `vec` holds 8-byte words, never frees an outgrown buffer, and aborts on a bad index. f32 array elements take 4 bytes | stdlib *vec* | caller-sized buffers and a frame arena (§9.4) |
| `HashMap` (`TextureCache` u64 keys; `RenderGraph` name → index) | `hashmap.cyr` with string and u64 keys; the seed is per process, so **iteration order varies** | stdlib *hashmap* | port. A test proves no output depends on iteration order |
| `sort_by_key` (stable: `SpriteBatch::sort_by_z`, test `batch_sort_stability`); `partition_point` | `vec_sort_by` is an unstable introsort. No stable sort and no binary search in `lib/` | `lib/vec.cyr` | pravash's stable merge sort (L9) and a local `sr_partition_point` |
| checked and saturating integer arithmetic | `+?` **aborts** with exit 57, which is ruled out in a library. `+\|` saturates only at i64 | `lib/overflow.cyr` | explicit compare-then-add helpers in `mathx` |
| serde on soorat-owned config types | `#derive(Serialize/Deserialize)` through bayan | guide *Derive* | port the derives where 1.1.0 has them. Science inputs now arrive as Cyrius structs |
| `tracing` | sakshi | `lib/sakshi.cyr` | port every span and warning |
| `image` decode | chitra 1.4.1 (PNG, JPEG, BMP, GIF) | chitra public surface | port. JPEG is not bit-identical to `image` (§6) |
| `image` encode | selah 1.0.1 has no public raw-RGBA encoder | `selah/src/png_enc.cyr` is private | D8, L9 |
| `gltf` | none | — | D6 |
| `winit` | none | — | D5 |
| wgpu 29 + mabda 1.0 | mabda 4.2.0's `gpu_*` tier | §2.1 | MB1–MB5 |
| `pollster` | — (mabda calls are synchronous) | — | drop |
| criterion | `lib/bench.cyr`, `.bcyr` | — | port all 35 |
| naga validation (`tests/shaders.rs`) | no offline WGSL validator; wgpu-native validates at pipeline creation | mabda proposal `v3-wgsl-frontend-choice.md` | keep naga in the oracle crate while `rust-old/` exists; a GPU smoke test creates every pipeline |
| GPU tests that skip without an adapter | the test runner has no skip status | `cbt/` | exit 0 with a printed notice (as Rust does) |
| f16 conversion (`environment`) | no f16 helpers | — | port the bit operations (class A over every edge) |
| Cargo features | `[features]` switches optional dependencies; `#ifdef` takes at most 16 names; dead-code elimination | guide *Manifest*, *Preprocessor* | one bundle; each science crate an optional dependency |
| `#[inline]`, `#[must_use]`, `#[non_exhaustive]` | `#inline` refuses more than 2 parameters, more than 32 tokens or a pointer parameter. `#must_use` exists. Enums are append-only by convention | guide *Attributes* | translate. Hand-inline hot paths only where a bench shows it |

---

## 2. What is different from the sibling ports

### 2.1 The GPU half has an upstream gate

No Cyrius program draws real geometry through mabda today. puka's `gpu.cyr` draws mabda's hand-encoded solid triangle through `@internal` helpers, and `programs/render_e2e.cyr` uses raw wgpu FFI. What soorat needs against what mabda 4.2.0's public API offers:

| soorat needs | mabda 4.2.0 | Status | MB |
|---|---|---|---|
| A render pipeline with vertex layouts (2D, 3D, skinned, line), depth state with bias, culling, blending, TriangleList and LineList, explicit bind-group layouts | `gpu_render_pipeline_create(ctx, vs, fs, fmt)` is fixed: `vs_main`/`fs_main`, no depth, no blending, no vertex buffers, automatic layout (`src/backend_wgpu.cyr` 896–924). `rpb_depth`, `rpb_cull_mode` and `rpb_vertex_layout` exist, but **`rpb_build` ignores them** (`src/render_pipeline.cyr`: "only the minimal-path fields take effect") | missing | MB1 |
| Draw-time binding: vertex and index buffers (u16 and u32), indexed draws, uniform/storage bind groups, dynamic offsets, viewport and scissor | Buffers can be created but not bound. `draw_cmd_draw_indexed` only records a command. The C launcher's function table has no `SetVertexBuffer`, `SetIndexBuffer`, `DrawIndexed`, `SetViewport` or `SetScissorRect` | missing | MB1 |
| Depth32Float targets, depth-texture binding, a **comparison sampler** (LessEqual) | `depth_texture_new` and `bglb_comparison_sampler` are wgpu-tier descriptors only. `gpu_sampler_create` offers point/bilinear × clamp/wrap. `bglb_texture_2d` hard-codes a float sample type | effectively missing | MB2 |
| `Rgba16Float` HDR targets; MSAA; several colour targets | Absent from `MabdaTexFmt` (`src/texture_format.cyr`); `gpu_*` render targets are RGBA8 only | missing | MB3 |
| Cube textures with a mip chain; writing each mip; **rendering into a cube face or mip level** | `gpu_texture_create_cube`, `gpu_texture_write_layer_level` and `gpu_render_pass_bind_texture_layer` work on wgpu. `gpu_texture_generate_mipmaps` returns NOT_IMPLEMENTED on wgpu. Rendering into a face or level is missing | partial | MB3 |
| Texture-to-texture copy (3 sites); render-target readback (screenshots, tests) | `gpu_texture_read` works for RGBA8 textures. No copy, no render-target readback | partial | MB3 |
| Compute on the `gpu_*` tier (`gpu_particles`) | On wgpu, `_backend_wgpu_compute_dispatch` **returns `GPU_ERR_OTHER` unconditionally**. The older `compute_pipeline_new` works but needs the `@internal` FFI for its bind group | partial | MB4 |
| A window surface: a `WGPUSurface` from a Wayland handle, BGRA format, present modes | `gpu_surface_configure_wgpu` needs a `WGPUSurface`, but nothing can create one, and the format is forced to RGBA8_UNORM. The native path is full-screen KMS only | missing | MB5 |
| Already there and reusable | `rg_*` render graph, `profiler_*`, `gpu_timestamps_*`, the shader, pipeline and bind-group caches, `gpu_caps_*`, the `rtb_*` render-target builder | ✅ | — |

The reusable row means soorat's `render_graph`, `profiler`, `capabilities`, `compute`, `render_target` and part of `texture` (about 1,050 lines in Rust, tests included) become thin layers over mabda. *M4 amendment:* `rg_*` turned out to be a GPU execution graph with no named passes, so the render graph is soorat's own (ADR 0002 #28); and mabda 4.2.0's profiler differs from Rust mabda 1.0's, which Rust soorat re-exports (port-parity §5.5).

Adding function-table slots changes `deps/wgpu_main.c`, and **every mabda consumer must rebuild** (mabda roadmap backlog, *Encoder debug-group FFI*). MB1–MB5 should land as **one launcher change** where possible, so consumers rebuild once.

### 2.2 Image parity needs a GPU

pravash's corpus is CPU arithmetic. Half of soorat's output is pixels. Class **G** (§5) compares a Cyrius readback against a Rust 1.2.0 readback of the same scene on the **same adapter and driver**:
- the dev box's Cezanne, RADV;
- the same wgpu-native 29 underneath both: Rust's wgpu 29 and mabda's wgpu-native 29.

The corpus header records the adapter, the driver and the Mesa version, and `--check` refuses a corpus recorded on other hardware, as kimiya does for glibc. *(ADR 0003 #7: Rust's readbacks are data, not an oracle, and `scripts/render_ref/` is deleted. Class G's correctness reference is decided at M6.)*

### 2.3 f32 is the domain precision

The sibling science crates are f64. soorat's work ends in f32 vertex and uniform data. D4 sets which values keep Rust's f32 bits and which gain accuracy.

### 2.4 The application owns the entry point and the window

D5. soorat's public API takes a mabda context. This is the biggest consumer-facing change, so the migration guide (M10) leads with it.

### 2.5 The inputs changed shape upstream

The six science crates ported first, each with its own ADR 0002. soorat 2.0 binds the Cyrius shapes, not the Rust ones:

| Feature | soorat module | Cyrius producer | Shape change since Rust |
|---|---|---|---|
| `acoustics` | `acoustic_render` | goonj 2.3.2 `src/soorat.cyr` (`soorat_*` accessors; `ray_path_*`, `directivity_balloon_*`, `CoupledDecay_*`) | f32 → **f64**; `gains[]` → `gain_band(b, band)` |
| `thermo` | `thermo_render` | ushma 2.0.0 `src/soorat.cyr` (`UsGridVisualization`, `UsHeatFluxField`, `UsCycleDiagramData`, …) | renamed; arrays flattened; still f64 |
| `fluids` | `fluid_render` | pravash 2.0.1 `PvFluidParticle`, `PvShallowWater` | Clone became an explicit deep copy |
| `physics-debug` | `debug_draw` | impetus 2.0.0 `ImColliderShape`, a flat tagged struct | the enum became kind + fields |
| `optics` | `color`, `pbr_material` | prakash 2.15.2 `Rgb` and `pbr_integrate_brdf_lut(…, out)` | prefixes added; out-pointers |
| `em` | `em_render` | bijli 2.1.0 `BjFieldSlice2D`, `BjFieldSlice3D`, `BjFieldLineVisualization`, `BjChargeVisualization`, `BjRadiationPattern`, `BjVectorFieldSample` (done in 2.2.0) | f64, as Rust's; a charge's five numbers f32 |

**Naming.** goonj already defines `soorat_*` functions, so soorat **must not use `soorat_` as its own prefix**. Use `Sr` for types, `sr_` for functions and `SR_ERR_*` for error codes. `sr_` also appears in szal and `SR_ERROR` in nous; neither is linked with soorat, and probe P11 checks a full bundle.

### 2.6 Shaders carry over verbatim

The nine WGSL files are data. They move to `shaders/` and are embedded (`[embed]`). Only the uniform-layout structs that feed them are ported, and probe P1 proves those byte for byte.

---

## 3. Scope

### 3.1 In scope for 2.0.0

Code lines exclude tests, comments and blank lines. "Track" is C (CPU, needs nothing new from mabda) or G (GPU, gated by an MB milestone).

| M | Rust module | Code | `pub fn` | Tests | Cyrius module(s) | Uses | Track |
|---|---|---|---|---|---|---|---|
| M1 | `error.rs` | 40 | — | 9 | `src/error.cyr` (`SR_ERR_*`) | — | C |
| M1 | *(Rust semantics, f16, sRGB, ulp)* | — | — | — | `src/mathx.cyr`, `src/tables.cyr` with `src/tables_data.cyr` (generated). `src/crmath.cyr` (L1's stand-in) arrived at M3 part b with slerp's correctly rounded `sin` and `acos` (`scripts/vendor_crmath.py`, from kimiya 2.0.1); `acoustic_render` (M5) adds `log10` | ganita | C |
| M1 | `math_util.rs` | 153 | 8 | 13 | `src/math.cyr` (Mat4, look_at, perspective, inverse-transpose, basis) | — | C |
| M1 | `color.rs` | 207 | 14 | 23 | `src/color.cyr`; `src/color_optics.cyr` (the `optics` profile); `src/json.cyr` (the `serde` profile) | prakash (`optics`), bayan (`serde`) | C |
| M1 | `vertex.rs`, `instancing.rs`, the 15 `#[repr(C)]` types | 2 + layouts | — | 14 | `src/layout.cyr` | mabda vertex types | C |
| M1 | `lights.rs`, `lod.rs` | ≈ 180 | 11 | 15 | `src/lights.cyr`, `src/lod.cyr` | — | C |
| M2 | `sprite.rs`, `batch.rs` | 285 | 21 | 15 | `src/sprite.cyr`, `src/batch.cyr` | — | C |
| M2 | `text.rs`, `ui.rs` | 245 | 21 | 16 | `src/text.cyr`, `src/ui.cyr` | kashi (optional, font import) | C |
| M2 | `debug_draw.rs` (geometry half) | ≈ 200 | 12 | 15 | `src/debug_geom.cyr` | impetus (`physics-debug`) | C |
| M3 | `primitives.rs`, `terrain.rs`, `viz.rs` | 549 | 7 | 37 | `src/primitives.cyr`, `src/terrain.cyr`, `src/viz.cyr` | — | C |
| M3 | `animation.rs` | 398 | 4 | 21 | `src/animation.cyr` | — | C |
| M3 | `gltf_loader.rs` (+ animation loading) | 133 | 2 | 5 | `src/gltf.cyr` (D6) | bayan, chitra | C |
| M4 | `shadow.rs` (matrices, splits, atlas; every shadow test is CPU-only) | ≈ 250 | 6 | 23 | `src/shadow_math.cyr` | — | C |
| M4 | `environment.rs` (CPU: f16, sRGB, downsample, mips; crate-private, reached through the oracle hooks) | ≈ 200 | 0 | 6 | `src/env_cpu.cyr` | — | C |
| M4 | `pbr_material.rs` (BRDF LUT) | 93 | 5 | 8 | `src/pbr_material.cyr` | prakash | C |
| M4 | `render_graph.rs` | 168 | 10 | 10 | `src/render_graph.cyr`, soorat's own (ADR 0002 #28: mabda's `rg_*` is a GPU execution graph) | — | C |
| M5 | `acoustic_render.rs` (part a: types, heat map, the three line renderers; part b: the three meshes) | 414 | 7 | 35 | `src/acoustic.cyr` (no goonj) and `src/acoustic_render.cyr` (`acoustics`) | goonj | C |
| M5 | `thermo_render.rs` | 343 | 6 | 24 | `src/thermo.cyr` (no ushma) and `src/thermo_render.cyr` (`thermo`) | ushma | C |
| M5 | `fluid_render.rs` | 216 | 4 | 15 | `src/fluid.cyr` (no pravash) and `src/fluid_render.cyr` (`fluids`) | pravash | C |
| 2.2.0 (D7) | `em_render.rs`: deferred at M5's close, since bijli 2.0.0 had not shipped; planned for 2.1.0 until 2026-12-26 | 339 | 7 | 37 | `src/em.cyr` (no bijli) and `src/em_render.cyr` (`em`): **done in 2.2.0** | bijli 2.1.0 | C |
| M6 | `texture.rs`, `render_target.rs`, `compute.rs` | 301 | 19 | 18 | `src/texture.cyr`, … | mabda MB1, MB3 | G |
| M6 | `material.rs` (a GPU texture and bind group; moved from M1 at M1 part c) | ≈ 30 | 2 | 1 | `src/material.cyr` | mabda MB1 | G |
| M6 | `pipeline.rs` (sprites) | 395 | 10 | 18 | `src/sprite_pipeline.cyr` | MB1 | G |
| M6 | `debug_draw.rs` (line pipeline) | ≈ 150 | 5 | 1 | `src/line_pipeline.cyr` | MB1, MB2 | G |
| M6 | `mesh_pipeline.rs` | 398 | 15 | 15 | `src/mesh_pipeline.cyr` | MB1, MB2 | G |
| M6 | `gpu.rs` (re-exports mabda's `GpuContext`) | 1 | — | 1 | — (ADR 0002 #2, #3) | mabda | G |
| M6 | `profiler.rs`, `capabilities.rs` (re-export mabda 1.0's types; moved from M4 at M4's close, to arrive with mabda) | 55 | 1 | 12 | `src/profiler.cyr`, `src/capabilities.cyr` over mabda `profiler_*`, `gpu_caps_*` | mabda (L24) | C |
| M7 | `shadow.rs` (passes, maps, atlas textures) | ≈ 190 | 12 | 0 | `src/shadow.cyr` | MB2 | G |
| M7 | `environment.rs` (GPU), PBR and skinned paths | ≈ 205 | 5 | 2 | `src/environment.cyr` | MB3 | G |
| M8 | `hdr.rs`, `postprocess.rs`, `ssao.rs` (1.2.0 added `set_bloom`, `clear_bloom`, `with_bloom_intensity`) | 493 | 20 | 16 | `src/hdr.cyr`, `src/postprocess.cyr`, `src/ssao.cyr` | MB3 | G |
| M8 | `gpu_particles.rs` | 255 | 7 | 5 | `src/gpu_particles.cyr` | MB4 | G |
| M8 | `screenshot.rs` | 210 | 10 | 10 | `src/screenshot.cyr` | MB3, selah (D8) | G |
| M9 | `window.rs` (surface glue only, D5; 3 fns not carried) | ≈ 120 | 8 | 8 | `src/surface.cyr` | MB5 | G |
| M9 | `drm.rs` | 141 | 5 | 9 | `src/drm.cyr` (D8) | agnodrm | C |

The `shadow`, `environment`, `debug_draw` and `window` splits were measured at M0 step 7 by `scripts/surface_parity.py` and `scripts/rust_test_ledger.py`, which fix them item by item (their `SPLITS` and `TEST_MILESTONE` tables).

**Track C:** about 4,640 code lines (61 %). **Track G:** about 2,720. **Not carried:** about 150 (`egui_bridge` and the winit half of `window`). The rest is `lib.rs` and `test_support.rs`.

### 3.2 Not carried

| Rust surface | Why |
|---|---|
| `egui_bridge.rs` (31 lines, 3 tests) | Cyrius has no egui (D8). The 3 tests are n/a in the ledger |
| winit window creation, the event loop, `WindowConfig.fullscreen` | D5. The application owns the window |
| wgpu types in public signatures (`wgpu::Device`, `TextureFormat`, …) | replaced by mabda handles and constants (ADR 0002) |
| `pollster`, `bytemuck`, `thiserror` and `Send + Sync` mechanics | no Cyrius counterpart is needed |
| thiserror message text | errors become `SR_ERR_*` codes, append-only |
| naga validation in tests | stays in the oracle crate until `rust-old/` leaves; then it is replaced by the pipeline-creation smoke test |

### 3.3 API changes in the Cyrius version (seed of ADR 0002)

Finalized at M0 step 2. ADR 0002 holds the rows as they are now, those of the later releases included. Each row says how
the harness still compares the function, so nothing leaves parity entirely.

| # | Rust 1.2.0 | Cyrius 2.0.0 | Comparison |
|---|---|---|---|
| 1 | `Result<T, RenderError>` with detail strings | value-form `Result` and an `SR_ERR_*` code | class A on the variant |
| 2 | soorat creates the device and window (`Window::new`) | the application passes a mabda `GpuContext` and a surface (D5) | — |
| 3 | wgpu types in the API | mabda handles | — |
| 4 | Matrices and geometry in f32 arithmetic | f64 arithmetic, rounded once to f32 (D4 rule b) | class E against Rust; ≤ 0.5 ulp against the f64 reference |
| 5 | Science inputs as Rust types (f32 in goonj) | the Cyrius producers' f64 types (§2.5) | the oracle feeds f32-representable inputs to both sides |
| 6 | `Vec` returns | caller buffers or a frame arena, plus explicit `_drop` | same contents (class A on counts) |
| 7 | One model matrix per `MeshPipeline` and `ShadowPipeline` (backlog: per-draw uniforms) | per-draw model uniforms through dynamic offsets (D2: an API fix in Cyrius only) | class G on multi-mesh scenes, against Rust renders drawn one mesh per pass |
| 8 | `MeshPipeline::draw` always clears depth | a load/clear choice on the draw parameters (D2) | class G |
| 9 | Cargo features | one bundle with dead-code elimination; each science crate an optional dependency | — |
| 10 | `egui_bridge` | removed (D8) | n/a |
| 11 | `drm` | agnodrm's subset (D8) | class A on what remains |
| 12 | `em_render` axis convention (if ported in 2.0, D7) | one convention for 2D data | rows mapped by name |
| 13 | CUBICSPLINE samplers keep each key's value and drop its tangents, so playback is linear (slerp for rotations) between keys | channels carry their interpolation mode and the in/out tangents, and CUBICSPLINE plays back as the glTF cubic Hermite spline (rotations normalized) | **class R** against the glTF spec formula, evaluated independently in f64. The 1.2.0 value-only rows stay for LINEAR and STEP, and for CUBICSPLINE at key times, where both agree |
| 14 | *(Superseded by #62 in Part 0e: the glTF 2.0 specification's verdicts.)* glTF verdicts on malformed input: 4 inputs that 1.2.0 accepts and bayan refuses (duplicate keys and an integer above i64::MAX in `extras`, both open bayan issues; nesting deeper than 128); 4 inputs that **panic** Rust 1.2.0 (`byteStride: 4` on POSITION, an out-of-range POSITION accessor, a float index type, an unknown target path); and document refusals D6 didn't list (POSITION without min/max, non-object `extras`, an unknown semantic, `extensionsRequired`, an invalid interpolation, mode > 6) | each is a defined `SR_ERR_*`; joint TRS numbers parse correctly rounded (bayan: 4,000 of 4,000; serde_json: 3,959) | class A on every other fixture; these rows are named in the harness (P9)
| 15 | `image` decodes up to its 512 MiB limit | chitra caps an image at 16,777,216 pixels, and the decode goes through a freeing allocator (`chitra_image_decode_budget_via`) | larger images are refused with `SR_ERR_*`; PNG/BMP class A, JPEG B-img (P10) |
| 16 | f32 `sin`, `cos`, `powf` and `expf` come from host glibc, which misrounds 0.73 % of soorat's inputs, each by 1 ulp (probe P3, port-parity §1.3) | correctly rounded: ganita's f32 tier (widen, compute, narrow) gave the reference value on all 226,050 of soorat's inputs; `acos` through `ganita_f64_acos`; `log10` through kimiya's correctly rounded `crlog` (stand-in, L1) | class C, K = 0, against `<module>.cr.tsv` where glibc misrounds; a pass is *accepted (cr)* |
| 17 | `tracing` events under `soorat::<module>`, with fields (`near=1.0 far=1.0`), for the application's subscriber | sakshi events at the same level, `soorat::<module>: <message>` (src/log.cyr); the field values are left out until soorat formats f32 as Rust's shortest round trip does, which the first module that needs it brings | not compared: log text is not API |
| 18 | `optics` Cargo feature: `Color::from_prakash(Rgb, alpha)`, `to_prakash() -> Rgb`, `from_temperature`, `from_wavelength -> Option` | an optional prakash 2.15.2 (`[features] optics`), its code in `src/color_optics.cyr`, outside `[lib]` and bundled by `[lib.optics]` as `dist/soorat-optics.cyr` (ranga's `spectral` precedent). `to_prakash` writes into an `Rgb` the caller owns; `from_wavelength` returns a value-form `Option` (Some(out) / None). `from_temperature` and `from_wavelength` leave prakash's 24-byte `Rgb` on the bump heap per call (ledger L21) | class A on all 1,704 rows of `tests/golden/color_optics.tsv`, replayed by its own harness (`tests/parity_features.tcyr`) so the core replay compiles without prakash |
| 19 | `#[derive(Serialize, Deserialize)]` on `Color`, read and written by serde_json (the tests' `to_string` / `from_str`), with `serde_json::Error` | `SrColor_to_json(c, sb)` and `SrColor_from_json(buf, len, out)` (`src/json.cyr`, on bayan; pravash's ADR 0002 #6 and #10 are the precedent). **Opt-in**, unlike Rust's unconditional derive: the `[lib.serde]` profile (`dist/soorat-serde.cyr`), because including bayan costs a binary ~372 KB of unicode tables (soorat's smoke program: 49 KB → 421 KB; bayan's open issue `2026-10-31-bundle-carries-unicode-tables-into-every-binary.md`). the Err the Cyrius-only `SR_ERR_DESERIALIZE` (appended as 12). The writer prints an f32 as bayan's round-trip digits of its exact f64 (serde_json prints its shortest), so the text differs and every document still reads back to the same bits in both. Three documents serde_json reads, bayan's tree can't, by its open issues: the integer `-0` (read as +0), an integer above `i64::MAX` and a duplicated unknown field (both refused) | class A on the decoded values of `tests/golden/json.tsv` (177 rows); the three bayan cases are rows of their own (`Color::from_json_bayan_*`), pending until bayan changes; every decode round-trips through the writer (`tests/color.tcyr`) |
| 20 | `SpriteBatch { sprites: Vec<Sprite> }`, grown by `Vec` and sorted by `sort_by_key` (stable, adaptive); `batch_to_vertices` returning `(Vec<Vertex2D>, Vec<u16>)`, or refilling the caller's `Vec`s (`_into`) | `SrSpriteBatch`: a freelist-backed array (doubling from 4; `clear` keeps the capacity) freed by `SrSpriteBatch_drop`. `sort_by_z` sorts the keys `(z << 32) \| index`, distinct and so stable by construction, returns after one pass on sorted input, and reuses its scratch arrays. `sr_batch_to_vertices(_u32)(b, a, out)` allocate from the caller's allocator (a frame arena) into an `SrQuadData`; the `_into` forms write caller buffers sized by `sr_batch_sprite_count`. `SrSprite`'s fields are reordered for alignment (68 bytes; no GPU layout) | class A on the sort permutations and the quads (`tests/golden/sprite.tsv`; the limit batches as FNV-1a digests), against the correct value since ADR 0003 (#37; `sprite.cr.tsv` folded in) |
| 21 | `TextBatch::draw_text(&str, …)` walking `chars()`; `UiLabel { text: String, … }` | text is a pointer and a byte length, decoded as UTF-8 (`_sr_utf8_next`): a byte that begins no well-formed sequence (overlong, surrogate, past U+10FFFF, truncated) counts as one character U+FFFD, which a Rust `&str` can't hold. A `SrUiLabel` **borrows** its text (pointer and length), which must outlive the label's use; Rust's owns a `String` | class A on the glyph rectangles and the sprites of every text and UI batch (`tests/golden/text.tsv`, all valid UTF-8); the ill-formed cases are Cyrius-only tests |
| 22 | `physics-debug` Cargo feature: `LineBatch::collider(&impetus::collider::ColliderShape, …)` | an optional impetus 2.0.0 (3D bundle, `[features] physics-debug`), the code in `src/debug_collider.cyr`, bundled by `[lib.physics-debug]` as `dist/soorat-physics-debug.cyr`; the shape is impetus's `ImColliderShape` | class C at 0 ulp on all 60 rows of `tests/golden/debug_collider.tsv` (Rust impetus 1.4.0 against Cyrius impetus 2.0.0), replayed by `tests/parity_features.tcyr` with `color_optics` |

---

## 4. M0: prepare, then initialize with `cyrius port`

0. **Freeze a green Rust oracle (before the move).**
   1. ✅ **The oracle hooks** (done 2026-11-15, for 1.2.0): add the hidden `oracle` feature and its read-only test (D1), then re-run every gate.
      - `src/oracle.rs` re-exports `math_util` and `viz`, which are crate-private modules. It wraps the crate-private helpers of animation (bracket, interpolation, slerp, sampler pairing, local and world joint transforms), environment (sRGB and f16 conversions, the sRGB decode table, face encode/decode, downsample, mip chain), the shadow atlas tile math and the mesh normal matrix.
      - The library itself calls the same functions. `compute_joint_matrices` goes through `world_transforms`, and the cubemap upload goes through `face_mip_chain`. Outputs are unchanged, bit for bit, and a same-machine A/B run shows no speed change (CHANGELOG 1.2.0).
      - `tests/oracle.rs` has 18 tests. Each hook agrees with the public path it backs, and calling every hook leaves every public output bit-identical.
      - The 15 GPU-layout types and mabda's vertex types have all-public fields, so the generator measures layouts itself with `offset_of!` and no layout hook is needed.
   2. **D2's fixes, then the 1.2.0 release:** fix D2's value defects, each with a regression test that fails before the fix.
      - ✅ dt-scaled particle damping. The shader applies `damping^(dt·60)`, unchanged at 60 Hz. The GPU test gives x = 0.01667 on the old shader against the expected 0.00833.
      - ✅ The bloom composite: `PostProcessPipeline::set_bloom`/`clear_bloom` and `PostProcessUniforms::with_bloom_intensity`, with a GPU test (0 → 0.5 → 0).
      - ✖ Shallow-water bathymetry: withdrawn, not a defect (§6.3). A test now locks in the correct behaviour.
      - → CUBICSPLINE Hermite: moved to the Cyrius port (ADR 0002 #13; the maintainer, 2026-11-15). `Keyframe` and `AnimationChannel` have no place for tangents without breaking struct literals, and the plan sends API-shaped fixes to Cyrius only. The 1.x docs state the limitation.

      Then re-run every gate and the benchmarks, then add the CHANGELOG entries. ✅ Done, with the release benchmarks recorded in `bench-history.csv`. The maintainer tags **1.2.0**, the final Rust release and the oracle.
1. **Probes.** Each writes a dated result into `docs/development/port-parity.md`.
   - **P1 Layout.** For each of the 15 `#[repr(C)]` types and mabda's `Vertex2D`/`Vertex3D`, compare Cyrius `sizeof` and field offsets with Rust's `size_of`/`offset_of` and with the WGSL struct layout (vec3 alignment). This proves nested-struct uniforms, since array fields are unavailable.
   - **P2 f32 traps.** Port `math_util` and compile it under `cyrius test --bounds`. Zero warnings is the gate.
   - **P3 f32 transcendentals.** Compare ganita's f32 tier with Rust's glibc f32 on soorat's actual inputs: tessellation angles, slerp, perspective's `tan`, sRGB `powf`, `log10`/`ln`/`exp` in the viz modules. Record the ulp histogram and the glibc version.
   - **P4 One hisab.** Build goonj, prakash, ushma, pravash and impetus bundles together on hisab 3.5.0 (D9).
   - **P5 mabda on 6.7.18.** The mabda bundle must build with zero warnings under `test --bounds` on cyrius 6.7.18.
   - **P6 WGSL through mabda.** Create all nine shader modules through `gpu_shader_module_create` on the Cezanne via wgpu-native. Record the deprecation warning, and confirm strict mode is off.
   - **P7 Upload cost.** Time 1,000 sprites per frame through the `memcpy` byte loop (ranga measured about 30 ms per native GPU call against 2.4–3 ms on wgpu).
   - **P8 Frame arena.** Run the sprite and debug-line batches for 10⁵ frames with RSS flat.
   - **P9 GLB.** The `test_support` fixtures parse through bayan.
   - **P10 Decoders.** chitra against `image` on PNG, JPEG and BMP fixtures: PNG and BMP must be bit-identical; measure JPEG's error against the source pixels (selah's B class).
   - **P11 Names.** A full `full`-feature bundle has no duplicate-symbol warnings.
2. **Run `cyrius port`, then repair what it clobbers** (as tanmatra §2 step 2):
   - it overwrites CLAUDE.md, the roadmap, `state.md` and CI;
   - it writes `version = "0.1.0"`;
   - it leaves `bench` out of `[test] stdlib`;
   - it writes undocumented stubs, so `cyrius audit` fails.
3. **`cyrius.cyml`:**
   - `[deps]`: mabda, chitra, bayan, prakash, ranga, impetus, pravash, **goonj before ushma** (P4: that order resolves hisab 3.5.0), ushma and selah, with bijli once D7 allows. **agnodrm only behind a `drm` feature**: Rust's `full` excludes `drm`, and agnodrm clashes with sigil when selah is present (P11, L19). The science crates are optional per feature; *(M6, ADR 0002 #63: mabda too, behind `gpu`, since a plain dependency is prepended to every compile and probe P12 put the fluids replay over the static-data advisory; the GPU half is the `[lib.gpu]` profile)*
   - `[embed]`: the nine shaders;
   - `[lib]`: bundle order;
   - `[build] dce = true`;
   - `[test]` with `bench`.
4. ✅ **The golden generator** (done 2026-11-15): `scripts/oracle/`, driving `rust-old/` by path, its lock seeded from 1.2.0's. See `scripts/oracle/README.md`. *(ADR 0003 deleted the generator (git history `3fee87b`). Part 0 re-derived every row from `validate.py`'s correctness reference, keeping the inputs; Part 0f retired the platform header with the last Rust-recorded table, `constants.tsv`.)*
   - TSV rows as tanmatra's, with a new **f32 token** `g:<8 hex>` beside `f:<16 hex>`.
   - A header recording the platform (glibc, CPU FMA). `--check` refuses a corpus from another platform. The adapter and Mesa are recorded by the class-G corpus (step 6).
   - Deterministic: two runs are byte-identical.
   - M0 modules:
     - `constants`, 18 rows;
     - `layout`, 19 rows (P1);
     - `math`, 1,436 rows, `math_util` on P2's grid, class E and A.
   - `validate.py` re-derives every `math` row bit for bit without Rust, by emulating f32 in Python f64. It writes `math.e.tsv`: 1,149 rows where Rust's formula in f64, rounded once, differs from Rust's f32 outputs. It also checks `constants` against `rust-old/src`.
5. ✅ **The parity harness** (done 2026-11-15): `tests/parity_core.cyr` and `tests/ulp.cyr` from pravash, with:
   - the `g:` token, and `ulp32_*` on the 32-bit ordered line;
   - class E, through `<module>.e.tsv` (pravash's `.d3.tsv` mechanism);
   - the correctly rounded `.cr.tsv` rows (ADR 0002 #16).

   *(Since Part 0, every row is class A against the correct value and no side table is left.)*
   
   `tests/parity.tcyr` replays all 1,473 rows. At M0 every row is pending and the run exits 0. It runs in CI through `cyrius test`, and `validate.py` runs in CI too.
6. ✅ **The render-reference harness (class G)** (done 2026-11-15): `scripts/render_ref/` renders the reference scenes with Rust 1.2.0's public API on the Cezanne and writes `tests/golden/render/`, 180 KB. See `scripts/render_ref/README.md`. *(ADR 0003 deleted its Rust crate; the renders are data, not an oracle, and `scenes.json` stays as the scene definitions. Class G's reference is decided at M6.)*
   - **The files:**
     - the scene definitions, `scenes.json`, which the renderer itself reads; every number is an exact f32;
     - the call sequences and fixed state, `scenes.md`;
     - 12 PNG readbacks (128²);
     - `manifest.tsv`, which records the adapter, driver, Mesa, glibc, wgpu and soorat versions;
     - `uploads.tsv`, with the size and sha256 of every CPU buffer each scene uploads, so the Cyrius side can check its uploads before comparing pixels.
   - **Determinism:** two renders on separate devices are byte-identical. `--check` exits 1 on a difference and 2 on another adapter or stack.
   - **Scenes:** `sprite_grid`, `debug_lines`, `pbr_lit`, `shadow_mesh`, `ibl_sphere`, `post_bloom_tonemap` (with `set_bloom`), `post_ssao`, `gpu_particles` (simulated, then drawn as sprites), and `science_acoustic`, `science_thermo`, `science_fluid` and `science_em`. **The skinned mesh was dropped:** 1.2.0 has no public pipeline that builds `pbr_skinned.wgsl` or binds `JointUniforms`.
   - **What 1.2.0's public API forced, which M6–M8 must decide on** (each becomes an ADR 0002 fix or a class-G-matched behaviour):
     1. no public skinned pipeline;
     2. no particle render pipeline, since nothing draws `InstanceData`;
     3. no SSAO normals pass, so a constant +Z normal texture is used;
     4. camera math (`look_at`, `perspective`) is crate-private, so the scenes store the matrices, derived once by `derive_camera.py`;
     5. `MeshPipeline::draw` always clears depth and has one model uniform (ADR 0002 #7, #8), so multi-object scenes are one concatenated mesh;
     6. `LinePipeline` loads depth while a new `DepthBuffer` is zero-filled, so lines fail the depth test unless a draw clears depth first;
     7. a zero-filled shadow map shadows light 0 everywhere until a shadow pass clears it to 1.0.
   - The Cyrius side renders the same `scenes.json` once mabda's render tier lands (M6).
7. ✅ **Tooling** (done 2026-11-15): `scripts/surface_parity.py`, `rust_test_ledger.py`, `bench_record.py`, `doc_examples.py` and `upstream_ledger.py`, adapted from pravash and impetus. They run in CI as the `port-tooling` job.
   - A milestone counts as done when its §14 row has ✅. Every checker takes `--done Mn` to preview a gate.
   - Ported tests are `test_group("<Rust test name>")` (`tests/README.md`).
   - The Cyrius bench history is `bench-history.csv` at the repository root.
   - Today: 912 public items (827 pending, 77 n/a, 8 deferred); 502 Rust tests (471 pending, 28 n/a, 3 deferred); 35 benches pending; 16 ledger rows with 14 filed paths, all present.
8. ✅ **Baselines** (done 2026-11-15): the Rust bench column of `docs/benchmarks-rust-v-cyrius.md` is the 1.2.0 release run (`rust-old/bench-history.csv`, 2026-11-15T21:19Z), written by `bench_record.py`. The M0 corpus has no class-C rows, so there are no C bounds to set yet; each milestone sets its functions' bounds at its first replay. The §10 requests are filed.

---

## 5. Parity policy

**The oracle is correctness** (ADR 0003, decided 2026-11-18; Part 0 re-derived the corpus by 2026-12-03). A golden
row's expected output is the function's definition evaluated exactly and rounded once to the output type, or, for a
non-numeric output, what its specification requires through an independent model (`scripts/oracle/validate.py`;
`gen_layout.py` for the GPU layouts). Rust 1.2.0 says what each function does; its outputs are never the expected
value.

| Class | Tolerance | soorat |
|---|---|---|
| **A — correct** | identical bits or integers (NaN matches any NaN) | every golden row: 29,082 in 32 modules, among them colours and their bytes, sRGB tables, f16 packing, indices and counts, glyph lookups, every vertex, normal, UV and matrix, the shadow splits, animation, glTF verdicts and readers, the JSON reading, struct layouts, the BRDF LUT |
| **Unit tests** | the tolerance stated in the test | the ported Rust tests and soorat's own (`tests/*.tcyr`): properties such as winding against normals, unit normals, white → white, slerp endpoints, the 12 integration tests |
| **G — image** | analytic scenes bit for bit; lit scenes at sample pixels within a tolerance derived from WGSL's floating-point accuracy rules (ADR 0003 #7, decided 2026-12-03) | the reference scenes in §4 step 6: flat fills, pixel-aligned coverage and 8-bit blends exactly; shading against its formula evaluated exactly at the sampled pixels. Rust's renders in `tests/golden/render/` are data, not an oracle; the uploads are CPU math and take class A |

Retired by ADR 0003 (historical in §6, §14 and port-parity): **B** (≤ 2 ulp, f32 paths kept bit-faithful to Rust),
**C** (a transcendental's ulp bound, with `.cr.tsv` correctly rounded rows), **E** (Rust's formula in f64 rounded
once, the differing rows in `.e.tsv`), **R** (an adopted formula's rows in `.r.tsv`) and selah's **B-img** (it
returns with class G's reference). Each of their rows is now class A against the correct value, and no side table is
left: the parity harness fails a row of another class and a module whose side table reappears.

Rules:
- **Never widen a tolerance to make a row pass.** A failure is a port defect, a reference defect (fixed in
  `validate.py`, with a fixture or an emitted row that shows it), or an upstream defect: the row waits under its own
  name (`_bayan_`, `_prakash`), with a request filed (§10). A row where Rust 1.2.0 is wrong is a Rust defect,
  recorded as an ADR 0002 row; Rust 1.2.x is never released to change the tests.
- **Branch points, tested on both sides:**
  - slerp's `cos > 0.9995` nlerp switch;
  - the shadow guards `extent ≤ 0`/NaN and `depth_span < 1e-10`;
  - the split sanitizing (near, far, λ, count);
  - grid backing (`product(dims) ≤ len`, checked);
  - the sRGB thresholds 0.04045 and 0.0031308;
  - f16's subnormal and overflow edges;
  - the 4..=1024 segment clamp;
  - `partition_point`'s ends;
  - non-finite inputs to every colour map.
- **Method bounds (ADR 0003, decision 6).** Where a port method is not provably correctly rounded on every input,
  this says where it can miss and by how much:
  - `batch_to_vertices` (`src/batch.cyr`, Part 0c): correctly rounded unless a position's exact value lies within
    2^-130 of its products (2^-150 of their f32 factors) of an f32 midpoint. There it is at most 1 ulp off. No such
    input is known: probe P16 and the near-tie rows (port-parity §1.11).
  - The circles of `debug` (`_sr_circ_pos`), the `primitives` cylinder (the same) and the sphere's products
    (`_sr_trig_prod`), Part 0c: the same gap, 2^-130 of the value of an f32 midpoint, at most 1 ulp. No such input
    is known: probes P18 and P19 (port-parity §1.13, §1.14).
  - `viz`'s normalizations and heatmap (Part 0c) have no gap. `_sr_viz_t`'s exact path settles every midpoint over the
    whole f64 range (`src/crsum.cyr`'s fixed-point accumulator), and the heatmap's edges are exact sums (port-parity
    §4.1).
  - Nor do the height fields and terrain (Part 0c). Each normal component's exact path signs a polynomial on big
    numbers over any f64 heights (`_sr_hf_exact`), and no component is a midpoint itself (port-parity §4.1, §6.16).
  - Nor do `animation`'s brackets, lerps, local transforms, world transforms and joint matrices (Part 0c). The joint
    chains fall back from f64 to double-doubles to exact dyadic numbers (port-parity §4.4).
  - `animation`'s `slerp` and rotation tracks (Part 0c): correctly rounded unless an output, a zero's sign or the
    guard's comparison lies within 2^-1100 of its tie (on weights of magnitude ≤ 1) without being exactly on it. There
    the port takes the tie: the even neighbour, an exact zero's sign, the identity. Exact ties (a rational ratio of
    the weights, a zero weight) are therefore right. No such near-tie is known, and none is expected among the 2^288
    inputs at 2^-1076 each. The rational branches (nlerp; t = 0, ½, 1) have no gap (port-parity §4.4).
  - `AnimationClip::sample`'s time wrap has no gap: the wrapped time is an exact pair, compared and divided exactly.
  - Nor do `env`'s codecs, box filter and mip chain (exact thresholds, the correct table, `_sr_cr_sum_f32`; the
    chain's f16 levels as exact integers, its sRGB ones in f64 with a bound and an arbitrary-precision fallback that
    always ends, since no level is on a threshold; port-parity §5.3).
  - Nor do `shadow`'s point-light faces and atlas UVs (exact quotients), its directional matrices (exact signs of
    expanded products; the up switch is never an equality) or its splits (a rational R exactly; an irrational one by
    a power comparison that is exact once its precision covers the operands; port-parity §5.1).
  - Nor do the fluid renderers (exact sums and quotients; pravash's speed corrected to its correctly rounded value when
    the colour needs it; port-parity §6.11).
  - Nor do the thermal grids, profiles and cycle diagrams (exact signs of sums of products, over f64's whole range;
    port-parity §6.12), nor the flux arrows (exact signs of squares of big numbers; §6.13). A thermal network's node
    positions share the circles' 2^-130 gap above (§6.13).
  - Nor do acoustic ray colours and pressure slices (exact sums over 8 and `_sr_xq_*`; port-parity §6.14), nor
    portals (two radicals, signed by two squarings on big numbers; §6.15), nor room modes (terrain's positions, exact
    heights, and height-field normals decided on big numbers over any f64 heights; §6.16).
  - `acoustic_render`'s directivity balloons (Part 0c): the circles' gap above, a position or a nearest-azimuth
    decision within 2^-130 of its tie without being on it. There a position is the f32 nearest its triple-double
    value and a lookup takes the tie (the first azimuth). Exact ties are right: a rational direction product (a k/4)
    is named exactly, and the lookup's one exact tie (m = 0 at d·front = 1) is the tie it takes (port-parity §6.17).
  - `acoustic_render`'s decay curves (Part 0c): a transcendental y or colour, or the floor test, within 2^-120 of its
    tie without being on it. There an output is the f32 nearest its triple-double value and the floor follows the
    triple-doubles' sign. Exact ties are right: a rational log10 E (one 10^x term, equal exponents) or f (0, 1, ½, aₑ,
    factors 10^k apart) is exact, and log10 1e-10f32 is irrational, so a one-term floor test is never a tie
    (port-parity §6.18).
  - `pbr_optics` (Part 0c): F0 has no gap (exact steps on big numbers). A LUT byte inherits prakash 2.15.2's f64
    integration, which is not correctly rounded: a byte differs from the correct one only where that f64 lands across
    a byte boundary from the exact value. No texel of the 64 rows does; under ADR 0003's composition rule such a row
    would wait on prakash (port-parity §6.19).
  - `gltf` (Part 0e): the outputs have no gap (normalized integers c/k, flat normals c/|c| and a matrix's decomposition
    rounded once, the last by exact signs in Q(√A0, √A1, √A2)). The verdicts leave two MUSTs of the glTF 2.0
    specification unchecked, having no exact test: a matrix's normalized determinant "close to" ±1 (only zero is
    refused) and a rotation "unit within the margin of floating-point precision"; image contents aren't decoded
    (port-parity §6.22). The port reads an accessor for its checks only up to 2^26 components and refuses a document
    with a larger one (§6.23); no fixture reaches it.
- **Class G belongs to one machine.** Its reference (analytic and sampled, ADR 0003 #7) is replayed on the dev box. CI runs the golden
  corpus (class A) and the unit tests, and the GPU smoke tests skip without an adapter. Class G is gated per milestone
  locally, as mabda's HW gates are.
- **A quantized value is quantized from the correct value** (ADR 0003 supersedes D4(a)): a u8 colour is the byte of
  the exact channel, not of Rust's f32 sequence.

---

## 6. Expected accuracy: Rust 1.2.0 → Cyrius 2.0.0

The expectations below are **predictions with a mechanism**. Each is measured at its milestone and recorded in `port-parity.md`, so the claim becomes a number. The sibling measurements that back the method come first. *(Written at M0, before ADR 0003. The class column is history: every golden row is now class A against the correct value, and port-parity records how far Rust 1.2.0 was from it.)*

### 6.1 What the sibling ports measured

| Port | Measured gain over Rust | Mechanism |
|---|---|---|
| kimiya | glibc misrounds **0.1–5 %** of transcendental calls (log10: 4.6 % of the golden arguments). The port is correctly rounded on ≥ 10⁶ arguments per primitive against MPFR. CFSE −2.2e-16 → **exactly 0**. Rydberg λ was off by up to 9.0·10⁷ ulp in Rust | correctly rounded primitives; rationals rounded once |
| impetus | glibc misrounds 0.105 % of `exp`, 0.14 % of `sin`, 0.15–0.17 % of `cos` | correctly rounded `crmath` (ADR 0011) |
| pravash | 43 math rows corrected; f32 neighbour keys → f64; **bit-identical across x86_64 ELF, PE and aarch64**, which Rust does not promise | correctly rounded math; precision fixes as ADR rows |
| ranga | blur bias mean −1.00 → **0.00** (worst −1.94 → 0.50); bilateral −0.47 → 0.00; JSON floats 4,000/4,000 decoded correctly against serde_json's 2,782/4,000 | algorithm fixes; correctly rounded parse |
| ranga (warning) | 11 colour functions computed in f64 were "more accurate and therefore wrong": f32 `0x3f010101` gave **129 in Rust, 128 in the port** | the reason for D4(a) |
| selah | three Rust defects fixed, among them `image`'s JPEG FDCT rounding with 2¹⁰ where 2¹⁴ is right | ground-truth image classes |

### 6.2 soorat, area by area

| Area | Rust 1.2.0's error source | Cyrius 2.0.0 approach | Expected | Class |
|---|---|---|---|---|
| u8 colours, sRGB tables, f16, BRDF LUT bytes, UV rects, glyphs | f32 sequence; `round` half away from zero | Rust's sequence exactly; `sr_round`; tables generated from the oracle | **identical** (no gain, by design) | A |
| Matrix builders (`look_at`, `perspective`, `ortho`, the directional light matrix) | each element is several roundings deep in f32 (dot products, `tan`); typically 0–2 ulp, unbounded relative error under cancellation (for example the translation column for an off-origin center) | f64 arithmetic, one rounding at packing | **≤ 0.5 ulp per element** against the f64 reference (except listed double-rounding rows); against Rust, the gain shows on rows with cancellation | E |
| Normal matrix (`inverse_transpose_3x3`, cofactors / det) | relative error ≈ κ·u_f32 (u = 2⁻²⁴), growing with non-uniform scale | f64 cofactors and det | ≤ 0.5 ulp for κ ≲ 10⁶ (the f64 work keeps about 2²⁹ more headroom); identical where κ is small | E |
| Joint matrices (`compute_joint_matrices`, chains up to 64) | f32 error grows with chain depth (≈ depth × a few ulp at the leaf) | accumulate world transforms in f64, round once per joint | leaf joints **≤ 0.5 ulp** regardless of depth; the gain grows with depth (the 64-joint bench chain is the headline row). **Measured at M3 part b:** Rust's leaf is 183 ulp from the f64-once value (joint 15: 40, the root: 2); port-parity §4.4 | E, R |
| Quaternion slerp | f32 `acos` and `sin(θ)` in the denominator; relative error ∝ u/θ near the 0.9995 switch (θ ≈ 0.032 rad, so tens of ulp) | f64 `acos`/`sin`, **correctly rounded** (`src/crmath.cyr`, kimiya's: ganita's `acos` is up to 2 ulp off, and cancelling weights expose it), one rounding | **≤ 0.5 ulp** across θ; the largest gain sits just above the nlerp switch. Measured at M3 part b: 0 ulp against the f64-once value on all 451 slerp rows; Rust is up to 58 ulp off on rotation tracks, and returns the identity where its f32 dot product overflows | E |
| Cascade splits (practical split, `powf`) | f32 `powf` plus the blend | f64 `pow` (ganita, ≤ 1 ulp; correctly rounded stand-in where parity needs it) | ≤ 0.5 ulp. **Measured at M4 part a:** 0 ulp against the f64-once value (with a correctly rounded `pow`) on all 3,502 rows using ganita's `pow`, so no stand-in; Rust is up to 18 ulp off, and infinite or NaN where `far / near` overflows f32 | E |
| Tessellation (sphere, cylinder, balloon, charges) | the angle `i as f32 * step` is rounded before `sin`/`cos` | f64 angle and f64 `sin`/`cos` | vertices ≤ 0.5 ulp; seam vertices meet to within 1 ulp | E |
| Terrain and height-field normals | sqrt-only f32 arithmetic, ≤ about 2 ulp | **f64 under D4(b)**, decided at M3 part a: one rule for every mesh, and the terrain twins stay inside §11's 4–10× | ≤ 0.5 ulp against f64 (E). Rust's f32 is ≤ 2 ulp from it on every golden row (port-parity §4.1) | E |
| Science visualization (normalization, colour maps, heights) | inputs arrived as f32 from Rust goonj (rounded at the source, about 6e-8 relative); normalization in f32 | f64 inputs from the Cyrius producers; normalize in f64; narrow at packing | ≤ 0.5 ulp per vertex against f64; the **input rounding step disappears** for acoustics | E |
| f32 transcendentals kept in f32 | glibc f32 (version in the corpus header) | ganita's f32 tier: widen, compute within 1 ulp, narrow | about 1 % of values differ from Rust, all ≤ 2 ulp (ranga ADR 002: 1,419 and 1,830 of 140,608); ≥ 99 % correctly rounded | C |
| JPEG-decoded textures | `image` 0.25's decoder | chitra 1.4.1 | not bit-identical; held to selah's B bar (mean ≤ Rust + 0.05, max ≤ Rust + 2) | B-img |
| PNG and BMP textures | lossless | chitra | identical | A |
| Rendered pixels | the GPU, in f32 | same WGSL, same driver | **identical** where uploads are identical; ≤ 1 LSB on ≤ 0.1 % of pixels where class-E uploads move by ≤ 1 ulp (edge coverage and .5 rounding) | G |
| Cross-target determinism | Rust promises none (glibc, FMA contraction) | `_f64_*_polyfill` forms and correctly rounded stand-ins | bit-identical CPU outputs on x86_64 ELF, PE and aarch64 (as pravash) | A–E |

### 6.3 Gains that are not arithmetic

These belong to D2: fixed in Rust 1.2.0 before the freeze, so both columns carry them. D2 also listed shallow-water bathymetry, but that was not a defect: pravash stores `height` as the surface elevation η (depth is `height − ground`), so soorat already renders the free surface.

| Defect | Change |
|---|---|
| dt-scaled particle damping | frame-rate independent |
| bloom composite | bloom output is actually used |

These are fixed in Cyrius only, through ADR 0002:
- per-draw model uniforms (multi-mesh scenes become correct);
- depth load/clear;
- **CUBICSPLINE Hermite interpolation** (#13): animations follow the authored curve instead of a linear path between keys. Rust has no row for it, so it is checked against the glTF formula (class R).
- **The BRDF LUT's split sum** (#27): prakash 2.15.2's image-based-lighting geometry remap, where 1.2.0's direct-lighting one darkened grazing angles at low roughness (scale + bias 9 of 255 where it should be about 255). Checked against an independent evaluation of 2.15.2's formula (class R).

---

## 7. Milestones

Every milestone ends with pravash's gates:
- `cyrius build`;
- `cyrius test` and `test --bounds` with **zero warnings** (the f32 and f64 type diagnostics appear only there);
- `cyrius bench`, recorded against Rust;
- `vet`, `lint`, `fmt --check`;
- `distlib --all`, `distlib --check`, `deps --locked`;
- surface parity; the test ledger; `upstream_ledger.py --check`;
- on x86_64 ELF, x86_64 PE and aarch64 for the CPU classes;
- class G on the dev box for GPU milestones;
- the CHANGELOG and `state.md`.

Large milestones go in parts, each part gated.

| Milestone | Modules | Key work | Golden grid (minimum) | Gate |
|---|---|---|---|---|
| **M1 Foundation** (parts a–d) | a: error, log, math. b: mathx, layout, color (b2: its `optics` half and serde). c: lights, lod. d: tables (f16, sRGB; crmath moved to M5, its only caller's milestone). `material` moved to M6 (a GPU object) | `RenderError` → `SR_ERR_*`. Rust-semantics helpers (`sr_round`, checked ops, `sr_partition_point`, stable sort). f16 and sRGB with generated tables. Mat4 and vector ops with D4(b) packing. All 15 layouts proved (P1) | every f16 edge; the full sRGB domain; colour hex parsing including malformed input; matrices at degenerate inputs (zero up, zero extent, NaN); every layout row | C |
| **M2 2D** (a–b) | sprite, batch, text, ui, debug_geom | sprite batching with the u16 index limit, the stable z-sort, UV rects; bitmap-font layout; UI quads; wire shapes and impetus collider shapes | batches at 0, 1, the limit and the limit + 1; sort ties; every glyph; each `ImColliderShape` kind | C |
| **M3 Geometry and animation** (a–c) | primitives, terrain, viz, animation, gltf | outward winding everywhere; height fields with non-finite heights; keyframe sampling (LINEAR, STEP, and CUBICSPLINE with Hermite tangents per ADR 0002 #13); slerp; unsorted and cyclic joint chains; the GLB loader with every 1.1.0 rejection | tessellation counts 3…1024; slerp across θ including the switch; chains of 1–64 joints, sorted and unsorted; the `test_support` GLB fixtures plus truncated and malicious ones | C |
| **M4 Lighting math and infrastructure** | shadow_math, env_cpu, pbr_material, render_graph | directional light matrices (including the centred variant); practical splits; the atlas; mip chains and box filters; the BRDF LUT bytes; the render graph (soorat's own, ADR 0002 #28) | splits over (near, far, λ, count) including bad input; atlas tiling at 1…64 lights; mips for sizes 1…2048; the LUT at every resolution 1.1.0 allows | C |
| **M5 Science visualization** (a–d) | acoustic, thermo, fluid, em (D7) | bind the Cyrius producers (§2.5); grid backing checks; NaN-safe colour maps; segment and quad caps | each renderer at empty, minimal, backed, unbacked, NaN and huge headers; f32-representable inputs fed to both sides | C |
| **MB1–MB5** (mabda) | see §8 | the mabda render tier | mabda's own gates, plus soorat's P6 | mabda |
| **M6 GPU core** (a–c) | texture, render_target, compute, sprite_pipeline, line_pipeline, mesh_pipeline, profiler, capabilities (moved from M4) | the first pixels: sprites, lines, a lit mesh, depth, per-draw uniforms (ADR 0002 #7) | class G: sprite grid, lines, single and multi-mesh scenes | G (MB1, MB2) |
| **M7 Shadows, IBL, PBR** (a–c) | shadow, environment, the PBR and skinned paths | the shadow map pass and comparison sampling; cube maps with a CPU mip chain; PBR + IBL; the skinned shader compiled (Rust 1.2.0 has no skinned pipeline: ADR 0003 #7, 2026-12-03) | class G: shadowed mesh, IBL sphere (ADR 0003 #7's M7 extension); the skinned scene dropped | G (MB2, MB3) |
| **M8 Post, particles, screenshots** (a–c) | hdr, postprocess, ssao, gpu_particles, screenshot | the HDR target, bloom (composited after D2), tonemap, SSAO; the particle compute; readback and encode (D8) | class G: post chain, particles after N steps; screenshot bytes class A for PNG and BMP | G (MB3, MB4) |
| **M9 Integration** | surface, drm, examples | the application-owned window path (D5) on a Wayland test client; the agnodrm subset; the 1.1.0 example ported | an end-to-end frame presented and read back | G (MB5) |
| **M10 Release 2.0.0** | all | Rust-test ledger (all 502: 434 to port, 28 n/a, 40 deferred, 37 of them `em_render`'s under D7; `scripts/rust_test_ledger.py`); the full surface diff; `docs/benchmarks-rust-v-cyrius.md` (35 rows); the README; `docs/guides/migration-2.0.md`, led by D5; the CHANGELOG's Breaking section; doc examples compiled and run; VERSION 2.0.0 | full corpus green on 3 targets; class G green on the dev box | — |

**Order and parallelism.**
- M0 → M1 → M2 → M3 → M4 → M5 is the CPU track. It runs while mabda does MB1–MB5.
- M6 waits for MB1 + MB2, M7 for MB3, M8 for MB4, M9 for MB5.
- `em_render` followed in 2.2.0 (D7, applied at M5's close: bijli 2.0 had not shipped; 2.1.0 was the plan until
  2026-12-26).
- If kiran needs pixels early, M6 can start on MB1 + MB2 alone, ahead of M4–M5.

---

## 8. The mabda render tier (MB1–MB5)

This is done in mabda's repository, by mabda's process: its own gates, its own CHANGELOG, and HW verification on the dev box. soorat is its first full consumer, and soorat's M0 probe P6 is mabda's acceptance check. **All of it is wgpu-tier first.** Native-backend parity is mabda's choice per item, and `@public` API stays identical across backends where mabda can promise it.

| MB | Adds to the `gpu_*` public tier | Launcher slots (`deps/wgpu_main.c`) | Unblocks |
|---|---|---|---|
| **MB1** | A pipeline descriptor: vertex layouts (2D, 3D, skinned, line), topology (TriangleList, LineList), culling, front face, blend state, explicit bind-group layouts (uniform, storage, texture, sampler), several bind groups. Draw-time calls: set vertex and index buffer (u16 and u32), `draw_indexed`, bind group with dynamic offsets, viewport, scissor | SetVertexBuffer, SetIndexBuffer, DrawIndexed, SetBindGroup (offsets), SetViewport (**float arguments: a C shim**, per fncall-abi), SetScissorRect, plus device-side layout creation | M6 |
| **MB2** | Depth32Float targets and depth state (compare function, write, bias); depth-texture binding with a depth sample type; **comparison samplers** (LessEqual) on the `gpu_*` tier; render-pass depth load/clear | — (descriptor contents only) | M6, M7 |
| **MB3** | `Rgba16Float` (and `Rgba8UnormSrgb` without collapsing to UNORM) render targets; MSAA plus resolve; several colour targets; rendering into a cube face or mip level; mip generation on wgpu; texture-to-texture copy; render-target readback | CopyTextureToTexture | M7, M8 |
| **MB4** | compute on the `gpu_*` tier for wgpu: today `_backend_wgpu_compute_dispatch` returns `GPU_ERR_OTHER`. Storage plus uniform bind groups | — (existing compute slots) | M8 |
| **MB5** | surface creation from a Wayland `wl_display`/`wl_surface` pair; BGRA swapchain formats; present modes (AutoVsync, AutoNoVsync) | InstanceCreateSurface (a chained `WGPUSurfaceSourceWaylandSurface` descriptor), SurfaceGetCapabilities | M9 |

Land MB1–MB5's launcher slots as **one** `wgpu_main.c` change if the scope is known up front, so every mabda consumer rebuilds once (§2.1). That change should also carry the command-buffer release from L17.

Probe P6 (port-parity §1.5) confirmed the table above by running it, and adds:
- **MB4 is missing, not partial.** `compute_pipeline_new` builds storage-only layouts and cannot make soorat's particle pipeline.
- MB1 needs **explicit entry-point names** (bloom's `fs_threshold`/`fs_blur_h`/`fs_blur_v`, postprocess's `fs_no_bloom`) and an **optional fragment stage** (shadow is depth-only).
- MB1 needs an **error channel**, because a validation error currently aborts the process.
- Public calls should take constants with public names.

P8 found that the render loop leaks (L17).

All of this is filed in mabda: `docs/development/issues/2026-11-15-render-tier-for-geometry-consumers.md` and `2026-11-15-wgpu-render-loop-leaks-command-buffers-and-pass-records.md`.

---

## 9. Rust → Cyrius mapping (soorat specifics)

### 9.1 Math functions

Every std f32 method in `src/` outside tests, as of 1.1.0. *(The Parity column is M0's plan. Since Part 0, every output these feed is class A against the correct value.)*

| Rust (calls) | Cyrius | Parity |
|---|---|---|
| `abs` (118), `clamp` (26) | f32 bit operations; ganita's f32 `clamp` propagates NaN like Rust | A |
| `sqrt` (15) | f32 tier (correctly rounded through f64), or f64 under D4(b) | B / E |
| `sin` (19), `cos` (16), `sin_cos` (4) | f64 `f64_sin`/`f64_cos` (identical bits on every target; need `lib/math.cyr`) under D4(b); ganita's f32 tier otherwise | E / C |
| `acos` (2, slerp) | correctly rounded f64 `acos` (`src/crmath.cyr`, kimiya's; ganita's is up to 2 ulp off: L1) | E |
| `powf` (3), `exp` (2), `ln` (1), `log10` (1) | ganita `pow`; `_f64_exp_polyfill`/`_f64_ln_polyfill` for cross-target identity; `log10` is a correctly rounded stand-in (kimiya's `crlog`, L1) | C / E |
| `round` (8) | `sr_round` (half away from zero) | A |
| `powi` (3), `rem_euclid` (2), `ceil` (1) | `mathx` transcriptions of Rust's semantics | A / B |

### 9.2 Types and idioms

- **Vectors and matrices:** `SrV3`/`SrV4` and `SrM4` (column-major, 64 B), always passed and returned by pointer.
- **Colours:** `SrRgba` (16 B), returned through an out-pointer.
- **Vertex streams:** byte buffers with a stride constant per layout. Written with `store32` of f32 bits; never a `vec` of words.
- **Handles:** mabda handles for every GPU object; soorat objects hold them and free them in `_drop`.

### 9.3 Names

- Types use `Sr`, functions `sr_`, error codes `SR_ERR_*`, constants `SR_*`.
- **Never `soorat_`**: goonj owns those names (§2.5).
- Rust method `Foo::bar` becomes `SrFoo_bar` (as pravash's `PvShallowWater_*`).

### 9.4 Memory

The global heap is a bump allocator with no free. `alloc_reset` invalidates everything.
- **Per frame:** sprite and line batches, viz meshes and staging data go in a frame arena reset by the caller once per frame. P8 proves RSS stays flat over 10⁵ frames.
- **Long-lived:** objects (pipelines, textures, meshes) use `freelist` plus explicit `_drop`.
- **Upload staging:** reused across frames, not reallocated.

---

## 10. Upstream requests and the conversion ledger

Each row is filed in the named project with soorat's numbers. Each has a stand-in where one is allowed (§0.1) and an `UPSTREAM(Ln)` note at its use.

| L | Project | Request | Stand-in |
|---|---|---|---|
| L1 | ganita | correctly rounded f64 tier (the open request; soorat joins as a consumer). **soorat's P3 numbers added 2026-11-15** to `ganita/docs/development/issues/archived/2026-11-09-correctly-rounded-exp-sin-cos-hypot.md`, with a request for f32 `acos`/`asin` and a correctly rounded `log10`. **f64 `acos`/`sin` numbers added 2026-11-15 (M3 part b):** ganita's `acos` is up to 2 ulp from glibc's on 21.8 % of a dense grid, and slerp's cancelling weights expose it **✅ Resolved in ganita 1.3.0**, an opt-in correctly rounded tier (`ganita_f64_*_cr`, `ganita_f32_cos_cr`), which cyrius 6.7.24 carries | none since 2.1.0: ganita's own functions; the vendored `crmath` and its script are gone |
| L2–L6 | mabda | MB1–MB5 (§8), **filed 2026-11-15** as `mabda/docs/development/issues/archived/2026-11-15-render-tier-for-geometry-consumers.md`. It includes P6's additions: explicit entry points, an optional fragment stage, an error channel, public constant names, and MB4 as missing. **✅ Shipped in mabda 4.3.0 (MB1) and 4.3.1 (MB2–MB5), 2026-11-16**, every milestone HW-verified; soorat's probes P6/MB1, P6/MB2-5 (`scripts/probes/gpu/src/p6_mb1.cyr`, `p6_mb25.cyr`) and P8 pass against the 4.3.1 bundle | **none allowed** (D3, §0.1); none needed now |
| L17 | mabda | the render loop's leaks (P8): command buffers never released, plus 432 B per pass begin and 224 B per textured draw from the bump heap; about 1.6 KB a frame. **Filed 2026-11-15** as `mabda/docs/development/issues/archived/2026-11-15-wgpu-render-loop-leaks-command-buffers-and-pass-records.md`. **✅ Resolved in mabda 4.3.0:** P8 ran 100,000 frames with RSS flat and 0 B/frame | none (a launcher change, landed with L2–L6's) |
| L7 | mabda | a WGSL front end (or another render-capable shader path) for the native backends. On mabda's roadmap for v5.0 (native rendering beyond the vertex-less RGBA8 subset) | none; after 2.0 (§13) |
| L8 | cyrius | `fn f(): f32` returns; `const` of f32; an f16 helper pair. **Filed 2026-11-15:** `cyrius/docs/development/issues/archived/2026-11-15-f32-returns-consts-and-f16.md` **✅ Resolved in cyrius 6.7.23** (`f16_to` and `f16_from`, f32 returns). soorat calls the f16 pair since 2.1.0 | f32 results returned as i64 bits and `var` constants stay (`src/mathx.cyr`): changing them changes public signatures, so it waits for a major version |
| L9 | selah | a public raw-RGBA encoder: PNG, JPEG, BMP. **Filed 2026-11-15:** `selah/docs/development/issues/archived/2026-11-15-public-raw-rgba-encoders.md`; soorat's encode-speed data point appended 2026-12-03 (the row filter is 4.81 ms of a 9.20 ms 256 × 256 PNG) **✅ Resolved in selah 1.1.0:** `selah_encode_rgba` | selah's encoders vendored from 1.1.0 (`src/selah_enc.cyr`): calling the public one would make every `gpu` consumer declare selah, so it waits for a major version |
| L10 | agnodrm | connector, mode and render-node queries (mabda's `backend_native_kms.cyr` has the ioctls internally). **Filed 2026-11-15:** `agnodrm/docs/development/issues/archive/2026-11-15-connector-mode-and-render-node-queries.md` **✅ Resolved in agnodrm 1.9.0:** `drm_list_render_nodes` and the connector, mode and encoder queries | none since 2.1.0: `sr_list_render_nodes` and `sr_list_connectors` (ADR 0002 #85) |
| L11 | hisab consumers | prakash, ushma, pravash and impetus move to hisab 3.5.x (goonj's pin). *P4: tidy-up only.* 3.5.0 serves all five; prakash, pravash and impetus are test-scoped; ushma calls only `calc_lerp` and `calc_integral_simpson`. **Filed 2026-11-15** (ushma, the only production 3.4.1 pin): `ushma/docs/development/issues/archived/2026-11-15-hisab-pin-3-5.md` **✅ Resolved in ushma 2.1.0**, which pins hisab 3.6.0, as goonj 2.4.0 does | none needed |
| L12 | mabda | toolchain pin 6.7.5 → 6.7.18 (*P5: tidy-up*, 0 warnings on 6.7.18), plus making `[deps.chitra]` and `[deps.samvada]` optional: as production dependencies they reach every consumer's compile. **Filed 2026-11-15:** `mabda/docs/development/issues/archived/2026-11-15-cyrius-pin-and-production-only-deps.md`. **✅ Resolved in mabda 4.3.0:** pinned to 6.7.18, chitra and samvada optional (features `png`, `jpeg`, `logind`) | P5's result |
| L18 | **hisab or ranga** | **name clash.** Both define `srgb_to_linear`, `linear_to_srgb`, `premultiply_alpha` and `unpremultiply_alpha`. The last two differ in arity, which is a compile **error**; the first two silently take hisab's, and ranga's `srgba_to_lin_rgba(128).r` becomes `0xa` instead of `0x3e5d0a8b` (P11). One side must prefix or privatize. **Filed 2026-11-15:** primary in hisab, `hisab/docs/development/issues/archived/2026-11-15-color-names-collide-with-ranga.md` (rename hisab's four colour functions; nothing outside hisab calls them). Companion in ranga, `ranga/docs/development/issues/archived/2026-11-15-color-names-collide-with-hisab.md` (correct `spectral.cyr`'s rename-around guidance; add a co-compile test) **✅ Resolved in hisab 3.6.0** (its four take a `hisab_` prefix) and ranga 2.5.0. `tests/bridges.tcyr` compiles both with goonj, ushma and selah | none needed since 2.1.0: `ranga` and `screenshot` share a compile with `acoustics` and `thermo` |
| L19 | agnodrm or sigil | name clash: `result_print_err`, `is_syscall_err`, `wrap_syscall`, plus the agreeing `Errno`/`SysErrorKind` enums (P11). **Filed 2026-11-15** in agnodrm (prefix its helpers; sigil is the stdlib): `agnodrm/docs/development/issues/2026-11-15-syscall-result-helpers-collide-with-sigil.md` **agnodrm 1.9.0** has prefixed names; the old ones stay until its 2.0.0, and a program holding both libraries defines `AGNODRM_PREFIXED_ONLY` | agnodrm behind `drm` only; soorat calls none of the three |
| L20 | goonj or pravash | name clash: `logging_init` (P11). **Filed 2026-11-15** in both (each prefixes its own init): `goonj/docs/development/issues/2026-11-15-logging-init-collides-with-pravash.md`, `pravash/docs/development/issues/2026-11-15-logging-init-collides-with-goonj.md` **goonj 2.4.0 and pravash 2.1.0** have prefixed names (`goonj_logging_init`, `pv_logging_init`); each keeps the old alias until a major version, so `acoustics` with `fluids` still warns | none; warning only, last definition wins |
| L21 | prakash | allocation-free (out-pointer) forms of `color_temperature_to_rgb` and `wavelength_to_rgb` (and `rgb_clamp`, `rgb_to_u8`): each returns a fresh 24-byte `Rgb` from the bump heap (M1 part b2: `alloc_used` grows 24 B per `from_temperature`). **Filed 2026-11-15:** `prakash/docs/development/issues/archived/2026-11-15-allocation-free-rgb-results.md` **✅ Resolved in prakash 2.16.0:** `color_temperature_to_rgb_into` and `wavelength_to_rgb_into` | none since 2.1.0: `src/color_optics.cyr` calls the `_into` forms |
| L22 | ganita | an fmod (Rust's `%`), f32 as well as f64: pravash's open request, which soorat joins (`AnimationClip::sample`'s `rem_euclid`). **Noted 2026-11-15** on `ganita/docs/development/issues/archived/2026-11-11-no-fmod.md` **✅ Resolved in ganita 1.3.0:** `ganita_f64_fmod`, `ganita_f32_fmod`; and the stdlib's `lib/math.cyr` has `f32_fmod` | none since 2.1.0: `src/animation.cyr` calls the stdlib's `f32_fmod` |
| L23 | bayan | glTF documents where bayan's verdict differs from serde_json's (M3 part c): an integer above i64::MAX and duplicate keys in members serde skips, raw control bytes and non-UTF-8 strings bayan reads, and the nesting cap of 128. **Noted 2026-11-15** on `bayan/docs/development/issues/archived/2026-11-09-json-integer-above-i64-max-refuses-the-document.md`, `bayan/docs/development/issues/archived/2026-11-09-json-duplicate-key-has-no-opt-in-for-ignored-members.md` and `bayan/docs/development/issues/archived/2026-11-11-json-strings-accept-raw-control-bytes-and-invalid-utf8.md`; the cap **filed 2026-11-15** as `bayan/docs/development/issues/archived/2026-11-15-json-nesting-cap-of-128-refuses-what-serde-skips.md` **✅ Resolved in bayan 1.11.2**, which cyrius 6.7.24 carries at 1.11.7 | none: the 18 rows replay since 2.1.0 |
| L24 | mabda | the profiler's gaps against Rust mabda 1.0's `FrameProfiler`, which soorat 1.2.0 re-exports (M4 part d): no pass timings (`record_pass`, `pass_times`, `total_pass_time_ms`, cleared by `begin_frame`), `end_frame` without `begin_frame` timing from clock zero where 1.0 gives 0 ms, `best_frame_ms` 0 where 1.0 gives `f64::MAX` on an empty history, and no history or export accessors. Four of soorat's eight profiler tests need the first two. **Filed 2026-11-15** as `mabda/docs/development/issues/archived/2026-11-15-profiler-lacks-pass-timings-and-end-without-begin.md`. **✅ Resolved in mabda 4.3.0:** every item, with soorat's four tests ported into mabda's `tests/tcyr/core.tcyr` | none needed |
| L25 | pravash | `dist/pravash.cyr` puts ~81 KB of static data into every including compile: an 8 KB trace buffer written only while tracing, the 14.5 KB `{:?}` escape table only `src/ai.cyr` reads, and its correctly rounded tables. soorat's fluids replay sits 3.2 KB under the compiler's 128 KiB advisory (M5 part d). Allocating the buffer on first use and moving `ai.cyr` to a profile frees ~22.5 KB. **Filed 2026-11-15** as `pravash/docs/development/issues/archived/2026-11-15-static-data-in-every-including-compile.md` **✅ Closed in pravash 2.1.0** | none: the fluids replay stays a harness of its own |
| L26 | prakash | `color_temperature_to_rgb`'s green exponent above 6,600 K is −0.07551484937, not Tanner Helland's published −0.0755148492 (Part 0c, ADR 0002 #36). It makes green 3–10·10⁻¹⁰ too small, which changes 5 of soorat's correct `from_temperature` rows by 1 ulp: the recorded 13,600, 19,600 and 34,700 K, and 2 emitted near-ties. Rust prakash 1.2.0 has the same literal. **Filed 2026-11-19:** `prakash/docs/development/issues/archived/2026-11-19-temperature-fit-green-exponent-is-not-tanner-hellands.md` **✅ Resolved in prakash 2.16.0** | none: the 5 rows replay since 2.1.0 |
| L27 | prakash | correctly rounded f64 results from `color_temperature_to_rgb` and `wavelength_to_rgb` (Part 0c, ADR 0002 #36). Measured: up to 9 ulp for temperature (353 where the blue fit cancels near 1,905 K) and 2 for wavelength. soorat narrows to f32, so it is wrong only within that error of an f32 midpoint: 2 emitted rows. **Filed 2026-11-19:** `prakash/docs/development/issues/archived/2026-11-19-temperature-and-wavelength-rgb-are-not-correctly-rounded.md` **✅ Resolved in prakash 2.16.0**, both results correctly rounded | none: the 2 rows replay since 2.1.0 |
| L28 | mabda | the wgpu route can't read the device's limits: the function table has `wgpuAdapterGetLimits` (slot 37) but not `wgpuDeviceGetLimits`. `Texture::from_rgba*` checks against the device's `max_texture_dimension_2d`, so soorat uses 8192 (`MABDA_MAX_TEXTURE_DIM_2D`), right only because mabda's launcher requests WebGPU's default limits (M6 part a, port-parity §7.2). **Filed 2026-12-03:** `mabda/docs/development/issues/archived/2026-12-03-device-limits-query.md` **✅ Resolved in mabda 4.5.2**, with a launcher slot | none since 2.1.0: `src/texture.cyr` reads the device's limit (at most 8192, as the size check always was) |
| L29 | cyrius | a `[features]` entry that names an optional dependency of its own name (`ranga = ["ranga", …]`) never activates it: `_dep_feature_expand` reads the name inside the feature as the feature again, a cycle, and skips it silently (M6 part a, port-parity §7.3). **Filed 2026-12-03:** `cyrius/docs/development/issues/archived/2026-12-03-feature-naming-its-own-optional-dep-never-activates-it.md` **✅ Resolved in cyrius 6.7.20** | none: the dependency's implicit feature serves |
| L30 | mabda | single-channel colour formats: `MABDA_TEXFMT_*` has no R8Unorm or R16Float, so a texture, render target or pipeline target can't be one. soorat 1.2.0's `SsaoPipeline` renders its occlusion into one (its docs name R8Unorm or R16Float; its smoke test uses R8Unorm) (M8 part b, port-parity §9.2). **Filed 2026-12-03:** `mabda/docs/development/issues/archived/2026-12-03-single-channel-render-target-formats.md` **✅ Resolved in mabda 4.5.2:** `MABDA_TEXFMT_R8`, `MABDA_TEXFMT_R16F` | none since 2.1.0: `tests/gpu_post.cyr` renders both |
| L31 | mabda | public accessors for a texture's or render target's size and format: the @public API returns opaque handles and reads nothing back (only the `@internal` `_wgpu_tex_width` and its siblings do). soorat 1.2.0's `capture_render_target` reads the target's width and height (M8 part d, port-parity §9.4). **Filed 2026-12-03:** `mabda/docs/development/issues/archived/2026-12-03-texture-size-and-format-accessors.md` **✅ Resolved in mabda 4.5.2:** `gpu_texture_width`, `gpu_texture_height` and the format | none since 2.1.0: `sr_capture_render_target` keeps its size arguments and refuses one that isn't the target's |
| L32 | selah | a bundle without the HTTP client: `dist/selah.cyr` includes `sandhi` (with `tls` and `sigil`) for its daimon and hoosh clients, 113,376 B of the bundle's 163,264 B of static data over soorat's leaves. No soorat compile can include it under the 128 KiB advisory: the gpu,ranga compile holds 224,704 B with it, 116,872 B with the bundle less `http.cyr`, `capture.cyr`'s daimon client, `daimon.cyr` and `sandhi`. None of soorat's six selah-typed functions reaches HTTP (M8 part e, P33, port-parity §1.29). **Filed 2026-12-03:** `selah/docs/development/issues/archived/2026-12-03-a-bundle-without-the-http-client.md`. **Shipped in selah 1.0.2** (tag `1.0.2`, `5609740`): `dist/selah-core.cyr`, `[lib.core]`, which `[deps.selah]` takes (P35, port-parity §1.30) | none: the `screenshot` profile takes the core bundle |
| L33 | sigil | six byte buffers declared as top-level bare arrays, i64 slots: `_p1305_state[10752]` (168 bytes × 64 lanes) and five AES-NI and SHA-NI buffers reserve 89,600 B of static data for 11,200 used, in every compile that includes `lib/sigil.cyr` (every sandhi consumer, through `tls`). Declaring them `u8[N]` frees 78,400 B; alone it doesn't bring selah's bundle under the advisory (P33, port-parity §1.29). **Filed 2026-12-03:** `sigil/docs/development/issues/archive/2026-12-03-byte-buffers-declared-as-i64-slots.md` **✅ Resolved in sigil 3.14.0** | none: since selah 1.0.2's core bundle (L32), no soorat compile includes sigil |
| L34 | cyrius | a stdlib spawn that feeds the child's stdin (`exec_feed`), covering AGNOS: selah carries its own (`src/spawn.cyr`, selah's L3) for the clipboard, which calls `O_CLOEXEC`, `sys_dup2` and `sys_execve`, and `syscalls_x86_64_agnos.cyr` defines none of them. `cyrius distlib` reports the three undefined on x86_64-agnos for `dist/soorat-screenshot.cyr` (M8 part e, port-parity §9.5). **Appended 2026-12-03** to selah's issue: `cyrius/docs/development/issues/archived/2026-11-14-process-has-no-spawn-that-feeds-stdin.md` **✅ Resolved in cyrius 6.7.22:** `exec_feed` | none: AGNOS is not among soorat's three targets yet. selah 1.1.0 calls `exec_feed`, so since 2.1.0 the advisory names one, `O_CLOEXEC` |
| L35 | sankoch | deflate throughput: `zlib_compress` runs at about 16 ns a byte at any level, and pays about 110 µs a call to reset its LZ77 tables. soorat's `screenshot/encode_png_256` twin takes 9.20 ms against Rust's 461.65 µs, and 4.32 ms of it is `zlib_compress` on the 263,168 filtered bytes (M8's close, port-parity §9.6). **Appended 2026-12-03** to selah's issue: `sankoch/docs/development/issues/archived/2026-11-14-every-compress-call-pays-110-us-to-reset-the-lz77-tables.md` **✅ Resolved in sankoch 2.9.0** (2.10.2 is what soorat compiles): soorat 2.1.0 takes 6.6 ms for the same bench where 2.0.1 takes 18.3 beside it (the least of 6 and 7 alternating runs, a busy machine) | none: the bench is measured, not gated; the other 4.81 ms is selah's row filter (L9's data point) |
| L36 | mabda | its MB5 e2e program's Wayland client (libwayland through libc's `dlopen`, the xdg-shell tables, an xdg_toplevel, the event pump) shipped as a test and example support bundle beside the core. soorat's M9 end-to-end surface test and its ported `examples/basic.rs` need a window, and D5 keeps a client out of soorat (ADR 0003 #7's M9 decision). **Filed 2026-12-03:** `mabda/docs/development/issues/archived/2026-12-03-wayland-test-client-as-a-support-bundle.md`. **Shipped in mabda 4.5.1** (tag `4.5.1`, `90f4ad3`): `dist/mabda-wlclient.cyr` (`[lib.wlclient]`), `wlc_*` with window records; 20 / 20 under Hyprland | none: M9 part d takes the bundle |
| L37 | agnodrm | its DRM queries allocate from the stdlib's bump heap and never free (the paths, the stat and version structs, the name, date and description, the get-cap struct): 376 B a card a round of list, open, version, PRIME and close on the dev box (probe P36, port-parity §1.31). **Filed 2026-12-03:** `agnodrm/docs/development/issues/archive/2026-12-03-queries-allocate-from-the-bump-heap-and-never-free.md` **✅ Resolved in agnodrm 1.9.0** | none since 2.1.0: `src/drm.cyr` hands agnodrm the freelist and frees each record |
| L38 | agnodrm | its core bundle compiles for Linux and AGNOS only: `O_CLOEXEC`, `sys_getdents64` and `sys_fstat` are undefined for x86_64-windows, and `--features drm` prepends the bundle to every compile, so a consumer that declares agnodrm can't build for PE (M9 part b, port-parity §10.2). The request is AGNOS's not-supported branches for every target but Linux. **Filed 2026-12-03:** `agnodrm/docs/development/issues/archive/2026-12-03-core-bundle-does-not-compile-off-linux.md` **✅ Resolved in agnodrm 1.9.0** | none since 2.1.0: the bundle compiles for every target |
| L39 | mabda | MB5's Wayland surface belongs to the context: a second `gpu_surface_create_wayland` on a context is refused, so there is one window per GpuContext where Rust 1.2.0 shares a context across windows; and `gpu_surface_release` releases only a configured surface, so a surface whose capabilities or configuration is refused stays on the context (M9 part c, port-parity §10.3). The request is a surface handle of its own, any number per context, released configured or not. **Filed 2026-12-03:** `mabda/docs/development/issues/archived/2026-12-03-a-wayland-surface-per-window.md`. **Shipped in mabda 4.5.1** (tag `4.5.1`, `90f4ad3`): `gpu_surface_wayland_new`, `gpu_surface_capabilities_of`, `gpu_surface_configure_of`; `src/surface.cyr` takes them (port-parity §10.4) | none: any number of windows per context, the surface released on every failure |
| L40 | mabda | MB5's surface configuration: no accessor for the capabilities' alpha modes and no alpha-mode choice (wgpu's Auto is configured, where Rust takes the first listed mode; they agree when the surface offers Opaque), and no mabda id for some formats surfaces list (`RGB10A2Unorm`), so they can't be configured (M9 part c, port-parity §10.3). **Filed 2026-12-03:** `mabda/docs/development/issues/archived/2026-12-03-surface-alpha-modes-and-unnamed-formats.md`. **Shipped in mabda 4.5.1** (tag `4.5.1`, `90f4ad3`): `GPU_ALPHA_*`, the alpha-mode accessors, `gpu_surface_configure_of`'s alpha mode, `MABDA_TEXFMT_RGB10A2`; `src/surface.cyr` configures the first listed alpha mode (port-parity §10.4) | none: the first listed alpha mode, as Rust's; a format mabda still has no id for (RGBA16Unorm) is skipped, ADR 0002 #86 |
| L41 | mabda | the wgpu path's builders, descriptors and records come from the stdlib's bump heap and are never freed: the WGPUBufferDescriptor (48 B a `gpu_buffer_create`), the bind group builder (656 B), the layout builder (776 B), the pipeline descriptor (4,112 B), the pass descriptor (576 B), the texture record (80 B a texture, render target or view, kept by its release) and a second open pass's record (48 B) (the 2.0.1 audit's M2 and M3, `docs/audit/2026-12-04-2.0.1-audit.md`). The request is each freed when it is done with, or a `gpu_*_free` per builder. **Filed 2026-12-04:** `mabda/docs/development/issues/archived/2026-12-04-builders-and-records-never-freed.md` **✅ Resolved in mabda 4.5.2:** a `gpu_*_free` per builder and descriptor, the records taken from pools | none since 2.1.0: soorat gives every builder and descriptor back (`src/texture.cyr`'s `_sr_layout_create`, `_sr_group_create`, `_sr_render_pipeline_create`) |
| L42 | mabda | how long a pass takes on the card: `gpu_timestamps_*` makes, resolves and reads a query set, and the launcher asks for the feature (the development machine's Radeon has it), but the public pass descriptor (`gpu_pass_desc_*`) can't name the two queries that a pass writes at its beginning and its end, and passes are begun and submitted by `gpu_render_pass_begin_desc` and `_end` alone (2.4.0). The request is `gpu_pass_desc_timestamps(pd, ts, pair)`, and a resolve that takes the context. **Filed 2026-12-30:** `mabda/docs/development/issues/2026-12-30-timestamps-in-a-pass.md` | none: soorat's timings are wall-clock times around a read that waits |
| L13 | cyrius | `memcpy`/`memset` word copies (the open byte-loop issue). **soorat's P7 numbers added 2026-11-15** to the open `cyrius/docs/development/issues/archived/2026-11-02-memcpy-memset-byte-loops-dominate-frame-copies.md` **✅ Resolved in cyrius 6.7.19** | none needed |
| L14 | cyrius | `cyrius port` doc clobbering (the open issue). **Reproduced on soorat and repaired, 2026-11-15**; noted on the issue, with the release-workflow consequence | M0 step 2's repairs (`state.md`) |
| L15 | new project | a shared Wayland window and input library, extracted from the four `win_*` copies | none needed by 2.0 (D5) |
| L16 | bijli | M7's visualization surfaces (in progress). D7 applied at M5's close: `em_render` was to follow in 2.1.0. **bijli 2.0.0 ships them. Closed in 2.2.0**: `src/em_render.cyr` on bijli 2.1.0 | D7 |

---

## 11. Performance expectations

These come from the sibling records. They are not gated; each row is measured.

| Kind of work | Sibling evidence | Expected Cyrius time / Rust time for soorat |
|---|---|---|
| Tiny call-bound functions (`from_hex`, `lerp`, `luminance`, `to_array`) | bijli 13–114×; tanmatra up to 43× | **10–50×** (no general inlining; `#inline` limits) |
| Loops over buffers (batch to vertices, quad generation, wire shapes, terrain, sphere) | pravash median 4.4×; ranga median 7.9× | **4–10×**. D4(b)'s f64 paths add little |
| Joint matrices, shadow matrices | impetus whole steps 2.6–17× | **5–15×** |
| PNG encode (`encode_png_256`) | selah PNG decode 17× (1080p: 47.5 ms against 1.30 ms) | **15–50×** |
| GPU calls (pipeline build, submit) | mabda `render_pipeline_build` 0.64×; GPU-call benches 0.24–1.33× | **≈ 1×** |
| A frame | dominated by GPU time for any real scene | **near parity**. CPU-side batching for 10³ sprites stays well under 1 ms if P7 holds |

Where the gap matters (sprite batching at scale), the remedies are the sibling ones:
- caller buffers instead of per-call allocation (pravash SPH 0.76×);
- SSE2 `asm` kernels (ranga `blend_row` 0.5×);
- `memcpy` word copies (L13).

---

## 12. Risks

| Risk | Effect | Mitigation |
|---|---|---|
| MB1–MB5 are larger than they look (pipeline descriptors, the launcher, two native backends that the `@public` API promises to match) | the GPU track waits | CPU track first; MB scope fixed at M0 with mabda; wgpu tier first, native parity per item |
| wgpu on AMD is deprecated; strict mode or the v5.1 retirement would cut soorat off | soorat cannot render on AMD | D3 keeps strict off; §13 plans the native path; mabda's own gate waits for soorat |
| Result-ABI pitfalls (8-byte payloads, 16- and 32-byte structs, `callptr`) | crashes in otherwise correct code | out-pointers by convention (§9.2); fuzz harnesses on every entry that takes external data |
| Bump allocator: per-frame allocation leaks | unbounded RSS in a render loop | frame arena (§9.4); P8 soak test gated |
| The f32 operator rule (`x * 2.0` reads 0) | silent wrong values | `test --bounds` zero-warning gate; class-A rows on every f32 function |
| ~~The 24 MB preprocess cap~~ (retired by P11: the full bundle is ≈ 17.6 MB, 70 % of the cap; DCE takes the binary from 9.7 MB to 2.6 MB) | — | — |
| **Dependency name clashes** (P11): the flat namespace makes two dependencies' same-named functions collide, as a compile error when arities differ and as a silently wrong result when they agree | `full` doesn't compile; ranga's sRGB is silently wrong | L18–L20 requests; P11's `names.py` scan rerun at every dependency bump |
| Class G needs the dev box's GPU | GPU parity isn't checked in CI | CPU classes in CI on 3 targets; class G per milestone locally, as mabda's HW gates are |
| bijli M7 slips | no `em` in 2.0 | D7 |
| Consumers (kiran, salai, joshua) aren't local and still Rust | API decisions made blind | migration guide by M10; review D5 with the kiran maintainer before M6 |

---

## 13. After 2.0.0

- **Native backends.** Once mabda has a render-capable shader path (L7), soorat's nine shaders move to it, and soorat leaves the deprecated wgpu-on-AMD route. This satisfies soorat's part of mabda's v5.1 retirement gate.
- **The feature backlog from 1.1.0:**
  - GGX-prefiltered environment mips;
  - cascade selection in `pbr.wgsl`;
  - node-centred heatmaps;
  - an SSAO normals pass.
  These are new behaviour, checked against reference tests only (as pravash D5).
- **Downstream unblocks.** tanmatra's and kimiya's soorat integration modules, and a Cyrius jantu, can bind soorat 2.0.
- **`rust-old/` leaves** after 2.0.0, as pravash did. The corpus and records stay frozen, and `validate.py` recomputes every f64-reference row without Rust. Class G's reference renders stay as files.

---

## 14. Tracking

| Milestone | Status | Golden rows | Rust tests ported | Benches | Notes |
|---|---|---|---|---|---|
| D1–D9 | ✅ decided 2026-11-15 | — | — | — | |
| M0 Prepare and initialize | ✅ done 2026-11-15 | 1,473 (all pending until M1); 12 class-G scenes | 0 of 471 | Rust column recorded | steps 0–8; next M1 |
| M1 Foundation | ✅ done 2026-11-15 (parts a–d, b2) | 13,793 passing: math 1,436 (1,149 accepted E); color 3,397; color_optics 1,704 (own harness, `optics`); json 177; lights 1,066 and tables 5,215 (31 accepted cr); lod 770; layout 19; constants 9 of 18. Pending: 9 constants (their modules) and 3 `json` bayan rows (ADR 0002 #19) | 67 of 471 (M1: all 67) | 6 of 35 twinned (`color/*`, `vertex/bytemuck_cast_100`) + 16 extras (`math/*`, `tables/*`, `json/*`, `color_optics/*`) | a: error, log, math. b: mathx, layout, color. c: lights, lod. d: tables (f16, sRGB). b2: `optics` (prakash, `[lib.optics]`) and serde (bayan, `[lib.serde]`), both opt-in. `material` moved to M6; crmath to M5 |
| M2 2D | ✅ done 2026-11-15 (parts a, b) | `sprite` 638, `text` 479, `debug` 151, `debug_collider` 60 (own harness, `physics-debug`), `json` + 117: all passing (2 accepted cr); 1 bayan `json` row pending | M2: all 69 (sprite.rs 15, pipeline.rs's 16 batch tests, text.rs 10, ui.rs 6, debug_draw.rs 15, integration 7) | all 16 twinned (`sprite/*`, `pipeline/batch_to_vertices_*`, `debug_draw/*`, `vertex/quad_generation_100`): 4–11× Rust | a: sprite, batch (ADR 0002 #20). b: text, ui (#21), debug geometry, the impetus collider as the `physics-debug` profile (#22) |
| M3 Geometry and animation | ✅ done 2026-11-15 (parts a–c) | `primitives` 28, `viz` 599, `terrain` 10, `animation` 1,777, `gltf` 292: all passing (556 accepted E, 1 cr; 25 `gltf` rows named under ADR 0002 #14) Since Part 0e (#62): `gltf` 888 rows from the glTF 2.0 specification; the port's verdicts and reading the specification's (a matrix joint decomposed exactly), every row passing but bayan's 12 | M3: all 63 (primitives.rs 12, viz.rs 14, terrain.rs 11, animation.rs 21, gltf_loader.rs 5) | all 8 twinned: `terrain/*`, `primitives/sphere_32x16` 4.3–8.1×; `animation/*` 11.1–15.0× + 2 extras (`gltf/*`) | a: primitives, viz, terrain (ADR 0002 #23); `create_terrain_mesh` to M6. b: animation (#24), `src/crmath.cyr` (L1), the f32 fmod (L22). c: the glTF loader as the `gltf` profile (#25, #14; bayan L23); `Model` and `load_model` to M6 |
| M4 Lighting math and infrastructure | ✅ done 2026-11-15 (parts a–c) | `shadow` 6,972 (1,539 accepted E), `env` 197, `pbr_material` 69, `pbr_optics` 114 (own harness, `optics`; 49 accepted R), `render_graph` 435: all passing; constants `MAX_CASCADES`, `DEFAULT_SHADOW_MAP_SIZE` | 43 of 43 (shadow.rs 23, environment.rs 2, pbr_material.rs 8, render_graph.rs 10) | all 4 `shadow/*` twinned: 5.1–5.9×; splits 16.8× (ganita `pow`); extras `env/face_mip_chain_128_srgb` 1.40 ms, `pbr/brdf_lut_32x32_256` 66.0 ms, `render_graph/order_forward_with_effects` 327 ns | a: shadow math (ADR 0002 #26); the shadow maps and pass are M7. b: environment CPU, the material and the LUT (#27; the LUT adopted from prakash 2.15.2, class R); `create_brdf_lut_texture` to M6. c: the render graph, soorat's own (#28). The profiler and capabilities (mabda's types) moved to M6 with mabda; mabda's profiler gaps are L24 |
| M5 Science visualization | ✅ done 2026-11-15 (parts a–d); `em` in 2.2.0 (D7) | `acoustic` 81, `acoustic_render` 752 (own harness, `acoustics`; 564 accepted E), `thermo` 12, `thermo_render` 236 (own harness, `thermo`; 189 accepted E), `fluid` 8, `fluid_render` 143 (own harness, `fluids`; 117 accepted E): all passing | 74 of 74 (acoustic_render.rs 35, thermo_render.rs 24, fluid_render.rs 15); em_render.rs's 37 in 2.2.0 (D7) | extras `acoustic/ray_paths_64x8` 80.5 µs, `acoustic/portal` 320 ns, `acoustic/coupled_decay_100` 31.2 µs, `acoustic/pressure_slice_32x32` 182 µs, `acoustic/mode_pattern_32x32` 159 µs, `acoustic/balloon_32x64` 1.76 ms, `thermo/grid_32x32` 168 µs, `thermo/flux_32x32` 204 µs, `thermo/network_32` 15.0 µs, `thermo/profile_100` 9.5 µs, `fluid/particles_quads_1000` 303 µs, `fluid/particles_billboards_1000` 278 µs, `fluid/shallow_water_64x64` 476 µs | a: the acoustic types, heat map and the three line renderers on goonj 2.3.2 (ADR 0002 #29); b: the three acoustic meshes (the balloon's lookup in f32); c: the thermal renderers on ushma 2.0.0 (#30); d: the fluid renderers on pravash 2.0.1 (#31). `em` follows in 2.1.0 (D7: bijli 2.0 unshipped). The gate ran on three targets (port-parity §6.9) |
| MB1–MB5 (mabda) | ✅ done 2026-11-16 in mabda (4.3.0: MB1; 4.3.1: MB2–MB5) | soorat's probes P6/MB1, P6/MB2-5 and P8 pass against the 4.3.1 bundle | — | — | in mabda; HW-verified there. mabda's next releases (4.4.0 compilers + NVIDIA, 4.5.0 textures + language) are its own |
| M6 GPU core | ✅ done 2026-12-03 (parts a, b and the rest) | `mesh` 142 (emitted: set_model's normal matrix); `env` + 4 (a NaN's sign); class G: 9 GPU programs, 265 assertions on the Radeon (analytic scenes bit for bit, lit scenes in derived f16 ranges) | all 60 portable (compute.rs 9, texture.rs 5, material.rs 1, pipeline.rs 2, debug_draw.rs 1, mesh_pipeline.rs 15, gpu_smoke.rs 3, error.rs 5, vertex.rs 2, instancing.rs 4, profiler.rs 8, capabilities.rs 4, integration 1); 5 n/a (four `size_of` tests, gpu.rs's re-export) | `texture/cache_lookup_1000`, `mesh/set_model_1000` (extras, not yet recorded: a quiet run is owed) | step 1: mabda 4.5.0 pinned, optional behind `gpu` (ADR 0002 #63); step 2: probe P12 (port-parity §1.25); step 3: class G's reference decided (ADR 0003 #7). Part a: `[lib.gpu]` with `src/compute.cyr` (#64) and `src/texture.cyr` (#65; chitra in `gpu`, probe P31; L28), the GPU harness `scripts/gpu_test.sh`, and `from_pixel_buffer` in the `[lib.ranga]` profile (#66; probe P32; L29) (port-parity §7.1–§7.3); `CubemapTexture` is mabda's own. Part a done, and `material` (#67, port-parity §7.4); part a reworked onto mabda's @public API (port-parity §7.5). Part b: the sprite pipeline, its shader in `shaders/` (`[embed]`), class G's first analytic scenes (#68, #69; port-parity §7.6); the line pipeline and the depth buffer (#70, §7.7); the mesh pipeline's CPU half, set_model exact (#71, §7.8); Mesh and MeshPipeline on the device (#72, §7.9; `create_shadow_bind_group` to M7); class G's lit scenes, the ranges derived by `scripts/oracle/gen_lit.py` (§7.10; ADR 0003 #7's interpolation decision). Part b complete. M6's rest: errors, mabda's own types, capabilities, terrain, and the combined profiles `[lib.gpu-optics]` and `[lib.gpu-gltf]` with the BRDF LUT and the model (#73–#75, §7.11; the maintainer's decision). Closed on three targets: a NaN's sign fixed in `face_mip_chain` (#48, §7.12). Next M7 |
| M7 Shadows, IBL, PBR | ✅ done 2026-12-03 (parts a–c) | class G: the shadow pass's depths against WebGPU's biased depth; the shadowed receiver and the IBL sphere (two cases) in ranges from `gen_lit.py`; 12 GPU programs, 404 assertions on the Radeon | all 4 (environment.rs 2, gpu_smoke.rs 2: `pbr_mesh_with_shadow_and_ibl_renders`, `skinned_pbr_shader_compiles_for_backend`) | — (no Rust bench at M7) | Class G decided (ADR 0003 #7's M7 extension: shadow lookups and depth under the one stated assumption; skinning is the shader and its compile test). Bites: a, shadow's GPU half; b, environment's GPU half and IBL; c, the shadowed and IBL scenes, Rust's smoke tests, the skinned shader. Part a done: `src/shadow.cyr`, `shaders/shadow.wgsl` (#76, port-parity §8.1). Part b done: `src/environment.cyr` (#77, §8.2); environment.rs's 2 tests ported; M7's surface 39/39. Part c done: the scenes (port-parity §8.3; ADR 0003 #7: texture filtering read as interpolation; a metallic-0 IBL case), Rust's smoke tests, `shaders/pbr_skinned.wgsl` (#78). Closed on three targets (§8.4). Next M8 |
| M8 Post, particles, screenshots | ✅ done 2026-12-03 (parts a–e) | `post` 76 rows (BloomUniforms' texel size the exact 1/width rounded once; SsaoUniforms' counts); the `MAX_PARTICLES` row replays; class G: the post chain in uniform regions, SSAO's flat unoccluded plane, six particles over five steps (`gen_post.py`); screenshots: PNG and BMP decoded back exactly (`check_screenshots.py`), JPEG the encoder's own output; 16 GPU programs, 539 assertions on the Radeon | all 35 (hdr.rs 6, postprocess.rs 6, ssao.rs 4, gpu_particles.rs 5, screenshot.rs 10, gpu_smoke.rs 4) | `screenshot/encode_png_256`: 9.02 ms against Rust's 461.65 µs (the row filter 4.81 ms, selah's, L9's data point; sankoch's deflate 4.32 ms, L35); the owed extras recorded | Decided (the maintainer): the post chain's class G by uniform regions, SSAO's flat unoccluded plane, screenshots' PNG/BMP decoded back exactly and JPEG as the vendored encoder's own output (ADR 0003 #7); the selah-typed screenshot functions in a `[lib.screenshot]` profile after probe P33. Bites: a, hdr and postprocess; b, ssao; c, gpu_particles; d, the screenshot core; e, the `screenshot` profile. Part a done: `src/post_uniforms.cyr` (core), `src/hdr.cyr`, `src/postprocess.cyr`, golden module `post`, `gen_post.py` (#79, port-parity §9.1). Part b done: `src/ssao.cyr`, L30 filed (#80, §9.2). Part c done: `src/particle_params.cyr` (core), `src/gpu_particles.cyr` (#81, §9.3); gpu_smoke's 9 tests all ported. Part d done: `src/screenshot.cyr`, `src/selah_enc.cyr` (vendored, P34), `check_screenshots.py`, L31 filed (#82, §9.4). Part e done: probe P33 (§1.29) found selah 1.0.1's bundle over the static-data advisory, L32 (selah) and L33 (sigil) filed; selah 1.0.2's core bundle (P35, §1.30); `src/screenshot_selah.cyr`, the `screenshot` feature and `[lib.screenshot]`, Rust's 3 tests, L34 appended (#83, §9.5). Closed on three targets; `screenshot/encode_png_256` twinned, L35 appended (§9.6). Next M9 |
| M9 Integration | ✅ done 2026-12-03 (parts a–d) | | | | Decided (the maintainer; ADR 0003 #7's M9 decisions): sRGB stores within 0.6 of the exact byte (Direct3D 11.3's FLOAT → SRGB bound), which decides the presented frame, `examples/basic.rs`'s grid (not the corpus `sprite_grid` scene, which also needs decode and blend bounds: corrected at part d, decided and checked in 2.2.0); the e2e test's and the example's Wayland window from mabda's client as a support bundle (L36 filed), the surface glue checked against fake backend slots meanwhile; drm only in a `[lib.drm]` profile over agnodrm 1.8.1, after a binary-cost probe. Bites: a, WindowConfig; b, drm; c, the surface glue; d, the e2e frame and the example (after L36). Part a done: `src/window_config.cyr` (core), its serde in `src/json.cyr`, the `window` golden module and 25 `json` rows (#84, port-parity §10.1); window.rs's 8 tests and `window_config_integration` ported. Part b done: `src/drm.cyr`, the `drm` feature and `[lib.drm]` over agnodrm 1.8.1's core bundle (probe P36); L37 (heap) and L38 (off Linux) filed, Linux-only meanwhile (#85, §10.2); drm.rs's 6 tests ported. Part c done: `src/surface.cyr` in the GPU profiles, SrWindow on mabda's Wayland surfaces, checked against fake backend slots; L39 (a surface per context) and L40 (alpha modes, unnamed formats) filed (#86, §10.3); every M9 item ported. Part d built: `basic.rs`'s grid checked offscreen (every pixel, gen_grid.py) and presented through SrWindow (tests/gpu_window.cyr), `examples/basic.cyr` (#87, §10.5); the corpus `sprite_grid` stays pending (decode and blend bounds undecided); from Hyprland the window test 27 / 27 and the example ran until closed |
| M10 Release 2.0.0 | ✅ done 2026-12-04 (ready to tag) | | | | ADR 0002 #7 and #8 built; docs, migration guide, CHANGELOG `[2.0.0]` (log in `docs/development/port-log.md`), VERSION 2.0.0; every test file identical on three targets (port-parity §11) |
