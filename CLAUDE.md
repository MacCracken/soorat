# Soorat — Claude Code Instructions

## Project Identity

**Soorat** (Arabic/Urdu: image/form, Farsi: face) — GPU rendering engine — wgpu, sprites, meshes, shaders, PBR pipeline, window management

- **Type**: Library: Cyrius at the root; the Rust 1.2.0 source in `rust-old/`, the functionality reference
- **License**: GPL-3.0-only
- **Toolchains**: Cyrius 6.7.24 (`cyrius.cyml`). No Rust toolchain: nothing builds or runs Rust
- **Version**: SemVer (`VERSION`); 2.0.0 was the Cyrius port's first release, and Rust 1.2.0 is frozen in `rust-old/`

## Consumers

kiran (game rendering), salai (editor viewport), joshua (visualization)

**Note**: Integrates prakash for physically-based optics math.

## Cyrius Port

soorat 2.0.0 (2026-12-04) is the port of the Rust crate to Cyrius. Its plan: `docs/development/soorat-port-plan.md`.
Measurements: `docs/development/port-parity.md`. Decisions: `docs/adr/0001`, `docs/adr/0002`, `docs/adr/0003`. Volatile
status: `docs/development/state.md`. The port's working notes: `docs/development/handoff.md`.

**Layout.**
- The **repository root is the Cyrius project**: `cyrius.cyml`, `src/`, `tests/`, and `shaders/` (Rust's WGSL,
  each embedded by `[embed]`; M6: verbatim but for the colour grading in `postprocess.wgsl`, the GGX term of the two PBR
  shaders and what `pbr.wgsl` takes shadows from, ADR 0002 #91, #92, #94, #99, #100; and `model.wgsl`, `hair.wgsl`,
  `prefilter.wgsl` and `clear_depth.wgsl`, soorat's own, #90, #95, #97, #99, and 2.6.0's `sky`, `taa`, `motion`,
  `hair_motion`, `gtao`, `decal`, `ground` and `clouds`, #104–#109. What several shaders share is one text in
  each: `gen_layout.py --check` compares it. Since 2.6.0 a shader can go behind another in one module instead,
  `_sr_module_of_two`).
- **`rust-old/` is the frozen Rust 1.2.0 source: the functionality reference, not the oracle** (ADR 0003).
  - It says *what* to port: the surface, the behaviour, the tests. **Never edit it**, and **never delete it until the
    port is finished.**
  - **Rust may be wrong.** Its outputs are never the expected value. Where it disagrees with the correct result, the
    port does the correct thing and the disagreement is recorded (an ADR 0002 row). Never release Rust 1.2.x to fix it.
  - **No Rust in the test path**: no `cargo` in the gate or CI, no Rust in `scripts/`.

**The oracle is correctness** (ADR 0003): every expected value is derived from the mathematics or the governing
specification, independently of Rust. Arithmetic is evaluated exactly (or at high precision for roots and
transcendentals) and rounded once to the output type; non-numeric behaviour follows its spec (glTF 2.0, JSON, WGSL
layout rules) through an independent model.

**Cyrius cleanliness check** (every work-loop step that says "cleanliness check"):
- `cyrius deps --locked --features optics,physics-debug,acoustics,thermo,fluids,em,gpu,ranga,screenshot,drm` (the tests use every feature),
  `cyrius build`, `cyrius distlib --check` (every bundle);
- `CYRIUS_DCE=1 cyrius test --bounds` (`scripts/test_all.sh --bounds` is that, several files at a time), with **zero
  warnings**: the f32 and f64 type diagnostics appear only there.
  `CYRIUS_DCE=1` drops what a test never calls. Without it the tests that include several of the optional libraries pass
  the 128 KiB static-data advisory, which is a warning (`[build] dce` in the manifest covers `cyrius build` only);
- `cyrius fmt --check`, `cyrius lint`;
- `cyrius audit`, run directly and not through a pipe, so its exit status counts;
- `cyrius fuzz --poison=ab` when a reader of files changed (glTF, KTX2, JSON, images, text: `tests/*.fcyr`);
- the other platforms when arithmetic or a reader changed: `scripts/test_all.sh --aarch64` and `--win`. CI runs all
  three on every push.
- on the dev box, from M6: `sh scripts/gpu_test.sh`, the GPU programs (`tests/gpu_*.cyr`) on the device; it logs first.

**Rules learned from the M0 probes** (port-parity §1):
- **f32 arithmetic goes through helpers with `: f32` parameters.** An operator takes its type from its left
  operand. So does f64's: `_sr_abs64(a) * b` multiplies bit patterns, because `_sr_abs64` returns an i64. Give such a
  result a variable (`var aa: f64 = _sr_abs64(a);`) before calculating with it. `scripts/float_operands.py .` finds the
  others (a gate since 2.3.0, after two of them had been in the library).
