# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.0.0] - 2026-12-04

soorat is ported to Cyrius. 2.0.0 renders what 1.2.0 rendered, with the same WGSL shaders, as a Cyrius library on
mabda's GPU layer; the Rust crate is frozen at 1.2.0 in `rust-old/`. Coming from 1.2: **[the migration
guide](docs/guides/migration-2.0.md)**. The development log, milestone by milestone, is
[docs/development/port-log.md](docs/development/port-log.md); every API difference from 1.2.0 is a row of
[ADR 0002](docs/adr/0002-port-api-divergences.md).

### Breaking
- **The language.** A Cyrius library: `SrType` records, `SrType_method` and `sr_function` functions, `SR_` constants;
  f32 values passed as their bits; records written to the caller's pointers and freed with `_drop`; arrays from an
  allocator the caller passes. Migration: guide §3.
- **The application owns the window and the GPU context** (D5). `Window::new`, `run`, `Window::winit_window`,
  `request_redraw` and `WindowConfig.fullscreen` are gone. `SrWindow_new_with_gpu(ctx, wl_display, wl_surface, w, h,
  cfg)` takes the application's mabda context and Wayland surface; the application runs the frame loop. Migration:
  guide §1 and `examples/basic.cyr`.
- **GPU types are mabda's.** No wgpu type in the API: the mabda context for device and queue, `MABDA_TEXFMT_*` for
  texture formats, mabda's objects for textures, buffers and passes, and mabda's own instance buffer, cube texture
  and profiler where 1.2 wrapped wgpu's. Migration: guide §2.
- **Errors are `SR_ERR_*` codes** in a value-form `Result`, without 1.2's message strings (mabda's reason stays on its
  error channel).
