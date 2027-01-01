# Security Policy

## Scope

Soorat 2 is a rendering library written in Cyrius: sprites, PBR meshes, shadows, image-based lighting, skeletal
animation, post-processing and scientific visualisation, drawn through mabda's GPU layer. It parses untrusted data in a
few places (glTF models and JSON, encoded images, simulation data handed over by sibling libraries) and drives the GPU
through mabda, which reports a refused call as an error code rather than aborting the process.

## Attack Surface

| Area | Risk | Mitigation |
|------|------|------------|
| glTF loading (opt-in) | Malformed documents, buffers, accessors and indices; small documents that describe huge data | Checked against the glTF 2.0 specification's validity rules (`src/gltf_check.cyr`); an invalid asset is refused whole, never partly loaded; every buffer-view and accessor range bounds-checked without overflow; accessor data read in place, at most 2^28 components a document, and gone over once for a question however many things name it; the work and the memory that a file asks for limited by its size (2.4.2: about a second and 512 MiB a megabyte at the worst), past which it is refused; the output from the caller's allocator, which can be capped lower for untrusted assets |
| JSON (opt-in) | Malformed or hostile documents | bayan's parser with soorat's field checks; invalid UTF-8 and lone surrogates refused |
| Image decoding | Decompression bombs, oversized textures | chitra decodes within a budget (at most 16,777,216 pixels) through a freeing allocator; dimensions checked against the device's limit (at most 8192) before upload |
| Compressed pictures (KTX2) | Headers and level tables that lie, files cut short, sizes the card doesn't have, floats that aren't numbers | Nothing is unpacked: the blocks go to the card as they are, so a file asks for at most twice what it holds (packed ones are refused, unless the program gives mabda a decoder). mabda checks every length and offset without overflow before it makes a texture; soorat takes BC1, BC3, BC4, BC5 and BC7 alone, which hold no floats, and no layers, faces or sides past the device's limit; fuzzed on a card of paper in CI and on a real one (2.5.0). For several files as layers of one texture soorat checks header and levels itself, by the same rules, and takes only pictures that are as wide as high and files that are alike (2.6.0) |
| Visualisation data | Grid headers larger than their data, NaN and infinite samples | Grids must be backed by their data (checked products); non-finite samples map to neutral colours; segment counts clamped |
| GPU resources | Zero-size textures or buffers, dispatch limits, refused calls | Sizes clamped or refused before mabda is called; mabda's refusals come back as `SR_ERR_*` codes with mabda's reason on its error channel |
| Windows | The application's Wayland handles | soorat takes the `wl_display` and `wl_surface` the application owns and never dereferences them itself; mabda passes them to wgpu |
| Screenshot / clipboard (opt-in) | File and clipboard I/O | The `screenshot` profile; the caller supplies paths |
| DRM queries (opt-in) | Kernel ioctls | The `drm` profile, through agnodrm: read-only queries, on Linux; an empty answer or an error elsewhere; each device closed before the call returns |
| Dependencies | Supply-chain compromise | Every dependency pinned by tag and commit in `cyrius.lock` (`cyrius deps --locked` in CI) and hashed per file; `cyrius audit` in CI |

See `docs/development/threat-model.md` for details.

## Supported Versions

| Version | Supported |
|---------|-----------|
| 2.1.x (Cyrius) | Yes |
| 2.0.x (Cyrius) | Yes |
| 1.x (Rust) | No: frozen at 1.2.0; migrate with `docs/guides/migration-2.0.md` |

## Reporting

- Contact: **security@agnos.dev**
- Do not open public issues for security vulnerabilities
- 48-hour acknowledgement SLA
- 90-day coordinated disclosure