- **Break a new shader on purpose** and see its test fail before trusting it: a comparison that is always true looks
  like a pass.
- soorat's f32 results are returned as their bits in an i64. The language has `fn f(): f32` since 6.7.23; changing the
  public functions' signatures is for a major version (ledger L8).
- Write f32 literals as their bits from rustc.
- Rust's `round` is half away from zero; ganita's is ties to even.
- Cyrius has no `&s.field`: write `&s + offsetof(S, field)`. soorat's array fields are generated indexed fields
  (`matrices_0` …), from before the language had arrays in structs (6.7.22).
- **Names:** `Sr` types, `sr_` functions, `SR_`/`SR_ERR_*` constants. **Never `soorat_`**, because goonj
  defines those.
- **Memory:** per-frame data goes in a frame arena. The global `alloc` never frees. A block the library keeps for itself
  comes from the freelist, never from `alloc`: a caller may have put `alloc` in a scope (`alloc_push`) and take the block
  back while the library still points at it (tests/alloc_scope.tcyr).
- Generate vertices straight into the upload buffer.
- **Class-E transcendentals are correctly rounded:** ganita's `ganita_f64_*_cr` and `ganita_f32_cos_cr`. Its plain
  `ganita_f64_*` are up to 2 ulp off, which shows wherever a formula cancels.
  The exact tiers also use ganita's internal steps (`_gcr_two_sum`, `_gcr_two_prod`, its triple-double kernels), which
  are not its public API: a ganita that renames them stops the build, so check them at a toolchain move.
- **GPU access goes through mabda only.** No wgpu-native FFI in soorat, and only mabda's `@public` API (`gpu_*`, taking
  the GpuContext), never its `@internal` wgpu layer (`wgpu_*`), so the GPU half runs on every mabda backend (M6).
