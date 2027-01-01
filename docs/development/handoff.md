# Agent hand-over — soorat

For the next agent picking this repository up. Read this first, then `CLAUDE.md` (the rules) and
[ADR 0003](../adr/0003-correctness-is-the-oracle.md) (the oracle). The [port plan](soorat-port-plan.md) is still the
milestone map (§7 milestones, §8 mabda's render tier, §10 the upstream ledger, §14 tracking). Its §5 is ADR 0003's
since Part 0f, and it marks its other superseded passages (D1, D4) inline: wherever it makes Rust's output the
expectation, ADR 0003 overrides it. Keep this file current when you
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

- **Now (2026-12-04):** 2.0.0 is released (tag `2.0.0`; CI green on `9cc4e7c`). **2.0.1** is the first P(-1) audit
  of the port and its repairs: [the audit](../audit/2026-12-04-2.0.1-audit.md) (H1–H4, M1–M8, L1–L10, each fixed
  with a regression test), CHANGELOG `[2.0.1]`, ADR 0002 #88 and notes on #7, #15, #25, #62, #69, #70 and #81,
  ledger L41 (mabda, filed).
- **2.1.0 (2026-12-26):** cyrius 6.7.24 and the dependencies that answered soorat's requests (CHANGELOG `[2.1.0]`, the
  plan's §10). Every golden row replays, none pending; the `drm` surface is complete; the only stand-ins left are L8 and
  L9, which need a major version. Open work is [the roadmap](roadmap.md). The milestone record below is the port's
  history, in the words of its day: a version, a count or a "waits on" there is of that date.
- **2.1.1 (2026-12-29):** the glTF loader read 8- and 16-bit indices 4 bytes at a time, past the end of their block
  (CHANGELOG `[2.1.1]`). tests/gltf.tcyr's guard-page allocator `G` is the pattern for finding such a read.
- **2.1.2 (2026-12-30):** kiran's six issues (CHANGELOG `[2.1.2]`, ADR 0002 #90), archived in `issues/archived/`. New
  files: `src/gltf_scene.cyr` (`sr_load_gltf_model`), `src/model_pipeline.cyr` and `shaders/model.wgsl`,
  `scripts/oracle/gen_model.py` with `tests/model_cases.cyr`, `tests/shadow_scene.cyr` (the shadow model two GPU
  programs share), and the tests of each. The maintainer asked for the new functions in a patch release. Patterns worth
  keeping: `nm_loop` in tests/animation.tcyr and `refusals` in tests/gltf_scene.tcyr refuse each allocation in turn; a
  scene that only emits light is exact, so placing, bones and cut-outs are checked bit for bit. The `UPSTREAM(L49)` to
  `(L55)` stand-ins in kiran can go when it moves its pin (L54 too: a model material has numbers of its own).
- **2.2.0 (2026-12-30):** CHANGELOG `[2.2.0]`; ADR 0002 #7, #12, #91 and #92; ADR 0003 #7's last decision. New files:
  `src/em.cyr` and `src/em_render.cyr` (with tests/parity_em.tcyr, em_render.tcyr, em.bcyr), `scripts/oracle/gen_sprites.py`
  with `tests/sprite_grid_cases.cyr`, `tests/*.fcyr` with `fuzz_lib.cyr`, `scripts/test_all.sh`, `zero_warnings.sh`, and
  `.github/actions/`. The exact signs of a rational and two square roots moved from the acoustic renderer to the end of
  `src/crsum.cyr` (`_sr_rt_*`). Patterns worth keeping: tests/parity_em.tcyr replays its rows a second time with the fast
  paths' bounds at 2^-20, which sends them down the exact paths; a constant written as bits was wrong three times (an
  exponent of 0x27… for 0x37…), so compare such a one with its comment by machine. kiran's `UPSTREAM(L54)` and `(L56)`
  can go when it moves its pin.
- **2.3.0 (2026-12-30):** CHANGELOG `[2.3.0]`; ADR 0002 #93–#98. New files: `src/hair.cyr`, `src/normal_pipeline.cyr`,
  `src/prefilter.cyr`, `shaders/hair.wgsl` and `prefilter.wgsl`, `scripts/oracle/gen_hair.py` and `gen_prefilter.py` with
  their `tests/*_cases.cyr`, `tests/gpu_hair.cyr`, `hair.tcyr`, `prefilter.tcyr`, `tests/cascade_scene.cyr` (shared by
  three GPU programs) and `scripts/float_operands.py`. Patterns worth keeping: **a new shader's test is tried on the
  shader broken on purpose**, in copies of the tree, several at a time; two tests had been passing whatever they measured,
  one through `_sr_abs64(x) / y`, and the search for that found two such lines in the library. To see where a bench spends
  its time, build it with `CYRIUS_SYMS=file` and give `perf record`'s addresses their names from that file. The cascades'
  maps are in the pipelines' own group 0 because the shadow group's layout is public. kiran can drop its own write into
  a mesh's buffer (`card.cyr`) for `SrMesh_update` when it moves its pin.
- **2.4.0 (2026-12-30):** CHANGELOG `[2.4.0]`; ADR 0002 #99–#102; the roadmap sorted by release. New files:
  `src/shadow_tiles.cyr`, `src/draw_order.cyr`, `src/prepass.cyr`, `shaders/clear_depth.wgsl`, `tests/atlas_scene.cyr`
  (a room whose shadows plane geometry predicts, shared by three GPU programs), `tests/shadow_tiles.tcyr`,
  `draw_order.tcyr`, `draw_order.bcyr`. What a pipeline takes shadows from is one record, `SrShadowSources`
  (`_sr_src_*` in `src/mesh_pipeline.cyr`), and one function for each pipeline makes its group 0 from it. Patterns worth
  keeping: a model of the *scene* (does a line from here to the lamp go through a board?) finds what a model of the
  shader's steps can't, the walls that shaded themselves among them; "enough of both" beside a comparison finds the one
  that compares nothing with nothing; and an f64 fast path needs rows that f64 alone gets *wrong*, which a search in C
  finds in a minute, since rows near a midpoint may still come out right. A slope from `dpdx` of a place in the world is
  noise far out or close up (an independent review found that). And a shader's time goes in steps, by how many registers
  it takes: `RADV_DEBUG=shaderstats MESA_SHADER_CACHE_DISABLE=true` prints them ("Subgroups per SIMD"); one `length` more
  in `slant` cost a fifth of a frame, also where it never ran.
