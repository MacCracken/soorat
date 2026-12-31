# soorat port parity: measured baselines

Measured numbers behind the decisions in [soorat-port-plan.md](soorat-port-plan.md). Every entry names its
files and how to re-run it. This is the same record pravash, kimiya and tanmatra keep. Sections are added as
the port proceeds: M0 probes first, then one section per milestone.

**Environment (2026-11-15).** All probes ran on the dev box:
- CPU: AMD Ryzen 7 5800H (Cezanne), with FMA and AVX2.
- GPU: Radeon Vega, PCI `0x1638`; RADV reports it as RENOIR.
- Software: Linux x86_64, glibc 2.44, rustc 1.100.0, Cyrius 6.7.18.
- Oracle: soorat **1.2.0**, tag `1.2.0` at `6625dc2`, built with the hidden `oracle` feature. *(Since ADR 0003,
  1.2.0 is the functionality reference and the oracle is correctness; no Rust is built or run.)*

The box is shared, so timing differences under ±20 % are noise.

## 1. Probes (M0 step 1, 2026-11-15, x86_64 Linux ELF)

Each probe is a small program, answered with numbers before M1 writes code.
- **Cyrius:** one small project per probe group under `scripts/probes/<group>/` (`math`, `bundle`, `assets`,
  `gpu`), each with its own `cyrius.cyml`. Run `cyrius deps`, then `cyrius test --bounds tests/<probe>.tcyr`
  in that directory.
- **Rust:** the `scripts/probes/rust/` crate, on soorat 1.2.0 by path with the `oracle` feature. Its
  `Cargo.lock` is seeded from 1.2.0's lock. Run `cargo run --release --bin <probe>` there. *(Deleted by ADR 0003,
  in git history at `3fee87b`: the Rust halves below are a record, not re-run.)*
- Outputs go to `scripts/probes/<group>/out/`, which git ignores.

### 1.1 P1: GPU layouts (`p1_layout.rs` → `math/tests/p1_layout.tcyr`)

**Question.** Can Cyrius reproduce every byte layout soorat uploads to the GPU, given that it has no array
fields and no vector-type fields?

**Method.**
- `p1_layout.rs` prints the size and the `offset_of!` of every field of soorat's 15 `#[repr(C)]` GPU types and
  of mabda's `Vertex2D`, `Vertex3D`, `SkinnedVertex3D` and `InstanceData`.
- It parses the nine shaders with naga 29 and compares each Rust uniform or storage type with the WGSL struct
  it is bound as (size against span, member offsets in order), and each vertex type with its `layout()`.
- It then **generates** `math/tests/p1_layout.tcyr`: every type as a packed Cyrius struct built from nested
  `f32` structs (`SrV2`/`SrV3`/`SrV4`/`SrU4`/`SrM4`), with fixed arrays expanded into indexed fields
  (`joints_0` … `joints_127`).
- The test writes a distinct marker into each field's first scalar of a zeroed struct and finds it in the
  bytes. Cyrius refuses `&s.field`, so offsets are measured this way; `p0_offsets.tcyr` checks the method.

**Result.**

| Check | Outcome |
|---|---|
| Rust vs WGSL, the 12 bound types | identical size/span and member offsets: `GpuParticle` 48 (the storage-buffer element), `SimParams` 16, `PostProcessUniforms` 16, `JointUniforms` 8,208, `BloomUniforms` 32, `GpuLight` 64, `LightArrayUniforms` 544, `MaterialUniforms` 32, `SsaoUniforms` 144, `CameraUniforms` 192, `ShadowPassUniforms` 80 (as `pbr.wgsl::ShadowUniforms`), `ShadowUniforms` 128 (as `shadow.wgsl::ShadowUniforms`) |
| Rust vs `layout()`, 4 vertex types | identical strides and attribute offsets: `Vertex2D` 32, `Vertex3D` 48, `SkinnedVertex3D` 96, `LineVertex` 28 |
| Types with no WGSL consumer in 1.2.0 | `LightUniforms` (112 B, no shader binds it) and `CascadeUniforms` (272 B, waiting on cascade selection). Port them as data |
| Cyrius mirrors, 19 types | **217 / 217** size and offset checks pass under `cyrius test --bounds` with no warnings. This includes `JointUniforms` (8,208 B: 128 indexed `SrM4` fields), `LightArrayUniforms` (8 indexed `SrGpuLight`s) and `CascadeUniforms` (4 indexed matrices) |

**Language notes (rules for M1).**
- `&s.field` is refused ("the address of a field is not taken").
- An uninitialized struct local is allowed only inside a function.
- Every `struct` must come before the first top-level statement.
- Array fields are refused. A fixed array becomes indexed fields, generated, never retyped. Indexing at run
  time goes through a typed pointer: a `*SrM4` steps 64 bytes.

**Decision.** P1 holds. Packed nested `f32` structs reproduce every soorat GPU layout exactly. In M1,
`src/layout.cyr` is generated from the oracle by this probe's generator, and the layout rows are class A. *(Since
Part 0d, `gen_layout.py` checks the table against WGSL's layout rules and writes the rows from that model, §6.20.)*

### 1.2 P2: f32 traps (`p2_math.rs`, `math/tests/p2_math.tcyr`, `math/p2_compare.py`)

**Question.** Does a hand port of soorat's f32 math reproduce Rust's bits under D4 rule a (Rust's f32
sequence), and do the language's f32 traps stay visible?

**Method.**
- `math/tests/p2_math.tcyr` ports all of `math_util` to Cyrius f32: `mul_mat4`, `normalize3`, `cross`,
  `perspective_90`, `look_at`, `compose_trs` and `normal_to_basis`.
- Both sides print each result's f32 bits for the same inputs. The inputs come from one integer xorshift64
  implemented identically on both sides and turned into floats by exact conversions, so they are bit-identical
  without a data file.
- The inputs include the edge cases: the zero vector, 1e-12, 1e30, NaN, `dir ∥ up`, a zero direction, and
  `near == far`.
- Run: `cargo run --release --bin p2_math > ../math/out/p2_rust.txt`, then in `math/`
  `cyrius test --bounds tests/p2_math.tcyr > out/p2_cyrius.txt` and
  `python3 p2_compare.py out/p2_rust.txt out/p2_cyrius.txt`.

**Result.** All **1,416 cases (15,318 f32 values) are bit-identical**, including the 8 NaN outputs and their
payloads. The test compiles under `--bounds` with no warnings. The idioms that make this work are rules for
the real port:

| Trap | What the probe does |
|---|---|
| An operator is typed by its left operand | Every f32 operation goes through a helper with `: f32` parameters (`fa`, `fs`, `fm`, `fd`, `flt`), as ranga's `composite.cyr` does |
| `fn f(): f32` is refused | Helpers return the bits in an i64. Arrays go out through a caller buffer (`store32`) |
| f32 literals | `1e-10f32`, `f32::EPSILON` and `0.99f32` are written as their bits from rustc (`0x2EDBE6FF`, `0x34000000`, `0x3F7D70A4`), because a decimal through `f32_from` rounds twice |
| Negation | `-x` flips the sign bit (`x ^ 0x80000000`); `0 - x` would be an integer subtract |
| `sqrt` | `f32_from(f64_sqrt(f32_to(x)))` is the correctly rounded f32 square root, identical to Rust's |
| `f32::max` | `ganita_f32_max` is IEEE maxNum, as Rust's is |

**D4 rule b, measured.** `p2_math --accuracy` compares, in Rust, each f32 result with the same formula
evaluated in f64 and rounded once to f32. That rounded f64 value is what the Cyrius f64 path would produce.
Each matrix row has 20,000 random cases:

| Output | Values | f32 path = rounded f64 | ≤ 1 ulp | > 16 ulp | Worst |
|---|---|---|---|---|---|
| `mul_mat4`, one product | 320,000 | 51.1 % | 86.7 % | 1.1 % | 33,795 ulp |
| `mul_mat4`, a chain of three (an MVP or a joint chain) | 320,000 | 36.9 % | 75.0 % | 2.1 % | 111,421 ulp |
| `look_at`, rotation part | 260,000 | 67.0 % | 93.7 % | 0.4 % | 674,066 ulp |
| `look_at`, translation column (dot products) | 60,000 | 38.8 % | 78.5 % | 1.6 % | 42,517 ulp |
| `compose_trs` | 320,000 | 77.6 % | 97.4 % | 0.2 % | 8,260 ulp |
| `normalize3` | 60,000 | 68.0 % | 99.8 % | 0 | 2 ulp |

The large worst cases are cancellation: a sum of products of opposite sign, or the cross product of nearly
parallel vectors. f64 carries 29 more bits through them, so the f64 path's error is ≤ 0.5 ulp at every one of
these outputs.

**Decision.**
- D4 rule a is exact: class B rows are expected at 0 ulp, as here.
- D4 rule b's gain is real and large where it matters. Against the f64 reference, the f32 path is correctly
  rounded on only 37–78 % of matrix outputs, with a tail of thousands of ulp.
- §6.2's rows for the matrix builders and joint chains stand, now with numbers.

### 1.3 P3: f32 transcendentals (`p3_trans.rs`, `math/tests/p3_trans.tcyr`, `math/p3_compare.py`)

**Question.** How do ganita's f32 functions compare with Rust's (host glibc) on the arguments soorat actually
passes? (D4, §6.2, class C.)

**Method.**
- `p3_trans.rs` generates **226,050** arguments the way soorat 1.2.0 computes them, in f32:
  - sphere and balloon lattices `(i/n)·π` and `(j/m)·τ`, and fixed-step rings `(τ/n)·i`, for n = 3…64, 96,
    128, 256, 512 and 1,024;
  - 20,000 sprite rotations;
  - slerp's `acos(cos)` up to the 0.9995 switch, then `sin θ` and `sin(tθ)`;
  - sRGB decode `((c + 0.055)/1.055)^2.4`, every byte above the knee plus a dense grid;
  - sRGB encode `l^(1/2.4)`;
  - cascade splits `(far/near)^ratio`;
  - the coupled decay's `exp(−t/τ)`, `log10(e)` and `ln 10`.
- Rust's value is std's f32 function, i.e. glibc 2.44. The reference is the same function in f64, rounded
  once to f32.
- Cyrius uses ganita's f32 tier: `ganita_f32_sin`, `cos`, `pow`, `exp` and `ln`. ganita has **no f32
  `acos`** and the stdlib has **no `log10` at all**, so those two go through f64: `ganita_f64_acos`, and
  `ln(x)/ln 10` in f64, each narrowed once.
- Run: `cargo run --release --bin p3_trans`, then in `math/`
  `cyrius test --bounds tests/p3_trans.tcyr > out/p3_cyrius.txt` and `python3 p3_compare.py`.

**Result.**

| Inputs | fn | n | Rust = ref | Cyrius = ref | Rust = Cyrius | Worst Rust/ref |
|---|---|---|---|---|---|---|
| sphere / balloon lattice | sin, cos | 8,320 each | 98.750 % | **100 %** | 98.750 % | 1 ulp |
| fixed-step rings | sin / cos | 4,160 each | 98.942 / 98.846 % | **100 %** | same | 1 ulp |
| sprite rotations | sin / cos | 20,000 each | 98.640 / 98.720 % | **100 %** | same | 1 ulp |
| slerp | sin | 60,003 | 98.703 % | **100 %** | 98.703 % | 1 ulp |
| slerp | acos | 20,001 | 100 % | 100 % | 100 % | 0 |
| sRGB decode | pow | 20,245 | 99.921 % | **100 %** | 99.921 % | 1 ulp |
| sRGB encode | pow | 20,000 | 99.950 % | **100 %** | 99.950 % | 1 ulp |
| cascade splits | pow | 840 | 99.405 % | **100 %** | 99.405 % | 1 ulp |
| coupled decay | exp | 20,000 | 99.940 % | **100 %** | 99.940 % | 1 ulp |
| coupled decay | log10, ln | 20,001 | 100 % | 100 % | 100 % | 0 |
| **all** | | **226,050** | **99.271 %** | **100 %** | **99.271 %** | **1 ulp** |

- glibc 2.44's f32 `sinf`, `cosf`, `powf` and `expf` misround about **1 in 75** of soorat's `sin`/`cos`
  arguments, always by exactly 1 ulp.
- ganita's f32 tier, which widens to f64 and narrows once, gives the reference value on **every** one of the
  226,050.
- So Cyrius and Rust differ on **0.729 %** of these rows, by 1 ulp, and in each the Cyrius value is the
  reference value.
- The reference comes from glibc's f64 functions; it agrees with Cyrius's independent f64 implementation on
  every row.

**Effect on quantized outputs (D4 rule a).** All 245 sRGB-decode table bytes above the knee get identical
`powf` results, so the table matches either way (it is generated from the oracle regardless). Across the
20,000 encode cases, the 1-ulp `powf` differences flip **no** byte of `round((1.055·p − 0.055)·255)`.

**Further findings.**
- `ganita_f32_round` rounds ties to even, while Rust's `f32::round` rounds half away from zero. soorat's 8
  `* 255.0` quantization sites need `sr_round` in `mathx`, as the plan already says.
- The `log10` stand-in (`ln/ln 10` in f64) matched the reference on all 20,000 decay rows, but it is not
  correctly rounded by construction. kimiya's correctly rounded `crlog` is the stand-in to vendor (ledger L1).

**Decision.**
- Class C holds with K = 0 against the reference rows (`*.cr.tsv`). Against Rust, up to 1 ulp on about 0.7 %
  of rows; the harness lists those rows as accepted, by name (kimiya's practice).
- §6.2's "f32 transcendentals kept in f32" row is now measured: 0.73 % differ, all by 1 ulp, and Cyrius is
  correct on all of them. That is better than the plan's ranga-based estimate (about 1 %, ≤ 2 ulp).

### 1.4 P4, P5 and P11: toolchain and the full bundle (`scripts/probes/bundle/`)

Each probe directory is its own Cyrius project. `bundle/run.sh [p4|p5|p11]` reproduces every number here and
writes its logs to `bundle/out/`; `names.py` is the static cross-check.

#### P4: one hisab

goonj 2.3.2 pins hisab 3.5.0; prakash, ushma, pravash and impetus pin 3.4.1. Three builds put all five
bundles in one compile:

| Root hisab | Outcome |
|---|---|
| 3.5.0 | **Builds, 9 / 9 checks pass** (goonj's BVH included). No hisab diagnostic |
| 3.4.1 | `undefined function 'hisab_alloc_scope'`, which goonj calls in `_nearest_wall_bvh` (`goonj.cyr:5950`, `5954`). Once that path is reachable: `refusing to emit binary with 1 reachable undefined function(s)`. The function arrived in hisab **3.4.2**, so goonj needs ≥ 3.4.2 |
| none, as D9 says | Resolves the same as 3.5.0 (`note: hisab 3.4.1 (wanted by ushma) not used; 3.5.0 (goonj) resolved first`). But **the version follows `[deps]` order**: with ushma declared before goonj, a dry run resolves 3.4.1 |

- **Static scan.** hisab 3.5.0 removed 16 public functions and 13 private helpers. None of ushma, prakash,
  pravash and its `compute_ad.cyr`, or impetus and impetus-3d calls any of them, or the other APIs 3.5.0
  changed.
- **Scope.** prakash, pravash and impetus declare hisab with `scope = "test"`, so their pins never reach
  soorat. ushma is the only production 3.4.1 consumer, and it calls just `calc_lerp` and
  `calc_integral_simpson`.

**Decision.** D9's conclusion holds: hisab 3.5.0 serves all five. L11 drops from a possible blocker to
tidy-up. Because the version otherwise follows declaration order, §4 step 3 declares goonj before ushma, or
soorat pins 3.5.0 itself; see the plan's D9 note.

#### P5: mabda 4.2.0 on cyrius 6.7.18

The stdlib fold and tag 4.2.0's `dist/mabda.cyr` are **the same file**: sha256 `5cd9f695…`, 1,370,812 B,
not the ≈ 1.2 MB the plan and mabda's README say. A minimal consumer (the README's `mabda_main`, reachable)
was built both ways under `cyrius test --bounds`:

| Route | Warnings | Errors | Compile | Binary | Preprocessed |
|---|---|---|---|---|---|
| stdlib fold (quick-start include order) | **0** | 0 | 0.43–0.54 s | 722,704 B | ≈ 1.97 MB |
| `[deps.mabda]` at tag 4.2.0 | **0** | 0 | 1.12–1.32 s | 1,515,280 B | ≈ 3.45 MB |

Preprocessed size is measured by bisection: pad the source until the compile fails with `expanded source
exceeds 24MB`.

As a dependency, mabda also pulls **samvada 1.0.1 and chitra 1.0.3** into every consumer's compile, because
its manifest declares them as production dependencies. The README describes PNG/JPEG and logind as opt-in
`-D` features.

**Decision.** mabda's 6.7.5 pin doesn't matter on 6.7.18 (L12 is tidy-up). File alongside it a request to
make mabda's `[deps.chitra]` and `[deps.samvada]` optional.

#### P11: the full bundle

The bundle is everything soorat 2.0's `full` would pull, as §4 step 3 declares it with no root hisab:
- mabda 4.2.0, chitra 1.4.1, prakash 2.15.2, ranga 2.4.0, impetus 2.0.0, pravash 2.0.1, goonj 2.3.2,
  ushma 2.0.0, selah 1.0.1 and agnodrm 1.8.1;
- resolved alongside: samvada 1.0.1, sankoch 2.8.9 and hisab 3.5.0;
- bayan, sakshi and sandhi from the stdlib.

**As declared, it does not compile: 8 duplicate-function warnings and 2 errors.**

| Clash | Names | Severity |
|---|---|---|
| **hisab × ranga** | `premultiply_alpha`, `unpremultiply_alpha`: **error**, "disagrees about arity: this one takes 4, the one in lib/ranga.cyr takes 1". `srgb_to_linear`, `linear_to_srgb`: warning, last definition wins | **blocks any build with ranga plus goonj or ushma**. hisab 3.4.1 defines the same names, so this doesn't depend on P4 |
| agnodrm × sigil (sigil arrives through sandhi, which selah needs) | `result_print_err`, `is_syscall_err`, `wrap_syscall` | warnings; last definition wins |
| goonj × pravash | `logging_init` | warning; last definition wins |

**A silent wrong answer.** With ranga's two arity clashes renamed in a generated copy (`patched/`, a
measurement aid only), the rest builds and every bundle answers. But hisab's `srgb_to_linear` wins over
ranga's:
- `srgba_to_lin_rgba(128).r` is **`0xa`**, where ranga's own kernel gives `0x3e5d0a8b`;
- the round trip gives 129 instead of 128;
- the ranga-only control gives `0x3e5d0a8b` and 128.

A static scan finds **31 more** names defined twice that the compiler doesn't report because their values
agree:
- agnodrm and sigil both define the `Errno` and `SysErrorKind` enums and the errno members;
- mabda's variable and agnodrm's enum both define `DRM_IOCTL_VERSION`, both `0xC0406400`.

**Size and time** (the patched build):
- preprocessed **≈ 17.62 MB**, 70 % of the 24 MiB cap, leaving ≈ 7.5 MB;
- 9.5–9.8 s per compile;
- binary 9,692,688 B, and **2,582,032 B with `CYRIUS_DCE=1` (−73 %)**;
- `large static data (410280 bytes)` advisory: the whole program's total, no single bundle.

**Names.**
- No top-level `sr_*`, `Sr*` or `SR_*` name exists in any of the 93 vendored files; the only match is a local
  `var sr_tag` in sandhi.
- goonj defines **14 `soorat_*` functions** (`soorat_ray_visualization_*`, `soorat_pressure_map_*`,
  `soorat_mode_visualization_*`); ushma's `soorat.cyr` uses `Us*` names.

**Decision.**
- **P11 fails**, on dependency name clashes the plan didn't foresee. No local stand-in can fix a dependency's
  names, so each clash needs a request in the dependency that should rename:
  - hisab or ranga (L18), which blocks the `ranga` feature together with `acoustics` or `thermo`. **Filed 2026-11-15** in hisab (primary: rename its four colour functions) and ranga (companion);
  - agnodrm or sigil (L19);
  - goonj or pravash (L20).
- §12's 24 MB risk is retired.
- The planned prefixes `Sr`, `sr_` and `SR_` are free.
- agnodrm belongs behind the `drm` feature only (Rust's `full` excludes `drm`), so the agnodrm × sigil clash
  bites only with `drm` and `screenshot` together.

### 1.7 What the probes changed

| Probe | Verdict | Plan change |
|---|---|---|
| P1 layouts | ✅ 217 / 217 | `src/layout.cyr` generated from the oracle |
| P2 f32 traps | ✅ 15,318 values bit-identical | the f32 helper idiom is a rule; D4(b)'s gain measured |
| P3 transcendentals | ✅ Cyrius correctly rounded on all 226,050 | class C: ≤ 1 ulp against Rust on 0.73 %, 0 against the reference |
| P4 one hisab | ✅ 3.5.0 | L11 is tidy-up; D9 note on `[deps]` order |
| P5 mabda on 6.7.18 | ✅ 0 warnings | L12 is tidy-up; mabda's chitra and samvada should be optional |
| P6 WGSL via mabda | ⚠ 9 / 9 modules, 2 / 9 pipelines | MB scope confirmed and extended; MB4 is missing; filed in mabda |
| P7 uploads | ✅ 5.7–8.5× Rust | generate vertices in place; L13 matters only for readback |
| P8 frame arena | ✅ flat; ⚠ mabda's loop leaks 1.6 KB a frame | L17, filed in mabda |
| P9 GLB via bayan | ✅ 42 / 51 identical | D6 widened; ADR 0002 #14 |
| P10 chitra | ✅ PNG/BMP exact, JPEG within B-img | ADR 0002 #15; no chitra accuracy request |
| P11 full bundle | ❌ 2 errors, 8 warnings, a silent wrong sRGB | L18–L20 (name clashes); §12's 24 MB risk retired |

### 1.8 P13: f32 cosine midpoints (`math/p13_cosf_mid.tcyr`, Part 0c)

`src/crf32.cyr`'s `_sr_cr_cosf` narrows kimiya's correctly rounded f64 cosine (`src/crmath.cyr`). Narrowing is
right unless the f64 is itself an f32 midpoint, and there it takes crmath's triple-double accurate path. P13 runs
the f64 cosine on **every non-negative finite f32**, 2,139,095,040 arguments in about 15 minutes (cos is even), and
lists the midpoints:

| Argument (bits) | Value | Ties to even | `_sr_cr_cosf` (accurate path) | `validate.py`'s `cos_f32_ref` |
|---|---|---|---|---|
| `0x59443c0a` | 3.45e15 | `0x3f425f62` | `0x3f425f62` | `0x3f425f62` |
| `0x5f18b878` | 1.10e19 | `0x3f7f14bc` | **`0x3f7f14bb`** | `0x3f7f14bb` |
| `0x6115cb11` | 1.73e20 | `0x3f78142e` | **`0x3f78142f`** | `0x3f78142f` |
| `0x7a4b1a27` | 2.64e35 | `0x3f7c54da` | `0x3f7c54da` | `0x3f7c54da` |

So 4 arguments, and their negatives, need the accurate path, and for 2 of them narrowing alone would be 1 ulp off.
Everywhere else narrowing is exact, so `_sr_cr_cosf` is correctly rounded for every f32. The proof rests on two
things: crmath's correctly rounded f64 cosine (kimiya's), and this exhaustive list. The four arguments are emitted
rows of `tests/golden/lights.tsv`, and the decimal reference, which uses no libm, agrees on each.

### 1.9 P14: the sRGB powers (`math/p14_srgb_pow.tcyr`, `math/p14_check.py`, Part 0c)

`src/tables.cyr` narrows an f64 sRGB power once:
- **decode:** ((1000·c + 55) / 1055)^2.4 through ganita's `pow`;
- **encode:** (1055·l^(5/12) − 55) / 1000.

Narrowing is right unless the f64 lies within its own error of an f32 midpoint. P14 runs both powers on **every f32
argument** from each knee to the largest finite value. That is 1,113,215,258 decode and 1,144,181,220 encode
arguments, in 9 minutes. It flags each one whose f64 is within 2^-38 (relative) of a midpoint, and samples every
2^14-th:

| | Flagged | Exceptions (settled exactly) | Worst sampled f64 error |
|---|---|---|---|
| decode | 43,214 | 5 | 8.1e-15 (2^-46.8) |
| encode | 100,448 | 10 | 1.9e-15 (2^-48.9) |

`p14_check.py` settles each flagged argument with `validate.py`'s exact reference, which compares A^12 with m^5 in
integers. The 15 exceptions are the arguments where narrowing gives the wrong f32. All of them are 10^10 or larger,
and `_SR_SRGB_EXC_*` corrects them. Every unflagged argument narrows correctly provided the f64 error stays below
2^-38 there, and the 137,780 samples spread over the whole range put it at most 2^-46.8, 450 times inside that. The
15 are emitted rows of `tests/golden/tables.tsv`.

### 1.10 P15: prakash's RGB conversions (`math/p15_prakash_rgb.tcyr`, `math/p15_check.py`, Part 0c)

`src/color_optics.cyr` narrows prakash's f64 `Rgb` to f32, so under ADR 0003's composition rule soorat's
`from_temperature` and `from_wavelength` are correct wherever prakash's f64 is the correctly rounded one. P15 runs
prakash 2.15.2's `color_temperature_to_rgb` on 20,000 seeded kelvins in [1000, 40000) and `wavelength_to_rgb` on
20,000 wavelengths in [380, 780). `p15_check.py` compares each channel with `validate.py`'s exact reference, using
prakash's own green exponent so that only the arithmetic is measured:

| Channel | Correctly rounded f64 | Worst |
|---|---|---|
| temperature r | 53% | 3 ulp |
| temperature g | 56% | 4 ulp |
| temperature b | 89% (mostly the constants 0 and 1) | 9 ulp above 2,500 K, 57 at 2,000–2,500 K, **353** at 1,900–2,000 K, where `138.52·ln(t − 10) − 305.04` cancels toward its zero |
| wavelength r | 87% | 2 ulp |
| wavelength g | 100% | 0 |
| wavelength b | 96% | 1 ulp |

Narrowing gives the correct f32 on all 120,000 channels, because a few f64 ulps is about 2^-27 of an f32 ulp. It
fails only where the exact value lies within that error of an f32 midpoint. The emitted near-tie rows of
`tests/golden/color_optics.tsv` find 2 such inputs (ledger L27). In both, the correctly rounded f64 is the midpoint
itself and prakash's is 1 ulp off it.

### 1.11 P16: sprite quad corners (`math/p16_quad_ties.py`, `math/p16_quad.tcyr`, `math/p16_check.py`, Part 0c)

Under ADR 0003 a quad position is the exact value of Rust's formula, (kx·cos θ − ky·sin θ) + (x + w/2) and its y
twin, rounded once. `src/batch.cyr` gets it in two phases (`_sr_quad_pos`):
1. an f64 evaluation with a proven bound;
2. where that bound spans two f32s, an exact sum (`src/crsum.cyr`) with crmath's triple-double sin and cos.

P16 tests that method beyond the corpus.

**P16a, near-ties.** A sprite with x = y = 0, height 0 and width W·2^-20 has corners that depend on one transcendental
factor each: w/2·(1 ± cos θ) and w/2·sin θ. For a seeded f32 θ, the W that puts the corner nearest an f32 midpoint
is a 2-D closest-vector problem, which a Lagrange-reduced basis and Babai's point solve. Over 1,500 rotations, the
closest per kind lie 2^-31 to 2^-33.4 ulp from a midpoint. For 9 of the 18 printed, narrowing the f64 corner alone
gives the wrong f32. `validate.py`'s `P16_QUAD_TIES` keeps 8 of them, 5 of the wrong ones among them, as an emitted
batch, and checks on every run that the f64 still narrows as recorded.

**P16b, random sprites through the port.** 20,000 seeded sprites, 160,000 positions, in four kinds: generic (40 %);
cancelling (30 %: x = −w with h = 0, or y = −h with w = 0, at rotations ±2^-k·u for k in [5, 31]); wide magnitudes
(15 %: each size ±2^e·u, e in [−40, 40]); huge rotations (15 %: up to 2^128).

| Positions | Correctly rounded | On the accurate path | Where narrowing the f64 alone is wrong |
|---|---|---|---|
| cancelling, 48,424 | all | 9,534 | 7,284 |
| the rest, 111,576 | all | 3 | 0 |

The accurate path's own bound leaves one gap. An exact value within 2^-130 of the products (2^-150 of their f32
factors) of an f32 midpoint is not decided, and the f32 nearest the triple-double sum is returned, 1 ulp at most from
the correct one. No such input is known. Closing the gap for every input would need an unbounded-precision third
phase.

### 1.12 P17: the quads' fast sin and cos (`math/p17_quad_sincos.tcyr`, Part 0c)

`src/batch.cyr`'s fast path needs the rotation's sin and cos to a stated bound, not correctly rounded. Its kernel
(`_sr_quad_sincos`) uses plain IEEE `+ − ×` only, so it gives the same bits on every target:
1. crmath's Cody–Waite reduction gives rh + rl, with crmath's bound k·2^-119 on its error;
2. rh is split as i/256 + t0, exactly as crmath's fast path splits it;
3. then S·cos t + C·sin t and C·cos t − S·sin t, with S and C crmath's sin(i/256) and cos(i/256) table entries
   rounded, and two-term Taylor polynomials for sin t and cos t (|t| ≤ 2^-9).

Below 2^-27 the kernel takes sin x = x and cos x = 1. From 2^20 it uses crmath's Payne–Hanek core.

P17 ran the kernel on every f32 in [2^-27, 2^20), 390,070,272 arguments (the negatives mirror them), against
crmath's correctly rounded sin and cos:

| | Worst distance | Worst relative error | Within of the exact value |
|---|---|---|---|
| sin | 3 ulps | 4.0·2^-53 (at 2^-9, where S·cos t + C·sin t cancels near i = 1) | 5·2^-53 |
| cos | 2 ulps | 4.0·2^-53 | 5·2^-53 |

There were no sign mismatches. `_sr_quad_pos` assumes 8·2^-53 per factor, and so takes 2^-48 of the terms'
magnitudes as its bound, above the 1.75·2^-50 the analysis needs. A first, Taylor-only kernel (to x^17) measured
1 ulp and 2.0·2^-53, but cost 1.6 times as much.

### 1.13 P18: debug circle vertices near midpoints (`math/p18_circle_ties.py`, Part 0c)

A circle about (0, 5, 0) of radius W·2^-20 has the vertex x_i = r·cos(2πi/n). For each of the 3,769 distinct angles
2πi/n with n from 5 to 160 and an irrational cosine, P16a's lattice search finds the W nearest a midpoint. The closest
lies 2^-36.8 ulp from one. At 2^-31.5 to 2^-35 ulp, r times the correctly rounded f64 cosine, narrowed, is the wrong
f32. `validate.py`'s `P18_CIRCLE_TIES` keeps 4 as emitted rows: the closest, and 3 of the wrong ones. Without
`src/debug_geom.cyr`'s accurate path, 2 of them fail; the other 2 the port's own f64 happens to round right.

### 1.14 P19: sphere normals near midpoints (`math/p19_sphere_ties.py`, Part 0c)

A sphere has no free scale, so P19 scans every `sphere(segments, rings)` with 3 ≤ segments ≤ 64 and 2 ≤ rings ≤ 64.
That is about 9 million products sin φ·cos θ and sin φ·sin θ. Each is screened in f64 from libm, and the ones within
2^-20 ulp of an f32 midpoint are settled in decimal. Sixteen pass the screen. The closest are `sphere(37, 64)`'s, at
2^-22.1 ulp, inside `src/primitives.cyr`'s fast-path band, so its accurate path decides them. `validate.py`'s
`P19_SPHERE_TIES` keeps that sphere as an emitted row. Every one narrows right from the correctly rounded f64
product. A wrong narrowing needs about 2^-29 ulp, and none is expected among products this few.

### 1.15 P20: normalizations whose f64 quotient narrows wrong (`math/p20_viz_ties.py`, Part 0c)

`unit_t`'s f64 quotient (v − min) / (max − min), narrowed to f32, rounds twice; so do `signed_t`'s v / s and
`magnitude_t`'s |v| / s. Random draws seldom land near an f32 midpoint, and all 480 recorded rows narrow right. P20
builds the inputs instead. It takes an f32 midpoint m (normal, in [2^-10, 1), or subnormal) and a range or scale with a
full 53-bit significand. v is then the f64 nearest min + m·(max − min), or m·s. Often the f64 quotient is then m itself
while the exact one is beside it, and ties-to-even picks a neighbour regardless:
- for `signed_t` and `magnitude_t`, on 44 % of such inputs, subnormal midpoints included;
- for `unit_t`, on 11 %: its two subtractions round too, and move the f64 quotient off m more often.

`unit_t` gets no subnormal midpoints, since a subnormal t needs v within 2^-149·(max − min) of min. `validate.py`'s
`P20_VIZ_TIES` keeps the seeded search's first 4 of each kind, 20 in all, as emitted rows.

### 1.16 P21: height-field normals near midpoints (`math/p21_normal_ties.py`, Part 0c)

A two-sample height field (spacing 1) has the slope s = h0 − h1 and the normal (s, 1, 0)/√(1 + s²). For an f32
midpoint m, P21 solves for the s that puts the x or y component at m, and takes h0 = s rounded to f32 and h1 = h0 − s
rounded to f32. Their exact difference (up to 48 bits) then puts the component within about 2^-24 of an f32 ulp of m.
That is inside `src/viz.cyr`'s fast-path band, so its exact path decides it. About 10 % of these near-ties (6 of 47
for x, 6 of 70 for y) sit 2^-30 to 2^-36 ulp from m, close enough that the f64 evaluation narrows to the wrong f32.
`validate.py`'s `P21_NORMAL_TIES` keeps the first 2 of each component as emitted rows. The first x pair also becomes
a z column, and the second x pair a 1 × 1 terrain.

### 1.17 P22: keyframe brackets, lerps and local transforms (`math/p22_bracket_ties.py`, Part 0c)

- **Brackets.** With ta a hair below zero (2^-40 to 2^-20), Rust's `time − ta` and `tb − ta` round in f32. A seeded
  search finds 3 times among the first few hundred where Rust's t is the wrong f32.
- **Unsorted tracks never clamp.** Rust's partition point moves its base only onto a key ≤ time, and the key after the
  base it returns was probed and found > time (or is the last key). So ta ≤ time < tb on any track, and `bracket`'s
  clamp never acts. A brute force over every track of 3 to 5 keys (times 0 to 4, half-step queries) finds no
  exception.
- **Lerp near-ties.** With keys at 0 and 1, vb·time carries an f32 midpoint m and a small va tunes the rest, so the
  exact value lies about 2^-48 of m away. 3 found where the f64 evaluation (its products exact, its sums rounded)
  narrows to the wrong f32.
- **Cancelling rotations.** With y the f32 nearest 1/√2, z sets 1 − 2(y² + z²) to 9.3·10^-10 (Rust's f32 gives 0)
  and, as close as z allows, to 4.6·10^-15 (the f64 evaluation's f32 is wrong too).

`validate.py`'s `P22_*` constants keep all of these as emitted rows.

### 1.18 P23: slerps whose f64 evaluation narrows wrong (`math/p23_slerp_ties.py`, Part 0c)

- **Cancellations.** For random unit a and b, Newton on b_j (θ following it through c) finds the root of
  q_j = sin((1 − t)θ)·a_j + sin(tθ)·b_j; its f32 neighbours cancel q_j to about 2^-24 of its terms. The f64 terms'
  roundings then move x_j by about 2^-29 relatively, and the f64 evaluation (Rust's formula in f64, correctly rounded
  `acos` and `sin`: the previous port) narrows wrong on some draws: 5 slerps (t = 0.3, 0.7, 0.45, 10^6 and
  −3·10^12, where the f64 argument is useless) and 2 rotation tracks with keys at 0 and 3 (t = time/3).
- **nlerp cancellations.** Above c = 0.9995f32, b_j = −(1 − t)·a_j/t (a_j small, so c stays above the switch) cancels
  q_j. For t near 0.0123 with a full 24-bit significand, 1 − t has about 30 bits and the f64 product rounds: 1 slerp
  and 1 rotation track. For t = 0.3 the products are exact and only their sum rounds, once: none.
- **Three squares.** A rational output (nlerp; t = 0, ½, 1) is never an f32 midpoint: q_j/|q| = M/2^E (M odd, E ≥ 2;
  every midpoint below 1 has E ≥ 25) with integer q_k needs Σ_{k≠j} q_k² = 4^i·(8l + 7), which no three squares sum
  to. A brute force over q in [−12, 12]^4 finds none of that shape.

`validate.py`'s `P23_*` constants keep the 10 draws as emitted rows.

### 1.19 P25: directional light matrices past f64's reach (`math/p25_directional.py`, Part 0c)

The f64 evaluation (Rust's formula in f64, rounded once: the previous port) is right on all 1,448 recorded rows. The
probe builds inputs where it is not, and where the port's own f64 fast path (its operations on the exact numerators,
modelled as `fast_model`) needs its exact path:
- **The up switch.** |d̂.y| > 0.99f32 is d_y² > c²·|d|² (c = 4152361/2^22). For integers Y and X = ⌊Y·√(1/c² − 1)⌋ the
  rest Y²(1/c² − 1) − X² is small when Y·√(1/c² − 1) lies just above an integer; z = √(rest) rounded (and its
  neighbours) puts |d̂.y| within about 2^-55 of c: 3 directions where f64 picks the other up vector (every entry
  changes). Equality is impossible: it needs 2^44 − 4152361² to be a sum of two squares, and 3, 11, 31, 131 and 12743
  divide it to odd powers.
- **The zero-length guard.** a an ulp or so below 1e-10f32, s = √(L² − a²) and b = √(L² − a² − s²) rounded: |d|
  within 2^-70 of 1e-10f32, below it, where f64's sum says above: 3 directions (the Z-up fallback, every entry).
- **A rotation entry near a midpoint.** right.x = −d_z/√(d_x² + d_z²): the continued fraction of √(1/μ² − 1) for an f32
  midpoint μ gives integer ratios within 2^-50 of it; 3 narrow wrong in f64.
- **The translations near a midpoint.** With integer d and c the numerators are integers N: the x translation
  N/√(d_x² + d_z²), the y translation N/√(A·B), each N the integer nearest μ·√W and the centre solving a linear
  equation (extended Euclid); the z translation (N/√A − near)/(1 − near), near cancelling N/√A's distance from μ. Two
  each that the port's own fast path narrows wrong without its slack.
- **d̂_x/(far − near), far − near inexact in f64.** far the f32 nearest d_x/(μ·√A) and near its 2^-36 rest: within
  2^-58 of μ, kept where far − near's low part decides the comparison. Two.
- **g·c below f64's rounding.** d = (x, 1, z), c = (x, 1, z⁺) with RN(x² + z²) above x² + z²: g·c = −z·ulp(z), whose
  sign f64 gets wrong (it matters with an infinite extent).

`validate.py`'s `P25_*` constants keep them as emitted rows; `P25_HAND` adds the hand-built ones (exact zeros, ties at
|d| = 5 and 7, cancellations, far − near = 1e-10f32 − 2^-149, infinities, non-finite centres, overflow, subnormals).

### 1.20 P26: cascade splits that f64 narrows wrong (`math/p26_splits.py`, Part 0c)

A split is λ·near·R + (1 − λ)·U (R = (far/near)^(i/n), U = near + (far − near)·i/n). f64 gets an exact tie right (a
midpoint is an f64, and its few roundings stay below half its ulp), so its failures are near-ties: a midpoint plus a
share too small for f64 to keep.
- **Recorded: 81 of 3,502 rows.** near 0.001 and far 3·10^38: (1 − λ)·far·i/n is an f32 midpoint, near's share lies
  2^-138 above it, and f64 rounds the tie to even.
- **λ = 2^-149, U a midpoint.** With n = 2, U = (near + far)/2 is a midpoint when near + far ends one bit below f32's
  ulp; the split U − λ·(U − near·R) lies just below it (near·R ≤ U, AM–GM). far = 1 + 3·2^-23 over near 1 makes R
  irrational (the comparator's power comparison); far/near = (1 + 2^-11)² rational (its exact branch). f64 rounds both
  up to even.
- **Ties.** near 3, far 24, count 3: R = 2, split 1 = 10 − 4λ, a midpoint for λ = 0.5 − (2k + 1)·2^-23: right in
  f64, and the comparator must return the tie.
- **Long and extreme rows.** far/near = 2^100 with count 100 (R = 2^i at every i), counts 97 and 300, near 2^-149 with
  far at f32's largest, λ = 2^-149 and −0, far = near.

`validate.py`'s `P26_ROWS` keeps the 12 as emitted rows.

### 1.21 P27: fluid renderers that f64 narrows wrong (`math/p27_fluid.py`, Part 0c)

The f64 evaluation (the port before Part 0c) narrows t before the heat map and the water's dx and heights before the
height field, and those account for most of its 75 wrong recorded rows. Beyond them the probe builds near-ties, where
f64 drops a share that decides an f32 midpoint:
- **A quad corner.** x = 1 + 3·2^-24, size 2^-59: x − 2^-60 lies just below a midpoint, f64 rounds onto it and then to
  even (up).
- **A billboard normal.** right = (0, 3, 2^-40), up = (0, 2^-40, 1 + 2^-23): n.x = 3·(1 + 2^-23) − 2^-80.
- **pravash's speed.** Velocity (ε, 3m, 4m), m an f32 midpoint and |v| = 5m + δ with δ just under half an f64 ulp: the
  correct speed is 5m, and with max_velocity 20 the green channel is m, a tie; pravash's √ of rounded squares lands an
  ulp past 5m for about 1 in 6 random m, and its colour then differs for half of those.
- **h·y_scale near a midpoint** (y_scale 3 and 5): f64 rounds the product onto it.

`validate.py`'s `P27_*` constants keep them; `fluid_render_extra_rows` adds the hand-built rows.

### 1.22 P28: thermal renderers that f64 narrows wrong (`math/p28_thermo.py`, Part 0c)

The f64 evaluation (the port before Part 0c) narrows a grid's origin and spacing, unit_t's t and a profile's places to
f32 before the f32 steps after them, and those account for its 65 wrong recorded rows. Beyond them the probe builds
near-ties, where f64 drops a share that decides an f32 midpoint:
- **A heat-map channel.** With min 0 and max 3, t = v/3; v rounded to f64 lies within 2^-53 of a midpoint's preimage,
  and f64's v/3 lands on the midpoint, then rounds to even. Band 1's preimage 3m/4 is itself an f64 (its neighbours lie
  too far), so its search takes max 0.7. One input per band.
- **AlphaBlend.** t·0.1f32 the same way (t ≤ 1, so the midpoint lies below 0.1).
- **A profile's mean place**, two equal samples: the grid's search again.

`validate.py`'s `P28_*` constants keep them; `thermo_render_extra` adds the hand-built rows: edges, samples and diagram
points 2^-60 or so inside a midpoint (and an origin.x + pv_offset of 1 + 2^-80, which f64 drops), exact ties in each
band, t at ¼, ½ and ¾ and an ulp either side, cancellations (RN(−0.3) + 3·0.1 is a tiny nonzero; −2^900 + 2^450·2^450
is an exact zero), zero signs (edges ∓10^-50 round to zeros of their own signs), ranges of exactly f64::EPSILON, a
2^-1074 wider and past f64's largest, an infinite max, products past f64's largest (k·dx overflows while a tiny
direction brings it back to 2·10^8, or cancels the origin exactly; 2^2000 overflows f32 outright), differences and
sums f64 rounds onto a band's edge (½ + 2^-60 over 1 + 2^-60), and non-finite terms whose f64 evaluation overflows into
∞ − ∞ or 0·∞.

### 1.23 P29: thermal networks and flux arrows that f64 gets wrong (`math/p29_network.py`, Part 0c)

The network's previous port took the angle as Rust does, 2π_f32·i/n, where the constants rule makes it 2πi/n: that
alone moves nearly every position, so its 44 wrong recorded rows are Rust's too. Beyond it:
- **The second line's test needs no change.** Rust draws it where cond / max_cond, rounded, exceeds 0.5. An f64 cond
  above max/2 (exact, as max ≥ f64::EPSILON) is at least one of its ulps above, so the quotient exceeds 0.5 by more
  than 2^-54, the rounding boundary. The probe's search (200,000 pairs over wide binades) finds no counterexample.
- **Circle near-ties.** Probe P18's vertices are network nodes too (node i of n is a circle's vertex i): x within
  2^-34 ulp of a midpoint, and a cross's ends x ± 2^-17 (a multiple of the ulp) with it.
- **Flux channels.** With qy = a·2^-30, |q| = a·(1 + 2^-61) − …, which f64 rounds to a: where |q| = a would put a
  channel on a midpoint, f64 lands on the tie and the exact value lies just past it, in each band. Likewise a clamped
  tip 3·2^-24 + (1 − 2^-61).
- **An exact zero f64 misses.** q = (7, 24) over a stored largest of 32 with dx = −7/32: the tip is exactly 0 (+0),
  and Rust's order in f64 (7/25 rounded, times 25/32) reaches 2.8·10^-17.

`thermo_render_extra` adds these rows and the hand-built ones (Niven ties and zeros, a radius ∞, nearly equal maxima,
the EPSILON guard, vectors past f64's √ range and range, zero signs, non-finite spacing and scale).

### 1.24 P30: acoustic ray colours, pressure slices and portals (`math/p30_acoustic.py`, Part 0c)

The rows carry f32 inputs (goonj 1.4's), so a near-tie needs an f32 far below its neighbours:
- **A ray colour** a + (b − a)·(1 − e), e = Σ energies / 8. Energies (4 − 3·2^-22, 2^-60, 0, …) give
  t = m − 2^-63 for m = ½ + 3·2^-25, an f32 midpoint whose even neighbour lies above: f64's sum drops the 2^-60, lands
  on the tie and rounds it up, where the exact value rounds down. Rust and the previous port are both wrong there.
- **A slice's colour** can't be brought within f64's reach of a midpoint with f32 values (v/(max − min) would need a
  25-bit significand), so its rows test the band edges exactly, signed zeros and non-finite values.

- **A portal corner** p ± r·hw·ρ ± w·hh·υ: with f32 inputs no search found one f64 misrounds (RN(0.8)'s error stays
  below half an f64 ulp at these scales, so f64 lands exactly on a tie), so its rows pin the exact path through exact
  ties (normal (0, 3, 4): right (0, ⅘, −⅗), up (1, 0, 0)), both ε floors, a floor with one radical left, and zeros.

`validate.py`'s `acoustic_render_extra` holds the 12 rows.

### 1.25 P12: mabda 4.5.0 as soorat's dependency (`bundle/p12_mabda450/`, M6 step 2, 2026-12-03)

**Question.** What does mabda 4.5.0, the newest tag, cost soorat's compiles, and can it be a plain `[deps.mabda]`?
mabda's one commit since the tag (`d90d61b`) changes docs and one comment, so the tag is the pin.

**Method.** `scripts/probes/bundle/run.sh p12`: P5's minimal consumer (mabda's README `mabda_main`, reachable) under
`cyrius test --bounds`, three runs, and as a production build with and without DCE; the expanded size by P5's
bisection; mabda's static data from a 128 KiB pad (`var _pad: i64[16384];`, subtracted), against the same leaves
without mabda (`--no-deps`, the includes from the `-v` prepend listing). Then each of soorat's 32 test files with the
pad, and the tightest with mabda and its leaves (`hashmap`, `chrono`, `mmap`, `dynlib`, `sakshi`) included. The
advisory fires above 131,072 B (`_warn_large_static`, cyrius `src/frontend/parse/fn/def.cyr`).

| | mabda 4.2.0 (P5, `[deps.mabda]`) | mabda 4.5.0 (P12) |
|---|---|---|
| `dist/mabda.cyr` | 1,370,812 B | 1,951,301 B (sha256 `349f984d…`) |
| warnings under `--bounds` | 0 | 0 (the expected lib-shadow notice aside) |
| test compile | 1.12–1.32 s | 0.78–0.79 s |
| test binary | 1,515,280 B | 1,021,152 B (1,447 fns unreachable, 413,436 B) |
| production binary | — | 999,640 B; 602,328 B with DCE |
| expanded unit | ≈ 3.45 MB | ≈ 2.55 MB |
| static data | — | 1,608 B (14,112 with, 12,504 without) |

mabda's optional chitra and samvada (L12, shipped in 4.3.0) explain the smaller binary, and S2 (2,126 constants are
`const`, no storage) the small static data.

**Names.** `names.py shared` over mabda 4.5.0, all of `src/`, prakash, impetus-3d, goonj, hisab, ushma, pravash and
21 stdlib leaves finds one name defined twice, the known goonj × pravash `logging_init` (L20): mabda shares none.
`names.py prefixes` finds no `sr_`, `Sr`, `SR_` or `soorat` name in mabda. S2's migration rule (no top-level
declaration, assignment or `&` of one of the 2,126 names) therefore holds today; S3 (the 34 predicates return
`bool`, read as 0 or 1) changes nothing for a caller.

**Static data per test compile** (today, with the pad): 47–48 KB for the core files (`parity.tcyr` 48,480 B),
87,840 B for `parity_features`, 94–95 KB for the acoustics files, 107 KB for the thermo files, and **129,120 B
for `parity_fluids` and 128,720 B for `fluid_render`**: pravash leaves them 1,952 and 2,352 B of headroom. With
mabda and its leaves included, `parity_fluids` holds 131,328 B, **256 B over the advisory**, and `fluid_render`
130,928 B (144 B under); `parity` 50,688 B and `parity_thermo` 109,648 B.

**Decision (layout).** A plain `[deps.mabda]` is prepended to every compile (only an `optional` dependency is
skipped when no feature is active), so it would put the fluids harness over the advisory, a gate warning. mabda's
README also asks for it opt-in. **The maintainer chose the GPU half as a profile** (2026-12-03, ADR 0002 #63):
`[deps.mabda]` optional behind `gpu`, the GPU sources including mabda themselves and bundled as `[lib.gpu]`, with
their tests in their own files. `cyrius deps --features …,gpu` vendors `lib/mabda.cyr` (identical to the tag) and
`lib/hashmap.cyr` (identical to the toolchain's, so no existing compile changes), and both locked resolves pass.

### 1.26 P31: chitra 1.4.1 as the gpu profile's image decoder (`bundle/p31_chitra/`, M6 part a, 2026-12-03)

**Question.** What does chitra, which `Texture::from_bytes` needs to decode PNG and JPEG (probe P10, ADR 0002 #15), cost
a soorat compile? **Method.** `scripts/probes/bundle/run.sh p31`, P12's: a minimal consumer of `chitra_image_decode`
on a 70-byte PNG, on soorat's own stdlib leaves; the static data against the same leaves without chitra and the
sankoch zlib bundle it brings; production binaries with and without DCE against a baseline with neither.

| | |
|---|---|
| `dist/chitra.cyr` + `dist/sankoch-zlib.cyr` | 434,077 + 246,729 B (chitra 1.4.1 `0320010`, sankoch 2.8.9 `21470ae`) |
| warnings under `--bounds` | 0; the PNG decodes |
| static data | 14,504 B (28,400 with, 13,896 without) |
| production binary | 240,688 B with DCE against 49,064 without chitra (+191,624 B); 588,848 B without DCE |

`names.py` finds no name chitra or sankoch-zlib shares with mabda, `src/`, the profiles' dependencies or soorat's
leaves. **Decision** (the maintainer, 2026-12-03): chitra joins the `gpu` feature, `gpu = ["mabda", "chitra"]`. A GPU
test compile then holds about 64 KB of static data.

### 1.27 P32: ranga 2.4.0 as the ranga profile's dependency (`bundle/p32_ranga/`, M6 part a, 2026-12-03)

**Question.** What does ranga, which `Texture::from_pixel_buffer` reads, cost a soorat compile? **Method.**
`scripts/probes/bundle/run.sh p32`, P31's: a 2 × 1 RGBA8 `PixelBuffer` made and read (format, size, bytes) on soorat's
own stdlib leaves; the static data against the same leaves without ranga; production binaries with and without DCE.

| | |
|---|---|
| `dist/ranga.cyr` | 415,180 B (ranga 2.4.0 `de54123`) |
| warnings under `--bounds` | 0; the buffer reads back RGBA8, 2 × 1, 8 bytes |
| static data | 1,112 B (15,008 with, 13,896 without) |
| production binary | 59,200 B with DCE against 49,064 without ranga (+10,136 B); 575,296 B without DCE |

`names.py` finds ranga's four colour functions defined in hisab too (`premultiply_alpha`, `unpremultiply_alpha`,
`srgb_to_linear`, `linear_to_srgb`: L18, as P11 found) and nothing shared with mabda, chitra, sankoch-zlib or `src/`.
**Decision** (the maintainer chose the timing, 2026-12-03): the `ranga` profile over `gpu`, its tests their own files.

### 1.28 P34: selah's vendored encoders in the gpu profile (M8 part d, 2026-12-03)

**Question.** What do selah 1.0.1's PNG, BMP and JPEG encoders, vendored as D8's stand-in (`src/selah_enc.cyr`, 940
lines), and `src/screenshot.cyr` cost a GPU compile? **Method.** The particle program's unit (scripts/gpu_test.sh's
build/gpu/particles.unit.cyr) compiled by cycc with and without the two files; `size -A` of each object.

| | without | with | difference |
|---|---:|---:|---:|
| `.text` | 2,803,496 B | 2,827,960 B | +24,464 B |
| `.data` (static data) | 64,784 B | 82,128 B | +17,344 B |
| `.rodata` | 423,656 B | 423,759 B | +103 B |

The static data is mostly the JPEG encoder's two Huffman tables (`i64[1024]` each, 16 KB). A GPU compile then holds
about 80 KB of the compiler's 128 KiB advisory. Their externals (sankoch's `zlib_compress` and `crc32`, the stdlib's
allocator) were already in the gpu profile for chitra. No name is shared: the copy is renamed `_sl_` → `_sr_sl_`.
**Outcome:** kept in the gpu profile, as decided (the screenshot core is the gpu profile's).

### 1.29 P33: selah 1.0.1 as the screenshot profile's dependency (`bundle/p33_selah/`, M8 part e, 2026-12-03)

**Question.** What does selah, which the six selah-typed screenshot functions call (Rust's `screenshot` feature; the
maintainer's M8 decision: a `[lib.screenshot]` profile over `gpu`, after this probe), cost a soorat compile? **Method.**
`scripts/probes/bundle/run.sh p33`, P31's: a minimal consumer of `selah_annotate_image` (no annotations) on P31's
70-byte PNG, on soorat's own stdlib leaves; the static data against the same leaves without selah, then one piece of
its closure at a time; soorat's gpu,ranga test compile (tests/screenshot.tcyr's includes) alone, with the bundle, and
with selah's core: the bundle cut at its module markers, less `http.cyr`, `capture.cyr` and `daimon.cyr` and its
`sandhi` include. Production binaries with and without DCE.

| | |
|---|---|
| `dist/selah.cyr` | 378,757 B (selah 1.0.1 `7ed1908`), with chitra 1.4.1, ranga 2.4.0 and sankoch-zlib 2.8.9 |
| warnings under `--bounds` | **one**: `large static data (177256 bytes)`, the bundle alone over the 131,072 B advisory; the annotate call returns the PNG |
| static data over soorat's leaves | 163,264 B: `sandhi` 113,376 (the HTTP client selah's daimon and hoosh clients use; `sigil` is 104,240 of it, through `tls`), the rest of the closure 20,320 (bayan, random, chrono, chitra, ranga, sankoch-zlib), selah's own modules 34,384 |
| selah's core (no http, capture, daimon or sandhi) | 54,880 B over soorat's leaves |
| soorat's gpu,ranga compile | 82,344 B alone; **224,704 B** with the bundle (93,632 over the advisory); **116,872 B** with selah's core (14,200 under) |
| production binary | 1,607,016 B with DCE against 49,064 without selah (+1,557,952 B); 3,487,080 B without DCE |

`names.py` finds no name selah shares with mabda or `src/` (soorat's vendored encoders are renamed, P34).

**sigil.** 86,016 B of `sigil`'s static data is one buffer, `var _p1305_state[10752]`, the Poly1305 lane states
(commented `168 * SIGIL_CRYPTO_BANKS (64)` and indexed `bk * 168` bytes). A top-level bare array is i64 slots, so it
reserves eight times the 10,752 bytes it uses. Five more of sigil's byte buffers do the same (AES-NI's key, round keys,
plaintext and ciphertext; SHA-NI's context): 89,600 B reserved for 11,200 used. As `u8[N]` they would free 78,400 B,
but the gpu compile with the bundle would still hold 146,304 B, over the advisory.

**Outcome.** No soorat compile can include selah 1.0.1's bundle without the advisory's warning, and the gate allows
none. The cost is selah's HTTP client, which none of the six functions reach: selah's core, with the clipboard but not
the daimon client, fits beside the gpu profile with 14 KB to spare. Filed: **L32** (selah: a bundle without the HTTP
client) and **L33** (sigil: the byte buffers declared as i64 slots). `[lib.screenshot]` waits for L32; the six
functions and Rust's three tests stay pending until then, unless the maintainer chooses a stand-in. **The maintainer's
call** (2026-12-03): fix selah with a patch release, then return to soorat. selah 1.0.2 (tag `1.0.2`, `5609740`)
answers L32 with a core bundle, measured by P35 (§1.30).

### 1.30 P35: selah 1.0.2's core bundle as the screenshot profile's dependency (`bundle/p35_selah_core/`, M8 part e, 2026-12-03)

**Question.** Does selah 1.0.2's `dist/selah-core.cyr` (`[lib.core]`: everything but the HTTP and daimon clients, no
sandhi) fit a soorat compile? **Method.** `scripts/probes/bundle/run.sh p35`, P33's: a consumer of what the six
functions call (`selah_annotate_image` and `selah_redact_image` on P31's 70-byte PNG, `selah_detect_session_type`) on
soorat's own stdlib leaves; the static data against the same leaves without selah; soorat's gpu,ranga test compile
(tests/screenshot.tcyr's includes) alone and with the bundle; production binaries with and without DCE; the name scans
against mabda, `src/` and the other optional dependencies' bundles.

| | |
|---|---|
| `dist/selah-core.cyr` | 313,236 B (selah 1.0.2 `5609740`), with chitra 1.4.1, ranga 2.4.0 and sankoch-zlib 2.8.9 |
| warnings under `--bounds` | **0**; the PNG is annotated and redacted (nothing found), the session type read |
| static data | 54,776 B (68,672 with, 13,896 without) |
| soorat's gpu,ranga compile | 82,344 B alone; **116,728 B** with the core bundle, 14,344 under the advisory |
| production binary | 782,600 B with DCE against 49,064 without selah (+733,536 B); 2,031,880 B without DCE |

`names.py` finds no name the core bundle shares with mabda or `src/`. Against prakash, goonj, ushma, pravash and
impetus it finds none either. Against hisab it finds only ranga's four colour functions, L18 as before. So the
`screenshot` profile, like `ranga`, can't share a compile with `acoustics` or `thermo`.

**Outcome.** The core bundle replaces the full one as the dependency. `[lib.screenshot]` is the `gpu` profile plus the
bridge file `src/screenshot_selah.cyr`, which includes ranga and selah's core bundle. Its tests are their own files.
L32 closes.

### 1.31 P36: agnodrm 1.8.1 as the drm profile's dependency (`bundle/p36_agnodrm/`, M9 part b, 2026-12-03)

**Question.** What does agnodrm, which drm.rs's reduced subset calls (D8), cost a soorat compile, and does it share
names? **Method.** `scripts/probes/bundle/run.sh p36`, P35's:
- a consumer of what `list_cards`, `driver_version` and `supports_prime` call, on soorat's own stdlib leaves: the
  `/dev/dri` card list, then `drm_open`, the version, `DRM_CAP_PRIME` and `drm_close` for each card;
- the static data against the same leaves without agnodrm, and soorat's core test compile alone and with it;
- production binaries;
- the name scans against mabda, `src/` and every other optional dependency.

| | |
|---|---|
| `dist/agnodrm-core.cyr` | 69,214 B (agnodrm 1.8.1 `e01ed0c`): the enumeration, version and capability queries, not the full 291 KB bundle |
| warnings under `--bounds` | 0; the box's one card (`/dev/dri/card1`, amdgpu) is listed, opened, queried and closed |
| static data | 1,464 B (15,360 with, 13,896 without) |
| soorat's core test compile | 47,192 B alone, 48,136 B with agnodrm |
| production binary | 60,504 B with DCE against 49,064 without agnodrm (+11,440 B); 367,704 B without DCE |
| heap per query round | **376 B, never freed**: 1000 rounds of list, open, version, PRIME and close grow `alloc_used()` by 376,000 B |

**Names.** `names.py` finds one name agnodrm shares with mabda: `DRM_IOCTL_VERSION`, an enum member there and a var in
mabda. Both are 0xC0406400, and a compile with both is clean, so a consumer of the gpu and drm bundles together is
unaffected. It shares nothing with `src/` or with prakash, goonj, hisab, ushma, pravash, impetus, ranga, chitra,
sankoch-zlib, selah-core or bayan. L19 (its helpers against sigil) can't arise: no drm compile includes sigil.

**Outcome.** agnodrm's core bundle is the `drm` feature's dependency, and `[lib.drm]` is the core plus
`src/drm.cyr`. The leak is filed as L37 in agnodrm: every query allocates from the bump heap. soorat copies each
result into its caller's allocator.

### 1.5 P6, P7 and P8: the GPU path (`scripts/probes/gpu/`)

**Setup.**
- Device: vendor `0x1002`, device `0x1638`, "AMD Radeon Graphics (RADV RENOIR)", Mesa 26.2.6.
- Stack: wgpu-native v29.0.1.1 under mabda 4.2.0, the folded stdlib bundle.
- Programs are built as Cyrius objects and linked against mabda's own launcher, used in place. `build.sh`:
  ```
  gcc -c …/mabda/deps/wgpu_main.c -I…/deps/wgpu-native/include -Wall -Wextra -Werror -o build/wgpu_main.o
  printf 'object;\n' | cat - src/X.cyr | cycc > build/X.o
  objcopy -L memcpy -L memset -L memchr -L strlen -L strchr -L strstr -L memeq -L atoi -L print_num -L println build/X.o
  gcc build/wgpu_main.o build/X.o …/deps/wgpu-native/lib/libwgpu_native.a -lpthread -ldl -lm -o build/X
  ```
- Run: `sh build.sh && sh run_p6.sh`, `cyrius bench tests/p7_upload.bcyr`, `./build/p7_upload`, `sh run_p8.sh`,
  `sh run_p8_gpu.sh`. Logs are in `build/logs/`, which is tracked.
- Neither the Cyrius sources nor the launcher compile produced any warnings.
- mabda printed its deprecation notice once (strict mode off, and the context was still created):
  `mabda: DEPRECATION - AMD-on-wgpu is deprecated (v4.0.1); use BACKEND_KIND_AMD native.`

#### P6: soorat's WGSL through mabda (`src/p6_wgsl.cyr`)

| Check | Outcome |
|---|---|
| `gpu_shader_module_create`, all nine shaders | **9 / 9 created**: sprite 269 µs, line 66, pbr 862, pbr_skinned 874, shadow 56, ssao 300, bloom 273, postprocess 227, gpu_particles 123. A deliberately broken shader is rejected (`Entry point vs_main at Vertex is invalid`), so validation runs |
| Validation errors | **abort the process**: wgpu-native's default uncaptured-error handler panics, exit 134. There is no error callback in the launcher and no error scope in the public tier, so each failing case ran in its own process |
| `gpu_render_pipeline_create(ctx, m, m, fmt)` | builds only for **ssao** and **postprocess**, the two full-screen shaders. sprite, line, pbr, pbr_skinned and shadow fail with `Location[0] … is not provided by the previous stage outputs` (no vertex buffers). bloom fails with `Unable to find entry point 'fs_main'`, and gpu_particles with `Unable to find entry point 'vs_main'` |
| `rpb_new` + `rpb_vertex_layout(vertex2d_attributes())` + `rpb_build` | the same `Location[0]` failure: **the builder ignores the layout**, as §2.1 read from the code |
| Drawing with the postprocess pipeline | with no bind group: `expects a BindGroup to be set at index 0`. With `gpu_render_pass_bind_texture`: `Number of bindings in bind group descriptor (2) does not match … layout (3)`, because the uniform can't be bound |
| `gpu_compute_dispatch` | returns 99 (`GPU_ERR_OTHER`), as §2.1 says |
| `compute_pipeline_new(device, src, "cs_update", 2)` | **fails**: binding 1 is created as storage, the shader declares a uniform. The older compute path builds storage-only layouts, so it can't build soorat's particle pipeline at all |

**Decision.** §2.1's table holds except for compute, and MB grows by three items:
- **MB4 is "missing", not "partial".** `compute_pipeline_new` can't make a storage + uniform layout.
- **Entry-point names in the pipeline descriptor (MB1).** bloom has three fragment entry points and no
  `fs_main`, postprocess uses `fs_no_bloom`, and shadow has no fragment stage.
- **An error channel (MB1).** An error scope or an uncaptured-error callback, so an invalid shader or pipeline
  returns an error instead of aborting the host application.
- Also, public calls take constants defined only in `@internal` files: buffer usage `WGPU_BUFFER_USAGE_*`,
  `gpu_sampler_create`'s `NATIVE_SAMP_*`, and the pipeline format as a raw `WGPUTextureFormat`. The render
  tier should give them public names.

#### P7: upload cost (`tests/p7_upload.bcyr`, `src/p7_upload.cyr`)

**CPU, two runs.** Averages in µs, with the minimum in brackets. The generator was checked against
hand-computed corners, rotated sprites included.

| Row | Cyrius | Rust 1.2.0 | Cyrius / Rust |
|---|---|---|---|
| `memcpy`, 131,072 B (byte loop) | 211–216 (201) | — | — |
| word-copy loop, 131,072 B | 27.7 (26.0) | — | 7.6× faster than `memcpy` |
| `memset`, 131,072 B | 185–193 | — | — |
| `batch_to_vertices_into_1000` (1,000 sprites into a caller buffer) | 67.6–68.0 (65.5) | 11.97 | **5.7×** |
| the arena-allocating form | 67.0–68.0 | 11.90 | 5.7× |
| `rotated_100` (f64 sin/cos) | 14.9–15.0 | 1.75 | **8.5×** |
| generate, then `memcpy` | 275–276 | — | — |

**GPU, 2,000 frames.**
- `gpu_buffer_write` × 2 (140,000 B) costs a median **9.0 µs**. It hands the pointer straight to
  `wgpuQueueWriteBuffer`, so no Cyrius `memcpy` is on the upload path.
- A whole frame takes a median 172.1 µs with the upload and 143.0 µs without it.
- Reading back matches byte for byte, but `gpu_buffer_read(128000)` takes **2.7 ms**, because it ends in the
  byte-loop `memcpy`.

**Decision.**
- L13 (the byte-loop `memcpy`) doesn't matter on the upload path if vertices are generated straight into the
  upload buffer, which becomes the rule. A stray 128 KB copy would cost about 210 µs, three times the
  generation itself.
- L13 does matter for readback (screenshots, tests): 2.7 ms per 128 KB.
- The loop ratios (5.7× and 8.5×) fall inside §11's 4–10× estimate.

#### P8: frame arena (`src/p8_arena.cyr`, `src/p8_gpu_frame.cyr`)

Each frame builds 232,000 B: 1,000 sprites (64,000 B), their `Vertex2D`s (128,000 B), u16 indices
(12,000 B) and 500 debug lines (28,000 B of `LineVertex`).

| Allocator, 100,000 frames | RSS at frames 1 … 100,000 | Mean frame |
|---|---|---|
| fixed arena (`arena_new(262144)`, reset every frame) | **2,289,664 B at every checkpoint**; `alloc_used` stays 262,216 | 88.8 µs |
| growable arena (starts at 64 KiB) | flat at 2,289,664 B; the chunk chain settles at 259,072 B | — |
| freelist | flat at 425,984 B | 206.6 µs (each block over 4 KiB is an mmap/munmap) |
| global `alloc`, no reset (10,000 frames) | 2.29 MB → 25.4 MB → 233 MB → **2,321,735,680 B**: exactly 232,000 B per frame | 96.6 µs |

The roughly 2 MiB jump at frame 1 is one transparent huge page (THP is `always`).

**A real render loop through mabda is not flat.** `p8_gpu_frame` ran 100,000 frames of arena batches, three
buffer writes, a pass, a textured draw and a wait. RSS went from 96.2 MB to **260.3 MB**, about 1,641 B per
frame:
- **656 B per frame from the Cyrius heap.** `gpu_render_pass_begin` bump-allocates 432 B per call and a
  textured `gpu_render_pass_draw` 224 B. Every other per-frame call allocates 0.
- **About 985 B per frame outside it.** mabda never releases a submitted `WGPUCommandBuffer`, and the
  launcher's 67 function-table slots have no `wgpuCommandBufferRelease`.
- A patched copy of the launcher, built only under `build/`, that releases each command buffer after submit
  brings growth down to the heap rate. That confirms the cause.
- Loops that only wait, or do only CPU work, stay flat at 96.1 MB.
- At 60 fps the two leaks come to about 350 MB per hour (an inference from the per-frame rate).

**Decision.**
- §9.4's frame arena holds: flat and the fastest option.
- A mabda **leak fix joins the render tier**:
  - add a `CommandBufferRelease` launcher slot, released after each submit;
  - stop the per-call bump allocations in pass begin and draw.
  
  This goes into the same single launcher change as MB1–MB5 (§8).

**Filed (2026-11-15).** Both are in mabda's tree:
- `docs/development/issues/2026-11-15-wgpu-render-loop-leaks-command-buffers-and-pass-records.md` (ledger L17);
- `docs/development/issues/2026-11-15-render-tier-for-geometry-consumers.md` (L2–L6, with P6's additions).

### 1.6 P9 and P10: GLB and image decoders (`scripts/probes/assets/`)

Run everything with `scripts/probes/assets/run.sh`. It regenerates the fixtures and the dumps, then compares.
- Rust side: `rust/src/bin/p9_glb.rs`, `p10_codecs.rs` and `p10_compare.rs`.
- Cyrius side: `assets/tests/p9_glb.tcyr`, `p9_mem.tcyr` and `p10_decode.tcyr`, on stdlib bayan 1.11.1 and
  chitra at tag 1.4.1.

#### P9: GLB through bayan

**Method.**
- `p9_glb.rs` copies soorat's `test_support` GLB builders verbatim and adds three more inputs:
  - `rich.glb`: every number form, escape and accessor type the loader reads;
  - `float_stress.glb`: 400 joints carrying 4,000 numbers;
  - **47 malformed or edge variants**.
- It dumps what soorat 1.2.0's `load_gltf_meshes` and `load_gltf_animations` make of each fixture (f32s as
  hex).
- `p9_glb.tcyr` is a loader prototype (885 code lines) on bayan's JSON tree and `load8/16/32`, writing the
  same dump format.
- Rust is compared in shipped release semantics, without overflow checks. The probe crate's own build has
  them on, and is reported where it differs.

**Result.**

| Check | Outcome |
|---|---|
| Crashes, 51 fixtures under `--bounds` | **none** |
| Dumps identical to Rust 1.2.0 | **42 / 51** (40 / 51 against the overflow-checks build) |
| What bayan carries (`rich.glb`, byte for byte) | integer and float tags; exponent forms (`1E0`, `2E+2`, `1.5E-3`); `-0.0`; nested arrays and objects; escapes including a surrogate pair; u8/u16/u32 indices; normalized u8/u16 UVs; i8/u8/i16/u16 rotations; interleaved strides; inverse bind matrices; STEP, LINEAR and CUBICSPLINE; skipped `weights` channels |
| Float vs integer | serde refuses `"count": 3.0` and negative counts. `bayan_json_v_int` silently coerces a float, so the loader must check the tag itself. The prototype does, and its verdicts match |
| JSON → f32, 4,000 numbers | bayan + `f32_from` gives the correctly rounded f64, narrowed, on **4,000 / 4,000**; Rust (serde_json) on 3,959. All 41 misses are among the 2,000 adversarial 20-digit decimals near f32 midpoints, none among the 2,000 shortest round-trip strings. Against the exactly rounded f32: Cyrius 3,947, Rust 3,916 |
| Memory | Through the global bump, never freed: 40,440 B per parse of the 4,780-byte rich JSON, 560,968 B for the 125,560-byte stress JSON. Through `arena_allocator_growable` + `reset_via`: **0 B growth over 1,000 parses**; the stress file chains once to 589,824 B, then stays flat |
| Parse time (wall clock, noisy) | about 0.2–0.7 ms for rich, 5–13 ms for stress |

**The 9 that differ:**
- **bayan refuses, Rust accepts (4):**
  - a duplicate key inside `extras`, and a duplicate unknown key (bayan issue 2026-11-09, open);
  - an integer above i64::MAX in `extras` (bayan issue 2026-11-09, open);
  - objects nested 200 deep in `extras`: bayan caps nesting at 128, while serde skips unknown content at any
    depth. This one is not filed.
- **Rust 1.2.0 panics, so there is no verdict to copy (4):**
  - a POSITION view with `byteStride: 4` (an assert in gltf's `from_slice`);
  - POSITION pointing at accessor 99 (the validation hook indexes `accessors[99]`);
  - a float index componentType (`unreachable!`);
  - an unknown animation target path (`validate()` passes it, then `property()` unwraps it).

  The Cyrius prototype returns an error for each.
- **`float_stress`:** the 41 f32 rows above, where Cyrius is the correctly rounded one.

With overflow checks on, two more inputs panic in Rust: a GLB header length below 12, and an accessor count of
0. Release builds give an error and a skipped primitive instead, which the prototype matches.

**Contradictions with the plan.**
- D6 says "GLB plus embedded buffers", but 1.2.0 also accepts **JSON-text `.gltf`**: `plain.gltf` loads with
  0 meshes and 2 empty images.
- The `gltf` crate also reads **sparse accessors** (seen in its source; not exercised by these fixtures).
- §5 makes glTF accept/reject verdicts class A. That needs ADR 0002 rows for the 6 inputs that panic Rust, and
  for document refusals D6 doesn't list:
  - POSITION without min/max;
  - non-object `extras`;
  - an unknown semantic;
  - any `extensionsRequired`;
  - an invalid interpolation;
  - a primitive mode above 6.
- Joint TRS read from JSON is not class A on adversarial decimals, though it is on shortest round-trip
  output, which is what exporters write.

**Estimate.** A full `src/gltf.cyr` is about 1,100–1,400 lines (an inference): the prototype, plus matrix-joint
decomposition, sparse accessors, the material, texture and camera schema checks, and the Result and struct
output. The Rust side is about 400 lines on top of the `gltf` crate.

**Decision.**
- **D6 holds**: bayan carries everything soorat reads.
- **Widen D6** to JSON-text `.gltf` and sparse accessors.
- ADR 0002 gets these glTF rows:
  - the 4 bayan refusals (the two open bayan issues get soorat as a consumer; the nesting cap is new);
  - the 6 inputs where Rust panics or refuses outside D6's list, which become `SR_ERR_*` in Cyrius;
  - the f32 rows, where Cyrius is correctly rounded.
- The loader parses through a reset arena, not the global heap.

#### P10: chitra vs image

**Fixtures (88).**
- Sizes: 61×37 (gradient, edges, noise), 64×48 (gradient) and 1024² (a photo-like image), each with a
  ground-truth `.source.rgba`.
- `image` can't write palette, sub-byte or Adam7 PNGs. Four are built by hand with stored deflate:
  - 8-bit palette with a tRNS chunk covering 200 of 256 entries;
  - 4-bit palette;
  - 1-bit gray;
  - Adam7 RGBA8 with filters cycled.
- `image`'s JPEG encoder writes **baseline 4:4:4** (h = v = 1 in SOF0), although its doc comment says 4:2:2,
  and takes only L8 and Rgb8. The subsampled 4:2:0 and 4:2:2 q90 files, each with a 180°-rotated partner, come
  from the system `cjpeg` (libjpeg-turbo 3.2.1).

**Result.**
- **PNG and BMP: 49 / 49 bit-identical** between chitra and `image`, and both equal the ground truth. This
  covers 16-bit narrowing, a short tRNS, 32-bit V4-alpha BMP, 8-bit gray BMP and Adam7.
- **JPEG 4:4:4** (q90, q75, q50, gray q90; 19 files): selah's B-img bar passes on **19 / 19**. The worst mean
  excess over `image` is +0.0031, and the worst max excess 0. RGB mean / max error against the source:

| File | image | chitra |
|---|---|---|
| grad 61×37, q90 | 0.744 / 4 | 0.744 / 4 |
| edges, q90 | 5.807 / 37 | 5.799 / 37 |
| noise, q90 | 6.301 / 44 | 6.303 / 44 |
| photo 1024², q90 | 1.681 / 10 | 1.681 / 10 |

- Chitra against `image` directly: 0–7.71 % of pixels differ.
- On 4 files the max |Δ| is 3, so selah's conformance bound K_jpeg = 2 would fail them, e.g. edges q90, pixel
  (56, 31), R channel: 215 vs 218, source 230.
- **Subsampled (10 files): 10 / 10 pass** selah's 180° pair rule. The pair-mean excess ranges from −0.071
  (chitra better, gradient 4:2:0) to +0.015, and chitra against `image` reaches max |Δ| 4.

**Speed and memory.** Wall clock, minimum of 21 runs:

| 1024² decode | image | chitra | ratio |
|---|---|---|---|
| PNG RGBA8 (1.24 MB) | 7.7–10.3 ms | 103–108 ms | about 11–13× |
| JPEG q90 4:4:4 | 4.4–5.0 ms | 39.5–40.1 ms | about 8–9× |

- `chitra_image_decode` grew the global bump by **315 MiB over 42 decodes** of 1024², never freed.
- It also caps images at 16,777,216 pixels (read from the source, not run), where `image` allows up to 512 MiB.
- So the port decodes through `chitra_image_decode_budget_via` with a freeing allocator, as selah does
  (inferred from selah's use).

**Decision.**
- **§6.2's rows hold.** PNG and BMP textures are class A.
- JPEG textures are B-img: mean ≤ Rust + 0.05, max ≤ Rust + 2. **K_jpeg = 2 is not a gate**, because chitra
  and `image` differ by up to 3 on sharp edges, symmetrically against the source.
- No chitra accuracy request is needed. Decode speed is already chitra's open issue of 2026-11-14.
- A texture's decode memory goes through a freeing allocator.
- The 16.7 Mpx cap is an ADR 0002 row: soorat 1.2.0 allows larger images up to the device limit.

## 2. M1: foundation (parts a–d and b2, 2026-11-15; M1 complete)

Same dev box and toolchain as §1. Re-run: `cyrius test --bounds tests/parity.tcyr` (the replay),
`python3 -I -B scripts/oracle/validate.py .` (the independent re-derivation), `taskset -c 2 cyrius bench`.

### 2.1 Parity

| Module | Rows | Classes | Result |
|---|---|---|---|
| `math` | 1,436 | A (since ADR 0003: the correct value) | **all 1,436 bit-identical to the correct value** (2026-11-18, Part 0b). Before: 287 identical to Rust, 1,149 accepted (E) |
| `color` | 3,439 | A (since ADR 0003: the correct value) | **all 3,439 bit-identical to the correct value** (2026-11-18, Part 0c): the 3,397 recorded rows and 42 emitted for the exact path. Before: all identical to Rust, which was wrong on 239 of them (classes A, B) |
| `lights` | 1,077 | A (since ADR 0003: the correct value) | **all 1,077 bit-identical to the correct value** (2026-11-18, Part 0c): the 1,066 recorded rows and 11 emitted. Before: 1,038 identical to Rust; the 28 spot rows where glibc's `cosf` misrounds (28 of 2,016 cosines, 1.4 %) through `lights.cr.tsv` |
| `lod` | 770 | A | all identical, thresholds ± 1 ulp and NaN included |
| `color_optics` | 1,755 (+ 7 pending) | A (since ADR 0003: the correct value) | **all 1,755 active rows bit-identical to the correct value** (2026-11-19, Part 0c): the 1,704 recorded rows and 58 emitted, replayed by tests/parity_features.tcyr (the `optics` feature). The 7 pending rows wait on prakash (ADR 0002 #36). In 5, prakash's green exponent above 6,600 K, −0.07551484937 where Tanner Helland's fit has −0.0755148492, makes the green 1 ulp low (ledger L26); 3 of those are recorded inputs, which Rust also had wrong. In 2 near-ties, prakash's f64 is 1 ulp from the f32 midpoint that is its correct value (L27). Before: all 1,704 identical to Rust (prakash 1.2.0 and 2.15.2 agree after narrowing) |
| `json` | 177 (+ 3 pending) | A | every serde_json document of a colour grid, and 25 hand-written ones (field order, array form, extra, missing and duplicated fields, null, strings, signed zeros, exponents, f32 and f64 overflow, trailing text), decode to Rust's bits or are refused as serde_json refuses them. Three are rows of their own, pending: the integer `-0`, an integer above `i64::MAX`, a duplicated unknown field (bayan's open issues; ADR 0002 #19) |
| `tables` | 5,259 | A (since ADR 0003: the correct value) | **all 5,259 bit-identical to the correct value** (2026-11-19, Part 0c): the 5,215 recorded rows and 44 emitted. Rust was wrong on 3,255 sRGB rows (up to 7 ulp) and on 214 of the decode table's 256 entries (ADR 0002 #35); its f16 conversions are right. Before: class C against `tables.cr.tsv`, which kept Rust's f32 constants |
| `layout` | 19 | A | all identical, measured on the compiled structs (`tests/layout_probe.cyr`) |
| `constants` | 9 of 18 | A | identical; the other 9 arrive with their modules |

**`math` against the correct value (ADR 0003, 2026-11-18).** `validate.py`'s `math_reference` derives every output exactly (rational arithmetic, each output z or z / √W with z and W rational, rounded once to f32 by integer arithmetic). Its rounding was checked on 23,015 values with a known f32 (f64 values across every binade, the subnormals, exact midpoints, the overflow threshold) and on √1 … √2999. Against it:

| Function | Rows | Outputs | Rust 1.2.0 wrong: rows | outputs | worst (ulp) | The port (f64, rounded once) wrong |
|---|---|---|---|---|---|---|
| `mul_mat4` | 200 | 3,200 | 200 | 1,593 | 796 | 0 |
| `look_at` | 203 | 3,248 | 200 | 1,240 | 254 | 0 |
| `compose_trs` | 200 | 3,200 | 200 | 709 | 160 | 0 |
| `normal_to_basis` | 206 | 1,236 | 171 | 393 | all zeros (1e30 input) | 0 |
| `cross` | 200 | 600 | 147 | 216 | 76 | 0 |
| `normalize3` | 206 | 618 | 124 | 208 | all zeros (1e30 input) | 0 |
| `perspective_90` | 201 | 3,216 | 107 | 134 | 1 | 0 |
| `flatten_mat4` | 20 | 320 | 0 | 0 | 0 | 0 |
| **total** | **1,436** | **15,638** | **1,149** | **4,493** | | **0** |

Rust's defects are ADR 0002 #32. The two gross ones are f32 overflow: x² of 1e30 is ∞ in f32, so the length is ∞ and every component divides to 0.

**`color` against the correct value (ADR 0003, 2026-11-18).** `validate.py`'s `color_reference` derives each
output exactly, as `math_reference` does, with Rec. 709's exact luma weights (ADR 0003's constants rule). Against it:

| Function | Rows | Rust 1.2.0 wrong: rows | outputs | worst | The port before → after |
|---|---|---|---|---|---|
| `to_rgba8` | 259 | 97 | 254 bytes | 1 (byte) | Rust's sequence → exact f64 scale, half away from zero |
| `luminance` | 205 | 71 | 71 | 2 ulp | Rust's sequence → `_sr_cr_sum_f32`, (2126·r + 7152·g + 722·b) / 10,000 |
| `lerp` | 208 | 71 | 88 | 4 ulp | Rust's sequence → `_sr_cr_sum_f32` |
| `from_rgba8`, `from_hex`, `to_wgpu`, heat map, signed map, default | 2,725 | 0 | 0 | 0 | unchanged: exact in f32 |

**Why f64 alone isn't enough.** Rust's formulas evaluated in f64 and rounded once are right on every recorded
`color` row. Beyond them, on 100,000 random colours in [0, 1], f64 luminance missed the correct value 3 times. Each
miss was an **exact tie**: Rec. 709's weights over 10,000 make (2126·r + 7152·g + 722·b) / 10,000 land exactly on an
f32 midpoint, and the f64 weights' error rounds it the wrong way. `src/crsum.cyr`'s `_sr_cr_sum_f32` settles those
cases exactly. The 42 emitted rows (`ADR 0003:` notes) pin its exact path: 6 luminance ties and 3 negated, 4
near-ties, the lerp ties at t = ½ and ¼, cancellations, signed zeros, subnormals, the largest f32 and special values.
Over the same random tests, `math`'s functions (20,000 inputs each, 5,000 for `mul_mat4`) and `lerp` (50,000) showed
no miss. So their f64 methods are measured correct, not proven: an exact value within about 2^-29 ulp of a midpoint
could still round wrong. `compose_trs` is now proven (Part 0c's `animation` bite, §4.4): two-phase, with exact
TwoProduct terms where its bound can't decide.

**`color_optics` against the correct value (ADR 0003, 2026-11-19).** `validate.py`'s `color_optics_reference`
evaluates prakash's conversions exactly:
- Tanner Helland's fit, with his published coefficients, at t = kelvin / 100 exactly, in decimal at a precision
  raised until both roundings are decided;
- the wavelength approximation in rational arithmetic, with 0.3 and 0.7 exact.

By ADR 0003's composition rule, each channel rounds to f64 (prakash's `Rgb`) and is then narrowed by `from_prakash`.
Rounding once to f32 gives the same output on all 1,704 recorded rows. The two differ on 4 emitted near-ties, which
were built to test the rule.

| Function | Rows (recorded + emitted) | Rust 1.2.0 wrong | The port |
|---|---|---|---|
| `from_temperature` | 511 + 20 | 3: green 1 ulp low at 13,600, 19,600 and 34,700 K, from prakash's green exponent (L26) | right on 525; 6 pending (5 on L26, 1 on L27) |
| `from_wavelength` | 948 + 35 | 0 | right on 982; 1 pending (L27) |
| `from_prakash` | 205 + 3 | 0 | right on all 208 |
| `to_prakash` | 40 | 0 | right on all 40 |

The 58 emitted rows (`ADR 0003:` notes) are:
- `from_prakash` at f32 midpoints (ties to even both ways), subnormal ties and the clamp's edges;
- the f64 neighbours of every branch and clamp edge, at 1,000, 1,900, 6,600 and 40,000 K and at 380, 420, 440, 490,
  510, 580, 645, 700 and 780 nm;
- two exact f32-midpoint ties on each of the wavelength's 7 linear pieces, where prakash's arithmetic is exact or
  nearly so; it gets all 14 right;
- near-ties on each of the fit's 4 branches and on the wavelength's one quadratic piece, red times its fall-off
  below 420 nm.

**Class E, by function** (before ADR 0003; `validate.py`): f64-once differs from Rust's f32 on `mul_mat4` and
`compose_trs` 100 %, `look_at` 98.5 %, `normal_to_basis` 83.0 %, `cross` 73.5 %, `normalize3` 60.2 %, `perspective_90`
53.2 % of their rows. The port reproduces the f64-once value on every one, so the corpus pins D4 rule b exactly (§5).

### 2.2 Speed

`taskset -c 2 cyrius bench`, 10⁶ calls per bench, in ns per call. The Rust column is the 1.2.0 release run.

| Bench | Rust | Cyrius | Ratio | Plan §11 |
|---|---|---|---|---|
| `color/from_hex` | 1.36 | 19.98 | 14.7× | 10–50× |
| `color/from_rgba8` | 3.30 | 15.70 | 4.76× | 10–50× |
| `color/lerp` | 1.05 | 38.92 → **83** (correctly rounded, ADR 0002 #33) | 36.9× → **79×** | 10–50×: **missed** since Part 0c |
| `color/luminance` | 0.76 | 11.07 → **29** (correctly rounded, ADR 0002 #33) | 14.5× → **38×** | 10–50× |
| `color/to_array` | 0.52 | 4.91 | 9.47× | 10–50× |
| `vertex/bytemuck_cast_100` | 0.77 | 1.28 (`vertex/byte_view_100`) | 1.67× | — |

The Rust numbers are sub-nanosecond because criterion's loop inlines each call; a bare Cyrius call costs about 3 ns
(`noop`). Every ratio is within or below §11's band.

**Two wins, measured on the same box in the same session:**
- **Colour arithmetic in one typed helper per formula.** Each ganita `f32` op is a call, so `lerp` made 12. A helper
  with `: f32` parameters does the same native single-precision operations in one call per component: `lerp`
  75 → 37 ns (−51 %), `luminance` 20 → 11 (−45 %), `to_array` 11 → 5 (−55 %), `from_rgba8` 27 → 15 (−44 %),
  `from_hex` 30 → 19 (−37 %). All 3,397 rows stay identical.
- **Straight-line f64 matrices.** The loop form of `mul_mat4` widened each input four times: 294 ns; unrolled, 115
  (−61 %). Locals instead of in-memory f64 triples: `look_at` 116 → 75 (−35 %), `compose_trs` 59 → 46,
  `normalize3` 29 → 17, `normal_to_basis` 66 → 57. Every row stays bit-identical. `mul_mat4` stays at about 120 ns,
  which looks like the compiler's code for 48 f64 locals: a performance item for M4, whose shadow benches call it.

One full run read about 2× slow on everything, `noop` included (3 → 6 ns). Two repeat runs agreed with the earlier
numbers, so it was the machine's state; `bench-history.csv` keeps that run, and the record uses the later one. It
happened again at part d (the files after the first ran 2× slow), and again two full repeat runs agreed with the
per-file numbers. The box changes clock state (`cpu MHz` near 4 GHz when boosting), so **a run is accepted only
when a repeat agrees**, and the history keeps the outliers.

**Part d's extras** (no Rust bench: `environment` keeps these crate-private):

| Bench | Cyrius | What dominates |
|---|---|---|
| `tables/f16_to_f32` | 6.6–13 ns | bit manipulation and a call |
| `tables/f32_to_f16` | 12.5–25 ns | the rounding branch |
| `tables/srgb8_decode` | 3.5–7 ns | a table load |
| `tables/srgb_to_linear`, `linear_to_srgb` | 202–285 ns | **ganita's correctly rounded `pow`: 271 ns of 283**, measured alone |

The ranges are the box's clock states. A plain f64 `exp(y · ln x)` takes 49 ns but is not correctly rounded, and
x87 `exp`/`ln` differ across targets (§1.4). Nothing in M1 calls sRGB in a loop. M4's face encoding does, three
times per texel, which is about 1.2 s for six 512² faces. So M4 decides between an exhaustively checked fast `pow`
on the sRGB domain (about 3·10⁷ f32 inputs to decode, 8·10⁷ to encode) and a quantized encode by threshold search, which gives Rust's
bytes without calling `pow` at all.

**Part b2's extras** (no Rust bench), ns or µs per call:

| Bench | Cyrius |
|---|---|
| `color_optics/from_prakash` | 23 ns |
| `color_optics/from_wavelength` | 61 ns |
| `color_optics/from_temperature` | 458 ns (prakash's `pow` and `ln`) |
| `json/color_from_json` | 2.11 µs (bayan's value tree on a reset arena) |
| `json/color_to_json` | 3.90 µs (four Grisu2 conversions) |

These run at setup, not per frame. The first full run of the three read slow again; the next two agreed.

### 2.3 What M1 taught (rules for the next parts)

- **An `include` of a file that declares an `enum` must come before the first top-level statement.**
  tests/parity.tcyr includes the library first.
- **Assigning an integer to an f32 struct field warns under `--bounds`** ("keeps its integer bits"), so f32 fields
  are written with `store32` at their offsets (`SrColor`, the lights).
- **ganita's `f32_clamp` turns −0 into +0**; Rust's `clamp` keeps −0. `heat_map(−0)` would have lost its sign bit,
  so src/mathx.cyr has Rust's clamp (`_sr_clamp32`), and its round (half away from zero) and `as u8`.
- **Class B can't see a sign-of-zero slip**: −0 and +0 sit at the same point of the ordered line. Rows expected
  at 0 ulp were also run with B held to exact bits.
- **Constants that are arrays** (`IDENTITY_MAT4`, the `Color` constants) are pointers to static arrays filled at
  load (`var SR_COLOR_WHITE = &_sr_color_consts;`). A library's top-level code runs before the program's
  `alloc_init`, so they can't use `alloc`.
- **There is no `offsetof`.** The layouts are measured with P1's marker technique, in generated code
  (`scripts/oracle/gen_layout.py`).
- **An integer literal passed to an `: f32` parameter warns under `--bounds`**, as a field assignment does. Pass the
  bits through a variable (`var f255 = 0x437F0000;`), as the modules' named constants already do.
- **A static table is generated code**: `scripts/oracle/gen_tables.py` writes the decode table as `store32` lines
  run once at load. Cyrius has no array initializer.
- **An optional dependency is a profile, not an `#ifdef`.** Its code is a file outside `[lib]` that includes the
  dependency, a `[lib.<feature>]` profile bundles it, and the tests that need it include it (ranga's `spectral`).
  A replay of its rows gets its own harness (`_par_skip`), so the core replay compiles as a consumer without the
  feature does.
- **Measure what a stdlib leaf costs before making it a production dependency.** bayan's unicode tables survive
  dead-code elimination: adding bayan to `[deps] stdlib` took the smoke binary from 49,072 to 421,264 bytes, though
  nothing called it. So serde is the `[lib.serde]` profile, and bayan a test leaf.
- **`fn f(): Option` returns `Some(v)` or `None()`**; the caller binds both halves (`var t, v = f(…)`), as for a
  Result.

## 3. M2: 2D (parts a and b, 2026-11-15; M2 complete)

### 3.1 Parity

| Module | Rows | Classes | Result |
|---|---|---|---|
| `sprite` | 653 | A | **against the correct value since ADR 0003 (Part 0c, 2026-11-20; below)**: all 653 identical. At M2 the 638 Rust rows were identical but for one rotated batch where glibc's `sinf`/`cosf` misround (`sprite.cr.tsv`, now folded in). Batches of 16,382, 16,383, 16,384 and 16,483 sprites (u16) and 16,384 and 70,000 (u32) match as FNV-1a digests of the vertex and index bytes, so the truncation at 16,383 is Rust's |
| `text` | 492 | A | **against the correct value since ADR 0003 (Part 0c, 2026-12-01; below)**: glyph rectangles for every code point 0–300 and unusual fonts (zero atlas, zero columns, saturating cells), the sprites of 48 text batches (ASCII, spaces, empty, multi-byte UTF-8, control characters; scales including NaN) and 30 UI panels, and 13 emitted rows: all identical |
| `debug` | 163 | A | **against the correct value since ADR 0003 (Part 0c, 2026-12-01; below)**: lines, boxes, grids (NaN and −0 edges), circles, spheres and capsules from 0 to 100 segments, and 12 emitted rows: all identical. At M2 the Rust rows were identical but for one circle where glibc's `sinf`/`cosf` misround (`debug.cr.tsv`, now folded in) |
| `debug_collider` | 60 | A | each impetus shape kind, with f64 dimensions that don't fit f32, **against the correct value since ADR 0003 (below)**: all identical, replayed by `tests/parity_features.tcyr` |
| `json` | + 117 | A | `UvRect` and `Sprite`: serde_json's documents, and hand-written ones for serde's u64 / i32 rules (negative, float and out-of-range integers), the array forms and nested arrays; one bayan row pending (a `texture_id` above i64::MAX) |

**`sprite` against the correct value (ADR 0003, 2026-11-20).** `validate.py`'s `sprite_reference` gives every
coordinate, UV and quad position its exact value rounded once. The quads' sin and cos are decimal, at a precision
raised until each rounding is decided (`quad_positions_ref`). Zeros take IEEE 754's signs on the formula's
operations; a rotation of ±0 takes (0, 1), as Rust's code does. Against it, Rust 1.2.0 (ADR 0002 #37):

| Function | Rows | Rust wrong | Worst |
|---|---|---|---|
| `batch_to_vertices`, `_u32` | 60 (9,280 positions) | 649 positions in 50 batches | 53 ulp, where a corner's terms cancel |
| `Sprite::center` | 204 | 1 | 1 ulp: w/2 rounded first, an odd subnormal w making it a tie |
| `from_pixel_rect`, `bounds`, `corners`, `default`, `sort_by_z`, the digests | 374 | 0 | — |

The 15 emitted rows add:
- `from_pixel_rect` quotients whose f64 is exactly an f32 midpoint, one of each kind, which narrowing gets wrong half
  the time;
- `center` at odd subnormal widths;
- rotation-0 sums that Rust rounds twice (x = 1 beside a width of 2^30 comes out 0);
- corners that cancel at rotations down to 2^-149;
- rotations past crmath's 2^20 switch, up to the largest f32;
- special values, and subnormal and overflowing sizes;
- probe P16a's near-ties (§1.11).

The port is identical on all 653 rows. A mutation check confirms the rows' reach. Without the accurate path, 4
recorded batches fail, as do the cancelling and near-tie rows. Without `from_pixel_rect`'s midpoint test, its 2
emitted rows fail. With Rust's `center`, 3 rows fail.

**`text` against the correct value (ADR 0003, 2026-12-01).** `validate.py`'s `text_reference` gives a glyph's size
glyph_width·scale and its x as x + i·glyph_width·scale, each exact and rounded once, with IEEE 754's zero signs. Its
UVs come from the integer cell over the atlas size. Rust 1.2.0 rounds up to four times on the way
(`glyph_width as f32 * scale`, then `x + i as f32 * char_w`), yet it is right on all 479 recorded rows: their fonts
and scales never meet a rounding that differs. The 13 emitted rows show where it does not (ADR 0002 #38):

| Emitted rows | What Rust's f32 sequence gives |
|---|---|
| 3 lines of 40 glyphs from a seeded search over fonts, scales and x | 29 positions 1 ulp off |
| 2 widths that overflow f32 (2^30 at 1e30, 2 at 3e38) | the first glyph's x is 0·∞ = NaN; its exact value is x |
| 2 glyph widths above 2^31 whose product with the scale rounds in f64 to an f32 midpoint | wrong; a single f64 product, narrowed, is wrong too |
| 4 signed-zero cases of x and scale | right |
| 2 `glyph_uv` cells whose quotient's f64 is an f32 midpoint (as `from_pixel_rect`'s rows, #37) | `u_min` and `u_max` wrong in both, 4 outputs: Rust's `from_pixel_rect`; the port's division settles them |

The port (`_sr_text_pos`) rounds x + n·scale once through `src/crsum.cyr`, with n = i·glyph_width split into 29-bit
limbs above 2^29. It is identical on all 492 rows. With Rust's f32 sequence put back, 6 rows fail. With a single f64
product in place of the limbs, the 2 limb rows fail. Laying out a 40-character line costs 4.25 → 5.38 µs (the new extra
`text/draw_text_40`; Rust has no text bench). The difference is the exact sum, about 28 ns a glyph.

**`debug` and `debug_collider` against the correct value (ADR 0003, 2026-12-01).** `validate.py`'s `debug_reference`
takes circle angle i of n as exactly 2πi/n: TAU is 2π, by the constants rule. A vertex is c + r·cos or c + r·sin,
rounded once:
- rational where Niven's theorem allows (0, ±1/2, ±1, an exact zero as +0);
- elsewhere from decimal, at a precision raised until the rounding is decided.

A grid's count is the exact ceil(half_extent / spacing). The collider's f64 dimensions combine with the position
exactly. Rust 1.2.0 (ADR 0002 #39):

| Function | Rows | Rust wrong | Worst |
|---|---|---|---|
| `wire_circle`, `wire_sphere`, `wire_capsule` | 118 | 36 rows, 1,065 outputs | 901 differences of 1 ulp in both modules; its circles never close (sin of f32 2π is 1.7·10^-7), 1.7·10^23 off at radius 10^30 |
| `collider` | 60 | 17 rows, 295 outputs | 18 ulp: the f64 dimension narrowed before the sum |
| `line`, `wire_box`, `grid` | 33 | 0 | — |

The 12 emitted rows add:
- probe P18's 4 near-ties (§1.13);
- 5 circles and a sphere whose Niven vertices fall exactly on f32 midpoints, with the even neighbour on either side;
- 3 grids: 0.3 / 0.1 and 0.6 / 0.2, where Rust's f32 quotient rounds onto 3 and the exact count is 4, and an exact 3.

Rust's f32 sequence gets 1,220 of the emitted circle outputs wrong. The port is identical on all 223 rows. A mutation
check fails 2 near-tie rows without the accurate path, the 2 opposite-parity Niven rows without the exact path, and
both grid rows with Rust's count.

### 3.2 Speed (`taskset -c 2 cyrius bench`; two runs agreed)

| Bench | Rust | Cyrius | Ratio | Plan §11 |
|---|---|---|---|---|
| `sprite/create` | 2.39 ns | 36.3 ns | 15.2× | 10–50× |
| `sprite/create_full_builder` | 3.54 ns | 42.8 ns | 12.1× | 10–50× |
| `sprite/center_bounds` | 0.25 ns | 29.8 ns | 117× | 10–50× |
| `sprite/batch_push_100` | 837 ns | 4.74 µs | 5.66× | 4–10× |
| `sprite/batch_push_100_prealloc` | 841 ns | 4.66 µs | 5.54× | 4–10× |
| `sprite/batch_sort_100` | 73.6 ns | 300 ns | 4.08× | 4–10× |
| `sprite/batch_push_1000` | 8.31 µs | 47.8 µs | 5.75× | 4–10× |
| `sprite/batch_sort_1000` | 566 ns | 3.28 µs | 5.80× | 4–10× |
| `vertex/quad_generation_100` | 634 ns | 5.55 µs | 8.76× | 4–10× |

- `center_bounds` is outside the band. Rust's 0.25 ns for two calls is less than a cycle, so criterion's loop has
  hoisted the work out; the Cyrius figure is two calls of real work.
- Both sort benches re-sort a sorted batch after their first iteration, and Rust's sort is adaptive. The port's
  sorted-input check gives the same behaviour: one pass, no scratch.
- **Part b's twins**, after the work below:

  | Bench | Rust | Cyrius | Ratio | Plan §11 |
  |---|---|---|---|---|
  | `pipeline/batch_to_vertices_100` | 1.19 µs | 9.40 µs | 7.91× | 4–10× |
  | `pipeline/batch_to_vertices_1000` | 11.9 µs | 93.1 µs | 7.82× | 4–10× |
  | `pipeline/batch_to_vertices_rotated_100` | 1.75 µs | 17.9 µs | 10.2× | 4–10× |
  | `pipeline/batch_to_vertices_into_1000` | 12.0 µs | 92.6 µs | 7.73× | 4–10× |
  | `debug_draw/wire_box_100` | 3.01 µs | 23.8 µs | 7.92× | 4–10× |
  | `debug_draw/wire_sphere_100` | 24.2 µs | 153 µs | 6.35× | 4–10× |
  | `debug_draw/grid_10x10` | 83.2 ns | 933 ns | 11.2× | 4–10× |

- **Debug geometry, first cut against final.** Writing a line's two vertices inline (one call per line, not four):
  `wire_box_100` 52.5 → 23.6 µs, `grid_10x10` 2.13 → 0.93 µs. Caching a circle's `sin`/`cos` table for its segment
  count (the values it would compute; module state, as the JSON arena), plus one typed call for a segment's 8 points:
  `wire_sphere_100` 566 → 153 µs. Every row stays identical.
- A rotated sprite costs about 83 ns more than an unrotated one: correctly rounded `sin` and `cos`, about 40 ns each.
- **Part 0c (2026-12-01), the correctly rounded debug geometry** (§3.1, ADR 0002 #39), `taskset -c 6 cyrius bench`:
  `wire_sphere_100` 152 → 207 µs (8.6× Rust), `grid_10x10` 931 → 886 ns (10.7×; it was 10.9×), `wire_box_100`
  unchanged. Each angle's two products and error bounds are shared by its coordinates, the fast check is inline, and
  the angle table (sin, cos and Niven flags) is cached for the segment count, as before. A grid's i·spacing is exact in
  f64 below 2^29, so one narrowing places it.
- **Part 0c (2026-11-20), the correctly rounded quads** (§3.1, ADR 0002 #37). `taskset -c 4 cyrius bench`. These
  benches agreed within 1.3 % across every run and core (4, 6, 10, 14). The full suite was first recorded clean on
  2026-12-01 (`73ee854+wip`, with the `text` bite): 5.64, 57.2, 16.83 and 58.1 µs.

  | Bench | Rust | Before | After | Ratio | Plan §11 |
  |---|---|---|---|---|---|
  | `pipeline/batch_to_vertices_100` | 1.19 µs | 8.89 µs | 5.81 µs | 4.88× | 4–10× |
  | `pipeline/batch_to_vertices_1000` | 11.9 µs | 90.0 µs | 58.3 µs | 4.90× | 4–10× |
  | `pipeline/batch_to_vertices_rotated_100` | 1.75 µs | 17.4 µs | 17.2 µs | 9.83× | 4–10× |
  | `pipeline/batch_to_vertices_into_1000` | 12.0 µs | 89.6 µs | 59.0 µs | 4.93× | 4–10× |

  - A zero rotation is x itself or one f32 addition, faster than the port's old f32 sequence.
  - **A rotated sprite**, as first written, cost 36.6 µs per 100 sprites. Four steps brought it to 17.2:
    - crmath's correctly rounded sin and cos (236 ns a pair) gave way to its fast evaluation from one reduction
      (200 ns), then to the plain-f64 table kernel (82 ns), which P17 checked (§1.12);
    - each sprite's four products and two error bounds are computed once and shared by its corners;
    - the eight positions are unrolled;
    - sign flips are inline XORs, not calls.

### 3.3 What part a taught

- **A pointer stored past a header must be freed at the header.** The sort's keys array is `block + 8` (the first
  word records its capacity), and `SrSpriteBatch_drop` first freed the inner pointer. The unit tests passed (nothing
  allocated after the bad free); the golden replay, which builds and drops hundreds of batches, crashed.
- **A test's byte length is the test's to get right.** `"é A€"` is 7 bytes; given 6, the decoder correctly read the
  truncated `€` as U+FFFD, a fourth glyph.
- **A cache can be a parity-neutral speed-up** when it returns exactly the values it replaces: the circle's trig
  table changed no golden row.

## 4. M3: geometry and animation (parts a–c, 2026-11-15; M3 complete)

### 4.1 Parity

| Module | Rows | Classes | Result |
|---|---|---|---|
| `primitives` | 35 | A | **against the correct value since ADR 0003 (Part 0c, 2026-12-01; below)**: the cube, spheres from 0 × 0 (clamped to 3 × 2) to 64 × 32, planes, cylinders up to 100 segments, and 7 emitted rows: all identical. At M3, 23 rows differed from Rust's f32 and matched the f64-once value (`primitives.e.tsv`, now retired) |
| `viz` | 654 | A | **against the correct value since ADR 0003 (Part 0c, 2026-12-01; below)**: the normalizations, `finite_min_max`, the grid checks, the colour maps, `with_alpha`, `lattice_indices`, the heatmaps and the height fields (non-finite heights, zero spacing, single rows), with 55 emitted rows: all identical. At M3, 8 rows differed from Rust's f32 and matched the f64-once value (`viz.e.tsv`, now retired) |
| `terrain` | 17 | A | **against the correct value since ADR 0003 (Part 0c, 2026-12-01; below)**: the default, `flat_heightmap`, and six terrains (0 × 5 to 32 × 32, a short height map, a NaN height) with 7 emitted rows: all identical. At M3, 5 rows were class E (`terrain.e.tsv`, now retired) |

How far Rust's f32 sits from the f64-once value on the 36 class-E rows:

| Function | Values that differ | Largest difference |
|---|---|---|
| `sphere` | 10,954 of 39,996 (27.4 %) | 33 ulp where \|v\| ≥ 1e-6, plus 770 values below 1e-6; 2.7e-7 absolute |
| `cylinder` | 2,186 of 12,096 (18.1 %) | 70 ulp where \|v\| ≥ 1e-6, plus 76 values below 1e-6; 3.7e-7 absolute |
| `plane` | 150 of 2,076 (7.2 %) | 3 ulp |
| `xz_heatmap_mesh` | 498 of 13,536 (3.7 %) | 1 ulp |
| `heightfield_mesh` | 122 of 1,200 (10.2 %) | 2 ulp |
| `generate_terrain` | 1,394 of 15,396 (9.1 %) | 2 ulp |

- The tessellation differences are the ones §7 predicted: Rust rounds the angle `(i / n) · τ` to f32 before `sin`
  and `cos`.
- The height-field normals (§7's open row) are within 2 ulp in f32. They are f64 under D4(b), the same rule as
  every other mesh: one formula, and the terrain twins stay inside §11's band.
- **The f64 `sin` and `cos` agree with glibc's once narrowed.** No geometry row needed a correctly rounded side
  table.

**`primitives` against the correct value (ADR 0003, 2026-12-01).** `validate.py`'s `primitives_reference` takes π
exactly (the constants rule). The sphere's ring y sits at φ = π·y/rings and its column x at θ = 2π·x/segments, and the
cylinder's angle i at 2π·i/segments. Each normal, position and UV is rounded once:
- sin and cos are rational where Niven's theorem allows, and decimal elsewhere;
- the sphere's products sin φ·cos θ come from decimal at a precision raised until decided. A rational product of
  irrational factors, such as sin 18°·cos 36° = 1/4, is a short dyadic, never an f32 midpoint.

Rust 1.2.0 (ADR 0002 #40):

| Function | Rows | Rust wrong | The class-E port wrong |
|---|---|---|---|
| `sphere` | 10 | all 10, 12,704 of 39,996 outputs (exact zeros missed by up to 8.7·10^-8) | 13,506 |
| `cylinder` | 10 | all 10, 2,596 of 12,096 | 2,620 |
| `plane` | 7 | 3, 150 outputs by up to 3 ulp | 0 |
| `cube` | 1 | 0 | 0 |

The port now gives the exact rounding:
- the plane's coordinates and every UV are integer quotients (`_sr_uv_div`);
- the cylinder's values are `debug_geom`'s `_sr_circ_pos`;
- the sphere's normals are `_sr_trig_prod`, two-phase, and each position is half its normal, exactly.

The 7 emitted rows are probe P19's `sphere(37, 64)` (§1.14), `sphere(10, 10)` with its exact 1/4, Niven-rich spheres
and cylinders of 12 and 6, and `plane(33)`. Rust's f32 path gets about a third of their outputs wrong. The port is
identical on all 35 rows. No row needs the sphere product's accurate path: a mutation check without it passes, since
the f64 product narrows right even at P19's near-ties.

**`viz` against the correct value (ADR 0003, 2026-12-01).** `validate.py`'s `viz_reference` takes each normalization's
quotient exactly (Fractions), rounds it once and clamps it. `unit_t`'s guard compares the exact range with
f64::EPSILON. Infinite bounds follow IEEE 754 on the exact terms. The heatmap's edges are o + i·d and o + (i + 1)·d,
its UVs i/n, each rounded once. Rust 1.2.0 (ADR 0002 #41):

| Function | Rows | Rust wrong | The previous port wrong |
|---|---|---|---|
| `unit_t` | 178 | 11 of the 18 emitted: P20's 4; the guard at 2^-52 + 2^-1074; 5 with a range or v − min past f64's largest (0, NaN or 0 where t is 1/2, 2/3, or an f32 midpoint ± 2^-2098); and a finite v − min over +∞ (NaN, not +0) | the same 11 |
| `signed_t`, `magnitude_t` | 171, 169 | the 8 emitted P20 rows each | the same 16 |
| `xz_heatmap_mesh` | 11 | 6: 3 recorded (498 of 15,294 outputs) and 3 emitted (196 of 7,632) | the 2 emitted tie rows (8 outputs) |
| the rest | 106 | 0 | 0 |

Rust's heatmap cells need not share their edges: on the recorded 16 × 16 grid, 112 cells end at an x that is not the
next cell's start. The port now rounds once, everywhere:
- `_sr_viz_t` takes an f64 quotient with a proven bound. Where the interval holds an f32 midpoint, it steps the
  candidate by the exact sign of (a − b) − m·(c − b), from a fixed-point accumulator over the whole f64 range
  (`src/crsum.cyr`, 134 limbs of 32 bits in units of 2^-2148);
- the heatmap's edges are `_sr_text_pos`'s exact sums, its UVs `_sr_uv_div`.

There is no remaining gap: the method is bit for bit everywhere, with no plan §5 bound. The 43 emitted rows are P20's 20
(§1.15), 18 hand-built normalizations, and 5 heatmaps:
- the normalizations: the guard, overflowing ranges, a range of 2^1024 with t an f32 midpoint ± 2^-2098, infinite
  bounds, and signed zeros;
- the heatmaps: an edge 2^-55 past an f32 midpoint on each axis, signed zeros, infinite steps, and UVs i/7 and i/3.

Mutation checks:
- without the exact path, 21 rows fail;
- with the f64 range in the guard, 1 fails;
- with a single f64 edge, the 2 tie rows fail;
- with a partial product one bit low in the accumulator, 7 fail.

A subnormal input changes no viz comparison except by its sign, since the guard keeps the range above 2^-52. So
`tests/viz.tcyr` signs products of subnormals directly; a subnormal's exponent off by one crashes it.

**Height fields and terrain against the correct value (ADR 0003, 2026-12-01).** `validate.py`'s `heightfield_ref`
and `terrain_ref` round each output once from its exact value:
- the positions o + i·d, and for the terrain −world/2 + i·world/cells;
- the slopes over the exact heights and the exact span k·d, the guard on that span (f32::EPSILON as declared);
- the normal components c/√(1 + s² + s'²), by `_out`;
- the UVs i/(n − 1).

`generate_terrain`'s `HeightField` (−world·0.5, world/cells in f32) and its f32 heights h·scale are its own
intermediates, so its formula is exact end to end. Rust 1.2.0 (ADR 0002 #42):

| Function | Rows | Rust wrong | The previous port wrong |
|---|---|---|---|
| `heightfield_mesh` | 19 | 5 of 7 recorded (122 of 1,212 outputs), 6 of 12 emitted | 6 emitted (11 outputs) |
| `generate_terrain` | 13 | 5 of 6 recorded (1,744 of 15,396), 5 of 7 emitted | 2 recorded (951), 3 emitted |
| `TerrainConfig::default`, `flat_heightmap` | 4 | 0 | 0 |

Rust's f32 normals break where the height difference or a slope's square overflows f32: (NaN, 0, 0) and (0, 0, 0),
for (1, 1.5·10^-39, 0) and (1, 5.4·10^-20, 0). A 7-cell terrain over 1 unit puts vertex 3 at Rust's
−0.07142854, 5 ulp from −1/14. The previous port's far vertex is 0.50000006, from its spacing RN(1/7). The port now:
- takes the positions from exact sums (`_sr_text_pos`, and `_sr_tr_pos` for the terrain), once per column or row;
- takes the slopes as (h[lo] − h[hi])·(c/(k·d)), with c/(k·d) and the guard computed once per axis;
- decides each normal component two-phase. The f64 value is within 10·2^-53; where its low bits are within 64 of
  a midpoint's, `_sr_step32` decides by the exact sign of the component² − m². That is a degree-6 polynomial in the
  heights, spacings and m, summed exactly by `_sr_xs_prodn` (up to 12 factors).

No component is a midpoint itself (with M odd, 4^j − M² ≡ 3 mod 4 is no sum of two squares), so there is no gap and
no plan §5 bound. The 19 emitted rows are P21's ties (§1.16), the overflow cases, negative and infinite spacings, the
guard's edge (a span of exactly f32::EPSILON), an edge 2^-55 past a midpoint, the 7-cell terrain, an exact midpoint
vertex (−3·5592407/8, ties to even), a height past the largest f32 (y = +∞, its slope finite), missing samples
under a negative scale (+0, where 0·−1 is −0), and zero and infinite world sizes.

Mutation checks:
- without the normals' exact path, 6 rows fail;
- with a strict guard (<), 1 fails;
- with the terrain's heights rounded to f32, 2 recorded terrains fail;
- with a single f64 edge, 1 fails;
- with the polynomial's cross term wrong, 2 fail;
- dropping the 12-factor product's lowest limb fails 2 of `tests/viz.tcyr`'s tests, not a corpus row: P21's ties are
  decided far above it.

The stepper's tie branch is defensive. A candidate narrowed from an f64 that sits on a midpoint is already its even
neighbour, so no row can reach it.

### 4.2 Speed (`taskset -c 10 cyrius bench`; two runs agreed)

| Bench | Rust | Cyrius | Ratio | Plan §11 |
|---|---|---|---|---|
| `terrain/generate_32x32` | 12.5 µs | 98.0 µs | 7.84× | 4–10× |
| `terrain/generate_64x64` | 48.1 µs | 378 µs | 7.86× | 4–10× |
| `terrain/generate_256x256` | 734 µs | 5.90 ms | 8.05× | 4–10× |
| `primitives/sphere_32x16` | 5.84 µs | 24.9 µs | 4.26× | 4–10× |

- **Sphere, first cut against final.** The first cut called `sin` and `cos` for every vertex, but θ repeats on every
  ring. Computing each column's pair once, into scratch from the caller's arena, took `sphere_32x16` from 68.1 to
  24.8 µs (−64 %). The bench compared the vertex bytes with the uncached form's, and no golden row changed.
- **Part 0c (2026-12-01), the correctly rounded primitives** (above), `taskset -c 4 cyrius bench`:
  `primitives/sphere_32x16` 24.4 → 29.7 µs (5.1× Rust). A first cut that rounded all four products a vertex took
  60.4 µs. Halving the normal for the position exactly, and checking the product inline, halved that.
- **Part 0c (2026-12-01), the correctly rounded `viz`** (above), `taskset -c 4 cyrius bench`, interleaved with the
  previous port: `thermo/grid_32x32` 165 → 174 µs and `acoustic/pressure_slice_32x32` 179 → 189 µs (+5.5 %; each calls
  `unit_t` per cell and builds a heatmap). A first cut took 274 and 290 µs. Then:
  - each column's x edges and u coordinates, the same on every row, are computed once into scratch from the arena;
  - the fast path tests the f64 quotient's distance from a midpoint on its bits;
  - `unit_t`'s finiteness checks are inline.

  The recorded run (`70f4573+wip`) agrees within 5 % with a second, and with the last record (`2500ba5+wip`) except
  `primitives/sphere_32x16` (§4.1's change) and three benches under 20 ns.
- **Part 0c (2026-12-01), the correctly rounded height fields and terrain** (§4.1), interleaved with the `viz` bite's
  port on core 4:
  - `terrain/generate_32x32` 95 → 98 µs, `generate_64x64` 368 → 377 µs, `generate_256x256` 5.74 → 5.98 ms (+3–4 %);
  - `acoustic/mode_pattern_32x32` 152 → 154 µs, `fluid/shallow_water_64x64` 459 → 467 µs (+1–2 %).

  A first cut cost 24–29 %. Two changes recovered it: each axis's c/(k·d) and guard are computed once, and the
  slopes and the components' bit tests are inline. The exact path's operands are now filled only when it runs. The
  recorded run (`70f4573+wip`, 2026-12-01T20:36Z) agrees within 5 % with a second. The terrain twins are 8.0–8.4×
  Rust, inside plan §11's 4–10×.
- A terrain vertex costs about 90 ns. That covers two callbacks through `fncall` (height and colour), two clamped
  slopes, a `sqrt` and four f64 divisions.
- **Core 2 was busy.** A long-running process from another project sat on core 2 during this part. Every bench ran
  2× slow there, the old ones included (`debug_draw/wire_box_100` 45 µs against its recorded 23.8 µs). The recorded
  run is on core 10, with its SMT sibling idle. Every core on this machine (a Ryzen 7 5800H) is the same Zen 3 core.
  There the old benches reproduce their history: `wire_box_100` 23.6 µs, `math/mul_mat4` 121 ns.

### 4.3 What part a taught

- **Two agreeing runs are not proof of a quiet machine.** Four contended runs agreed with each other at 2× slow.
  Check that the core is idle (`/proc/stat`) and that a known bench reproduces its recorded figure.
- **A twin is found by its literal name.** `bench_record.py` reads `bench_new("<name>")`. A helper that took the name
  as a variable hid three twins until the name moved to the call site.
- **A Rust struct's home decides its surface.** `MeshData` is defined in `gltf_loader.rs` with a
  `material_index: Option<usize>`, so it grew that field now (`SR_MATERIAL_NONE`), not at part c. `TerrainData` has
  no such field, so the terrain builds into a local `SrMeshData` and copies the four words it has.
- **Rust's `f32::min`/`max` keep the later operand on a ±0 tie.** `finite_min_max` over `[-0.0, 0.0]` gives
  `(0.0, 0.0)` (golden row `set 3`). The golden rows caught it, and `validate.py` now compares bits.

### 4.4 Part b: animation parity

| Function | Rows | Class | Result |
|---|---|---|---|
| `Joint::default`, `JointUniforms::default`, `set_joints` | 7 | A | identical (`set_joints` with 0, 1, 3, 128 and 129 matrices) |
| `bracket`, `interpolate_keyframes` | 760 | A | identical on 14 tracks, unsorted and NaN-timed ones included: `sr_bracket` runs Rust 1.100's branch-free `partition_point`, so even an unsorted track picks Rust's keys |
| `build_keyframes` | 16 | A | identical for every mode, including truncated CUBICSPLINE triplets and mismatched counts |
| `slerp` | 451 | E | 283 rows differ from Rust and match the f64-once value bit for bit |
| `interpolate_rotation`, `AnimationClip::sample` | 441 | E | 143 rows differ from Rust and match the f64-once value |
| `local_transform`, `world_transforms(_resolved)`, `Skeleton::compute_joint_matrices` | 102 | E | 94 rows differ from Rust and match the f64-once value |

How far Rust's f32 sits from the f64-once value on the 520 class-E rows (values of magnitude ≥ 1e-6):

| Function | Values that differ | Largest difference |
|---|---|---|
| `Skeleton::compute_joint_matrices` | 3,536 of 5,456 (64.8 %) | 6,310 ulp, on a small element (9.8e-4, joint 61 of the 64-joint chain). Relative to each matrix's largest element, Rust's error on that chain grows with depth: 9.2e-8 at the root (about 1.5 f32 ulp), 5.6e-7 at joint 15, 1.3e-6 at the leaf. Largest ulp gap per joint (elements ≥ 1e-6): root 2, joint 15 40, joint 31 31, joint 47 43, leaf 183 |
| `world_transforms` | 3,486 of 5,456 (63.9 %) | 21,976 ulp, on a small element (3.5e-4, joint 33 of the 64-joint chain). The largest absolute gap is 4.4e-3 (85 ulp), on the scale-2 chain with translations near 100 |
| `local_transform` | 231 of 928 (24.9 %) | 44 ulp |
| `interpolate_rotation` | 286 of 492 (58.1 %) | 58 ulp |
| `AnimationClip::sample` | 309 of 1,820 (17.0 %) | 69 ulp |
| `slerp` | 529 of 1,132 (46.7 %) | Rust returns the identity for quaternions whose f32 dot product overflows (1e30 components), while f64 gives the normalized rotation, 0.707 away. Elsewhere tens of ulp |

**Brackets, linear interpolation and local transforms against the correct value (ADR 0003, 2026-12-01).**
`validate.py`'s `animation_reference` rounds once:
- `bracket`'s t, from (time − ta)/(tb − ta) exactly, its guard on the exact span;
- `interpolate_keyframes`'s va + (vb − va)·t, with that exact t: the bracket is the function's own step, so its rounded
  t is not an input;
- `local_transform`'s entries, from math's exact `compose_trs`.

Rust 1.2.0 (ADR 0002 #43):

| Function | Rows | Rust wrong | The previous port wrong |
|---|---|---|---|
| `bracket` | 385 | 0 of 380 recorded; 3 of 5 emitted (P22 §1.17, the guard at 2^-23 + 2^-100) | 0 recorded, 3 emitted (its t was Rust's f32) |
| `interpolate_keyframes` | 389 | 83 of 380 recorded (153 outputs, up to 144 ulp) | the same 83 (Rust's f32 lerp) |
| `local_transform` | 63 | 58 of 60 recorded (231 outputs); the 9.3·10^-10 entry as 0 | 0 recorded; the 4.6·10^-15 entry |

The port now:
- takes t from `_sr_viz_t` (forward or negated), with the guard on TwoSum's exact span;
- takes the lerp from (va·(tb − time) + vb·(time − ta)) / (tb − ta): four exact products, the f64 quotient with a
  bound, else `_sr_step32` with the exact sign of S − m·D (crsum's `_sr_exact_sign`), the candidate from a sum
  distilled to 2^-39;
- takes each `compose_trs` entry from the f64 value with a proven bound (3·2^-53 of its terms' magnitude), else
  exact TwoProduct terms through `_sr_cr_sum_f32`. That proves `math`'s `compose_trs` too.

The 17 emitted rows cover P22's cases, the guard at and past f32::EPSILON, a lerp that cancels to 2^-24 with its
zeros, and a −0 entry. Mutation checks:
- with the lerp's fast candidate alone, 3 rows fail; with the guard on fl(tb − ta) alone, 2;
- with Rust's f32 t, 3 brackets fail; with Rust's f32 lerp, 109 rows (87 lerps, 8 rotations, 14 samples);
- with `compose_trs` in f64 once, 1 local transform fails.

`AnimationClip::sample` stays class E until its bite. Its class-E model is the port's interim method: Rust's f32
time wrap, then the exact bracket, lerp and slerp.

**World transforms and joint matrices against the correct value (ADR 0003, 2026-12-01).** `validate.py`'s
`world_out` multiplies the exact local matrices down each chain in dyadic rationals (Rust's f32 world[parent] is
the function's own step) and rounds once. A root keeps its local transform's zero signs, and every product's exact
zero is +0, as `mul_mat4`'s sum, which starts at +0, gives. Rust 1.2.0 (ADR 0002 #44):

| Function | Rows | Rust wrong | The previous port wrong |
|---|---|---|---|
| `world_transforms`, `_resolved` | 21 each | 13 of 14 recorded (3,486 of 5,456 outputs), 3 of 7 emitted | 0 recorded, 2 emitted |
| `compute_joint_matrices` | 22 | 13 of 14 recorded (3,536 of 5,456), 4 of 8 emitted | 0 recorded, 3 emitted |

The port decides each entry in three tiers:
1. **f64, with rigorous bounds.** Each joint carries bounds on its affine blocks:
   - ‖R*‖₂, from compose_trs's R = n·Rot(q) + (1 − n)·I, so ‖R‖₂ ≤ max(1, 2n − 1)·max|s|;
   - ‖R − R*‖₂, from the local entries (2^-50·(1 + 2n)·max|s|) and each product's rounding (2^-49);
   - ‖t*‖ and ‖t − t*‖, the norm taken from the computed translation where that is smaller;
   - an exact-zero mask.

   Entrywise absolute bounds were tried first and rejected: they grow like √3^depth on rotation chains.
2. **Double-double.** Where f64 can't decide, the joint's chain is redone in double-doubles (bounds near 2^-100).
3. **Exact.** Where that can't either, or a value is not finite, the chain runs in `src/crsum.cyr`'s dyadic numbers.

On 100 random 64-joint chains per case, the f64 tier left this many joints:

| Scales | Joints left | Average per call |
|---|---|---|
| 1 | 4 of 12,800 (with translations ±1), 10 (±100) | 51.8 µs (44.3 µs f64 alone) |
| uniform 0.5–2 | 8 of 12,800 | — |
| per-axis 0.8–1.25 | 856 of 12,800 | 252 µs (9.5 ms with the exact tier alone) |
| per-axis 0.5–2 | 6,798 of 12,800 | 362 µs |

The double-double tier decided every one; the exact tier never ran. Per-axis scales defeat a norm bound: it multiplies
by max|s| at each level while the matrix grows more slowly.

The 22 emitted rows:
- a translation that cancels to 1.7·10^-12 under a 2^-30 rotation;
- a sum 2^-60 past a midpoint, and an exact tie;
- 120° turns, whose exact zeros the mask keeps, with a −0 root;
- an infinite translation, and a cancelling inverse bind;
- a seeded 40-joint per-axis chain;
- a value 2^-83 below a midpoint, which only the double-double tier's low parts decide.

Mutation checks:
- without the exact fallback, 2–3 rows fail; with a wrong mask bit, 9; without the products' rounding term, 3;
- with a wrong exact local entry, 13; with a wrong double-double entry, 13; with its decision unchecked, 4;
- without its products' cross terms or a local low part, 2 and 3.

`tests/animation.tcyr` checks the dyadic numbers (ties, subnormals, overflow, ∞·0) and compares 12 seeded 32-joint
per-axis chains with the exact tier, entry by entry.

**slerp and rotation tracks against the correct value (ADR 0003, 2026-12-01).** `validate.py`'s `slerp_exact` takes
the formula on exact values: c = a·b, b and c negated when c < 0, the nlerp weights above 0.9995f32, else
sin((1 − t)θ)/sin θ and sin(tθ)/sin θ with θ = acos(c), and q/|q| when |q| > 1e-12f32. t is exact: an f32, or
`interpolate_rotation`'s (time − ta)/(tb − ta) (bracket is its own step). Normalizing cancels a positive common
factor of the weights, so where their ratio is rational the output is (αa + βb)/|αa + βb|:
- the nlerp branch, and t = 0, ½ or 1 (at ½ the weights are equal, and len² = |a + b|²/(2(1 + c)));
- c = 0 or ½ (θ = π/2, π/3) with 2t an integer, where both sines are 0, ±½, ±√2/2, ±√3/2 or ±1 (Niven). An exact zero
  weight sin(kπ), k ≠ 0, is +0.

Those rows are Fractions. Elsewhere the reference evaluates in decimal at 30, 60, … digits plus t's, until every
output rounds the same across its error bound. A non-finite input gives the identity: c or q is then ±∞ or NaN.

Rust 1.2.0 (ADR 0002 #45):

| Function | Rows | Rust wrong | The previous port wrong |
|---|---|---|---|
| `slerp` | 471 | 283 of 451 recorded (529 outputs) | 0 recorded, 8 of 20 emitted |
| `interpolate_rotation` | 385 | 129 of 380 recorded (294 outputs) | 21 recorded (bracket's rounded t), 4 of 5 emitted |

The port:
1. **Rational branches** (`_sr_slerp_rat64`): q_j = α·a_j + β·b_j in f64 with a bound, then `_sr_slerp_out64`, which
   decides the guard and each output across |q|'s and x_j's bounds. Otherwise the exact tier compares each output
   with its candidate's midpoints in dyadics (x_j > m ⇔ q_j²(1 − m²) > m²·Σ_{k≠j} q_k²).
2. **Transcendental, f64** (`_sr_slerp_far64`): θ = acos(ch) − cl/√(1 − ch²) from c's exact TwoSum parts, u and v
   correctly rounded, each with a bound carried from t's and θ's errors; q_j = u·a_j + v·b_j (1/sin θ cancels), len =
   |q|/√(1 − c²).
3. **Transcendental, arbitrary precision** (`_sr_slerp_bn`, `src/crsum.cyr`'s `_sr_mp_*`): at 128, 320 and 1100 bits,
   from the f64 tier's candidates. Past 1100 bits an undecided output is taken as its tie (plan §5): exact ties (a
   rational weight ratio, a zero weight) come out right; c = ½ with t = 1.5 or 2 and c = 0 with t = 3 reach it.

On 100,000 random slerps (58,857 transcendental, 41,143 nlerp; t in [0, 1]) the f64 tiers decided every one. The 25
emitted rows cover P23 (§1.18), exact zeros from a cancellation (t = ½, nlerp, c = ½ with t = 2) and from a zero
weight (c = 0 with t = 3: (−0) + (−0) = −0), signed zeros (t = −0, u·(−0) + v·(−0)), the guard at and one ulp past
1e-12f32 (t = 0 and t = ½), a subnormal output, t = 10^6, and t = 1/3 and ½ from brackets. Mutation checks:
- with the f64 tiers' bounds at 0: 1 row (rational), 6 (transcendental); with θ's correction negated or t's bound
  dropped, the unit test's bound check;
- with the arbitrary-precision quadrant wrong, the reciprocal diverging or acos stopping early: 5–6 rows; without its
  upward midpoint steps, 2;
- with the exact guard at t = ½ wrong, the exact zeros' sign rule or the cap's zero signs: 1 row each;
- with c's sign or the switch taken as ≥ in the exact tests: 14 and 10 rows; with `_sr_sum_b`'s bound at 0, the unit
  test.

The even choice at a tie is never reached: no rational output is a midpoint, and no transcendental one is known.

**Clip sampling against the correct value (ADR 0003, 2026-12-01).** `validate.py`'s `sample_exact` wraps the time at
its exact value, time − ⌊time/d⌋·d (fmod's exact remainder r, plus d when r < 0, not rounded: the wrap is sample's own
step), then interpolates each channel exactly there. Rust's f32 `rem_euclid` rounds r + d, up to d itself or onto a
key (ADR 0002 #46):

| Function | Rows | Rust wrong | The previous port wrong |
|---|---|---|---|
| `AnimationClip::sample` | 64 | 23 of 61 recorded (362 outputs: its f32 lerp and slerp), 3 of 3 emitted | 0 recorded, 3 emitted (11 outputs) |

The port carries the wrapped time as an exact pair of f64, (h, l) = TwoSum(r, d), with h = RN(r + d):
- `_sr_bracket_w` compares it with each f32 key time exactly: h > k puts the time above k, h < k below, and h = k
  leaves l's sign;
- a pair that is not one f32 takes bracket's t from `_sr_rq32`, the correctly rounded quotient of up to 13 exact
  f64 terms (an f64 bound, then `_sr_step32` on the exact sign of S − m·D), the lerp from its ten exact terms
  (`_sr_lerp_w`, TwoProduct splitting the products with h and l), and slerp's n = time − ta in three parts;
- an f32 time keeps the paths above.

The 3 emitted rows wrap −2^-30, −2^-149 and 1 − 2^-24 − 2 to 2 − 2^-30, 2 − 2^-149 (no f64) and 1 + 2^-24 (an f64, no
f32). Mutation checks fail a row or a unit test for each of: the comparisons without l, the wrap without l, the lerp
and slerp without it, bracket's t without it, `_sr_rq32`'s bound and comparator (the latter hangs the stepper), and
the f32-only lerp on an f64 time. `tests/animation.tcyr` brackets at an f32 midpoint ± 2^-80 and at a key ± 2^-80,
and lerps at an f64 time whose f64 product lands on a midpoint the exact value lies 1.7·10^-18 above. Zero-testing
t by its leading part alone survives: for these parts a zero leading part means a zero t.
`tests/animation.tcyr` checks π/2, sin, cos, acos and 1/d at 2^-300 against identities and crmath's correctly rounded
f64, `_sr_sum_b`'s bound on 200 wide sums, and 240 seeded slerps (unit or not, t up to 10^7 or from a bracket): θ, u
and v within their bounds, and the 200-bit tier (nlerp: the exact one) agreeing with every output.

### 4.5 Correctly rounded `acos` and `sin` (ledger L1)

The first replay passed 1,776 of the 1,777 rows. The one failure was `slerp(identity, cos 0.5 about z, t = 1.5)`: the
w component is −sin(π/6)/sin(π/3) + 0.5·sin(π/2)/sin(π/3), exactly 0. glibc's `acos(0.5)` is the correctly rounded π/3
(`0x3FF0C152382D7366`); ganita's is one ulp low (`…7365`, a 0.52-ulp error). After it, `sin((1 − t)θ)` is
−0.49999999999999994 rather than −0.5, and the w component is 1.1e-16 rather than 0.

Over the 65,537 points k/65536 of [0, 1], against glibc 2.44:

| | Differs from glibc | Largest difference |
|---|---|---|
| `ganita_f64_acos` | 14,296 (21.81 %) | 2 ulp |
| `ganita_f64_sin` (at 2x) | 1,688 (2.58 %) | 1 ulp |

- The final f32 rounding hides these differences almost always. The tessellation rows (part a) never showed them.
  slerp's weights cancel, and then they surface.
- glibc's f64 functions are not always correctly rounded either. Against `validate.py`'s 80-digit decimal reference,
  they differ on about 1 in 3,000 random `acos` arguments and 4 in 3,000 `sin` arguments.
- So the class-E reference is now Rust's formula in f64 **with correctly rounded transcendentals**. `validate.py`
  computes them itself (Taylor series and Newton in `decimal`, then Python's correctly rounded conversion). The port
  calls kimiya 2.0.1's `_km_cr_acos` and `_km_cr_sin`: two-phase, on MPFR tables, from + − × ÷, `f64_sqrt` and
  integer operations only. They are vendored by `scripts/vendor_crmath.py` as `src/crmath.cyr`: 29 functions,
  26 tables, renamed `_sr_km_`. That is L1's planned stand-in, arriving at M3 rather than M5.
- **Cost.**
  - Binary size: a binary that includes soorat carries crmath's tables, +20.2 KB (121,984 against 101,776 bytes for
    a `from_hex` program). One that reaches slerp also carries the code, +36.6 KB in all (154,752 against 118,160).
  - Time: about 68 ns a call more than ganita's (§4.6).
- The numbers went to ganita's open correctly-rounded request (L1). The f32 fmod went to its open no-fmod issue
  (L22), with `_sr_f32_fmod` as the stand-in.

### 4.6 Part b speed (`taskset -c 10 cyrius bench`; two runs agreed)

| Bench | Rust | Cyrius | Ratio | Plan §11 |
|---|---|---|---|---|
| `animation/compute_joints_16` | 283 ns | 4.34 µs | 15.3× | 5–15× |
| `animation/compute_joints_64` | 1.15 µs | 17.3 µs | 15.0× | 5–15× |
| `animation/compute_joints_64_unsorted` | 1.55 µs | 18.4 µs | 11.8× | 5–15× |
| `animation/sample_rotation_64x32` | 3.42 µs | 38.5 µs | 11.3× | — |

- **Joint chains, first cut against final.** The first cut stored each joint's TRS matrix and loaded it back for the
  multiply. Taking it from locals saved 9 % on every chain: `compute_joints_16` 4.66 → 4.25 µs, `_64` 18.6 → 17.0 µs,
  `_64_unsorted` 20.0 → 18.1 µs (the standalone runs). A joint is about 270 ns of f64 arithmetic: two 4 × 4 products
  and a TRS. Rust's f32 runs at about 18 ns a joint.
- The recorded run sits at the band's edge (15.3×), about 2 % slower than the standalone runs.
- **Correct rounding's price.** `sample_rotation_64x32` (64 slerps, each one `acos` and three `sin`) runs 20.6 µs with
  ganita's functions and 38.1 µs correctly rounded: about 68 ns more a call. The fast functions fail one golden row,
  so the record keeps the correct ones.
- core 2 was idle this time, but its SMT sibling (core 3) ran another project's job at 100 %, so the record uses
  core 10 again.
- **Part 0c (2026-12-01), the exact brackets, lerps and local transforms** (§4.4), `taskset -c 4 cyrius bench`:
  `sample_rotation_64x32` 37.8 → 40.2 µs (its brackets' exact t), `math/compose_trs` 49 → 180 ns. That is the price
  of a bound on each of 9 entries in a compiler that keeps every f64 in memory: a first cut with a helper call per
  entry took 695 ns, the bound inline 181 ns. The joint chains keep their own f64 TRS until their bite (unchanged).
  The recorded run (`d1cd765+wip`, 2026-12-01T21:08Z) agrees within 5 % with a second.
- **Part 0c (2026-12-01), the exact joint chains** (§4.4), interleaved with the previous port: `compute_joints_16`
  4.40 → 10.3 µs, `_64` 17.6 → 41.5 µs, `_64_unsorted` 18.7 → 43.1 µs (2.35×; about 36× Rust, outside plan §11's
  5–15×). The bench's chains are identity joints, nearly all exact zeros. A first cut with a bit loop per mask entry
  and a looped joint product took 85 µs; whole-word masks, a fused local-and-record pass and an unrolled product
  halved it. The remaining cost is the per-entry decisions and the bound records. No full run is recorded for this
  step: the machine was loaded (load average 5–7), and both full runs had 45 benches 5 % apart.

- **Part 0c (2026-12-01), slerp and rotation tracks** (§4.4): `sample_rotation_64x32` 39.8 → 54.5 µs (about 16×
  Rust; the bench has no plan §11 band). Per slerp that is about 0.2 µs of bound arithmetic: c's TwoSum parts, the
  θ correction, the t division, the bounds and the normalization's interval, in a compiler that keeps each f64 in
  memory. Folding the weights' helper into its caller (one call less) changed nothing measurable; inlining TwoSum and
  the absolute values took 58.7 → 53.3 µs. No full run is recorded: at load average 4 the two runs differed by more
  than 5 % on 8 unrelated benches (the animation ones agreed).
- **Part 0c (2026-12-01), clip sampling's exact time wrap** (§4.4): the bench samples at a positive f32 time, so it
  keeps the f32-time paths; the bracket's comparisons are now inline f64 ones. A first cut with a call per
  comparison was not measurably slower either. Another project's 6-thread job held the machine (load average 5), so
  only a control is meaningful: on core 14, `compute_joints_64` (untouched) 45.6 µs and `sample_rotation_64x32`
  61.1 µs, both about 11 % above their earlier quiet runs.

### 4.7 What part b taught

- **"Within 1 ulp" in f64 is not "the same after rounding to f32"** once a formula cancels. A reference that is exact
  needs correctly rounded functions on both sides. glibc's f64 functions are not always correctly rounded, so the
  reference computes its own.
- **Rust's binary search is part of its behaviour.** `partition_point` on an unsorted track returns whatever Rust
  1.100's branch-free search finds. Reproducing that search exactly, rather than any correct search, keeps those rows
  identical.
- **Static scratch counts against a compile's static data.** 17.6 KB of `var x[N]` buffers tipped `--bounds` into a
  "large static data" warning. One `alloc` on first use avoids it. The initialized MPFR tables did not count.

### 4.8 Part c: the glTF loader

**The corpus.** 146 fixtures, written by `scripts/oracle/src/m_gltf.rs` to `tests/golden/gltf/`, two rows each:
- probe P9's 51 fixtures (`test_support`'s two among them);
- 63 schema variants, each one substring of a document that uses every collection;
- sparse accessors (with and without a base view, u8/u16/u32 indices, unsorted and repeated indices, values past the
  buffer, a sparse animation output);
- 15 matrix joints, one for each branch of `Quaternion::from_matrix`, a mirror, a zero column and a shear;
- 21 animation and 3 mesh reader cases;
- two strings bayan and serde judge differently.

| Rows | Result |
|---|---|
| 266 | identical to Rust 1.2.0: 108 accepted documents (every vertex, index, image byte, joint, key and duration) and 158 refusals |
| 1 | `float_stress` animations: identical once its 41 adversarial decimals read correctly rounded (`gltf.cr.tsv`), where serde_json misrounds |
| 25 | named under ADR 0002 #14. Rust panics on 11 inputs (13 rows); bayan refuses 4 documents serde reads (8 rows); bayan reads 2 that serde refuses (4 rows) |

- **The schema** is gltf-json 1.4.1's, transcribed field by field: required fields, `Option`s, and defaulted fields
  (serde accepts `null` for the first kind of optional field and refuses it for the second).
- **The details serde and gltf-json fix**, each a fixture row:
  - an index is `value as u32`, so 4294967297 is index 1;
  - `mode: 4294967300` is TRIANGLES;
  - `extras` takes `[]` and `[null]` but not `[1]`;
  - a `TEXCOORD_+0` key is set 0, and the last equal key wins;
  - an orthographic `zfar: null` is refused, where a perspective one is not;
  - a channel's target is not validated, so a bad node or path fails only the animations, which Rust panics on.
- The first replay matched every row but `float_stress` (its 41 values, as P9 predicted).
- `validate.py` re-derives the 117 accepted documents in Python from the fixture bytes, sharing no code with the port.
  It covers the container, accessors, sparse merge, normalization, the f32 matrix decomposition and the keyframe
  pairing. The 162 refusals and 13 panics are the oracle's verdicts.
- **Memory.** The JSON tree lives on a decode arena reset per call. 100 loads of both loaders grow the global heap by
  0 bytes (`tests/gltf.tcyr`).

### 4.9 Part c speed and size (`taskset -c 10 cyrius bench`; two runs agreed)

| Bench | Cyrius | Notes |
|---|---|---|
| `gltf/load_rich` | 389 µs | both loaders on rich.glb (a 4.8 KB JSON chunk), two parses: about 40 ns per JSON byte |
| `gltf/load_float_stress` | 9.09 ms | both loaders on 125 KB of JSON (400 joints): about 36 ns per byte |

- Rust has no glTF bench, so these are extras. The parse dominates. bayan's own measurement is 15–25 ns per byte (its
  open issue of 2026-11-14); the schema walk and the readers add the rest.
- **Size.** The `gltf` profile costs a binary ~479 KB: 121,984 → 600,760 bytes for a program calling both loaders.
  372 KB of that is bayan's tables, which a binary carries as soon as it includes bayan; the rest is parser and loader
  code. Rust's loader is unconditional; here it is opt-in, as serde is (ADR 0002 #25).

## 5. M4: lighting math and infrastructure (parts a–c, 2026-11-15)

### 5.1 Part a: shadow math

| Function | Rows | Class | Result |
|---|---|---|---|
| `directional_light_matrix` | 1,008 | E | 415 rows differ from Rust and match the f64-once value bit for bit |
| `directional_light_matrix_at` | 440 | E | 297 rows differ, and match the f64-once value |
| `compute_practical_splits` | 3,502 | E | 796 differ, and match the f64-once value, with ganita's `pow` |
| `PointShadowMap::new` | 37 | E | 31 differ, and match the f64-once value |
| atlas math, defaults | 1,985 | A | identical |

How far Rust's f32 sits from the f64-once value:
- **Ordinary inputs:** up to 29 ulp on the centred directional matrices, 18 on the splits, 3 on the cube faces.
- **Where an intermediate overflows f32, Rust's results stop being finite.**
  - A direction with 1e30 components overflows Rust's normalize.
  - `far / near` overflows on the splits with far = 3e38: 637 split values are infinite or NaN in Rust and finite in
    f64.
- **`pow`.** Plan §7 said to use ganita's f64 `pow`, with a correctly rounded stand-in only where parity needs one.
  `validate.py`'s reference uses a correctly rounded `pow` (`decimal`'s `ln` and `exp` at 60 digits). ganita's matched
  it on every one of the 3,502 split rows once narrowed, so kimiya's `pow` was not vendored. Vendoring it would add 24
  functions and ~33 KB of tables to every binary.

**The point-light faces and the atlas UVs against the correct value (ADR 0003, 2026-12-01).** `validate.py`'s
`shadow_reference` follows Rust's operation structure on exact values (Fractions, with IEEE 754's specials where an
infinity or NaN enters): `perspective_90`, the axis `look_at` and `mul_mat4` for each face, and col·t/s, row·t/s, t/s
for the UVs (the casts and the scale are the function's own steps). Rust 1.2.0 (ADR 0002 #49):

| Function | Rows | Rust wrong | The previous port wrong |
|---|---|---|---|
| `PointShadowMap::new` | 42 | 31 of 37 recorded (199 values) | 0 (f64 once; unproven) |
| `tile_uv_in` | 1,504 | 333 of 1,500 recorded (837 values) | the same (Rust's f32) |
| `tile_uv` | 60 | 1 | the same |
| defaults, `atlas_columns`, `tile_viewport(_in)` | 425 | 0 | 0 |

The port's faces are their exact entries: with f the face direction, s = f × up and u = s × f (axis vectors), column
c < 3 is (s_c, u_c, −f_c·far/(near − far), f_c) and column 3 (−s·p, −u·p, far·(f·p + near)/(near − far), −f·p), the
quotients through `src/animation.cyr`'s `_sr_rq32`, every zero +0 (`mul_mat4`'s sum starts at +0). Within 1e-10f32 of
near = far (decided on TwoSum's exact difference) a face is its view. An entry an infinity or NaN enters takes the
f64 structure, which is exact there: such an entry is ±∞ or NaN, or one of the exact copies. The UVs are `_sr_rq32`
of col·t (TwoProduct), row·t and t over s. The 9 emitted rows: UVs with casts past 2^24 and double roundings; a −0, an
infinite and a huge position; near − far at −1e-10f32 exactly (projected) and an ulp inside it (identity). Mutation
checks fail 74 and 240 rows for Rust's UV product and scale, 1 for the guard as ≤, 4 for a kept −0, 36 for a dropped
far·near and 2 for a wrong identity entry. One f64 division in place of the exact quotient survives: no point-light
input is known within 2^-53 of a midpoint. `shadow/point_shadow_6_faces` 1.28 → 1.26 µs (load average 8).

**The directional matrices against the correct value (ADR 0003, 2026-12-01).** `validate.py`'s `directional_exact`
uses normalize's cancellation: with A = |d|², e = d × up_ref, B = |e|² and g = e × d (exact), every rotation entry and
the x and y translations are z/√W for exact z and W (`_out`), and the z translation (−(d·c)/√A − near)/(far − near) is
rounded by an exact comparator where √A is irrational. Zeros follow IEEE 754's rules on the exact values; an infinite
extent or bound makes its scale ±0; a non-finite direction takes Rust's operations in f64. Rust 1.2.0 (ADR 0002 #50):

| Function | Rows | Rust wrong | The previous port wrong |
|---|---|---|---|
| `directional_light_matrix` | 1,020 | 415 of 1,008 recorded (968 values); 11 of 12 emitted | 0 recorded; 12 of 12 emitted (60) |
| `directional_light_matrix_at` | 462 | 297 of 440 recorded (1,414 values); 21 of 22 emitted | 0 recorded; 15 of 22 emitted (16) |

Rust's 2,382 wrong outputs on recorded rows: 2,316 by 1–29 ulp (2,068 by one), 42 a zero against a nonzero value
(|d|² past f32 at 10^30) and 24 a zero's sign. The port computes the numerators exactly in f64 (products of f32, one
rounding in g's sum of squares), then each entry in f64 with a bound (slack 2^-49); where the interval holds a
midpoint, `_sr_dl_round` bisects the f32 inside it on exact signs: z² − m²·W for |z|/√W, and for the z translation
sign(D)·sign(X − (near + m·D)·√A) (X = −d·c, D = far − near as TwoSum's two parts), by a sign split and one squaring,
each a sum of products in `src/crsum.cyr`'s accumulator. The zero-length guard, the up switch and the far − near guard
are exact. The 34 emitted rows are probe P25's (§1.19) and the hand-built `P25_HAND`. `tests/shadow_math.tcyr` widens
the slack to 2^-20, which sends every entry and the guards down the exact path, on 1,000 seeded matrices and requires
the same bits. Mutation checks (25) fail rows or that test for every guard, zero sign, slack, the tie rule, both
comparators and the cancellation path; the comparator's +1 for m ≤ 0 survives, unreachable while the slack is below 1.
Speed: `shadow/directional_matrix` 115 → 228 ns, `shadow/directional_matrix_centered` 108 → 241 ns (recorded on core 10,
2026-12-02, about 11× Rust: the interval tests, a third square root and the exact guards; straight-line, since a loop
over the entries cost a quarter more).

**The cascade splits against the correct value (ADR 0003, 2026-12-01); `shadow` is now class A throughout.**
`validate.py`'s `splits_exact` rounds λ·near·(far/near)^(i/n) + (1 − λ)·(near + (far − near)·i/n) once (i/n exact), by
`splits_cmp`: with i/n = p/q and W = n·((1 − λ)·U − m), K = λ·near·n, the split's sign against a midpoint m is W's (λ
= 0), +1 (W ≥ 0), or that of far^p·K^q − near^p·|W|^q, both sides raised to the q-th power. Rust 1.2.0 (ADR 0002 #51):

| Rows | Rust wrong | The previous port wrong |
|---|---|---|
| 3,502 recorded | 806 (1,652 values: 903 by one ulp, up to 18; 637 infinite or NaN) | 81 (126 values) |
| 12 emitted (probe P26, §1.20) | 8 (230 values) | 2 |

The port (`src/shadow_math.cyr`): λ = 0 needs no R; otherwise `f64_pow`'s estimate is certified by r0^q against
(far/near)^p in f64 with exact scaling and corrected by one Newton step (`_sr_sp_root`, a rigorous bound); the split's
terms are positive, so its f64 value with a 2^-49 slack decides unless a midpoint is inside. There `_sr_dl_round`
bisects on `_sr_sp_cmp`: W's sign and a rational R's comparison in `src/crsum.cyr`'s accumulator (R rational when
far/near's odd parts are perfect q-th powers and q divides its power of two: ties land here), else the power
comparison at doubling relative precision, truncated toward zero with a one-sided bound, exact once the precision
covers the operands. `tests/shadow_math.tcyr` widens the slack to 2^-20 on 560 seeded sets and checks `_sr_sp_root`
against perturbed estimates. Of 17 mutants, 12 fail rows or tests; the rational branch, the gcd and far = near's
shortcut are equivalent (the power comparison is exact either way), and the multi-precision bound and R's bound in
the interval are beyond any known input (`pow` stays within the slack). `shadow/cascade_splits_4` 705 → 868 ns.

### 5.2 Part a speed (`taskset -c 10 cyrius bench`; two runs agreed)

| Bench | Rust | Cyrius | Ratio | Plan §11 |
|---|---|---|---|---|
| `shadow/directional_matrix` | 20.9 ns | 115 ns | 5.51× | 5–15× |
| `shadow/directional_matrix_centered` | 21.5 ns | 110 ns | 5.11× | 5–15× |
| `shadow/cascade_splits_4` | 40.5 ns | 679 ns | 16.8× | 5–15× |
| `shadow/point_shadow_6_faces` | 213 ns | 1.26 µs | 5.93× | 5–15× |

- **The splits are above the band because of `pow`.** ganita's f64 `pow` costs 200 ns a call, measured alone, and four
  splits make three calls: 600 of the 679 ns. Rust's `powf` is about 10 ns, and Rust's 40.5 ns includes a `Vec`
  allocation. The only bit-identical speed-up is a faster correctly rounded `pow` (kimiya's runs its `sin` in 81 ns),
  at the binary cost above. Splits run once per frame per cascaded light, so this is a performance item, not a fix.

### 5.3 Part b: environment's CPU half, the PBR material and the BRDF LUT

| Module | Rows | Classes | Result |
|---|---|---|---|
| `env` | 197 | A, B, C | all identical. Decoding every byte and f16 special; the box filter on every size to 9, then 16, 33, 64, a short input, overflow and NaN; sRGB encoding at every byte's rounding boundary ± 3 ulps, where no glibc misround changed a byte (`env.cr.tsv` is empty); mip chains for both encodings and sizes 1 … 64 |
| `pbr_material` | 69 | A | identical |
| `pbr_optics` | 114 | A, R | `from_ior` identical. The BRDF LUTs (sizes 0 … 32, 0 … 128 samples) are prakash 2.15.2's: the 49 whose bytes differ from Rust's are class R (`pbr_optics.r.tsv`), all bit-identical to the independent evaluation; the other 15 (size 0, or 0 samples) are Rust's bytes. Replayed by the features harness |

- **prakash 1.2.0 against 2.15.2.** Rust calls prakash 1.2.0's `ior_to_f0` and `integrate_brdf_lut`, and Cyrius
  prakash 2.15.2 changed both:
  - `pbr_ior_to_f0` returns NaN unless the IOR is finite and positive. 1.2.0 returns `((1−ior)/(1+ior))²` for any IOR:
    1 for 0, +∞ for −1.
  - `pbr_integrate_brdf_lut` uses the image-based-lighting remap k = α/2, where 1.2.0 used the direct-lighting
    k = (r + 1)²/8. prakash's own notes call that a split-sum correctness fix. It also returns zeros for 0 samples,
    where 1.2.0 produces NaN, which quantizes to 0.

  On a 32² LUT at 256 samples, the two differ on 1,557 of 2,048 channel bytes, by up to 229.
- **The LUT is 2.15.2's (adopted 2026-11-15).** Part b first transcribed 1.2.0's formula, to keep Rust's bytes; the
  maintainer then adopted 2.15.2's, and `sr_generate_brdf_lut` now calls `pbr_integrate_brdf_lut`. F0 stays 1.2.0's
  formula, which agrees with 2.15.2's wherever 2.15.2 gives a number.
  - **Why it is better.** As roughness → 0, the half-vector is the normal and G → 1, so the split sum's
    scale + bias → 1. At roughness 1/32 (a 16² LUT, 64 samples) red + green is 247–255 of 255 across n·v with
    2.15.2's k. With 1.2.0's k it is 9 at the grazing texel, rising to 253 (`tests/pbr_material.tcyr` pins the
    band).
  - **How it is checked (class R).** `validate.py` evaluates 2.15.2's formula independently, operation for operation
    in Python's f64 with glibc's `sin`/`cos`, and writes `pbr_optics.r.tsv`: the 49 LUTs whose bytes differ from
    Rust's. The harness has a third side table for it (`.r.tsv`, beside `.e.tsv` and `.cr.tsv`), and a pass is
    *accepted (R)*. All 49 match bit for bit.
- **The LUT's trigonometry.** The port uses ganita's f64 `sin`/`cos`, which differ from glibc's on about 2.6 % of
  inputs. Both evaluations still quantize to the same bytes, as 1.2.0's did against Rust: a 1-ulp difference in a sum
  of hundreds of samples moves a channel by about 1e-16, nowhere near a byte boundary.
- **Rounding a LUT channel.** Rust's `round` is half away from zero. `floor(v + 0.5)` rounds k + 0.49999999999999994 up,
  so the port takes the fraction exactly, and so does the Python reference.

**The codecs and the box filter against the correct value (ADR 0003, 2026-12-01).** `validate.py`'s
`env_reference` takes each output's exact value rounded once: the decode of the exact b / 255 (`tables`' table),
the sRGB byte round(255·clamp(srgb(l), 0, 1)) half away from zero on the exact srgb(l) (IEC 61966-2-1's exact
constants), alpha's byte the same without the transfer, and (a + b + c + d)/4 for the box filter. Rust 1.2.0 (ADR 0002
#47):

| Function | Rows | Rust wrong | The previous port wrong |
|---|---|---|---|
| `decode_face` | 5 | 4 (652 of 1,112 values: its table rounds b / 255 first) | the same (Rust's table) |
| `encode_face` | 37 | 28 of 34 recorded (1,543 of 10,260 bytes), 3 of 3 emitted | the same (Rust's thresholds) |
| `downsample` | 18 | 10 of 17 recorded (476 of 5,692 values), 1 of 1 emitted | the same (Rust's f32 sum) |
| `mip_level_count`, `pbr_material` | 121, 69 | 0 (integers, copies) | 0 |

The port:
- decodes through `_sr_srgb8_decode`;
- encodes by counting 255 exact thresholds, `src/tables_data.cyr`'s `_SR_SRGB8_ENC`, which `gen_tables.py` writes from
  `validate.py`'s `srgb8_encode_thresholds`: each the smallest f32 at or above srgb⁻¹((k − ½)/255), (k − ½)/3294.6 up
  to the knee (k ≤ 10), ((40k + 541)/10761)^(12/5) past it. `tests/env_cpu.tcyr` re-checks each one in exact
  dyadics (32946·t ≥ 5(2k − 1); t^5·10761^12 ≥ (40k + 541)^12) and its predecessor's failure. Rust's byte differs at
  170 of the 255 thresholds or their predecessors. Monotonicity makes the count the byte: srgb rises on both sides
  of its knee, and both sides give byte 10 there;
- takes alpha's byte from `color`'s exact `_sr_color_q8`;
- filters each channel with `_sr_cr_sum_f32` (four taps, k = 4): −0 only when all four taps are; a non-finite tap
  by IEEE 754 in f64.

The 4 emitted rows hold every exact threshold and its predecessor, alpha around (k + ½)/255 (never an f32: its
neighbours), and a downsample with a tie ((1 + 3·2^-24)/4), a cancellation ((10^8 + 1 − 10^8 + 1)/4 = ½) and signed
zeros. Mutation checks fail 1, 30, 15, 11, 1 and 30 rows for Rust's table, Rust's thresholds, Rust's alpha byte, Rust's
box filter, a +0 for four −0 taps and a threshold compared with < instead of ≤.

**The mip chain against the correct value (ADR 0003, 2026-12-01).** Each level is the exact average of the level
before, from the exactly decoded texels (the decode, the box filter and the levels' values are the chain's own
steps), encoded once (`validate.py`'s `env_chain_exact`). An sRGB colour level is Σ w_b·D(b) with exact weights,
D(b) = 5b/16473 up to the knee and ((40b + 561)/10761)^(12/5) past it; a threshold is T_k = (k − ½)·5/16473 up to byte
10 and ((40k + 541)/10761)^(12/5) past it. Rust 1.2.0 (ADR 0002 #48) was right on all 20 recorded rows: a level's f32
roundings rarely reach a byte boundary. It was wrong on 6 of 13 emitted rows (11 of 264 bytes).

The port (`src/env_cpu.cyr`'s chain section):
- **f16:** each channel an exact integer N in units of 2^-(24 + 2i), as two limbs (|N| ≤ 4^i·2^40), four added per
  level; IEEE 754's specials by an f64 sum with the finite taps as 0; −0 only when all four taps are; N rounded once
  to binary16 (`_sr_f16_from_n`).
- **sRGB colour:** while every byte of the block is ≤ 10 the value is (5/16473)·X for the exact byte average X, and
  each threshold up to byte 10 is (5/16473)(k − ½), so the byte is ⌊X + ½⌋ (a tie rounds half away). Otherwise the
  value is irrational and on no threshold: by Besicovitch's theorem the fifth roots of integers no two of whose
  ratios are rational fifth powers are linearly independent, and no 40b + 561 and 40k + 541 up to 10,761 have such a
  ratio (nor is any of them a fifth power). So V (f64, from `src/tables_data.cyr`'s D(b) within an ulp, three
  positive sums a level: within (3i + 3)·2^-53) against the f64 thresholds decides it, and a threshold inside V's
  bound goes to `_sr_ch_ge`: the block's byte histogram (multiplicities along x and y), D(b) and T_k by the new
  `_sr_mp_root5` (Newton on s⁵ = x/10761) at 120 bits, doubling until decided. It always ends: there is no tie.
- **Alpha:** ⌊X + ½⌋ of the exact byte average (a dyadic with 8 + 2i bits, exact in f64).

The emitted rows: probe P24's four sRGB levels near a threshold, its rational tie (bytes 5, 3, 4, 6: 4.5, so 5) and
its f16 (2048 + 1 + 2^-24 + 0)/4; an alpha tie at ½ (1, half away, not ties to even); two seeded levels of bytes
≤ 10; 61 bytes 11 and 3 bytes 0 (the average 10.48 rounds to 10, the exact value to 11); −0 alone and with a +0;
∞, −∞ and a −NaN; 65504 fifteen times with 2^-24. Mutation checks fail rows for the f16 carry (8), the −0 rule (1),
a NaN's sign (1), ties rounded up (5), the rational branch's ⌊X⌋ (2) and its cut at 11 (1), and alpha's ⌊X⌋ (12);
`tests/env_cpu.tcyr` catches a wrong D(b) power and an early fifth-root stop, and a fallback that never answers
"above" hangs it. Two survive by construction: the f64 bound (no face is known within 2^-50 of a threshold;
`tests/env_cpu.tcyr` checks every level's V within its bound instead) and the odd-edge clamp (floor(size/2) outputs
never reach past the edge from size 2 up, and the chain never filters a size-1 level).

Speed: `env/face_mip_chain_128_srgb` 1.44 → 1.46 ms. A first cut searched the thresholds twice per byte (1.97 ms);
one comparison with the next threshold settles the second search.

### 5.4 Part b speed

| Bench (extra: no Rust twin) | Cyrius | Notes |
|---|---|---|
| `env/face_mip_chain_128_srgb` | 1.40 ms | decode 16,384 texels, then 7 box filters and encodes |
| `pbr/brdf_lut_32x32_256` | 66.0 ms | 262,144 samples, about 252 ns each (`sqrt`, `sin`, `cos`, divisions); prakash 2.15.2's integration. 1.2.0's transcription recorded 60.8 ms |

- **Adopting 2.15.2's LUT costs about 5 %.** The recorded run is slower on untouched benches too (2–6 %), so the two
  were also timed interleaved in one binary, three rounds each on one core: 1.2.0's transcription 61.7–63.3 ms, the
  prakash call 64.4–67.3 ms (means 62.5 and 65.5). prakash evaluates G1(n·v) and α² every sample where the
  transcription hoisted them, calls `f64_max`, `f64_clamp` and its range-guarded `sin`/`cos` as functions, and passes
  the half-vector through a 24-byte buffer. A 32² LUT is built once at load, so the 3 ms stays as it is.

- **sRGB encoding, first cut against final.** M1 left this to M4 (§2.2): a correctly rounded `pow` costs about 270 ns,
  and encoding calls it three times a texel. M4 chose the threshold search. Each byte is the count of 255 thresholds
  at or below the input. Each threshold is the smallest f32 encoding to at least that byte, found once by binary
  search over the f32 bit patterns with the correctly rounded path (255 × 31 steps, about 2 ms, lazily). The byte is
  monotone in the input, so the result is exact. `tests/env_cpu.tcyr` compares it with the direct path over every
  threshold ± 4 ulps, every 2¹⁶th non-negative float, the knee ± 64 ulps, NaN, ±0 and ±∞. The 128² mip chain went
  from 4.97 to 1.40 ms. Scaled by texel count, six 512² faces now take about 0.13 s, down from M1's estimated 1.2 s.

### 5.5 Part c: the render graph; the profiler and capabilities moved to M6

| Module | Rows | Class | Result |
|---|---|---|---|
| `render_graph` | 435 | A | all identical: the four starting graphs, five changes to each forward graph, Rust's ten tests as scripts, cycles (two, three, a self-dependency), missing and disabled dependencies, a chain through a disabled pass (`[a, c]`, as Rust orders it), escaped and empty names, a 300-pass chain, a 100-pass fan-in, and 400 random scripts. `validate.py` re-derives every row with an independent recursive model |

- **Not over mabda's `rg_*`.** mabda 4.2.0's render graph records GPU work: compute, render and copy nodes, with the
  resources each reads and writes. Rust soorat's graph orders named passes with enable flags and name dependencies, so
  it is soorat's own code (ADR 0002 #28). The search is Rust's, made iterative: a pass's scratch (mark, next
  dependency, parent) stands in for the call stack, so the order matches with no recursion. A 3,000-pass chain is
  tested.
- **Lookup is a scan**, by length and then bytes, where Rust hashes. Ordering costs one lookup per dependency.

**The profiler and capabilities moved to M6** (decided at M4's close, 2026-11-15). Rust soorat re-exports Rust mabda
1.0's `FrameProfiler`, `PassTiming`, `ProfileScope`, `GpuTimestamps` and `GpuCapabilities`, and mabda becomes a
dependency at M6. What M4 found against mabda 4.2.0's Cyrius API, for M6:
- **Capabilities: everything is there.** `gpu_caps_max_texture_2d`, `_max_uniform_buffer` and `_max_bind_groups`
  serve `meets_soorat_requirements`. `webgpu_uniform_fits` and `WEBGPU_MAX_*` serve `check_soorat_uniforms`, whose
  eight uniform sizes are in `src/layout.cyr` (M1).
- **The profiler differs from 1.0's:**
  - no pass timings: 1.0 has `pass_times`, `record_pass`, `total_pass_time_ms`, and `begin_frame` clears them;
    4.2.0 documents a `PassTiming` layout but has none of these;
  - `end_frame` without `begin_frame`: 1.0 times it as 0 ms (it forgets the start after each frame); 4.2.0 times it
    from the last start, or from 0 ns (clock zero) before any;
  - `best_frame_ms` with no history: 1.0 gives `f64::MAX`, 4.2.0 gives 0;
  - no `frame_history`, `export_json` or `export_history_csv`; `ProfileScope` is `profile_begin`/`profile_end`.

  Four of soorat's eight profiler tests use the first two (`profiler_record_pass`, `profiler_begin_clears_passes`,
  `pass_timing_fields`, `profiler_end_without_begin`). All four gaps are filed in mabda (ledger L24).
- **mabda is not a dependency yet.** The plan brings it in at M6, where `error`'s `From<GpuError>` waits for it.
  Probe P5 built a minimal mabda consumer at 0.72 MB through the stdlib fold and 1.52 MB through `[deps.mabda]`
  (§1.4), and the latter pulls samvada and chitra into every compile until L12 lands.

### 5.6 Part c speed

| Bench (extra: no Rust twin) | Cyrius | Notes |
|---|---|---|
| `render_graph/build_forward_with_effects` | 1.98 µs | 7 passes and 8 dependencies: 15 name copies from the freelist, then `_drop` |
| `render_graph/order_forward_with_effects` | 327 ns | 8 dependency lookups and the search, no allocation |

- **`_sr_debug` measured its message before sakshi checked the level.** `execution_order` logs at DEBUG, as Rust's
  does, and each call ran `strlen` over a 60-byte message that DEBUG (off by default) then dropped. It now checks the
  level first, as a disabled `tracing::debug!` does: the order went from 371 to 319 ns (two runs each), and every
  DEBUG site gains the same.

### 5.7 M4's close: the milestone gate on three targets

§7's gate asks for the CPU classes on x86_64 ELF, x86_64 PE and aarch64. Both parity harnesses and the render-graph
tests ran on each, from the same tree:

| Target | How | Core harness (20 modules) | Features harness (3) | `render_graph.tcyr` |
|---|---|---|---|---|
| x86_64 ELF | `cyrius test --bounds` | 20,555 ok, 3,303 accepted, 7 pending, 0 failed | 1,829 ok, 49 accepted (R) | 23 passed |
| aarch64 | `cyrius test --aarch64 --bounds`, under qemu-aarch64 | the same counts | the same | 23 passed |
| x86_64 PE | `cyrius build --win`, under wine | the same counts | the same | 23 passed |

Every row's outcome is the same on all three targets, so the f64-once, correctly rounded and adopted rows hold
bit for bit across them, as pravash's do. `cyrius test` has no `--win`, and `cyrius build` prepends only the
production stdlib leaves. So the PE binaries were built from a wrapper that includes `lib/assert.cyr`,
`lib/overflow.cyr` and `lib/bayan.cyr` before the test file. `cyrius vet` is clean (8 dependencies, none untrusted or
missing).

## 6. M5: science visualization (parts a–d, 2026-11-15; M5 complete)

### 6.1 Part a: the acoustic types and line renderers, the `acoustics` profile

| Module | Rows | Classes | Result |
|---|---|---|---|
| `acoustic` | 81 | A | identical: `acoustic_heat_map` over its edges, NaN, ±∞ and ±1 ulp around each band; both parameter defaults |
| `acoustic_render` | 556 | E | all passing, replayed by tests/parity_acoustics.tcyr: 146 identical to Rust's f32 outputs, 410 accepted (E), all bit-identical to `validate.py`'s f64 reference |

| Function | Rows | f64-once differs from Rust's f32 |
|---|---|---|
| `ray_paths_to_lines` | 213 | 90 (42.3 %): the band average, summed in f32 by Rust, and the f32 sums that overflow (8 × 3e38) |
| `portal_to_lines` | 219 | 206 (94.1 %): corners, tip and head in f64, where Rust rounds every product and sum |
| `coupled_decay_to_lines` | 124 | 114 (91.9 %): exp, log10 and the y scaling in f64 |

- **goonj's inputs.** Rust read goonj 1.4.3's f32 structs; the port reads goonj 2.3.2's (plan §2.5). The oracle builds
  Rust's from f32-representable values, and the harness builds goonj's from the same values widened exactly, so a
  difference is the arithmetic, not the input. goonj has no constructors for a `RayBounce` or `RayPath` (its tracer
  makes them), so the harness and tests build them by goonj's `RB_*` and `RP_*` layouts.
- **The colour rule.** As viz's heat maps (M3): the value Rust passes to `Color::lerp` is computed in f64 and rounded
  once, and the lerp is Rust's f32 sequence. A ray segment's energy is the band average from −0 (Rust's `Sum` starts
  at −0), clamped, or 0 when not finite.
- **Correctly rounded exp and log10.** The decay curve's class-E rows need them, and ganita's f64 tier isn't correctly
  rounded (L1). `scripts/vendor_crmath.py` now writes a second file, `src/crmath_ext.cyr`: kimiya 2.0.1's `exp` and
  `log10` (and, from part b, `cos`) with the 18 functions, 27 tables and 1 constant they reach that `src/crmath.cyr`
  doesn't hold. Its two
  2,048-entry tables cost a binary 33 KB (127,792 → 161,120 bytes for a minimal core consumer), so only the
  `acoustics` profile includes it, and `src/crmath.cyr` is unchanged. The script also follows `const`s now
  (`_KM_INF`).
- **Rust's own rows re-derive** with glibc's `expf`, `log10f` and `logf` modelled as correctly rounded or 1 ulp off,
  per call and per step, as M4 modelled `powf`.
- **goonj's cost.** A minimal consumer is 127,792 bytes, and 457,248 with goonj and hisab: about 329 KB. No name
  clashes with soorat, prakash, impetus or bayan.
- **Static data.** A test compile's static data counts against the compiler's 128 KiB advisory, a warning that fails
  the gate. Measured with a known 128 KiB pad: `cyrius test`'s own leaves 18.7 KB, `src/crmath.cyr` 20.2 KB, goonj
  and hisab 13.5 KB, `src/crmath_ext.cyr` 33.3 KB. And `src/debug_geom.cyr` 32.9 KB, for a 4,112-byte table: a
  top-level bare `var g[N]` is N i64 slots (the Cyrius guide), and seven of soorat's byte buffers were declared that
  way (colour constants, the identity matrix, the full UV rect, the sRGB decode table, the cube faces, the XZ quad,
  the trig table), reserving 8 × their size. As `u8[N]` they save 38,472 bytes of static data in every binary. The
  acoustics harness went from 134,296 bytes (a warning) to 95,832. With prakash, impetus and goonj compiled
  together, a test compile is still 136,208, so the acoustic rows have their own harness. A production build with
  every feature is under the advisory.

### 6.2 Part a speed (`taskset -c 10 cyrius bench`; two runs agreed)

| Bench (extra: no Rust twin) | Cyrius | Notes |
|---|---|---|
| `acoustic/ray_paths_64x8` | 80.5 µs | 512 lines, about 157 ns each: 8 vec reads, an f64 band average, two narrowings, the lerp and the append |
| `acoustic/portal` | 320 ns | 7 lines from an f64 basis |
| `acoustic/coupled_decay_100` | 31.3 µs | 100 steps, about 313 ns each: two correctly rounded exps and a log10 |

### 6.3 Part b: the acoustic meshes

| Function | Rows | f64-once differs from Rust's f32 |
|---|---|---|
| `pressure_map_slice` | 76 | 40 (52.6 %): positions from viz's f64 builder and the slice height `origin.y + y · spacing`; the colours (f64 normalization) are Rust's |
| `mode_pattern_to_mesh` | 69 | 65 (94.2 %): positions and normals; heights and colours are the same either way |
| `directivity_balloon_to_mesh` | 51 | 49 (96.1 %): positions and normals with sin and cos correctly rounded in f64 |

All 196 new rows pass, 154 through `acoustic_render.e.tsv`, so `acoustic_render` is 752 rows (188 identical, 564
accepted E). The cases: empty, unbacked and out-of-range grids, one cell, non-finite values in every colour mode, a
flat slice, a slice height that rounds, a single-column room mode, the balloon's segment minimums, missing tables
(gain 1), missing and NaN gains, zero and NaN front axes, and random grids and balloons. The 1,024 segment clamp is
a ported test (vertex count), not a row: its row alone would have been 665 KB.

- **The balloon's lookup is f32.** The first f64 balloon failed Rust's own `balloon_faces_outward_and_clamps_segments`:
  two bottom-pole triangles wound inward. With f32 π (3.1415927, above π), sin θ at the bottom pole is −8.7e-8, so
  the lookup angle acos(dir · front) there is π/2 ± a few 1e-8 depending on longitude. The test's azimuth table
  {0, π} ties at π/2, so neighbouring pole vertices took gains 1.0 and 0.8, radii 1.1 and 1.08: a jagged pole. In f32
  the noise rounds away and every pole vertex ties alike. The lookup is an index, so it now follows Rust's f32
  sequence (D4 rule a), sin, cos and acos correctly rounded to f32; the vertices stay f64 (rule b). The nearest-index
  compare is an unsigned compare of the f32 distance's bits, which is `total_cmp` for non-negative values.
- **goonj's ModeVisualization** has a physics constructor (`soorat_mode_visualization_for_shoebox`) but none for a
  given pattern, so the harness builds one by goonj's `SMV_*` layout.

### 6.4 Part b speed (`taskset -c 10 cyrius bench`; two runs agreed)

| Bench (extra: no Rust twin) | Cyrius | Notes |
|---|---|---|
| `acoustic/pressure_slice_32x32` | 182 µs | 1,024 cells, about 178 ns each: two vec reads, the normalization, the heat map, 4 vertices |
| `acoustic/mode_pattern_32x32` | 159 µs | 1,024 samples through viz's height field (M3's 32² terrain: 98 µs), plus the vec reads and callbacks |
| `acoustic/balloon_32x64` | 1.76 ms | 2,145 vertices, about 820 ns each: an f32 acos and a 37-azimuth nearest scan per vertex |

### 6.5 Part c: the thermal renderers, the `thermo` profile

| Function | Rows | f64-once differs from Rust's f32 |
|---|---|---|
| `thermal_grid_to_mesh` | 46 | 31 (67.4 %): viz's f64 builder; the colours are Rust's |
| `temperature_profile_to_lines` | 47 | 39 (83.0 %): origin + direction · (i · dx) in f64, where Rust narrows each first |
| `cycle_diagram_to_lines` | 47 | 35 (74.5 %): origin + normalized · scale in f64 |
| `thermal_network_to_lines` | 47 | 42 (89.4 %): the circle with cos and sin correctly rounded in f64, and the crosses about it |
| `heat_flux_to_arrows` | 49 | 42 (85.7 %): magnitude, direction, length and head in f64 |

`thermo` (12 rows: the heat map, both defaults) is class A. All 248 rows pass; `thermo_render` has its own replay,
`tests/parity_thermo.tcyr`, 47 identical and 189 accepted E.

- **ushma's types are f64 on both sides.** Rust ushma 1.4.0's structs hold f64 as ushma 2.0.0's do; Rust narrows with
  `as f32` before its f32 arithmetic. So, unlike acoustics, the oracle feeds any f64 (`f:` tokens), not just
  f32-representable values. The harness and tests build ushma's structs at their documented layouts through typed
  pointers (`_sr_us_grid` and the other casts in `src/thermo_render.cyr`).
- **An f32 overflow can change an output's length.** A flux of (1e30, 1e30): Rust's f32 square overflows, its
  magnitude is infinite and the arrow is skipped; in f64 the magnitude is 1.4e30 and the arrow draws. `validate.py`
  wrote class-E rows by filling Rust's row's token structure (`g_tokens`), which kept Rust's empty `v:0`; it now
  writes a fresh token list (`seq_tokens`). The acoustic side table came out byte-identical, since none of its rows
  changed length.
- **Rust's network re-derives** by reading each node's position from its middle cross line, checking it is Rust's f32
  formula with `cosf` and `sinf` within 1 ulp of correctly rounded, and re-deriving everything else from it.
- **ushma's cost.** A minimal consumer is 127,792 bytes, and 840,104 with ushma and hisab: about 712 KB, much of it
  the bayan ushma includes for its JSON (bayan's tables are ~372 KB). hisab resolves to 3.5.0 (goonj is declared
  first; ushma pins 3.4.1, L11).
- **Static data.** A bare test compile is 45,368 bytes; optics with physics-debug adds 40.4 KB, acoustics 46.9 KB,
  thermo with its renderers 60.0 KB (105,352). No two of those fit together under the 128 KiB advisory, so each has its
  own replay. `cos` moved from `src/crmath_ext.cyr` into `src/crmath.cyr`: it is one function on `sin`'s tables, and
  the thermo profile would otherwise have carried `crmath_ext`'s 33 KB of exp and log10 tables.

### 6.6 Part c speed (`taskset -c 10 cyrius bench`; two runs agreed)

| Bench (extra: no Rust twin) | Cyrius | Notes |
|---|---|---|
| `thermo/grid_32x32` | 168 µs | 1,024 cells through viz's heat-map builder |
| `thermo/flux_32x32` | 204 µs | 1,024 arrows (3,072 lines), about 200 ns each |
| `thermo/network_32` | 15.0 µs | 32 nodes: 32 correctly rounded cos/sin pairs, 32 edges, 96 cross lines |
| `thermo/profile_100` | 9.5 µs | 99 lines |

### 6.7 Part d: the fluid renderers, the `fluids` profile

| Function | Rows | f64-once differs from Rust's f32 |
|---|---|---|
| `particles_to_quads` | 52 | 41 (78.8 %): each corner position ± size/2 in f64; the colours are Rust's |
| `particles_to_billboards` | 49 | 45 (91.8 %): (position ± right · size/2) ± up · size/2 and right × up in f64 |
| `shallow_water_to_mesh` | 42 | 31 (73.8 %): viz's f64 height-field builder over height · y_scale |

`fluid` (8 rows: the heat map, `ParticleColorParams::default`) is class A, replayed by `tests/parity.tcyr`. All 151
rows pass; `fluid_render` has its own replay, `tests/parity_fluids.tcyr`, 26 identical and 117 accepted E.

- **pravash's types are f64 on both sides**, as ushma's are: Rust pravash 1.3.0's `FluidParticle` and `ShallowWater`
  hold f64, so the oracle feeds any f64. The harness and tests build `PvFluidParticle` records and a `PvShallowWater`
  (its `height` column) through pravash's typed pointers.
- **A particle's colour value is computed in f64 and narrowed once** (speed over max(max_velocity, 0.001), density or
  pressure over its maximum), then the heat map is Rust's f32 sequence. `max_velocity` stays f32, as Rust's field is;
  its 0.001 floor is the f32 constant widened.
- **The water surface keeps Rust's guards**: fewer than 2 samples a side, a spacing that is not positive and finite
  as f32 (a dx of 1e300 narrows to infinity), or heights that don't cover nx · ny give an empty mesh. The origin is
  viz's f32 field, −(n − 1) · dx / 2 rounded once.
- **pravash's cost.** With the bayan and thread leaves it uses, pravash adds ~457 KB to a minimal consumer's binary.
- **Static data.** `dist/pravash.cyr` adds 81.5 KB to a test compile: 126,904 bytes with the bare library, and
  127,848 with the fluid renderers and their replay, 3.2 KB under the 128 KiB advisory. Of pravash's share, an 8 KB
  trace buffer and the 14.5 KB `{:?}` escape table that only its `ai.cyr` reads are carried unused; filed as L25. The
  harness's three file-name buffers were bare `var g[128]` (1 KB each); they are `u8[128]` now.

### 6.8 Part d speed (`taskset -c 10 cyrius bench`; two runs agreed)

| Bench (extra: no Rust twin) | Cyrius | Notes |
|---|---|---|
| `fluid/particles_quads_1000` | 303 µs | 1,000 velocity-coloured quads (4,000 vertices), about 300 ns each |
| `fluid/particles_billboards_1000` | 278 µs | 1,000 billboards, the default solid colour |
| `fluid/shallow_water_64x64` | 476 µs | 4,096 vertices through viz's height-field builder, 3,969 quads |

### 6.9 M5's close: the milestone gate on three targets

All five parity harnesses and M5's three renderer test files ran on each target, from the same tree (`c3a42ba` and
the close's documentation):

| Target | How | Core (23 modules) | Features (3) | Acoustics | Thermo | Fluids | Renderer tests |
|---|---|---|---|---|---|---|---|
| x86_64 ELF | `cyrius test --bounds` | 20,656 ok, 3,303 accepted, 7 pending, 0 failed | 1,829 ok, 49 accepted (R) | 188 ok, 564 E | 47 ok, 189 E | 26 ok, 117 E | 50, 36, 22 passed |
| aarch64 | `cyrius test --aarch64 --bounds`, under qemu-aarch64 | the same | the same | the same | the same | the same | the same |
| x86_64 PE | `cyrius build --win --locked`, under wine | the same | the same | the same | the same | the same | the same |

Each harness's per-function and side-table lines are identical on the three targets, and every row passes on each, so
every row has the same outcome on all three. No build or run warned.

- **A PE test binary is built from a wrapper** that includes `lib/assert.cyr`, `lib/overflow.cyr` and
  `lib/bayan.cyr` before the test file, as at M4 (§5.7): `cyrius test` has no `--win`.
- **`cyrius build --features` resolves only the features it is given**, and writes `lib/` and `cyrius.lock` unless
  `--locked`. With `thermo` alone, ushma's pin (L11) resolved hisab 3.4.1 and rewrote `lib/hisab.cyr`; it is goonj,
  declared first, that makes the full resolve choose 3.5.0. The lock was restored (a full-feature `cyrius deps`, then
  `--locked` clean), and the thermo binaries were built with `--locked --features acoustics,thermo`, so every
  target ran the same hisab. A consumer of `dist/soorat-thermo.cyr` that declares ushma alone gets hisab 3.4.1: the
  thermo replay has not run against it, which L11's fix (ushma moving to 3.5.0) makes moot.
- **Each feature is built alone.** With every feature, a build includes every dependency, and goonj's and pravash's
  `logging_init` collide (L20).

**`em_render` (D7).** bijli 2.0.0 has not shipped (its port is at its M5; the visualization types `em_render` reads
are its M7), so 2.0.0 goes without the `em` feature and `em_render` follows in 2.1.0. Its 37 Rust tests and 15
public items (17 with their re-exports) are now deferred in the ledgers, with that reason.

### 6.10 Part 0c: the producer-free modules against the correct value (2026-12-01)

`acoustic`, `thermo` and `fluid` (`[lib]`) are re-derived by `validate.py`'s `m5_core_reference`, every token built
there: each heat map is `visualization_heat_map` (`_ref_heat_map`), and the defaults are the code's constants, Rust's
decimal literals each rounded once to f32 (0.392, 0.584, 0.929, 0.2, 10.0; ADR 0003's constants rule), its enums, the
100 steps and the f64 1000s. Every heat-map channel is one exact operation: s = (t − stop)/0.25 is exact (Sterbenz),
and 1 − s lies on f32's grid in each band (t's quantum there is 2^-25 or 2^-24, so s's is 2^-23 or 2^-22), so no
input rounds. Rust 1.2.0 and the port were right on all 101 recorded rows (no ADR 0002 row). 27 emitted rows give
`thermo` and `fluid` the edges `acoustic` had (±0, 2^-149, the smallest normal, each stop ± 1 ulp, the ends, ±∞) and
`acoustic` its subnormal: 82, 24 and 22 rows, class A. Pointing any wrapper at `signed_value_color` fails 16–75 rows;
dropping the clamp fails 4 in each. The renderers (`acoustic_render`, `thermo_render`, `fluid_render`, with their
`.e.tsv` side tables) are the next bites.

### 6.11 Part 0c: the fluid renderers against the correct value (2026-12-01)

`validate.py`'s `fluid_render_reference` evaluates each output exactly and rounds it once: pravash's values are
inputs; the `as f32` casts and soorat's own sub-calls (the heat map, `heightfield_mesh`) are the functions' own steps;
pravash's `speed()` enters at its correct value, |v| rounded once to f64 (ADR 0003's dependency rule). A colour is the
heat map of the exact t (each channel 4t, 2 − 4t, 4t − 2 or 4 − 4t rounded once); the water keeps its dx and heights
h·y_scale exact through `_hf_core`, and its guard takes the exact dx. Rust 1.2.0 (ADR 0002 #52):

| Function | Rows | Rust wrong | The previous port wrong |
|---|---|---|---|
| `particles_to_quads` | 58 | 41 of 52 recorded (466 values) | 15 (112) |
| `particles_to_billboards` | 51 | 46 of 49 recorded (1,489 values) | 27 (196) |
| `shallow_water_to_mesh` | 54 | 33 of 42 recorded (1,430 values; 2 change length) | 33 (856) |

On the 20 emitted rows Rust is wrong on 11 and the previous port on 12. The colour's cancellation is the largest
effect: with density 998.2 over 1000 the green channel 4·(1 − t) is 0.0071999999 exactly, 6 ulp from what t narrowed
first gives. **The guard changes behaviour**: a dx past f32's range (10^300) is finite, so the mesh is built with
vertices at ±∞, and a dx below it (10^-50) builds one at ±0, where Rust (and the earlier port) returned no mesh.
The maintainer confirmed this reading (2026-12-01): accuracy is the oracle, Rust only the functionality, so a guard
tests the exact operand against its declared threshold.

The port: corners and normals as exact sums (`_sr_fl_add2`, `_sr_fl_add3`) unless the f64 result is provably within
one f32's reach (`_sr_fl_safe`, inline in the billboards' loop); `_sr_fl_heat` rounds each channel's exact terms through
`_sr_rq32`; the velocity colour is certified from pravash's estimate (`_sr_fl_heat_fast`) and computed from the correct
speed (`_sr_fl_speed`) only when undecided; the water's heights go to `src/viz.cyr`'s `_sr_hf_build` with the y scale
as a common height scale (new: `sp[4]`, and the zero signs of exact differences, `_sr_hf_zsign`; 1 for `terrain` and
`heightfield_mesh`, whose rows are unchanged). All 23 mutants fail rows or tests (three by hanging the replay: a
comparator with the wrong sign never settles). Speed (recorded on core 10, 2026-12-02): `fluid/particles_quads_1000`
280 → 319 µs, `fluid/particles_billboards_1000` 258 → 453 µs, `fluid/shallow_water_64x64` 451 → 488 µs; the exact speed
alone, run for every particle, had cost 2.1 ms, and the corners' exact sums without the inline test 678 µs.

### 6.12 Part 0c: the thermal grids, profiles and cycle diagrams against the correct value (2026-12-01)

`validate.py`'s `thermo_render_reference` evaluates each output exactly and rounds it once: ushma's values are inputs;
the `as f32` casts, the f32 arithmetic on them and soorat's own sub-calls (`unit_t`, the heat map, `with_alpha`,
`xz_heatmap_mesh`) are the functions' own steps. A grid's edge is origin + i·spacing from the f64 values, its colour the
heat map of `unit_t`'s exact clamped quotient (each channel rounded once) or the base colour with alpha = t·alpha
clamped; a profile's sample is origin + direction·(i·dx), its colour the heat map of the exact mean place
((t0 − min) + (t1 − min))/(2·range); a diagram point is origin + ((p − min)/range)·scale, the P-v origin
origin.x + pv_offset exactly. A range is max(max − min, f64::EPSILON) exactly. A non-finite term follows IEEE 754 on the
exact terms, a finite one counting by its sign beside an infinity (`_th_proxy`). Rust 1.2.0 (ADR 0002 #53):

| Function | Rows | Rust wrong | The previous port wrong |
|---|---|---|---|
| `thermal_grid_to_mesh` | 65 | 35 of 46 recorded (956 values: x and z edges, every channel) | 36 (852) |
| `temperature_profile_to_lines` | 65 | 41 of 47 recorded (450 values: positions and colours) | 29 (120: colours) |
| `cycle_diagram_to_lines` | 53 | 35 of 47 recorded (206 values) | 0 |

On the 43 emitted rows Rust is wrong on 29 and the previous port on 27. Of Rust's 1,612 wrong recorded values 1,352 are
one ulp off, 238 two to 16 and 22 more. The previous port narrowed the grid's origin and spacing and each normalized
place to f32 first: its edges and the cancelling channels (2 − 4t, 4t − 2, 4 − 4t) carry that rounding.

The port: every output takes its f64 evaluation where a bound (slack 2^-50, four times the error) proves it rounds to
one f32; a zero product (o plus a signed zero) and a t every step of which is exact (TwoSum and TwoProduct say so: a
band's edge t = ¼, ½, ¾, common in round data) decide at once; else `_sr_th_round` bisects between the bound's f32 ends
on the exact sign of N − m·D, N and D sums of products of up to four f64 factors in `src/crsum.cyr`'s accumulator
(`_sr_xs_prodn`), which spans f64's whole range. Without those two tiers the benches ran 6× (grid) and 30× (profile)
slower: a profile's y and z are 0 at every sample, and a band's edge put a grid's cells on the exact path. Edges and
samples are o + e·(k·d) (`_sr_th_lin`; |e·d| ≥ 2^1100 is ±∞ outright); the heat map of an exact A/B decides its sign,
the clamp and the band by exact signs (`_sr_th_heat_x`) after the interval test (`_sr_th_heat_iv`); diagram points are
((o1 + o2)·R + (v − min)·s)/R (`_sr_cd_coord`, its fast path inline in the diagram loop). `src/viz.cyr`'s
`sr_xz_heatmap_mesh` becomes `_sr_xz_mesh` with an edge function, so the grid supplies its f64 edges (viz's own rows
unchanged). `tests/thermo_render.tcyr` widens the slack to 2^-20, sending every value down the exact path, in 3,600
seeded comparisons and 40 whole cycle diagrams (wide magnitudes, ±0, and inputs within 4 ulps of a channel's, a point's
or an edge's midpoint) and requires the same bits. Mutation checks (51, in three passes): every exact path, zero sign,
guard, bound, bracket, stand-in and exactness test fails rows or tests (the survivors brought the rows for tiny negative
edges, a range of exactly EPSILON, huge cancellations, an overflowing k·dx, an infinite max and differences that round
onto a band's edge, and found 0·∞ taken by the fast path, now refused); equivalent: a positive place's stand-in (NaN and
−∞ colour alike). Three paths the first pass showed equivalent were simplified away: a zero red left to the exact path,
the channel bracket's one-step widening, and |o| in the diagram bound. Speed (recorded on core 10, 2026-12-02):
`thermo/grid_32x32` 175 → 157 µs (its colour now f64 with an interval test, where `unit_t` and the f32 heat map ran
before), `thermo/profile_100` 9.4 → 15.7 µs, and the new `thermo/cycle_2x100` 25.6 µs (the previous port 18.6 µs, side
by side on core 4).

### 6.13 Part 0c: the thermal networks and flux arrows against the correct value (2026-12-01)

`validate.py`'s `network_exact` places node i at angle 2πi/n exactly (TAU is 2π under the constants rule, as debug's
circles), each coordinate c + r·cos or c + r·sin, a cross's end one exact term more, decided by decimal sin and cos
at a precision raised until the rounding is (`_nw_coord`); colours are the profile's exact mean place. `flux_exact`
takes |q| = √(qx² + qy²) exactly, the largest the stored max_magnitude or the largest exact |q|, and every coordinate
B + W/√R and channel p·√(|q|²/max²) + q0 by exact signs of squares (`_fl_coord`, `_fl_heat`, bisection over f32).
Rust 1.2.0 (ADR 0002 #54):

| Function | Rows | Rust wrong | The previous port wrong |
|---|---|---|---|
| `thermal_network_to_lines` | 58 | 44 of 47 recorded (2,482 values) | 44 (2,477) |
| `heat_flux_to_arrows` | 68 | 42 of 49 recorded (2,808 values; one arrow Rust skipped) | 27 (846: colours) |

On the 30 emitted rows Rust is wrong on 28 and the previous port on 27. The previous network port shared Rust's
f32-π angle; its flux positions were right on every recorded row and its colours, t narrowed first, were not.

The port: a node's coordinates go through `src/debug_geom.cyr`'s exact circle path (`_sr_circ_pos`), a cross's ends
through `_sr_nw_pos`, the same with one more exact term, both with that path's 2^-130 gap (plan §5); colours through
`_sr_tp_color`. A flux arrow follows Rust's order in f64 with a bound (16 slacks of the terms' magnitudes) wherever |q|
and the largest are finite in f64, and otherwise bisects on exact signs of α√X + β√Y over big numbers (`_sr_fx_pcmp`,
`_sr_fx_hcmp`); the clamp, the EPSILON guard and the choice of the largest compare squares exactly where f64 can't tell.
Mutation checks (33): every exact path, sign, coefficient, guard, comparison, zero rule, gate and fast check fails rows
or tests; the survivors brought rows (a Niven cross f64 rounds onto a tie, an exact zero tip f64 misses, a largest past
f64's range, a |q| past it under a stored largest, an arm's z and a subnormal tip f64 rounds past a midpoint) and
removed three checks shown to change nothing (the stored largest's EPSILON floor, the per-component and the scale and
spacing ranges); equivalent: the circles' accurate-path bound taken one-sided (2^-130, as in debug). Speed (recorded on
core 10, 2026-12-02): `thermo/flux_32x32` 207 → 321 µs, `thermo/network_32` 14.9 → 16.2 µs. The first version ran the
flux at 965 µs: its colours bisected an exact band edge (t = ½ in round data) over 30 steps and its square comparisons
all took big numbers. Exact edges now return at once, squares compare in f64 when TwoProduct and TwoSum say they are
exact, and each coordinate checks its f64 bits against the midpoint pattern inline (fluid's window test, its margin tied
to the slack).

### 6.14 Part 0c: acoustic ray paths and pressure slices against the correct value (2026-12-01)

`validate.py`'s `ray_exact` colours a segment start.lerp(end, 1 − e) channel by channel at its exact value, e the
exact Σ energies / 8 clamped to [0, 1] (0 when the sum isn't finite); `pressure_slice_exact` takes the slice's height
and edges origin + i·spacing exactly and its colour the heat map of unit_t's exact quotient (or `signed_t`'s, already
one rounding). Rust 1.2.0 (ADR 0002 #55):

| Function | Rows | Rust wrong | The previous port wrong |
|---|---|---|---|
| `ray_paths_to_lines` | 217 | 147 of 213 recorded (920 values) | 140 (730) |
| `pressure_map_slice` | 79 | 56 of 76 recorded (1,404 values) | 46 (912) |

The previous port narrowed the band average and t to f32 before Rust's f32 lerp and heat map. Its exact replacements are
thermo's exact-quotient helpers, which acoustic makes three users of: they moved from `src/thermo_render.cyr` to
`src/viz.cyr` as `_sr_xq_*` (the N/D bisection on the xs accumulator's signs, o + e·(k·d), the f64 grid edge, the heat
map of unit_t's exact quotient), with thermo's rows unchanged. A ray channel takes its f64 value within a bound, else
(8b + (a − b)·S)/8 exactly; the clamp's ends compare S with 0 and 8 exactly (`_sr_exact_sign`) where f64 can't tell, and
at t = 0 or 1 the f64 sequence is exact. `tests/acoustic_render.tcyr` widens the slack to 2^-20 on 800 seeded bounces
and requires the same bits. Mutation checks (14): every exact path, coefficient, clamp state, bound, the first segment's
t and the slice's heat map and height fail rows or tests (two through unit checks of what f32 rows can't reach: an
energy sum past f64's largest, an infinite origin beside an overflowing y·spacing); equivalent: S exactly 0 or 8 taken
by the interior formula, exact there too; and an exact zero's sign rule was removed (an interior channel can't end at
−0). Speed (recorded on core 10, 2026-12-02): `acoustic/ray_paths_64x8` 78.5 → 129 µs, `acoustic/pressure_slice_32x32`
188 → 168 µs. The first version took 580 µs on the rays: green to red keeps blue at 0, so every segment's blue was an
exact 0 and went to the exact path; a channel equal at both ends now returns its exact f64 sequence.

### 6.15 Part 0c: acoustic portals against the correct value (2026-12-01)

`validate.py`'s `portal_exact` takes `normal_to_basis` exactly: r = n × ref and w = r × n are polynomials in n, right
is r/max(√R, ε) and up w/(rlen·max(|u|, ε)) with |u|² = R·N/rlen² (r ⊥ n), so a coordinate is a rational part plus up
to two terms k/√s, whose sign against a midpoint `_sgn_rad` decides by two squarings. Rust 1.2.0 is wrong on 206 of
219 recorded rows (3,137 values; ADR 0002 #56); the previous port (the same steps in f64, rounded once) is right on all
of them and on the 5 emitted rows, where Rust is wrong on 3.

The port keeps Rust's order in f64 as the fast path while the inputs are finite, with one bound per axis of 33 slacks of
the terms' magnitudes mg (|x| ≤ mg·(1 + 7u), so it covers 16 slacks of mg + |x|; ε's floors are continuous, so f64
taking one differently moves x by less than that). Two exact tiers skip the bound: a corner whose right and up terms are
zeros by their exact factors is p ± 0 ± 0, and an arm with no radical term (r_i or hs zero) whose f64 steps TwoProduct
and TwoSum find exact is its f64 value, a tie included. Otherwise, or where the bound straddles a midpoint, it builds
the exact data once per portal (R, N, w and the floors' cases as big numbers) and bisects on the exact sign
(`_sr_po_sgn`). The tip is `_sr_xq_lin`'s, its fast check inline. Zero signs come from Rust's chain when every term is a
zero, decided by exact factors (w's components are single products or sums of squares, so they never cancel).
`_sr_xq_lin_ok` and `_sr_xq_quot_ok` now skip TwoProduct when both factors have at most 26 significant bits
(`_sr_xq_narrow`: any f32 widened), so an f32-sourced tie costs a TwoSum. `tests/acoustic_render.tcyr` widens the slack
to 2^-20 on 300 seeded portals (normals below ε, at the 0.99 switch, wide) and requires the same bits, and checks
against `portal_exact`'s values two tips (1 + 3·2^-24 less 2^-61, a midpoint f64 rounds the wrong way; 1 + fl(3n)
cancelling to about 2^-31, 3n's rounding error past the midpoint spacing) and six coordinates that cancel to near a
midpoint, one per bound or tier: a corner and an arm of normal (3, 0, 4) (fl(0.8)'s error), a corner whose right term is
zero and up term not, and three radical-free arms each with one inexact step (p + n·len, tx − n·hs, n·hs).
`tests/thermo_render.tcyr` puts an inexact product of two 27-bit factors on a midpoint (`_sr_xq_narrow`'s width).
Mutation, in two rounds, the second on the final tiers: every mutant killed but four equivalents (the floors in the fast
condition, removed: max is continuous; the zero check before a bound: an interval off zero fixes the zero's sign and
`_SR_XQ_TINY` makes an exact zero straddle; n·len's exactness in the arm tier, implied by n·hs's as hs = len·0.2f only
adds bits; `_sr_xq_quot_ok`'s narrow branch answering 1: an exact q·b with q = RN(a/b) is a, none in 1.8 million near
misses). Speed: `acoustic/portal` 315 → 702 ns (2.2×; the first exact cut ran 2.3 µs before a per-axis bound, the exact
tiers and `_sr_xq_narrow`).

### 6.16 Part 0c: acoustic room modes against the correct value (2026-12-02)

`validate.py`'s `mode_pattern_exact` takes `mode_pattern_to_mesh`'s HeightField and heights as its own intermediates,
as `generate_terrain`'s (§5, ADR 0002 #42): vertex i of an axis sits at −size·0.5 + i·size/(n − 1) exactly (one sample:
−size·0.5 + 0·0), a height is the sample v (0 when not finite) times height_scale exactly (every height +0 when the
scale isn't finite, since v·scale then never is), and `_hf_core` takes the slopes over those heights and the exact
spacing. A colour is the heat map of the exact v·0.5 + 0.5, or `signed_rgba` of v. Rust 1.2.0 (ADR 0002 #57):

| Function | Rows | Rust wrong | The previous port wrong |
|---|---|---|---|
| `mode_pattern_to_mesh` | 93 | 65 of 69 recorded (1,625 values: 1,226 by one ulp, 374 by 2–16, 25 by more) | 58 (988) |

The previous port narrowed the origin, the spacing and the heights before the height field, and t before the heat map.
The port now places x and z with `terrain`'s `_sr_tr_pos` (n − 1 cells), rounds y once from the exact v·height_scale
(`_sr_xq_lin` with origin −0, so a zero product keeps its sign), and hands `src/viz.cyr`'s `_sr_hf_build` the samples
with the height scale as its g. The heat map of v/2 + ½ is unit_t(v, −1, 1)'s, so `_sr_xq_unit_heat` takes it (the heat
map clamps as unit_t does). `signed_value_color` branches on t ≥ 0: a negative v that rounds to −0 is blue (0, 0, +0),
not red (−0, 0, 0), which also corrects the slice (`_sr_ac_signed`, a quotient below 2^-150; no recorded row reaches
it).

goonj's samples are f64 over its whole range, as pravash's water heights and dx are (§6.11), and the height-field
builder assumed f32-sized ones. An f64 slope past 2^511 squared to ∞, so the normal read 0 where it is 0.7071. A slope
factor c·g/(k·d) that underflowed (dx 2^1023 under a y scale of 0.7·2^-60) made the slope 0. And the exact comparator
expanded the slopes into products on the fixed-range accumulator (2^-2148 to 2^2140): subnormal heights beside a
near-tie put a term below its range, and the write landed before the buffer. The water crashed there (SIGSEGV), and
HEAD's water rows passed only because none reached it. The exact path is now big numbers (`_sr_hf_exact`): the normal
is (X, Y, Z)/√S with X = Ax·Bz, Y = Bx·Bz, Z = Az·Bx and S = X² + Y² + Z², an axis's slope A/B with
A = (h[lo] − h[hi])·c·g·sgn(d) and B = k·|d|. A candidate comes from them scaled into f64 (each within 2^-52); where
± 2^-48 of it doesn't decide, `_sr_step32` bisects on the exact sign of C² − m²·S. A vertex whose f64 slopes pass 2^500
takes it at once, and so does every vertex when a slope factor is below 2^-1000 (for a nonzero g). A zero slope there
is decided exactly (its rule, equal heights or g 0), never from an f64 that may have underflowed. An infinite spacing's
zero slope takes the sign of h·g's difference (`_sr_hf_gdiff`; terrain's g is 1). The accumulator comparator
(`_sr_hf_cmp` and its terms) is gone; `terrain`, `heightfield_mesh` and the water are unchanged on their rows.

24 emitted room-mode rows (probe P30) and 6 water rows (probe P27) pin each step: see ADR 0002 #57. HEAD's port is wrong
on three of the water rows (normals of 0 for 0.7071 and 3.0·10^-19, and an 11-bit subnormal factor's slopes off by more
than 16 ulps) and crashes on the subnormal two. `tests/acoustic_render.tcyr` builds 240 seeded patterns (samples
moderate, near f64's smallest, past 2^1800 and over the whole range, NaN and −∞ among them, sizes and scales of every
sign, one-column grids, every colour mode) with the fast paths' bounds off (`_sr_xq_slack` and `_SR_HF_SLACK` at 2^-20,
`_SR_HF_WIDE` at 0, so every normal takes the big-number path) and requires the same bits. Mutation: 23 mutants of the
new paths: all fail rows or tests (the big-number comparator's wrong signs by hanging the replay) but two equivalents, g
taken as 1 beside a non-finite height scale (every height is then +0 and every slope an exact zero, so g never reaches
an output; kept as `_sr_hf_build`'s finite-g contract) and the candidate's own check in `_sr_hf_exact3` (without it
`_sr_step32` starts from the same candidate); a branch for a zero component in the comparator, unreachable, was removed,
and rule 2's zero difference under g = 0 gained a row. Speed: `acoustic/mode_pattern_32x32` 155 → 181 µs (+17%;
interleaved with HEAD on one core, 178 → 208 µs). The height-field builder's other users hold:
`fluid/shallow_water_64x64` 488 → 492 µs and `terrain/generate_256x256` 6.05 → 6.16 ms, within the run's noise (the
untouched `acoustic/portal` and `color/lerp` moved 1–3% too); the first cut, with the inline component checks moved into
a function and the range test on |s| through calls, cost them 5%, and one comparison on 1 + sx² + sz² replaced it.

### 6.17 Part 0c: acoustic directivity balloons against the correct value (2026-12-02)

`validate.py`'s `balloon_exact` takes θ = π·i/lat and φ = 2π·j/lon exactly (π exact: ADR 0003's constants rule), the
direction (sin θ cos φ, cos θ, sin θ sin φ), the front normalized exactly (its guard on the exact length), the lookup
angle acos(d·front) and its nearest azimuth at exact distances, and the gain as the exact band mean S/8 of goonj's f64
gains (a missing or non-finite one 1, S summed from −0 as Rust does). A position is c + d·r with r = base + gain·scale,
the normal d, the UVs j/lon and i/lat, the colour the heat map of S/8, each rounded once. The lookup compares c with
cos m at rising decimal precision for each midpoint m of two azimuths; a direction product is taken as rational where
it lies within 10^-150 of a k/4 at 200 digits. Rust 1.2.0 (ADR 0002 #58):

| Function | Rows | Rust wrong | The previous port wrong |
|---|---|---|---|
| `directivity_balloon_to_mesh` | 87 | 49 of 51 recorded (16,978 values: 6,621 by one ulp, 7,576 by 2–16, 2,781 by more) | 49 (15,463), and all 36 emitted |

Rust's f32 π sits 8.7·10^-8 above π, so every angle moves and components near zero are off by many ulps; the previous
port kept that π for Rust's lookup sequence (`PART0`) and narrowed the gain before the heat map. The port now builds
the direction from `src/debug_geom.cyr`'s angle data and primitives' `_sr_trig_prod`, as the sphere does, and
rounds each position from f64 within a bound, else from big numbers (`_sr_bl_posx`: r exactly from the gains, d exactly
where rational, else a triple-double within 2^-140). A product of irrational factors is rational only where it is
(sin(θ+φ) + sin(θ−φ))/2 or (cos(θ−φ) − cos(θ+φ))/2 with two of Niven's cosines or the pentagon pair cos 36° − cos 72° =
½ (Conway and Jones), always a k/4; `_sr_circ_drat` names those from the angles' integers, so c + ¾·r or c + ¼·r on an
f32 midpoint rounds to even. A unit test checks the classification against a numeric one for every product over grids
up to 24 × 30. The lookup takes θ̃ = acos(c̃) in f64 within eθ (2δc/√(1 − |c|), or √(8(1 − |c| + δc)) near the poles),
decided when every other azimuth is farther by 2eθ; else it compares pairwise against m by the exact sign of P² −
cos²m·F (c = P/√F; `_sr_mp_sc`'s cos m within 2^-160) with the signs of P and cos m. Where those bounds don't decide it
takes the tie (the first azimuth), as slerp does: θ = m only for m = 0 with d·front = 1 (front (0, 3, 0) at the pole
between ±¼), and elsewhere never, cos of a nonzero rational being transcendental. The colour's band comes from exact
signs of S against 0, 2, 4, 6 and 8 on `src/crsum.cyr`'s accumulator (TwoSum's distillation overflowed on gains of
1.7·10^308: a row caught it), its channels (c ± S)/2 from `_sr_cr_sum_f32`, or big numbers past 2^1000. The heat map
is continuous at its band edges, so the comparisons' strictness there never changes a colour.

36 emitted rows (probe P30) pin each step: see ADR 0002 #58. `tests/acoustic_render.tcyr` builds 120 seeded balloons
with `_sr_xq_slack` at 2^-20 and requires the same bits. Over grids up to 64 × 64, 6,964 direction products are rational
and 5,812 of their triple-doubles are not exactly the k/4, so the exact naming is what makes those ties right. Mutation:
26 mutants: 20 fail rows or tests (three through unit tests only: the pentagon branch through the classification check,
two comparator faults through the agreement test); three marked code that could not change an output, now removed (a
bound check on the big-number position, whose nearest f32 is the answer whether or not the bound decides; an infinite
front's special case, which NaN's comparisons already give; an exact zero factor's shortcut, whose triple-double is
exactly 0 at a quadrant); three are equivalent: a different sound bound on the lookup near the poles, and two faults in
the one-pass lookup's tie tracking (a later duplicate taking over, duplicates counted as rivals), which leave a zero
margin and so the exact path, which is right. Survivors pointed at rows: lookups where f64's acos misjudges (rings at
π/64, π/50, π/40), ties that round down as well as up, the comparator's both-negative case (π − atan 2^-20), gains whose
partial sums pass f64's largest. Speed: `acoustic/balloon_32x64` 1.73 → 1.39 ms (−20%; interleaved with HEAD on one
core, 1.72 → 1.38 ms). The first exact cut ran 5.5 ms: every coordinate whose d is an exact zero (the poles, where sin φ
or cos φ is 0) landed on 0 in f64 and went to big numbers, and the lookup made two passes calling helpers per azimuth;
an exact zero d now gives c at once, and the lookup is one pass of bit operations.

### 6.18 Part 0c: acoustic decay curves against the correct value (2026-12-02)

`validate.py`'s `decay_exact` takes t = i·T/(n − 1) exactly and each factor as 10^(−6t/RT60) (τ = RT60/(6 ln 10), ln 10
exact under the constants rule), 1 for RT60 = +∞, or e^(−t·2^23) for RT60 ≤ 0 or NaN (τ = f32::EPSILON); E = aₑFₑ + aₗFₗ
with aₑ the clamped amplitude and aₗ = 1 − aₑ exactly, raised to 1e-10f32 by Rust's NaN-ignoring `max`; dn =
clamp(10·log10 E/min(D, −1), 0, 1); the point (o.x + t·x_scale, o.y − dn·y_scale, o.z) and the colour
early.lerp(late, 1 − f), f = aₑFₑ/E (½ at the floor), each rounded once. Where log10 E or f is rational it is exact;
elsewhere E, log10 E and f are intervals at rising decimal precision until both ends round to one f32 (a term more
than P + 60 digits below the other is bounded, not evaluated: e^(−2.5·10^7) would never finish). Rust 1.2.0 (ADR 0002
#59):

| Function | Rows | Rust wrong | The previous port wrong |
|---|---|---|---|
| `coupled_decay_to_lines` | 174 | 116 of 124 recorded (10,942 values: 7,578 by one ulp, 1,298 by 2–16, 2,066 by more) | 91 (4,824 colour values) |

Rust's f32 t, τ, exp and log10 move every x and y; the previous port evaluated the f64 formula once (exp and log10
correctly rounded) but kept Rust's f32 lerp for the colour, whose a + (b − a)·(1 − f) cancels when f nears 1 (2,008 of
its colour values more than 16 ulp off). The port now names the rational cases exactly: log10 E for one 10^x term (aₑ 0
or 1) or equal exponents, which is all of them, since a·10^x + (1 − a)·10^y = 10^r has no dyadic a in (0, 1) for x ≠ y;
f for 0, 1, ½, aₑ and aₑ/(aₑ + aₗ·10^k) with k an integer (`_sr_dc_kint` tests 6·i·T·(1/RT60ₑ − 1/RT60ₗ)/(n − 1) in f64,
then exactly on big numbers). A rational y is (o.y·(n − 1)·|D|·RT60 − 60·i·T·y_scale)/((n − 1)·|D|·RT60) by
`_sr_xq_round`, (n − 1)·|D| split exactly by TwoProduct; a rational colour is (a·W1 + b·W2)/(W1 + W2) on big numbers
(`_sr_dc_chanx`), whose exact zero takes IEEE 754's sign along Rust's steps. A transcendental output is the f64
formula within a bound (each step's error scaled by `_sr_xq_slack`), else triple-doubles from crmath_ext's
`_sr_km_exp_acc_core` (2^-155) and `_sr_km_ln_acc_td` (2^-150), within 2^-120, else the f32 nearest (plan §5's gap).

50 emitted rows (probe P30) pin each step: see ADR 0002 #59. The tuned ones are f64 neighbours either side of where
the exact value crosses its target (bisection at 60 digits), chosen where the port's f64 path lands on the wrong side.
`tests/acoustic_render.tcyr` builds 150 seeded curves with `_sr_xq_slack` at 2^-20 and requires the same bits, and
checks `_sr_dc_kint`, `_sr_dc_chanx` (a tie on 2^70 ± 1 weights, its zeros) and `_sr_dc_ylex` with (n − 1)·|D| past f64.
Mutation: 53 mutants: 43 fail rows or tests (four through unit tests only), two marked code
that could not change an output (removed), and eight survive: five equivalent, one below any input's reach (log1p's
δ²/2, 2^-107 of ln E), a fast bound still sound to |k| = 26 without its allowance for 10^|k| past 10^22, and an early
clamp that y's own bound always catches (ADR 0002 #59 has the list). The first cut's survivors were not all missing
rows:
- `_sr_dc_round3` decided h ± e in f64. With e at 2^-120 of h, both round back to h, so an h on an f32 midpoint went
  to even whatever m + l said: the "h only" mutant was the code. It now sums h + m + l ∓ e exactly through crsum, as
  primitives' `_sr_trig_prod` does.
- The triple-double clamp tested RN(dn₀ + dn₁ + dn₂) ≥ 1, which reads a dn within 2^-54 under 1 as 1. It now takes
  the exact sign of dn − 1.
- `validate.py`'s `_dc_rn32` stepped to a negative value's neighbour with `ulp_step(y, 1)`, which steps bits (away
  from zero), so a negative value on a midpoint to f64 precision skipped the exact rounding and went to even. One row
  (a tuned y near −1.74) changed.
- Two rows' notes claimed f64 misrounds (the x midpoint 1 + 2^-24 and the ⅓ y); f64 lands on both exactly. The rows
  stay as ties; the f64 cases are new rows (3 + 3·2^-23 at step 3 of 79, whose T/79 rounds down). The tuned pairs
  compared in f64 and so didn't straddle their midpoints; they compare at 60 digits now. The zeros row's early RT60 of
  ½ put its emitted steps at the floor, away from the −0 it named; its RT60 is 4 now.

Speed: `acoustic/coupled_decay_100` 30.7 → 61.1 µs (2.0×; interleaved with HEAD on one core, 31.1 → 61.2 µs). The first
exact cut ran 202 µs: every rational colour (t = 0, and the 9 steps whose factors are an integer k apart: k = 3i/11 at
RT60s ½ and 2) and every floor channel went to big-number bisection, alpha's a = b among them; `_sr_dc_kint` checked
each near-integer k on big numbers (1.15 µs); and the per-curve triple-double constants (5.5 µs) were recomputed every
call. Now a = b returns a at once, the floor's (a + b)/2 is f64's and fex 0 an exact crsum sum, fex 1 has an f64 path
with a proven bound, `_sr_dc_kint` checks its identity in f64 where TwoSum and TwoProduct show every step exact (0.23
µs), and the constants are computed once. The rest is the transcendental step's bounds: 377 ns a step around 178 ns of
exp, exp and log10.

### 6.19 Part 0c: the optics half of the PBR material against the correct value (2026-12-02)

Both functions pass prakash's typed f64 results through soorat's own step, so ADR 0003's composition rule gives their
correct values: prakash's formula evaluated exactly and rounded once to f64, then soorat's step exactly. For
`MaterialUniforms::from_ior` that is ((1 − n)/(1 + n))² (prakash 1.2.0's `ior_to_f0`, kept for every n: #27) rounded to
f64 and narrowed; for `generate_brdf_lut`, each texel's (scale, bias) from prakash 2.15.2's `pbr_integrate_brdf_lut`
(#27's adopted image-based-lighting remap) rounded to f64, then the byte of the exact v·255. `validate.py`'s
`pbr_optics_reference` evaluates F0 in Fractions (`float(Fraction)` rounds once) and the LUT as directed-rounding
decimal intervals: τ exact (the constants rule), the declared f64 guards (1e-15, the n·v floor 1/1000) as they are,
cos²θ exact so sin θ = √(1 − cos²θ) takes no cancellation, n·l > 0 taken only where its interval decides it, and each
texel at rising precision until both ends of each interval, rounded to f64, give one byte (338,004 texel-samples in 4.5
s). It agrees with the retired `pbr_optics.r.tsv` on all 49 of its rows. Rust 1.2.0 (ADR 0002 #60):

| Function | Rows | Rust wrong | The previous port wrong |
|---|---|---|---|
| `MaterialUniforms::from_ior` | 68 | none of 50 recorded; 4 of 18 emitted | the same 4 |
| `generate_brdf_lut` | 64 | 49 of 64 (14,496 bytes: #27's remap) | none |

Rust's F0 is the f64 formula's three roundings narrowed, so within a few f64 ulps of an f32 midpoint it can land on
the wrong side; and an F0 whose correctly rounded f64 *is* an f32 midpoint narrows to even, where rounding F0 once
would not (the composition rule's case: such a row needs F0 within half an f64 ulp of the midpoint). The port's
`_sr_ior_to_f0` returns F0 correctly rounded to f64: the formula within 2^-49 decides where every f64 in the bound
narrows to one f32, else `_sr_f0_exact` steps the estimate by exact signs of 2N − (f + f')·D on big numbers (1 ± n as
TwoSum pairs, which only that path computes). `_sr_lut_q8` takes the exact x·255: the f64 product meets k + ½ only from
within half its ulp, and there its TwoProduct error decides. The LUT still calls prakash 2.15.2, whose f64 integration
is not correctly rounded: a byte would differ only where that f64 lands across a byte boundary from the exact value
(plan §5's gap); no texel of the 64 rows does.

18 emitted rows pin F0 (ADR 0002 #60 lists them): its exact cases can't be midpoints (a dyadic ratio needs n + 1 a power
of 2, and those squares never have 25 significant bits), so the rows are f64 neighbours tuned (bisection at exact
precision) around an f32 midpoint or the f64 midpoint beside one. HEAD's port fails the three-roundings row. Mutation:
11 mutants: 9 fail rows or tests, one marked code that could not change an output (removed), one equivalent (ADR 0002
#60). Speed: `pbr/from_ior_256` (new: 256 materials, n from 1 to 4) 5.9 → 8.1 µs, 24 → 32 ns a material for the bound
(the first cut computed the TwoSum pairs every call: 42 ns); `pbr/brdf_lut_32x32_256` unchanged, 67.4 ms.

### 6.20 Part 0d: the GPU layouts against WGSL's layout rules (2026-12-02)

`src/layout.cyr` and `tests/golden/layout.tsv` held Rust 1.2.0's measured `size_of` / `offset_of`. Their correct value
is the GPU's layout, and `scripts/oracle/gen_layout.py` now derives it independently: a uniform or storage type by
WGSL's memory layout rules on the shader struct it binds to (scalars 4-aligned; vec2, vec3, vec4 8-, 16-, 16-aligned at
8, 12, 16 bytes; matCxR as C columns; array<E, N> at stride roundUp(AlignOf(E), SizeOf(E)); a struct at its largest
alignment, sized to a multiple of it), with the uniform address space's constraints (array strides a multiple of 16; a
struct member at a multiple of 16, the next at least roundUp(16, its size) past it); a vertex type by its attributes'
formats packed in shader-location order (WebGPU's 4-byte offsets and stride), each format against the shader's
`@location` type. The bindings: `Particle` (storage, `array<Particle>`), `SimParams`, `PostProcessUniforms`,
`JointUniforms` (storage), `BloomUniforms`, `GpuLight` and `LightArrayUniforms`, `MaterialUniforms`, `SsaoUniforms`,
`CameraUniforms`, pbr.wgsl's `ShadowUniforms` for `ShadowPassUniforms` and shadow.wgsl's for `ShadowUniforms`;
`LightUniforms` and `CascadeUniforms`, which no shader binds, by their Rust fields' WGSL types; the vertex types by
mabda's presets (2D, 3D, skinned, line) and mabda 1.0's per-instance layout. The model's declarations are checked
member for member against rust-old/'s shaders (the ones M6 ports), and its rules against the WGSL specification's layout
example (structs A and B, 24 and 160 bytes, B's array<A, 3> striding 24 and breaking the uniform constraints at three
members) plus vec3 arrays, mat3x3 and mat2x2.

Rust 1.2.0 is right on all 19 types (no ADR 0002 row): its `#[repr(C)]` structs pad nothing because every field is
already at its WGSL offset, so `src/layout.cyr` changes only its header. Mutation: 12 changes to the model (vec3's
alignment, array strides, struct sizes, member alignment, matrix columns, a vertex format's size, both uniform
constraints and the stride check, and the two shader cross-checks): 11 fail the check; the twelfth was a storage-stride
check that can't fire (a WGSL struct's size is already a multiple of its alignment), now removed. Noticed on the way:
mabda 4.5.0's `src/vertex.cyr` header describes SkinnedVertex3D as joints f32x4 at +48, weights at +64 and tangent at
+80, where its own pipeline preset (`gpu_pipeline_desc_vertex_preset`, `GPU_VERTEX_LAYOUT_SKINNED_3D`) and the shader
use tangent f32x4 at +48, joints u32x4 at +64 and weights at +80; the preset is right, the comment stale.

### 6.21 Part 0e: the render graph, LOD selection and JSON against their correct values (2026-12-02)

**`render_graph`** is non-numeric, so its rows follow RenderGraph's documented contract: `execution_order` is a
topological order of the enabled passes ("disabled passes are excluded"), an edge that closes a cycle is skipped
("detected and skipped"), and ties fall to insertion and declaration order, which is the function's own choice.
`validate.py`'s `render_graph_reference` runs each script on that model and checks every order against the contract's
properties (`_rg_contract`: each enabled pass once, each dependency between enabled passes first unless its edge closes
a cycle), itself self-tested on crafted orders. All 435 rows come out as Rust recorded them: Rust is right, and the port
needed no change.

**`lod`** is numeric only in `select_from_positions`: its squared distance is the function's own steps, so the
correct selection compares the exact |camera − object|² with each stored f32 threshold (ADR 0002 #61). Rust's f32
sequence is right on all 300 recorded rows; 6 emitted rows show it misjudging near a threshold (4 of them) and pin the
tie, the cross term and NaN. The port sums the squared differences in f64 (within 2^-50) and takes crsum's exact sign
for a near-tie. `lod/select_from_positions_1000` (new) 37.2 → 40.2 µs.

**`json`** follows RFC 8259 for the document and serde's derive for the struct (a `Color` or `UvRect` from an object by
field name, unknown fields ignored and a duplicated one refused, or from an array of exactly its fields; a `Sprite`
likewise, its `texture_id` a u64 and `z_order` an i32). Each number is read through the composition rule on bayan's
typed result: an integer exactly, then `as f32` once; a float as the binary64 nearest the decimal (RFC 8259 §6's
interoperable reading), then narrowed, refused when that f64 is infinite. `validate.py`'s `json_reference` agrees with
all 297 recorded rows (the four `_bayan_` rows keep waiting on bayan under their own names), and two emitted rows pin
the reading: a 26-digit decimal 8·10^-25 above the f32 midpoint 1 + 2^-24, whose binary64 is that midpoint and narrows
to even (1), and the integer 2^60 + 2^36 + 1, which rounds once, up (its binary64 would be the midpoint, down). The port
passes both, and a port that took integers through f64 fails the second. No change.

### 6.22 Part 0e: the glTF loaders against the glTF 2.0 specification (2026-12-02)

**The oracle.** `validate.py`'s `GlModel` is an independent model of the glTF 2.0 specification: the published JSON
schemas, each enum closed as the normative Properties Reference lists it (the schemas' `anyOf` admits any value, for
extensions), and the prose's MUSTs. The specification defines valid assets but not a loader's answer to an invalid
one, so the user decided it (2026-12-02): **every invalid asset is refused**, as far as a MUST can be decided exactly
from the JSON and the binary data. Not checked: the two MUSTs with no exact test ("close to one" for a matrix's
normalized determinant, beyond refusing zero; "unit within the margin of floating-point precision" for rotations) and
image contents. The loaders also refuse what they can't read: buffer data in an external file, and a joint below a
non-joint node below a joint (its middle transform has no place in `SrSkeleton`). A valid document reads per the
specification:
- **JSON Encoding:** an integer MAY be written `100.0` or `1e2` (rule 5); a duplicate key's later value wins (rule 4);
  `extras` may have any type; a number is its binary64 (rule 7), then narrowed once to soorat's f32.
- **Implicit flat normals** (§3.7.2.1) where NORMAL is absent: each triangle gets its own three vertices with the
  exact unit normal of (p1 − p0) × (p2 − p0), rounded once; a zero-area triangle, which renders no fragment, gets
  (0, 0, 0). COLOR_0 is the vertex colour (alpha 1 for VEC3); data URLs are decoded; an unknown chunk after BIN is
  ignored; an image the loader can't resolve (an external file, a `data:` URL that doesn't parse) is empty (§3.8.3:
  implementation-dependent).
- **Normalized integers** are c/255, c/65535, max(c, −127)/127 or max(c, −32767)/32767 rounded once (§3.6.2.2). Rust's
  `c · f32(1/255)` differs on 126 of the 256 bytes, 16 signed bytes, 512 unsigned shorts and 1,536 signed shorts.
- **A node matrix** is decomposed as `Transform::decomposed` does (column lengths, the third signed by the determinant,
  Shepperd's quaternion of the normalized columns), every step exact: comparisons and roundings in Q(√|c0|², √|c1|²,
  √|c2|²), whose signs come from recursive conjugates (`GlRad`). Cross-checked against float64: within 0.475 f32 ulp.
- **A clip's duration** is the latest key of every non-ignored channel (§3.11.3: the timeline runs to the maximum input
  of every used sampler), including channels on non-joint nodes, which the clip itself drops.

**The fixtures.** Of the 146 recorded fixtures only 9 are valid: most were written to exercise gltf-json and share bases
that break a MUST (`schema_ok` writes `"sparse": null`; the `anim_*` base has an unused UNSIGNED_INT accessor and inputs
without min/max). `scripts/oracle/gen_gltf.py` writes 285 more, deterministically: valid bases (`spec_ok` with every
object type; meshes with flat normals, normalized attributes, interleaved views, sparse accessors and every topology;
morph and skinned meshes; a skin with clips over every rotation encoding and interpolation; matrix joints through every
Shepperd branch; 64 joints of decimals beside f32 midpoints) and variants, valid ones pinning the specification's
leniencies (47 valid in all) and 238 invalid ones, each written to break one MUST, so a verdict is tested on its own.
A mutation sweep disables each of the model's 125 refusals in turn, and each changes at least one row's verdict.
The first sweep found 54 that changed none: 48 broken only alongside another rule (now each has a fixture breaking it
alone); 5 implied by others and removed (the root an object, which the schema checks; `extensionsRequired` within
`extensionsUsed`, since any required extension is refused; a second check of strides and targets on non-vertex views,
which two other rules make; a stride a multiple of the component size, which the specification calls redundant; a zero
matrix column, which makes the determinant zero); and a `data:` URL that doesn't parse, now read as a resource the
loader can't resolve, like an external file, rather than as an invalid asset.

**The result.** 862 rows, 104 loading. Rust 1.2.0 was right on 163 of its 292 rows and wrong on 129: 105 invalid
documents it loaded, 13 panics (all on invalid documents), 6 valid documents it refused and 5 it read otherwise
(flat normals). The port's checks follow in §6.23; the rows it doesn't pass yet are listed in `tests/gltf_pending.txt`
(pending, not replayed) until its readers' bites, and 12 rows wait on bayan (`_bayan_`:
duplicate keys, an integer above i64::MAX, nesting deeper than 128). `gltf.cr.tsv` is retired: the decimals it held
are the composition rule's, and its fixture (`float_stress.glb`, rotations outside [−1, 1]) is invalid;
`spec_float_stress.glb` replaces it.

### 6.23 Part 0e: the port's glTF verdicts against the specification (2026-12-02)

**What changed.** `src/gltf_check.cyr` replaces the gltf-json transcription (`_sr_gv_*` read serde's types) with the
glTF 2.0 specification's checks, in `GlModel`'s order: the JSON text (UTF-8 throughout, no raw control byte in a
string: what bayan reads, L23), the schema with every index in range, then the asset's version, buffers (the BIN chunk,
`data:` URLs, decoded into the decode arena), buffer views, accessors (bounds, alignment, strides, sparse indices,
min/max equal to the data, which each accessor's elements are read for), meshes, the node hierarchy and matrices
(a zero determinant decided exactly: six triple products, each two f64 by TwoProduct, summed by crsum), skins,
animations, cameras and materials. `src/gltf.cyr`'s container follows §4.4 (the header's length the data's, chunks
whole and aligned, an unknown chunk ignored), and its readers take their bytes from the same buffer table and refuse
data they need from an external file, and a joint below a non-joint below a joint.

**Exact numbers.** bayan's tree holds a number with a fraction or an exponent as its binary64, which would read
`4.0000000000000000001` as an integer and `1.00000000000000000001` as 1. The text scan records each such token, and a
walk of the tree in document order pairs bayan's FLOAT nodes with them (bayan builds a FLOAT node exactly for those
tokens, in order); integrality, the schema's bounds (0, ±1) and the cameras' comparisons are decided on the decimal
text. 8 fixtures pin it (`spec_*_tiny`, `spec_ok_count_exponent`, `spec_ok_xmag_tiny`: 1e-400 is not zero).

**Coverage.** Two checks, beyond the model's own sweep (§6.22):
- a census of the reasons: every refusal message but out-of-memory, three internal consistency checks and the size
  limit is the first failure of some fixture;
- a mutation sweep of the port's checks (each disabled, and each comparison in its condition flipped; a mutant is
  killed when the gltf replay or tests/gltf.tcyr fails): 197 mutants, 171 killed. Its first runs found about 30
  checks no fixture broke alone (helpers sharing a message, which the census can't tell apart; bounds with no valid
  fixture at the limit, such as byteStride 252 or zfar equal to znear; UTF-8's continuation, overlong, surrogate and
  range rules), each now with its fixture, and three port faults: the asset phase returned the version's parse
  rather than 1, a 64-bit mask capped an indexed semantic at 64 sets (65 TEXCOORD sets are valid), and a version that
  doesn't parse left the previous document's numbers. The 26 survivors change no verdict: type checks bayan's reads
  already make (a non-array reads as empty, a non-object root lacks `asset`), memory guards (index bounds, the bind
  matrices' count, the UTF-8 truncation guard), rules others imply (no BIN chunk by the BIN's length, `scene` without
  `scenes` by its index bound, an empty attribute map by the vertex count, weights without morph targets by the
  output count), the size limit, and comparisons that can't differ.

**The port's own limit.** An accessor is read for its checks only up to 2^26 components (an accessor without a buffer
view could otherwise ask for any count); past it the document is refused. No fixture reaches it.

**The result.** The port passes 839 of the 862 rows. The 11 pending ones (`tests/gltf_pending.txt`) are the readers'
outputs, still Rust's: flat normals, COLOR_0, normalized integers c/k, the exact decomposition, a clip's duration over
every channel with a node, an image given as a `data:` URL. 12 rows wait on bayan. The unit tests (tests/gltf.tcyr, 78
assertions) now check the specification's verdicts, on valid fixtures for Rust's five ported tests.

**Speed.** The benches moved to valid documents (`gltf/load_spec_ok`, `gltf/load_spec_float_stress`; Rust's `rich.glb`
and `float_stress.glb` are invalid). Interleaved against HEAD's gltf-json port on the same documents (taskset, 3
rounds): `spec_ok.glb` 200 → 252 µs (+26 %), `spec_float_stress.glb` 11.2 → 12.4 ms (+11 %): the specification's checks
cost about 50 µs on a 2.2 KB document. The exact decimals cost nothing on their own: a binary64 decides every
comparison but a tie with the bound, and the tokens are paired only then (the first cut paired every document, 293 µs
and 19.4 ms); an index array's uniqueness is a bitmap, not every pair (400 joints).

### 6.24 Part 0e: the port's glTF readers against the specification (2026-12-02)

**What changed.** `src/gltf.cyr` now reads as the specification says, each value its exact value rounded once:
- **Implicit flat normals** (§3.7.2.1) for a primitive without NORMAL. Each triangle gets its own three vertices
  (the indices then count up), with normal n / |n|, n = (p1 − p0) × (p2 − p0).
  - A component of n is a sum of six products of positions, each exact in f64 (the j0·k0 terms cancel).
  - **Fast path:** the six are distilled to within 2^-40 (crsum's VecSum), then |n| and the quotient are taken in
    f64. The result is within 2^-38.8 of the exact value, so when the interval ±2^-36 around it rounds to one f32,
    that f32 is the answer.
  - **Exact path:** otherwise `_sr_step32` settles each midpoint m by the exact sign of c² − m²·|n|², in crsum's
    accumulator. Each c is the exact sum of its distilled slots (usually one or two are nonzero), and m² is exact in
    f64 (25 significant bits at most), so a comparison takes a few products of two and three factors.
  - An exact zero is +0, even when its f64 products are each −0 (from −0 coordinates). A zero-area triangle is
    (0, 0, 0).
  - **No component ever lies exactly on an f32 midpoint.** Scaled to integers, (n, |n|) would be a Pythagorean
    quadruple, and a primitive one has an odd hypotenuse. So c/|n| is dyadic only at 0 or ±1, and the exact path
    decides near-ties only.
- **COLOR_0** is the vertex colour (a VEC3's alpha is 1), from floats or normalized integers.
- **A normalized integer** (§3.6.2.2) is max(c, −k)/k rounded once. The f64 quotient narrowed is exactly that, for
  every 8- and 16-bit c (checked over all of them). Rust's c · f32(1/k) misses it on 126 of the 256 bytes.
- **A JSON number, an integer too,** is its binary64 (rule 7), narrowed once. 2^60 + 2^36 + 1 is 2^60 + 2^36 as a
  binary64, an f32 midpoint, so it reads as 2^60; Rust's `as f32` gives 2^60 + 2^37.
- **A clip's duration** runs over every channel with a node (§3.11.3), kept or skipped (a non-joint node, a `weights`
  channel).
- **An image given as a `data:` URL** is decoded, base64 or percent-encoded. When the URL doesn't parse, the image is
  empty.

**The model's `data:` URLs.** The image reader exposed three places where `validate.py`'s `_parse_data_url` read RFC
2397 loosely. Each now follows the RFC and has a fixture:
- **`base64` without its `;`** was taken as base64. `data:base64,QQ==` is the four bytes `QQ==`.
- **A media type with spaces around it** was stripped. `data: application/octet-stream` is not that type, so the
  buffer is refused.
- **Percent-decoding** was loose:
  - `%4` at the end and `%+f` decoded as numbers;
  - a non-ASCII character became its code point, where RFC 3987 maps it to its UTF-8 bytes.

The port had refused a non-ASCII byte in a percent-encoded URL; it now keeps it. No existing row changed.

**Fixtures.** `gen_gltf.py` gains 11:
- `spec_mesh_flat_exact`:
  - four near-ties, two each way, where an f64 estimate rounds the wrong way: found by a search that simulates the
    port's f64 path over u × v = n, with n chosen beside a midpoint and integer coordinates by extended Euclid;
  - a small triangle far from the origin, whose products cancel;
  - exponents from 2^100 to 2^-120;
  - components rounding to −0, and to the f32 subnormal −2^-149;
  - an exact 0 from −0 products.
- `spec_mesh_colors`: float VEC4, unorm8 and unorm16 VEC3 colours beside a COLOR_1, and flat-shaded corners that keep
  their colours.
- `spec_anim_weights`: a `weights` channel that sets the duration, and integers past 2^53 in a joint's translation.
- Seven `data:` URL images, and the buffer whose media type has a space.

That makes 884 rows on 442 fixtures, 124 loading.

**Coverage.** A mutation sweep of the readers: each mutant is a change some fixture should catch, killed when the gltf
replay or tests/gltf.tcyr fails. On the final code: 46 mutants, 42 killed. The 4 survivors change no output:
- the comparator's answer for a negative midpoint: one arises only below a candidate of +0, where a tie at the even
  +0 doesn't move either;
- its skipping of zero slots, which add nothing;
- the packed size of a normalized UV, which only bounds the copy;
- the `%` escape's end guard: the byte past the string is no hex digit either.

The first sweep also showed that the flat normal's exact-zero guard changed no output (a −0 sum takes the exact path,
which gives +0), so it was removed. The zero-area branch, which it had masked, is now what prevents 0/0.

**The result.** The port passes 871 of the 884 rows. The one pending row (`tests/gltf_pending.txt`) is
`spec_matrix_joints.glb`: its matrices are still decomposed in Rust's f32 chain, where the model decomposes them
exactly. 12 rows wait on bayan. tests/gltf.tcyr checks the readers directly (105 assertions).

**Speed.** Other sessions held the load average near 17, so absolute times are about 2.3× the quiet machine's.
Interleaved against HEAD (the verdicts bite, `38ee906`) on core 4, 3 rounds:
- `gltf/load_spec_ok`: 570 → 569 µs;
- `gltf/load_spec_float_stress`: within its noise (27–31 ms for both).

So the readers cost nothing on documents with normals. The two new benches:
- `gltf/flat_normal_1000`: 773 µs for 1,000 random triangles (0.77 µs each, near-ties included);
- `gltf/flat_normal_near_tie`: 19.5 µs. The first cut of the exact path compared the 144 products of position pairs
  (475 µs a near tie); comparing the distilled slots is 24× faster.

On a quiet machine (§6.25's run): `gltf/flat_normal_1000` 329 µs, `gltf/flat_normal_near_tie` 8.3 µs.

### 6.25 Part 0e: a matrix joint decomposed exactly (2026-12-02)

**What changed.** `src/gltf.cyr` decomposes a node's matrix as the model does, each output its exact value rounded
once, replacing `Transform::decomposed`'s f32 chain:
- the scale is (√A_0, √A_1, σ√A_2), A_c = |column c|² and σ the determinant's sign; it is ∞ from 2^128 − 2^103 on;
- the rotation is Shepperd's quaternion of the normalized columns x = f / √A (column 2 times σ):
  - the trace branch when the trace is ≥ 0, else the branch of the leading diagonal entry (the model's order);
  - t = 1 ± x_00 ± x_11 ± x_22, which is ≥ 1 in every branch;
  - the branch's own component √t / 2, the others n / (2√t), each n a sum of two entries.

**How.**
- **Fast path:** every quantity in f64 with an error bound, 2^-49 times a sum of magnitudes (at least twice the
  error). A sign or a rounding is taken when the bound decides it. The determinant's sign (which the checks use too)
  now takes this path as well, before the exact sum of its six triple products.
- **Exact path, cheap cases:**
  - a scale by the sign of A − m² at each midpoint m, in crsum's f32-product accumulator;
  - a comparison of two entries, or a sum of two being zero, by the sign of p²·A_j − q²·A_i: six products of two
    exact squares, split by TwoProduct and summed exactly.
- **Exact path, general case:** the trace's sign and the quaternion's roundings, by exact signs in Q(√A_0, √A_1, √A_2)
  on the big numbers (`_sr_bn_*`).
  - Each quantity times L = A_0·A_1·A_2 has dyadic coefficients.
  - A sign comes from recursive conjugates: P + Q·√A has P's sign times that of P² − Q²·A when their signs differ.
  - A rounding bisects between the f32 bounds the fast interval proves. So a component whose estimate has cancelled
    costs at most 31 comparisons and never depends on the estimate.

**Fixtures.** `spec_matrix_exact.glb` (`gen_gltf.py`, 16 joints) covers:
- a trace of exactly 0 with a nonzero diagonal;
- ties between diagonal entries: irrational (−1/√2), rational in orthogonal columns (where every branch agrees) and
  in columns that aren't (where the tie picks the branch), and in 24-bit integer columns of equal length, whose
  squares' products need more than 53 bits;
- a column of length 2^24 + 1, an f32 midpoint (2^24 by ties to even), and one 2^-4 longer in its third coordinate,
  which an f64 sum can't see (2^24 + 2);
- a length past the largest f32 (∞), and a component of −2^-151 (−0);
- general matrices in branches 0, 1 and 2;
- q_w and q_x near-ties where the port's f64 estimate rounds the wrong way, found by a search over columns
  (1, 0, e1), (0, 1, e2), (0, 0, 1) that solves for one coordinate and tries the f32 values around it. The q_w ones
  all fall the same way: in 30,000 tries none fell the other.

`spec_bad_matrix_singular_inexact.glb` is singular (column 2 = column 0 + column 1, exactly), though the f64 sum of
its six triple products is −2^-52: it pins the determinant's bound. That makes 888 rows on 444 fixtures.

**Coverage.**
- **Forced exact path:** tests/gltf.tcyr widens the fast path's bounds 2^50-fold (`_sr_gl_dc_slack`), so every sign
  and rounding of both matrix fixtures goes exact, and requires the same bits.
- **Mutation sweep:** 41 mutants on the final code, 40 killed. Its first runs found four gaps, each now with a matrix:
  - a tie counted as "greater" (the only ties were in orthogonal matrices);
  - the comparison's sign and the column it scales by (no forced comparison of unequal negative entries);
  - a branch-0 plan entry (no branch-0 matrix with nonzero off-diagonals);
  - TwoProduct's low parts (integer entries made them 0).
- **One equivalent check removed:** the determinant's all-zero shortcut. It changes no output, and the f64 sign's
  zero shortcut stays only as a speed path.
- **The survivor** drops the relative term of a quotient's bound, which no input's actual error approaches.

**The result.** The port passes all 876 `gltf` rows but the 12 that wait on bayan. `tests/gltf_pending.txt` and its
hook in tests/parity.tcyr are deleted, and 0e is complete.

**Speed.** On a quiet machine, interleaved against HEAD (`38ee906`, the f32 chain) on core 4, 3 rounds:

| Bench | HEAD | Now |
|---|---|---|
| `gltf/decompose_matrix_joints` (ten matrices, every branch) | 2.39 µs | 3.69 µs (1.55×) |
| `gltf/decompose_near_tie` (the exact path) | 0.24 µs | 91.6 µs |
| `gltf/load_spec_ok` | 231 µs | 232 µs |
| `gltf/load_spec_float_stress` | 11.29 ms | 11.32 ms |

- The near tie's cost is the conjugate recursion, whose coefficients double in size at each of three levels. It runs
  only for a component within about 2^-45 of an f32 midpoint.
- The first cut took 9.2 µs for the ten matrices: the determinant's exact sum on every matrix (3.2 µs of it), a tie's
  comparison in the 1,072-byte accumulator (2.6 µs for diag(−1, −1, 1)), and 27 calls to load nine values. The f64
  determinant, TwoProduct with crsum for the comparison, and direct loads brought it to 3.7 µs.

### 6.26 Part 0f: Part 0 closed (2026-12-03)

**`constants`**, the last table the Rust generator recorded, is re-derived. `validate.py`'s `constants_table` evaluates
each public constant's declaration exactly: an integer as declared (`65_535 * WORKGROUP_SIZE` with `WORKGROUP_SIZE`
64; `u32::MAX / 4` truncating, 1,073,741,823), and each f32 field its decimal literal rounded once (ADR 0003's
constants rule, as §6.10 read `CORNFLOWER_BLUE`'s 0.392, 0.584 and 0.929). `check_constants` also finds each
declaration in `rust-old/src`, whitespace collapsed, and fails on a public constant without a row; the two wgpu
`FORMAT`s are M6's GPU types. Rust 1.2.0 was right on all 18 rows, so only the header changed: it names
`validate.py`, where it named the cargo generator and glibc. The checks catch a changed literal, a missing row and an
unlisted constant.

**Every header names its reference.** All 29 modules' second line is `expected: the correct value (ADR 0003)`, naming
`validate.py`'s reference (`gen_layout.py`'s model for `layout`); none names cargo or a libm. `validate.py --write`
left the other 28 files byte-identical. Its last side-table code (the writer, the platform it read from a header, and
the empty lists `check_fluid` returned) is removed; its docstring and `scripts/oracle/README.md` describe the
correctness reference alone, plan §5 has one class for the corpus (A) with B, C, E, R and B-img retired, and the
plan's, state's and this record's generator-era passages carry their supersession inline.

**The corpus at Part 0's close.** 28,249 rows in 29 modules, every one class A against the correct value: 1,274
emitted here for edges and near-ties, the rest on the generator's inputs. 23 wait on a dependency under their own
names (`_bayan_` 16: ledger L23 and ADR 0002 #19; `_prakash` 7: L26, L27), and `MAX_PARTICLES` waits for
`gpu_particles` (M8). tests/parity.tcyr now replays `MAX_SPRITES_PER_BATCH` and `UvRect::FULL`: the port has had
both since M2, but no dispatcher read them, so they sat pending. Rust 1.2.0's defects are ADR 0002 #32–#62, module
by module, with the counts in their sections here.

**Left in the code** (not in 0f's scope): this said `validate.py` held 18 functions nothing calls. That was wrong:
12 of them are imported by the probes in `scripts/probes/math/`. §6.27 removes what was dead, and tests/parity_core.cyr's
other classes and side tables.

### 6.27 Part 0's leftovers removed (2026-12-03)

**`validate.py`.** A function is dead when neither `validate.py` nor any other script uses it, counted again after
each removal. The probes in `scripts/probes/math/` import many of its names, among them the models of Rust's f32
sequence and of the old f64-once method that they measure against the reference, so those stay. 12 items were
dead: `cos_cr`, `hf_mesh`, `cr_exp`, `cr_log10`, `diagram_lines`, `cycle_lines`, `flux_lines`, `water_ref`, and the
constants `LUMA`, `PI32`, `F32_CORNFLOWER` and `CR_LN10`. `rederive_module` loses its `keep` parameter, which let a
function's rows keep Rust's outputs until a later bite; no caller passed it since Part 0c. Seven section headers that
still described class E are now neutral, and one note says what the `f32` flag of a model means. 9,486 → 9,331 lines.
`validate.py --write` left every file in `tests/golden/` byte-identical, and `gen_tables.py`, `gen_gltf.py` and every
probe's imports still resolve.

**The harness.** tests/parity_core.cyr keeps class A alone (1,240 → 696 lines):
- removed: the side-table loader and its hash index (`.e.tsv`, `.cr.tsv`, `.r.tsv`), the alternate wanted list, the
  transitional glibc rule, classes B, C, D, E and S, the measured and accepted outcomes, the shadow comparisons, and the
  counters each kept;
- a row of another class now fails as malformed, and a side table that reappears fails its module, where before it
  would have been read as an expectation;
- the five replay files lose their four stub hooks (`_par_c_bound`, `_par_accepted`, `_par_accepted_quiet`,
  `_par_shadows`), none of which ever returned anything but "none";
- the summary reads `rows: N ok, N failed, N pending`.

All five harnesses give the same outcome for every module as before (24,925 + 1,947 + 875 + 309 + 169 ok, 17 + 7
pending). A constants-only copy of the harness, run on mutated rows, fails each: a float 1 ulp off, an integer off by
one, a list one short, a row of class E and of class B, and an empty `constants.e.tsv` (the module fails before its
rows).

## 7. M6: the GPU core (parts a and b and the rest, 2026-12-03; M6 complete)

M6 began on 2026-12-03 with mabda 4.5.0 pinned behind the `gpu` feature (probe P12, §1.25; ADR 0002 #63) and class G's
reference decided (ADR 0003 #7).

### 7.1 Part a, first bite: the `gpu` profile, compute and render targets (2026-12-03)

**The profile.** `[lib.gpu]` is the core modules plus `src/compute.cyr`, which includes `lib/mmap.cyr`,
`lib/dynlib.cyr`, `lib/sakshi.cyr` and then `lib/mabda.cyr`. `cyrius distlib gpu` writes `dist/soorat-gpu.cyr`
(652,625 B, 15,346 lines) and its sidecar: mmap, dynlib, sakshi, ganita, freelist and tagged, compile-verified. The
GPU tests include `tests/lib.cyr` and then the profile's files, as the other profiles' tests do.

**What soorat owns.** Rust's `compute.rs` and `render_target.rs` are almost all re-exports of mabda 1.0. Cyrius has one
namespace, so the seven re-exported items are mabda 4.5.0's own (ADR 0002 #3, as `GpuContext`), and the four tests that
only take their `size_of` have no port. soorat's own are Rust's two storage-buffer helpers:
- the usage is Rust's: STORAGE | COPY_DST, plus COPY_SRC unless read-only (mabda 4.5.0's helpers add COPY_SRC always);
- the filled buffer has `create_buffer_init`'s size, rounded up to a multiple of 4 and at least 4, the padding zero,
  and is filled through the queue, the extra parameter (ADR 0002 #64): mabda's wgpu route has no writable mapped
  range at creation.

**Tests.** tests/compute.tcyr: Rust's nine arithmetic tests on mabda's `workgroups_1d`, `workgroups_2d` and
`validate_dispatch`, each count ⌈n / size⌉ (u32::MAX / 256 gives 16,777,216); mabda's 0 for a workgroup size of 0,
where Rust's `div_ceil` panics; and the helpers' usage bits (0x8C read-write, 0x88 read-only) and padded sizes. 29
assertions. The helpers' GPU path is compile-checked; it runs on hardware with the GPU harness, the next bite.

**Ledgers.** Rust tests 316 → 325 ported, 4 more n/a; surface 499 → 501 ported, the re-exports n/a.

### 7.2 Part a, second bite: Texture, TextureCache and the GPU harness (2026-12-03)

**The GPU harness.** `scripts/gpu_test.sh [name]` builds each `tests/gpu_<name>.cyr`, a program that defines
`mabda_main`, the way mabda's consumers are built (scripts/probes/gpu/build.sh's recipe): cycc in object mode on a unit
that includes the stdlib leaves cyrius would prepend (the manifest's `[deps]` and `[test]` lists, then thread_local),
the stdlib's libc-named globals localized, linked with the pinned tag's `deps/wgpu_main.c` (`git show 4.5.0:`) and
mabda's static wgpu-native. It logs to `build/logs/gpu-<name>-<timestamp>.log` before printing; no adapter is exit 77,
a failure on the dev box. CI doesn't run it. Each check that creates GPU objects sits in a validation error scope and
requires wgpu's NoError. Three mutations, each run through the harness, fail it: a texture without
TEXTURE_BINDING (2 failures), an unpadded storage buffer (5) and a copy one row short (1).

**Texture** (`src/texture.cyr`, ADR 0002 #65). Rust's formats and usage (Rgba8UnormSrgb for colour, Rgba8Unorm for
linear data; TEXTURE_BINDING | COPY_DST, one mip, one sample), built from mabda's descriptors since mabda's
`texture_from_rgba` makes linear RGBA8 only; Rust's checks in its order, against the device's limit, 8192 (L28: no
device-limits query; filed in mabda). `from_bytes` decodes with chitra within the largest texture's budget. The two mabda
1.0 helpers 4.5.0 lacks are soorat's: `sr_create_default_sampler` (the SAMPLER_NEAREST preset, 1.0's descriptor) and
`sr_copy_texture_to_texture`. `CubemapTexture` is mabda 4.5.0's own, as the other re-exports: `gpu_texture_create_cube`
(6 layers, a cube view) and `gpu_texture_write_layer_level` per face do what 1.0's constructor did, face-size check
included, in mabda's shape (its context and format ids, one call per face, the sampler separate). `from_pixel_buffer`
waits for the `ranga` profile later in M6.

**TextureCache**: soorat's own open-addressing table (the stdlib's u64 map can't hold key 0); an insert over an id
releases the old texture and bind group.

**Tests.** tests/texture.tcyr, 70 assertions: Rust's 5 (an empty and a default cache, the mip counts, the dimension
limit), the table with 40 ids including 0 and u64's largest past its growth to 64 slots, and the checks that refuse
before any GPU call. tests/gpu_texture.cyr on the Radeon (RADV RENOIR), 38 assertions: every constructor and its size;
a PNG decoded, garbage and a truncated PNG refused; a bind group in the sprite texture layout; the cache inserting,
loading once, refusing a failed load and replacing; a storage buffer of 5 bytes padded to 8, read back with zero
padding; and a 4 × 4 texture-to-texture copy read back byte for byte.

**Speed.** `texture/cache_lookup_1000` (new, no Rust twin): 1,000 hits in a cache of 256 ids, 18.2–19.2 µs (about
18 ns a lookup; `taskset -c 4`, three runs).

**Ledgers.** Rust tests 325 → 330 ported (`texture.rs` 5 of 5); surface 501 → 529 ported (with lib.rs's
re-exports), `texture::validate_dimensions` and `CubemapTexture` mabda's own, `from_pixel_buffer` pending.

### 7.3 Part a, third bite: Texture::from_pixel_buffer and the `ranga` profile (2026-12-03)

**The profile.** `[lib.ranga]` is the `gpu` profile plus `src/texture_ranga.cyr`, which includes ranga 2.4.0
(`dist/soorat-ranga.cyr`, 15,722 lines; ADR 0002 #66). ranga can't share a compile with hisab (L18), so its tests are
their own files.

**The feature.** A first manifest said `ranga = ["ranga", "mabda", "chitra"]`, and `cyrius deps --features …,ranga`
skipped ranga silently. cyrius 6.7.18's `_dep_feature_expand` reads `ranga` inside the feature as the feature again, a
cycle, so the dependency of that name never activates (filed as L29 in cyrius). The optional dependency's implicit
feature does activate it, so the manifest has no explicit `ranga` entry and the gate resolves `--features …,gpu,ranga`.

**from_pixel_buffer.** Rust's: RGBA8 only, then `from_rgba` on the buffer's data, width and height. Rust has no test for
it. tests/texture_ranga.tcyr refuses the five other formats before any GPU call (5 assertions); tests/gpu_ranga.cyr
uploads a 3 × 2 RGBA8 buffer on the Radeon, size (3, 2) and no validation error, and refuses RGB8 (6 assertions).

**Part a is complete:** `texture.rs`, `render_target.rs` and `compute.rs` are ported or recorded as mabda's own.

### 7.4 Material (2026-12-03)

`src/material.cyr` in `[lib.gpu]` (and `[lib.ranga]`): `SrMaterial`, 32 bytes, its texture, its colour factor inline and
its bind group, owning both GPU objects (ADR 0002 #67). `new` binds the texture in the given layout; `default_material`
is a white pixel with a white factor. tests/material.tcyr ports Rust's one test (the type exists) as the layout: 32
bytes, the texture at 0, the bind group at 24 (4 assertions). tests/gpu_material.cyr on the Radeon: the default
material's 1 × 1 texture and Color::WHITE factor, a material from a red texture with cornflower blue's factor bit for
bit, both under a validation error scope with no error (10 assertions). Rust tests 330 → 331; surface 530 → 537 (with
lib.rs's re-export). **M6's first line of the plan (texture, render targets, compute, material) is done.**

### 7.5 Part a reworked onto mabda's @public API (2026-12-03)

**Why.** Part a's first cut called mabda's `@internal` wgpu FFI layer (`wgpu_device_create_texture`,
`wgpu_queue_write_buffer`, `wgpu_device_create_bind_group`, …) with a device and a queue, as Rust's API reads. Surveying
part b showed mabda's render tier is `@public` and context-based only, and mabda's README says the `@public` API
(`gpu_buffer_*`, `gpu_texture_*`, `gpu_render_*`, …) is identical on wgpu, native AMD and native NVIDIA, while the wgpu
path retires per chipset (AMD-on-wgpu deprecated in mabda 4.0.1; the dev box is AMD) and mabda's v5.1 gate waits on
soorat running native. The maintainer chose to rework part a before part b.

**What changed.** Every GPU function takes mabda's GpuContext (ADR 0002 #2, #3, #64–#67), and nothing in `src/` calls
the wgpu layer:
- storage buffers: `gpu_buffer_create` and `gpu_buffer_write` (no queue parameter now, and no label);
- textures: `gpu_texture_create_2d_sampleable` with MABDA_TEXFMT_RGBA8_SRGB or _RGBA8, `gpu_texture_write`, a
  `gpu_sampler_object_create` sampler; the view is in mabda's texture record, so SrTexture has no `view` field;
- bind groups: `gpu_bind_group_new`, `gpu_bg_texture`, `gpu_bg_sampler`, `gpu_bind_group_create`;
- `copy_texture_to_texture` is now mabda's own `gpu_texture_copy_rect` (soorat's `sr_copy_texture_to_texture` is gone);
- releases take the ctx: `SrTexture_drop`, `SrTextureCache_drop`, `SrMaterial_drop`.

**Tests.** The GPU programs use public calls too, so they run on any backend: mabda's error channel
(`gpu_last_error`) replaces the wgpu validation scopes, and since public textures carry COPY_SRC, every upload now reads
back byte for byte (`gpu_texture_read`): the 2 × 2 RGBA bytes, cornflower blue's and white's `to_rgba8` bytes, the
PNG's decoded texels, the ranga buffer's 24 bytes, the default material's white texel. tests/gpu_texture.cyr 37,
tests/gpu_ranga.cyr 8 and tests/gpu_material.cyr 12 assertions on the Radeon. Three mutations each fail
tests/gpu_texture.cyr: an unpadded storage buffer (3 failures), the texture and sampler bindings swapped (9) and an upload
one row short (1). The texture's format (sRGB or linear) isn't visible to a readback; sampling shows it, with the sprite
pipeline's class G scenes. While rewriting, a hand-split PNG fixture lost a byte (36 + 35 for 37 + 34); the decode check
caught it.

**Ledgers.** Surface 537 → 534 ported, 95 → 98 n/a: `Texture::view` (in mabda's record), `copy_texture_to_texture`
(mabda's) and lib.rs's re-export of the latter.

**Superseded in §7.1–§7.4:** the storage buffer's queue parameter and labels, the validation-error-scope wording, the
copy check and `sr_copy_texture_to_texture`, and the texture's TEXTURE_BINDING | COPY_DST usage (now mabda's public
superset).


### 7.6 Part b, first bite: the sprite pipeline and class G's first scenes (2026-12-03)

**What.** `src/sprite_pipeline.cyr` in `[lib.gpu]` and `[lib.ranga]`, Rust's `pipeline.rs` on mabda's @public render
tier (ADR 0002 #69): `SrSpritePipeline` (`new`, `texture_bind_group_layout`, `update_projection`, `draw`,
`draw_with_buffers`, `draw_batched`, `draw_into_pass`, `drop`), `SrSpriteBuffers` (`new`, `prepare` with ×1.5 growth,
`index_count`, `drop`), `SrFrameStats` and `SrSpriteBatchDrawParams`. The pipeline is Rust's: group 0 the projection
(vertex stage), group 1 the texture and its sampler (fragment stage), mabda's 2D vertex preset, alpha blending
(`GPU_BLEND_ALPHA` is wgpu's `ALPHA_BLENDING`, checked in mabda's preset table), no depth. A draw builds its pass from one
reusable pass descriptor (`gpu_pass_desc_reset`, `GPU_LOAD_CLEAR` or `GPU_LOAD_LOAD` for Rust's `Option<Color>`).

**The shader.** Rust's `sprite.wgsl` is in `shaders/`, byte for byte, embedded as `SR_WGSL_SPRITE` (`[embed]`, carried
by both GPU profiles: port plan §2.6). Every compile carries every embed, the CPU tests' too, in cycc's string pool,
which the static-data advisory doesn't count. `scripts/gpu_test.sh` compiles with cycc, which doesn't read `[embed]`, so
it writes the module cbt would (`build/gpu/embeds.cyr`, cbt's escaping) ahead of each GPU program. `gen_layout.py`'s
cross-check now reads each shader from `shaders/` once it's there and from `rust-old/src` until then: a `vec3` written
into `shaders/sprite.wgsl`'s colour input is reported, and the self-test's wrong declarations cover a ported shader and
one not ported yet.

**A Rust defect** (ADR 0002 #68): `update_projection`'s guard skips a zero or negative size only, so a NaN size writes a
NaN matrix and an infinite one a degenerate matrix. The port skips any side that is not a positive finite f32 and keeps
the previous projection; 2/w and −2/h are one correctly rounded f32 division each.

**Class G's first scenes, analytic** (ADR 0003 #7). tests/gpu_sprite.cyr compares every pixel of each image with an
integer model of the definitions (`gs_model`), written apart from the pipeline and the batch code. Its premises make
every byte mandated, so no rounding rule is exercised:
- **coverage**: sprites sit on whole pixels, so a pixel is covered when its centre lies inside the rectangle, and no
  centre lies on an edge: the projected edge is off its integer by a few f32 ulps at most (2/w inexact for a width that
  isn't a power of two), far inside the ½ pixel to the nearest centre, whatever the rasterizer's tie rule or sub-pixel
  precision;
- **values**: every channel of every texture, tint and clear is 0 or 1. unorm8's 0 and 255 are 0.0 and 1.0, 0.0 and 1.0
  convert back to 0 and 255 (Vulkan: a value that is an integer must convert to it), sRGB's transfer function fixes 0
  and 1, and alpha blending with a source alpha of 0 or 1 keeps or replaces the destination;
- **sampling**: nearest filtering at pixel centres, whose UVs lie at least 1/(2·size) from a texel boundary; the
  checker texel is ⌊(2(p − x) + 1)/w⌋.

The scenes:
- a 48 × 40 RGBA8 scene through `draw_batched`: two textures from the cache, the fallback for an id the cache lacks,
  z order against push order (−1, 0, 1, 2), overlap, a white sprite at alpha 0 over the clear and the checker, and a
  sprite past two edges. That is 7 sprites in 5 draw calls, the runs by texture after the stable sort;
- the clear alone (`draw` with an empty batch and a colour);
- `draw_with_buffers` loading the target;
- `draw_into_pass` in a pass the test begins and ends, its buffers released before the pass ends;
- after a refused projection, a draw at the previous size;
- Rust's tinted quad, whole, on its sRGB target and texture.

Rust's `sprite_grid` corpus scene (scenes.json) is not analytic: an sRGB atlas, translucent tints and a rotated sprite
exercise the sRGB conversions and 8-bit blend rounding, which the specifications bound but don't fix. It waits for the
sampled half's tolerance derivation.

**Tests.**
- tests/sprite_pipeline.tcyr: Rust's `orthographic_projection_values` (all 16 entries bit for bit, where Rust checks 4
  within f32::EPSILON) and `frame_stats_default`, plus soorat's own: 8 projections over 14 sizes (f32::MAX, the least
  subnormal), 8 refusals that leave the output untouched, the growth rule, the struct sizes, the embedded shader (942
  bytes, NUL-terminated), and the draws that return before any GPU call. 45 assertions.
- tests/gpu_sprite.cyr on the Radeon: Rust's three sprite smoke tests and the scenes above, 76 assertions. The
  capacities after each `prepare` follow the rule: 4/6, 12/18, 28/42, 160/240, then 240/360 by ×1.5; new(3) → 18/28, the
  index count rounded up to even; new(0) makes no buffer until 16/24.
- **17 mutations each fail it** (failed assertions in brackets):
  - the projection: y flipped (6), the translation dropped (6), no uniform write (6), an infinite side accepted (2);
  - the pass: blending off (1), the clear ignored (7), a load that clears (2);
  - draw_batched: always the fallback (1), runs from index 0 (1), no final run (3);
  - the counts: draw half the indices (3), draw_with_buffers 3 short (2), statistics swapped (1);
  - the uploads: half the vertex bytes (6), prepare without its vertex write (2);
  - the buffers: no ×1.5 (2), no even rounding (1).

**Ledgers.** Rust tests 331 → 336 (pipeline.rs's 2, gpu_smoke.rs's 3: `rust_test_ledger.py` maps gpu_smoke.rs to the
GPU programs, one per pipeline). Surface 534 → 559 ported (pipeline.rs's 22 and lib.rs's 3 re-exports). No bench: the
draws' CPU work is the batch's, benched since M2 (`pipeline/batch_to_vertices_*`), and the rest is the GPU's.

### 7.7 Part b, second bite: the line pipeline and the depth buffer (2026-12-03)

**What.** `src/line_pipeline.cyr` (Rust's `LinePipeline` and `LineVertex::layout`, from `debug_draw.rs`) and
`src/mesh_pipeline.cyr`, so far holding only Rust's `DepthBuffer` (the mesh pipeline follows in part b's third bite),
both in `[lib.gpu]` and `[lib.ranga]` (ADR 0002 #70). Rust's `line.wgsl` is in `shaders/`, verbatim, embedded as
`SR_WGSL_LINE`. The pipeline is Rust's: the view-projection in group 0 (the identity until `update_view_proj`), mabda's
line vertex preset, a line list, alpha blending, and a Depth32Float depth test, LessEqual, with depth writes off. `draw`
loads and stores both the colour target and the depth buffer, as Rust's does. The vertices upload straight from the
batch's array, since SrLineVertex is the GPU's layout, so a line draw has no staging. `SrLineVertex_layout` is mabda's
`GPU_VERTEX_LAYOUT_LINE` preset. `SrDepthBuffer` holds a mabda depth render target, which has Rust's usage plus COPY_SRC,
so its depths read back.

**Class G, analytic.** tests/gpu_line.cyr compares every pixel with `gl_model`, an integer model:
- **coverage**: lines are horizontal or vertical through pixel centres, with both ends past the target's edges. The
  rasterization rules a device may use for a 1-pixel line (a parallelogram one pixel wide, Bresenham, the diamond-exit
  rule) disagree only at endpoints and on diagonals, so every one of them covers exactly the line's row or column;
- **depth**: the buffer is cleared to ½ and never written, so z ≤ ½ draws and z > ½ doesn't. Every z is at least ⅛ from
  ½, because an interpolated depth exactly equal to the buffer's isn't mandated bit for bit. The depth buffer reads back
  ½ at every pixel;
- **values**: channels and alphas of 0 or 1, as the sprites' (§7.6); later lines in a batch draw over earlier ones
  (WebGPU's primitive order).

The scenes:
- a new pipeline drawing with its identity view-projection (clip y = 1/16 is row 7's centre);
- with the pixel projection (x/16 − 1, 1 − y/8, z; every entry and product exact), five lines: a drawn line under a
  later one, which wins at the crossing because depth isn't written; a line behind the buffer's ½; one at alpha 0; and
  a later line over an earlier one;
- `draw_into_pass` in the caller's pass with the depth attachment;
- the depth buffer: new(0, 0) pairs with a 1 × 1 colour target, so it is 1 × 1; resize to 32 × 16 gives a new target
  that clears to ½; a resize to 9000 is refused and the old target kept; new past 8192 is 0.

**Tests.** tests/line_pipeline.tcyr ports Rust's `line_vertex_layout`, reading the preset back from mabda's documented
pipeline descriptor: stride 28, per vertex, float32x3 at 0 location 0, float32x4 at 12 location 1. It adds the embedded
shader and the early returns (16 assertions). tests/mesh_pipeline.tcyr ports Rust's `depth_buffer_format` and adds the
side clamp (9). tests/gpu_line.cyr has 28 assertions on the Radeon. **15 mutations each fail it:**
- the pipeline: depth writes on (3), compare Always (2) or Greater (3), a line strip (2), blending off (2);
- the uniforms: no view-projection write (2), no initial identity (1);
- the draw: 2 vertices short (3), half the upload (3), the depth cleared (4), the colour cleared (3), no pipeline set (9);
- the depth buffer: a zero side made 2 (3), a refused resize releasing the old target (1), a resize keeping the old one
  (4).

**Ledgers.** Rust tests 336 → 338 (`line_vertex_layout`, `depth_buffer_format`). Surface 559 → 572 ported and 98 → 99
n/a, the new n/a being `DepthBuffer::view`, which mabda's record holds (`surface_parity.py`'s EXCEPTIONS). No bench: a
line draw's CPU work is the batch's shapes, benched since M2.

### 7.8 Part b, third bite (a): the mesh pipeline's CPU half (2026-12-03)

**The split.** `mesh_pipeline.rs` is three bites:
- **b3a**, this one: `CameraUniforms::set_model`, the three uniforms' `Default`s, and Rust's 13 CPU tests;
- **b3b**: `Mesh` and `MeshPipeline` on the device. With no lights and an ambient intensity of 0, pbr.wgsl's colour is
  an exact 0, so its depth, culling and blending give analytic scenes. `create_shadow_bind_group` takes M7's
  `ShadowMap`, so it waits for it;
- **b3c**: the lit scenes, class G's sampled half, once the tolerance is derived from WGSL's accuracy rules, including
  the interpolation of varyings.

**What.** `src/mesh_uniforms.cyr` in the core library and every profile (the uniforms are CPU types, as `env_cpu.cyr`
and `shadow_math.cyr` are): `SrCameraUniforms_default`, `SrLightUniforms_default`, `SrShadowPassUniforms_default` and
`SrCameraUniforms_set_model` (ADR 0002 #71).

**The correct normal matrix.** Each entry is the exact cofactor over the exact det rounded once, or, when |det| ≤
1e-10f32 (compared exactly), the cofactor rounded once. An exact zero takes IEEE 754's sign on the terms; a non-finite
input takes IEEE 754's f64 evaluation, exact there. The port:
- computes the nine cofactors in f64 (exact products, one rounding each) and det with a bound of 2^-50 of its terms'
  sum;
- decides the threshold in f64 unless |det| lies within twice that bound of 1e-10f32, and then by the exact signs of
  det ∓ 1e-10f32 on crsum's accumulator;
- brackets each quotient's f32 inline, and bisects exactly (viz's `_sr_xq_round`) when the bracket spans two f32, or
  from the quotient's sign alone when det cancels inside 4E;
- rounds a singular row's cofactors through `_sr_cr_sum_f32`.

There is no gap.

**The corpus.** A new golden module, `mesh` (`tests/golden/mesh.tsv`, 142 rows, all emitted), comes from
`validate.py`'s `mesh_reference` (Fractions) and is replayed by tests/parity.tcyr. It holds:
- Rust's test matrices, 48 seeded compose_trs models, 48 general matrices (entries up to 2^±40) and 8 near-singular
  integer ones;
- the threshold exactly (diagonal and as (1 + T) − 1, which f64 lands above), an ulp past it, ±2^-136 past it where
  f64's det rounds onto it, and 2^-57 past it as (2^22 + x) − 2^22, which f64 makes 0;
- a quotient on an f32 midpoint, and 2^-70 either side of one where f64's quotient is the midpoint;
- singular cofactors on a midpoint and 2^-48 or 2^-60 past one;
- f32 det overflow (2^300: Rust's whole normal matrix is 0) and cofactors that underflow;
- a det that cancels to 1/402 of f64's value, inside 4E, and one whose f64 error exceeds the slack;
- signed zeros (a −0 cofactor), reflections, a +∞ det, NaN dets and a non-finite translation.

Rust 1.2.0's f32 sequence is wrong on 115 of the 139 set_model rows, 618 of 1,251 entries, 110 of them by more than 16
ulp. Building f32 matrices whose det cancels below 2^-50 of its terms needed structure, not search: (K² + x) − K² with
K² + x past f64's 53 bits.

**Tests.** tests/mesh_uniforms.tcyr: Rust's 13 CPU tests, kept with their tolerances (the corpus checks exactness),
and 600 seeded matrices (general, compose_trs, small integers) plus the threshold's edges, each with `_sr_mesh_slack`
at 2^40, so every fast path is off; the entries must match the default slack's. 25 assertions.

**Mutation.** 20 mutants all fail the replay or the tests: the threshold's exact comparison and both f64 margins, det's
sign (fast and exact), the inline and slow brackets and their relative bound, the zero signs, the singular cofactor's
zero, the non-finite branch and its rounding, the finiteness check, the cofactor table, det's exact terms, the
quotient's sign flip, the fast-path guard, the model copy and the w lanes. The first sweep (16 mutants) left 5
survivors, each a missing row (above), now emitted.

**Speed.** `mesh/set_model_1000` (new, `tests/mesh.bcyr`; Rust has no bench for it): about 330 ns a matrix, beside
`math/compose_trs` at 175 ns. The first cut ran 573 ns: about 40 function calls and 54 integer divisions a matrix. The
fast path is now inline, with a factor-offset table built at load.

**Ledgers.** Rust tests 338 → 352 (mesh_pipeline.rs's other 14: `rust_test_ledger.py` maps it to
tests/mesh_pipeline.tcyr and tests/mesh_uniforms.tcyr). Surface 572 → 576 ported. The corpus is 28,391 rows in 30
modules.

### 7.9 Part b, third bite (b): Mesh and MeshPipeline on the device (2026-12-03)

**What.** `src/mesh_pipeline.cyr` gains `SrMesh` (`new`, `drop`), `SrMeshDrawParams` and `SrMeshPipeline` (`new`, the
material, shadow and IBL layouts, `update_camera`, `update_lights`, `update_shadow_pass`, `update_material`, `draw`,
`draw_into_pass`, `drop`), in both GPU profiles (ADR 0002 #72). Rust's `pbr.wgsl` is in `shaders/`, verbatim, embedded
as `SR_WGSL_PBR` (12,124 bytes; every compile carries it in the string pool). `gen_layout.py` now checks pbr.wgsl's
uniform structs and VertexInput against soorat's copy. The pipeline is Rust's:
- four groups: camera, lights, material and shadow-pass uniforms; the material texture; the shadow map; the IBL cubes
  and LUT;
- mabda's 3D vertex preset and u32 indices;
- back faces culled, counter-clockwise front;
- alpha blending, depth Less with writes, the depth cleared to 1 by each draw.

`create_shadow_bind_group` binds M7's `ShadowMap`, so it moves to M7 (SPLITS). Until then a caller builds the group
against `shadow_bind_group_layout`, as the test does.

**The refactor** (the third pipeline). Two steps were common to the sprite, line and mesh pipelines and are now shared
helpers in `src/sprite_pipeline.cyr`, first in the profile:
- `_sr_uniform_buffer`, a uniform buffer holding its initial bytes;
- `_sr_pass_begin`, a pass whose colour target is cleared or kept, with an optional depth attachment cleared or kept.

Their construction and freeing differ per pipeline and stay apart. The sprite and line GPU programs pass unchanged (76,
28).

**Class G, analytic.** pbr.wgsl's colour is `ambient_ibl + direct`. With the default light array (no lights) and
black IBL (zero-initialized 1 × 1 cubes, a black LUT), every term is a finite value times an exact 0. So the colour is
exactly (0, 0, 0) and the alpha is `base_color.a`. tests/gpu_mesh.cyr compares every pixel with `gm_model`. It builds
the shadow group from a 1 × 1 depth target and a LessEqual comparison sampler, and the IBL group by hand. The scenes:
- a counter-clockwise quad (in NDC, y up) drawn and a clockwise one culled;
- depth Less with writes: an alpha-0 quad at z ¼ hides an opaque one behind it at ¾, which is drawn where it is
  nearest;
- a draw that keeps the colour target;
- `draw_into_pass` in the caller's pass;
- `update_camera` with a model translated by exact pixels (3 right, 2 down);
- `update_material` at alpha 0 hiding the mesh;
- an empty mesh, which draws only the clear;
- the depth buffer read back: exactly 1 wherever nothing was drawn, below 1 where something was. A drawn depth is an
  interpolated value, not pinned bit for bit, so it is checked as below 1, not exactly.

**Tests.** tests/mesh_pipeline.tcyr (21 assertions with `depth_buffer_format`): the structs (SrMesh 24 bytes,
SrMeshPipeline 88, SrMeshDrawParams 56), the embedded shader, the index count's u32 clamp, an empty mesh with no
buffers, a refusal without a context, a missing layout's Err. tests/gpu_mesh.cyr: 36 assertions on the Radeon. **16
mutations each fail it** (failed assertions in brackets):
- culling: none (3) or front (7);
- depth: writes off (5), compare Always (3) or Greater (7), not cleared by the draw (7);
- blending off (4);
- indices: u16 (7), 6 short (4), half the index bytes uploaded (18);
- the camera's (1) or the material's (1) update skipped;
- the shadow sampler as a filtering one (pipeline refused);
- the IBL group unbound (18);
- in the shared helpers: no initial uniform bytes (7), depth loaded instead of cleared (7).

**Ledgers.** Surface 576 → 602 ported (the mesh pipeline, Mesh, MeshDrawParams and lib.rs's re-exports);
`create_shadow_bind_group` pending at M7. Rust tests unchanged at 352: Rust's mesh smoke test needs M7's shadow and
environment maps. No bench: a mesh draw's CPU work is two buffer uploads.

### 7.10 Part b, third bite (c): class G's lit scenes (2026-12-03)

**What the specifications govern** (read from their sources, WGSL and WebGPU's Bikeshed and Vulkan's AsciiDoc):
- **WGSL's accuracy table** covers the shader's arithmetic. `+ - *`, `max`, `min` and `clamp` are "correctly rounded",
  which WGSL defines as either neighbouring f32, since it sets no rounding mode. `/` is 2.5 ULP and `inverseSqrt` 2 ULP;
  `sqrt`, `length`, `normalize`, `dot`, `mix` and `pow` are inherited from their defining expressions (`pow` from
  `exp2(y * log2(x))`). `log2` errs by 2^-21 absolute on [0.5, 2], else 3 ULP; `exp2` by 3 + 2|x| ULP. Reassociation
  is allowed, fusion only where at least as accurate, and subnormals may flush.
- **WebGPU** defines the front face by the sign of the framebuffer-space area, which confirms counter-clockwise in NDC
  as front (§7.9). It defines a fragment's depth as Σ bᵢ dᵢ, and a fragment input as "the interpolated fragment input,
  based on the barycentric coordinates", **with no precision**; its privacy section calls interpolation precision
  machine-specific.
- **Vulkan** is silent on interpolation too, but governs the formats: a unorm texel c is c/(2^b − 1); a store to a float
  format rounds to either neighbour; blending runs at no less than the destination's precision; fixed-function
  arithmetic keeps 1·x = x, x·0 = 0 and x + 0 = x.

**The maintainer's call** (ADR 0003 #7): design the lit scenes around interpolation, under one stated assumption, that
an interpolated value lies within 2^-20 of the exact one.

**The scenes** (tests/gpu_lit.cyr, `scripts/gpu_test.sh lit`): a quad over a 16 × 16 rgba16float target through the mesh
pipeline (pbr.wgsl verbatim), one directional light, every vertex the same normal, colour and uv. With camera_pos
(0, 0, 2^40) the view vector is (0, 0, 1) to 2^-40 wherever the fragment lies, so the world position barely enters. The
ambient intensity is 0, which zeroes the black image-based lighting exactly, and a zero `light_view_proj` makes every
shadow coordinate's w 0, so `sample_shadow` returns 1. There are five cases:
- a rough dielectric;
- a smooth metal;
- a very rough half-metal;
- a grazing case with h·v ½, where Fresnel's (1 − h·v)⁵ is large enough to matter;
- roughness under the shader's 0.04 floor.

**The derivation** (`scripts/oracle/gen_lit.py`, stdlib only; CI checks it): an interval evaluation of pbr.wgsl's lit
path through `fs_main`, in exact rationals. Each operation widens its exact result by its rule:
- either neighbouring f32 for the correctly rounded operations, 2.5 ULP for `/`, 2 ULP for `inverseSqrt`;
- `log2` and `exp2` bounded in 80-digit Decimal, padded outward;
- a product–quotient chain by (1 + 2^-23)^products · (1 + 2.5·2^-23)^quotients, and a sum of n terms by (n − 1) ULPs of
  its magnitudes, so no reassociation escapes the bound;
- the literals PI, 1e-7, 0.04 and 0.001 as either neighbouring f32.

The interpolated inputs carry the 2^-20 allowance, the blend over (0, 0, 0, 0) one f16 ULP, and the store either
neighbouring f16. The result, `tests/lit_cases.cyr` (generated), is the set of f16 values a conforming device may
write per channel: 3 to 4 values each. Two checks guard it:
- each case's exact value at the quad's centre, the formula in 80-digit Decimal with π and the literals exact, must lie
  inside its range;
- a plain f32 run of the shader (round to nearest, written order) at the corners and the centre must too.

Asserting that n·v and h·v stay below 1 (pow(0, 5) leaves WGSL's finite range) caught a first normal facing the camera.
Putting the grazing normal on the half vector gave 8-ULP ranges, because GGX's `ndh²·(a² − 1) + 1` cancels at the peak;
it now sits off it.

**On the Radeon:** every pixel of the five cases lies inside its range: 30 assertions.

**Mutation.** 10 mutants all fail it:
- 5 in the port: lights, material, camera or shadow pass not uploaded, or written 16 bytes off;
- 5 in the reference, each applied consistently to the evaluator and the exact value, the plain-f32 self-check off so
  the device judges: Fresnel's exponent 4 (caught by the grazing case only, which is why it was added), GGX with a² in
  place of a⁴, geometry's k over 4, the diffuse term without its 1/π, and k_d without (1 − metallic).

With its self-check on, gen_lit.py itself refuses four of those five, since the plain f32 run falls outside the mutated
ranges.

**Part b is complete:** the sprite, line and mesh pipelines, with class G's analytic and lit scenes. Rust's
`sprite_grid` corpus scene (sRGB conversions, translucent blends) still waits: Vulkan leaves sRGB conversion precision
to the implementation, so it needs its own bound first.

### 7.11 M6's rest: errors, mabda's own types, capabilities, terrain, the BRDF LUT and the model (2026-12-03)

**Errors** (ADR 0002 #73). Rust's `From<mabda::GpuError> for RenderError` is `sr_error_from_gpu(code)`
(`src/gpu_error.cyr`). Adapter not found, device request, surface configuration, shader and pipeline keep their kind,
none is SR_ERR_NONE, and every other code, an unknown one too, is SR_ERR_OTHER. The message stays in mabda's error
channel (#1). error.rs's five `from_gpu_error_*` tests are in tests/mabda_reexports.tcyr.

**mabda's own types** (#73). Rust's profiler.rs, capabilities.rs and instancing.rs re-export mabda 1.0's
`FrameProfiler`, `GpuTimestamps`, `PassTiming`, `ProfileScope`, `GpuCapabilities`, `webgpu` and `InstanceBuffer`. In
2.0 they are mabda's own functions in the one namespace (#3), and their tests run on those functions:
- vertex.rs's 2 and instancing.rs's 4 in tests/mabda_reexports.tcyr (24 assertions with error.rs's 5);
- profiler.rs's 8 in tests/profiler.tcyr (13 assertions).

**Capabilities** (#73). `SooratCapabilities` is a trait Rust implements for mabda's record. Cyrius can't implement a
trait for another library's record, so `meets_soorat_requirements` is the function
`SrSooratCapabilities_meets_soorat_requirements(caps)` (`src/capabilities.cyr`), over the record's accessors: a 2D
texture of at least 2048, a uniform buffer of at least 16,384 bytes and at least 4 bind groups.
`sr_check_soorat_uniforms(out)` writes eight `SrUniformCheck` records (name, size, fits) and returns 8.
capabilities.rs's 4 tests are in tests/capabilities.tcyr (18 assertions).

**Terrain and the BRDF LUT** (#74). `sr_create_terrain_mesh(ctx, config, heights, n, a)` and
`sr_create_brdf_lut_texture(ctx, size, samples, a)` take the caller's allocator, as `sr_generate_terrain` and
`sr_generate_brdf_lut` do: the global `alloc` never frees, so a temporary arena per call would leak.
- tests/gpu_mesh.cyr reads the terrain's buffers back byte for byte against the generated vertices and indices.
- tests/gpu_optics.cyr (12 assertions) checks three things: the LUT's texels read back as `sr_generate_brdf_lut`'s
  class-A bytes; sampled through the sprite pipeline, it reads as linear data, which shows its format (a readback
  can't); and a zero size or one past the device's limit is refused.
- tests/pbr_optics_gpu.tcyr checks, with no device, the zero size and the allocation failure.

**The combined profiles** (#75; the maintainer's decision, 2026-12-03). `create_brdf_lut_texture` needs `gpu` and
`optics`, and `load_model` needs `gpu` and `gltf`. A function that needs two optional features lives in a combined
profile: the `gpu` profile plus the other feature's modules and a bridge file, with Rust's signature kept.

| Profile | Contents | Bundle |
|---|---|---|
| `[lib.gpu-optics]` | `gpu` + color_optics, pbr_optics, pbr_optics_gpu | `dist/soorat-gpu-optics.cyr`, 779 KB of source |
| `[lib.gpu-gltf]` | `gpu` + gltf, gltf_check, gltf_model | `dist/soorat-gpu-gltf.cyr`, 931 KB of source |

Neither profile brings a new dependency: prakash and bayan are the `optics` and `gltf` profiles' own.

**Static data**, each GPU program's `.data`, against the compiler's 128 KiB advisory:

| Program | Static data |
|---|---|
| mesh (the `gpu` profile) | 65,192 B |
| sprite (the `gpu` profile) | 65,912 B |
| optics (`gpu-optics`) | 65,720 B |
| model (`gpu-gltf`) | 65,600 B |

**The model** (#75). `SrModel` (40 bytes) owns its meshes and textures (`SrModel_drop`).
`sr_load_model(ctx, bytes, len, a)` returns one of four results:
- Ok(the model);
- Err(SR_ERR_MODEL) for an invalid document (`src/gltf.cyr`'s verdicts, #62);
- Err(SR_ERR_TEXTURE) when an image doesn't decode (Rust's `?`);
- Err(SR_ERR_OTHER) when memory runs out or a mesh's buffer is refused.

An image the loader couldn't read (an external file) becomes a white pixel, as in Rust. The fixtures are
`tests/data/model_textured.gltf` and `model_external_image.gltf`. Two test files cover it:
- tests/gltf_model.tcyr, with no device (5 assertions);
- tests/gpu_model.cyr, on the device (20 assertions): a textured model's buffers and texels read back exactly, the
  white pixel, and both errors.

Seven mutations of the two bridge files each fail their tests.

**integration.rs's `texture_cache_workflow`** is in tests/texture.tcyr (73 assertions).

**M6's ledgers.**
- Surface: 102 of 102 items ported.
- Rust tests: all 60 portable tests ported, plus 5 n/a (render_target.rs's and compute.rs's four `size_of` tests, and
  gpu.rs's re-export).
- Overall: 611 of 912 surface items and 376 of 502 Rust tests ported, none of M6's pending.

### 7.12 M6's close: three targets, and a NaN's sign (2026-12-03)

**The three targets.** Nineteen test files were run on x86_64 ELF, on aarch64 (qemu) and as x86_64 PE (wine):
- the five parity replays;
- every M6 CPU test file;
- tests/env_cpu.tcyr.

The first aarch64 run failed one row. With the fix below, all three targets pass, and all 215 per-function lines
(every module's row counts and ulp histograms, every file's assertion count) are identical on the three.

**A NaN's sign** (ADR 0002 #48). The failing row is `face_mip_chain` on an f16 face of +∞, −∞, a −NaN and 1: x86 gave
0xFE00 (the expected value) and aarch64 0x7E00. IEEE 754 leaves a NaN's sign open (§6.3), and the two hardware
families differ: ∞ + −∞ is −NaN on x86 and +NaN on ARM. The first NaN in the sum's order then propagates. The port
summed the four taps' specials in f64, so its bytes depended on the target. So did the reference, which summed in
Python floats.

The chain now fixes the sign itself, in integers (`_sr_ch_special`; `validate.py`'s `_f16_avg` does no float arithmetic
on a special):
- the first NaN tap in tap order gives its sign (§6.2.3: an input NaN propagates);
- +∞ and −∞ without a NaN give +NaN;
- otherwise the result is the infinity.

The recorded row's value stands. Four emitted rows pin the rule where x86 and ARM differ: a +NaN tap after ∞ + −∞,
∞ + −∞ alone, two NaNs of opposite sign, and three +∞ with a subnormal. The code before the fix fails two of them on
x86. The corpus is now 28,395 rows.

**The device.** `sh scripts/gpu_test.sh` passes all nine GPU programs on the Radeon (265 assertions): sprite 76, line
28, mesh 42, lit 30, optics 12, model 20, texture 37, material 12, ranga 8.

**M6 is complete.** Still to do: Rust's `sprite_grid` scene waits for a bound on sRGB conversion (§7.10), and the extra
benches `texture/cache_lookup_1000` and `mesh/set_model_1000` wait for a quiet bench run. Next is M7: shadows, image-based
lighting, and the PBR and skinned paths.

## 8. M7: shadows, image-based lighting, the PBR and skinned paths (parts a–c, 2026-12-03; M7 complete)

M7 began on 2026-12-03. Its surface is 42 items: shadow.rs's GPU half (29), environment.rs's GPU half (12) and
`MeshPipeline::create_shadow_bind_group`. Four Rust tests are pending at M7: environment.rs's two `size_of` checks and
gpu_smoke's `pbr_mesh_with_shadow_and_ibl_renders` and `skinned_pbr_shader_compiles_for_backend`.

**The maintainer's decisions** (ADR 0003 #7, 2026-12-03):
- **Class G extends the 2^-20 design.** The one stated assumption also covers shadow lookups and depth. Shadowed scenes
  are checked only where lit or shadowed is decided; IBL scenes are built so the colour can't depend on a varying
  normal.
- **Skinning is the shader and its compile test.** Rust 1.2.0 has no skinned pipeline, so the plan's skinned scene is
  dropped.

mabda's @public API covers everything M7 needs: a pipeline with no fragment stage, depth bias, a pass with only a
depth attachment, cube writes per face and mip (`gpu_texture_write_layer_level`), a linear sampler that also filters
between mips, and a pipeline with no group layouts (wgpu derives one, as Rust's skinned test needs).

### 8.1 Part a: shadow's GPU half (2026-12-03)

**The port** (`src/shadow.cyr`, in all four GPU profiles; ADR 0002 #76):
- **ShadowMap and ShadowAtlas** are mabda depth targets with Rust's comparison sampler. The atlas's tile functions are
  M4's `sr_tile_viewport_in` and `sr_tile_uv_in`, and `max_lights` is columns² saturated.
- **ShadowPipeline** is Rust's, with `shaders/shadow.wgsl` verbatim (`SR_WGSL_SHADOW`): depth only, back faces culled,
  LessEqual written, and a bias of constant 2 and slope scale 2. `render` clears the map to 1 and draws each mesh.
- **CascadedShadowMap** holds fixed-length arrays and clamps its count to 1–4. `compute_splits` is M4's
  `sr_compute_practical_splits`.
- **`create_shadow_bind_group`** binds a map's target and sampler in the mesh pipeline's group 2.

**Class G for the depth pass** (tests/gpu_shadow.cyr). Every texel of a 16 × 16 map is checked:
- a texel no quad covers reads exactly 1.0, the clear;
- a covered texel reads WebGPU's biased fragment depth, z + depthBias·2^(e − 23) + depthBiasSlopeScale·m. z is exact at
  the texel centre (a dyadic), and m is the quad's exact slope per texel;
- the tolerance is 2^-20 of the largest depth (the stated assumption) plus four f32 roundings of a value below 1.

The scenes: the clear alone; a flat quad at ½; a quad tilted from ¼ to ¾, whose slope bias is 2·(1/16); a clockwise
quad, culled; two overlapping meshes in either order (LessEqual keeps the nearer); and `light_view_proj · (model · p)`,
with a scale and a translation that land on texels [7, 11) × [6, 10), not the [8, 12) of the other order. The other
checks:
- ShadowMap's clamp and its refusal at 8193;
- the cascades' count, splits and matrices, and one cascade rendered;
- the atlas's columns, tiles and lights, and its target bound in the mesh pipeline's shadow layout;
- `create_shadow_bind_group` used in a mesh draw: opaque black under no lights and a black IBL, exactly.

**Results:**
- **The Radeon:** 55 assertions pass. RADV applies the slope bias as WebGPU defines it.
- **No device:** tests/shadow.tcyr (21 assertions) checks the embedded shader, the records, the null-context refusals,
  the cascade and atlas functions on hand-built records (max_lights saturating at 65,536 columns), and the
  bind group's Err(Pipeline).

**Mutation.** 11 of 12 mutants fail it: dropping the bias or halving its slope scale, no culling, loading instead of
clearing, a 64-byte uniform write, drawing only the first mesh, three cascades, the wrong atlas size in `tile_uv`,
swapped bindings, a wrong split count and an off-by-one matrix index. Dropping the constant bias survives: 2^-23 at
depth ½ is a quarter of the 2^-20 interpolation allowance, and both scale with the depth, so no scene under the stated
assumption separates them.

### 8.2 Part b: environment's GPU half (2026-12-03)

**The port** (`src/environment.cyr`, in all four GPU profiles; ADR 0002 #77):
- **EnvironmentMap** is a mabda cube texture with the full mip chain. `from_faces` (RGBA8 sRGB) and `from_faces_hdr`
  (RGBA16 float) run Rust's checks in Rust's order before any GPU call: a zero size, the device's 8192, and each face's
  exact length. Each face's level 0 is its bytes, and each later level is M4's `sr_face_mip_chain` of that face, its
  buffers from the caller's allocator (as the LUT's, #74). `solid_color` is a 1 × 1 cube of one colour. The sampler
  is linear for magnification, minification and mips, clamped to the edge.
- **IblBindGroup** binds the irradiance and prefiltered maps and the BRDF LUT, each with its own sampler.
  `IblBindGroup::layout` and the mesh pipeline's group 3 now come from one helper, `_sr_ibl_layout_fill`, so they can't
  drift apart.

**The checks** (tests/gpu_environment.cyr, 38 assertions on the Radeon):
- **The uploads, exactly:** every face at every level is read back through a one-level, one-layer view and compared
  with the faces (level 0) and `sr_face_mip_chain` (the levels after, class A). The maps are 8 × 8 sRGB (4 levels),
  4 × 4 f16 (3 levels) and `solid_color`, each face different, so a face in the wrong layer shows.
- **The refusals:** size 0, 8193, a face a byte short, a face a texel long, and sRGB-sized faces given to
  `from_faces_hdr` are each Err(Texture), with mabda seeing no call.
- **The format, by sampling:** a readback can't tell sRGB from unorm, so face 0 of a `solid_color` map of 128, viewed
  as 2D and drawn through the sprite pipeline, must read near 55, the byte of IEC 61966-2-1's decode of 128, not 128.
  The window is ±10, because Vulkan leaves the precision of sRGB decoding to the implementation: this checks the
  format, not the precision.
- **The bind group, drawn with (class G, analytic):** HDR maps of zeros and a zero LUT make every image-based term an
  exact 0, so with no lights a covered pixel is opaque black exactly. The check is run with a group in the mesh
  pipeline's layout and with one in `IblBindGroup::layout`'s, which shows the two layouts are equivalent.

**No device:** tests/environment.tcyr (13 assertions) holds environment.rs's two type tests (`size_of` of the records,
ported as their sizes) and the checks that need no device.

**Mutation.** 10 of 11 mutants fail it:
- the faces in reverse order;
- no mip chain, or a chain of one level;
- sRGB uploaded as unorm;
- another face's chain;
- no length check;
- `solid_color` with two colours;
- swapped IBL bindings;
- the LUT's binding declared as a cube;
- the mips stored as the size.

Removing the 8192 check is an equivalent mutant: mabda refuses the same cube, with the same Err(Texture) and no GPU
object.

**M7's surface is ported:** 39 of 39 items, with `EnvironmentMap::view` and the two `depth_view`s n/a. Two Rust tests
remain, both gpu_smoke's, for part c.

### 8.3 Part c: class G's shadowed and IBL scenes, Rust's smoke tests, the skinned shader (2026-12-03)

**Rust's two M7 smoke tests** (tests/gpu_pbr.cyr, 18 assertions on the Radeon):
- **`pbr_mesh_with_shadow_and_ibl_renders`:** Rust's scene on the port. A sphere goes through the shadow pass and the PBR
  pipeline, lit by two `from_faces` maps (4 × 4 faces of byte 180, so the CPU chain's three levels upload) and a BRDF LUT
  of byte 128, into a 64 × 64 sRGB target. Rust's checks: the centre isn't the clear, and a corner is the black clear.
- **`skinned_pbr_shader_compiles_for_backend`:** `shaders/pbr_skinned.wgsl` (ADR 0002 #78) builds a pipeline with a
  derived layout over mabda's skinned vertex layout.

M7's Rust tests are all ported: 380 of 502 overall.

**The shadowed receiver** (tests/gpu_lit.cyr; ranges from `scripts/oracle/gen_lit.py`'s `gls_ranges`). Lit case 0's
quad, with a real 64 × 64 shadow map holding only an occluder over x < 0 at depth ¼, under an identity light projection:
- **Decided, by design.** A lit pixel compares its depth, ½, with the cleared 1.0, and a shadowed one compares it with
  the occluder's ¼. Drawing the receiver into the map too would compare it with its own depth plus a bias of 2^-23,
  less than the 2^-20 allowance: the classic acne case, which no derivation can decide.
- **Every pixel is checked.** On the 16 × 16 target, columns 0–7 are shadowed and 8–15 lit, each at least 2 shadow
  texels from the edge, beyond the PCF footprint (taps ±1/512 plus the bilinear texel).
- **The ranges.** `sample_shadow` sums nine filtered comparisons and divides by 9 (2.5 ULP), so a lit pixel is case 0's
  range times 9/9. WGSL's `0 / 9` may be a signed value a few subnormals from 0, so a shadowed channel lies within ±2^-23
  of 0, with signed f16 compared by value.

**The IBL sphere** (`gib_case`, two cases). Rust's 16 × 8 sphere on a 32 × 32 target, with roughness 1, no lights,
uniform HDR cubes and a 1 × 1 LUT:
- **The colour can't depend on the normal.** With roughness 1, `max(vec3(1 − roughness), f0) − f0` is f0 − f0 = 0
  exactly, so k_s = f0. Each pixel's colour is then ((1 − f0)(1 − m)·albedo·irradiance + prefiltered·(f0·brdf.x +
  brdf.y))·ambient.
- **The two cases.** Metallic 1 (the decided design, the diffuse term an exact 0) gives (0.6, 0.1875, 0.25). Metallic 0
  gives (0.898, 0.88, 0.35); that case was added because with metallic 1 the irradiance map's binding couldn't show
  (ADR 0003 #7).
- **Fresnel stays defined.** The camera position, which only feeds v, sits at (0, 0, −2^40) while the projection looks
  at the sphere's front. So every drawn normal gives n·v ≤ 2^-18, and `pow(1 − n·v, 5)` stays in WGSL's finite range;
  a camera in front would put n·v at 1 near the centre, where `pow(0, 5)` is outside it.
- **The pixels checked.** The silhouette is the regular 16-gon of the meridians θ = 0 and π (radius 8 px, inscribed
  radius 7.85 px). Pixels to 7.3 px from the centre must lie in the range, and pixels from 8.5 px out must be the clear,
  exactly. The margins cover subpixel snapping.
- **What's assumed.** Texture filtering is read as interpolation under the stated 2^-20 assumption (ADR 0003 #7).

**Results:** tests/gpu_lit.cyr now holds 58 assertions; all pass.

**Mutation.** All 8 mutants fail it:
- in the port: a shadow pass that draws nothing, irradiance or prefiltered bound from the other map, and no mip chain;
- in the reference, each applied to both the interval evaluator and the exact formula so the generator accepts it: no
  ambient factor, brdf.x and .y swapped, no diffuse term, and a lit shadow factor of ½.

`gen_lit.py`'s own exact-value check refuses each of those reference mutants when only the evaluator is changed.

**A test bug found on the way.** `sr_sphere` writes an `SrMeshData`, 40 bytes, and a 32-byte buffer let its last word
(`material_index`, −1) overwrite the next local, which crashed the IBL scene. tests/gpu_pbr.cyr had the same buffer
and passed only by stack layout. Both are fixed.

### 8.4 M7's close (2026-12-03)

**The gate** is clean: 47 test files with zero warnings, every parity row, fmt and lint 0, audit 0, 12 bundles, and every
script.

**The device:** `sh scripts/gpu_test.sh` passes all twelve GPU programs on the Radeon, 404 assertions:

| Program | Assertions |
|---|---|
| sprite | 76 |
| lit | 58 |
| shadow | 55 |
| mesh | 42 |
| environment | 38 |
| texture | 37 |
| line | 28 |
| model | 20 |
| pbr | 18 |
| material | 12 |
| optics | 12 |
| ranga | 8 |

**Three targets.** The CPU core hasn't changed since M6's three-target close (§7.12), so the files M7 added or touched
were run on x86_64 ELF, aarch64 (qemu) and x86_64 PE (wine): tests/shadow.tcyr, environment.tcyr, mesh_pipeline.tcyr,
line_pipeline.tcyr, sprite_pipeline.tcyr, texture.tcyr and mesh_uniforms.tcyr. Every line is identical on the three.

**M7 is complete:**
- **Surface:** 39 of 39 items ported, three n/a (the `view` and `depth_view` fields mabda's records carry).
- **Rust tests:** all 4 ported.
- **Overall:** 656 surface items and 380 Rust tests.

**Also recorded:**
- The repository's own compiles carry every `[embed]` in cycc's string pool, so they grew by `pbr_skinned.wgsl`'s 11 KB.
  No bundle carries it.
- Still waiting from earlier milestones: Rust's `sprite_grid` scene waits for a bound on sRGB conversion, and the extra
  benches `texture/cache_lookup_1000` and `mesh/set_model_1000` wait for a quiet bench run.

Next is M8: post-processing, particles and screenshots.

## 9. M8: post-processing, particles, screenshots (parts a–e, 2026-12-03; M8 complete)

M8 began on 2026-12-03. Its surface is 69 items in five modules (hdr, postprocess, ssao, gpu_particles, screenshot) and
its Rust tests 35, gpu_smoke's four among them.

**The maintainer's decisions** (ADR 0003 #7, decided at M8):
- **The post chain: uniform regions.** Pixels whose every sample (and filter neighbour) lies in one region of uniform
  input are checked against ranges `scripts/oracle/gen_post.py` derives; there is no new assumption, and the blur's
  weights are seen only through their sum.
- **SSAO: a flat unoccluded plane, exactly 1.** No choice was needed: SSAO's directions hash `sin` past ±π, where WGSL
  bounds nothing.
- **Screenshots.** The core goes in the gpu profile with selah's private encoders vendored (D8, L9 open); the six
  selah-typed functions go in a `[lib.screenshot]` profile after probe P33. PNG and BMP are decoded back exactly, and
  JPEG is checked as the vendored encoder's own output.

**Bites:** a, hdr and postprocess; b, ssao; c, gpu_particles; d, the screenshot core; e, the `screenshot` profile.

### 9.1 Part a: hdr and postprocess (2026-12-03)

**The port** (ADR 0002 #79):
- **`src/post_uniforms.cyr`** (new, core) holds the CPU half: ToneMapMode, `SrBloomUniforms_new` and `_default`, and
  PostProcessUniforms' `_default`, `_new` and `_with_bloom_intensity`.
- **`src/hdr.cyr`** (new, in every GPU profile) holds HdrFramebuffer, BloomTargets and BloomPipeline, plus the
  full-screen pass, pipeline and input-layout helpers that `src/postprocess.cyr` (new) shares for PostProcessPipeline.
- The shaders are Rust's `bloom.wgsl` and `postprocess.wgsl`, verbatim.
- `src/log.cyr` gains `_sr_error` for Rust's error events.

**A Rust defect** (ADR 0002 #79): BloomUniforms' texel size rounds twice past 2^24. The port rounds the exact 1/width
once, and the new golden module `post` (67 rows, class A) holds the sides past 2^24, u32::MAX and a seeded spread.

**Class G, the post chain** (tests/gpu_post.cyr, ranges from `gen_post.py`, which imports `gen_lit.py`'s interval
kit):
- **The input:** every scene's input is a 32 × 32 Rgba16Float checkerboard of two regions.
- **The scenes:** Reinhard at exposure 1.5, ACES at 1, the bloom composite (intensity ¼), and the bloom chain's three
  targets: the threshold (one region inside the soft knee, the other clamped to 1), the horizontal blur and the
  vertical blur.
- **The checked pixels:**
  - for a pass that samples once, columns and rows 0–14 and 17–31;
  - for the horizontal blur, columns 0–9 and 22–31 and rows 0–13 and 18–31;
  - for the vertical blur, 0–8 and 23–31 both ways.
- **Why those:** each later pass's samples and their filter neighbours must land on texels the previous pass decided.
  A first version checked a column too close after a blur; working the rule through fixed it.
- **Why a checkerboard:** splitting in both directions makes the blurs' directions show.

**Results:**
- **The Radeon:** 46 assertions, among them Rust's `post_processing_composites_bloom_when_bound` (½ stored as 127 or
  128 in Rgba8Unorm).
- **No device:** tests/hdr.tcyr and tests/postprocess.tcyr hold Rust's 12 unit tests and the checks without a device.

**Mutation.** 11 of 12 mutants fail it:
- in the port: the bloom pipeline ignored, `clear_bloom` keeping its group, the threshold pass blurring, swapped blur
  directions, the vertical pass skipped, an overstated texel size, and exposure ignored;
- in the reference, each applied to both the derivation and the exact value: ACES's a, Reinhard's denominator, a blur
  side dropped, and no exposure.

An understated texel size (bloom uniforms half written) survives. That is the blind spot of uniform regions: nearer taps
stay in their region.

**Found on the way:** `hdr.cyr`'s first `_sr_bp_free` silently replaced `animation.cyr`'s function of the same name.
Cyrius keeps the last definition, and the gate counts the warning. It is renamed `_sr_blp_free`.

### 9.2 Part b: ssao (2026-12-03)

**The port** (ADR 0002 #80):
- **`src/ssao.cyr`** (new, in every GPU profile) holds SsaoPipeline, over Rust's `ssao.wgsl` verbatim, with Rust's
  layout: the depth texture with a filtering sampler, the normal texture with a filtering sampler, and the uniforms.
- **The CPU half** is SsaoUniforms' `_default` and `_new`, in the core's `src/post_uniforms.cyr`.
- **The shared full-screen pass helper** gains a white clear, which Rust's SSAO pass uses.
- **The `post` golden module** gains SsaoUniforms' rows, with sample counts past 2^24 (74 rows).

**mabda has no single-channel format** (filed as L30: `mabda/docs/development/issues/2026-12-03-single-channel-render-
target-formats.md`). Rust's SSAO renders into R8Unorm or R16Float, so the port's occlusion goes to Rgba8 or Rgba16Float
until mabda adds them (`UPSTREAM(L30)` in `src/ssao.cyr`).

**Class G, the flat plane** (tests/gpu_post.cyr; the derivation in `gen_post.py`'s docstring). The inputs:
- a 16 × 16 depth buffer cleared to ½ and a normal texture of (½, ½, 1), both sampled nearest;
- identity projection matrices;
- radius ½, bias 0.025, intensity 1, 16 samples.

Every sample's comparison fails by at least the bias, whatever the `sin` hash returns, so the occlusion is exactly 0.
Each of the 256 pixels is 1 within an f16 step, because WGSL's `0 / count` may be a signed subnormal. wgpu accepts a
filtering sampler on the depth texture, as Rust's pipeline needs.

**Rust's tests:** `post_processing_and_debug_pipelines_build_and_run` builds and runs the post, bloom, SSAO (into Rgba8)
and line pipelines; ssao.rs's 4 unit tests are in tests/ssao.tcyr. tests/gpu_post.cyr now holds 71 assertions.

**Mutation.** Every port mutant fails a test:
- the device test catches swapped depth and normal bindings, the depth bound as float, the uniforms unbound, and a
  skipped pass;
- the golden rows catch a wrong sample count, since the flat plane's output doesn't depend on the uniforms.

A reference claiming half occlusion, applied to both the derivation and the exact value, fails on the device.

### 9.3 Part c: gpu_particles (2026-12-03)

**The port** (ADR 0002 #81):
- **`src/particle_params.cyr`** (new, core) holds GpuParticle's and SimParams' Defaults, `SR_MAX_PARTICLES` and
  `sr_particles_to_instances`, the conversion `to_instance_data` applies.
- **`src/gpu_particles.cyr`** (new, in every GPU profile) holds GpuParticleSystem, on mabda's compute tier, over Rust's
  `gpu_particles.wgsl` verbatim.
- **Golden rows:** the Defaults join the `post` module (76 rows), and the `constants` row `MAX_PARTICLES`, pending since
  M0, now replays.

**Class G, particles after five steps** (tests/gpu_particles.cyr, ranges from `gen_post.py`):
- **The derivation:** each step is the shader's arithmetic under WGSL's rules, `pow` through `exp2(y·log2(x))`, the
  intervals carried from step to step.
- **The scene:** six particles under `simulate(1/60)`'s defaults (gravity −9.81, damping 0.98). One dies in step 3, two
  start dead, and every alive-or-dead check is decided.
- **The checks:** every one of the 72 values read back from the particle buffer lies in its range, and
  `to_instance_data` returns the three alive with their positions as translations.
- **The ranges' width:** up to 124 f32 ulps. WGSL bounds `log2` near 1 only absolutely (2^-21), so the factor
  pow(0.98, ~1) carries a few ulps a step.

**Rust's tests:**
- **`particle_damping_is_frame_rate_independent`:** checked against derived ranges instead of its 1e-6.
- **`particle_system_simulates_and_reads_back`:** with the out-of-range count, which must be clamped.
- **The 5 unit tests:** in tests/gpu_particles.tcyr.

All of gpu_smoke's 9 tests are now ported.

**Mutation.** All 8 mutants fail a test:
- `simulate` dropping gravity;
- the parameters' count left unclamped;
- floor instead of ceiling for the workgroups;
- a short upload;
- the alive filter taking life 0;
- the size missing from the diagonal (the CPU test);
- in the reference, applied to both the derivation and the exact value: damping per dt·30, and gravity on x.

### 9.4 Part d: the screenshot core (2026-12-03)

**The port** (ADR 0002 #82; in the gpu profile, as decided):
- **`src/screenshot.cyr`** (new) holds ScreenshotFormat, `sr_encode_pixels`, `sr_capture_render_target` and
  `sr_save_to_file`.
- **The encoders** are selah 1.0.1's PNG, BMP and JPEG, vendored by the new `scripts/vendor_selah_enc.py` into
  `src/selah_enc.cyr` (D8's stand-in for L9; renamed, so the `screenshot` profile's selah won't collide). Their cost is
  probe P34 (§1.28): +17 KB of static data a GPU compile.
- **L31 filed:** mabda's public API reads no texture's or render target's size back, so `sr_capture_render_target`
  takes the size from its caller. The request is
  `mabda/docs/development/issues/2026-12-03-texture-size-and-format-accessors.md`.

**The oracle** (ADR 0003 #7's M8 decision):
- **The fixtures.** Eight patterns are encoded in each format and must equal their fixtures in
  `tests/golden/screenshot/` byte for byte.
- **The checker.** The new `scripts/oracle/check_screenshots.py` (in CI and the gate) validates those fixtures with
  stdlib decoders written from the specifications, independently of the encoders:
  - **PNG:** the signature, every chunk's CRC, IHDR, IDAT inflated and unfiltered. Every filter type is exercised, one
    pattern built so that Average wins.
  - **BMP:** the file header, the V4 header and its fields, each channel through its mask, rows bottom-up.
  - **JPEG:** the markers, a baseline 8-bit three-component SOF0 at the pattern's size, stuffed entropy data and EOI.
- **The results.** PNG and BMP decode back to the pattern exactly. JPEG has no single correct output, so its bytes are
  checked as the vendored encoder's own output at quality 75.
- **A second decoder.** chitra decodes each encoding again: PNG and BMP to the pattern exactly, JPEG to its size.
- **Regenerating.** Each test run writes its encodings to `build/screenshot/`; after an encoder changes,
  `check_screenshots.py . --write` validates them and makes them the fixtures.

**The device** (tests/gpu_screenshot.cyr, 7 assertions; Rust has no device test of capture): captures of an Rgba8 target
and an Rgba8 sRGB one (a copy reads the stored bytes as they are) equal the encodings of their pixels in all three
formats; a zero size and a size other than the target's are refused.

**Rust's tests:** the 7 core tests are in tests/screenshot.tcyr; the 3 selah-typed ones are part e's.

**Mutation:**
- Seven damaged fixtures are each refused by the checker: a stale CRC, a pixel changed with the CRCs fixed, a BMP pixel,
  a top-down BMP, a JPEG's width, a missing EOI, and an Average row relabelled Sub.
- 5 of 6 port mutants fail the test. Removing the overflow check is equivalent: only a side of 2^31 or more lets
  w·h·4 wrap, and selah's encoders refuse those sides.

### 9.5 Part e: the screenshot profile (2026-12-03)

**The dependency.** Probe P33 (§1.29) found that selah 1.0.1's bundle puts every including compile over the 128 KiB
static-data advisory. Its HTTP client, `sandhi`, is 113 KB of that, and none of the six functions reaches it. Filed as
L32 (selah) and L33 (sigil's oversized buffers). The maintainer's call: fix selah with a patch release, then come back.
selah 1.0.2 (`5609740`) ships `dist/selah-core.cyr` without the network clients. Probe P35 (§1.30) measures it:
- +54,776 B of static data;
- a gpu,ranga compile of 116,728 B, 14,344 under the advisory;
- about 733 KB with DCE;
- no name shared with mabda or `src/`.

`[deps.selah]` takes that bundle, behind the new `screenshot` feature (`--features gpu,screenshot`).

**The port** (ADR 0002 #83):
- **`src/screenshot_selah.cyr`** (new), the `[lib.screenshot]` profile (`gpu` plus this file, which includes ranga
  and selah's core bundle). It holds `sr_to_selah_format`, `sr_capture_screenshot`, `sr_capture_screenshot_region`,
  `sr_annotate_capture`, `sr_redact_capture`, `sr_copy_to_clipboard` and `sr_screenshot_free`.
- **selah's own types:**
  - a capture is an SlScreenshot record on the freelist that owns its encoded bytes;
  - its id is a version 4 UUID soorat draws from the kernel (RFC 9562 §5.4);
  - its time comes from `clock_epoch_ns()`;
  - a region's Rect corners are the u32s rounded once to f32.
- **The region** is checked before the readback (the same outcomes as Rust's order), and an empty one is refused as
  the encoder refuses a zero side.
- **The bundle.** `dist/soorat-screenshot.cyr` is the 13th bundle. distlib names three x86_64-agnos names that selah's
  spawn needs and the AGNOS stdlib lacks: L34, appended to selah's cyrius issue. AGNOS isn't among soorat's targets.
- **The profile's limits.** It can't share a compile with `acoustics` or `thermo` (ranga's L18), so its tests are their
  own files. Their compile holds 116,744 B of static data.

**The oracle** (no new class: what the bridge passes to selah and back must survive exactly):
- **tests/screenshot_selah.tcyr** (28 assertions; Rust's 3 tests):
  - an annotate with no annotations, and a redact that finds nothing, decode (chitra) back to the very pixels;
  - a redaction annotation fills exactly its integer-edged pixel bounds with opaque black, by selah's `pixel_bounds`
    rule and SL_COLOR_BLACK, as PNG and as BMP;
  - the format mapping;
  - the refusals: an unknown format, no vec, bytes that are no image;
  - a record's v4 id, a time between the clock readings around it, and its source, size and format.
- **tests/gpu_screenshot_selah.cyr** (19 on the Radeon):
  - each capture's bytes equal the encoding of the target's pixels in all three formats;
  - a region's bytes equal the encoding of its pixels, computed from the pattern's formula at the region's coordinates;
  - a region's Rect is the exact corners, built from the spec's f32 bit patterns;
  - the whole target as a region gives the full capture's bytes;
  - overflows, edges, empty regions and a wrong size are refused.

**Rust's tests:** all 10 of screenshot.rs's are ported (7 at part d, 3 here). Only M9's 15 remain pending.

**Mutation:** 9 of 12 port mutants fail a test. Three are equivalent:
- redact's targets can't change anything while selah's OCR stub locates nothing;
- the u32 overflow check is implied by the edge check;
- the encoder refuses an empty region anyway.

The clipboard isn't run: it would change the desktop's clipboard, and Rust has no test of it.

### 9.6 M8's close (2026-12-03)

**The gate** is clean:
- 53 test files with zero warnings, and every parity row;
- fmt and lint 0, audit 0 (22 bench files);
- 13 bundles, and every script.

**The device:** `sh scripts/gpu_test.sh` passes all sixteen GPU programs on the Radeon, 539 assertions:

| Program | Assertions |
|---|---|
| sprite | 76 |
| post | 71 |
| lit | 58 |
| shadow | 55 |
| mesh | 42 |
| environment | 38 |
| particles | 38 |
| texture | 37 |
| line | 28 |
| model | 20 |
| screenshot_selah | 19 |
| pbr | 18 |
| material | 12 |
| optics | 12 |
| ranga | 8 |
| screenshot | 7 |

**Three targets.** M8 changed the CPU core (`src/post_uniforms.cyr`, `src/particle_params.cyr`, the `post` golden module
and the `MAX_PARTICLES` row). So its seven CPU test files ran on x86_64 ELF, aarch64 (qemu) and x86_64 PE (wine):
tests/hdr.tcyr, postprocess.tcyr, ssao.tcyr, gpu_particles.tcyr, screenshot.tcyr, screenshot_selah.tcyr and parity.tcyr.
- Each file's whole output was compared: group headers, summaries, and the parity harness's 214 per-function lines with
  their ulp histograms. Every line is identical on the three targets.
- tests/screenshot.tcyr compares each encoding with its fixture byte for byte, so the vendored encoders give the same
  bytes on all three.

**The bench.** M8's one Rust bench, `screenshot/encode_png_256`, was its last missing twin. It is now
tests/screenshot.bcyr (Rust's input: byte i = (i·31) mod 251).
- **The runs:** `taskset -c 10 cyrius bench` twice, at a load average of 3.4–3.5 on 16 cores. The second run is
  recorded (`8838478+wip`).
- **The result:** 9.02 ms a 256 × 256 PNG, against Rust's 461.65 µs. Timed apart, half is selah's row filter (4.81 ms)
  and half is sankoch's deflate (4.32 ms, about 16 ns a byte).
- **Filed:** soorat's data point is appended to selah's L9 issue and, as L35, to selah's sankoch issue. The bench is
  measured, not gated (plan §0.1).
- **The extras:** the run also records `texture/cache_lookup_1000` (17.3 µs) and `mesh/set_model_1000` (327.5 µs),
  owed since M6. No bench moved more than 10% from the previous run.
- **All 35 Rust benches now have twins.**

**M8 is complete:**
- **Surface:** hdr, postprocess, ssao, gpu_particles and screenshot hold 87 items, counting their M1 layout types. 86 are
  ported. The one n/a is `HdrFramebuffer::view`: mabda's record carries its view (#79).
- **Rust tests:** all 35 ported (hdr.rs 6, postprocess.rs 6, ssao.rs 4, gpu_particles.rs 5, screenshot.rs 10,
  gpu_smoke.rs 4).
- **Overall:** 734 surface items and 415 Rust tests. 34 items and 15 tests remain, all M9's.

**Still waiting:** Rust's `sprite_grid` scene waits for a bound on sRGB conversion.

Next is M9.

## 10. M9: integration (done 2026-12-03)

M9 began on 2026-12-03. Its surface is 34 items in two modules: window's WindowConfig and Window surface glue (19, D5),
and drm's reduced subset (13, D8; its connector and render-node queries deferred until L10), with the lib.rs
re-exports `Window` and `WindowConfig`. Its Rust tests are 15: window.rs's 8, drm.rs's 6 portable ones, and
integration.rs's `window_config_integration`.

**The maintainer's decisions** (ADR 0003 #7, decided at M9):
- **sRGB stores: within 0.6 of the exact byte.** That is Direct3D 11.3's FLOAT → SRGB bound; WebGPU and Vulkan state
  none. It is the one new assumption, and it decides the presented frame: Rust's `examples/basic.rs` sprite grid (not the corpus `sprite_grid` scene, which also needs decode and blend bounds: pending, corrected at part d).
- **The window comes from mabda.** The end-to-end test and the ported example open their Wayland window with mabda's
  MB5 client, shipped as a support bundle. That request is L36, filed in mabda. Until it ships, the surface glue is
  checked against mabda's backend slots installed as fakes. No compositor runs in a tty, so a presenting test runs by
  hand from the Hyprland session, as mabda's `make test-surface-wayland-e2e` does.
- **drm only in a `[lib.drm]` profile** over agnodrm 1.8.1, after a binary-cost probe. Rust's fallbacks without the
  feature are not carried. The kernel's sysfs is the independent source to check against.

**Bites:** a, WindowConfig; b, drm; c, the surface glue; d, the end-to-end frame and the example (after L36).

### 10.1 Part a: WindowConfig (2026-12-03)

**The port** (ADR 0002 #84): `src/window_config.cyr` (core) holds SrWindowConfig, its defaults, `new`, `aspect_ratio`,
`present_mode` and `SrWindowConfig_eq`. Its serde_json form is in `src/json.cyr` (the `serde` profile).
- **`fullscreen`** is not carried (D5). The writer always writes it false; the reader requires a boolean there, as
  serde does, and drops it.
- **The title** is the caller's bytes, not copied. A read title is a new freelist copy.
- **`aspect_ratio`** is the exact width/height rounded once, as BloomUniforms' texel size is (#79).

**The oracle.**
- **The new `window` golden module** (55 rows, `validate.py`'s `window_reference`): the defaults, `new` with escapes,
  non-ASCII bytes and the u32 edges, 46 aspect ratios and both present modes.
- **25 `WindowConfig` documents in `json`** (`serde_window`: serde's derive over Python's RFC 8259 parser):
  - field order, unknown fields, the array form and missing fields;
  - u32 edges, floats, strings and `-1` where a u32 belongs;
  - booleans, `null` and numbers where a boolean belongs;
  - escapes, surrogate pairs and lone surrogates;
  - a byte that is no UTF-8.
- **Two of them wait on bayan (L23):** a raw control byte in the title and the integer `-0`, both of which serde_json
  refuses and bayan reads.
- **The writer** is checked byte for byte against serde_json's escaping rules in tests/window_config.tcyr: `"` and
  `\`, `\b \f \n \r \t`, `\u00xx` for the other control bytes, DEL and é as themselves, and U+FFFD for a byte that is
  no UTF-8.

**Rust 1.2.0 is wrong past 2^24.** Its `width as f32 / height as f32` rounds each side first, and on 6 rows a seeded
search finds it is an ulp off the correct quotient. Its own tests stay within their 0.01 tolerance.

**Rust's tests:** tests/window_config.tcyr holds window.rs's 8 and integration.rs's `window_config_integration` (30
assertions). `window_config_fullscreen_resizable` checks the resizable half; fullscreen is the application's.

**The ledgers:**
- **Surface:** 745 ported, 23 pending (window's Window 9, drm 13, lib.rs's `Window`).
- **Rust tests:** 424 ported, 6 pending (drm's).
- **Corpus:** 28,551 rows in 32 modules, 25 pending (18 bayan, 7 prakash).

### 10.2 Part b: drm (2026-12-03)

**The dependency.** Probe P36 (§1.31) measures agnodrm 1.8.1's core bundle:
- +1,464 B of static data, about 11 KB with DCE;
- one name shared with mabda, `DRM_IOCTL_VERSION`, with the same value and a clean compile;
- none shared with `src/` or the other dependencies.

It also found each query round leaking 376 B a card onto the bump heap, filed as **L37**. `[deps.agnodrm]` takes the
core bundle behind the new `drm` feature, and `[lib.drm]` is the core plus `src/drm.cyr`: the 14th bundle.

**The port** (ADR 0002 #85). `src/drm.cyr` holds:
- **Records:** SrDriverVersion and SrCardInfo, in the caller's allocator;
- **Functions:** `sr_list_cards(a, out)`, `sr_driver_version(card_path, a, out)` and `sr_supports_prime(card_path)`.

The connector and render-node queries stay with L10. agnodrm's core bundle doesn't compile for Windows: `O_CLOEXEC`,
`sys_getdents64` and `sys_fstat` are Linux's, and `--features drm` prepends the bundle to every compile. This is filed
as **L38**. Meanwhile `src/drm.cyr` includes it only on Linux and gives Rust's non-Linux answers elsewhere.

**The oracle: the kernel, by routes independent of agnodrm.** tests/drm.tcyr (16 assertions) checks:
- **the cards:** exactly `/sys/class/drm`'s `cardN` entries;
- **the drivers:** a card this process can open read-write has a driver, named as the last component of its
  `device/driver` link;
- **the versions:** major, minor and patchlevel equal what `DRM_IOCTL_VERSION` returns when the test issues it from the
  uapi header itself (0xC0406400; sysfs has no DRM version);
- **PRIME:** `supports_prime` equals the test's own `DRM_IOCTL_GET_CAP(DRM_CAP_PRIME)` (0xC010640C), false when it
  doesn't answer, and an amdgpu card that answers has it;
- **agreement:** `driver_version` reports what `list_cards` did.

On the dev box this reads `/dev/dri/card1`: amdgpu 3.64.0, "AMD GPU", date "0", PRIME.

**Three targets:**
- **x86_64:** 16 assertions.
- **aarch64 under qemu:** 16. qemu-user passes `DRM_IOCTL_VERSION` through but not `GET_CAP`, so PRIME reads false
  there on both routes. Hence the uapi comparison, not a driver rule alone.
- **PE under wine:** 16, built without the `drm` feature: no cards, the fallback path.

**Mutation:** 7 of 10 mutants fail the test. Three survive:
- two are equivalent: an Err from `drm_open` leaves no descriptor, so the next query fails anyway;
- one is unobservable: the i32 sign extension, since no kernel version is negative.

The uapi version check was added when "minor read as major" survived the sysfs checks.

**Rust's tests:** drm.rs's 6 portable tests are ported. Its 3 connector and render-node tests wait on L10. Every Rust
test is now ported or accounted for: 430 ported, none pending.

**The ledgers:**
- **Surface:** 758 ported, 10 pending (Window's surface glue and lib.rs's `Window`).
- **Upstream:** L37 and L38 filed.

### 10.3 Part c: the surface glue (2026-12-03)

**The port** (ADR 0002 #86). `src/surface.cyr`, in the five GPU profiles, is window.rs's `Window` on mabda 4.5.0's
Wayland surfaces (MB5), through its @public API:
- **Records:** SrWindow (gpu, surface, surface_config) and SrSurfaceConfig (format, width, height, present mode), one
  freelist allocation;
- **Functions:** `SrWindow_new_with_gpu(ctx, wl_display, wl_surface, width, height, cfg)`, `_resize`,
  `_current_texture`, `_format`, `_size` and `_drop`.

The application owns the window (D5): it passes its wl_display and wl_surface and the surface's size where Rust passes
a winit window. Rust's rules are kept: the first sRGB format the surface lists, else its first; a zero side configured
as 1; the present mode by vsync; a zero-size resize skipped; each failure Err(SurfaceConfig), and a missing frame
Err(SurfaceTexture) with mabda's reason (timeout, outdated, lost) on its error channel. mabda's configuration matches
Rust's in usage, view formats and frame latency (wgpu-native's default, 2).

**Where it differs from Rust:**
- **A refused resize keeps the surface's size.** Rust stores the new size before wgpu reports the refusal, so `size()`
  would report a size the surface doesn't have.
- **Sizes are checked before the surface is made:** a negative side (no u32) or one past mabda's 8192 is
  Err(SurfaceConfig) with no surface left behind.
- **Two mabda gaps, filed:**
  - **L39:** the surface lives on the context. A second window on a context is refused, where Rust shares a context
    across windows, and a surface whose capabilities or configuration is refused stays on the context.
  - **L40:** the alpha mode is wgpu's Auto, where Rust takes the first one listed. The two agree when the surface
    offers Opaque, which wgpu's Vulkan backend lists first. mabda has no accessor for the alpha modes, so soorat reads
    their count at the capabilities record's documented +128 to keep Rust's "no supported alpha modes". A format mabda
    has no id for (`RGB10A2Unorm`) is skipped, where Rust would take it first when no sRGB format is listed.

**The oracle: Rust's rules applied by hand, against fake backend slots.** No compositor runs in the tty session, and
mabda's Wayland client is L36's. tests/surface.tcyr (70 assertions) installs fakes in mabda's seven surface slots on a
context of its own, as mabda's tests/tcyr/target_tier.tcyr does. mabda's public calls and their own checks run as
they are. The fakes report the test's capabilities in the record's documented layout and record what they were asked.
It checks:
- **the handles:** the application's wl_display and wl_surface reach mabda unchanged, the surface made once;
- **the format:** Rust's rule on 9 surface format lists, among them the first sRGB where it isn't first, no sRGB, an
  unnamed format first, and none at all;
- **the size:** 0 × 0, 0 × 600 and 800 × 0 configure 1 × 1, 1 × 600 and 800 × 1; 8192 is accepted; 8193 and negatives
  are refused before mabda is asked;
- **the present mode:** AutoVsync or AutoNoVsync (mabda's 16 and 17) by vsync;
- **resize:** a zero side skipped with no mabda call; a refusal (the backend's, or mabda's for 8193 and a negative)
  keeping the size;
- **current_texture:** mabda's frame, and each of the three failures' reasons kept on the error channel;
- **drop:** the surface released once, the context kept and usable for a new window;
- **the failures:** no surface, a null wl_display, the capabilities refused after being written, no alpha mode, the
  configuration refused, and a backend without Wayland surfaces.

**Three targets:** 70 assertions each on x86_64, aarch64 under qemu, and PE under wine (built with `--features gpu`).

**Mutation:** 18 of 19 mutants fail the test. The survivor releases nothing when memory runs out after the
configuration, which the test can't reach. The first run let "the capabilities refusal ignored" survive, because the
failing fake left the record empty; the fake now writes the record first, as mabda's wgpu path does.

**Benchmarks:** none added. Rust has no window bench, and against fakes a bench would time the test's own slots.

**The ledgers:**
- **Surface:** 768 ported, none pending: every M9 item.
- **Upstream:** L39 and L40 filed in mabda.

### 10.4 mabda 4.5.1: the three requests shipped, the surface glue moved onto them (2026-12-03)

**The patch release.** At the maintainer's request mabda shipped L36, L39 and L40 as 4.5.1 (tag `4.5.1`, `90f4ad3`),
each additive, the launcher unchanged:
- **L39:** `gpu_surface_wayland_new` makes a surface record that owns its WGPUSurface, any number per context;
  `gpu_surface_capabilities_of` and `gpu_surface_configure_of` work on it, and `gpu_surface_release` frees it,
  configured or not.
- **L40:** `GPU_ALPHA_*`, the alpha-mode accessors and `configure_of`'s alpha mode; `MABDA_TEXFMT_RGB10A2`.
- **L36:** `dist/mabda-wlclient.cyr` (`[lib.wlclient]`), the e2e program's client with window records.

mabda's checks: 8,772 CPU assertions; `make test-gpu` 112 checks; 18 of 18 mutations of the new code fail a suite.
The maintainer ran `make test-surface-wayland-e2e` from Hyprland on the dev box: 20 of 20
(`mabda/build/logs/surface_wayland_e2e-20261203-214105.log`). It showed:
- two window surfaces beside the context's surface on one context;
- the surface's alpha modes, Opaque then Premultiplied;
- RGB10A2 listed and a frame in it read back exactly;
- one format still without an id, RGBA16Unorm.

**The dependency.** `[deps.mabda]` moves to 4.5.1. The bundle grows by 272 lines (13 KB of source). `cyrius deps`
kept 4.5.0's commit pin beside 4.5.1's ("fail-closed"); the stale line was removed, and `--locked` then resolves
exactly. The lock changes only in mabda's pin and `lib/mabda.cyr`'s hash.

**The port** (ADR 0002 #86). `SrWindow_new_with_gpu` makes the window's own surface, reads its capabilities and
configures it with Rust's choice. That choice now includes **the first alpha mode the surface lists**, stored in
`SrSurfaceConfig.alpha_mode` as Rust's `surface_config.alpha_mode`. The surface is released on every failure after it
is made. The early size check is gone: it only kept a refused size from stranding a surface on the context, and mabda
now refuses the size itself, as wgpu does in Rust. Any number of windows share a context, as Rust's documentation
describes. Still different from Rust:
- **a refused resize keeps the surface's size;**
- **a format mabda has no id for is skipped:** now only RGBA16Unorm, which Rust would take only when it is listed
  first with no sRGB format. The dev box's surface lists BGRA8 sRGB first.

**The test** (tests/surface.tcyr, 80 assertions) installs its fakes in the three window-surface slots and leaves the
context-surface slots empty, so a stray call to them fails. The fake lists Premultiplied before Opaque, so taking the
first listed mode is told apart from taking Opaque or Auto. It adds:
- two windows on one context;
- RGB10A2 taken when it is listed first with no sRGB format (L40's close condition);
- each failure after the surface is made releasing it exactly once.

**Mutation:** 18 of 19 mutants fail it. The survivor drops the "no supported alpha modes" check, and is equivalent:
an empty list's first mode reads as −1, which mabda's `configure_of` refuses before the backend is asked. The check
stays, as Rust's rule stated rather than relied on.

**The ledgers:** L36, L39 and L40 shipped; the upstream ledger has 10 stand-ins and 16 markers. Surface: 768 ported,
none pending.

### 10.5 Part d: the end-to-end frame and the example (2026-12-03)

**Decided at part d's start** (the maintainer; ADR 0003 #7's correction):
- **The scene is the example's grid.** ADR 0003's M9 text had called `basic.rs`'s grid the corpus's `sprite_grid`.
  They differ: the corpus scene has an sRGB atlas with grey and coloured texels, translucent tints and a rotated sprite,
  so it also needs bounds for sRGB decoding on sampling and for the blend arithmetic, which are not decided. It stays
  pending. The example's grid (opaque constant tints on a white texel) needs only the 0.6 store bound.
- **The client bundle comes from the pinned tag.** `scripts/gpu_test.sh` takes `dist/mabda-wlclient.cyr` with `git
  show` at `[deps.mabda]`'s tag, as it takes mabda's launcher, so `cyrius build --features gpu` never prepends it.

**The oracle**, `scripts/oracle/gen_grid.py` (stdlib only; in CI and the gate with `--check`), writes
`tests/grid_cases.cyr`. It derives from the definitions:
- **The colours** (class A): t_k = k/24 rounded once to f32; r = f32(1 − t), g = 0, b = t, a = 1. The clear is
  (0.392, 0.584, 0.929) rounded once to f32.
- **The bytes** each channel may hold: the white texel samples as exactly 1 (M6's rule), and a constant colour
  interpolates within 2^-20. A source alpha within 2^-20 of 1 moves a blend by at most 2^-20 more, so a channel reaches
  the store within 2^-19 of x. The store is within 0.6 of 255 × sRGB(v), computed in 80-digit decimal. Most channels
  allow one byte, a few two; the clear is (168, 201, 247). Alpha is 255.
- **Self-checks:** no bound within 10^-30 of an integer, and each exact byte inside its range.

**Offscreen** (`tests/gpu_grid.cyr`, 19 assertions on the Radeon): soorat's 25 colours and CORNFLOWER_BLUE equal the
script's bit for bit. The grid drawn at the example's 1280 × 720 into RGBA8 sRGB and BGRA8 sRGB targets has every one
of the 921,600 pixels within its bytes. Negative controls: the BGRA bytes read as RGBA, or a white clear, each fail it
(819,200 and 917,504 pixels off).

**The window** (`tests/gpu_window.cyr`; `sh scripts/gpu_test.sh window` from a Wayland session). It runs through
mabda's client bundle and `SrWindow`:
- the format and alpha mode, checked against the test's own reading of the surface's capabilities;
- the grid drawn into the window's frame with the example's calls (tests/grid_scene.cyr), read back and checked pixel
  by pixel, then presented: 60 frames, the first and last checked;
- a resize to half size and a checked frame there, and a zero-size resize skipped;
- a second window on the same context, its frame checked.

Without a compositor it prints SKIP and exits 0, which is what the gate sees in the tty.

**The example** (`examples/basic.cyr`, ADR 0002 #87) is a consumer program on the shipped bundle
(`dist/soorat-gpu.cyr`), built and run by `sh scripts/gpu_test.sh --example basic`. It opens its window with the
client bundle and runs its own loop until the window is closed; a new configure size is a resize. `doc_examples.py`
builds its examples with `cyrius build` and compares their output with Rust's, which a program needing the launcher and
a compositor can't do, so the example is fmt- and lint-checked in CI and run by hand.

**The device suite on mabda 4.5.1:** all 18 programs pass, 559 assertions (M8's 539, the grid's 19, the window's 1 in
a tty).

**From Hyprland** (the maintainer, 2026-12-03):
- **`sh scripts/gpu_test.sh window`: 27 passed, 0 failed** (`build/logs/gpu-window-20261204T071736Z.log`). Hyprland
  tiled the window at 1260 × 1400. The surface came up BGRA8 sRGB (id 14) with alpha mode Opaque, Rust's choices. The
  presented grid's frames 1 and 60 were read back with every pixel within its bytes, as was a frame at half size
  (630 × 700) and a second window's on the same context.
- **`sh scripts/gpu_test.sh --example basic`:** the grid on cornflower blue until the window was closed, then exit 0
  (`build/logs/example-basic-20261204T071802Z.log`).

### 10.6 M9's close (2026-12-03)

**The gate** is clean (`build/logs/gate-m9close-*.log`):
- 56 test files with zero warnings, and every parity row;
- fmt and lint 0 (examples/ included), audit 0, vet 0;
- 14 bundles, and every script, `gen_grid.py --check` among them.

**The device:** `sh scripts/gpu_test.sh` passes all eighteen GPU programs on the Radeon, 559 assertions: M8's sixteen,
grid 19, and window 1 in the tty, where it skips. From Hyprland the window test passed 27 of 27 and the example ran
until closed (§10.5).

**Three targets.** M9 changed the CPU core (`src/window_config.cyr`, `src/log.cyr`'s `_sr_info`, the `window` golden
module and the `json` rows), the `drm` profile and the GPU profiles' `src/surface.cyr`. Its four CPU test files ran on
x86_64 ELF, aarch64 (qemu) and x86_64 PE (wine): tests/window_config.tcyr (30), drm.tcyr (16; PE built without the
`drm` feature, so it takes the non-Linux path), surface.tcyr (80) and parity.tcyr (25,226 rows, 18 pending).
- Each file's output was compared: group headers, summaries, and the parity harness's 190 per-function lines. Every
  line is identical on the three targets, apart from a toolchain notice that `cyrius test` prints and the PE logs
  don't carry.

**The bench.** M9 has no Rust benches. All 35 Rust benches have twins (M8).

**M9 is complete:**
- **Surface:** window and drm hold 45 items. `window`: 24, of which 19 are ported and 5 are not carried (D5: `Window::new`,
  `winit_window`, `request_redraw`, `run`, `WindowConfig.fullscreen`). `drm`: 21, of which 13 are ported and 8 are
  deferred to L10 (connectors and render nodes).
- **Rust tests:** window.rs's 8, drm.rs's 6 (its 3 connector and render-node tests deferred to L10), and
  integration.rs's `window_config_integration`.
- **Overall:** 768 of 912 surface items ported, 119 n/a, 25 deferred; 430 of 502 Rust tests ported, 32 n/a, 40
  deferred. Nothing is pending.
- **Upstream:** mabda 4.5.1 shipped L36, L39 and L40 during M9. L37 and L38 (agnodrm) and L10 stay open.

**Still waiting:** the corpus `sprite_grid` scene, which needs bounds for sRGB decoding on sampling and for the blend
arithmetic (the maintainer's to decide). The example's grid, which the M9 decision covers, is checked (§10.5).

Next is M10, the 2.0.0 release.

## 11. M10: the 2.0.0 release (done 2026-12-04; the maintainer tags it)

**Decided at M10's start** (the maintainer, 2026-12-03):
- **The CHANGELOG:** `[2.0.0]` is a consumer-facing summary (Breaking, Added, Changed, Removed, Fixed, Verified, Known
  gaps). The milestone log moves verbatim to `docs/development/port-log.md`.
- **The corpus `sprite_grid`** ships pending, a known gap in the release notes.
- **Doc examples:** the CPU examples run (`doc_examples.py`, now in CI's toolchain job); GPU usage points at
  `examples/basic.cyr`.
- **The GPU programs' error helpers** are fixed.
- **ADR 0002 #7 and #8,** decided at M0 under D2 and found unbuilt at M10's start, are built before the release.

### 11.1 The fixes and the two API additions

- **Error helpers:** 16 `println(gpu_last_error_message())` calls in 13 GPU programs (`println` prints an i64 as a
  number) now print the string. The device suite passes unchanged, 18 programs, 559 assertions.
- **#8, `SrMeshDrawParams.load_depth`** (the record 64 bytes; ADR 0002 #8). 0 clears depth to 1, as Rust's draw always
  does; 1 keeps it. Seven test records grew to 64 bytes with the field set to 0. tests/gpu_mesh.cyr gains two class G
  scenes. With load_depth 1, an alpha-0 quad drawn first hides an opaque quad drawn behind it by a second draw. The
  control, Rust's clear, lets the second quad cover it. 51 assertions; both mutations (always clear, always keep) fail
  it.
- **#7, per-draw slots** (ADR 0002 #7). The mesh pipeline's camera uniform and the shadow pipeline's uniform each
  hold 64 slots, 256 bytes apart, bound with a dynamic offset; the shaders are unchanged, and slot 0 is what Rust's calls
  use.
  - New calls: `SrMeshPipeline_update_camera_at` and `_draw_into_pass_at`; `SrShadowPipeline_update_uniforms_at` and
    `_render_slots`.
  - Class G: tests/gpu_mesh.cyr draws one mesh twice in one pass at slots 1 and 2, each where its model puts it, then
    a plain draw unmoved (64 assertions). tests/gpu_shadow.cyr renders one quad twice with render_slots against
    Rust's render (65).
  - 4 of 4 mutations fail them.

### 11.2 Every test file on three targets

All 56 test files ran on x86_64 ELF, aarch64 (qemu) and x86_64 PE (wine): each passes, and each file's group headers,
summaries and parity lines (989 lines) are identical on the three. That run overlapped the #7 and #8 edits, so the files
that compile the mesh or shadow pipeline ran again at the end (§11.4).

### 11.3 The docs

- **Rewritten for 2.0.0:** the README, `docs/guides/getting-started.md`, `docs/architecture/overview.md` and
  SECURITY.md. The threat model gains a 2.0 note.
- **New:** `docs/guides/migration-2.0.md`, led by D5.
- **Doc examples:** `doc_examples.py` compiles and runs their four ```cyrius examples against the bundle. It ignores
  the toolchain's `lib/` shadowing notice, as the gate does, and moves into CI's toolchain job.
- **The CHANGELOG:** `[2.0.0]` is the summary; `docs/development/port-log.md` holds the log.
- **The version:** `VERSION` is 2.0.0, and all 14 bundles carry it.

### 11.4 The release checks (2026-12-04)

- **The bench.** `taskset -c 10 cyrius bench` ran twice at a load of 5–6 on 16 cores (another session was busy), and
  the second run is recorded (`a8891e2+wip`; `docs/benchmarks-rust-v-cyrius.md`, all 35 Rust benches beside their
  twins). Against M8's run, one bench moved more than 10%: `render_graph/build_forward_with_effects`, 1,941 → 2,181 ns.
  Three pinned reruns gave 2.06–2.08 µs. Neither the render graph nor its bench changed since M8's run, so the
  difference is the machine's load. The bench is measured, not gated (plan §0.1).
- **The gate** is clean: 56 test files with zero warnings and every parity row; fmt and lint 0 (examples/ included);
  audit 0, vet 0; 14 bundles at 2.0.0; every script, with `gen_grid.py`, and `doc_examples.py` running its 4 examples.
- **The device:** `sh scripts/gpu_test.sh` passes all eighteen GPU programs, 591 assertions: 559, plus mesh's 22 and
  shadow's 10 for #7 and #8.
- **Three targets, again:** the 11 test files that compile the mesh or shadow pipeline passed and gave identical output
  (76 lines) on x86_64, aarch64 and PE, after #7 and #8. With §11.2, every test file is identical on the three.

**M10 is complete, and 2.0.0 is ready to tag.** The surface is 768 of 912 ported, with 119 n/a and 25 deferred. The
Rust tests are 430 of 502 ported, with 32 n/a and 40 deferred. All 35 benches have twins. The corpus is 28,551 rows,
25 pending on their dependencies. The corpus `sprite_grid` scene is the known gap. Plan §13 says what follows 2.0.0:
`rust-old/` leaves on the maintainer's word.

