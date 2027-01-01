# tests/data/

Inputs for the GPU programs that are not golden rows.

- `model_textured.gltf`: `tests/golden/gltf/spec_text_data_uri_image.gltf` (gen_gltf.py's valid quad with one
  material) with its image replaced by a decodable 2 × 1 PNG, opaque red then blue at alpha 128, the bytes
  tests/gpu_texture.cyr decodes. tests/gpu_model.cyr loads it with `sr_load_model`. It is valid glTF 2.0: the strict
  loader (src/gltf_check.cyr) accepts it.
- `model_external_image.gltf`: the same with its image in an external file (`texture.png`, absent), which the
  loader leaves as an empty slot: `sr_load_model` gives it a white pixel, as Rust's `load_model` does.
- `ktx2/`: nine small KTX2 files of hada's, 16 × 16 or 4 × 4 texels with every level, in each format that it writes, and
  `expected.txt`, the texels of every level as ImageMagick and ffmpeg unpacked them, which have nothing to do with hada,
  mabda or soorat. `make.py` made both (it needs hada; nothing here runs it). tests/ktx2_files.cyr reads them for
  `ktx2.tcyr`, `ktx2.fcyr`, `gpu_ktx2.cyr` and `gpu_model_pipeline.cyr`, and scripts/oracle/gen_model.py the two domes.