- **2.4.1 (2026-12-31):** CHANGELOG `[2.4.1]`. `src/gltf_check.cyr` keeps what it finds out: `_sr_gc_all` and
  `_sr_gc_max` for an accessor, `_sr_gc_bends` for a mesh, and `_sr_gc_num`, which gives a list a number, so that "was
  this list there before?" is one look into a table (combinations of joints and weights, pairs of roots, names). A new
  loop there over something that a file can name again belongs behind one of them. Patterns worth keeping: `_sr_gc_steps`
  counts the work, and `t_steps` in tests/gltf.tcyr holds it against the bytes that a file grows by, which needs no
  clock; and an old check against a new one, as two programs that say the reason for each of 220,000 random small files
  that share accessors, meshes and skins, shows a changed verdict in minutes.
- **2.4.2 (2026-12-31):** CHANGELOG `[2.4.2]`, ADR 0002 #62 and #90. What a glTF file may ask for is limited by its size:
  `_sr_gl_spend`, `_sr_gl_take`, `_sr_gl_bmul` and `_sr_gl_badd` in `src/gltf.cyr`. **A new loop over something that a
  file can name again, every block made of a file and every big number goes through one of them**; a loop over the JSON
  itself needn't. `_sr_gs_check` and `_sr_gc_made_int` write into bayan's tree (a node is a tag and a value), so look at
  them when bayan changes. Patterns worth keeping: make a file of one megabyte for each loop, not only for the cases an
  issue names, and measure cycles for each unit counted, which shows what is counted too low; measure the limit on models
  packed without their pictures; and try ordinary files of a kind that nobody has given you. Chains of 128 turned nodes
  and plain levels below a root that turns z up into y up would both have been refused by the first form of this limit,
  since nearly every node of theirs took the exact path: the repair was to need it less and make it cheaper, not to
  allow more. What a small file asks for is counted by hand in tests/gltf.tcyr, number by number, so a count that is
  forgotten fails there. An independent review found six more faults after all tests passed.
- **2.4.3 (2026-12-31):** CHANGELOG `[2.4.3]`, ADR 0002 #90. `_sr_gm_nodes` in `src/gltf_scene.cyr`. What `SrGltfModel`
  gets new goes at its end, so that its users need nothing but a build; they take its size from `sizeof`. A new list
  there needs its tokens in `validate.py`'s `gl_model_ref` and `_gl_model_tokens` and in tests/parity.tcyr, and its
  words in tests/gltf.tcyr's hand counts. Adding an offset to a typed pointer (`n + offsetof(…)`) counts in records, not
  bytes: take the address as an i64.
