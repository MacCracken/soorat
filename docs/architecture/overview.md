# Soorat architecture

soorat is a Cyrius library: a core that needs no GPU, and profiles that each add one optional dependency, the GPU
half among them. The Rust 1.2.0 crate it was ported from is frozen in `rust-old/`; its structure is in git history
(this file before 2.0.0).

## The layers

```
the application ──── owns the window (Wayland) and the mabda GPU context, runs the frame loop
      │
      ├── soorat GPU half ([lib.gpu])        pipelines, textures, passes, SrWindow on the application's surface
      │        │
      │        └── mabda 4.5.4               the GPU layer: wgpu-native (and native AMD / NVIDIA) behind one API
      │
      └── soorat core ([lib])                CPU only: maths, colours, vertices, uniforms, batches, graphs
               │
               └── the Cyrius stdlib         alloc, freelist, ganita, sakshi, …
```

The core computes everything the GPU consumes, as bytes in WGSL's layouts: vertices, indices, uniform blocks, mip
chains, the render graph's order. The GPU half uploads those bytes through mabda's public API (`gpu_*`, never its
internal wgpu layer) and records the passes. The WGSL shaders in `shaders/`, embedded at build time (`[embed]`), are
1.2.0's, but for soorat's own `model.wgsl`, `hair.wgsl`, `prefilter.wgsl`, `clear_depth.wgsl` and those of 2.6 (`sky`,
`taa`, `motion`, `hair_motion`, `gtao`, `decal`, `ground`, `clouds`), the colour grading that ends `postprocess.wgsl`,
the GGX term of the two PBR shaders and what `pbr.wgsl` takes shadows from (ADR 0002 #90–#109). `motion`, `decal` and
`ground` go behind `model.wgsl` in one module each, and `hair_motion` behind `hair.wgsl`: they call its functions.

## The core (`dist/soorat.cyr`, 36 modules)

| Area | Modules |
|---|---|
| Foundations | `error` (SR_ERR_* codes), `log` (sakshi events), `arena` (a freelist arena), `mathx`, `crsum`, `math` (matrices, vectors), `tables` and `tables_data` (sRGB and f16 tables), `layout` (WGSL struct layouts, generated) |
| Colour and 2D | `color`, `sprite`, `batch` (sprites to vertices), `text` (glyph atlas, UTF-8), `ui`, `debug_geom` (lines, boxes, spheres, grids), `viz` (heatmaps and height fields) |
| 3D | `lights`, `lod`, `primitives`, `terrain`, `animation` (skeletons, glTF samplers, slerp), `shadow_math` (cascades, atlas, light matrices), `shadow_tiles` (which tiles are whose, a spot light's matrix), `env_cpu` (cube mip chains), `pbr_material`, `mesh_uniforms`, `post_uniforms`, `jitter` (where a frame looks within its pixels, and the way back to the one before), `particle_params` |
| Frames | `window_config`, `render_graph`, `draw_order` (nearest first, blended last) |
| Science data | `acoustic`, `thermo`, `fluid`, `em` (the producers' inputs in soorat's types) |

## The profiles

| Profile | Adds | Dependency |
|---|---|---|
| `optics` | `color_optics`, `pbr_optics` | prakash |
| `acoustics` | `acoustic_render` | goonj, hisab |
| `thermo` | `thermo_render` | ushma, hisab |
| `fluids` | `fluid_render` | pravash |
| `em` | `em_render` (field slices, lines, charges, radiation patterns, arrows) | bijli |
| `serde` | `json` | bayan |
| `gltf` | `gltf`, `gltf_check` (the glTF 2.0 validity rules), `gltf_scene` (a file as a whole model) | bayan |
| `physics-debug` | `debug_collider` | impetus |
| `gpu` | `compute`, `gpu_error`, `capabilities`, `texture`, `layers` (several pictures in one texture), `material`, `sprite_pipeline`, `mesh_pipeline` (PBR, per-draw slots), `line_pipeline`, `shadow`, `model_pipeline` (glTF materials, bones and their shadows), `prepass` (the same, depths first), `hair` (rows of points as hair), `environment` (IBL), `hdr`, `prefilter` (reflections and irradiance from an environment), `sky`, `taa` (temporal anti-aliasing), `decal`, `ground` (four materials), `postprocess`, `ssao`, `normal_pipeline` (the normals that occlusion reads), `gtao` (ambient occlusion), `clouds`, `gpu_particles`, `selah_enc` and `screenshot` (encoders), `surface` (SrWindow) | mabda, chitra |
| `ranga` | the GPU half plus `texture_ranga` | ranga |
| `gpu-optics` | the GPU half with `optics` plus `pbr_optics_gpu` (the BRDF LUT texture) | prakash |
| `gpu-gltf` | the GPU half with `gltf` plus `gltf_model` (`load_model`) | bayan |
| `screenshot` | the GPU half plus `screenshot_selah` (capture, annotate, redact, clipboard) | selah, ranga |
| `drm` | the core plus `drm` | agnodrm |

**A glTF model from file to screen:** `sr_load_gltf_model` gives its pieces, places, materials and bones;
`SrMesh_new` or `SrMesh_new_skinned`, `SrTexture_*` and `SrModelMaterial_new` put them on the card. Each frame
`SrAnimationClip_sample` and `SrSkeleton_compute_joint_matrices_above` pose a skeleton,
`SrModelPipeline_update_figure_at` uploads it, `SrModelPipeline_render_shadows` and `SrModelPipeline_draw` draw it, and
the post-process pipeline makes a picture of it. `tests/gpu_model_pipeline.cyr`'s `mo_file_scene` is all of that in
code.

**A picture from a file to a surface:** `SrTexture_from_bytes` unpacks a PNG, JPEG, BMP or GIF into four bytes a texel.
`SrTexture_from_ktx2` (2.5) hands a KTX2 file's blocks over as they are, with all the smaller copies, which a sampler of
`GPU_FILTER_LINEAR` goes through smoothly as the surface gets farther away. Whether a picture holds colours or numbers
is in the KTX2 file, and a material sees by itself that a normal picture in BC5 has x and y alone. Colours and glow are
best in BC7 or, for drafts, BC1 and BC3; normals in BC5 or BC7; occlusion, roughness and metalness together in BC7 or
BC1; BC4, which has one number, does for occlusion alone. The function's comment says which files it refuses.

```cyrius ignore
var s = gpu_sampler_object_create(ctx, GPU_FILTER_LINEAR, GPU_ADDRESS_REPEAT, GPU_COMPARE_NONE);
var t, bumps = SrTexture_from_ktx2(ctx, bytes, len, s);    # owns s, also when it fails
if (is_ok(t) == 1) { store64(pictures + 16, bumps); }      # the third of SrModelMaterial_new's five
```

**Hair from rows to screen** (2.3): `SrHair_new` makes room for a head's rows of (x, y, z, breadth), `SrHair_update`
writes them anew in each frame. `SrHairPipeline_render_shadows` puts their shadows into the map the meshes' are in, with
`load_depth` 1, and `SrHairPipeline_draw_into_pass` draws them in the meshes' pass. The lights, the shadow pass or the
cascades and the sky are given to the hair pipeline as to the model pipeline, and its bind groups fit both. For smooth
edges the pass has four samples: `SrHdrFramebuffer_new_samples`, `SrDepthBuffer_new_samples`,
`SrModelPipeline_new_samples` and `SrHairPipeline_new` with 4. The head of `src/hair.cyr` says more.

**Shadows from near to far** (2.3): an `SrCascadedShadowMap`'s maps are rendered one after the other, each with its own
light matrix in the casters' slots; `SrModelPipeline_update_cascades` then has the surfaces read the first that reaches
them.

**Shadows of lamps** (2.4): an `SrShadowAtlas` is one map in tiles. For each light that moved or that something moved
in the light of, `sr_spot_light_matrix` or `SrPointShadowMap_new` say what it sees; that goes into the atlas
(`SrShadowAtlas_set_tile_matrix`, `_set_point_matrices`) and into the casters' slots, and
`SrModelPipeline_render_shadows_tile` draws one tile. `SrGpuLight_set_shadow_tile` tells the light where its first tile
is, `SrModelPipeline_update_atlas` gives the pipeline the atlas. Lights that stand among things that stand keep their
tiles from frame to frame. The head of `SrShadowAtlas` in `src/shadow.cyr` says more.

**What a frame needn't do** (2.4): `SrModelPipeline_sort` puts the draws nearest first, so that what is hidden isn't
shaded, and what is blended last. Where no order is right, `SrPrepass_draw` draws depths first.

**A frame with all of 2.6**, one sample in each pixel. The head of each module says more, and `sh_frame` in
`tests/gpu_show.cyr` and `wk_motion` in `tests/walk_scene.cyr` (for what moves) are it in code that runs:

```cyrius ignore
SrTaa_begin(taa, &view_proj, &seen);                         # `seen` into every camera of the frame
SrModelPipeline_render_shadows(p, ctx, map, draws, n, 0);    # as ever; ground casts as any draw does
SrNormalPipeline_render(np, ctx, &view, normals, depth, plain_draws, n);
SrGtao_update(ao, ctx, &projection, &look, frame);
SrGtao_render(ao, ctx, depth, normals);                      # SrModelPipeline_update_occlusion(p, ctx, its output): once
SrClouds_update(clouds, ctx, &weather);                      # SrModelPipeline_update_clouds(p, ctx, clouds): once
SrGroundPipeline_draw(ground, ctx, &params, &land, 1);       # clears; from here on params.clear_color 0, load_depth 1
SrModelPipeline_draw(p, ctx, &params, standing, m);          # what takes decals
SrDecalPipeline_draw(decals, ctx, &params, &camera);
SrModelPipeline_draw(p, ctx, &params, moving, k);            # what takes none
SrSkyPipeline_update(sky, ctx, &seen, &light, 0);
SrSkyPipeline_draw(sky, ctx, color, depth);
SrClouds_draw(clouds, ctx, color, depth, &camera);           # then what is blended
SrTaa_update_before(taa, ctx, slot, models_before, k);       # where `moving`, in slots from `slot` on, stood before
SrTaa_render_motion(taa, ctx, depth, moving, k, 0, 0);
SrTaa_resolve(taa, ctx, hdr, depth);                         # SrTaa_output(taa) is the post-processing's input: once
```

**What a surface mirrors:** `SrEnvironmentMap_prefiltered` and `SrEnvironmentMap_irradiance`, made once from an
environment, are the two maps of `SrIblBindGroup_new`.

**The last step of a frame**, `SrPostProcessPipeline`: exposure, bloom, the tone map, then the colour grading
(`SrColorGrading`), which works on the colours as the target keeps them, encoded ones for an sRGB format.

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
