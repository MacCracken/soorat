# 0003 — Correctness is the oracle; Rust 1.2.0 is the functionality reference

**Status**: Accepted (the maintainer's decision). Supersedes ADR 0001's oracle clause and D4's "keep Rust's f32
sequence".
**Date**: 2026-11-18

## Context

ADR 0001 made the frozen Rust 1.2.0 the oracle. A cargo crate (`scripts/oracle/`) drove `rust-old/` and recorded
its outputs as the golden corpus, and the port had to reproduce them. Where the correct value differed from Rust's,
the correct value entered as an exception: a class-E, class-C or class-R side table. A second crate
(`scripts/render_ref/`) recorded Rust's renders as M6's pixel reference, and a third (`scripts/probes/rust/`) held
the M0 probes. By M5's close, that meant:
- **The tests depended on Rust.** There were 12,936 lines of Rust in `scripts/`, a `cargo run` step in the gate, and
  six CI jobs building `rust-old/`, all in a project whose purpose is to leave Rust.
- **Rust's bits were the default truth.** Of the corpus's 26,975 rows, 22,753 expected Rust's recorded outputs, and
  4,222 were the "accepted" exceptions. Yet probe P2 had measured Rust's f32 matrix math as correctly rounded on only
  37–78 % of its outputs, and glibc's f32 transcendentals misround 1 call in 75. So "all rows pass" meant that the
  port reproduces Rust, not that it is correct.
- **Rust's defects were to be fixed in Rust:** "a wrong oracle value is fixed as a Rust 1.2.x release."

The maintainer's decision: Rust is for functionality, and accuracy and correctness are the oracle. No oracle script
may contain Rust. `rust-old/` stays until the port is finished.

## Decision

1. **`rust-old/` is the functionality reference.** It says what to port: the public surface, each function's
   behaviour, the tests and the benches. It is read, never edited, never built in the test path, and **never deleted
   until the port is finished**.
2. **The oracle is correctness.**
   - A numeric output's expected value is the function's mathematics evaluated exactly and **rounded once** to the
     output type. Rational operations are exact (`fractions`); roots and transcendentals use high precision
     (`decimal`, ≥ 60 digits).
   - Where Rust's formula *is* the definition, the exact value of that formula is the expectation.
   - **Constants** (clarified 2026-11-18, Part 0c):
     - a constant that a standard, mathematics or a published fit defines takes its exact value: Rec. 709's
       0.2126, 0.7152 and 0.0722, π, the sRGB curve's constants, Tanner Helland's coefficients. Its f32 rounding is
       precision Rust lost;
     - a threshold the code chose is part of the function's definition, in its declared type: the 1e-10 zero
       guard, the 0.99 switch, `f32::EPSILON`.
     - The two readings give the same value on every `math` row. On luminance they differ by 1 ulp on 14 of
       205 rows.
   - **Through a dependency** (clarified 2026-11-19, Part 0c): a function that passes another library's typed
     result through soorat's own step is correct when that step is applied to the library's correct result, the
     exact value rounded once to the library's type. `Color::from_temperature` is `from_prakash` of prakash's f64
     `Rgb`, so its expected f32 is each exact channel rounded to f64 and then narrowed.
     - Rounding once to f32 instead gives the same value on every recorded row. The two differ only within half an
       f64 ulp of an f32 midpoint.
     - Where the library is wrong, those rows wait on it under their own names (an upstream request, ledger §10), as
       json's bayan rows do.
   - A non-numeric output (render-graph order, glTF and JSON readers, struct layout) follows its governing
     specification (glTF 2.0, RFC 8259, WGSL's layout rules), checked by an independent model.
3. **Rust may be wrong.** Rust's outputs are never the expected value.
   - Where Rust's recorded output disagrees with the reference, the reference is checked first.
   - A confirmed disagreement is a **Rust defect**, recorded as an ADR 0002 row, and the port does the correct thing.
   - Rust 1.2.x is never released to change the tests.
4. **No Rust in the test path.** Deleted: `scripts/oracle/{Cargo.toml,Cargo.lock,src/}`,
   `scripts/render_ref/{Cargo.toml,Cargo.lock,src/}` and `scripts/probes/rust/`, all in git history at `3fee87b`.
   The `cargo` step is out of the gate, and the `oracle-*` jobs are out of CI.
5. **The corpus is re-derived, module by module.** Its inputs stay valid. Its outputs are rewritten from the
   reference, and the side tables (`.e.tsv`, `.cr.tsv`, `.r.tsv`) fold into the rows. Each module lists the rows
   where Rust's recorded value was wrong.
6. **The comparison rule.** The port's output is compared with the correctly rounded value, **bit for bit by
   default**. A function whose method cannot reach that gets a measured ulp bound, recorded in plan §5 before it is
   accepted.
7. **Class G (pixels) gets its own correctness reference at M6.** Rust's renders under `tests/golden/render/` are
   data, not an oracle.
   - **Decided at M6** (the maintainer, 2026-12-03): analytic and sampled.
     - **Analytic scenes:** scenes whose every pixel follows exactly from the definitions (flat fills, pixel-aligned
       coverage under the rasterization rules, blends of 8-bit values) are compared bit for bit. They pin
       rasterization, depth and blending.
     - **Lit scenes:** checked at sample pixels against the shading formula evaluated exactly at that pixel, with a
       tolerance derived from WGSL's floating-point accuracy rules for the operations the shader performs. The
       tolerance is a derivation recorded with the test, never a measurement and never Rust's distance.
     - **What governs each stage** (M6 b3c, from the specifications' sources, 2026-12-03):
       - WGSL's accuracy table governs the shader's arithmetic. "Correctly rounded" there means either neighbouring
         f32, since WGSL sets no rounding mode. An implementation may reassociate and may fuse operations; inputs and
         outputs may flush to zero.
       - Vulkan's conversion rules govern the formats: a unorm texel c reads as c/(2^b − 1); a value stored to a float
         format is rounded to either neighbour; blending runs at no less than the destination's precision; and
         fixed-function arithmetic keeps 1·x = x, x·0 = 0 and x + 0 = x.
       - **Nothing bounds the interpolation of vertex outputs.** WebGPU defines it as a barycentric combination with
         no error stated (its privacy section calls interpolation precision machine-specific), and Vulkan is silent.
     - **Decided** (the maintainer, 2026-12-03): design the lit scenes around interpolation. Every vertex output is
       constant across its triangle, or reaches the shading only through `normalize` or through a path a far camera
       scales by 2^-40, and the shadow is forced lit (w = 0). One assumption is stated with the tests: an interpolated
       value lies within 2^-20 of the exact one (relative to the vertices' largest magnitude). Everything else is
       derived. Not chosen: assuming a bound on freely varying attributes, which would allow spheres and point lights
       on a larger unstated basis; and dropping the lit scenes.
     - **Extended at M7** (the maintainer, 2026-12-03): the same single assumption covers shadow lookups and depth.
       - **Shadowed scenes:** an occluder over a receiver, checked only at pixels at least 2 shadow texels from any
         shadow edge, with depths separated far beyond the depth bias, so lit or shadowed is decided. Shadowed pixels
         are exactly 0 under a black IBL; lit pixels lie in the ranges `gen_lit.py` derives.
       - **IBL scenes:** uniform HDR cubes and LUT, metallic 1 and roughness 1, so the colour can't depend on a varying
         normal; every interior pixel lies in one derived range.
       - Not chosen: uploads and inequalities only, and a free sphere under a wider bound.
       - **Applied** (M7 part c, 2026-12-03): texture filtering is read as interpolation under the same assumption, a
         filtered sample of equal texels lying within 2^-20 of their value. The shadow lookups' PCF filters comparison
         results, and the IBL cubes filter texels; a filtered sum of exact zeros stays an exact 0 (x·0 = 0, x + 0 = x).
         The IBL sphere has a second case with metallic 0: with roughness 1 the colour is still independent of the
         normal (k_s = f0 exactly), and the irradiance map, whose term metallic 1 zeroes, then shows.
     - **Decided at M8** (the maintainer, 2026-12-03):
       - **The post chain** (bloom's threshold and blur, the composite, exposure, Reinhard and ACES): inputs uniform
         within regions, and only pixels whose every sample (the blur's ±4 texels plus the filter's neighbour) lies in
         one region are checked, against ranges `gen_lit.py` derives. No new assumption; the blur's weights are seen
         only through their sum. Not chosen: a texel-centre sampling assumption for pixels next to an edge; uploads and
         inequalities only.
       - **SSAO** (no choice): its sample directions hash `sin` past ±π, where WGSL bounds nothing, so the decidable
         scene is a flat unoccluded plane, whose every sample lies in front of the surface: the output is exactly 1.
       - **Screenshots:** PNG and BMP are decoded back by an independent stdlib decoder (`scripts/oracle`) and must give
         the pixels exactly; BMP's layout is fixed by the format. JPEG has no single correct output: by the dependency
         rule (#2), its bytes must equal the vendored selah encoder's for the same pixels, form a valid JPEG and decode
         to the right size. Not chosen: a decode-error bound from the quantization tables.
     - **Applied to the model pipeline** (2.1.2, 2026-12-30; `scripts/oracle/gen_model.py`): the same single assumption.
       WGSL gives `dpdx` and `dpdy` no accuracy, but defines them as differences between neighbouring fragments, so a
       derivative is read as the difference of two interpolated values, each within 2^-20: within 2^-19 of the
       vertices' largest magnitude. Under alpha 1 exactly the blend is 1·x = x, so a colour at the shader's limit of 65,504
       is stored as that. The sRGB pictures' colours are 0 or 255 only, as decoding others is undecided (M9).
     - **Decided at M9** (the maintainer, 2026-12-03):
       - **sRGB stores:** WebGPU and Vulkan give no numeric bound for the linear → sRGB encode on store. One more
         assumption is stated with the tests: each stored byte lies within 0.6 of 255 × sRGB(x), computed exactly. That
         is the bound Direct3D 11.3 publishes for FLOAT → SRGB, measured on the integer side. It decides the presented
         frame: the ported example's sprite grid (Rust's `examples/basic.rs`). Its colours reach the store unchanged: a
         constant per sprite (the interpolation assumption) times a white texel (x·1 = x), opaque. Not chosen: either
         neighbour (within 1, the unorm rule); avoiding sRGB with a linear surface format.
       - **Corrected at M9 part d** (the maintainer, 2026-12-03): the text above first called the example's grid "the
         `sprite_grid` scene waiting since M6". They differ. The corpus's `sprite_grid` (`scenes.json`) has an sRGB atlas
         with grey and coloured texels, translucent tints and a rotated sprite, so it also needs bounds for sRGB decoding
         on sampling and for the blend arithmetic, which were not decided then (they are since 2.2.0, below). Part d
         checks the example's grid (`scripts/oracle/gen_grid.py`), offscreen and presented.
       - **The window:** the end-to-end test and the example open their Wayland window with mabda's client, shipped
         by mabda as a test and example support bundle (L36). Until it ships, the surface glue is checked against
         mabda's backend slots installed as fakes, as mabda's own tests do. Not chosen: the shared window library (L15);
         a test-only client in soorat; no window at all.
     - **Decided for 2.2.0** (the maintainer, 2026-12-30): **the corpus's `sprite_grid`**, by the bounds that Direct3D
       11.3's functional specification publishes, as at M9 for sRGB stores. SRGB → FLOAT is within 0.5 ULP on the sRGB
       side, its ends exact (3.2.3.7); a store within 0.6 (3.2.3.8, 3.2.3.6 for a unorm). For blending it gives no number
       but a rule (17.5): on a fixed-point target the operations are "at equal or more" precision than the format. Read
       as: each value that enters may be one of the format's own, so the source colour, its alpha and the destination
       each carry their conversion's bound, and the result leaves by the store's. `scripts/oracle/gen_sprites.py`
       derives every pixel's bytes so (most within 1 to 5 of 256; 485 pixels lie beside an edge that a device may put on
       either side); tests/gpu_grid.cyr checks all 16,384. Not chosen: exact blending, which no text promises.
     - **Applied to hair, cascades and filtered skies** (2.3.0, 2026-12-30): the same single assumption, 2^-20 for an
       interpolated value, and no new one. Where hair is follows from plane geometry, and pixels within a 20th of one of
       an edge aren't checked; which rows of a thin hair are kept is whole-number arithmetic, worked out a second time;
       its light lies in ranges that `scripts/oracle/gen_hair.py` derives from the angles; a filtered sky is compared with
       integrals in closed form (`gen_prefilter.py`). **Each of these tests was tried on shaders broken on purpose**
       (35 changes): two had been passing whatever they measured. An independent review then found four faults in thin
       hair that no test could see; each has one now.
     - **Skinning** (the maintainer, 2026-12-03): Rust 1.2.0 has no skinned pipeline, only `pbr_skinned.wgsl` and a test
       that compiles it. The port carries the shader and the compile test; the plan's skinned scene has no
       functionality behind it and is dropped. Not chosen: a new skinned pipeline.
     - The uploads (vertex, index and uniform bytes) are CPU math and take the Part 0 reference, class A.
     - `scenes.json` and `scripts/render_ref/derive_camera.py` stay as the scene definitions.
   - Not chosen: analytic scenes alone (lit shading left to the CPU side), and a CPU reference rasteriser for every
     scene (the most coverage, the largest build).

## Consequences

- **Positive**
  - No Rust toolchain anywhere in the test path.
  - An expected value is right, not merely what Rust did.
  - Rust's defects are found and documented instead of reproduced.
- **Negative**
  - The 29 modules must be re-derived before the corpus can be trusted, and that comes before M6.
  - Port code that reproduces Rust's f32 sequence (D4 rule a: colours, quantized outputs) changes wherever the
    correct value differs.
  - A new row has no second real implementation behind it, so the reference itself must be reviewed against the
    mathematics and the specifications.
  - M6 loses its ready-made pixel corpus.
- **Neutral**
  - `rust_test_ledger.py`, `surface_parity.py` and `bench_record.py` keep reading `rust-old/`'s source and its
    recorded bench numbers. That is the functionality reference, and they run no Rust.
  - `validate.py`'s check of the constants against `rust-old/src` stays, because constants are functionality.

## Alternatives considered

- **Keep the Rust generator until the port closes** (ADR 0001 as written). Rejected by the maintainer: it makes the
  tests depend on the language being left.
- **Freeze the Rust-recorded corpus as the truth and only drop the generator.** Rejected: Rust may be wrong, and the
  frozen rows would keep its errors as the expectation.
- **Delete `rust-old/` now.** Rejected by the maintainer: it is the functionality reference until the port is
  finished.