- **2.5.0 (2026-12-31):** CHANGELOG `[2.5.0]`, ADR 0002 #103. `SrTexture_from_ktx2` in `src/texture.cyr`, the third part of
  a BC5 normal in `turned` (`shaders/model.wgsl`) by `SrModelMaterialUniforms._normal_parts`. New files:
  `tests/paper_card.cyr`, a mabda context that draws nothing but counts and refuses, with which CI goes through a
  constructor that needs a card; `tests/ktx2_files.cyr`, `ktx2.tcyr`, `ktx2.fcyr`, `gpu_ktx2.cyr`, `tests/data/ktx2/`; and
  `tests/model_scene.cyr`, what two GPU programs share. Patterns worth keeping: a test that refuses something on a card of
  paper has to have that card *able* to do it, or the card refuses in soorat's place (arrays and cubes first had no slot
  there, and the check passed for the wrong reason; floats were the same a second time, so what soorat decides by itself
  is asked of its own function); what soorat allocates and what the paper card allocates come from different allocators,
  so that a refused block is soorat's; one picture at every level, each texel on a pixel of its own, needs no shader of
  the test's, since what a surface emits is its picture; and **`x > off` lets a NaN through where `(x <= off) == false`
  doesn't**, which a shader broken on purpose found, and a reviewer once more elsewhere. mabda's loaders take more than a
  material's picture can be, floats with NaNs among them, which the first review found: take what was asked for and
  refuse the rest. mabda keeps 16 bytes for each file it refuses (`gpu_err_new`). **Owed:** a recorded bench run
  (`bench-history.csv`) with the two new `texture/load_*`: the machine was 2 to 3 times slower than at the last one. (Paid
  with 2.6.0's.)
- **2.6.0 (2027-01-01):** CHANGELOG `[2.6.0]`, ADR 0002 #104–#109. New: `src/sky.cyr`, `jitter.cyr` (core), `taa.cyr`,
  `gtao.cyr`, `decal.cyr`, `layers.cyr`, `ground.cyr`, `clouds.cyr` with their shaders; `scripts/oracle/gen_taa.py`; nine
  GPU programs, `tests/sky_scene.cyr` and `walk_scene.cyr` shared by some. `tests/gpu_show.cyr` draws a land with all of it
  into `build/show/`, and its `sh_frame` is the order of a frame in code. `tests/gpu_times.cyr` prints rows for the bench
  record (`gpu/…`): put its log behind the one of `cyrius bench` and record both as one run.
  Patterns worth keeping: a shader that needs another's functions goes behind it in one module (`_sr_module_of_two`), so
  nothing is copied; a mark for "takes decals" needed no buffer, only an order; two things that mabda lacks were there
  under other names, arrays with smaller copies as the faces of a cube, and a part of a texture written as a small
  texture copied. The card cuts f32 to f16 when it stores, and does not round: a mean over many frames gets darker by
  it, unless the shader rounds by a threshold that changes. A mean over time has to be held against the truth *while
  things move*, in the trail behind them too. 16 textures of 16 are used in the model, the ground and the decal shader.
  Five reviewers, in two rounds, found some 45 faults after every test had passed (six of them opened by the repairs of
  the first round), and most of them in the same few places that the tests had not been: **look at a picture that keeps anything after 40 frames, with jitter and wind, and not only after one; a
  kilometre from the world's middle; at 161 × 121 pixels; after a resize and after a frame that was dropped; and with the
  camera straight along an axis; and a shadow that comes twice, not only once.** And when two functions read the same kind of file, have the fuzzer hold one verdict
  against the other: it found a check that both the author and the reviewer had missed.
- **Rust 1.2.0** (tag `1.2.0`) is frozen in `rust-old/` as the functionality reference.
- **The Cyrius port (2.0.0) has M0–M8 ported: the CPU track, the GPU core, shadows with image-based lighting, and
  post-processing, particles and screenshots. Part 0 is complete** (2026-12-03). M9 is complete too. The
  maintainer's last commit is `b004d85` ("m9 ptb"). Uncommitted: part c (`src/surface.cyr`, tests/surface.tcyr,
  `_sr_info`, the five GPU profiles' module lists, the docs) and the L39 and L40 issue files in mabda.
  - **Every golden row expects the correct value** (ADR 0003): 28,551 rows in 32 modules (`mesh` joined at M6, `post` at M8, `window` at M9), all class A, compared bit
    for bit. 26,975 sit on the inputs the deleted Rust generator chose, and 1,496 were emitted for edges and
    near-ties (1,274 at Part 0's close, `mesh`'s 142 and four NaN-sign rows at M6, `post`'s 76 at M8, `window`'s 55
    and 25 `WindowConfig` documents at M9). Each header names its reference: `validate.py`, or `gen_layout.py` for `layout`. No side table is left.
  - **The port passes every row but 25 pending:** 18 `_bayan_` rows (`json` 6, ADR 0002 #19, #84; `gltf` 12, L23) and 7
    `_prakash` rows (L26, L27) wait on their dependencies under their own names (`MAX_PARTICLES` replays since M8).
  - Rust 1.2.0's defects are ADR 0002 #32–#62; port-parity §6.10–§6.26 give each module's numbers. Probe P2 found
    Rust's f32 matrix math correctly rounded on only 37–78 % of its outputs.
  - The Rust-test ledger counts 502 tests: 430 ported, 32 n/a, 40 deferred and none pending. This is functionality,
    and it stays.
  - Surface: 768 of 912 public items ported (every M1–M9 item), 119 n/a, 25 deferred. Benches: all 35 Rust benches
    twinned, plus the extras. The Rust column is recorded data; no Rust runs.
- **`em_render`** waited for bijli (D7) and came in 2.2.0: nothing is `deferred` in either ledger.
- **mabda: 4.4.0 and 4.5.0 have shipped** (tag 4.5.0 is `506c2cf`; mabda's main is at `d90d61b` "handoff
  clearout"). On 2026-11-18 soorat's GPU probes passed against 4.5.0 (the logs are in
  `scripts/probes/gpu/build/logs/`):
  - P6/MB1 builds the pipelines, checks the error cases and draws;
  - P6/MB2-5 passes 8 of 8 with soorat's shaders;
  - P7 uploads, and reads back with `bytes_match=1`;
  - P8 runs 100,000 frames at a flat 109.9 MB RSS and 0 B a frame.
- **M6 is complete (2026-12-03):** the sprite, line and mesh pipelines draw through mabda's public API, and their
  pixels are checked on the Radeon (class G: nine GPU programs, 265 assertions). The three-target check passed after
  a NaN's sign was fixed in `face_mip_chain` (ADR 0002 #48, port-parity §7.12). See "M6, the GPU core (done)" and
  "Then M7" below.
- **M7 is complete (2026-12-03):** shadows (`src/shadow.cyr`) and image-based lighting (`src/environment.cyr`), with
  class G's shadowed and IBL scenes derived by `gen_lit.py`, Rust's two smoke tests, and the skinned shader compiled;
  twelve GPU programs, 404 assertions; closed on three targets (port-parity §8.4). See "Then M8" below.
- **Each bite is committed by the maintainer** (`git log`; the CHANGELOG and port-parity §6–§8 say what each changed).
  **Uncommitted in this tree: M6's rest and close, and all of M7.**

## Part 0: correctness becomes the oracle (complete 2026-12-03)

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
    - `acoustic_render` and `animation` had their own; both use the correct one, and the old functions are gone (2.2.0).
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
    always a k/4 (Niven's cosines or the pentagon pair, Conway and Jones), named exactly by `_sr_circ_drat`, so a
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
  - **0e, the non-numeric modules** (below): done, and the port's glTF verdicts; its glTF readers follow, then 0f.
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
    `scripts/oracle/gen_gltf.py` writes 298 fixtures (58 valid, 240 invalid, each breaking one MUST); 888 rows, 126
    loading. Rust right on 163 of its 292 rows. The specification: https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html;
    its schemas: KhronosGroup/glTF, `specification/2.0/schema`.
  - **The port's verdicts: done 2026-12-02** (port-parity §6.23): `src/gltf_check.cyr` makes `GlModel`'s checks in its
    order, JSON numbers exact on their decimal text (each FLOAT node paired with its token); the container per §4.4;
    `data:` URL buffers decoded; the readers refuse data from an external file and a joint below a non-joint below a
    joint. Every refusal fires first on some fixture, and the port's mutation sweep leaves only verdict-equivalent
    mutants. tests/gltf.tcyr checks the specification's verdicts; the benches moved to `spec_ok.glb` and
    `spec_float_stress.glb` (`gltf/load_spec_*`). 839 of the then 862 rows passed.
  - **The port's readers: done 2026-12-02** (port-parity §6.24): implicit flat normals, each component exact and
    rounded once (six exact products distilled, f64 within a bound, else crsum's exact sign of c² − m²·|n|² at each
    midpoint); COLOR_0; normalized integers c/k rounded once (f64 c/k narrowed, exact for every 8- and 16-bit c); a
    JSON number as its binary64, then f32, an integer too; a clip's duration over every channel with a node; an
    image's `data:` URL decoded. The model's `data:` URL parsing now follows RFC 2397 and RFC 3986/3987 strictly (three
    fixes, each with a fixture). 871 of the then 884 rows passed.
  - **The exact decomposition: done 2026-12-02** (port-parity §6.25): a matrix joint's scale and quaternion, each
    output exact and rounded once. f64 with bounds first; then crsum's f32-product accumulator for the scales and
    for comparing two entries, and exact signs in Q(√A0, √A1, √A2) on big numbers for the trace and the quaternion
    (recursive conjugates; each rounding bisected between the f32 bounds the fast interval proves).
    `spec_matrix_exact.glb` holds the ties and near ties. tests/gltf.tcyr widens the fast path's bounds to send every
    decision exact and requires the same bits. **All 876 rows pass but bayan's 12**; `tests/gltf_pending.txt` and
    its harness hook are deleted. **0e is complete.**
- **0f. Close Part 0: done 2026-12-03** (port-parity §6.26). **Part 0 is complete.**
  - `constants` re-derived: `validate.py`'s `constants_table` evaluates each public constant's declaration exactly
    (an integer as declared, an f32 field's decimal literal rounded once). `check_constants` finds each declaration
    in `rust-old/src` and fails on a public constant without a row (the two wgpu `FORMAT`s are M6's). Rust right on
    all 18. tests/parity.tcyr now dispatches `MAX_SPRITES_PER_BATCH` and `UvRect::FULL` (ported at M2, never
    replayed), so only `MAX_PARTICLES` (M8) is pending.
  - Every header names its reference: `validate.py`, or `gen_layout.py` for `layout` (CI checks both). None names
    cargo or a libm. `validate.py`'s last side-table code is removed.
  - Rewritten: `validate.py`'s docstring, `scripts/oracle/README.md` (status, rules, every module row, the format's
    one class, the `validate.py` and `gen_tables.py` sections) and plan §5 (class A for the corpus; B, C, E, R and
    B-img retired; G at M6). The plan's, state's and port-parity's generator-era passages carry their supersession
    inline; the CHANGELOG has the entry.
  - **The leftovers removed (2026-12-03, port-parity §6.27):** `validate.py`'s 12 dead items (the rest of what
    looked unused feeds the probes in `scripts/probes/math/`) and `rederive_module`'s `keep`; tests/parity_core.cyr
    keeps class A alone (1,240 → 696 lines), refuses another class and fails a module whose side table reappears,
    and the replay files lose their four stub class hooks.

## M6, the GPU core (done 2026-12-03)

1. **Pin mabda: done 2026-12-03.** 4.5.0 is the newest tag (its one later commit changes docs and a comment).
   `[deps.mabda]` is **optional behind the `gpu` feature** (the maintainer's decision, ADR 0002 #63): the GPU half is
   the `[lib.gpu]` profile, each GPU source includes `lib/mmap.cyr`, `lib/dynlib.cyr`, `lib/sakshi.cyr` and then
   `lib/mabda.cyr` (mabda's README order), and its tests go in their own files; the CPU core and its tests never see
   mabda. `cyrius deps --features …,gpu` vendors `lib/mabda.cyr` and `lib/hashmap.cyr`. soorat calls nothing of mabda
   yet; for the code to come, S2 forbids declaring, assigning or taking `&` of any of mabda's 2,126 `const` names
   (a local of the same name is fine), and S3's `bool` predicates still read as 0 or 1.
2. **P12: done 2026-12-03** (port-parity §1.25; `scripts/probes/bundle/run.sh p12`). 0 warnings; test binary
   1,021,152 B; production 999,640 B, 602,328 B with DCE; mabda's static data 1,608 B (2,208 B with its leaves).
   The name scan over mabda, `src/`, the profiles' dependencies and 21 leaves finds no clash of mabda's. Static data
   per test compile: 47–48 KB for the core files, 129,120 B for `parity_fluids` (1,952 B of headroom): that is why
   mabda can't be a plain dependency.
3. **Class G's reference: decided 2026-12-03** (ADR 0003 #7): analytic scenes (flat fills, pixel-aligned coverage,
   8-bit blends) bit for bit; lit scenes at sample pixels against the shading formula evaluated exactly, within a
   tolerance derived from WGSL's floating-point accuracy rules (recorded with each test, never measured, never
   Rust's). The uploads take the Part 0 reference, class A. `scenes.json` and `derive_camera.py` stay as the scene
   definitions.
4. **Port M6** (plan §3.1, §7), each part in `[lib.gpu]` with its own test files:
   - `texture.rs`, `render_target.rs`, `compute.rs`, then `material.rs`.
     - **Part a, first bite: done 2026-12-03** (port-parity §7.1): `[lib.gpu]` with `src/compute.cyr` (which includes
       mabda), Rust's storage-buffer helpers (ADR 0002 #64: the filled one takes the queue), the re-exports and their
       `size_of` tests recorded as mabda's own (one namespace), tests/compute.tcyr (9 of 11 Rust tests).
     - **Part a, second bite: done 2026-12-03** (port-parity §7.2, ADR 0002 #65): `src/texture.cyr` (Texture,
       TextureCache, `sr_create_default_sampler`, `sr_copy_texture_to_texture`), chitra in the `gpu` feature (probe
       P31; the maintainer's decision), L28 filed in mabda (no device-limits query), and **the GPU harness,
       `scripts/gpu_test.sh`**: `tests/gpu_<name>.cyr` programs built like mabda's consumers and run on the device,
       logging to `build/logs/gpu-*.log` first. It needs mabda's checkout beside this one with its static
       wgpu-native; CI can't run it, so it is the maintainer's dev-box gate.
     - **Part a, third bite: done 2026-12-03** (port-parity §7.3, ADR 0002 #66): `Texture::from_pixel_buffer` in
       the `[lib.ranga]` profile (`gpu` plus `src/texture_ranga.cyr`; probe P32), its tests their own files
       (ranga can't share a compile with hisab, L18). The feature is ranga's implicit one: the gate resolves
       `--features …,gpu,ranga`, since an explicit `ranga = ["ranga", …]` never activates the dependency
       (L29, filed in cyrius). `CubemapTexture` is mabda's own. **Part a is complete.**
     - **Still to do from part a:** record `texture/cache_lookup_1000` in a quiet full bench run.
     - **`material.rs`: done 2026-12-03** (port-parity §7.4, ADR 0002 #67): `src/material.cyr` in `[lib.gpu]` and
       `[lib.ranga]`, tests/material.tcyr and tests/gpu_material.cyr.
     - **Part a reworked onto mabda's @public API: done 2026-12-03** (port-parity §7.5, the maintainer's call): every
       GPU function takes the GpuContext; nothing in `src/` calls mabda's `@internal` wgpu layer. **Keep it that way**:
       the render tier part b needs (`gpu_shader_module_create`, `gpu_pipeline_desc_*`, `gpu_render_pipeline_create_desc`,
       `gpu_render_pass_*`, `gpu_render_target_*`) is public, and scripts/probes/gpu/src/p6_mb1.cyr shows each of
       soorat's pipelines built through it, with a sprite drawn and read back.
     - **Part b, first bite: the sprite pipeline, done 2026-12-03** (port-parity §7.6, ADR 0002 #68, #69):
       `src/sprite_pipeline.cyr` in both GPU profiles; Rust's `sprite.wgsl` verbatim in `shaders/`, embedded as
       `SR_WGSL_SPRITE` (`[embed]`; `scripts/gpu_test.sh` writes the same module for cycc); `gen_layout.py`'s
       cross-check reads `shaders/` first. Class G's first analytic scenes are in tests/gpu_sprite.cyr: every pixel
       against `gs_model`, an integer model whose premises (pixel-aligned sprites, channels 0 and 1, alpha 0 or 1,
       nearest sampling at centres) make every byte mandated. Reuse it for the line pipeline's flat lines.
     - **Part b, second bite: the line pipeline and the depth buffer, done 2026-12-03** (port-parity §7.7, ADR 0002
       #70): `src/line_pipeline.cyr` and `src/mesh_pipeline.cyr` (so far `SrDepthBuffer` only), `shaders/line.wgsl`
       (`SR_WGSL_LINE`). tests/gpu_line.cyr's `gl_model`: axis-aligned lines through pixel centres, ends past the edges,
       depths at least ⅛ from the cleared ½.
     - **Part b, third bite (a): the mesh pipeline's CPU half, done 2026-12-03** (port-parity §7.8, ADR 0002 #71):
       `src/mesh_uniforms.cyr` (core) with set_model's normal matrix exact; golden module `mesh` (142 rows).
     - **Part b, third bite (b): Mesh and MeshPipeline, done 2026-12-03** (port-parity §7.9, ADR 0002 #72):
       `shaders/pbr.wgsl` (`SR_WGSL_PBR`); `create_shadow_bind_group` moved to M7; the pipelines share
       `_sr_uniform_buffer` and `_sr_pass_begin`. tests/gpu_mesh.cyr's `gm_model` (black IBL, no lights: colour an
       exact 0) and its hand-built shadow and IBL groups are the pattern for M7's tests.
     - **Part b, third bite (c): class G's lit scenes, done 2026-12-03** (port-parity §7.10): nothing bounds
       interpolation (WebGPU and Vulkan are silent), so the maintainer chose to design around it with one stated
       assumption (ADR 0003 #7). `scripts/oracle/gen_lit.py` derives each lit case's f16 ranges by an exact interval
       evaluation of pbr.wgsl under WGSL's accuracy table and Vulkan's format rules, and writes
       `tests/lit_cases.cyr`; tests/gpu_lit.cyr checks every pixel. Add a lit case by adding it to gen_lit.py's
       CASES; keep its vertex outputs constant, its n·v and h·v below 1, and its normal off the GGX peak. **Part b is
       complete.**
     - **M6's rest: done 2026-12-03** (port-parity §7.11, ADR 0002 #73–#75): `sr_error_from_gpu`; profiler.rs,
       capabilities.rs, vertex.rs's and instancing.rs's tests on mabda's own functions; `SooratCapabilities` as a
       function; `sr_create_terrain_mesh`. Functions needing two features live in **combined profiles** (the
       maintainer's decision): `[lib.gpu-optics]` (`sr_create_brdf_lut_texture`) and `[lib.gpu-gltf]` (`SrModel`,
       `sr_load_model`), each the `gpu` profile plus the feature's modules and a bridge file. Follow that pattern for
       M7–M9's cross-feature functions.
     - **M6's close: done 2026-12-03** (port-parity §7.12): the gate; the GPU harness; 19 files on x86_64, aarch64
       and PE, all 215 per-function lines identical. aarch64 first failed a `face_mip_chain` row: IEEE 754 leaves a
       NaN's sign open and x86 and ARM differ, so the chain's sum of specials is now integer logic with a fixed rule
       (ADR 0002 #48). **A NaN's sign must never come from the hardware where it reaches the output's bytes.**
     - **Still owed:** a quiet full bench run to record `texture/cache_lookup_1000` and `mesh/set_model_1000`
       (previous runs were at load ~3).
     - **Waiting on the sampled half:** Rust's `sprite_grid` scene (scenes.json) isn't analytic (an sRGB atlas,
       translucent tints, a rotated sprite); it needs the tolerance derived from the sRGB conversion and blending
       rules, which the lit scenes derive anyway.
   - `pipeline.rs` (sprites), `debug_draw.rs` (lines) and `mesh_pipeline.rs`;
   - `gpu.rs`'s re-export (ADR 0002 #2, #3), and `profiler.rs` and `capabilities.rs` over mabda's `profiler_*` and
     `gpu_caps_*`;
   - `error.rs`'s three `from_gpu_error_*` tests.
5. **Close each part** with the gate, then the docs (state, plan §14, port-parity, CHANGELOG, ADR rows). Close M6
   with the three-target check. Done.

## M7: shadows, image-based lighting, the PBR and skinned paths (done 2026-12-03)

Plan §3.1 and §7: `shadow.rs`'s GPU half (passes, maps, atlas textures), `environment.rs`'s GPU half (cube maps with the
CPU mip chain, mabda MB3), the PBR and skinned paths. Four Rust tests are pending at M7, and 42 surface items. Start
with `create_shadow_bind_group`, which was moved there from M6 (`surface_parity.py`'s SPLITS). tests/gpu_mesh.cyr's
hand-built shadow and IBL groups are the pattern.

**Class G at M7 is decided** (ADR 0003 #7's M7 extension, 2026-12-03): the 2^-20 assumption covers shadow lookups and
depth; a shadowed scene is checked only where lit or shadowed is decided (shadowed pixels exactly 0 under a black IBL,
lit pixels in gen_lit.py's ranges); an IBL sphere uses uniform HDR cubes and LUT, metallic 1 and roughness 1, so its
colour can't depend on the varying normal. Skinning is `pbr_skinned.wgsl` and its compile test only: Rust 1.2.0 has no
skinned pipeline, and the plan's skinned scene is dropped. Anything else with freely varying attributes: ask.

- **Part a, shadow's GPU half: done 2026-12-03** (port-parity §8.1, ADR 0002 #76): `src/shadow.cyr` in all four GPU
  profiles, `shaders/shadow.wgsl` (`SR_WGSL_SHADOW`); tests/shadow.tcyr and tests/gpu_shadow.cyr (its depth model,
  `gs_model`'s windows, is the pattern for depth checks).
- **Part b, environment's GPU half: done 2026-12-03** (port-parity §8.2, ADR 0002 #77): `src/environment.cyr`;
  tests/environment.tcyr (environment.rs's two type tests) and tests/gpu_environment.cyr. A cube's face and level read
  back through `gpu_texture_view_create(ctx, tex, GPU_VIEW_2D, level, 1, face, 1)` and `gpu_texture_read`. M7's
  surface is all ported.
- **Part c: done 2026-12-03** (port-parity §8.3, ADR 0002 #78), as planned here:
  - the shadowed scene: an occluder over a receiver through `SrShadowPipeline` and the mesh pipeline, one directional
    light; checked pixels at least 2 shadow texels from every shadow edge; shadowed pixels exactly 0 under a black IBL,
    lit ones in ranges from `scripts/oracle/gen_lit.py` (extend it: the shadow factor 9/9 through WGSL's `/`);
  - the IBL sphere: `from_faces_hdr` uniform cubes and a uniform LUT, metallic 1 and roughness 1, so the colour is
    the same at every interior pixel; one derived range;
  - `pbr_mesh_with_shadow_and_ibl_renders` (Rust's: a sphere with shadow and IBL, the centre not black and a corner the
    black clear);
  - `skinned_pbr_shader_compiles_for_backend`: `shaders/pbr_skinned.wgsl` verbatim and embedded, an auto-layout
    pipeline (no group layouts) over `GPU_VERTEX_LAYOUT_SKINNED_3D`.


- **M7's close: done 2026-12-03** (port-parity §8.4). Lessons:
  - **A test scene must decide every pixel it checks.** A receiver drawn into its own shadow map compares its depth
    with itself plus 2^-23 of bias, inside the 2^-20 allowance: undecidable. Draw only occluders into the map.
  - **Keep n·v away from 1:** `pow(0, 5)` is outside WGSL's finite range. The camera position only feeds v, so it can
    sit behind the scene while the projection looks at the front.
  - **A design that zeroes a term blinds the test to its binding.** Add a case where the term shows (the metallic-0
    sphere).
  - **Size out-records by their struct:** `SrMeshData` is 40 bytes, not 32.

## M8: post-processing, particles, screenshots (complete)

Plan §3.1 and §7: `hdr.rs`, `postprocess.rs` and `ssao.rs` (mabda MB3), `gpu_particles.rs` (MB4) and `screenshot.rs`
(MB3, selah: D8). 35 Rust tests and 69 surface items are pending at M8, among them gpu_smoke's four
(`post_processing_composites_bloom_when_bound`, `post_processing_and_debug_pipelines_build_and_run`,
`particle_system_simulates_and_reads_back`, `particle_damping_is_frame_rate_independent`). Each shader is carried
verbatim (`bloom.wgsl`, `postprocess.wgsl`, `ssao.wgsl`, `gpu_particles.wgsl`).

**Decided at M8's start** (the maintainer, 2026-12-03; ADR 0003 #7): the post chain's class G by uniform regions
(`scripts/oracle/gen_post.py`); SSAO by a flat unoccluded plane (exactly 1); PNG and BMP decoded back exactly by an
independent stdlib decoder, JPEG as the vendored selah encoder's own output; the six selah-typed screenshot functions in
a `[lib.screenshot]` profile after a binary-cost probe (P33). Bites: a, hdr and postprocess; b, ssao; c, gpu_particles;
d, the screenshot core; e, the `screenshot` profile.

- **Part a: done 2026-12-03** (port-parity §9.1, ADR 0002 #79): `src/post_uniforms.cyr` (core), `src/hdr.cyr`,
  `src/postprocess.cyr`, the golden module `post`, `gen_post.py` (its decided-pixel rule: each later pass's samples and
  their filter neighbours land on texels the previous pass decided), tests/hdr.tcyr, tests/postprocess.tcyr,
  tests/gpu_post.cyr. **Check a new helper's name is unique** across `src/` (Cyrius keeps the last definition).
- **Part b: done 2026-12-03** (port-parity §9.2, ADR 0002 #80): `src/ssao.cyr`, SsaoUniforms in
  `src/post_uniforms.cyr`, tests/ssao.tcyr, the flat-plane scene and Rust's second post smoke test in
  tests/gpu_post.cyr; L30 (single-channel formats) filed in mabda, the occlusion in Rgba8/Rgba16Float meanwhile.
- **Part c: done 2026-12-03** (port-parity §9.3, ADR 0002 #81): `src/particle_params.cyr` (core),
  `src/gpu_particles.cyr` on mabda's compute tier, tests/gpu_particles.tcyr and tests/gpu_particles.cyr; the
  `MAX_PARTICLES` row replays; gpu_smoke's 9 tests all ported.
- **Part d: done 2026-12-03** (port-parity §9.4, ADR 0002 #82): `src/screenshot.cyr`, `src/selah_enc.cyr` (vendored by
  `scripts/vendor_selah_enc.py`, renamed `_sr_sl_`; probe P34), `scripts/oracle/check_screenshots.py` and the fixtures in
  `tests/golden/screenshot/` (after an encoder change: run tests/screenshot.tcyr, then `check_screenshots.py . --write`),
  tests/screenshot.tcyr, tests/gpu_screenshot.cyr; L31 (texture size accessors) filed in mabda.
- **Part e: done 2026-12-03** (port-parity §9.5, ADR 0002 #83).
  - Probe P33 (§1.29) found selah 1.0.1's bundle over the static-data advisory in any compile. Its HTTP client is
    113 KB of that.
  - Filed: L32 in selah and L33 in sigil. The maintainer had selah fixed by a patch release.
  - selah 1.0.2's `dist/selah-core.cyr` fits: probe P35, §1.30.
  - New: `src/screenshot_selah.cyr`, the `screenshot` feature (`[deps.selah]` 1.0.2's core bundle) and
    `[lib.screenshot]`.
  - Tests: tests/screenshot_selah.tcyr (Rust's 3) and tests/gpu_screenshot_selah.cyr. Like ranga's, they are their own
    files (L18).
  - L34 appended to selah's cyrius spawn issue (x86_64-agnos).
- **Closed 2026-12-03** (port-parity §9.6). On three targets, M8's seven CPU files are identical. All 35 Rust benches
  are twinned: `screenshot/encode_png_256`, 9.02 ms against Rust's 461.65 µs (L9's data point, L35). **M8 is
  complete.**

## M9: integration (done 2026-12-03)

**Decided at M9's start** (the maintainer, 2026-12-03; ADR 0003 #7):
- **sRGB stores:** within 0.6 of the exact byte (Direct3D 11.3's FLOAT → SRGB bound). This decides the presented frame,
  `examples/basic.rs`'s sprite grid (not the corpus `sprite_grid` scene, which also needs decode and blend bounds: pending, corrected at part d).
- **The window:** mabda's MB5 Wayland client, shipped as a support bundle (L36, filed in mabda). Until it ships, the
  surface glue is checked against fake backend slots. No compositor runs in the tty session: a presenting test runs
  by hand from Hyprland.
- **drm:** only in a `[lib.drm]` profile over agnodrm 1.8.1, after a binary-cost probe; checked against sysfs.
- **Bites:** a, WindowConfig; b, drm; c, the surface glue; d, the e2e frame and the example (after L36).

- **Part a: done 2026-12-03** (port-parity §10.1, ADR 0002 #84).
  - New: `src/window_config.cyr` (core) and WindowConfig's serde in `src/json.cyr`.
  - Golden: the `window` module (55 rows) and 25 `json` rows, 2 of them `_bayan_`.
  - Tests: tests/window_config.tcyr holds window.rs's 8 and `window_config_integration`.
- **Part b: done 2026-12-03** (port-parity §10.2, ADR 0002 #85).
  - Probe P36 (§1.31) measured agnodrm 1.8.1's core bundle.
  - New: `src/drm.cyr`, the `drm` feature and `[lib.drm]` (14 bundles).
  - Tests: tests/drm.tcyr, checked against sysfs and the test's own uapi ioctls, on all three targets. Build it for PE
    without `--features drm`.
  - Filed: L37 (agnodrm's queries leak onto the bump heap) and L38 (its bundle doesn't compile off Linux; included on
    Linux only meanwhile).
- **Part c: done 2026-12-03** (port-parity §10.3, ADR 0002 #86).
  - New: `src/surface.cyr` in the five GPU profiles: SrWindow and SrSurfaceConfig, `SrWindow_new_with_gpu(ctx,
    wl_display, wl_surface, width, height, cfg)`, `_resize`, `_current_texture`, `_format`, `_size`, `_drop`, on
    mabda's `gpu_surface_*`. Frames present through `gpu_surface_present(w.gpu, w.surface)`. `_sr_info` in src/log.cyr.
  - Tests: tests/surface.tcyr (70 assertions) installs fakes in mabda's surface slots on a context of its own (the
    target_tier.tcyr pattern; `fk_reset` is the template). Every M9 surface item is ported.
  - Filed in mabda: L39 (the surface lives on the context: one window per context; a surface that fails to configure
    can't be released) and L40 (no alpha-mode accessor or choice; formats without an id, `RGB10A2Unorm`).
- **mabda 4.5.1: done 2026-12-03** (port-parity §10.4). The maintainer had mabda ship L36, L39 and L40 as a patch
  release (tag `4.5.1`, `90f4ad3`; 20 of 20 from Hyprland). `[deps.mabda]` is 4.5.1. `SrWindow` makes a surface of
  its own (`gpu_surface_wayland_new`), configures the first listed alpha mode, and releases the surface on every
  failure; tests/surface.tcyr has 80 assertions. The client bundle is `dist/mabda-wlclient.cyr` in mabda (`wlc_connect`,
  `wlc_window_new`, `wlc_window_surface`, `wlc_window_size`, `wlc_pump`, `wlc_window_destroy`, `wlc_disconnect`).
- **Part d: built 2026-12-03** (port-parity §10.5; ADR 0002 #87; ADR 0003 #7 corrected).
  - Decided: the presented frame is `basic.rs`'s grid. The corpus `sprite_grid` stays pending: it needs bounds for
    sRGB decoding on sampling and for the blend arithmetic, which are the maintainer's to decide. The client bundle
    comes from the pinned tag in `scripts/gpu_test.sh`.
  - `scripts/oracle/gen_grid.py` → `tests/grid_cases.cyr`; `tests/grid_scene.cyr` (the grid with the example's calls,
    and the pixel check); `tests/gpu_grid.cyr` (offscreen, 19); `tests/gpu_window.cyr` (SrWindow on a Wayland window:
    the presented grid read back, a resize, a second window; SKIP without a compositor); `examples/basic.cyr`
    (`sh scripts/gpu_test.sh --example basic`).
  - From Hyprland (the maintainer): the window test 27 of 27, the example ran until closed (port-parity §10.5).
- **M9's close: done 2026-12-03** (port-parity §10.6): the gate; the device suite (18 programs, 559 assertions); M9's
  four CPU test files identical on x86_64, aarch64 and PE.
  - Noticed: 12 older GPU programs print a mabda error with `println(gpu_last_error_message())`, which prints the
    pointer as a number. The new programs print C strings with `print(s, strlen(s))`.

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
- **Expected toolchain notices aren't bugs.** With `[deps.mabda]` ahead of the mabda in the toolchain, every command
  prints "./lib/ shadows version-pinned … mabda". That is intended. `cyrius lib sync --full` puts the toolchain's copy
  into `lib/`; `cyrius deps` with the gate's features brings the pinned one back.

## How to verify (the gate)

```bash
cyrius deps --locked --features optics,physics-debug,acoustics,thermo,fluids,em,gpu,ranga,screenshot,drm
cyrius build
cyrius distlib --check                       # 15 bundles: the core and 14 profiles
scripts/test_all.sh --bounds                 # zero warnings, every file passed (also with no flag, --aarch64, --win)
cyrius fuzz --poison=ab                      # the readers of untrusted input
cyrius fmt --check src/*.cyr tests/*.cyr tests/*.tcyr tests/*.bcyr
cyrius audit                                 # directly, not through a pipe
cyrius vet src/main.cyr
sh scripts/gpu_test.sh                       # on the dev box (M6 on): the GPU programs, logged first
python3 -I -B scripts/oracle/validate.py .
python3 -I -B scripts/oracle/gen_layout.py . --check
python3 -I -B scripts/oracle/gen_tables.py . --check
python3 -I -B scripts/oracle/gen_lit.py . --check       # and the other gen_*.py
python3 -I -B scripts/surface_parity.py . --check
python3 -I -B scripts/rust_test_ledger.py . --check     # --write after a test or milestone change
python3 -I -B scripts/bench_record.py . --check         # regenerate with no flag after recording
python3 -I -B scripts/upstream_ledger.py . --check
python3 -I -B scripts/doc_examples.py . --check
python3 -I -B scripts/vendor_selah_enc.py . --check     # src/selah_enc.cyr is selah's, renamed
```

- **Lint per file:** `cyrius lint f` must report 0 warnings for every `src/*.cyr` and `tests/*` file. Lines may be at
  most 120 columns.
- **Benches:** run `taskset -c 10 cyrius bench` twice, then record the second run with
  `python3 -I -B scripts/bench_record.py . --append LOG --commit <sha>+wip` and regenerate. A Cyrius-only bench needs
  an `EXTRA` entry in `scripts/bench_record.py`.
- **At a milestone's close, run the three targets.**
  `scripts/test_all.sh --aarch64` (qemu) and `--win` (wine, through the kernel's binfmt entry); CI does it on every push.
  Two warnings on Windows are mabda's (Linux system calls behind its AMD backend), and the script leaves those out.

## Gotchas this arc found

- **Static data.**
  - A top-level bare `var g[N]` is N i64 slots, so write `var g: u8[N]`.
  - Each optional feature has its own replay harness: without dead-code elimination no two fit under the 128 KiB
    advisory together. `CYRIUS_DCE=1` drops the data of what a test never calls, for `cyrius test` too.
- **`cyrius build --features X` resolves only X**, and it rewrites `lib/` and `cyrius.lock` unless you pass
  `--locked`.
  - Building with every feature compiles every dependency, and goonj's and pravash's `logging_init` collide (L20).
  - To repair the lock, run `cyrius deps --features optics,physics-debug,acoustics,thermo,fluids`, drop any stale
    commit pins, then confirm with `--locked`.
- **f32 and f64 in Cyrius** (CLAUDE.md has the full rules):
  - Float literals are written as bits.
  - An integer literal passed to an `f32` parameter goes through a variable first.
  - Assign an untyped-return call to an `f64` local before doing arithmetic with it.
  - Typed-pointer casts are helpers that return `*T`.
- **The side tables are retired** (Part 0), and every row is class A. `validate.py`'s check and the parity harness
  both fail if a `.e.tsv`, `.cr.tsv` or `.r.tsv` reappears, and the harness fails a row of another class. A new case
  is an emitted row in `validate.py`.
- **The scripts read plan §14:** a milestone is done when its Status cell has ✅. Closing one changes the ledgers'
  generated pages, so regenerate `rust-test-ledger.md` and `docs/benchmarks-rust-v-cyrius.md` afterwards.

## Open, and where it is tracked

The [roadmap](roadmap.md), and plan §10 for what was asked of other repositories: L7 (mabda's native render path), L15 (a
shared Wayland library), L19 and L20 (name clashes that end with a dependency's next major), and L8 and L9, shipped
upstream and waiting for soorat's own next major.

## M10: the 2.0.0 release (done 2026-12-04)

**Decided** (the maintainer, 2026-12-03; port-parity §11): the CHANGELOG summary with the log in
`docs/development/port-log.md`; the corpus `sprite_grid` ships pending; CPU doc examples run, GPU usage via
`examples/basic.cyr`; the GPU programs' error helpers fixed; ADR 0002 #7 and #8 built before the release.

- **Done:** the error helpers; #8 (`SrMeshDrawParams.load_depth`) and #7 (per-draw slots in the mesh and shadow
  pipelines), each class G on the Radeon with its mutations; every test file on three targets; the README, the
  migration guide, getting-started, the overview, SECURITY.md; the CHANGELOG's `[2.0.0]` and the port log; VERSION
  2.0.0 and the bundles.
- **The release checks: done 2026-12-04** (port-parity §11.4): the bench recorded; the gate clean; 18 GPU programs, 591
  assertions; the mesh and shadow files identical on three targets. The plan's M10 is ✅. **The maintainer tags 2.0.0.**
- **After 2.0.0** (plan §13): `rust-old/` leaves only on the maintainer's word. The corpus `sprite_grid`'s two bounds
  were the maintainer's to decide, and are Direct3D's since 2.2.0.

