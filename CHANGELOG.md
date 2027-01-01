# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.6.0] - 2027-01-01

A level has a sky behind it now, and holds still when one walks: edges, leaves and hair are smooth with one look into
each pixel. Corners have their soft shade, the ground has four materials, pictures lie on whatever is there, and clouds
drift over all of it and darken the land. kiran asked for the last three. **No signature changes, and who uses none of it
gets the pictures of 2.5.0, bit for bit** (six frames of a walk at 1080p, with shadows and hair, drawn by both). The
toolchain and the dependency versions are 2.5.0's.

### Added
- **sky** — `SrSkyPipeline` draws the environment that surfaces mirror where nothing else is, infinitely far away, with one
  or four samples in each pixel (ADR 0002 #104): `SrSkyPipeline_set_environment`, `_update`, `_draw` or
  `_draw_into_pass`.
- **taa** — **temporal anti-aliasing** (`SrTaa`, ADR 0002 #105): each frame looks at the world from a part of a pixel
  beside the last one, and the mean of the last 16 is shown.
  - `SrTaa_begin` takes the camera's matrix and gives the one to draw with. What stands still needs nothing else. What
    moves by itself is drawn once more by `SrTaa_render_motion`, with the models it had before
    (`SrTaa_update_before`), the bones (`SrTaa_update_figure_before`) and hair (`SrTaa_follow_hair`, once, and
    `SrTaa_update_hair_before`).
    `SrTaa_resolve` makes the finished picture, `SrTaa_output`, an `SrHdrFramebuffer` that stays the same one.
  - What was hidden and comes to light begins anew, what has changed its colour is let go, and after a cut
    `SrTaa_forget`. A wire thinner than a pixel keeps its light while the camera stands still, about half of it while it
    turns, and little while it walks past. What is there for single frames only, over and over, as a light that flashes,
    can't be told from such a wire: a quarter of it lasts on.
  - `sr_jitter`, `sr_jittered`, `sr_reprojection` and `sr_depth_scale` (**jitter**, in the core) are the mathematics of
    it, for a pass of somebody's own. `SrHairPipeline_set_frame` moves the pattern of thin hairs on, which `SrTaa_begin`
    does by itself.
- **gtao** — **ambient occlusion from the horizons around each pixel** (`SrGtao`, `SrGtaoLook`, ADR 0002 #106), from the
  normals and depths that `SrNormalPipeline` draws. `SrModelPipeline_update_occlusion` has the surfaces take it. It is
  meant to take SSAO's place, which stays as it is until a major version.
- **normal_pipeline** — `SrNormalPipeline_render_more` draws onto what is there: for more draws than there are slots.
- **decal** — **pictures on whatever is there** (`SrDecalPipeline`, `SrDecal`, ADR 0002 #107; issue,
  [archived](docs/development/issues/archived/2026-12-31-decals.md)): bullet holes, footprints, puddles, posters. Each is a
  box in the world with a part of a picture: a colour, bumps, roughness, or any of them alone; as strong as one likes, and
  hundreds in one draw. They lie on what is drawn before them and not on what comes after, so nobody carries a bullet
  hole along.
- **ground** — **ground of four materials** (`SrGroundPipeline`, `SrGroundMaterial`, `SrGroundUniforms`, ADR 0002 #108;
  issue, [archived](docs/development/issues/archived/2026-12-31-ground-of-several-materials.md)), mixed by a picture of
  weights, and by heights, so that sand fills the gaps between stones first; each repeats after a width in metres of its
  own; in the lights, shadows and ambient light of the models.
- **layers** — `SrTextureLayers`: up to six pictures of one size in one texture, with all their smaller copies, from
  KTX2 files (`_from_ktx2`) or from texels (`_from_rgba`).
- **texture** — `SrTexture_write_rect` writes a part of a texture, for an editor that paints the ground's weights.
- **clouds** — **clouds with depth, and their shadow on the land** (`SrClouds`, `SrCloudUniforms`, `SrCloudNoise`, ADR
  0002 #109; issue, [archived](docs/development/issues/archived/2026-12-31-clouds-with-depth.md)): a map of how much of the
  sky they cover, a base and a top, one of five shapes, a noise for their edges, the wind, the sun and the sky, all handed
  in. How dense they are at a point and how much sun they let through is the formula of badal 2.3.0, in the picture as in
  a game that works it out on the processor. `SrModelPipeline_update_clouds` and `SrHairPipeline_update_clouds` put
  surfaces, ground, decals and hair in their shadow.

### Changed
- `SrHair`, `SrHairPipeline` and `SrModelPipeline` are longer: what is new comes after what there was, so a program only
  has to be built anew.
- **model.wgsl** — the lamps' light and the light from all sides are functions of their own, which decals and ground call;
  the shaders `motion.wgsl`, `decal.wgsl` and `ground.wgsl` go behind it into one module, as `hair_motion.wgsl` does behind
  `hair.wgsl`, in place of more copies. The model shader reads 16 textures now, as many as every card offers, and so do
  the ground's and the decals': the next one has to take another's place.
- A frame that uses none of it takes 4 % longer: 1.53 ms in place of 1.47 for that walk (old and new in turns, eight times
  each, at a load of 3). The shaders ask whether there are clouds and read one pixel in place of the occlusion.

### Performance
On the development machine, whose Radeon is part of a Ryzen 7 5800H, at 1920 × 1080 (at a load of 4 to 5; each the
fastest of six runs). These are rows of the [benchmark record](docs/benchmarks-rust-v-cyrius.md) now, made by
tests/gpu_times.cyr:

| Pass | Time |
|---|---:|
| the sky | 127 µs |
| temporal anti-aliasing: what has moved, and the mean | 281 µs + 2.62 ms |
| normals and depths, for the next three | 275 µs |
| SSAO, 16 samples, as it was | 4.14 ms |
| GTAO from one pixel of four | 2.57 ms |
| GTAO from every pixel | 5.67 ms |
| a floor of one material with five pictures, as it was | 878 µs |
| the same floor of four materials with four pictures each | 1.61 ms |
| 300 decals of 30 cm with colour, bumps and roughness; 1,000 | 1.23 ms; 1.91 ms |
| clouds of 32 steps for one pixel of sixteen; 64 steps | 2.44 ms; 4.10 ms |

How good they are, held against what is known to be right:

| | one look into each pixel | temporal anti-aliasing |
|---|---:|---:|
| a walk past a fence, leaves and hair | 0.026 off | 0.014 |
| standing still | 0.023 | 0.006 |
| standing still while things move | 0.023 | 0.007 |

(the root of the mean square against 64 looks into each pixel, with 1 for white). At the foot of a wall GTAO is 0.027 off
what geometry says, and SSAO 0.24.

On the processor: a frame's matrices for anti-aliasing 1.41 µs, 300 decals written 96.3 µs, four 512 × 512 pictures in
BC7 loaded as layers 252 µs. The two benches that 2.5.0 owed are recorded with them: `texture/load_png_512` 6.97 ms,
`texture/load_ktx2_512` 64.7 µs. The 90 older ones lie 5 % above the last recorded run (the median; 2.3.0's, on a
quieter machine), and nothing that they measure has changed.

### Security
- `SrTextureLayers_from_ktx2` reads the header and the level table of KTX2 files by itself, as mabda loads none with
  layers: the [threat model](docs/development/threat-model.md) says what is checked.

### Tests
- Nine new programs for the card: tests/gpu_sky.cyr, gpu_taa.cyr, gpu_gtao.cyr, gpu_decal.cyr, gpu_ground.cyr and
  gpu_clouds.cyr hold each pixel against geometry, closed integrals or badal's formula, worked out in f64;
  gpu_memory.cyr makes each pipeline with one block after the other refused; gpu_times.cyr has the times, and gpu_show.cyr
  draws pictures to look at (`build/show/`). The shaders were broken on purpose in some 200 ways, one at a time: each
  that changes a picture fails a test.
- Without a card: tests/jitter.tcyr against exact fractions (`scripts/oracle/gen_taa.py`), tests/layers.tcyr with files cut
  off at every length and headers that lie, tests/ktx2.fcyr with damaged ones, which may not be taken as layers when they
  are refused as a texture, and tests/frame.bcyr.
- Five independent reviews of it, in two rounds, found some 45 faults that all of these had passed, halos around what stands before clouds and
  decals that broke up a kilometre from the world's middle among them. Each that could be made to show has a test now.

## [2.5.0] - 2026-12-31

A material's pictures can be KTX2 files: compressed blocks that the card reads as they are, with all their smaller copies.
Such a picture takes a third of the memory, loads without being unpacked, and doesn't flicker in the distance. hada makes
these files, and asked for this for kiran. No signature changes, and nothing is drawn differently unless it has a picture
of the new kind. The toolchain and the dependency versions are 2.4.3's. What the roadmap had as 2.5.0, skies and pictures
that hold still, is 2.6.0 now, and each release after it one later.

### Added
- **texture** — `SrTexture_from_ktx2(ctx, bytes, len, sampler)`: an `SrTexture` of a KTX2 file, whose blocks (BC1, BC3, BC4,
  BC5, BC7) go to the card with every level (issue,
  [archived](docs/development/issues/archived/2026-12-31-ktx2-pictures-for-a-material.md); ADR 0002 #103). The file says
  whether it holds sRGB-encoded colours, so there is one function for both kinds. A sampler of `GPU_FILTER_LINEAR` goes
  smoothly from level to level. `SR_ERR_TEXTURE`, with the sampler released and no texture left behind, for:
  - a file that is cut off or lies, and one of several layers or faces;
  - one whose levels are packed by Zstandard or ZLIB, unless the program has given mabda a decoder for them;
  - BC1 that says it can't be seen through but has black as a block's fourth colour, which would show as nothing;
  - any other format, floats above all, since a NaN in a file would get into the frame;
  - a side past the device's limit, and a picture that isn't a multiple of 4 wide and high (WebGPU takes no other);
  - a card without such blocks, and when there is no memory.
- **model_pipeline**, **model.wgsl** — **normal pictures in BC5**, which keeps x and y alone: `SrModelMaterial_new` sees it
  from the picture, and the shader works out z = √(1 − x² − y²), for the colours and for the normals that SSAO reads.
  Until now such a surface was nearly black. `SrModelMaterialUniforms._pad0` is `_normal_parts` now, which the pipeline
  fills; `_pad1` and `_pad2` are `_pad0` and `_pad1`. `SrModelMaterial.has_normal` is 2 for such a picture.

### Security
- KTX2 files are a new kind of file from outside: the [threat model](docs/development/threat-model.md) says what is checked,
  by whom, and what is left.

### Performance
Loading the same picture (a slope under noise) as PNG and as a KTX2 file of BC7 blocks with all its smaller copies, until
it is a texture, on the development machine's Radeon (a busy machine; the average of 96 loads), and what its texels or
blocks take:

| Picture | time, PNG | time, KTX2 | memory, PNG | memory, KTX2 with its copies |
|---|---|---|---|---|
| 512 × 512 | 21.5 ms | 0.16 ms | 1.00 MiB | 0.33 MiB |
| 1024 × 1024 | 78 ms | 0.21 ms | 4.00 MiB | 1.33 MiB |
| 2048 × 2048 | 270 ms | 0.5 ms | 16.0 MiB | 5.33 MiB |

The card rounds up: 256 MiB held 64 of the PNGs of 1024 × 1024 and 170 of the KTX2 pictures. BC1 and BC4 take half of what
BC7 takes. The two files are about equally large. New benches: `texture/load_png_512` and `texture/load_ktx2_512`, the
processor's part alone; the machine was too busy for a run worth recording. Other pictures cost what they did: how they
are loaded hasn't changed, and the surface shader has 9 instructions more (1,602 → 1,611 on the Radeon) in as many
registers.

### Tests
- tests/gpu_ktx2.cyr, on the card: every level of nine files of hada's, texel by texel, against what ImageMagick and
  ffmpeg unpacked from them; one half ball in BC5 and in BC7, lit, each pixel within a range that
  `scripts/oracle/gen_model.py` derives, and as SSAO's normals; transparency solid, cut out, blended and as a shadow; files
  cut off at every length and 20,000 damaged ones.
- tests/ktx2.tcyr, on every platform and without a card: each level's blocks against the same texels, all the refusals,
  and that nothing is left behind; tests/ktx2.fcyr damages files at random. tests/paper_card.cyr is a mabda context for
  both, which draws nothing, counts what is made and given back, and refuses when it is told to.
- tests/gpu_model_pipeline.cyr: a direction in BC5 lit as the oracle says, at its full and at half its strength. What it
  shares with the new program is in tests/model_scene.cyr.

## [2.4.3] - 2026-12-31

A game can find the parts of a glTF model by their names and turn them with all that they carry, and find bones by name.
katachi and ayatsuri asked for it, and kiran needs it for 2.4.0. New functions come in a patch release here by the
maintainer's decision. Files are taken, read and refused as by 2.4.2, but for one made to ask for all that its size
allows, as the new list counts, too (11 for a node, whose text allows 192 at the least). The records' fields stay where
they are: `SrGltfModel` grows at its end, so whoever uses it builds anew and changes nothing. The toolchain and the
dependency versions are 2.4.2's.

### Added
- **gltf_scene** — `SrGltfModel` has every node of the file, in a scene or not (issue,
  [archived](docs/development/issues/archived/2026-12-31-the-names-of-a-models-parts.md), with an example of turning a
  wheel; ADR 0002 #90):
  - `nodes` and `node_count`, by the number that `SrGltfPiece.node` has. An `SrGltfNode` is the node's `name` and
    `name_len` (UTF-8 with a zero byte after it, or 0 and 0 without one), its `parent` (or -1), and `local`, where it
    stands on that one: its matrix as the file has it, or its translation, rotation and scale as one, each entry rounded
    once. So a part that carries others and has no shape of its own, which no piece tells of, can be turned as well;
  - `joint_nodes`: for each skeleton the number of each joint's node, which has the bone's name (issue,
    [archived](docs/development/issues/archived/2026-12-31-the-names-of-bones.md)).

  Two nodes can have one name, which is for the caller to settle. The list takes 88 bytes a node and the names from the
  caller's allocator, and counts as work that a file's size limits.

### Performance
- `sr_load_gltf_model` on a level of 20,000 nodes: 125 → 137 ms (+9 %); on a megabyte of 349,000 empty nodes, the most it
  can cost: 0.29 → 0.39 s. Ordinary models take under 1 % more instructions.

### Tests
- The golden rows have every fixture's names, parents, local transforms and joints' nodes, from the specification by
  `scripts/oracle/validate.py`, and a new fixture has awkward ones: no name, an empty one, two alike, letters of up to
  four bytes and a zero byte.
- tests/gltf_scene.tcyr multiplies the locals from each piece up to its root and holds the product against its place; and
  it turns a wheel with an uneven scale, a hub and a rider whose bones hang on it, and holds that against the same file
  written with the wheel turned.
- tests/gltf.fcyr: in 470,000 damaged files every node that was handed out had its name in its own memory, a way up to a
  root, and the joints the parents that the skeleton says.

## [2.4.2] - 2026-12-31

A glTF file can no longer ask for more work or memory than its size allows, which ends what 2.4.1 left open: a few hundred
bytes that kept the loaders busy for 12 s, and 21 KB that asked for 6.8 GB. **Some files that were read until now are
refused**, in `sr_load_gltf_meshes`, `sr_load_gltf_animations`, `sr_load_gltf_model` and `sr_load_model` (the next
section says which). No model that a program wrote was found among them. No signature changes, and the toolchain and
dependency versions are 2.4.1's.

### Which files are refused from now on
- A file whose reading takes **more than 1,048,576 steps and 64 more for each of its bytes** (a GLB's whole length, its
  pictures too; a `.gltf`'s text). The reason is "it asks for more work than its size allows". One step is:
  - one number of an accessor looked at, once for each thing the specification has to say about it: its least and
    largest value, that it is finite, a tangent's fourth number, a first colour's range, a weight that isn't negative,
    the largest index or joint, times that increase. An accessor without a `bufferView` counts its sparse values and one
    element for all its zeros, whatever its `count` is; a sparse value among a view's elements counts seven times;
  - one of the 8 numbers of a vertex's `JOINTS_n` and `WEIGHTS_n`, for each different combination of such accessors;
  - 8 bytes of what the file makes: a vertex is 48 bytes, and 96 more with bones, an index 4, a keyframe 40 and its
    values, a piece 96, a picture its bytes; and the same for the loader's own copy of an accessor;
  - about as much exact arithmetic; a normal that the file leaves out is 32.

  In practice that is a file that is made into **over 512 times its size**, and 8 MiB besides: for instance a mesh of
  more than some 380 primitives that all name one list of positions and normals, each with its own part of the indices,
  since each gets a copy of all the vertices. Split by the vertices they use, they load.
- Of 480 models (the Khronos samples, and what katachi, ayatsuri, tawami and kiran made on the development machine), and
  259 of the samples packed again without their pictures, none is refused that 2.4.1 takes, and all give the same bytes.
  The median takes 0.3 % of what it may, and the most, three grids of spheres that share one sphere's vertices, 25 %. Made
  for the test: 20,000 small nodes and nothing else take 21 %, chains of 128 turned nodes 15 %.
- The limit of 2^28 components in a document, and of 2^26 in an accessor, stays. The exact arithmetic for places in
  `sr_load_gltf_model` had a limit of its own, which was higher; it is part of this one now, and is needed far less often
  (below).

### Fixed
- **gltf_check**, **gltf**, **gltf_scene** — beside the three cases that 2.4.1 named, a megabyte could take from 3 s to
  over 15 s in more than ten other ways. Where doing a thing once was enough, no file is refused for it:
  - the zeros of accessors without a `bufferView` are not gone over one by one;
  - sparse indices are walked along with the elements, not searched for each;
  - a number that is written `4.000…` is read once, not for everything that names its object;
  - an object with more members than any glTF object has (over 32) keeps those that its check looked at, so that
    finding one doesn't go over 100,000 others;
  - a joint that several skins have is worked out once, and its parent is looked up, not searched among the children of
    every joint.
- **gltf** — one joint's matrix, in a file of 130 bytes, could take 0.1 s: where two of its entries nearly cancel, as in
  a symmetric one, the rounding of their difference was sought from 0 up, in 30 exact comparisons. The difference is
  worked out accurately now, and one comparison is left at the most.
- **gltf_scene** — ordinary models needed exact arithmetic for the places of nearly all their nodes in two cases, and
  need it less or pay less for it, with the same bits:
  - nodes more than some 35 levels deep, since the bound on f64's error grew by up to √3 with every rotation. The error
    of a row as a whole doesn't grow so, and is bounded as well now;
  - nodes below a root that turns z up into y up, or that cancel a move above them, where an entry is exactly or nearly
    0. The exact product leaves out the factors that are 0, and a node that is only moved isn't treated as turned.
- Without memory for its own copy of an accessor the loader said that the data is in an external resource; it says "out
  of memory" now.
- **What is left:** a megabyte of JSON numbers that lie halfway between two doubles still takes 1.5 to 3 s, in cyrius'
  own reading of numbers (roadmap, 2.4.x).

### Performance
`sr_load_gltf_model` on files made for it, on a busy development machine (2.4.2's the lesser of two runs; 2.4.1's were
stopped after 20 s):

| File | Size | 2.4.1 | 2.4.2 |
|---|---|---|---|
| 250 million zeros that no view holds | 388 B | 12.8 s | 0.1 ms |
| 400 pairs of joints and weights, 262,144 vertices | 29 KB | 15 s | refused after 13 ms |
| 500 primitives on 262,143 positions and normals | 21 KB | 3.9 s, 6.8 GB | refused after 4 ms |
| a joint's matrix with entries that nearly cancel | 130 B | 0.11 s | 0.05 ms |
| accessors over one list of 26,000 sparse indices | 1 MB | over 20 s | refused after 0.27 s |
| accessors on a view of 58,000 unknown members | 1 MB | over 20 s | 0.05 s |
| accessors on a view whose length has 500,000 digits | 1 MB | over 20 s | 0.03 s |
| 16 skins of the same 6,800 joints beside a tie | 1 MB | 18 s | 0.64 s |
| 35,000 skins of a joint with 58,000 children | 1 MB | over 20 s | 0.11 s |
| channels on one sampler of 26,000 times | 1 MB | 19 s, 13 GB | refused after 0.22 s |
| pictures on views over the same 500 KB | 0.9 MB | 9.7 s, 2.7 GB | refused after 0.14 s |
| normals beside a tie | 1 MB | 3.2 s | refused after 0.31 s |
| places that need long exact numbers | 1 MB | 6.7 s | refused after 0.76 s |
| chains of 128 turned nodes, a mesh on each | 0.9 MB | 3.4 s | 0.13 s |
| 20,000 nodes below a root that turns z up into y up | 0.9 MB | 0.35 s | 0.13 s |

Ordinary files take fewer instructions, since an accessor is gone over in one piece and its bytes are copied in words:

| File | 2.4.1 | 2.4.2 | |
|---|---|---|---|
| Khronos' BrainStem (34,000 vertices, a clip) | 1,873 M | 450 M | −76 % |
| Khronos' VirtualCity | 977 M | 332 M | −66 % |
| Khronos' Fox (three clips) | 56.7 M | 29.6 M | −48 % |
| a figure with clips (ayatsuri) | 46.0 M | 17.9 M | −61 % |
| a model with four pictures (katachi) | 25.7 M | 10.2 M | −60 % |
| a small file of every object type (2.4 KB) | 1.95 M | 1.92 M | −1 % |

### Tests
- tests/gltf.tcyr counts by hand, number by number, what a small figure asks for, and holds files to the limit to the byte:
  refused a byte short, loaded with it. Eleven kinds of file that name something large again and again load when they
  are few and are refused when they are many; six fixtures are refused wherever their allowance runs out, always for
  that reason.
- tests/gltf_scene.tcyr holds f64's bounds for the places of chains of 128 nodes against exact numbers.
- 70,000 random files and damaged fixtures gave the same answer, with the same reason and the same bytes, from 2.4.1 and
  from this version, among them chains of nodes and matrices whose entries nearly cancel.

## [2.4.1] - 2026-12-31

One repair, for every program that loads glTF: a small file can no longer keep the loaders busy for minutes by naming the
same thing again and again. The same files are read and refused, with the same reasons. No public function or signature
changes, and the toolchain and dependency versions are 2.4.0's.

### Fixed
- **gltf_check** — whatever a glTF file named again was gone through again. kiran's issue
  ([archived](docs/development/issues/archived/2026-12-31-a-skinned-mesh-is-checked-once-for-each-node.md)) has the
  case of 2,000 nodes with one mesh and one skin, where every joint index was compared once for each node. The same held
  for eleven more, most of them worse. What is found out is kept now:
  - about an accessor: that its values are finite, its tangents' w ±1, its colours in [0, 1], its weights not negative or
    its times increasing, and its largest index or joint. Primitives, morph targets and animation samplers share those;
  - about a mesh: its largest joint index, which each node's skin is held against;
  - about a list: each combination of `JOINTS_n` and `WEIGHTS_n`, and in one primitive the same pair as many sets; each
    pair of roots that a skinned node and its joints have, which the scenes must hold together; and the names in
    `extensionsUsed` and among a primitive's attributes, which nodes and morph targets look up.

  And a joint's place below its skeleton is one comparison, not a walk; so is a joint that repeats at a vertex with many
  sets.
- **What is left**, because only a limit that refuses more files would end it (threat model, roadmap): different
  combinations of the same few joints and weights are each checked (29 KB: 12 s), and a document may still ask for 2^28
  components (370 bytes: 10 s).

### Performance
The check of one file, on a busy development machine (the least of three runs; 2.4.0's longer ones once):

| File | Size | 2.4.0 | 2.4.1 |
|---|---|---|---|
| 2,000 nodes with one skinned mesh of 30,000 corners (the issue's) | 1.5 MB | 7.0 s | 43 ms |
| 5,000 nodes with one mesh of 2,000 small skinned primitives | 271 KB | over 100 s | 31 ms |
| 1,000 nodes with a skin of 1,000 joints, in a scene of 2,001 roots | 44 KB | 70 s | 5.6 ms |
| 500 primitives with the same 3,145,728 indices | 21 KB | 37 s | 87 ms |
| 500 morph targets on one accessor of 1,048,576 positions | 7.7 KB | 35 s | 0.32 s |
| 500 primitives on that accessor | 20 KB | 23 s | 0.17 s |
| one pair of joints and weights as 200 sets of 262,144 vertices | 6.3 KB | 25 s | 0.22 s |
| 200 primitives with that pair | 13 KB | 14 s | 0.12 s |
| 25,000 nodes that each name one of 25,000 extensions | 939 KB | 25 s | 49 ms |
| 2,000 samplers with the same 30,000 times and values | 166 KB | 9.7 s | 14 ms |
| a morph target of 40,000 attributes | 858 KB | 9.0 s | 51 ms |
| 800 sets of different joints at 800 vertices | 118 KB | 7.0 s | 0.14 s |
| four skins of 25,000 joints, each joint below the last | 1.1 MB | 2.6 s | 81 ms |

An ordinary model loads as fast as before or faster, in instructions, which don't depend on what else runs: a figure of
18,000 corners with eight clips takes 6 % fewer (its samplers share their times); a face with 50 morph targets, a level of
600 nodes and the issue's mesh on one node lie between 0.3 % fewer and as many; a file of 2 KB takes 1 % more, a
microsecond.

### Tests
- `tests/gltf.tcyr` counts the check's steps (`_sr_gc_steps`) for twelve such files and holds them against their size: a
  byte more costs four at the most, where 2.4.0 took 52 to 11,656. Further groups have the reasons: a joint index that
  fits one skin and not another on the same mesh, an accessor that suits one use and not the next, lists and names that
  begin alike, scenes and skeletons, and each of the check's allocations refused.
- 220,000 random small files that share accessors, meshes and skins, and 240,000 damaged fixtures, got the same answer
  with the same reason from 2.4.0's check and this one.

## [2.4.0] - 2026-12-30

Every lamp can throw shadows now, not only the sun; what a frame hides no longer has to be paid for; and hair can have
the light of real fibres. One repair changes pictures a little: **surfaces that slant towards the light no longer shade
themselves**, which had cost them up to a tenth of their light. No signature and no default changes. The toolchain and
the dependency versions are 2.3.0's.

### Added
- **Shadows of point and spot lights** (every profile with the GPU half; kiran's roadmap asks for them), on surfaces
  and, fading, in hair. Each light has tiles of its own in an `SrShadowAtlas`: one for a spot or a directional light,
  six for a point light. ADR 0002 #99. For each light that moved, or that something moved in the light of:
  - `sr_spot_light_matrix` says what a spot light sees, `SrPointShadowMap_new` what a point light does;
    `SrShadowAtlas_set_tile_matrix` and `SrShadowAtlas_set_point_matrices` tell the atlas.
  - `SrShadowPipeline_render_tile`, `SrModelPipeline_render_shadows_tile` and `SrHairPipeline_render_shadows_tile` draw
    into one tile and leave the others alone. So a lamp among things that stand still needs its shadows drawn once.
  - `SrGpuLight_set_shadow_tile` tells the light which tile is its first, and `SrMeshPipeline_update_atlas`,
    `SrModelPipeline_update_atlas` and `SrHairPipeline_update_atlas` have a pipeline read the atlas. Up to 128 tiles: 21
    point lights, or 128 spot lights.
- **Draws in the right order**: `SrModelPipeline_sort` puts what is solid first, the nearest first, and what is blended
  after it, the farthest first; `sr_draw_order` gives that order for draws of any kind. ADR 0002 #101.
- **Depths first**: `SrPrepass` draws the model pipeline's draws so that only what is seen is shaded, whatever order
  they come in.
- **Many slots with one write**: `SrModelPipeline_update_cameras`, `SrModelPipeline_update_casters`,
  `SrMeshPipeline_update_cameras` and `SrShadowPipeline_update_slots`.
- **The light of single hairs**: with `SrHairLook`'s new number `fiber`, hair is lit as fibres of glass with colour in
  them (Marschner and others, 2003): a white shine, a coloured one beside it, nearer to the roots, and a bright rim
  before a light. The sky shines on such hair, too. `SrHairLook_fibers` makes a brown one. Without the number, as in
  every look so far, hair is lit as before. ADR 0002 #102.

### Changed
- `SrShadowAtlas`, `SrMeshPipeline`, `SrModelPipeline`, `SrModelMaterial` and `SrHairPipeline` are longer. What is new
  in the first comes after the fields it had. `SrHairLook`'s last word, `_pad0`, is now `fiber`: it has to be 0 for the
  light of before, as `SrHairLook_default` leaves it.
- A program that puts bind groups together by hand for the mesh, the model or the hair pipeline's group 0 needs two more
  entries, 9 and 10. The groups that callers make (materials, shadow map, image-based lighting) are as they were.

### Fixed
- **A surface that slants towards the light doesn't shade itself.** The shaders compare nine texels of a shadow map with
  one depth, but on such a surface those texels lie deeper or nearer. The shadow pass's bias covers part of that; the
  rest took up to a tenth of the light away, in stripes. Now each of the nine is compared with the depth that the
  surface has there, and for places far from the origin the rounding of an f32 is allowed for. This holds for the one
  shadow map (as in Rust 1.2.0), the cascades of 2.3.0 and the new atlas, in `SrMeshPipeline` and `SrModelPipeline`. ADR
  0002 #100.

### Performance
Measured on the development machine (a Ryzen 7 5800H and its built-in Radeon), at 1920 × 1080 with eight lights:
- Seven surfaces that each fill the screen, all eight lights with shadows: 57 ms with the farthest drawn first, 8.3 ms
  sorted, 8.6 ms with `SrPrepass` in any order. Without shadows 19.6 and 2.9 ms.
- `SrModelPipeline_draw` binds nothing twice in a row: recording 2,000 draws of one mesh takes 1.8 ms in place of 2.6
  (−30 %).
- `SrModelPipeline_update_cameras` writes 64 cameras in 12 to 50 µs; one by one they take 90.
- `sr_draw_order` puts 1,000 draws in order in 51 µs. `sr_spot_light_matrix` takes 0.8 µs.
- **What it costs:** a lamp's shadow takes 0.7 ms on a full screen. The repair above takes 0.4 ms with the sun's shadow
  map and eight lights (3.3 ms in place of 2.8).
- Three items leave the roadmap because measuring showed no gain: keeping bind groups (making one takes 5 µs), warming
  pipelines up (a new one's first draw takes 0.3 ms), and sorting by material.

### Tests, CI
- **The workflows use the latest stable actions**: `actions/checkout` 7.0.1 (was 4) and `softprops/action-gh-release`
  3.1.1 (was 2), each pinned by its commit; `upload-artifact` 7.0.2 and `download-artifact` 8.0.2 were the latest.
- A room with six boards and eight sets of lights: which pixels of its walls are dark is worked out by plane geometry
  alone, and the mesh, the model and the hair pipeline have to agree at every one. That test found the repair above.
  And 720 pictures of a ramp in the sun or under a lamp, up to 20 km from the origin and with pixels down to half a
  millimetre: no dark one where it stands alone, no light one under another ramp.
- 206 more golden rows (`sr_spot_light_matrix`), 29,490 in all. `scripts/oracle/gen_hair.py` follows light through a
  fibre ray by ray and holds the shader's formulas against that: within 10 %.
- The roadmap has open work only now, sorted by release.

## [2.3.0] - 2026-12-30

Hair, and meshes whose points change, both at tawami's request; and what was left of Rust 1.1.0's backlog: shadow
cascades that the shaders read, reflections filtered as rough surfaces need them, the normals SSAO asks for, and heat maps
that lie on their points. One repair matters to a game: **a mirrored model that was also turned or stretched could be drawn
inside out**. No signature and no default changes. The toolchain and the dependency versions are 2.2.0's.

### Added
- **Hair** (every profile with the GPU half; tawami's request,
  [archived](docs/development/issues/archived/2026-12-30-draw-strands-of-hair.md)): `SrHairPipeline` draws rows of points,
  each x, y, z and how broad the hair is there, as ribbons that face whoever looks. tawami's `tawami_hair_drawn` writes
  such rows. `SrHair_new` makes room for a head once, `SrHair_update` writes it anew in each frame, `SrHairLook` says how
  it looks. ADR 0002 #95.
  - Hairs thinner than a pixel, the usual case, keep just as much of it as they are broad, by a pattern along the hair:
    nothing has to be sorted, and nothing flickers when a hair moves sideways.
  - The light of hair by Kajiya and Kay (1989): a colour at the root and one at the end, a shine, and a difference from
    hair to hair. The lights, the shadow map, the cascades and the light from all sides are `SrModelPipeline`'s, and the
    bind groups made for one fit the other.
  - Hair throws shadows, and light fades in it with the depth instead of stopping at the first hair.
- **Passes with four samples in each pixel**, for smooth edges on models and hair: `SrHdrFramebuffer_new_samples`,
  `SrDepthBuffer_new_samples`, `SrModelPipeline_new_samples`, and the last argument of `SrHairPipeline_new`.
- **A mesh whose points change** (tawami's request,
  [archived](docs/development/issues/archived/2026-12-30-change-the-points-of-a-mesh.md)): `SrMesh_new_room`,
  `SrMesh_update` and `SrMesh_update_indices` write new vertices and triangles into the buffers there are, also those of
  meshes that bones bend. More than there is room for is refused. ADR 0002 #93.
- **Shadow cascades** (`SrMeshPipeline_update_cascades`, `SrModelPipeline_update_cascades`,
  `SrHairPipeline_update_cascades`): fine shadows near the camera and coarser ones further off, from the
  `SrCascadedShadowMap` that was there and that no shader read. ADR 0002 #94.
- **Reflections of rough surfaces, and the light on matt ones**: `SrEnvironmentMap_prefiltered` and
  `SrEnvironmentMap_irradiance` make the two maps of `SrIblBindGroup_new` from one environment, by GGX and by the cosine,
  over all of the sky and across the cube's edges. Before, a rough surface showed plain averages of single faces. A game
  that gives the environment itself for both can now do without that. ADR 0002 #97.
- **The normals for SSAO**: `SrNormalPipeline` draws what `SrModelPipeline` draws as normals and depths. With them an open
  floor keeps 99 % of its light and the foot of a wall 71 %; without, the open floor had 71 % as well. ADR 0002 #96.

### Changed
- **Heat maps lie on their points.** A value that ushma, goonj or bijli took at a point now colours the square around it,
  and no longer the one that begins there. So `sr_thermal_grid_to_mesh`, `sr_pressure_map_slice` and
  `sr_field_slice_2d_to_mesh` and `_3d_` give meshes that lie half a cell nearer to the origin, and arrows and lines of the
  same data start in the middle of their patches. `sr_xz_heatmap_mesh`, whose grid is given by cells, is as it was.
  ADR 0002 #98.
- `SrMesh`, `SrDepthBuffer`, `SrHdrFramebuffer`, `SrMeshPipeline` and `SrModelPipeline` are longer: what is new comes after
  the fields they had. Records that soorat's own functions make, as all of these should be, are right by themselves.

### Fixed
- **A mirrored model is drawn from its right side.** `SrModelPipeline` says by the matrix whether a model is mirrored.
  Its bound for rounding errors multiplied bit patterns instead of numbers, so that it was garbage for all but the
  simplest matrices: of 1,700 turned models 347 got the wrong answer, about two in five of the mirrored ones, and of
  those that are mirrored and stretched along the axes one in four. They were seen inside out, in the colours and in the
  shadows. A plain mirror of 1 and −1 was right, which is all that was tested. Since 2.1.2.
- The same slip in the animation sampler's fast path for positions and sizes: it was never taken. The results were
  right (none differs in 3 million), but slow (below).

### Performance
Measured on the development machine (a Ryzen 7 5800H and its built-in Radeon), the best of several runs:
- `animation/sample_translation_64x32` (new): 79 → 12 µs (−85 %).
- Hair: 10,000 of 17 points each at 1080p, with their shadows, cost about 5 ms from a metre away and 10 with four samples;
  4 and 5 from three metres. Writing them takes 0.8 ms (2.7 MB).
- `SrEnvironmentMap_prefiltered` of 128 from 128: 0.6 s, once for each environment.
- **The first recorded run since 2.0.1** (2026-12-30, on an idle machine; 2.2.0's code): every bench but one takes 0.2 to
  0.86 of what it did. `color_optics/from_temperature` takes twice as long, as prakash rounds it correctly since 2.16.0.

### Tests, CI
- `scripts/float_operands.py` finds sums and products of f64 that Cyrius takes for whole numbers, as the two above; CI runs
  it.
- `gen_layout.py` compares the text that several shaders share.
- Twenty GPU programs, the newest `tests/gpu_hair.cyr`. The new tests were each tried on shaders broken on purpose.

## [2.2.0] - 2026-12-30

Colour grading in a frame's last step, electromagnetic fields to look at (the last part of Rust 1.2.0 that was missing),
and a slot for each of a mesh draw's uniforms. Two shaders are put right, which **makes smooth surfaces' highlights
brighter** in a program that uses `SrMeshPipeline`. No signature and no default changes, and the toolchain and the
dependency versions are 2.1.0's; bijli 2.1.0 joins them, for the new `em` profile alone.

### Added
- **Colour grading** (every profile with the GPU half; kiran's request,
  [archived](docs/development/issues/archived/2026-12-30-colour-grading-in-the-last-step.md)): brightness, contrast,
  saturation, vibrance, a turn of the hue and dark corners, after the tone map. `SrColorGrading_default(&g)` gives the one
  that changes nothing; set what you want of its six numbers and call
  `SrPostProcessPipeline_update_grading(p, ctx, &g)`. It works on the colours a screen gets: into an sRGB target the
  encoded ones, which the shader reaches by encoding and decoding itself. So a picture on the screen looks as one in
  memory that ranga has changed. A program that never calls it gets, byte for byte, what it got before. ADR 0002 #91.
- **The `em` profile** (`dist/soorat-em.cyr`, on bijli 2.1.0; `src/em.cyr`, `src/em_render.cyr`): FDTD field slices as
  heatmaps (`sr_field_slice_2d_to_mesh`, `_3d_to_mesh`), field lines (`sr_field_lines_to_lines`), point charges
  (`sr_charges_to_lines`), radiation patterns as balloons (`sr_radiation_pattern_to_mesh`) and vector fields as arrows
  (`sr_vector_field_to_arrows`). With it all of Rust 1.2.0 that soorat carries is ported: 793 of 912 public items and 470
  of 502 tests, none deferred.
  - **Everything lies on the ground:** a point (x, y, z) of the simulation is drawn at (x, z, y). Rust draws the heatmaps
    and the pattern so, but arrows, lines and charges upright, so that they didn't lie on the heatmap of the same field.
    Code that comes from Rust sees those three turned (ADR 0002 #12).
  - Every number is its exact value rounded once, as in the other renderers: 122 golden rows, each also replayed with
    the fast paths' bounds off.
- **A slot for each of a draw's uniforms** in `SrMeshPipeline`: `SrMeshPipeline_update_material_at`, `_update_lights_at`
  and `_update_shadow_pass_at` write one of 64 slots, as `_update_camera_at` does the camera, and
  `SrMeshPipeline_draw_into_pass_slots` draws with those an `SrDrawSlots` names. So the meshes of one pass can each have
  their own material, lights and shadow (the 2.0.1 audit's L2). The calls there were use slot 0. ADR 0002 #7.
- **Fuzz harnesses** for what reads files soorat didn't write: `tests/gltf.fcyr`, `json.fcyr`, `image.fcyr`, `text.fcyr`
  (`cyrius fuzz`). Three seeds each, 4.5 million damaged inputs in all, found nothing wrong.

### Changed
- **The highlights of `SrMeshPipeline` are as bright as they should be.** `pbr.wgsl` and `pbr_skinned.wgsl` no longer add
  1e-7 to the GGX term's denominator, beside which that isn't large on a smooth surface: a highlight's peak was 4,858
  times too dark at roughness 0.04, 4.2 times at 0.1 and 1.2 % at 0.2. Above that nothing changes to the eye. The peak of
  a mirror is some 31,000 times its light, so the colour now stops at the largest 16-bit float, 65,504, as in
  `SrModelPipeline`: an infinity in the HDR target would come out of the tone map as no number at all. A game may have to
  look at its brightest lights and its bloom again. The two files are no longer Rust 1.2.0's word for word (ADR 0002 #92).

### Fixed
- Two error bounds in `src/acoustic_render.cyr` (directivity balloons, coupled decays) were written with the wrong
  exponent: 2^-396 and 2^-376 where the text and the proof say 2^-140 and 2^-120. They decide when a value can't be told
  from a tie. No result is known to change: all 879 golden rows are as they were.

### Tests, CI
- **CI runs each platform by itself**: Linux x86_64 (plain and bounds-checked), Linux aarch64 (qemu) and Windows x86_64
  (wine), every test file on each; before, only the first was run there. The checks, the reference values, the
  ledgers, the fuzzers and the benches are jobs of their own beside them. No test runs twice any more.
- **A release** is refused in seconds when the tag, `VERSION`, the changelog and the bundles don't agree. Its program is
  built and run for each of the three platforms and attached as `soorat-<version>-<platform>`, where one `soorat` for
  Linux was before; only the last job may write to the repository.
- `scripts/test_all.sh` runs the suite several files at a time on any of the platforms (20 s on the development machine), and
  `validate.py` its checks (16 s for 35).
- The corpus scene `sprite_grid`, waiting since the port, is checked: all 16,384 pixels lie within bounds that Direct3D
  11.3 publishes for sRGB and for blending (ADR 0003 #7; `scripts/oracle/gen_sprites.py`).

### Performance
Measured on the development machine, not idle:
- new: `em/slice_32x32` 148 µs, `em/arrows_8x8x8` 262 µs (0.5 µs an arrow), `em/pattern_32x64` 338 µs, `em/lines_20x50`
  61 µs.

## [2.1.2] - 2026-12-30

Six issues that kiran filed while drawing its first levels with soorat
([archived](docs/development/issues/archived/)): two bugs, and four things a level needs that soorat didn't offer. The
four are new functions, records and a shader beside what there was. **No function, record or default of 2.1.1 changes**,
so a program moves by its tag alone. The toolchain and the dependency versions are 2.1.0's.

### Fixed
- **Valid glTF files were refused** with "a vertex attribute accessor is not 4-byte aligned": those with bones, weights
  or colours of four bytes or four shorts, or texture coordinates of two shorts, in a buffer view that names no
  `byteStride`. Without one the values stand one behind the other (glTF 2.0 §3.6.2.4), so these are on 4-byte
  boundaries. Many exporters write figures this way. Elements of 2, 3 and 6 bytes are still refused there. (This is the
  published 2.0.1 text; the editors' draft of the next one asks for a `byteStride` here, and Khronos's validator accepts
  both. soorat reads both.) soorat's
  model of the specification had the same mistake; 4 recorded fixtures (8 rows of `tests/golden/gltf.tsv`) keep their
  verdict and get the right reason (ADR 0002 #62).
- **A crash when memory ran out in the skeleton functions' exact path.** `SrSkeleton_compute_joint_matrices` and
  `sr_world_transforms` read address 0 when an allocation after the first few was refused, where they promise to return 0.
  Every operation on the exact numbers (`src/crsum.cyr`) now passes a failure on.
- **`sr_load_gltf_animations` could give a wrong rotation without memory,** or crash: decomposing a joint's matrix went on
  without some of its numbers. It is `SR_ERR_MODEL` with "out of memory" now. Found while looking for more of the above,
  as was a write to address 0 when the reader's memory ran out just before the first skeleton.

### Added
- **`sr_load_gltf_model(bytes, len, a, out)`** (the `gltf` and `gpu-gltf` profiles; `src/gltf_scene.cyr`) gives a file as
  a whole model, an `SrGltfModel` read once: beside the two loaders' meshes, images, skeletons and clips it has the
  **pieces** (`SrGltfPiece`: which shape stands where in the scene, each number of its matrix exact and rounded once),
  the **materials** (`SrGltfMaterial`: every number, alpha mode, `doubleSided`, and five pictures with their samplers),
  each mesh's vertices with their **bones** as `SrSkinnedVertex3D`, and for each skeleton the matrices of **what it hangs on**.
  `SrSkeleton_compute_joint_matrices_above(sk, above, out)` works the joints out with those. It has two limits of its own:
  a node to draw may lie 128 nodes deep, and the exact arithmetic for the places is limited by the file's size, so that a
  crafted file can't keep it busy (about 3 s a megabyte at the worst; an ordinary file needs next to none). ADR 0002 #90.
- **`SrModelPipeline`** (every profile with the GPU half; `src/model_pipeline.cyr`, `shaders/model.wgsl`) draws such
  models. ADR 0002 #90.
  - **Materials** (`SrModelMaterial_new`, `_update`, `_drop`; `SrModelMaterialUniforms`): pictures for the colour,
    metalness and roughness, normals, occlusion and emission, each optional; opaque, cut out or blended; seen from one
    side or both, the normals turned round behind. Each material is a bind group with its own numbers, so every mesh of a
    pass can have another.
  - **Bones:** 64 figures of up to 128 joints (`SrModelPipeline_update_figure_at`), for meshes of
    `SrMesh_new_skinned`. The card bends them, in both passes, from joints written once.
  - **Drawing:** `SrModelPipeline_draw` and `_draw_into_pass` take `SrModelDraw`s: a mesh, a material, one of 64 slots for
    camera and model (`_update_camera_at`), and a figure or −1.
  - **Mirrors:** what a negative scale turns round keeps its front, for models and for figures. The pipeline sees it in
    the matrices it is given; the caller does nothing.
  - **Shadows:** `SrModelPipeline_render_shadows`, with bent, cut-out and two-sided casters, into a map that is cleared or
    kept (`_update_caster_at`, `_create_shadow_bind_group`).
  - Its highlights on smooth surfaces are brighter than `SrMeshPipeline`'s, and right: it leaves out the 1e-7 that
    `pbr.wgsl` adds to the GGX term (the roadmap's open item), 4.2 times at roughness 0.1, below 1.2 % from 0.2 on. A
    mirror's can pass what the HDR target holds, so the shader stops at the largest 16-bit float, 65,504.
- **`SrShadowPipeline_render_slots_load(p, ctx, shadow_map, meshes, count, load_depth)`** keeps what is in the shadow map
  when `load_depth` is 1, so that more than 64 meshes throw shadows into it (ADR 0002 #7).

### Performance
Measured on a busy machine:
- `gltf/load_model_spec_ok`, new: 84 µs, where the two loaders take 151 µs in the same run for less.
- What there was is as fast as 2.1.1's: 100 loads of matrix joints, 1,000 of `spec_ok.glb` and 2,000 exact joint chains
  take 0.3 % more instructions.
- Making an `SrModelPipeline` (20 render pipelines) took 117 ms on the Radeon the first time and 11 ms once the driver
  had them. A recorded bench run is still owed (roadmap).

## [2.1.1] - 2026-12-29

One repair, for every program that loads glTF. No public function or signature changes, and the toolchain and
dependency versions are 2.1.0's.

### Fixed
- **A glTF file with 8- or 16-bit indices could crash the loader.** `sr_load_gltf_meshes` read each index of a primitive
  as 4 bytes and only then at its own width, so it read up to four times as far as the indices go; both loaders did the
  same with a sparse accessor's indices. The values were right, and the extra bytes were usually the decode arena's own,
  but where that memory ended soon after the indices, a valid file ended the program with SIGSEGV. Each index is now
  read at its own width (`_sr_gc_comp`, which the checks already used). Every loaded value is unchanged. The new group in
  `tests/gltf.tcyr`, `reads_stay_inside_their_blocks`, loads with every block ending at unreadable memory.

## [2.1.0] - 2026-12-26

soorat moves to cyrius 6.7.24 and to the releases of its dependencies that answered its requests. The local copies and
work-arounds those had needed are gone, but for two that wait for a major version: f32 results returned as their bits,
and the vendored copy of selah's image encoders (the port plan's §10 says which release answered what). The `drm`
surface is complete, and the 25 golden rows that waited on a dependency now replay. No public function is removed and no
signature changes.

Two items that earlier notes planned for 2.1.0 are not in it and are planned for 2.2.0: `em_render`, and per-draw slots
for the material, lights and shadow-pass uniforms.

### Added
- **`sr_list_render_nodes(a, out)` and `sr_list_connectors(card_path, a, out)`**, with the records `SrRenderNode` and
  `SrConnectorSummary`: Rust 1.2.0's last two `drm` queries, on agnodrm 1.9.0. Three answers differ from Rust's
  (ADR 0002 #85): a card without modesetting has no connectors where Rust gives an error, a connector unplugged during
  the call is left out, and another error on one connector fails the call where Rust skips that connector.
- **`ranga` and `screenshot` share a compile with `acoustics` and `thermo`.** hisab 3.6.0 renamed the colour functions
  that clashed with ranga's. `tests/bridges.tcyr` compiles eight of the optional features in one program. `acoustics` with
  `fluids` still warns: goonj and pravash both keep the name `logging_init` until a major version.
- **SSAO renders into R8 and R16F** (`MABDA_TEXFMT_R8`, `MABDA_TEXFMT_R16F`, new in mabda 4.5.2), the formats Rust
  documents. The four-channel formats still work.

### Changed
- **Dependencies:** cyrius 6.7.18 → 6.7.24, mabda 4.5.1 → 4.5.4, chitra 1.4.1 → 1.4.2, prakash 2.15.2 → 2.16.0, impetus
  2.0.0 → 2.1.0, goonj 2.3.2 → 2.4.0, ushma 2.0.0 → 2.1.0, pravash 2.0.1 → 2.1.0 and hisab 3.5.0 → 3.6.0, ranga 2.4.0 →
  2.5.0, selah 1.0.2 → 1.1.0, agnodrm 1.8.1 → 1.9.0. A consumer builds with cyrius 6.7.24, as the bundles call stdlib
  functions that 6.7.18 doesn't have, and vendors a profile's libraries at these versions; ushma 2.0.x crashes when
  cyrius 6.7.24 compiles it. pravash 2.1.0 changed its own shallow-water scheme and `is_breaking`, so a simulation's
  values may move; soorat draws what it is given, as before.
- **The JSON writer prints an f32 as serde_json does,** in its shortest digits (`0.1`, where 2.0 printed the f32's exact
  value to 17 digits), and `null` for NaN and ±∞. Both texts read back to the same bits.
- **`Color::from_temperature` and `from_wavelength` are the correct f32 everywhere the corpus looks:** prakash 2.16.0 has
  Tanner Helland's published exponent and correctly rounded results. 7 of the 1,762 rows change, by one unit in the last
  place each. A temperature costs more for it (*Performance*, below); a wavelength does not. Neither leaves 24 bytes on
  the bump heap per call any more.
- **The `drm` lists are sorted by path,** as Rust's; 2.0 kept the directory's order. The `drm` profile now compiles for
  every target, with empty lists and errors where there is no DRM.
- **A texture is checked against the device's own size limit** (mabda's limits query), at most 8192 a side as before.
- **A NaN's payload through the f16 conversions** (HDR cube maps) is kept and the NaN is quiet, as IEEE 754-2019 §6.2
  asks. 2.0 passed a signalling half NaN on as it was and gave every f32 NaN the same half. 6 rows of
  `tests/golden/tables.tsv` moved for it (ADR 0002 #89); every number converts as before.
- **`src/crmath.cyr`, `src/crmath_ext.cyr` and `src/crf32.cyr` are gone:** the correctly rounded functions soorat had
  vendored are ganita's now (`ganita_f64_*_cr`, `ganita_f32_cos_cr`), and the f32 `%` is the stdlib's `f32_fmod`. The f32
  cosine was compared on every non-negative f32 and on one in 4,096 of the negative ones, and gives the same bits. The
  core bundle is 581 KB, from 682 KB, and the smallest program over it (one colour set, built with dead-code elimination)
  is 46 KB, from 192 KB.
- **`CYRIUS_DCE=1` for the tests, in CI and in the documented commands.** `[build] dce` covers `cyrius build` only, and
  without dead-code elimination the tests that include several large libraries pass the compiler's static-data advisory,
  which the gate counts as a warning.
- **The LICENSE notice now says version 3 only,** as the manifest always did.

### Fixed
- **Module state taken back by the caller's allocation scope.** Since cyrius 6.7.19 a program can put every allocation in
  a scope of its own (`alloc_push`). The JSON reader, the glTF loaders and the skeleton functions made their working
  memory with `alloc` at the first call and kept it, so when that call was inside a scope, a later one read or wrote
  memory that had other owners; 2.0.1's code crashes that way. It is on the freelist now (`src/arena.cyr`,
  `tests/alloc_scope.tcyr`).
- **JSON documents that serde_json reads and soorat refused are read,** for `Color`, `UvRect`, `Sprite` and
  `WindowConfig`:
  - a repeated key that isn't the record's own, or anywhere inside such a member;
  - an integer above 2^63 − 1 or below −2^63 in such a member, in any f32 field, and (up to 2^64 − 1) in a sprite's
    `texture_id`;
  - nesting past 128 levels. The reader now goes 1,024 deep, which took up to 1 MiB of stack when measured.

  The glTF loaders read the same: the last of a repeated key wins, and such an integer is allowed wherever a number need
  not be an integer.
- **JSON documents that 2.0 read and should have refused are refused,** for the same four records:
  - a raw control byte in any string or key, those of a member the record doesn't have included, as serde_json refuses
    one;
  - bytes that aren't UTF-8 in any string or key, likewise. serde_json refuses them too, but for one place: it reads
    them inside the value of a member the record doesn't have. A window title that isn't UTF-8 was refused already, and
    the glTF loaders refused both kinds already;
  - the integer `-0` for a sprite's `texture_id` or `z_order`, or a window's `width` or `height`, as serde_json refuses
    it.
- **The integer `-0` in an f32 field is −0.0,** as in serde_json, where 2.0 read +0.0. So it is for a number in glTF.
- **PNG encoding of a noisy image failed.** selah's encoder, which soorat carries, gave the compressor a buffer that
  incompressible pixels overflow: random images of 65, 200 and 512 pixels a side were refused, 1 and 64 not. The copy is
  now selah 1.1.0's, which sizes it by the compressor's own bound. The encodings of the eight fixtures are byte-identical.
- **A capture with a wrong size gave a garbled image.** `sr_capture_render_target` and the two `sr_capture_screenshot*`
  functions take the target's size from the caller, and a 4 × 8 capture of an 8 × 4 target succeeded. A size that is not
  the target's is now `SR_ERR_SCREENSHOT`.
- **Leaks on the bump heap** (ledger L37 and L41): each bind group, layout and pipeline soorat makes left mabda's builder
  or descriptor behind (656, 776 and 4,112 bytes), each pass its 576-byte descriptor, and each `drm` query agnodrm's
  records. soorat now gives them back; `tests/gpu_post.cyr` and `tests/gpu_particles.cyr` hold the bump heap level over
  repeated pipelines.
- **CI and the release workflow download cyrius's installer before they run it.** Piped into `sh`, a failed download ran
  an empty script and passed.

### Performance
2.0.1 on cyrius 6.7.18 → 2.1.0 on 6.7.24, whole suites in turn on one core, the least of 7 and 6 runs. The machine was
busy (2.0.1 ran at about twice its recorded times), so read the ratios. 80 of the 81 benches are faster, half of them by
36% or more; one is slower.
- `screenshot/encode_png_256`: 18.3 → 6.6 ms (−64%), on sankoch 2.10.2's deflate;
- `json/color_to_json`: 8.10 → 1.99 µs (−75%), and `json/color_from_json`: 4.61 → 3.33 µs (−28%);
- `animation/compute_joints_64`: 92.2 → 48.8 µs (−47%);
- `shadow/cascade_splits_4`: 1.71 → 0.97 µs (−43%);
- `color/lerp`: 143 → 129 ns (−10%), the least gain;
- `color_optics/from_temperature`: 0.75 → 1.63 µs (+117%), prakash's correct rounding.

`bench-history.csv` has no run of 2.1.0 yet: it needs an idle machine.

### Internal
- `scripts/upstream_ledger.py`, `surface_parity.py` and `rust_test_ledger.py` follow: 2 stand-ins left (both wait for a
  major version), 776 of 912 public items and 433 of 502 Rust tests ported.
- New tests: `tests/alloc_scope.tcyr`, `tests/arena.tcyr` and `tests/bridges.tcyr`; 14 golden rows on 7 new glTF fixtures
  and 7 JSON rows. The three `drm` tests that waited are ported, and the DRM queries are also tested against a kernel of
  the test's own. `tests/color.tcyr` and `tests/sprite.tcyr` check what the JSON reader newly refuses.

## [2.0.1] - 2026-12-04

The first P(-1) audit of the Cyrius port, and its repairs: four independent reviews of the parsers, the GPU half, the
CPU core and the science profiles found 4 high, 8 medium and 10 low findings, recorded in
[docs/audit/2026-12-04-2.0.1-audit.md](docs/audit/2026-12-04-2.0.1-audit.md) (H1–H4, M1–M8, L1–L10). Each is fixed
here with a regression test, but M3 (mabda's, filed upstream: ledger L41), M6 (a new bench) and L7 (a second read
removed). The tests of H1–H4, M1, M5, L4 and L10 were also run against 2.0.0's code, where they fail or crash. No
function is removed and no signature changes.

### Security
- **glTF bounds checks no longer wrap (H1).** A buffer view's, accessor's or sparse range's end (`offset + length`)
  wrapped in i64 for offsets near 2^63, which the schema allows, and the loader then read outside the buffer: one
  36-byte document returned heap bytes as vertex colours, another crashed. Each bound is now decided without the sum.
  An integer written as a decimal (`9007199254740993.0`) is now read as its exact decimal everywhere, not as its
  binary64. One past i64 is refused, as bayan refuses one written without a fraction (ADR 0002 #62).
- **Image decodes free their memory (H2).** `SrTexture_from_bytes` (and so the texture cache and `sr_load_model`)
  decoded through chitra's allocator 0, the global bump heap, which `chitra_image_free` can't free: each decode kept
  its pixels and working buffers, up to the 256 MiB budget and about twice that again. It now decodes through the
  freelist, as ADR 0002 #15 said it did.
- **Tiny glTF documents can't demand gigabytes (H3).** The validator copied every accessor as 8-byte components, and
  an accessor without a bufferView as that many zeros; each primitive copied its accessors again. A 153-byte document
  reached about 1 GB. Accessor data is now read in place, sparse values found by binary search. Each accessor is
  decoded once per load, and images on one buffer view share one copy. A new loader limit refuses documents whose
  accessors hold more than 2^28 components in all (2^26 in one accessor, as before). The loader's output still comes
  from the caller's allocator, which a caller loading untrusted assets should cap.
- **Size arithmetic is checked before it allocates (H4).** Products of caller-given counts wrapped to small sizes:
  - `sr_plane(2^32 − 1)` wrote through address 0;
  - `sr_sphere`, `sr_lattice_indices`, `sr_flat_heightmap`, `sr_downsample` and the mip chain's box step, and the
    sprite and line batches' `_with_capacity` filled or recorded buffers far smaller than their counts;
  - `sr_generate_brdf_lut(2^31)` got an 8-byte buffer for 2^62 texels.

  A new `_sr_size_mul` refuses a product past 2^62 or a negative count, and each of these returns 0 or an empty mesh
  instead.

### Fixed
- **glTF time and memory quadratic in the node count (M1):** a node table per children array, a walk from every node
  to its root, a node map per skin, a walk up from every root joint, and each animation channel compared with every
  earlier one. A 30,000-node chain took 900 MB; 20,000 nodes now take under 32 MiB.
- **Sprite and line draws made GPU buffers on every call (M2).** `SrSpritePipeline_draw` and `_draw_batched` and
  `SrLinePipeline_draw` now keep their buffers between draws, grown as needed. Each pass is submitted when it ends, so
  the next draw's write follows the last one's reads. The `draw_into_pass` forms still make theirs per call (the
  caller's pass can hold another draw). mabda leaks 48 bytes per buffer created (L41).
- **An environment map no longer holds six faces of mip-chain scratch (M4).** `sr_face_mip_chain` took two buffers
  of the face's size in exact form (2·n·96 bytes for f16) from the caller's allocator per face, so a 2048² HDR cube
  needed about 4.8 GB, and past about 4729² one buffer passed alloc's 2 GiB cap. Level 1 is now read straight from
  the face a pair of rows at a time, and the two working levels (5/16 of the face) come from the freelist and are
  freed per face. All 37 `face_mip_chain` rows are unchanged. The cost: `env/face_mip_chain_128_srgb` 1.48 → 1.62 ms
  (+9%), the freelist mapping fresh pages where the caller's arena reused them; the chain runs once per map load.
- **The acoustic decay curve with a tiny RT60 (M5).** Below about 7.7e-308, or with a long T, 6·ln 10·t/RT60 passed
  f64. Its error bound became ∞ or NaN, so a curve above the floor was drawn at it and one below it wasn't. 4 rows
  from `validate.py`'s model pin it.
- **`batch.cyr` documented a quarter of the vertex buffer the `_into` forms write (M7):** n × 32 bytes where they
  write n × 128.
- **Refusals no longer pass silently (M8).** `SrMaterial_new` returned a material with no bind group when mabda
  refused one; it now returns 0. `sr_create_brdf_lut_texture` used a refused (0) sampler; it is now `Err`. It also
  checks the size before generating the LUT, where an 8193² LUT once took minutes before the upload refused it.
- **GPU particle systems above 2,796,202 particles (L1).** Rust's `MAX_PARTICLES` (65,535 × 64) at 48 bytes each passes
  WebGPU's default 128 MiB storage binding, so 2.0.0 refused them and Rust's wgpu panics. The capacity is now also
  clamped to what binds (ADR 0002 #88).
- **`sr_create_storage_buffer` (L3)** returned its buffer when a write was refused, and copied an unaligned payload
  whole through a temporary. It now checks each write and sends only the last 1–3 bytes through one padded word.
- **Allocation failures in the acoustic portal's exact path (L4)** dereferenced a null big number;
  `sr_portal_to_lines` now returns 0, as documented. A test makes each of its big allocations fail in turn.
- **Mesh builders leave `out` empty when an allocation fails (L5)**: the heat map, height field, room mode,
  directivity balloon, pressure slice and shallow water.
- **Loops stop when the line batch can't grow (L6)**: the decay curve, the grid and the wire circle and sphere. A grid
  of 2^31 lines a side ran on for minutes.
- **A mip level past 31 (L8)** wrote past `_sr_ch_mult`'s table, and 4^lv passed i64. Levels past the 1 × 1 one are
  now clamped to it, which has the same value.
- **`SrLodChain_new` with a negative count (L9)** kept it, and `select` read before address 0; it now returns 0.
- **`sr_compose_trs` with `out` the translation's memory (L10)** read the translation after writing `out`; the header
  promises that an out pointer may alias an input.

### Changed
- **The thermal flux arrows of a uniform field (M6)** took the exact comparison at every cell, each |q| tying the
  largest. It is now taken once per distinct (|qx|, |qy|): 3.88 ms → 0.30 ms for a 32 × 32 field of (1/3, 1/7), and
  1.83 ms → 0.26 ms with its maximum given (`thermo/flux_uniform_32x32`, a new bench).
- **The pressure slice (L7)** reads each value once.
- **`SrSpritePipeline` and `SrLinePipeline` are 72 and 56 bytes** (were 48 and 40), holding `draw`'s buffers (M2).
  Only their `_new` functions make them.
- **The mesh pipeline's header (L2)** says that only the camera has per-draw slots: the material, lights and
  shadow-pass uniforms read their last write within one pass. Slots for them are on the 2.1.0 roadmap.
- **The roadmap** ([docs/development/roadmap.md](docs/development/roadmap.md)) holds open work only, organized into
  2.0.x, 2.1.0, 2.x, native backends and the upstream-gated list.
- **The bench process:** CLAUDE.md's work loop now runs `taskset -c 10 cyrius bench` twice and records the second run
  with `scripts/bench_record.py` (its new *Benchmarks* section). The Rust column stays 1.2.0's frozen run.

### Removed
- **`scripts/bench-history.sh`**, which re-measured the frozen Rust crate with `cargo` (the maintainer's decision; no
  Rust in `scripts/`).

### Performance
Against 2.0.0's recorded run (`a8891e2+wip`), both on one core (`taskset -c 10`), the second of two runs:
- `thermo/flux_uniform_32x32` (new, M6): 3.88 ms → 0.30 ms (−92%), measured against 2.0.0's code;
- `gltf/load_spec_ok`: 243.7 → 239.7 µs; `gltf/load_spec_float_stress`: 12.08 → 11.81 ms (−2%: H3's in-place reads
  cost nothing);
- `acoustic/pressure_slice_32x32`: 173.5 → 167.8 µs (−3%, L7);
- `env/face_mip_chain_128_srgb`: 1.48 → 1.62 ms (+9%, M4, above).

### Upstream
- **mabda (L41, filed):** the wgpu path's builders, descriptors and records come from the bump heap and are never
  freed: 48 bytes a buffer, 656 a bind group, 776 a layout, 4,112 a pipeline descriptor, 576 a pass descriptor, 80 a
  texture record, 48 a nested pass.

## [2.0.0] - 2026-12-04

soorat is ported to Cyrius. 2.0.0 renders what 1.2.0 rendered, with the same WGSL shaders, as a Cyrius library on
mabda's GPU layer; the Rust crate is frozen at 1.2.0 in `rust-old/`. Coming from 1.2: **[the migration
guide](docs/guides/migration-2.0.md)**. The development log, milestone by milestone, is
[docs/development/port-log.md](docs/development/port-log.md); every API difference from 1.2.0 is a row of
[ADR 0002](docs/adr/0002-port-api-divergences.md).

### Breaking
- **The language.** A Cyrius library: `SrType` records, `SrType_method` and `sr_function` functions, `SR_` constants;
  f32 values passed as their bits; records written to the caller's pointers and freed with `_drop`; arrays from an
  allocator the caller passes. Migration: guide §3.
- **The application owns the window and the GPU context** (D5). `Window::new`, `run`, `Window::winit_window`,
  `request_redraw` and `WindowConfig.fullscreen` are gone. `SrWindow_new_with_gpu(ctx, wl_display, wl_surface, w, h,
  cfg)` takes the application's mabda context and Wayland surface; the application runs the frame loop. Migration:
  guide §1 and `examples/basic.cyr`.
- **GPU types are mabda's.** No wgpu type in the API: the mabda context for device and queue, `MABDA_TEXFMT_*` for
  texture formats, mabda's objects for textures, buffers and passes, and mabda's own instance buffer, cube texture
  and profiler where 1.2 wrapped wgpu's. Migration: guide §2.
- **Errors are `SR_ERR_*` codes** in a value-form `Result`, without 1.2's message strings (mabda's reason stays on its
  error channel).
- **Cargo features are bundle profiles**: `dist/soorat.cyr` (no GPU) and `dist/soorat-<profile>.cyr`, each with the
  dependency it adds (the README's table). Migration: guide §4.

### Added
- **Several meshes in one pass, each with its own model** (ADR 0002 #7): per-draw uniform slots in the mesh and shadow
  pipelines (`SrMeshPipeline_update_camera_at`, `_draw_into_pass_at`; `SrShadowPipeline_update_uniforms_at`,
  `_render_slots`).
- **Keeping the depth buffer between mesh draws** (ADR 0002 #8): `SrMeshDrawParams.load_depth`.
- **A window surface per window**, any number on one context (mabda 4.5.1), with the surface's first listed alpha mode.
- **`examples/basic.cyr`**: Rust's `basic.rs`, ported.

### Changed
- **glTF** follows the glTF 2.0 specification: an invalid asset is refused whole, and CUBICSPLINE animation plays as
  the specification's cubic Hermite spline (1.2 dropped the tangents).
- **Images** decode through chitra (PNG, JPEG, BMP, GIF), up to 16,777,216 pixels.
- **Text** decodes UTF-8 itself: a malformed byte is one U+FFFD.
- **Logging** goes through sakshi, `soorat::<module>: <message>` at `tracing`'s levels, without the events' fields.

### Removed
- `egui_bridge` (Cyrius has no egui) and the `oracle` module (1.2's internal test hooks).
- `em_render` follows in 2.1.0; drm's connector and render-node queries wait on agnodrm.

### Fixed
- **Results are correct to the last bit.** Every expected value is derived from the mathematics or the specification,
  not from 1.2.0's outputs (ADR 0003), and the port computes each exactly and rounds once. 1.2.0 was off by up to a few
  ulps across matrix maths, colour and sRGB conversions, `lerp`, the scientific visualisations, the window's aspect
  ratio past 2^24 and more: ADR 0002 #32–#62 give each module's numbers. A 28,551-row corpus checks it, identical on
  x86_64, aarch64 and Windows PE.

### Verified
- **Tests:** 56 test files (430 of 1.2.0's 502 tests ported; 32 not applicable, 40 deferred with `em_render`'s 37 among
  them), every one identical on three targets. 18 GPU programs on the Radeon, the class G scenes compared bit for bit
  or within derived ranges; a Wayland window from Hyprland.
- **Surface:** 768 of 1.2.0's 912 public items ported; 119 not carried and 25 deferred, each with its reason.
- **Benchmarks:** all 35 of 1.2.0's benchmarks twinned (`docs/benchmarks-rust-v-cyrius.md`).

### Known gaps
- The corpus `sprite_grid` scene (translucent sprites over an sRGB atlas) isn't class G checked: it needs stated
  bounds for sRGB decoding on sampling and for blending, which are not decided. The example's opaque grid is checked.

## [1.2.0] - 2026-11-15

**The final Rust release**, and the oracle for the Cyrius port (`docs/development/soorat-port-plan.md`, D1 and D2). It is a minor release because it adds public API: `PostProcessPipeline::set_bloom`/`clear_bloom`, `PostProcessUniforms::with_bloom_intensity` and the hidden `oracle` feature.

### Added
- **oracle** (hidden, non-default `oracle` feature): read-only hooks for the Cyrius port's golden-value generator (`docs/development/soorat-port-plan.md`, D1). They expose the crate-private helpers behind the public API: `math_util` and `viz`; animation's keyframe bracket, interpolation, slerp, sampler pairing and joint transforms; environment's sRGB/f16 conversions, sRGB decode table, face encode/decode, downsample and mip chain; the shadow atlas tile math; and the mesh normal matrix. **Not public API**: the module is `#[doc(hidden)]`, carries no stability promise and is not part of `full`. `tests/oracle.rs` (18 tests) checks that each hook agrees with the public path it backs, and that calling the hooks changes no public output.
- **postprocess**: `PostProcessPipeline::set_bloom` and `clear_bloom`, and `PostProcessUniforms::with_bloom_intensity`. They make the bloom composite (`fs_main` and bind group 1) reachable; see Fixed.
- 22 new tests (479 → 501 with all features): 18 oracle-hook tests, 2 GPU regression tests (damping, bloom) and 2 unit tests (bloom intensity, free surface). No benchmarked CPU path changed apart from the joint-matrix refactor (A/B under Changed).

### Changed
- `Skeleton::compute_joint_matrices` now goes through the extracted `animation::world_transforms` and `local_transform`, and environment maps build their mips through `face_mip_chain` and `srgb8_decode_table`. These are the same functions the oracle exposes. Output is unchanged, bit for bit. Speed is unchanged too: a same-machine A/B run of the old and new code, three alternating runs each, gave `compute_joints_16` 285–288 ns before and 275–286 ns after, `compute_joints_64` 1.10–1.18 µs before and 1.12–1.16 µs after, and `compute_joints_64_unsorted` 1.43–1.49 µs before and 1.42–1.49 µs after.

### Fixed
- The environment-map box downsample panicked on a zero size or a short input (unreachable from the public API, which validates both) → it returns an empty image.
- **Particle damping depended on the frame rate.** The compute shader multiplied velocity by `damping` once per step, so at 30 fps velocity decayed half as much per second as at 60 fps. `SimParams::damping` is now the factor per 1/60 s reference step, applied as `damping^(delta_time · 60)`, which is identical at 60 Hz. A GPU regression test fails on the old shader (x = 0.01667 against the expected 0.00833 at dt = 1/30).
- **Bloom was never composited.** `PostProcessPipeline` built only the `fs_no_bloom` entry point, so `BloomPipeline` output could not reach the image. Binding a bloom texture with `set_bloom` now switches to `fs_main`, which adds `bloom × intensity` before exposure and tone mapping. Without one, rendering is unchanged. A GPU test checks 0 → 0.5 → 0 as bloom is bound and cleared.

### Performance
- No performance change. The release run (2026-11-15T21:19Z) sits a median 7 % above the morning's final 1.1.0 run across all 35 benchmarks. That includes code untouched since then (`color/from_hex` +8 %, `shadow/directional_matrix` +10 %, `screenshot/encode_png_256` +15 %), so the shift is machine state, not code. The one benchmarked path this release touched (joint matrices) showed no difference in a same-machine A/B run (see Changed).

### Documentation
- **Known limitation, decided 2026-11-15:** glTF `CUBICSPLINE` samplers keep each key's value and drop its tangents, so playback between keys is linear (slerp for rotations). Values at key times are exact. A fix needs tangent storage in `Keyframe`/`AnimationChannel`, which would break their public struct literals, so Hermite interpolation lands in the Cyrius port (soorat 2.0, port plan ADR 0002 #13). `load_gltf_animations` documents this.
- `fluid_render::shallow_water_to_mesh`: pravash's `height` is the surface elevation η (depth is `height − ground`), so the mesh is already the free surface over any bathymetry. The 1.1.0 roadmap item "render `ground + height`" was wrong and is withdrawn; a regression test locks in the correct behaviour.

## [1.1.0] - 2026-11-15

### Changed

#### Language & dependencies (2026-11)
- **MSRV 1.89 → 1.100** (`rust-version = "1.100"`); edition 2024 remains the latest edition. selah 0.30 already requires 1.100, and impetus/pravash/bijli/ushma require 1.99.
- **Dependencies updated to latest compatible**: wgpu 29.0.1 → 29.0.4, ranga 0.29 → 1.0 (`PixelBuffer` accessors), selah 0.29 → 0.30, pollster 0.4 → 1.0, hisab 1.3 → 1.4, impetus 1.3 → 1.4, pravash 1.2 → 1.3, goonj 1.1 → 1.4.3, bijli 1.1 → 1.2, ushma 1.3 → 1.4, uuid 1.23 → 1.29, chrono 0.4.44 → 0.4.45; patch/minor floors raised for the rest.
- **wgpu stays on 29.x** — mabda 1.0.0 (the final Rust mabda) requires `wgpu ^29`; see `docs/development/dependency-watch.md`.
- **`hisab` is now optional** — only `acoustics` uses it, so the default build no longer pulls hisab/glam.
- `image` gains the `bmp` codec — `ScreenshotFormat::Bmp` previously failed at runtime unless another crate enabled it.
- `deny.toml` checks the all-features graph; stale `paste` advisory ignore and unused license allowances removed; `ttf-parser` (unmaintained, via winit → sctk-adwaita) ignored with justification.
- CI: clippy/test/doc/coverage on all features, macOS on `full`, new MSRV (1.100) job.

#### Behavior (2026-11 audit)
- **Visualization grids must be backed by their data** — a grid whose `product(dims)` exceeds its value count now yields an empty mesh (with a warning) instead of zero-filling, so output size stays proportional to input size.
- **Signed color modes are centred on zero** (`v / max|v|`) instead of on the data's midpoint — zero now always renders black (EM `Signed`, acoustic `SignedPressure`).
- **EM `Magnitude` mode colors `|v|`** (it colored the signed value, so −1 and +1 differed).
- **Field lines share one normalization** across all lines (weak lines no longer look as hot as strong ones).
- **Radiation patterns are looked up by azimuth φ** (bijli's NF2FF angles), with wrap-around, and the in-plane pattern fades toward the poles (previously looked up by polar θ, losing half the pattern).
- **Coupled decay curves fall** from 0 dB at `origin` (they rose as energy decayed).
- **Acoustic ray segments** are colored by the energy they carry (full energy to the first bounce).
- Shadow pass uses an explicit regular light view + `Face::Back` (same triangles rendered as before; the previous mirrored basis made `Face::Front` act as back-face culling).
- `RenderGraph::add_pass` with an existing name updates that pass instead of orphaning a duplicate.
- `SpriteBuffers` grow geometrically (×1.5) and cap at `MAX_SPRITES_PER_BATCH`.
- `DepthBuffer` textures are also `TEXTURE_BINDING` (sampleable, e.g. for SSAO).

#### Attributes (Sprint 2)
- `#[must_use]` added to ~50 pure functions across 17 files.
- `#[inline]` added to ~15 hot-path functions.
- `#[non_exhaustive]` added to `AnimationProperty` enum.
- `#[deprecated]` added to `Material` re-export (use `MaterialUniforms` for PBR).

#### Observability (Sprint 2)
- `tracing::debug!` spans added to 22 functions across 12 files (all pipelines, glTF loading, screenshot, DRM, particles, render graph).

### Added
- `shadow::directional_light_matrix_at(direction, center, extent, near, far)` — shadow frustum centred on a point (the existing function is anchored at the world origin, now documented).
- `Texture::from_rgba_linear` — `Rgba8Unorm` upload for non-color data (LUTs, normal/roughness maps).
- `Color::to_rgba8` — clamped, rounded 8-bit conversion.
- `GpuParticleSystem::live_count`, `GpuParticleSystem::capacity`, `gpu_particles::MAX_PARTICLES`.
- `tests/shaders.rs` — naga parse + validation of all 9 WGSL shaders (no GPU needed; first time `pbr_skinned.wgsl` is compiled anywhere).
- `tests/gpu_smoke.rs` — builds every pipeline and renders offscreen frames on a real adapter (skips without one).
- In-memory GLB fixtures for loader tests; winding checks for every mesh generator.
- Docs: `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, `docs/development/threat-model.md`, `docs/development/dependency-watch.md`.
- 71 new tests (408 → 479 with all features); 6 new benchmarks.

#### Tests (Sprint 3)
- 34 new tests (374 → 408): math edge cases (9), div-by-zero regression (6), error conversion (5), render graph cycles (1), animation crash (3), primitive zero-input (3), feature-gated adversarial (5), additional edge cases (2).

### Performance

Baseline `86ffcb6` (2026-11-15T05:07Z) vs final audit run (2026-11-15T05:48Z), same machine/toolchain. Untouched benchmarks varied by up to ~±15% between runs, so only changes well beyond that band are listed.

- terrain/generate_32x32: 16.05 µs → 11.87 µs (−26%) — shared height-field builder precomputes sanitized heights once instead of 5 bounds-checked lookups per vertex.
- terrain/generate_64x64: 60.84 µs → 45.52 µs (−25%).
- animation/compute_joints_16: 380.74 ns → 277.16 ns (−27%) — single-pass world/joint matrix construction on the sorted fast path.
- animation/compute_joints_64: 1.56 µs → 1.10 µs (−29%).
- shadow/directional_matrix: 24.08 ns → 19.01 ns (−21%) — `proj · view` built directly instead of a general 4×4 multiply (also covers the new centred variant, 19.82 ns).
- New baselines: terrain/generate_256x256 701.75 µs, animation/compute_joints_64_unsorted 1.43 µs, animation/sample_rotation_64x32 3.13 µs (slerp + binary search), primitives/sphere_32x16 5.18 µs, screenshot/encode_png_256 403.21 µs.

### Fixed

#### Rendering correctness (2026-11 audit)
- **Normal matrix uploaded transposed** — `CameraUniforms::set_model` produced M⁻¹ instead of M⁻ᵀ, so rotated meshes were lit as if rotated the opposite way (a +X normal under a 90° Z rotation became −Y).
- **Environment-map mips were never written** — cubemaps allocated a full mip chain but uploaded only mip 0; wgpu zero-fills the rest, so specular IBL went black for roughness ≥ 0.25 and irradiance darkened when minified. Mip chains are now generated on the CPU (2×2 box filter in linear space, sRGB and f16 aware).
- **BRDF LUT uploaded as sRGB** — sampling decoded the linear scale/bias, making specular IBL 2–4× too dark; now `Rgba8Unorm` with a bilinear sampler.
- **Inward-facing meshes** (culled by back-face culling): `primitives::sphere`, cylinder caps, every viz heatmap (acoustic, EM 2D/3D, thermal), SPH particle quads, directivity and radiation balloons.
- **SSAO** reconstructed the centre pixel's view position with Y flipped.
- **Shadow lookups**: per-fragment perspective divide (perspective light matrices were wrong), `textureSampleCompareLevel` instead of `textureSampleCompare` after non-uniform early returns (rejected by WebGPU/Tint).
- **Skinned shader**: weights renormalized; tangents transformed by the model matrix and re-orthogonalized.
- **`SpritePipeline::draw_batched` overran its index buffer** for batches above 16,383 sprites (wgpu validation panic); now clamped and logged.
- **`WindowConfig::fullscreen` was ignored**.
- Sprite/line projection uniforms initialized to an all-zero matrix (documented as identity).

#### Animation (2026-11 audit)
- Rotation channels were lerped component-wise (non-unit quaternions shrank/sheared joints mid-blend) → shortest-path slerp.
- `STEP` and `CUBICSPLINE` samplers were ignored; cubic-spline outputs (3 per key) were paired with the wrong times.
- Channels targeting non-joint nodes animated joint 0.
- Joints listed before their parents (allowed by glTF) were treated as roots; cycles are now broken safely.
- Negative times wrapped incorrectly; NaN times produced NaN poses.

#### Robustness / untrusted input (2026-11 audit)
- glTF: unchecked `offset + length` for image buffer views; primitives with out-of-range indices (GPU out-of-bounds reads) or non-triangle modes are skipped.
- Textures larger than the device's `max_texture_dimension_2d` returned a wgpu validation panic → `RenderError::Texture`.
- Visualization: NaN/±inf samples panicked the heat map in debug builds (`Color::new` assert) or produced NaN colors; unbounded segment counts; unchecked grid products; stale/zero `max_magnitude` produced arrows up to 10¹⁶ long; thermal alpha outside [0, 1]; shallow-water meshes with NaN normals or panics on inconsistent public fields, and a dx/2 centring error.
- Zero-size `DepthBuffer`/`HdrFramebuffer`/`ShadowMap`/`ShadowAtlas`/`GpuParticleSystem` (e.g. minimized window) tripped wgpu validation → clamped to 1.
- `ShadowAtlas`/`tile_viewport`/`tile_uv` divided by zero when `tile_size > size`.
- Cascade splits produced NaN for `far ≤ 0` or NaN inputs.
- `GpuParticleSystem` read back past its buffer when `particle_count` exceeded capacity, and could exceed the dispatch limit.
- `UvRect::from_pixel_rect` / `BitmapFont::glyph_uv` integer overflow; terrain vertex-count overflow; terrain edge normals used a halved slope.
- `BloomPipeline::new` discarded the pipeline error (now logged).

#### Correctness (Sprint 1)
- **Eliminated all `expect()`/`assert_eq!()` in library code** — 15 panic sites across 8 files converted to `Result` propagation.
- **PBR specular denominator** — clamped entire `4.0 * NdotV * NdotL` denominator to prevent specular spikes at grazing angles.
- **Shadow coord z check** — objects behind shadow light now correctly marked as lit (`coords.z < 0.0`).
- **Animation parent-joint logic** — broken `any(|_| false)` replaced with correct parent search in glTF skeleton loading.
- **`from_ior()` dead parameter** — computed Fresnel reflectance (F0) now stored for shader access.
- **`flatten_mat4` doc** — corrected to reflect column-major flatten (no transpose).
- **Division-by-zero guards** — `UvRect::from_pixel_rect`, `BloomUniforms::new`, `BitmapFont::glyph_uv`, cascade splits, terrain generation.
- **Checked integer casts** — `batch.rs` u16/u32 indices, `mesh_pipeline.rs` index count, `terrain.rs` saturating_add.
- **NaN guard** — `vector_field_to_arrows` now skips non-finite magnitudes.

#### Code Quality (Sprint 2)
- **Extracted shared viz helpers** — `visualization_heat_map()`, `signed_value_color()`, `normal_to_basis()` deduplicated from 4→1 copies.
- **TextureCache triple lookup** — replaced `contains_key`×2 + `get` with single `entry()` call.
- **Error chain preservation** — `From<mabda::GpuError>` now uses `format!("{other:#}")` for full context.
- **gltf_loader label allocation** — `format!()` in loop replaced with reusable `write!` buffer.

## [1.0.0] - 2026-03-29

### Added

#### Core
- `Window` struct — winit window + wgpu surface, `run()` event loop, resize handling.
- `Window::new_with_gpu()` — multi-window support sharing a `GpuContext`.
- `GpuContext` / `GpuContextBuilder` — GPU device lifecycle delegated to mabda.
- `FrameProfiler` — CPU frame timing with EMA smoothing, FPS counter, per-pass timing.
- `FrameProfiler::with_alpha()` — configurable EMA smoothing factor.
- `GpuTimestamps` — wgpu timestamp queries for per-pass GPU timing (feature-detected).
- `GpuCapabilities` — adapter name, backend, feature/limit queries, `meets_requirements()`.
- `RenderError` enum with `#[non_exhaustive]` — Model, Screenshot variants.
- `Color` type with constants, hex/rgba8 constructors, lerp, wgpu conversion.
- `Vertex2D`, `Vertex3D`, `SkinnedVertex3D` — bytemuck Pod/Zeroable vertex types.
- `math_util` — shared matrix/vector operations (pub(crate)).

#### 2D Sprites
- `SpritePipeline` — WGSL shader, orthographic projection, alpha blending.
- `SpritePipeline::draw_batched()` — multi-texture draw, one call per texture group.
- `SpritePipeline::draw_with_buffers()` — zero per-frame GPU allocation via `SpriteBuffers`.
- `Sprite` with builder API, `SpriteBatch` with z-sort, `UvRect` for atlas regions.
- `FrameStats` (draw_calls, triangles, sprites) returned from all draw methods.
- `batch_to_vertices_u32()` — u32 index path, no sprite count limit.

#### Textures
- `Texture` — `from_bytes` (PNG/JPEG), `from_color`, `from_rgba`, `white_pixel`.
- `TextureCache` — single HashMap with `get_or_load()` lazy loading.
- `RenderTarget` / `RenderTargetBuilder` — offscreen framebuffer with `read_pixels()`.

#### 3D PBR Rendering
- `MeshPipeline` — PBR shader (Cook-Torrance/GGX/Fresnel-Schlick via prakash).
- Multi-light PBR — up to 8 lights (directional, point, spot) per draw call.
- `CameraUniforms` — view_proj, model, camera_pos, inverse-transpose normal matrix.
- `Mesh`, `Material`, `MaterialUniforms` — GPU vertex/index buffers, PBR material helpers.
- `SkinnedVertex3D` + `pbr_skinned.wgsl` — vertex skinning + tangent-space normal mapping.
- BRDF LUT precomputation via prakash (feature: `optics`).

#### glTF Loading
- `gltf_loader::load_model()` — zero-copy buffer borrowing, embedded textures.
- `animation::load_gltf_animations()` — skins, joints, animation channels.

#### Shadows
- `ShadowMap` + `ShadowPipeline` — depth-only pass, PCF 3x3 soft shadows.
- `CascadedShadowMap` — 1–4 cascades with practical split scheme.
- `ShadowAtlas` — single depth texture subdivided into tiles for multiple lights.
- `PointShadowMap` — 6-face cube shadow maps for point lights.

#### Lighting
- `GpuLight` — directional, point, and spot light types.
- `LightArrayUniforms` — up to 8 lights with ambient color.
- `EnvironmentMap` + `IblBindGroup` — image-based lighting.

#### Animation
- `Skeleton`, `Joint`, `AnimationClip`, `JointUniforms` — 128-joint skinned animation.

#### Debug Rendering
- `LinePipeline` + `LineBatch` — wireframe lines, shapes, grid, collider outlines.

#### Post-Processing
- `PostProcessPipeline` — Reinhard + ACES filmic tone mapping.
- `HdrFramebuffer` — Rgba16Float render target for linear HDR.
- `BloomPipeline` — threshold → separable 9-tap Gaussian blur (H/V passes).
- `SsaoPipeline` — screen-space ambient occlusion with hemisphere sampling.

#### World / UI / Text
- `TerrainConfig` + `generate_terrain()` — heightmap → mesh with computed normals.
- `BitmapFont` + `TextBatch` — monospace glyph atlas.
- `UiPanel`, `UiLabel`, `UiBatch` — screen-space overlay rendering.

#### Instanced Rendering + Compute + LOD
- `InstanceBuffer` — GPU instance buffer with 1.5× exponential growth.
- `ComputePipeline` + `PingPongBuffer` — compute dispatch utilities.
- `GpuParticleSystem` — GPU-driven particle simulation.
- `LodChain`, `TerrainLod` — distance-based mesh/resolution selection.
- `RenderGraph` — topological pass ordering with cycle detection.

#### Fluid Rendering (pravash integration)
- `particles_to_quads()`, `particles_to_billboards()`, `shallow_water_to_mesh()`.
- `FluidColorMode` — Solid, Velocity, Density, Pressure coloring.
- Feature flag: `fluids`.

#### Acoustic Visualization (goonj integration)
- `ray_paths_to_lines()` — acoustic ray paths with energy-based color fading.
- `pressure_map_slice()` — XZ-plane pressure heatmaps.
- `mode_pattern_to_mesh()` — standing wave height-field meshes.
- `portal_to_lines()` — wireframe portals with normal arrows.
- `directivity_balloon_to_mesh()` — gain-deformed sphere meshes.
- `coupled_decay_to_lines()` — double-slope energy decay curves.
- Feature flag: `acoustics`.

#### Electromagnetism Visualization (bijli integration)
- `field_slice_2d_to_mesh()` / `field_slice_3d_to_mesh()` — FDTD field heatmaps.
- `field_lines_to_lines()` — magnitude-colored field line polylines.
- `charges_to_lines()` — wireframe charge spheres (red=positive, blue=negative).
- `radiation_pattern_to_mesh()` — far-field polar balloon with gain-based deformation.
- `vector_field_to_arrows()` — arrow glyphs with 4-line arrowheads.
- Feature flag: `em`.

#### Thermodynamics Visualization (ushma integration)
- `thermal_grid_to_mesh()` — temperature heatmaps with temperature or alpha-blend coloring.
- `temperature_profile_to_lines()` — heat-mapped 1D profile line strips.
- `cycle_diagram_to_lines()` — T-s and P-v cycle diagrams.
- `thermal_network_to_lines()` — circular node-link diagrams.
- `heat_flux_to_arrows()` — 2D heat flux arrow glyphs.
- Feature flag: `thermo`.

#### Screenshot (selah integration)
- `capture_screenshot()`, `capture_screenshot_region()` — GPU readback to `selah::Screenshot`.
- `annotate_capture()`, `redact_capture()` — annotation and PII redaction bridges.
- `copy_to_clipboard()` — Wayland/X11 clipboard via selah.
- Feature flag: `screenshot`.

#### Integration
- `egui_bridge` — salai editor viewport integration.
- `Texture::from_pixel_buffer()` — ranga PixelBuffer support (feature: `ranga`).
- `LineBatch::collider()` — impetus ColliderShape wireframes (feature: `physics-debug`).

#### Safety & Correctness
- Zero `unwrap()`/`panic!()` in library code — all fallible paths return `Result`.
- Integer overflow protection via `checked_mul()`/`saturating_mul()` in buffer calculations.
- Zero-size validation on textures, render targets, projections.
- Cycle detection in render graph topological sort.
- Division-by-zero guards on all projection/transform functions.

#### Attributes
- `#[must_use]` on all pure functions.
- `#[inline]` on hot-path functions.
- `#[non_exhaustive]` on all public enums.

#### Observability
- `tracing` spans on all GPU resource creation and cache operations.
- Warnings on degenerate matrices, zero-size resources, graph cycles.

## [0.24.3] - 2026-03-25

Initial tagged release — core rendering, PBR pipeline, shadows, post-processing,
fluid/acoustic visualization, screenshot capture, audit hardening. See git history
for detailed pre-release changes.
