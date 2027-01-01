# Soorat

> **Soorat** (Arabic/Urdu: صورت — form, image, appearance) — GPU rendering engine for AGNOS

A rendering engine written in [Cyrius](https://github.com/MacCracken/cyrius), drawing through
[mabda](https://github.com/MacCracken/mabda)'s GPU layer, for the [Kiran](https://github.com/MacCracken/kiran) game
engine, the salai editor and the joshua visualizer. 2D sprites, 3D PBR meshes, shadows, image-based lighting, skeletal
animation, debug wireframes, post-processing, terrain, text, UI, particles and scientific visualisation.

**2.0.0 is the Cyrius port** of the Rust crate (1.2.0, the last Rust release, kept in `rust-old/`). The WGSL shaders
are 1.2.0's, but for soorat's own (models, hair and filtered skies), a colour grading, a corrected highlight and what
surfaces take their shadows from; the API is a Cyrius library's, and the application now owns the window and the GPU
context. Coming from 1.2: [the migration guide](docs/guides/migration-2.0.md).

## Features

- **2D sprites**: rotation, atlas UV regions, batched multi-texture draws, persistent GPU buffers, u16/u32 indices
- **3D PBR**: Cook-Torrance (GGX, Smith, Fresnel-Schlick), up to 8 directional, point and spot lights,
  metallic-roughness materials; several meshes in one pass, each with its own model (2.0), material, lights and shadow
  (2.2)
- **Models** (2.1.2): glTF materials with five pictures (colour, metalness and roughness, normals, occlusion, emission),
  opaque, cut out or blended, one- or two-sided; meshes bent by up to 128 joints on the card, 64 figures at a time; their
  shadows
- **Compressed pictures** (2.5): KTX2 files of BC1, BC3, BC4, BC5 or BC7 blocks go to the card as they are, with all
  their smaller copies: a third of the memory, nothing to unpack, and no flicker in the distance; normals in BC5, too
- **Hair** (2.3): thousands of hairs from rows of points, new ones in each frame; the light of Kajiya and Kay, shadows
  that fade within the hair, and hairs thinner than a pixel that don't break or flicker; grass and fur, too; or the
  light of single fibres, with the sky's shine (2.4)
- **Meshes that change** (2.3): new points and triangles in the buffers there are, for cloth, water and soft solids
- **Smooth edges**: passes of four samples for models and hair (2.3), or temporal anti-aliasing (2.6), which follows what
  moves, bones and hair among it
- **Skies** (2.6): the environment that surfaces mirror, behind everything; and clouds with depth that drift over it,
  lit by the sun, with their shadow on the land
- **Ground of four materials** (2.6), mixed by a painted picture and by their heights
- **Decals** (2.6): pictures on whatever is there, hundreds in one draw, with colour, bumps or a wet shine
- **Shadows**: of the sun by one map or up to four cascades (2.3), of point and spot lights by tiles of an atlas, up to
  128 of them (2.4); PCF 3 × 3, without surfaces that shade themselves
- **Drawing what is seen** (2.4): draws sorted nearest first, depths before colours, many cameras with one write
- **Image-based lighting**: cube environment maps with a CPU mip chain, reflections filtered by GGX and the irradiance
  (2.3), the BRDF LUT (with `optics`)
- **Animation**: skeletons in any joint order, glTF skins, LINEAR / STEP / CUBICSPLINE samplers (the cubic Hermite
  spline), quaternion slerp
- **Ambient occlusion** (2.6): the soft shade in corners, by the horizons around each pixel (GTAO)
- **Post-processing**: HDR (Rgba16Float), Reinhard and ACES tone mapping, bloom, colour grading (brightness, contrast,
  saturation, vibrance, hue, vignette; 2.2)
- **Particles**: GPU compute simulation, drawn as instanced sprites
- **Debug**: lines, boxes, circles, spheres, capsules, grids, physics collider wireframes
- **Terrain**, **text** (bitmap glyph atlas, UTF-8), **UI** panels and labels, **LOD** selection
- **Scientific visualisation**: acoustic ray paths, pressure maps, room modes and directivity (goonj); thermal grids,
  profiles and cycles (ushma); SPH particles and shallow water (pravash); electromagnetic field slices, field lines,
  charges, radiation patterns and vector fields (bijli, 2.2)
- **glTF 2.0**: whole models (pieces in their places, materials, bones, and each part by its name; 2.4) and animations,
  assets checked against the specification and refused when invalid
- **Screenshots**: PNG, BMP and JPEG encoding; capture, annotation, redaction and the clipboard (selah)
- **Windows**: a Wayland surface per window, any number sharing one GPU context
- **DRM**: card and render-node lists, driver version, connectors and PRIME support (Linux; elsewhere the card and node
  lists are empty, PRIME is unsupported, and the driver version and connectors are an error)
- **Correct to the last bit**: maths and colour conversions are computed exactly and rounded once, checked against a
  29,490-row corpus derived from the mathematics and the specifications, not from 1.2.0's outputs

## Getting soorat

soorat ships as bundles: the core, which needs no GPU, and profiles that add an optional dependency each. A consumer
names the one it wants in its `cyrius.cyml` and runs `cyrius deps`:

```toml
[deps.soorat]
git = "https://github.com/MacCracken/soorat.git"
tag = "2.6.0"
modules = ["dist/soorat.cyr"]          # or dist/soorat-gpu.cyr, dist/soorat-optics.cyr, …
```

A profile that includes another library expects the consumer to vendor that library too, at the version soorat pins:

| Bundle | Adds | Also vendor |
|---|---|---|
| `soorat.cyr` | the CPU half | — |
| `soorat-optics.cyr` | colour from temperature and wavelength | prakash 2.16.0 |
| `soorat-serde.cyr` | JSON for `Color` and `WindowConfig` | the stdlib's bayan |
| `soorat-gltf.cyr` | the glTF 2.0 loaders | the stdlib's bayan |
| `soorat-physics-debug.cyr` | collider wireframes | impetus 2.1.0 |
| `soorat-acoustics.cyr`, `-thermo.cyr`, `-fluids.cyr`, `-em.cyr` | the visualisations | goonj 2.4.0 / ushma 2.1.0 (both with hisab 3.6.0) / pravash 2.1.0 / bijli 2.1.0 |
| `soorat-gpu.cyr` | the GPU half and `SrWindow` | mabda 4.5.4, chitra 1.4.2 |
| `soorat-ranga.cyr`, `-gpu-optics.cyr`, `-gpu-gltf.cyr`, `-screenshot.cyr` | the GPU half with ranga, optics, glTF or selah | as above, plus ranga 2.5.0 / prakash / bayan / selah 1.1.0 (with ranga) |
| `soorat-drm.cyr` | drm queries | agnodrm 1.9.0 |

`acoustics` with `fluids` warns of a duplicate `logging_init`, which goonj and pravash both keep as an alias; soorat
calls neither. Each bundle's sidecar (`dist/*.deps`) names the stdlib leaves it needs.

## Quick start

The CPU half, as a whole program (`cyrius build` it with the core bundle vendored):

```cyrius
include "lib/soorat.cyr"

# Three 64 × 64 sprites tinted from red to blue, turned into vertices and indices. f32 values are passed as their bits.
fn main(): i64 {
    alloc_init();
    var a = arena_allocator_growable(4096);
    var batch = SrSpriteBatch_new();
    var sprite: u8[68];
    var tint: u8[16];
    var ts: u8[24];
    store64(&ts, 0);
    store64(&ts + 8, 0x3F000000);
    store64(&ts + 16, 0x3F800000);
    var xs: u8[24];
    store64(&xs, 0x41200000);
    store64(&xs + 8, 0x42B40000);
    store64(&xs + 16, 0x432A0000);
    var i = 0;
    while (i < 3) {
        SrColor_lerp(SR_COLOR_RED, SR_COLOR_BLUE, load64(&ts + i * 8), &tint);
        SrSprite_new(load64(&xs + i * 8), 0x41200000, 0x42800000, 0x42800000, &sprite);
        SrSprite_with_color(&sprite, &tint);
        SrSpriteBatch_push(batch, &sprite);
        i = i + 1;
    }
    var quads: u8[32];
    sr_batch_to_vertices(batch, a, &quads);
    if (load64(&quads + 8) != 12) { return 1; }
    SrSpriteBatch_drop(batch);
    return 0;
}
```

The GPU half needs mabda's wgpu launcher and, to present, a window the application owns:
[`examples/basic.cyr`](examples/basic.cyr) is Rust's `basic.rs` ported, a sprite grid in a Wayland window. Build and
run it from a Wayland session with `sh scripts/gpu_test.sh --example basic`.

## Building and testing

```sh
cyrius deps --features optics,physics-debug,acoustics,thermo,fluids,em,gpu,ranga,screenshot,drm
cyrius build
scripts/test_all.sh --bounds             # 70 test files, the 29,490-row corpus replay among them
cyrius distlib --all                     # dist/soorat.cyr and the profiles
sh scripts/gpu_test.sh                   # the GPU programs, on a device (mabda's checkout beside this one)
```

[docs/guides/getting-started.md](docs/guides/getting-started.md) has more. The port's record: the plan
(`docs/development/soorat-port-plan.md`), the measurements (`docs/development/port-parity.md`) and the decisions
(`docs/adr/`). `rust-old/` is the frozen Rust 1.2.0 crate, the functionality the port follows; nothing in the tests
runs Rust.

## Stats

793 of 1.2.0's 912 public items ported (the rest not carried, each with its reason); 470 of its 502 tests ported; all 35
of its benchmarks twinned; 82 source files; 21 WGSL shaders; 30 GPU test programs.

## License

GPL-3.0-only — see [LICENSE](LICENSE).
