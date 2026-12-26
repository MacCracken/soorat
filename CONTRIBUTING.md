# Contributing to Soorat

Thank you for your interest in contributing to Soorat.

## Development Workflow

1. Fork and clone the repository
2. Create a feature branch from `main`
3. Make your changes
4. Run the cleanliness check (CLAUDE.md lists it whole: `cyrius deps`, `cyrius build`, `cyrius distlib --check`,
   `CYRIUS_DCE=1 cyrius test --bounds`, `cyrius fmt --check`, `cyrius lint`, `cyrius audit`)
5. Open a pull request

`rust-old/` is the frozen Rust 1.2.0 crate, the functionality reference. It is never edited, and no check builds or runs
it (ADR 0003).

## Prerequisites

- The cyrius toolchain that `cyrius.cyml` pins
- Python 3 for the scripts in `scripts/` (the standard library only)
- To run the GPU programs (`sh scripts/gpu_test.sh`): a Vulkan device, `gcc`, `objcopy`, and mabda's checkout beside this
  one with its static wgpu-native. Without an adapter a program prints a notice and is skipped

## Adding a Module

1. Create `src/<module>.cyr` with a header comment that says what it does
2. Add it to `[lib]` and every profile over the core in `cyrius.cyml`, and to `tests/lib.cyr`. Code that needs an optional
   dependency goes in a file of its own, in that dependency's `[lib.<feature>]` profile only
3. Add tests in `tests/<module>.tcyr`, and a GPU program in `tests/gpu_<name>.cyr` if it draws
4. Add a new WGSL file to `[embed]`; wgpu-native validates it when the GPU programs make its pipeline
5. Run `cyrius distlib --all`, and update the README and `docs/architecture/overview.md`

## Code Style

- `cyrius fmt --check` and `cyrius lint` — zero warnings
- Errors are `SR_ERR_*` codes, returned or in a `Result`; a wrong input is refused or sanitized, never a crash
- `#must_use` on pure functions; names `Sr`, `sr_` and `SR_`
- Meshes wind counter-clockwise around their normals (front faces under back-face culling); the tests check it
- Treat model files, images and simulation data as untrusted input (see `docs/development/threat-model.md`)

## Testing

- An expected value comes from the mathematics or the specification, never from Rust's output (ADR 0003)
- `tests/*.tcyr` run under `cyrius test`; `tests/golden/` is the correctness corpus, written only by
  `scripts/oracle/validate.py`; `tests/*.bcyr` are the benchmarks
- A behaviour that differs from Rust 1.2.0 gets a row in ADR 0002

## Commits

- Use conventional-style messages
- One logical change per commit
- Behavior changes get a CHANGELOG entry; performance claims need benchmark numbers

## License

By contributing, you agree that your contributions will be licensed under GPL-3.0-only.
