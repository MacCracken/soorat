# Migrating from soorat 1.2 (Rust) to 2.0 (Cyrius)

soorat 2.0.0 is the Rust crate (1.2.0) ported to Cyrius. It renders the same things with the same WGSL shaders, but
the API is a Cyrius library's. This guide is for the crate's consumers (kiran, salai, joshua). It goes from the change
that touches every program to the ones that touch few. The decisions behind each are in
[ADR 0002](../adr/0002-port-api-divergences.md) (one row per divergence) and [ADR 0003](../adr/0003-correctness-is-the-oracle.md).

## 1. The application owns the window and the GPU

In 1.2, `Window::new` made a GPU context and a winit window, and `run(config, init, frame)` drove the event loop. In
2.0 soorat owns neither (the port plan's D5):

- **The GPU context is mabda's.** The program links with mabda's wgpu launcher, which calls the program's
  `mabda_main(fn_table, preinit)`. The program gets a context with `gpu_context_from_preinit(preinit)` and passes it
  (`ctx`) to every soorat call that touches the GPU, where 1.2 took a `&wgpu::Device` and a `&wgpu::Queue`.
- **The window is the application's.** The program opens a Wayland window itself and hands soorat its `wl_display` and
  `wl_surface`, with the surface's size in pixels:
  `SrWindow_new_with_gpu(ctx, wl_display, wl_surface, width, height, &config)` is `Window::new_with_gpu`.
  For tests and examples, mabda ships a small Wayland client as a support bundle, `dist/mabda-wlclient.cyr`.
- **The loop is the application's.** Each frame: `SrWindow_current_texture(window)` for the frame (a mabda texture
  object), draw into it, `gpu_surface_present(ctx, surface)` (where 1.2 called `SurfaceTexture::present`), then pump
  the window's events. A new size from the compositor is `SrWindow_resize(window, w, h)`, as winit's `Resized` was.
  `SrWindow_drop(window)` releases the window's surface; the context stays the application's.
- **Several windows** share one context, each with a surface of its own (mabda 4.5.1).
- **Not carried:** `Window::new`, `run`, `Window::winit_window`, `request_redraw` and `WindowConfig.fullscreen`
  (a window property the application sets).

`examples/basic.cyr` is Rust's `examples/basic.rs` ported this way: it opens a window, draws a 5 × 5 sprite grid every
frame and exits when the window closes. Build and run it from a Wayland session with
`sh scripts/gpu_test.sh --example basic`. The frame loop in outline (not compiled here; see the example):

```cyr
var t, win = SrWindow_new_with_gpu(ctx, wlc_display(), wlc_window_surface(wl), w, h, &config);
while (wlc_window_closed(wl) == 0) {
    var ft, frame = SrWindow_current_texture(win);
    if (is_ok(ft) == 1) {
        SrSpritePipeline_draw(pipeline, ctx, frame, batch, bind_group, SR_COLOR_CORNFLOWER_BLUE, &stats);
        gpu_surface_present(ctx, load64(win + 8));      # the window's surface
    }
    wlc_pump();
}
SrWindow_drop(win);
```

## 2. GPU types are mabda's

wgpu types no longer appear in the API. A device and queue are the mabda context; a texture format is a
`MABDA_TEXFMT_*` id (`MABDA_TEXFMT_BGRA8_SRGB` for `wgpu::TextureFormat::Bgra8UnormSrgb`); textures, buffers, bind
groups, render targets and passes are mabda's objects. Where 1.2 wrapped a wgpu type of its own and mabda already has
one (an instance buffer, a cube texture, the profiler), 2.0 uses mabda's (ADR 0002 #2, #3). Errors from mabda come back
as `SR_ERR_*` codes, with mabda's message in `gpu_last_error_message()`.

## 3. Names and calling conventions

- **Names.** A type `Foo` is `SrFoo`, its method `Foo::bar` is `SrFoo_bar(self, …)`, a free function `bar` is
  `sr_bar`, a constant `BAR` is `SR_BAR`, and an error variant is `SR_ERR_*` (`RenderError::SurfaceConfig` is
  `SR_ERR_SURFACE_CONFIG`).
- **Results.** A fallible call returns a value-form `Result`: `var t, v = SrFoo_new(…); if (is_ok(t) == 1) { … }`.
  The error is a code; 1.2's message strings aren't carried.
- **Records.** A struct the caller owns is written to an `out` pointer the caller supplies. Records soorat allocates
  are freed with their `_drop` function. Arrays a call returns come from an allocator the caller passes (`a`), so a
  frame arena can hold them.
- **Floats.** `f32` values are passed as their IEEE 754 bits in an `i64`: `0x3F800000` is 1.0.

A colour, as bytes (runs as written):

```cyrius
var c: u8[16];
SrColor_from_hex(0xFF8000FF, &c);           # Color::from_hex
var px: u8[4];
SrColor_to_rgba8(&c, &px);                  # Color::to_rgba8
if (load8(&px) != 255 || load8(&px + 1) != 128 || load8(&px + 3) != 255) { return 1; }
```

A sprite batch to vertices, its arrays in the caller's allocator:

