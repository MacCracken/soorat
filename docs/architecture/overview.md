# Soorat architecture (2.0.0)

soorat 2.0.0 is a Cyrius library: a core that needs no GPU, and profiles that each add one optional dependency, the GPU
half among them. The Rust 1.2.0 crate it was ported from is frozen in `rust-old/`; its structure is in git history
(this file before 2.0.0).

## The layers

```
the application ──── owns the window (Wayland) and the mabda GPU context, runs the frame loop
      │
      ├── soorat GPU half ([lib.gpu])        pipelines, textures, passes, SrWindow on the application's surface
      │        │
      │        └── mabda 4.5.1               the GPU layer: wgpu-native (and native AMD / NVIDIA) behind one API
      │
      └── soorat core ([lib])                CPU only: maths, colours, vertices, uniforms, batches, graphs
               │
               └── the Cyrius stdlib         alloc, freelist, ganita, sakshi, …
```

The core computes everything the GPU consumes, as bytes in WGSL's layouts: vertices, indices, uniform blocks, mip
chains, the render graph's order. The GPU half uploads those bytes through mabda's public API (`gpu_*`, never its
internal wgpu layer) and records the passes. The WGSL shaders in `shaders/` are 1.2.0's, embedded at build time
(`[embed]`).

## The core (`dist/soorat.cyr`, 33 modules)

| Area | Modules |
|---|---|
| Foundations | `error` (SR_ERR_* codes), `log` (sakshi events), `mathx`, `crmath` (correctly rounded sin, cos, acos), `crsum`, `crf32`, `math` (matrices, vectors), `tables` and `tables_data` (sRGB and f16 tables), `layout` (WGSL struct layouts, generated) |
| Colour and 2D | `color`, `sprite`, `batch` (sprites to vertices), `text` (glyph atlas, UTF-8), `ui`, `debug_geom` (lines, boxes, spheres, grids), `viz` (heatmaps and height fields) |
| 3D | `lights`, `lod`, `primitives`, `terrain`, `animation` (skeletons, glTF samplers, slerp), `shadow_math` (cascades, atlas, light matrices), `env_cpu` (cube mip chains), `pbr_material`, `mesh_uniforms`, `post_uniforms`, `particle_params` |
| Frames | `window_config`, `render_graph` |
| Science data | `acoustic`, `thermo`, `fluid` (the producers' inputs in soorat's types) |

## The profiles

| Profile | Adds | Dependency |
|---|---|---|
| `optics` | `color_optics`, `pbr_optics` | prakash |
| `acoustics` | `crmath_ext` (correctly rounded exp, log10), `acoustic_render` | goonj, hisab |
| `thermo` | `thermo_render` | ushma, hisab |
| `fluids` | `fluid_render` | pravash |
| `serde` | `json` | bayan |
| `gltf` | `gltf`, `gltf_check` (the glTF 2.0 validity rules) | bayan |
| `physics-debug` | `debug_collider` | impetus |
| `gpu` | `compute`, `gpu_error`, `capabilities`, `texture`, `material`, `sprite_pipeline`, `mesh_pipeline` (PBR, per-draw slots), `line_pipeline`, `shadow`, `environment` (IBL), `hdr`, `postprocess`, `ssao`, `gpu_particles`, `selah_enc` and `screenshot` (encoders), `surface` (SrWindow) | mabda, chitra |
| `ranga` | the GPU half plus `texture_ranga` | ranga |
| `gpu-optics` | the GPU half with `optics` plus `pbr_optics_gpu` (the BRDF LUT texture) | prakash |
| `gpu-gltf` | the GPU half with `gltf` plus `gltf_model` (`load_model`) | bayan |
| `screenshot` | the GPU half plus `screenshot_selah` (capture, annotate, redact, clipboard) | selah, ranga |
| `drm` | the core plus `drm` | agnodrm |

`cyrius distlib --all` writes each as `dist/soorat-<profile>.cyr`, with a sidecar of the stdlib leaves it needs.

## Conventions

- **Names:** `SrType` records, `SrType_method` and `sr_function` functions, `SR_` constants and `SR_ERR_` codes.
- **f32** values travel as their bits; arithmetic is done exactly where it can be and rounded once (ADR 0003).
- **Memory:** per-frame data goes in a caller's arena (`alloc_via(a, n)`); records soorat allocates are freed by their
  `_drop` functions; the stdlib's global `alloc` is never used for frame data.
- **Errors:** a value-form `Result` with an `SR_ERR_*` code; mabda's reason stays on its error channel.

## Where the details are

- The decisions: `docs/adr/0001`–`0003`; every API difference from 1.2.0 is a row of ADR 0002.
- The port's plan and record: `docs/development/soorat-port-plan.md`, `port-parity.md`, `state.md`.
- The correctness oracle: `scripts/oracle/` (the corpus's reference and the class G ranges) and `tests/golden/`.
- Coming from 1.2: `docs/guides/migration-2.0.md`.
