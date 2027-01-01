# A KTX2 file as a picture of a material

**Status:** ✅ **RESOLVED** in 2.5.0 (2026-12-31). See Resolution at the end.
**Placement:** unpinned. `src/texture.cyr`, `src/model_pipeline.cyr`, `shaders/model.wgsl`.
**Discovered:** 2026-12-31, hada 0.6.0 (phase 8.2, its request T4).
**Severity:** Medium: a gap. Textures are four times as large on the card as they need to be, and have no smaller copies, so they flicker in the distance.
**Affects:** soorat 2.4.1 (tag `2.4.1`).
**Needed by:** hada 0.6.0 and kiran, whose surfaces are to show hada's files.

## Summary

hada turns images into KTX2 files: compressed blocks that the card reads directly (BC1 to BC7), with every mipmap. mabda loads them (`gpu_texture_load_ktx2`). soorat has no way to make an `SrTexture` of one: `SrTexture_from_bytes` reads PNG, JPEG, BMP and GIF, and everything becomes RGBA8 with one level.

Two things are missing, and both are small. They were tried in copies of 2.4.1's `soorat-gpu-gltf.cyr` and of kiran 2.0.0's bundles, and soorat's own code is as it was.

## 1. `SrTexture_from_ktx2`

```cyrius ignore
# A texture from the len bytes of a KTX2 file at bytes, with sampler (owned): its blocks go to the card as they are, with
# every level that the file has, and whether they are sRGB-encoded colour is what the file says. Ok(an SrTexture) or
# Err(SR_ERR_TEXTURE) for a file that mabda refuses, for several layers or faces, or a side past the device's limit; on
# an Err the sampler is released.
fn SrTexture_from_ktx2(ctx, bytes, len, sampler): Result {
    var tex = 0;
    var side = _sr_max_texture_side(ctx);
    var t = fl_alloc(sizeof(SrTexture));
    if (t != 0 && len >= 80 && load32(bytes + 32) <= 1 && load32(bytes + 36) == 1 && load32(bytes + 20) <= side
      && load32(bytes + 24) <= side) { tex = gpu_texture_load_ktx2(ctx, bytes, len); }
    if (tex == 0) {
        if (t != 0) { fl_free(t); }
        if (sampler != 0) { gpu_sampler_object_release(ctx, sampler); }
        return Err(SR_ERR_TEXTURE);
    }
    store64(t, tex);
    store64(t + 8, sampler);
    store64(t + 16, gpu_texture_width(ctx, tex));
    store64(t + 24, gpu_texture_height(ctx, tex));
    return Ok(t);
}
```

- **The file says whether it holds colours** (its VkFormat has sRGB or not), so there is no second function for linear data.
- **Layers and faces** are refused here, as a cube or an array can't be bound where the pipelines expect `texture_2d`. mabda checks all else, before it makes a texture.
- **A sampler with `GPU_FILTER_LINEAR`** also blends between the levels, so nothing else is needed for mipmaps.
- `SrTexture_bind_group`, `SrTextureCache_insert` and `SrModelMaterial_new` take the result as they are.

## 2. The third part of a normal in BC5

BC5 keeps two channels, x and y of a direction, and is what hada makes normal maps of: 50.5 dB against 42.4 in BC7. The card gives 0 for blue. `turned` in `model.wgsl` reads that as z = −1, so the surface faces away from every light and is nearly black.

z follows from the other two, as a direction has length 1. `SrModelMaterial_new` can see from the texture that it has to be worked out, so no caller has to say anything:

```cyrius ignore
# In SrModelMaterial_new: has_normal is 2 for a picture that has x and y only.
var bumps = load64(pictures + 16);
if (bumps != 0) { store64(m + 32, 1 + (gpu_texture_format(ctx, load64(bumps)) == MABDA_TEXFMT_BC5)); }
# In _sr_mm_fill:
store32(out + 52, load64(m + 32));
```

```wgsl
// In MaterialUniforms, in the place of _pad0 (and in SrModelMaterialUniforms, offset 52):
    normal_parts: u32,

// In turned, in the place of `let m = …`:
    var arrow = texel * 2.0 - 1.0;
    if material.normal_parts == 2u {
        arrow.z = sqrt(max(1.0 - dot(arrow.xy, arrow.xy), 0.0));
    }
    let m = arrow * vec3<f32>(material.normal_scale, material.normal_scale, 1.0);
```

`fs_normal`, for the SSAO, goes through `turned` as well.

**Without the number in the material** it could be `if texel.b == 0.0`: no right normal map has z = −1. That is one line in the shader and nothing else, but it also changes how a broken picture is drawn, and hides the rule from whoever reads the material.

## Which formats

| VkFormat | Blocks | For |
|---|---|---|
| 131, 132 | BC1, linear and sRGB | drafts: solid colours; occlusion, roughness and metalness |
| 137, 138 | BC3 | drafts: colours with transparency |
| 139 | BC4 | one number, in red: occlusion alone. Metalness and roughness alone don't work, as the shader reads them from blue and green |
| 141 | BC5 | normals |
| 145, 146 | BC7, linear and sRGB | colours and glow; occlusion, roughness and metalness in one; also normals, with all three parts |

