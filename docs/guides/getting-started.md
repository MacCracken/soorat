# Getting started with soorat

For using soorat in a program, start with the [README](../../README.md) (the bundles and a first program) and, coming
from the Rust crate, [the migration guide](migration-2.0.md). This page is for working on soorat itself.

## Build and test

```sh
cyrius deps --features optics,physics-debug,acoustics,thermo,fluids,em,gpu,ranga,screenshot,drm
cyrius build                       # the smoke program, src/main.cyr
scripts/test_all.sh --bounds       # every tests/*.tcyr, with bounds checks; a warning fails too (also --aarch64, --win)
cyrius fuzz --poison=ab            # tests/*.fcyr: damaged glTF, KTX2, JSON, images and text
cyrius distlib --all               # dist/soorat.cyr and every profile's bundle
sh scripts/gpu_test.sh             # the GPU programs (tests/gpu_*.cyr) on a device
sh scripts/gpu_test.sh --example basic   # the ported example, from a Wayland session
```

The tests use every feature, so `cyrius deps` names them all. `scripts/test_all.sh` is `cyrius test`, several files at a
time, with `CYRIUS_DCE=1`, which drops the code a test never calls; without it the tests that include several of the
optional libraries warn about their static data. The GPU programs need mabda's checkout beside this one
(`../mabda`, or `$MABDA`) with its static wgpu-native (mabda's `deps/fetch-wgpu.sh`).

## Layout

- `src/`: the library, one module per file; `cyrius.cyml`'s `[lib]` lists the core, and each `[lib.<profile>]` a
  profile. A module that needs an optional dependency includes it itself and lives outside `[lib]`.
- `shaders/`: the WGSL, embedded by `[embed]`: 1.2.0's, with the changes that ADR 0002 names, and soorat's own, from
  `model.wgsl` (2.1.2) to `clouds.wgsl` (2.6.0). The [overview](../architecture/overview.md) says which are which.
- `tests/`: `*.tcyr` (run by `cyrius test`), `*.bcyr` (benchmarks, `cyrius bench`), `*.fcyr` (fuzz harnesses,
  `cyrius fuzz`), `gpu_*.cyr` (device programs),
  `golden/` (the correctness corpus) and the generated class G ranges (`*_cases.cyr`).
- `scripts/`: `oracle/` (the corpus's reference, `validate.py`, and the class G derivations), the ledgers
  (`surface_parity.py`, `rust_test_ledger.py`, `bench_record.py`, `upstream_ledger.py`, `doc_examples.py`) and
  `gpu_test.sh`.
- `examples/`: Rust's examples, ported.
- `rust-old/`: the frozen Rust 1.2.0 crate, the functionality soorat follows. Never edited, and never run by the tests.

## Adding or changing something

1. Find the functionality in `rust-old/` (its behaviour and its tests), and the expected values in the mathematics or
   the specification, not in Rust's outputs ([ADR 0003](../adr/0003-correctness-is-the-oracle.md)).
2. Write it in `src/`, add it to the right `[lib]` list, and test it in `tests/`.
3. A difference from 1.2.0's API gets a row in [ADR 0002](../adr/0002-port-api-divergences.md).
4. Run the cleanliness check in `CLAUDE.md` (deps, build, distlib, test with bounds, fmt, lint, audit), and the GPU
   programs when GPU code changed.
5. Add a CHANGELOG entry. `VERSION` is the single version source (`scripts/version-bump.sh`).

See [`../adr/template.md`](../adr/template.md) when a non-trivial design choice deserves an ADR.
