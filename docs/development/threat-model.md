# Threat Model

> **2.0.0.** Written for the Rust crate (1.2.0); the inputs and risks below still hold, the mechanisms changed. Cyrius
> has no panics: a GPU call mabda refuses comes back as an error code (mabda records wgpu's validation errors rather
> than aborting), glTF assets are checked against the specification and refused whole when invalid, and images decode
> through chitra within a budget. `SECURITY.md` has 2.0's table.
>
> **2.0.1.** The first audit of the port ([2026-12-04-2.0.1-audit.md](../audit/2026-12-04-2.0.1-audit.md)) found
> the Cyrius mechanisms' own failure modes:
> - glTF bounds sums that wrapped past 2^63;
> - documents a few hundred bytes long that demanded gigabytes, or time quadratic in their node count;
> - image decodes that never freed;
> - size products of caller-given counts that wrapped before an allocation.
>
> All are fixed, with regression tests. Accessor data is read in place, under a limit of 2^28 components a
> document; the loader's output comes from the caller's allocator, which should be capped for untrusted assets.
>
> **2.1.0.** JSON and glTF documents may nest 1,024 deep (128 before), which took up to 1 MiB of stack when measured. A
> repeated key or an integer outside i64 in a member the reader ignores no longer refuses a document. A raw control byte
> or bytes that aren't UTF-8 in any string now refuse a JSON document, as they did a glTF one. What the JSON reader, the
> glTF loaders and the skeleton functions keep between calls is static or on the freelist, so an application that
> allocates inside a scope of its own can't take it away.
>
> **2.1.1.** Up to 2.1.0 a glTF file with 8- or 16-bit indices, a valid one too, made the loader read past the end of
> their block: a crash where that memory ended, and never a wrong value. Each index is now read at its own width.
>
> **2.1.2.** Without memory the exact numbers behind joints and glTF matrices read address 0, or gave a wrong rotation;
> they fail as their callers say now. `sr_load_gltf_model` multiplies nodes by their meshes' primitives, so a small
> document can ask for many pieces (96 bytes each): it takes them from the caller's allocator, which should have a cap.
> Its places are exact, and nested matrices of far-apart numbers make exact numbers long: siblings share them, and the
> work is limited by the file's size, about 3 s a megabyte at the worst on the dev box.
>
> **2.4.1.** The glTF check went over an accessor, a skin's joints or a scene anew for everything that names it, so that
> a file of a few kilobytes could take minutes. It goes over each once for a question now. **What is left:** primitives
> that combine the same few `JOINTS_n` and `WEIGHTS_n` accessors in different ways, each of which is checked over all
> vertices (29 KB with 400 combinations of 262,144 vertices: 12 s on the dev box; a megabyte could take minutes), and the
> 2^28 components that a document may have at all, which 370 bytes can ask for (10 s). Only a lower limit would end both.
>
> **2.4.2.** It has that limit, the check and the loaders together: what they do for a file is counted, and a file that
> asks for more than its size allows is refused ("it asks for more work than its size allows"). It may ask for 2^20, and
> 64 more for each of its bytes, where one is a component looked at for one question, 8 bytes of memory made, or about as
> much exact arithmetic (`src/gltf.cyr`, `_sr_gl_spend`; ADR 0002 #62). So **a file takes about a second for each
> megabyte at the most, and some 20 ms besides**, and takes at most 8 MiB and 512 times its size from the caller's
> allocator. A caller still sets its own cap on a file's size, and on that memory if half a gigabyte for a megabyte is
> too much. The search for such files found more than 2.4.1 had named, all ended by this: many accessors over one list of
> sparse indices, pictures on views over the same bytes, channels on one sampler, a joint of many skins, normals and
> matrices that need exact arithmetic (one matrix, 130 bytes, could take 0.1 s), an object of 100,000 members that glTF
> doesn't know, and a number of 500,000 digits, whose object many others name.
> **What is left:** a JSON number of 20 digits that lies halfway between two doubles takes some 40 µs in cyrius' stdlib
> (`_f64p_exact`), and a file with a repeated key is read twice: a megabyte of such numbers takes 1.5 to 3 s before
> anything is counted.
>
> **2.5.0.** A new kind of file from outside: KTX2 pictures (`SrTexture_from_ktx2`). Nothing in them is unpacked, so there
> is no decoder to attack, and hardly anything grows: the blocks that go to the card are in the file. (Levels may lie on
> the same bytes, which makes at most twice the file.) mabda's loader checks the header and where each level lies before
> it makes a texture. Of what it loads soorat takes only pictures of BC1, BC3, BC4, BC5 and BC7, whose numbers are all
> from 0 to 1: a NaN in a file of floats would get into the frame, and bloom would spread it. A file that mabda refuses
> leaves 16 bytes of the global heap behind, its record of the reason, and nothing else. Tried with files cut off at every
> length, with their last byte at the end of readable memory, with 2 million damaged ones on a card of paper, and with
> 20,000 on a real one.
> **What is left:** a program that gives mabda a decoder for packed KTX2 files (`gpu_ktx2_set_zstd_decoder`,
> `_zlib_decoder`) lets a small file ask for as much as the largest picture takes, 8192 × 8192 with all its
> levels, 86 MiB: soorat sets no decoder, and without one such files are refused. And a card that runs out of memory says
> so only later (`gpu_error_take`), as for every texture.
>
> **2.6.0.** The same files as layers of one texture (`SrTextureLayers_from_ktx2`, up to six). mabda copies no blocks into
> layers by itself, so soorat reads the header and the level table of these (`_sr_tl_file` in `src/layers.cyr`), and it
> takes fewer files than above: the same five kinds of blocks, as wide as they are high, nothing packed, one layer and one
> face, and all files of a texture alike in format, size and number of levels. Every offset and length is held against the
> file's without overflow, and a level's length has to be the one its size gives, before anything is made. Tried with files cut off at every length at the end of readable memory, with headers that lie, and with 40,000
> damaged ones (tests/ktx2.fcyr), of which it took none that `SrTexture_from_ktx2` refuses. Nothing else of 2.6.0 reads a file. A decal
> with a number that isn't finite is left out; the numbers of materials, ground and clouds are the program's to look after,
> as they were. Temporal anti-aliasing would keep a NaN that a pixel once had for ever: its shader takes none into the
> history.

Soorat runs inside games, editors and visualization tools that load content
they did not author. The relevant failure modes are crashes (panics, wgpu
validation errors, which panic by default), unbounded allocation, and silent
corruption (NaN geometry, out-of-bounds GPU reads).

## Untrusted inputs

### glTF models (`gltf_loader`, `animation`)

- Parsed with `gltf::Gltf::from_slice`, which validates index references.
- Only embedded data is read (GLB BIN chunk, buffer-view images); external
  URIs are never fetched.
- Image buffer-view ranges use checked addition and `get()`; invalid ranges
  produce an empty slot (white fallback texture).
- Primitives are skipped unless they are triangle lists with positions and all
  indices `< vertex_count`, which prevents out-of-bounds vertex fetches on the GPU.
- Animation channels that target nodes outside the skin are dropped (previously
  they animated joint 0). Joint hierarchies may be unsorted or cyclic; cycles
  are broken, never looped.
- Residual risk: the `gltf` crate itself has debug-build arithmetic panics on
  some malformed accessors (see dependency-watch).

### Images (`texture`)

- Decoded by `image::load_from_memory` (default allocation limits apply).
- Dimensions are validated against the device's `max_texture_dimension_2d`
  before `create_texture`, and buffer sizes are overflow-checked.

### Simulation data (`acoustic_render`, `em_render`, `thermo_render`, `fluid_render`)

These structs are `Deserialize` with public fields, so headers can disagree
with their data.

- A grid must be fully backed by its data (`product(dims) <= len`, overflow-checked)
  or nothing is generated. Output size therefore stays proportional to input size.
- NaN/±inf samples map to neutral colors and finite positions; normalization
  ignores non-finite values.
- Tessellation counts are clamped (1024 segments), and quad counts are kept
  within `u32` index range.
- Stored maxima (`max_magnitude`, `max_gain`) are re-measured when unusable, and
  arrow lengths are clamped.

## GPU resource limits

- Zero-size textures are clamped to 1×1 (`DepthBuffer`, `HdrFramebuffer`,
  `ShadowMap`, `ShadowAtlas`); zero-size environment maps are rejected.
- Particle capacity is clamped to `1..=MAX_PARTICLES` (dispatch limit), and the
  live count is clamped to capacity before dispatch and readback.
- Sprite draws are limited to the u16 index range (`MAX_SPRITES_PER_BATCH`).

## Out of scope

- Shader-level denial of service (very large draw counts or resolutions chosen by the host).
- `screenshot` file paths and clipboard (the caller chooses them).
- `drm` ioctls (read-only, via agnodrm).