Since 0.6.0 hada's files of solid colours have `KTXswizzle` = `rgb1`. mabda passes over it, and nothing needs to be done: opacity only counts where the alpha mode says so.

**Not asked for:** KTX2 in glTF files. glTF has no extension for BC blocks in KTX2, only for Basis Universal, which hada doesn't write.

## How it looked

A board of 1 m in a frame of 512 × 512, with a low sun, drawn by kiran 2.0.0's renderer on a Radeon through wgpu; images of 512 × 512, so that the smaller copies hardly count. How far each frame is from the one with PNG pictures, in bytes of a channel:

| | Stone: mean | most | Oak: mean | most |
|---|---:|---:|---:|---:|
| all three as KTX2, with both changes | 0.5 | 21 | 0.4 | 5 |
| only the normals, BC5, with both changes | 0.3 | 21 | 0.1 | 2 |
| only the normals, BC7 | 0.8 | 27 | 0.5 | 11 |
| BC5 with today's shader | 135.6 | 197 | 118.0 | 175 |
| no normals at all | 18.3 | 172 | 0.7 | 15 |

## To test against

[tests/data/ktx2/](../../../../tests/data/ktx2/) (they came in a folder beside this issue) has nine small files of hada's, 16 × 16 or 4 × 4 with every level, and in `expected.txt` the texels of every level. They were unpacked by ImageMagick and ffmpeg, not by hada or mabda; `make.py` says how. mabda's own unpacking is the same for BC7, and apart by 1 for BC1, BC3 and BC5 and by 2 for BC4, where the specification leaves the values in between open. So is a card's: on a Radeon and with Mesa's software driver up to 3 in BC1 and BC3, 2 in BC4 and BC5, and 1 in BC7 have been seen.

- **`slope-bc5.ktx2`** has the direction (0.6, 0, 0.8) everywhere, in bytes 204 and 128: exact for a lit case of `gen_model.py`. z is √(1 − x² − y²) from these two bytes, 0.79999; the picture with all three parts would say 230, which is 0.8039.
- **`dome-bc5.ktx2` and `dome-bc7.ktx2`** are the same half ball with and without the third part: drawn, they are to agree.
- **`leaf-*.ktx2`** has transparency, for the alpha modes.
- **Refused** have to be: a file cut off at any length, one with `layerCount` 2 or `faceCount` 6, and one of no BC format on a card without them.

## Limits

- **Native AMD and mipmaps.** On mabda's native AMD backend a KTX2 file with several levels is loaded but can't be bound (its roadmap: "Native sampleable mip chains"). On wgpu it works. mabda says that wgpu on AMD will go one day; by then this has to be there.
- **Cards without BC** are refused by mabda with its reason, and soorat has nothing to add.

## Resolution

2.5.0 has both, close to the code above; ADR 0002 #103.

- **`SrTexture_from_ktx2(ctx, bytes, len, sampler)`** as proposed. Besides, it takes no bytes at all (0) for an answer, and
  the size comes from the file's header. And it takes the formats of the table above and BC1 with transparency (133, 134),
  and no other that mabda loads: a NaN in a file of floats would get into the frame. What is refused, and by whom:

  | | |
  |---|---|
  | fewer than 80 bytes, another format, several layers or faces, a side past the device's limit | soorat, before mabda sees it |
  | cut off anywhere, no KTX2, a card without blocks, levels that lie, a volume | mabda, before it makes a texture; `gpu_last_error_message` has its reason |
  | blocks for a picture whose sides aren't multiples of 4 | WebGPU, and mabda hands it on as a refusal |

- **Normals in BC5**: the number in the material, not a look at blue. The word is the pipeline's
  (`SrModelMaterialUniforms._normal_parts`), and a caller never sets it. It adds 9 instructions to the surface shader's
  1,602 on the Radeon and no register, whether a material has such a picture or not. `fs_normal` goes the same
  way. No other shader that a pipeline has reads a normal picture.
- **Solid colours in BC1** whose blocks use black as their fourth colour: mabda refuses those (vkFormat 131 and 132),
  as it would show that black as transparent. None of the nine files has any.
- **Packed files** (Zstandard, ZLIB) are refused too, unless the program gives mabda a decoder, and `KTXorientation` isn't
  read: the first row is the top one.

**On mabda's native AMD backend** (tried with the nine files on the Radeon) they load, and then no bind group can be made
with them, so `SrTexture_bind_group` gives 0, and `SrTextureCache_insert` and `SrModelMaterial_new` their errors. That
is so for any texture there yet, as is the refusal of the pipelines: nothing of soorat's draws there until its shaders
run there (ledger L7). By then mabda has to have levels that can be bound.

**Tested** with the nine files, which are in [tests/data/ktx2](../../../../tests/data/ktx2/) now: `tests/ktx2.tcyr` on a
card of paper, so in CI and on every platform; `tests/gpu_ktx2.cyr` on the Radeon, with every level of every file texel by
texel, the domes, the leaves by all three alpha modes and as shadows, and 20,000 damaged files; `slope-bc5` in
`tests/gpu_model_pipeline.cyr`, by `gen_model.py`; and `tests/ktx2.fcyr`.
