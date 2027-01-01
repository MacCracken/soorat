# Soorat Roadmap

> **Soorat** (Arabic/Urdu: صورت — form, image, appearance) — GPU rendering engine for the Kiran game engine and AGNOS ecosystem.

**Open work only, by the release it is meant for.** What is done is in the [CHANGELOG](../../CHANGELOG.md), and the
port's milestones in [port-log.md](port-log.md). The releases are in the order of who waits for them: kiran draws
through soorat today; joshua and salai are still Rust, and on soorat 1.2. An item moves up when somebody asks for it.

**How work lands** (CLAUDE.md's work loop): every change is tested against correctness (ADR 0003), passes the
cleanliness check on three targets, and gets a CHANGELOG entry. A behaviour that differs from Rust 1.2.0 gets an ADR
0002 row. A gap in a dependency is filed upstream with soorat's numbers and tracked in the port plan's §10 ledger.

## 2.5.x — repairs

Fixes, and no new functions, unless the maintainer decides otherwise (2.4.3 has the names of a model's nodes).

- [ ] **Numbers halfway between two doubles**: a megabyte of them keeps the JSON reader busy for 1.5 to 3 s (the
      [threat model](threat-model.md), 2.4.2). It is cyrius' `_f64p_exact` that takes 40 µs for each, so the repair is a
      faster one there.

## 2.7.0 — Large levels

*Done when* a level of 10,000 meshes with 100 in view costs little more than 100 do.

- [ ] **Culling on the card** into indirect draws: first what is outside the view, then what is hidden (a pyramid of the
      last frame's depths).
- [ ] **More than 64 slots** of cameras and models in a pass, which indirect draws need anyway.
- [ ] **Blended surfaces without sorting** (weighted), for smoke, leaves and glass that no order gets right.
- [ ] **One source for the surface shaders**: `pbr.wgsl`, `model.wgsl` and `hair.wgsl` share their lights and shadows as
      copies that `gen_layout.py` compares. Since 2.6.0 two texts can be one module (`_sr_module_of_two`), which is the
      way to it. `pbr_skinned.wgsl`, which no pipeline has, goes then.
- [ ] **Places from the camera** and not from the world's middle, for the models' corners: a kilometre out, with a near plane
      at 0.1 metres, a depth is off by 5 centimetres at 40 metres, and decals on walls and shadows feel it.
- [ ] **Room for more textures**: the model, the ground and the decal shader read 16, all that every card offers. The four cascades
      in one texture, as the atlas's tiles are, would give three back.
- [ ] **A lost device**: say so, and make everything anew.
- [ ] **Animations of several skins**: a clip's channels go to a file's first skin only.
- [ ] **Ground in parts** for near and far, each with its own simpler meshes for far away: one mesh for a large level is too
      much for near and far alike. It is what 2.6.0 left of kiran's request
      ([archived](issues/archived/2026-12-31-ground-of-several-materials.md)).

## 2.8.0 — Data to look at

*Done when* joshua shows a field with a scale beside it, and says what is under the pointer.

- [ ] **Colour maps that are even to the eye** (viridis, inferno, magma, plasma, coolwarm) in all the heat maps.
- [ ] **What is under the pointer**: a pass of numbers, read back at one place (salai needs it as well).
- [ ] **Streamlines and pathlines** through a field.
- [ ] **Labels at places in the world**, through the text batch.

## 2.9.0 — Volumes

- [ ] **Volume rendering**: 3D textures, rays through them, and how a value becomes a colour and a density.
- [ ] **Surfaces of one value** (marching cubes, in a compute shader).
- [ ] **Fog that light shines through**, with the shadows of lamps in it.
- [ ] **Clouds to fly through**: finer near by, and more than one layer in one pass. Those seen from the ground are in
      2.6.0.

## 3.0.0 — Changed signatures

- [ ] **f32 results as `f32`** (ledger L8): the language returns them since cyrius 6.7.23; soorat's functions return the
      bits in an i64.
- [ ] **SSAO goes** (`SrSsaoPipeline`, `SrSsaoUniforms`), with its hash by a sine, which bands on some cards: `SrGtao` is
      nearer to what is right since 2.6.0, and quicker where it looks from one pixel of four.
- [ ] **selah's public raw-RGBA encoder** (ledger L9; `selah_encode_rgba`, selah 1.1.0) in place of the vendored copies
      in `src/selah_enc.cyr`: every consumer of the `gpu` profile then has to declare selah.

## When somebody asks

No release has them until a consumer wants one:
- [ ] the many hairs between the few strands made on the card (tawami's ADR 0040 says what that needs; it makes them on
      the processor, 10,000 in 0.45 ms);
- [ ] reflections of what is on the screen;
- [ ] deferred shading;
- [ ] bindless textures;
- [ ] a whole render graph (how long resources live, transient textures, barriers);
- [ ] shaders reloaded while a program runs;
- [ ] settings chosen by what the card can do;
- [ ] a frame captured for a debugger.

## Waiting for others

- **mabda**, a shader path that renders on its native backends (L7; its v5.0 plans a WGSL front end): then soorat's
  shaders move to it and leave the wgpu-on-AMD route. That is soorat's part of mabda's v5.1 gate (plan §13).
- **mabda**, smaller levels that can be bound on its native AMD backend ("native sampleable mip chains" on its roadmap):
  a KTX2 file with several levels loads there, and nothing can sample it. It counts once soorat's shaders run there.
- **mabda**, arrays with smaller copies, copies of compressed blocks, and textures in space: soorat makes do with the six
  faces of a cube for the first (`src/layers.cyr`), reads the files itself for the second, and takes slices for the third,
  with two reads for one (`src/clouds.cyr`).
- **mabda**, a part of a texture written: `SrTexture_write_rect` makes a small texture and copies it.
- **mabda**, timestamps in a pass (L42): how long each pass takes on the card, into mabda's profiler. The device has
  them, but the public pass descriptor can't be told to write any.
- **goonj and pravash**, one `logging_init` less (L20): each has a prefixed one and keeps the old name until a major
  version, so `acoustics` with `fluids` warns of a duplicate. soorat calls neither.
- **agnodrm** 2.0.0 (L19): three names that sigil also defines go. Until then a program with both defines
  `AGNODRM_PREFIXED_ONLY`.
- A shared **Wayland window and input library** (L15), a project of its own. soorat needs none: the application owns the
  window.
- **kiran, salai and joshua** move to what is released ([migration-2.0.md](../guides/migration-2.0.md)); tanmatra's and
  kimiya's soorat modules, and a Cyrius jantu, can bind 2.x (plan §13).

## Further off

- [ ] meshlets and mesh shaders, once mabda has them;
- [ ] a browser as a target, if Cyrius and mabda gain one;
- [ ] textures that stream in, and virtual ones.

## `rust-old/`

The frozen 1.2.0 crate stays until the maintainer says it goes (plan §13). It is the functionality reference, never
the oracle, and no test runs it. When it leaves, the corpus and its records stay frozen, and `validate.py` recomputes
every row without it.

## Dependency map

```
soorat 2.6 (Cyrius)
  ├── the Cyrius stdlib          alloc, freelist, ganita, sakshi, …                      [core]
  ├── mabda 4.5.4                GPU layer (wgpu-native; native AMD / NVIDIA)             [gpu]
  ├── chitra 1.4.2               image decode (PNG, JPEG, BMP, GIF)                       [gpu]
  ├── prakash 2.16.0             optics, spectral colour, the BRDF LUT's integration      [optics]
  ├── bayan                      JSON (serde) and glTF's JSON                             [serde, gltf]
  ├── impetus 2.1.0              collider debug wireframes                                [physics-debug]
  ├── goonj 2.4.0, hisab         acoustics (ray paths, pressure, modes, balloons)         [acoustics]
  ├── ushma 2.1.0                thermodynamics (grids, flux, networks, cycles)           [thermo]
  ├── pravash 2.1.0              fluids (particles, shallow water)                        [fluids]
  ├── bijli 2.1.0                electromagnetism (slices, lines, charges, patterns)      [em]
  ├── ranga 2.5.0                pixel buffers                                            [ranga]
  ├── selah 1.1.0                screenshot annotate, redact, clipboard                   [screenshot]
  └── agnodrm 1.9.0              DRM queries                                              [drm]
```

Each optional dependency is a profile (`[lib.<feature>]` in `cyrius.cyml`), pinned by tag and commit in
`cyrius.lock`.

## Context for agents

Soorat is consumed by:
- **kiran**: game rendering (its renderer over soorat's pipelines);
- **salai**: the editor viewport (the `draw_into_pass` forms);
- **joshua**: scientific visualization.

Start at [handoff.md](handoff.md) and [state.md](state.md), which has the numbers.