- **Cargo features are bundle profiles**: `dist/soorat.cyr` (no GPU) and `dist/soorat-<profile>.cyr`, each with the
  dependency it adds (the README's table). Migration: guide §4.

### Added
- **Several meshes in one pass, each with its own model** (ADR 0002 #7): per-draw uniform slots in the mesh and shadow
  pipelines (`SrMeshPipeline_update_camera_at`, `_draw_into_pass_at`; `SrShadowPipeline_update_uniforms_at`,
  `_render_slots`).
- **Keeping the depth buffer between mesh draws** (ADR 0002 #8): `SrMeshDrawParams.load_depth`.
- **A window surface per window**, any number on one context (mabda 4.5.1), with the surface's first listed alpha mode.
- **`examples/basic.cyr`**: Rust's `basic.rs`, ported.

### Changed
- **glTF** follows the glTF 2.0 specification: an invalid asset is refused whole, and CUBICSPLINE animation plays as
  the specification's cubic Hermite spline (1.2 dropped the tangents).
- **Images** decode through chitra (PNG, JPEG, BMP, GIF), up to 16,777,216 pixels.
- **Text** decodes UTF-8 itself: a malformed byte is one U+FFFD.
- **Logging** goes through sakshi, `soorat::<module>: <message>` at `tracing`'s levels, without the events' fields.

### Removed
- `egui_bridge` (Cyrius has no egui) and the `oracle` module (1.2's internal test hooks).
- `em_render` follows in 2.1.0; drm's connector and render-node queries wait on agnodrm.

### Fixed
- **Results are correct to the last bit.** Every expected value is derived from the mathematics or the specification,
  not from 1.2.0's outputs (ADR 0003), and the port computes each exactly and rounds once. 1.2.0 was off by up to a few
  ulps across matrix maths, colour and sRGB conversions, `lerp`, the scientific visualisations, the window's aspect
  ratio past 2^24 and more: ADR 0002 #32–#62 give each module's numbers. A 28,551-row corpus checks it, identical on
  x86_64, aarch64 and Windows PE.

### Verified
- **Tests:** 56 test files (430 of 1.2.0's 502 tests ported; 32 not applicable, 40 deferred with `em_render`'s 37 among
  them), every one identical on three targets. 18 GPU programs on the Radeon, the class G scenes compared bit for bit
  or within derived ranges; a Wayland window from Hyprland.
- **Surface:** 768 of 1.2.0's 912 public items ported; 119 not carried and 25 deferred, each with its reason.
- **Benchmarks:** all 35 of 1.2.0's benchmarks twinned (`docs/benchmarks-rust-v-cyrius.md`).

### Known gaps
- The corpus `sprite_grid` scene (translucent sprites over an sRGB atlas) isn't class G checked: it needs stated
  bounds for sRGB decoding on sampling and for blending, which are not decided. The example's opaque grid is checked.

## [1.2.0] - 2026-11-15

**The final Rust release**, and the oracle for the Cyrius port (`docs/development/soorat-port-plan.md`, D1 and D2). It is a minor release because it adds public API: `PostProcessPipeline::set_bloom`/`clear_bloom`, `PostProcessUniforms::with_bloom_intensity` and the hidden `oracle` feature.

### Added
- **oracle** (hidden, non-default `oracle` feature): read-only hooks for the Cyrius port's golden-value generator (`docs/development/soorat-port-plan.md`, D1). They expose the crate-private helpers behind the public API: `math_util` and `viz`; animation's keyframe bracket, interpolation, slerp, sampler pairing and joint transforms; environment's sRGB/f16 conversions, sRGB decode table, face encode/decode, downsample and mip chain; the shadow atlas tile math; and the mesh normal matrix. **Not public API**: the module is `#[doc(hidden)]`, carries no stability promise and is not part of `full`. `tests/oracle.rs` (18 tests) checks that each hook agrees with the public path it backs, and that calling the hooks changes no public output.
- **postprocess**: `PostProcessPipeline::set_bloom` and `clear_bloom`, and `PostProcessUniforms::with_bloom_intensity`. They make the bloom composite (`fs_main` and bind group 1) reachable; see Fixed.
- 22 new tests (479 → 501 with all features): 18 oracle-hook tests, 2 GPU regression tests (damping, bloom) and 2 unit tests (bloom intensity, free surface). No benchmarked CPU path changed apart from the joint-matrix refactor (A/B under Changed).

### Changed
- `Skeleton::compute_joint_matrices` now goes through the extracted `animation::world_transforms` and `local_transform`, and environment maps build their mips through `face_mip_chain` and `srgb8_decode_table`. These are the same functions the oracle exposes. Output is unchanged, bit for bit. Speed is unchanged too: a same-machine A/B run of the old and new code, three alternating runs each, gave `compute_joints_16` 285–288 ns before and 275–286 ns after, `compute_joints_64` 1.10–1.18 µs before and 1.12–1.16 µs after, and `compute_joints_64_unsorted` 1.43–1.49 µs before and 1.42–1.49 µs after.

### Fixed
- The environment-map box downsample panicked on a zero size or a short input (unreachable from the public API, which validates both) → it returns an empty image.
- **Particle damping depended on the frame rate.** The compute shader multiplied velocity by `damping` once per step, so at 30 fps velocity decayed half as much per second as at 60 fps. `SimParams::damping` is now the factor per 1/60 s reference step, applied as `damping^(delta_time · 60)`, which is identical at 60 Hz. A GPU regression test fails on the old shader (x = 0.01667 against the expected 0.00833 at dt = 1/30).
- **Bloom was never composited.** `PostProcessPipeline` built only the `fs_no_bloom` entry point, so `BloomPipeline` output could not reach the image. Binding a bloom texture with `set_bloom` now switches to `fs_main`, which adds `bloom × intensity` before exposure and tone mapping. Without one, rendering is unchanged. A GPU test checks 0 → 0.5 → 0 as bloom is bound and cleared.

### Performance
- No performance change. The release run (2026-11-15T21:19Z) sits a median 7 % above the morning's final 1.1.0 run across all 35 benchmarks. That includes code untouched since then (`color/from_hex` +8 %, `shadow/directional_matrix` +10 %, `screenshot/encode_png_256` +15 %), so the shift is machine state, not code. The one benchmarked path this release touched (joint matrices) showed no difference in a same-machine A/B run (see Changed).

### Documentation
- **Known limitation, decided 2026-11-15:** glTF `CUBICSPLINE` samplers keep each key's value and drop its tangents, so playback between keys is linear (slerp for rotations). Values at key times are exact. A fix needs tangent storage in `Keyframe`/`AnimationChannel`, which would break their public struct literals, so Hermite interpolation lands in the Cyrius port (soorat 2.0, port plan ADR 0002 #13). `load_gltf_animations` documents this.
- `fluid_render::shallow_water_to_mesh`: pravash's `height` is the surface elevation η (depth is `height − ground`), so the mesh is already the free surface over any bathymetry. The 1.1.0 roadmap item "render `ground + height`" was wrong and is withdrawn; a regression test locks in the correct behaviour.

## [1.1.0] - 2026-11-15

### Changed

#### Language & dependencies (2026-11)
- **MSRV 1.89 → 1.100** (`rust-version = "1.100"`); edition 2024 remains the latest edition. selah 0.30 already requires 1.100, and impetus/pravash/bijli/ushma require 1.99.
- **Dependencies updated to latest compatible**: wgpu 29.0.1 → 29.0.4, ranga 0.29 → 1.0 (`PixelBuffer` accessors), selah 0.29 → 0.30, pollster 0.4 → 1.0, hisab 1.3 → 1.4, impetus 1.3 → 1.4, pravash 1.2 → 1.3, goonj 1.1 → 1.4.3, bijli 1.1 → 1.2, ushma 1.3 → 1.4, uuid 1.23 → 1.29, chrono 0.4.44 → 0.4.45; patch/minor floors raised for the rest.
- **wgpu stays on 29.x** — mabda 1.0.0 (the final Rust mabda) requires `wgpu ^29`; see `docs/development/dependency-watch.md`.
- **`hisab` is now optional** — only `acoustics` uses it, so the default build no longer pulls hisab/glam.
- `image` gains the `bmp` codec — `ScreenshotFormat::Bmp` previously failed at runtime unless another crate enabled it.
- `deny.toml` checks the all-features graph; stale `paste` advisory ignore and unused license allowances removed; `ttf-parser` (unmaintained, via winit → sctk-adwaita) ignored with justification.
- CI: clippy/test/doc/coverage on all features, macOS on `full`, new MSRV (1.100) job.

#### Behavior (2026-11 audit)
- **Visualization grids must be backed by their data** — a grid whose `product(dims)` exceeds its value count now yields an empty mesh (with a warning) instead of zero-filling, so output size stays proportional to input size.
- **Signed color modes are centred on zero** (`v / max|v|`) instead of on the data's midpoint — zero now always renders black (EM `Signed`, acoustic `SignedPressure`).
- **EM `Magnitude` mode colors `|v|`** (it colored the signed value, so −1 and +1 differed).
- **Field lines share one normalization** across all lines (weak lines no longer look as hot as strong ones).
- **Radiation patterns are looked up by azimuth φ** (bijli's NF2FF angles), with wrap-around, and the in-plane pattern fades toward the poles (previously looked up by polar θ, losing half the pattern).
- **Coupled decay curves fall** from 0 dB at `origin` (they rose as energy decayed).
- **Acoustic ray segments** are colored by the energy they carry (full energy to the first bounce).
- Shadow pass uses an explicit regular light view + `Face::Back` (same triangles rendered as before; the previous mirrored basis made `Face::Front` act as back-face culling).
- `RenderGraph::add_pass` with an existing name updates that pass instead of orphaning a duplicate.
- `SpriteBuffers` grow geometrically (×1.5) and cap at `MAX_SPRITES_PER_BATCH`.
- `DepthBuffer` textures are also `TEXTURE_BINDING` (sampleable, e.g. for SSAO).

#### Attributes (Sprint 2)
- `#[must_use]` added to ~50 pure functions across 17 files.
- `#[inline]` added to ~15 hot-path functions.
- `#[non_exhaustive]` added to `AnimationProperty` enum.
- `#[deprecated]` added to `Material` re-export (use `MaterialUniforms` for PBR).

#### Observability (Sprint 2)
- `tracing::debug!` spans added to 22 functions across 12 files (all pipelines, glTF loading, screenshot, DRM, particles, render graph).

### Added
- `shadow::directional_light_matrix_at(direction, center, extent, near, far)` — shadow frustum centred on a point (the existing function is anchored at the world origin, now documented).
- `Texture::from_rgba_linear` — `Rgba8Unorm` upload for non-color data (LUTs, normal/roughness maps).
- `Color::to_rgba8` — clamped, rounded 8-bit conversion.
- `GpuParticleSystem::live_count`, `GpuParticleSystem::capacity`, `gpu_particles::MAX_PARTICLES`.
- `tests/shaders.rs` — naga parse + validation of all 9 WGSL shaders (no GPU needed; first time `pbr_skinned.wgsl` is compiled anywhere).
- `tests/gpu_smoke.rs` — builds every pipeline and renders offscreen frames on a real adapter (skips without one).
- In-memory GLB fixtures for loader tests; winding checks for every mesh generator.
- Docs: `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, `docs/development/threat-model.md`, `docs/development/dependency-watch.md`.
- 71 new tests (408 → 479 with all features); 6 new benchmarks.

#### Tests (Sprint 3)
- 34 new tests (374 → 408): math edge cases (9), div-by-zero regression (6), error conversion (5), render graph cycles (1), animation crash (3), primitive zero-input (3), feature-gated adversarial (5), additional edge cases (2).

### Performance

Baseline `86ffcb6` (2026-11-15T05:07Z) vs final audit run (2026-11-15T05:48Z), same machine/toolchain. Untouched benchmarks varied by up to ~±15% between runs, so only changes well beyond that band are listed.

- terrain/generate_32x32: 16.05 µs → 11.87 µs (−26%) — shared height-field builder precomputes sanitized heights once instead of 5 bounds-checked lookups per vertex.
- terrain/generate_64x64: 60.84 µs → 45.52 µs (−25%).
- animation/compute_joints_16: 380.74 ns → 277.16 ns (−27%) — single-pass world/joint matrix construction on the sorted fast path.
- animation/compute_joints_64: 1.56 µs → 1.10 µs (−29%).
- shadow/directional_matrix: 24.08 ns → 19.01 ns (−21%) — `proj · view` built directly instead of a general 4×4 multiply (also covers the new centred variant, 19.82 ns).
- New baselines: terrain/generate_256x256 701.75 µs, animation/compute_joints_64_unsorted 1.43 µs, animation/sample_rotation_64x32 3.13 µs (slerp + binary search), primitives/sphere_32x16 5.18 µs, screenshot/encode_png_256 403.21 µs.

### Fixed

#### Rendering correctness (2026-11 audit)
- **Normal matrix uploaded transposed** — `CameraUniforms::set_model` produced M⁻¹ instead of M⁻ᵀ, so rotated meshes were lit as if rotated the opposite way (a +X normal under a 90° Z rotation became −Y).
- **Environment-map mips were never written** — cubemaps allocated a full mip chain but uploaded only mip 0; wgpu zero-fills the rest, so specular IBL went black for roughness ≥ 0.25 and irradiance darkened when minified. Mip chains are now generated on the CPU (2×2 box filter in linear space, sRGB and f16 aware).
- **BRDF LUT uploaded as sRGB** — sampling decoded the linear scale/bias, making specular IBL 2–4× too dark; now `Rgba8Unorm` with a bilinear sampler.
- **Inward-facing meshes** (culled by back-face culling): `primitives::sphere`, cylinder caps, every viz heatmap (acoustic, EM 2D/3D, thermal), SPH particle quads, directivity and radiation balloons.
- **SSAO** reconstructed the centre pixel's view position with Y flipped.
- **Shadow lookups**: per-fragment perspective divide (perspective light matrices were wrong), `textureSampleCompareLevel` instead of `textureSampleCompare` after non-uniform early returns (rejected by WebGPU/Tint).
- **Skinned shader**: weights renormalized; tangents transformed by the model matrix and re-orthogonalized.
- **`SpritePipeline::draw_batched` overran its index buffer** for batches above 16,383 sprites (wgpu validation panic); now clamped and logged.
- **`WindowConfig::fullscreen` was ignored**.
- Sprite/line projection uniforms initialized to an all-zero matrix (documented as identity).

#### Animation (2026-11 audit)
- Rotation channels were lerped component-wise (non-unit quaternions shrank/sheared joints mid-blend) → shortest-path slerp.
- `STEP` and `CUBICSPLINE` samplers were ignored; cubic-spline outputs (3 per key) were paired with the wrong times.
- Channels targeting non-joint nodes animated joint 0.
- Joints listed before their parents (allowed by glTF) were treated as roots; cycles are now broken safely.
- Negative times wrapped incorrectly; NaN times produced NaN poses.

#### Robustness / untrusted input (2026-11 audit)
- glTF: unchecked `offset + length` for image buffer views; primitives with out-of-range indices (GPU out-of-bounds reads) or non-triangle modes are skipped.
- Textures larger than the device's `max_texture_dimension_2d` returned a wgpu validation panic → `RenderError::Texture`.
- Visualization: NaN/±inf samples panicked the heat map in debug builds (`Color::new` assert) or produced NaN colors; unbounded segment counts; unchecked grid products; stale/zero `max_magnitude` produced arrows up to 10¹⁶ long; thermal alpha outside [0, 1]; shallow-water meshes with NaN normals or panics on inconsistent public fields, and a dx/2 centring error.
- Zero-size `DepthBuffer`/`HdrFramebuffer`/`ShadowMap`/`ShadowAtlas`/`GpuParticleSystem` (e.g. minimized window) tripped wgpu validation → clamped to 1.
- `ShadowAtlas`/`tile_viewport`/`tile_uv` divided by zero when `tile_size > size`.
- Cascade splits produced NaN for `far ≤ 0` or NaN inputs.
- `GpuParticleSystem` read back past its buffer when `particle_count` exceeded capacity, and could exceed the dispatch limit.
- `UvRect::from_pixel_rect` / `BitmapFont::glyph_uv` integer overflow; terrain vertex-count overflow; terrain edge normals used a halved slope.
- `BloomPipeline::new` discarded the pipeline error (now logged).

#### Correctness (Sprint 1)
- **Eliminated all `expect()`/`assert_eq!()` in library code** — 15 panic sites across 8 files converted to `Result` propagation.
- **PBR specular denominator** — clamped entire `4.0 * NdotV * NdotL` denominator to prevent specular spikes at grazing angles.
- **Shadow coord z check** — objects behind shadow light now correctly marked as lit (`coords.z < 0.0`).
- **Animation parent-joint logic** — broken `any(|_| false)` replaced with correct parent search in glTF skeleton loading.
- **`from_ior()` dead parameter** — computed Fresnel reflectance (F0) now stored for shader access.
- **`flatten_mat4` doc** — corrected to reflect column-major flatten (no transpose).
- **Division-by-zero guards** — `UvRect::from_pixel_rect`, `BloomUniforms::new`, `BitmapFont::glyph_uv`, cascade splits, terrain generation.
- **Checked integer casts** — `batch.rs` u16/u32 indices, `mesh_pipeline.rs` index count, `terrain.rs` saturating_add.
- **NaN guard** — `vector_field_to_arrows` now skips non-finite magnitudes.

#### Code Quality (Sprint 2)
- **Extracted shared viz helpers** — `visualization_heat_map()`, `signed_value_color()`, `normal_to_basis()` deduplicated from 4→1 copies.
- **TextureCache triple lookup** — replaced `contains_key`×2 + `get` with single `entry()` call.
- **Error chain preservation** — `From<mabda::GpuError>` now uses `format!("{other:#}")` for full context.
- **gltf_loader label allocation** — `format!()` in loop replaced with reusable `write!` buffer.

## [1.0.0] - 2026-03-29

### Added

#### Core
- `Window` struct — winit window + wgpu surface, `run()` event loop, resize handling.
- `Window::new_with_gpu()` — multi-window support sharing a `GpuContext`.
- `GpuContext` / `GpuContextBuilder` — GPU device lifecycle delegated to mabda.
- `FrameProfiler` — CPU frame timing with EMA smoothing, FPS counter, per-pass timing.
- `FrameProfiler::with_alpha()` — configurable EMA smoothing factor.
- `GpuTimestamps` — wgpu timestamp queries for per-pass GPU timing (feature-detected).
- `GpuCapabilities` — adapter name, backend, feature/limit queries, `meets_requirements()`.
- `RenderError` enum with `#[non_exhaustive]` — Model, Screenshot variants.
- `Color` type with constants, hex/rgba8 constructors, lerp, wgpu conversion.
- `Vertex2D`, `Vertex3D`, `SkinnedVertex3D` — bytemuck Pod/Zeroable vertex types.
- `math_util` — shared matrix/vector operations (pub(crate)).

#### 2D Sprites
- `SpritePipeline` — WGSL shader, orthographic projection, alpha blending.
- `SpritePipeline::draw_batched()` — multi-texture draw, one call per texture group.
- `SpritePipeline::draw_with_buffers()` — zero per-frame GPU allocation via `SpriteBuffers`.
- `Sprite` with builder API, `SpriteBatch` with z-sort, `UvRect` for atlas regions.
- `FrameStats` (draw_calls, triangles, sprites) returned from all draw methods.
- `batch_to_vertices_u32()` — u32 index path, no sprite count limit.

#### Textures
- `Texture` — `from_bytes` (PNG/JPEG), `from_color`, `from_rgba`, `white_pixel`.
- `TextureCache` — single HashMap with `get_or_load()` lazy loading.
- `RenderTarget` / `RenderTargetBuilder` — offscreen framebuffer with `read_pixels()`.

#### 3D PBR Rendering
- `MeshPipeline` — PBR shader (Cook-Torrance/GGX/Fresnel-Schlick via prakash).
- Multi-light PBR — up to 8 lights (directional, point, spot) per draw call.
- `CameraUniforms` — view_proj, model, camera_pos, inverse-transpose normal matrix.
- `Mesh`, `Material`, `MaterialUniforms` — GPU vertex/index buffers, PBR material helpers.
- `SkinnedVertex3D` + `pbr_skinned.wgsl` — vertex skinning + tangent-space normal mapping.
- BRDF LUT precomputation via prakash (feature: `optics`).

#### glTF Loading
- `gltf_loader::load_model()` — zero-copy buffer borrowing, embedded textures.
- `animation::load_gltf_animations()` — skins, joints, animation channels.

#### Shadows
- `ShadowMap` + `ShadowPipeline` — depth-only pass, PCF 3x3 soft shadows.
- `CascadedShadowMap` — 1–4 cascades with practical split scheme.
- `ShadowAtlas` — single depth texture subdivided into tiles for multiple lights.
- `PointShadowMap` — 6-face cube shadow maps for point lights.

#### Lighting
- `GpuLight` — directional, point, and spot light types.
- `LightArrayUniforms` — up to 8 lights with ambient color.
- `EnvironmentMap` + `IblBindGroup` — image-based lighting.

#### Animation
- `Skeleton`, `Joint`, `AnimationClip`, `JointUniforms` — 128-joint skinned animation.

#### Debug Rendering
- `LinePipeline` + `LineBatch` — wireframe lines, shapes, grid, collider outlines.

#### Post-Processing
- `PostProcessPipeline` — Reinhard + ACES filmic tone mapping.
- `HdrFramebuffer` — Rgba16Float render target for linear HDR.
- `BloomPipeline` — threshold → separable 9-tap Gaussian blur (H/V passes).
- `SsaoPipeline` — screen-space ambient occlusion with hemisphere sampling.

#### World / UI / Text
- `TerrainConfig` + `generate_terrain()` — heightmap → mesh with computed normals.
- `BitmapFont` + `TextBatch` — monospace glyph atlas.
- `UiPanel`, `UiLabel`, `UiBatch` — screen-space overlay rendering.

#### Instanced Rendering + Compute + LOD
- `InstanceBuffer` — GPU instance buffer with 1.5× exponential growth.
- `ComputePipeline` + `PingPongBuffer` — compute dispatch utilities.
- `GpuParticleSystem` — GPU-driven particle simulation.
- `LodChain`, `TerrainLod` — distance-based mesh/resolution selection.
- `RenderGraph` — topological pass ordering with cycle detection.

#### Fluid Rendering (pravash integration)
- `particles_to_quads()`, `particles_to_billboards()`, `shallow_water_to_mesh()`.
- `FluidColorMode` — Solid, Velocity, Density, Pressure coloring.
- Feature flag: `fluids`.

#### Acoustic Visualization (goonj integration)
- `ray_paths_to_lines()` — acoustic ray paths with energy-based color fading.
- `pressure_map_slice()` — XZ-plane pressure heatmaps.
- `mode_pattern_to_mesh()` — standing wave height-field meshes.
- `portal_to_lines()` — wireframe portals with normal arrows.
- `directivity_balloon_to_mesh()` — gain-deformed sphere meshes.
- `coupled_decay_to_lines()` — double-slope energy decay curves.
- Feature flag: `acoustics`.

#### Electromagnetism Visualization (bijli integration)
- `field_slice_2d_to_mesh()` / `field_slice_3d_to_mesh()` — FDTD field heatmaps.
- `field_lines_to_lines()` — magnitude-colored field line polylines.
- `charges_to_lines()` — wireframe charge spheres (red=positive, blue=negative).
- `radiation_pattern_to_mesh()` — far-field polar balloon with gain-based deformation.
- `vector_field_to_arrows()` — arrow glyphs with 4-line arrowheads.
- Feature flag: `em`.

#### Thermodynamics Visualization (ushma integration)
- `thermal_grid_to_mesh()` — temperature heatmaps with temperature or alpha-blend coloring.
- `temperature_profile_to_lines()` — heat-mapped 1D profile line strips.
- `cycle_diagram_to_lines()` — T-s and P-v cycle diagrams.
- `thermal_network_to_lines()` — circular node-link diagrams.
- `heat_flux_to_arrows()` — 2D heat flux arrow glyphs.
- Feature flag: `thermo`.

#### Screenshot (selah integration)
- `capture_screenshot()`, `capture_screenshot_region()` — GPU readback to `selah::Screenshot`.
- `annotate_capture()`, `redact_capture()` — annotation and PII redaction bridges.
- `copy_to_clipboard()` — Wayland/X11 clipboard via selah.
- Feature flag: `screenshot`.

#### Integration
- `egui_bridge` — salai editor viewport integration.
- `Texture::from_pixel_buffer()` — ranga PixelBuffer support (feature: `ranga`).
- `LineBatch::collider()` — impetus ColliderShape wireframes (feature: `physics-debug`).

#### Safety & Correctness
- Zero `unwrap()`/`panic!()` in library code — all fallible paths return `Result`.
- Integer overflow protection via `checked_mul()`/`saturating_mul()` in buffer calculations.
- Zero-size validation on textures, render targets, projections.
- Cycle detection in render graph topological sort.
- Division-by-zero guards on all projection/transform functions.

#### Attributes
- `#[must_use]` on all pure functions.
- `#[inline]` on hot-path functions.
- `#[non_exhaustive]` on all public enums.

#### Observability
- `tracing` spans on all GPU resource creation and cache operations.
- Warnings on degenerate matrices, zero-size resources, graph cycles.

## [0.24.3] - 2026-03-25

Initial tagged release — core rendering, PBR pipeline, shadows, post-processing,
fluid/acoustic visualization, screenshot capture, audit hardening. See git history
for detailed pre-release changes.