- **Optional dependencies are profiles** (M1): the code is a file outside `[lib]`, bundled by `[lib.<feature>]`
  (`optics`: prakash; `serde` and `gltf`: bayan; `physics-debug`: impetus; `acoustics`: goonj and hisab; `thermo`:
  ushma, hisab and bayan; `fluids`: pravash, bayan and thread; `em`: bijli; `gpu`: mabda and chitra, ADR 0002 #63; `ranga`: ranga,
  over `gpu`, ADR 0002 #66; `gpu-optics` and `gpu-gltf`: `gpu` plus the `optics` or `gltf` modules and a bridge file, for
  the functions that need two features, `create_brdf_lut_texture` and `load_model`, ADR 0002 #75; `screenshot`: `gpu`
  plus ranga and selah's core bundle, `dist/selah-core.cyr`, ADR 0002 #83; `drm`: the core plus agnodrm's core bundle,
  ADR 0002 #85). Their versions are in `cyrius.cyml`. All but `fluids` compile together (tests/bridges.tcyr); `fluids`
  with `acoustics` warns of a duplicate `logging_init` (ledger L20).
  Each of `acoustics`, `thermo`, `fluids` and `em` has its own replay harness. Measure a new stdlib leaf's binary cost before
  making it a production dependency.
- **A top-level bare `var g[N]` is N i64 slots** (N × 8 bytes); a local one is N bytes. Write `var g: u8[N]` for an
  N-byte static buffer. Static data counts against the compiler's 128 KiB advisory, which is a gate warning.

## Development Process

### P(-1): Scaffold Hardening (before any new features)

0. Read roadmap, CHANGELOG, and open issues — know what was intended before auditing what was built
1. Test + benchmark sweep of existing code
2. Cleanliness check: see *Cyrius Port* above
3. Get baseline benchmarks: see *Benchmarks* below
4. Internal deep review — gaps, optimizations, security, logging/errors, docs
5. External research — domain completeness, missing capabilities, best practices, world-class accuracy
6. Cleanliness check — must be clean after review
7. Additional tests/benchmarks from findings
8. Post-review benchmarks — prove the wins
9. Repeat if heavy

### Work Loop / Working Loop (continuous)

1. Work phase — new features, roadmap items, bug fixes
2. Cleanliness check: see *Cyrius Port* above
3. Test + benchmark additions for new code
4. Run benchmarks: see *Benchmarks* below
5. Internal review — performance, memory, security, throughput, correctness
6. Cleanliness check — must be clean after audit
7. Deeper tests/benchmarks from audit observations
8. Run benchmarks again — prove the wins
9. If audit heavy → return to step 5
10. Documentation — update CHANGELOG, roadmap, docs
11. Version check — `VERSION` is the single source (`sh scripts/version-bump.sh X.Y.Z`; `cyrius.cyml` reads it); the
    CHANGELOG's heading and the README's install tag match it, and `cyrius distlib --check` passes
12. Return to step 1

### Benchmarks

- Run `taskset -c 10 cyrius bench` twice, logging each run to `build/logs/` first; the second run is the one recorded.
- After changing a bench, run them once as CI does, `CYRIUS_DCE=1 sh scripts/zero_warnings.sh cyrius bench`: a compiler
  warning in one fails CI, and neither `cyrius bench` nor `cyrius audit` fails for it.
- Record it: `python3 -I -B scripts/bench_record.py . --append LOG --commit <sha>+wip` adds it to `bench-history.csv`.
- Regenerate the record with `python3 -I -B scripts/bench_record.py .`; `--check` is the gate.
- A Cyrius-only bench needs an `EXTRA` entry in `scripts/bench_record.py`.
- Compare against the previous recorded run, and put the numbers in the CHANGELOG.
- The Rust column is frozen: `rust-old/bench-history.csv`, 1.2.0's run. Nothing re-measures Rust.

### Task Sizing

- **Low/Medium effort**: Batch freely — multiple items per work loop cycle
- **Large effort**: Small bites only — break into sub-tasks, verify each before moving to the next. Never batch large items together
- **If unsure**: Treat it as large. Smaller bites are always safer than overcommitting

### Refactoring

- Refactor when the code tells you to — duplication, unclear boundaries, performance bottlenecks
- Never refactor speculatively. Wait for the third instance before extracting an abstraction
- Refactoring is part of the work loop, not a separate phase. If a review (step 5) reveals structural issues, refactor before moving to step 6
- Every refactor must pass the same cleanliness + benchmark gates as new code

### Key Principles

- **Never skip benchmarks.** Numbers don't lie. The CSV history is the proof.
- **Tests + benchmarks are the way.** Minimum 80%+ coverage target.
- **Own the stack.** If an AGNOS crate wraps an external lib, depend on the AGNOS crate.
- **No magic.** Every operation is measurable, auditable, traceable.
- **`#[non_exhaustive]`** on all public enums.
- **`#[must_use]`** on all pure functions.
- **`#[inline]`** on hot-path functions.
- **`write!` over `format!`** — avoid temporary allocations.
- **Cow over clone** — borrow when you can, allocate only when you must.
- **Vec arena over HashMap** — when indices are known, direct access beats hashing.
- **Feature-gate optional deps** — consumers pull only what they need.
- **tracing on all operations** — structured logging for audit trail.

## DO NOT
- **Do not commit or push** — the user handles all git operations (commit, push, tag)

- **NEVER use `gh` CLI** — use `curl` to GitHub API only
- Do not add unnecessary dependencies — keep it lean
- Do not `unwrap()` or `panic!()` in library code
- Do not skip benchmarks before claiming performance improvements
- Do not commit `target/` or `Cargo.lock` (library crates only)

## Documentation Structure

```
Root files (required):
  README.md          — quick start, features, dependency stack, consumers, license
  CHANGELOG.md       — per-version changes (Added/Changed/Fixed/Removed)
  CLAUDE.md          — this file (development process, principles, DO NOTs)
  CONTRIBUTING.md    — fork, branch, make check, PR workflow
  SECURITY.md        — supported versions, scope, reporting
  CODE_OF_CONDUCT.md — Contributor Covenant
  LICENSE            — GPL-3.0-only

docs/ (required):
  architecture/
    overview.md      — module map, data flow, consumers, dependency stack
    math.md          — (if applicable) mathematical reference for algorithms/formulas
  development/
    roadmap.md       — completed items, backlog, future features (demand-gated), v1.0 criteria

docs/ (when earned — not scaffolded empty):
  adr/
    NNN-title.md     — architectural decision records (when non-obvious choices are made)
  development/
    threat-model.md  — attack surface, mitigations (when security-relevant)
    dependency-watch.md — deps to monitor for updates/CVEs
  guides/
    usage.md         — patterns, philosophy, code examples
    testing.md       — test count, coverage, testing patterns

ADR format:
  # NNN — Title
  ## Status: Accepted/Superseded
  ## Context: Why this decision was needed
  ## Decision: What we chose
  ## Consequences: Trade-offs, what changes
```

## CHANGELOG Format

Follow [Keep a Changelog](https://keepachangelog.com/):

```markdown
# Changelog

## [Unreleased]
### Added — new features
### Changed — changes to existing features
### Fixed — bug fixes
### Removed — removed features
### Security — vulnerability fixes
### Performance — benchmark-proven improvements (include numbers)

## [X.Y.Z] - YYYY-MM-DD
### Added
- **module_name** — what was added and why
### Changed
- item: old behavior → new behavior
### Fixed
- issue description (root cause → fix)
### Performance
- benchmark_name: before → after (−XX%)
```

Rules:
- Every PR/commit that changes behavior gets a CHANGELOG entry
- Performance claims MUST include benchmark numbers
- Breaking changes get a **Breaking** section with migration guide
- Group by module when multiple changes in one release
- Link to ADR if a change was driven by an architectural decision