```cyrius
var a = arena_allocator_growable(4096);
var b = SrSpriteBatch_new();
var s: u8[68];                              # an SrSprite
SrSprite_new(0x41200000, 0x41200000, 0x42800000, 0x42800000, &s);   # Sprite::new(10.0, 10.0, 64.0, 64.0)
SrSpriteBatch_push(b, &s);
var q: u8[32];                              # vertices, their count, indices, their count
sr_batch_to_vertices(b, a, &q);             # batch_to_vertices
if (load64(&q + 8) != 4 || load64(&q + 24) != 6) { return 1; }
SrSpriteBatch_drop(b);
```

A window configuration:

```cyrius
var cfg: u8[48];
SrWindowConfig_new("Game", 4, 1920, 1080, &cfg);       # WindowConfig::new("Game", 1920, 1080)
if (SrWindowConfig_aspect_ratio(&cfg) != 0x3FE38E39) { return 1; }   # 16/9, rounded once to f32
```

## 4. Cargo features are bundle profiles

Each optional feature is a bundle a consumer vendors with `cyrius deps` and includes. The core, `dist/soorat.cyr`,
needs no GPU.

| 1.2 feature | 2.0 bundle | Brings |
|---|---|---|
| (default) | `soorat.cyr` | the CPU half: colours, maths, sprites, text, UI, debug geometry, lights, shadows' and animation's maths, terrain, LOD, the render graph, `WindowConfig` |
| `optics` | `soorat-optics.cyr` | prakash: colour from temperature and wavelength |
| `serde` | `soorat-serde.cyr` | JSON for `Color` and `WindowConfig` (bayan) |
| `gltf` | `soorat-gltf.cyr` | the glTF 2.0 loaders (bayan) |
| `physics-debug` | `soorat-physics-debug.cyr` | collider wireframes (impetus) |
| `acoustics`, `thermo`, `fluids`, `em` | `soorat-acoustics.cyr`, `soorat-thermo.cyr`, `soorat-fluids.cyr`, `soorat-em.cyr` (2.2.0) | goonj, ushma, pravash, bijli visualisations |
| the GPU half | `soorat-gpu.cyr` | mabda and chitra: pipelines, textures, shadows, IBL, post-processing, particles, screenshots, `SrWindow` |
| | `soorat-ranga.cyr`, `soorat-gpu-optics.cyr`, `soorat-gpu-gltf.cyr`, `soorat-screenshot.cyr` | the GPU half with ranga, with optics (the BRDF LUT), with glTF (`load_model`), with selah (screenshot capture and annotation) |
| `drm` | `soorat-drm.cyr` | agnodrm: card and render-node lists, driver version, connectors, PRIME (off Linux the card and node lists are empty, PRIME is unsupported, and the others are an error) |

Since 2.1.0 `ranga` and `screenshot` share a compile with `acoustics` and `thermo`; in 2.0 ranga's colour functions
clashed with hisab's. `acoustics` with `fluids` compiles with a warning (both dependencies define `logging_init`).

## 5. What is not carried, or comes later

- **`egui_bridge`**: Cyrius has no egui.
- **`em_render`** (bijli's visualisations) came in 2.2.0. Everything of it lies on the ground, the simulation's (x, y, z)
  at the world's (x, z, y): 1.2's arrows, field lines and charges stood upright.
- **drm's connector and render-node queries** came in 2.1.0 (`sr_list_connectors`, `sr_list_render_nodes`).
- **The `oracle` module**: 1.2's internal test hooks.

## 6. Values that differ from 1.2, on purpose

2.0 returns the correct value where 1.2 was off: its oracle is the mathematics and the specifications, not Rust's
outputs (ADR 0003). Expect differences in the last bits of some results:
- **Correctly rounded arithmetic.** Matrix maths, colour conversions, `lerp`, the window's aspect ratio, sRGB and HDR
  conversions and the scientific visualisations are each computed exactly and rounded once. 1.2 was up to a few ulps
  off on many inputs (ADR 0002 #32–#62 list each module's numbers).
- **glTF** follows the glTF 2.0 specification strictly: an invalid asset is refused rather than partly loaded, and
  CUBICSPLINE animation plays back as the specification's cubic Hermite spline (1.2 dropped the tangents).
- **Text** decodes UTF-8 itself: a malformed byte is one U+FFFD.
- **Images** decode through chitra, up to 16,777,216 pixels.

## 7. New in 2.0

- **Several meshes in one pass, each with its own model** (ADR 0002 #7): `SrMeshPipeline_update_camera_at` and
  `SrMeshPipeline_draw_into_pass_at`, and the shadow pass's `SrShadowPipeline_update_uniforms_at` and
  `SrShadowPipeline_render_slots`, through 64 per-draw slots. The 1.2 calls use slot 0 and behave as before.
- **Keeping the depth buffer between draws** (ADR 0002 #8): `SrMeshDrawParams.load_depth` = 1. A zeroed record clears
  depth as 1.2 always did.

## 8. Logging

1.2 emitted `tracing` events. 2.0 emits the same events through sakshi, as `soorat::<module>: <message>` at the same
level. The events' fields are left out for now.
