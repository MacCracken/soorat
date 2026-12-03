# Soorat

> **Soorat** (Arabic/Urdu: صورت — form, image, appearance) — GPU rendering engine for AGNOS

wgpu-based rendering engine designed for the [Kiran](https://github.com/MacCracken/kiran) game engine. Provides 2D sprites, 3D PBR meshes, shadows, skeletal animation, debug wireframes, post-processing, terrain, text, UI, and fluid rendering.

## Features

- **2D Sprites** — rotation, atlas UV regions, batched multi-texture draw, persistent GPU buffers, u16/u32 index paths
- **3D PBR** — Cook-Torrance/GGX/Fresnel-Schlick (ported from [prakash](https://github.com/MacCracken/prakash)), multi-light loop (8 lights), metallic-roughness materials, inverse-transpose normals
- **Skinned Meshes** — `SkinnedVertex3D` with 4 joint weights, vertex skinning shader, tangent-space normal mapping
- **Shadows** — directional PCF 3x3, cascaded shadow maps (1–4 cascades), shadow atlas, point light cube shadows
- **Lighting** — directional, point (range attenuation), and spot (cone falloff) lights
- **Animation** — skeleton/joint hierarchy (any joint order), glTF skin loading, LINEAR/STEP/CUBICSPLINE samplers, quaternion slerp
- **Debug** — wireframe lines, boxes, circles, spheres, capsules, grids, physics collider shapes
- **Post-Processing** — HDR framebuffer (Rgba16Float), Reinhard + ACES tone mapping, bloom (threshold + Gaussian blur), SSAO
- **Terrain** — heightmap mesh generation with computed normals
- **Text** — bitmap font glyph atlas with text batching
- **UI** — screen-space panels, labels, and HUD overlays
- **Fluids** — SPH particle quads with velocity/density/pressure color mapping, shallow water surface meshes (via [pravash](https://github.com/MacCracken/pravash))
- **Scientific visualization** — acoustic ray paths/pressure maps/room modes/directivity balloons (goonj), EM field heatmaps/field lines/radiation patterns/vector arrows (bijli), thermal grids/profiles/cycle diagrams/heat flux (ushma); NaN-safe, input-size-bounded, shared heatmap/height-field builders
- **glTF** — model + animation loading with zero-copy buffer borrowing; malformed primitives (bad indices, non-triangle modes) are skipped, not trusted
- **Multi-window** — shared GPU context across windows
- **LOD** — distance-based mesh and terrain resolution selection
- **Instancing** — per-instance transforms + color, auto-growing GPU buffer
- **Compute** — general-purpose compute shader pipeline with storage buffer helpers
- **Profiling** — CPU frame timing (EMA + FPS), GPU timestamp queries, per-pass timing
- **Capabilities** — GPU feature/limit reporting, WebGPU compatibility validation

## Architecture

```
src/
├── Core:        color, vertex, error, gpu, window, profiler, capabilities, math_util
├── 2D:          pipeline (sprites), sprite, texture, text, ui
├── 3D:          mesh_pipeline (PBR), shadow, animation, terrain, fluid_render
├── Debug:       debug_draw (lines, shapes, grid)
├── Post:        postprocess, hdr (bloom pipeline), ssao
├── Loading:     gltf_loader, texture
├── Lights:      lights (directional/point/spot)
├── Materials:   material, pbr_material
├── Rendering:   instancing, lod, compute
├── Shaders:     sprite.wgsl, pbr.wgsl, pbr_skinned.wgsl, shadow.wgsl,
│                line.wgsl, postprocess.wgsl, bloom.wgsl, ssao.wgsl
└── Targets:     render_target
```

## Quick Start

```rust
use soorat::{WindowConfig, Color, Sprite, SpriteBatch};
use soorat::window::run;

fn main() {
    let config = WindowConfig::new("My Game", 1280, 720);
    run(config, |_window| {}, move |window| {
        // render sprites, meshes, etc.
        true
    }).unwrap();
}
```

## Optional Features

| Feature | Crate | Provides |
|---|---|---|
| `optics` | [prakash](https://github.com/MacCracken/prakash) | Spectral color, PBR math, BRDF LUT |
| `ranga` | [ranga](https://github.com/MacCracken/ranga) | PixelBuffer texture loading |
| `physics-debug` | [impetus](https://github.com/MacCracken/impetus) | Collider shape wireframes |
| `fluids` | [pravash](https://github.com/MacCracken/pravash) | SPH particle + shallow water rendering |
| `acoustics` | [goonj](https://github.com/MacCracken/goonj), hisab | Ray paths, pressure maps, room modes, directivity, decay curves |
| `em` | [bijli](https://github.com/MacCracken/bijli) | FDTD heatmaps, field lines, charges, radiation patterns, vector fields |
| `thermo` | [ushma](https://github.com/MacCracken/ushma) | Thermal grids, profiles, cycle diagrams, networks, heat flux |
| `screenshot` | [selah](https://github.com/MacCracken/selah) | Capture, annotate, redact, clipboard |
| `full` | all above | Everything except `drm` |
| `drm` | agnosys (git, Linux) | DRM device/connector queries |

## Building

soorat is being ported to Cyrius (2.0.0). The repository root is the Cyrius project. The Rust 1.2.0 crate,
the final Rust release, is frozen in `rust-old/` as the port's functionality reference; the oracle is correctness
(ADR 0003), so no Rust runs in the port's tests. See
`docs/development/soorat-port-plan.md` and `docs/development/state.md`.

```sh
# The Cyrius port (Cyrius 6.7.18)
cyrius deps
cyrius build
cyrius test

# The frozen Rust 1.2.0 (Rust 1.100), for its own users; never part of the port's tests
cd rust-old
cargo test                      # includes naga validation of every WGSL shader
cargo test --all-features       # GPU smoke tests run when an adapter is available
```

Rust users: depend on soorat **1.2.0** from crates.io or git, until 2.0.0 ships.

## Dependency Notes

- **mabda 1.0** is the final Rust release of the GPU foundation crate and pins
  **wgpu to 29.x**; wgpu 30 is blocked until that changes.
- See [docs/development/dependency-watch.md](docs/development/dependency-watch.md).

## Stats

501 tests (all features, 18 of them oracle-hook tests), 35 benchmarks, 44 modules plus the hidden `oracle`, 9 WGSL shaders.

## License

GPL-3.0-only — see [LICENSE](LICENSE).
