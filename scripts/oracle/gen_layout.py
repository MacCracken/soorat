#!/usr/bin/env python3
"""soorat's GPU layouts: generates src/layout.cyr, tests/layout_probe.cyr and tests/golden/layout.tsv from one table
(port plan §3.1, M1; ADR 0003, Part 0d).

    python3 -I -B scripts/oracle/gen_layout.py .           # write the three files
    python3 -I -B scripts/oracle/gen_layout.py . --check   # exit 1 if any is stale or the table disagrees

TABLE lists every GPU-facing `#[repr(C)]` type of Rust 1.2.0 with its fields' Cyrius types, as probe P1 found them
(port-parity §1.1: packed nested f32 structs reproduce all 217 offsets). **The correct layout** (ADR 0003) is the
GPU's, by an independent model (`model_rows`): a uniform or storage type is laid out by WGSL's memory layout rules
(alignment and size of scalars, vectors, matrices, arrays and structs; the uniform address space's constraints) on
its shader struct, as declared in SHADER_STRUCTS; a vertex type by its attributes' formats packed in order
(VERTEX_FORMATS: WebGPU's offsets and stride, each format checked against the shader's `@location` input). SHADER_STRUCTS
is checked member for member against the shaders: soorat's own in shaders/ (M6 ports them there, verbatim), and
rust-old/src's for one not ported yet. Before
writing anything the script lays the table out (packed, no padding: every field is 4-byte aligned already) and checks
every size and offset against the model. The written files:
- **src/layout.cyr**: the struct declarations. Cyrius has no array fields, so `joints: [[f32; 16]; 128]` becomes the
  indexed fields `joints_0` … `joints_127` (scripts/surface_parity.py's FIELD_RENAMES lists them).
- **tests/layout_probe.cyr**: one function per type that measures it in Cyrius (P1's technique: a marker written
  into each field's first scalar, then found in the bytes), for tests/parity.tcyr's `layout` rows and
  tests/layout.tcyr. So the replay checks what the compiler lays out, not this table.
- **tests/golden/layout.tsv**: the model's size and field offsets for each type (class A).
Stdlib only.
"""
import os
import re
import sys

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else ".")
CHECK = "--check" in sys.argv

# The building blocks: Rust's [f32; 2|3|4], [u32; 4] and [[f32; 4]; 4] / [f32; 16].
BASE = [
    ("SrV2", [("x", "f32"), ("y", "f32")]),
    ("SrV3", [("x", "f32"), ("y", "f32"), ("z", "f32")]),
    ("SrV4", [("x", "f32"), ("y", "f32"), ("z", "f32"), ("w", "f32")]),
    ("SrU4", [("x", "u32"), ("y", "u32"), ("z", "u32"), ("w", "u32")]),
    ("SrM4", [("c0", "SrV4"), ("c1", "SrV4"), ("c2", "SrV4"), ("c3", "SrV4")]),
]

# (Rust type, its module or None for one soorat added (Cyrius only), [(field, Cyrius type, array length or 0)]), in tests/golden/layout.tsv's order.
TABLE = [
    ("GpuParticle", "gpu_particles", [("position", "SrV4", 0), ("velocity", "SrV4", 0), ("color", "SrV4", 0)]),
    ("SimParams", "gpu_particles",
     [("delta_time", "f32", 0), ("gravity_y", "f32", 0), ("damping", "f32", 0), ("particle_count", "u32", 0)]),
    ("PostProcessUniforms", "postprocess", [("params", "SrV4", 0)]),
    ("ColorGrading", None, [("brightness", "f32", 0), ("contrast", "f32", 0), ("saturation", "f32", 0),
                            ("vibrance", "f32", 0), ("hue_shift", "f32", 0), ("vignette", "f32", 0), ("_changes", "u32", 0),
                            ("_encodes", "u32", 0)]),
    ("JointUniforms", "animation", [("joint_count", "SrV4", 0), ("joints", "SrM4", 128)]),
    ("BloomUniforms", "hdr", [("params", "SrV4", 0), ("texel_size", "SrV4", 0)]),
    ("LineVertex", "debug_draw", [("position", "SrV3", 0), ("color", "SrV4", 0)]),
    ("GpuLight", "lights",
     [("position_type", "SrV4", 0), ("direction_range", "SrV4", 0), ("color_intensity", "SrV4", 0),
      ("spot_params", "SrV4", 0)]),
    ("LightArrayUniforms", "lights", [("ambient", "SrV4", 0), ("light_count", "SrV4", 0), ("lights", "SrGpuLight", 8)]),
    ("MaterialUniforms", "pbr_material",
     [("base_color_factor", "SrV4", 0), ("metallic", "f32", 0), ("roughness", "f32", 0), ("_pad0", "f32", 0),
      ("_pad1", "f32", 0)]),
    ("ModelMaterialUniforms", None,
     [("base_color_factor", "SrV4", 0), ("emissive_factor", "SrV3", 0), ("alpha_cutoff", "f32", 0),
      ("metallic", "f32", 0), ("roughness", "f32", 0), ("normal_scale", "f32", 0), ("occlusion_strength", "f32", 0),
      ("alpha_mode", "u32", 0), ("_normal_parts", "u32", 0), ("_pad0", "f32", 0), ("_pad1", "f32", 0)]),
    ("HairLook", None,
     [("root_color", "SrV3", 0), ("variation", "f32", 0), ("tip_color", "SrV3", 0), ("fade", "f32", 0),
      ("shine_color", "SrV3", 0), ("shine", "f32", 0), ("hardness", "f32", 0), ("hairs", "u32", 0),
      ("points", "u32", 0), ("fiber", "f32", 0)]),
    ("GroundLayer", None,
     [("color", "SrV3", 0), ("metres", "f32", 0), ("roughness", "f32", 0), ("metallic", "f32", 0),
      ("normal_scale", "f32", 0), ("occlusion_strength", "f32", 0)]),
    ("GroundUniforms", None,
     [("layers", "SrGroundLayer", 4), ("size", "SrV2", 0), ("height_depth", "f32", 0), ("_normal_parts", "u32", 0),
      ("_colors", "u32", 0), ("_normals", "u32", 0), ("_roughs", "u32", 0), ("_heights", "u32", 0)]),
    ("CloudUniforms", None,
     [("origin", "SrV2", 0), ("spacing", "SrV2", 0), ("drift", "SrV2", 0), ("base", "f32", 0), ("top", "f32", 0),
      ("to_sun", "SrV3", 0), ("extinction", "f32", 0), ("sun", "SrV3", 0), ("reaches", "f32", 0), ("sky", "SrV3", 0),
      ("metres", "f32", 0), ("shape", "u32", 0), ("steps", "u32", 0), ("light_steps", "u32", 0), ("_noise", "u32", 0)]),
    ("SsaoUniforms", "ssao", [("params", "SrV4", 0), ("projection", "SrM4", 0), ("inv_projection", "SrM4", 0)]),
    ("CameraUniforms", "mesh_pipeline",
     [("view_proj", "SrM4", 0), ("model", "SrM4", 0), ("camera_pos", "SrV4", 0), ("normal_matrix_0", "SrV4", 0),
      ("normal_matrix_1", "SrV4", 0), ("normal_matrix_2", "SrV4", 0)]),
    ("LightUniforms", "mesh_pipeline",
     [("ambient_color", "SrV4", 0), ("light_direction", "SrV4", 0), ("light_color", "SrV4", 0),
      ("light_view_proj", "SrM4", 0)]),
    ("ShadowPassUniforms", "mesh_pipeline", [("light_view_proj", "SrM4", 0), ("shadow_map_size", "SrV4", 0)]),
    ("ShadowUniforms", "shadow", [("light_view_proj", "SrM4", 0), ("model", "SrM4", 0)]),
    ("CascadeUniforms", "shadow", [("splits", "SrV4", 0), ("matrices", "SrM4", 4)]),
    ("Vertex2D", "vertex", [("position", "SrV2", 0), ("tex_coords", "SrV2", 0), ("color", "SrV4", 0)]),
    ("Vertex3D", "vertex",
     [("position", "SrV3", 0), ("normal", "SrV3", 0), ("tex_coords", "SrV2", 0), ("color", "SrV4", 0)]),
    ("SkinnedVertex3D", "vertex",
     [("position", "SrV3", 0), ("normal", "SrV3", 0), ("tex_coords", "SrV2", 0), ("color", "SrV4", 0),
      ("tangent", "SrV4", 0), ("joints", "SrU4", 0), ("weights", "SrV4", 0)]),
    ("InstanceData", "instancing", [("model", "SrM4", 0), ("color", "SrV4", 0)]),
]

SIZES = {"f32": 4, "u32": 4}

# The types soorat added to Rust's: their ADR 0002 rows.
CYRIUS_ONLY = {"ModelMaterialUniforms": 90, "ColorGrading": 91, "HairLook": 95, "GroundLayer": 108,
               "GroundUniforms": 108, "CloudUniforms": 109}

# ── The correct layout (ADR 0003): WGSL's memory layout, and the vertex formats ─────────────────────────────────────

# The shader structs each uniform or storage type is bound to: (shader file, struct) → its members (name, WGSL type),
# copied from the shaders (shaders/*.wgsl, rust-old/src's until M6 ports each; checked against them). LightUniforms is
# bound by no shader there: its members are its Rust fields' WGSL types ([f32; 4] a vec4<f32>, [f32; 16] a mat4x4<f32>),
# file None.
SHADER_STRUCTS = {
    ("gpu_particles.wgsl", "Particle"): [("position", "vec4<f32>"), ("velocity", "vec4<f32>"), ("color", "vec4<f32>")],
    ("gpu_particles.wgsl", "SimParams"): [("delta_time", "f32"), ("gravity_y", "f32"), ("damping", "f32"),
                                          ("particle_count", "u32")],
    ("postprocess.wgsl", "PostProcessUniforms"): [("params", "vec4<f32>")],
    ("postprocess.wgsl", "ColorGrading"): [("brightness", "f32"), ("contrast", "f32"), ("saturation", "f32"),
                                           ("vibrance", "f32"), ("hue_shift", "f32"), ("vignette", "f32"),
                                           ("changes", "u32"), ("encodes", "u32")],
    ("pbr_skinned.wgsl", "JointUniforms"): [("joint_count", "vec4<f32>"), ("joints", "array<mat4x4<f32>, 128>")],
    ("bloom.wgsl", "BloomUniforms"): [("params", "vec4<f32>"), ("texel_size", "vec4<f32>")],
    ("pbr.wgsl", "GpuLight"): [("position_type", "vec4<f32>"), ("direction_range", "vec4<f32>"),
                               ("color_intensity", "vec4<f32>"), ("spot_params", "vec4<f32>")],
    ("pbr.wgsl", "LightArrayUniforms"): [("ambient", "vec4<f32>"), ("light_count", "vec4<f32>"),
                                         ("lights", "array<GpuLight, 8>")],
    ("pbr.wgsl", "MaterialUniforms"): [("base_color_factor", "vec4<f32>"), ("metallic", "f32"), ("roughness", "f32"),
                                       ("_pad0", "f32"), ("_pad1", "f32")],
    ("model.wgsl", "MaterialUniforms"): [("base_color_factor", "vec4<f32>"), ("emissive_factor", "vec3<f32>"),
                                         ("alpha_cutoff", "f32"), ("metallic", "f32"), ("roughness", "f32"),
                                         ("normal_scale", "f32"), ("occlusion_strength", "f32"), ("alpha_mode", "u32"),
                                         ("normal_parts", "u32"), ("_pad0", "f32"), ("_pad1", "f32")],
    ("hair.wgsl", "HairLook"): [("root_color", "vec3<f32>"), ("variation", "f32"), ("tip_color", "vec3<f32>"),
                                ("fade", "f32"), ("shine_color", "vec3<f32>"), ("shine", "f32"), ("hardness", "f32"),
                                ("hairs", "u32"), ("points", "u32"), ("fiber", "f32")],
    ("ground.wgsl", "GroundLayer"): [("color", "vec3<f32>"), ("metres", "f32"), ("roughness", "f32"), ("metallic", "f32"),
                                     ("normal_scale", "f32"), ("occlusion_strength", "f32")],
    ("ground.wgsl", "GroundUniforms"): [("layers", "array<GroundLayer, 4>"), ("size", "vec2<f32>"),
                                        ("height_depth", "f32"), ("normal_parts", "u32"), ("colors", "u32"),
                                        ("normals", "u32"), ("roughs", "u32"), ("heights", "u32")],
    ("clouds.wgsl", "CloudUniforms"): [("origin", "vec2<f32>"), ("spacing", "vec2<f32>"), ("drift", "vec2<f32>"),
                                       ("base", "f32"), ("top", "f32"), ("to_sun", "vec3<f32>"), ("extinction", "f32"),
                                       ("sun", "vec3<f32>"), ("reaches", "f32"), ("sky", "vec3<f32>"), ("metres", "f32"),
                                       ("shape", "u32"), ("steps", "u32"), ("light_steps", "u32"), ("noise", "u32")],
    ("model.wgsl", "JointUniforms"): [("joint_count", "vec4<f32>"), ("joints", "array<mat4x4<f32>, 128>")],
    ("ssao.wgsl", "SsaoUniforms"): [("params", "vec4<f32>"), ("projection", "mat4x4<f32>"),
                                    ("inv_projection", "mat4x4<f32>")],
    ("pbr.wgsl", "CameraUniforms"): [("view_proj", "mat4x4<f32>"), ("model", "mat4x4<f32>"), ("camera_pos", "vec4<f32>"),
                                     ("normal_matrix_0", "vec4<f32>"), ("normal_matrix_1", "vec4<f32>"),
                                     ("normal_matrix_2", "vec4<f32>")],
    (None, "LightUniforms"): [("ambient_color", "vec4<f32>"), ("light_direction", "vec4<f32>"),
                              ("light_color", "vec4<f32>"), ("light_view_proj", "mat4x4<f32>")],
    ("pbr.wgsl", "ShadowUniforms"): [("light_view_proj", "mat4x4<f32>"), ("shadow_map_size", "vec4<f32>")],
    ("shadow.wgsl", "ShadowUniforms"): [("light_view_proj", "mat4x4<f32>"), ("model", "mat4x4<f32>")],
    ("pbr.wgsl", "CascadeUniforms"): [("splits", "vec4<f32>"), ("matrices", "array<mat4x4<f32>, 4>")],
}

# Each vertex type's attributes in shader-location order, (field, WebGPU format, attribute count), and the shader
# whose `VertexInput` reads it: mabda's vertex layout presets (GPU_VERTEX_LAYOUT_2D, _3D, _SKINNED_3D, _LINE, field
# for field Rust mabda 1.0's) and mabda 1.0's per-instance layout (the model matrix's four columns, then the colour;
# no shader of rust-old's reads it).
VERTEX_FORMATS = {
    "Vertex2D": ("sprite.wgsl", [("position", "float32x2", 1), ("tex_coords", "float32x2", 1),
                                 ("color", "float32x4", 1)]),
    "Vertex3D": ("pbr.wgsl", [("position", "float32x3", 1), ("normal", "float32x3", 1), ("tex_coords", "float32x2", 1),
                              ("color", "float32x4", 1)]),
    "SkinnedVertex3D": ("pbr_skinned.wgsl", [("position", "float32x3", 1), ("normal", "float32x3", 1),
                                             ("tex_coords", "float32x2", 1), ("color", "float32x4", 1),
                                             ("tangent", "float32x4", 1), ("joints", "uint32x4", 1),
                                             ("weights", "float32x4", 1)]),
    "LineVertex": ("line.wgsl", [("position", "float32x3", 1), ("color", "float32x4", 1)]),
    "InstanceData": (None, [("model", "float32x4", 4), ("color", "float32x4", 1)]),
}

# Each type's binding: ("uniform" | "storage", (shader file, struct)), or ("vertex", None).
MODEL = {
    "GpuParticle": ("storage", ("gpu_particles.wgsl", "Particle")),
    "SimParams": ("uniform", ("gpu_particles.wgsl", "SimParams")),
    "PostProcessUniforms": ("uniform", ("postprocess.wgsl", "PostProcessUniforms")),
    "ColorGrading": ("uniform", ("postprocess.wgsl", "ColorGrading")),
    "JointUniforms": ("storage", ("pbr_skinned.wgsl", "JointUniforms")),
    "BloomUniforms": ("uniform", ("bloom.wgsl", "BloomUniforms")),
    "LineVertex": ("vertex", None),
    "GpuLight": ("uniform", ("pbr.wgsl", "GpuLight")),
    "LightArrayUniforms": ("uniform", ("pbr.wgsl", "LightArrayUniforms")),
    "MaterialUniforms": ("uniform", ("pbr.wgsl", "MaterialUniforms")),
    "ModelMaterialUniforms": ("uniform", ("model.wgsl", "MaterialUniforms")),
    "HairLook": ("uniform", ("hair.wgsl", "HairLook")),
    "CloudUniforms": ("uniform", ("clouds.wgsl", "CloudUniforms")),
    "GroundLayer": ("uniform", ("ground.wgsl", "GroundLayer")),
    "GroundUniforms": ("uniform", ("ground.wgsl", "GroundUniforms")),
    "SsaoUniforms": ("uniform", ("ssao.wgsl", "SsaoUniforms")),
    "CameraUniforms": ("uniform", ("pbr.wgsl", "CameraUniforms")),
    "LightUniforms": ("uniform", (None, "LightUniforms")),
    "ShadowPassUniforms": ("uniform", ("pbr.wgsl", "ShadowUniforms")),
    "ShadowUniforms": ("uniform", ("shadow.wgsl", "ShadowUniforms")),
    "CascadeUniforms": ("uniform", ("pbr.wgsl", "CascadeUniforms")),
    "Vertex2D": ("vertex", None),
    "Vertex3D": ("vertex", None),
    "SkinnedVertex3D": ("vertex", None),
    "InstanceData": ("vertex", None),
}

FORMAT_SIZE = {"float32x2": 8, "float32x3": 12, "float32x4": 16, "uint32x4": 16}
FORMAT_WGSL = {"float32x2": "vec2<f32>", "float32x3": "vec3<f32>", "float32x4": "vec4<f32>", "uint32x4": "vec4<u32>"}


def _round_up(k, n):
    return (n + k - 1) // k * k


def wgsl_align_size(t, file, problems, space, where, structs=None):
    """WGSL's (AlignOf, SizeOf) of the type t (WGSL spec, memory layout): 4-byte scalars; vecN<T> 8, 16, 16 aligned and
    8, 12, 16 bytes; matCxR<f32> the array of C column vecR; array<E, N> E's alignment, N times its stride
    roundUp(AlignOf(E), SizeOf(E)); a struct by struct_layout. In the uniform address space an array's stride must be
    a multiple of 16 (an address-space constraint: a shader that breaks it is invalid), reported as problems."""
    t = t.replace(" ", "")
    if t in ("f32", "u32", "i32"):
        return 4, 4
    if t.startswith("vec") and t[3] in "234":
        n = int(t[3])
        return {2: (8, 8), 3: (16, 12), 4: (16, 16)}[n]
    if t.startswith("mat") and t[3] in "234" and t[5] in "234":
        c, r = int(t[3]), int(t[5])
        a, sz = wgsl_align_size(f"vec{r}<f32>", file, problems, space, where, structs)
        return a, c * _round_up(a, sz)
    if t.startswith("array<") and t.endswith(">"):
        inner = t[6:-1]
        depth, cut = 0, None
        for k, ch in enumerate(inner):
            depth += ch == "<"
            depth -= ch == ">"
            if ch == "," and depth == 0:
                cut = k
        e, n = (inner, None) if cut is None else (inner[:cut], int(inner[cut + 1:]))
        a, sz = wgsl_align_size(e, file, problems, space, where, structs)
        stride = _round_up(a, sz)
        if space == "uniform" and stride % 16 != 0:
            problems.append(f"{where}: {t} in the uniform address space has stride {stride}, not a multiple of 16")
        return a, stride * (n if n is not None else 1)
    if (file, t) in (structs or SHADER_STRUCTS):
        a, sz, _offs = struct_layout(file, t, problems, space, structs)
        return a, sz
    raise KeyError(f"{where}: WGSL type {t}")


def struct_layout(file, name, problems, space, structs=None):
    """(AlignOf, SizeOf, member offsets) of a WGSL struct: each member at the next multiple of its alignment, the
    struct aligned to its largest member's alignment and sized to a multiple of it. In the uniform address space a
    member of struct type must sit at a multiple of 16, and the next member at least roundUp(16, its size) past it
    (WGSL's address-space layout constraints), reported as problems."""
    at, align, offs, need = 0, 1, [], 0
    table = structs or SHADER_STRUCTS
    for m, t in table[(file, name)]:
        where = f"{file or 'no shader'}: {name}.{m}"
        a, sz = wgsl_align_size(t, file, problems, space, where, structs)
        at = _round_up(a, at)
        if space == "uniform" and at < need:
            problems.append(f"{where}: at {at}, before the 16-rounded end {need} of the struct member before it")
        need = 0
        if space == "uniform" and (file, t.replace(" ", "")) in table:
            if at % 16 != 0:
                problems.append(f"{where}: struct {t} at offset {at} in the uniform address space, not a multiple of 16")
            need = at + _round_up(16, sz)
        offs.append(at)
        at += sz
        align = max(align, a)
    return align, _round_up(align, at), offs


def vertex_layout(name, problems):
    """(stride, field offsets) of a vertex type: its attributes packed in order, each at a multiple of 4 (WebGPU:
    min(4, the format's size)), the stride their end rounded to 4; a field of several attributes (a matrix's columns)
    at its first."""
    at, offs = 0, []
    for f, fmt, n in VERTEX_FORMATS[name][1]:
        at = _round_up(4, at)
        offs.append(at)
        at += FORMAT_SIZE[fmt] * n
    return _round_up(4, at), offs


# What several shaders share is one text in all of them (WGSL has no include): the first's is what the others must have.
SHARED = [
    (("pbr.wgsl", "model.wgsl"),
     ("struct CascadeUniforms", "fn sample_cascade", "fn sample_cascades", "fn first_shadow", "fn distribution_ggx",
      "fn geometry_schlick_ggx", "fn geometry_smith", "fn fresnel_schlick", "fn fresnel_schlick_roughness",
      "struct Slant", "fn slant",
      "fn own_shadow")),
    (("pbr.wgsl", "model.wgsl", "hair.wgsl"), ("struct ShadowTile", "struct InTile", "fn side_of", "fn in_tile")),
    (("model.wgsl", "hair.wgsl", "clouds.wgsl"),
     ("struct CloudUniforms", "fn cloud_cover", "fn cloud_above", "fn sun_through_clouds")),
    (("motion.wgsl", "hair_motion.wgsl"), ("struct Motion", "fn away_before")),
    (("pbr.wgsl", "hair.wgsl"), ("struct CascadeUniforms", "struct GpuLight", "struct LightArrayUniforms",
                                 "struct ShadowUniforms")),
]


def shared_problems(shaders):
    """The functions and structs of SHARED whose text (its comments aside) isn't the first shader's."""
    def text(file, name):
        with open(os.path.join(shaders, file), encoding="utf-8") as f:
            body = "\n".join(ln.split("//")[0].rstrip() for ln in f)
        at = re.search(rf"^{name}\b.*?^}}", body, re.M | re.S)
        return at and re.sub(r"\n+", "\n", at.group(0))
    out = []
    for files, names in SHARED:
        for name in names:
            first = text(files[0], name)
            if first is None:
                out.append(f"{files[0]}: no {name}")
            out += [f"{f}: {name} isn't {files[0]}'s" for f in files[1:] if text(f, name) != first]
    return out


def _wgsl_members(path, struct):
    """The members (name, type, @location or None) of `struct` in the WGSL file at path, comments and attributes
    stripped, or None."""
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except FileNotFoundError:
        return None
    lines = [ln.split("//")[0] for ln in text.splitlines()]
    body, inside = [], False
    for ln in lines:
        if not inside and ln.strip().startswith(f"struct {struct} {{"):
            inside = True
            continue
        if inside:
            if ln.strip().startswith("}"):
                break
            body.append(ln)
    if not inside:
        return None
    parts, depth, cur = [], 0, ""
    for ch in " ".join(body):                     # members split at commas outside <…> (array<T, N>)
        depth += ch == "<"
        depth -= ch == ">"
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    out = []
    for part in parts:
        part = part.strip()
        if not part:
            continue
        loc = None
        while part.startswith("@"):
            attr, _, part = part.partition(" ")
            if attr.startswith("@location("):
                loc = int(attr[len("@location("):-1])
            part = part.strip()
        m, _, t = part.partition(":")
        out.append((m.strip(), t.replace(" ", ""), loc))
    return out


def shader_path(file):
    """The shader a layout is checked against: soorat's own (shaders/<file>, once M6 has ported it), else rust-old/src's
    while rust-old/ exists; None when neither is there."""
    for d in (os.path.join(ROOT, "shaders"), os.path.join(ROOT, "rust-old", "src")):
        if os.path.isfile(os.path.join(d, file)):
            return os.path.join(d, file)
    return None


def check_shaders(structs=None, vformats=None):
    """SHADER_STRUCTS and VERTEX_FORMATS against the shaders (shader_path): each struct's members and types, and each
    vertex attribute's format against its `@location` input's type. A shader that is nowhere is a problem."""
    problems = []
    for (file, name), members in (structs or SHADER_STRUCTS).items():
        if file is None:
            continue
        if shader_path(file) is None:
            problems.append(f"{file}: not in shaders/ or rust-old/src")
            continue
        got = _wgsl_members(shader_path(file), name)
        if got is None or [(m, t) for m, t, _l in got] != [(m, t.replace(" ", "")) for m, t in members]:
            problems.append(f"{file}: struct {name} differs from SHADER_STRUCTS ({got})")
    for name, (file, attrs) in (vformats or VERTEX_FORMATS).items():
        if file is None:
            continue
        if shader_path(file) is None:
            problems.append(f"{file}: not in shaders/ or rust-old/src")
            continue
        got = _wgsl_members(shader_path(file), "VertexInput")
        want, loc = [], 0
        for f, fmt, n in attrs:
            for k in range(n):
                want.append((f, FORMAT_WGSL[fmt], loc))
                loc += 1
        if got != want:
            problems.append(f"{file}: VertexInput {got} doesn't read {name}'s attributes {want}")
    return problems


# The WGSL specification's worked layout example (memory layout, "implicit member sizes and alignments"): A is
# 8-aligned, 24 bytes, members at 0, 4, 8, 16; B 16-aligned, 160 bytes, members at 0, 16, 28, 32, 40, 64, 80, 152 (its
# array<A, 3> strides 24). In the uniform address space B breaks the constraints three times. Plus
# a vec3 array (stride 16), mat3x3 (16-aligned, 48 bytes) and mat2x2 (8-aligned, 16 bytes): C is 112 bytes, its last
# member at 96; D's three vec3s stride 16, so its f32 is at 48.
_SPEC_STRUCTS = {
    ("spec", "A"): [("u", "f32"), ("v", "f32"), ("w", "vec2<f32>"), ("x", "f32")],
    ("spec", "B"): [("a", "vec2<f32>"), ("b", "vec3<f32>"), ("c", "f32"), ("d", "f32"), ("e", "A"), ("f", "vec3<f32>"),
                    ("g", "array<A, 3>"), ("h", "i32")],
    ("spec", "C"): [("p", "array<vec3<f32>, 2>"), ("m", "mat3x3<f32>"), ("n", "mat2x2<f32>"), ("q", "f32")],
    ("spec", "D"): [("p", "array<vec3<f32>, 3>"), ("q", "f32")],
}
_SPEC_WANT = {"A": (8, 24, [0, 4, 8, 16]), "B": (16, 160, [0, 16, 28, 32, 40, 64, 80, 152]),
              "C": (16, 112, [0, 32, 80, 96]), "D": (16, 64, [0, 48])}


def self_test():
    """The layout rules against the WGSL specification's example and the uniform constraints; returns problems."""
    problems = []
    for name, want in _SPEC_WANT.items():
        got = struct_layout("spec", name, [], "storage", _SPEC_STRUCTS)
        if got != want:
            problems.append(f"WGSL rules: struct {name} lays out as {got}, the specification says {want}")
    uni = []
    struct_layout("spec", "B", uni, "uniform", _SPEC_STRUCTS)
    if [u.split(": ")[1] for u in uni] != ["B.e", "B.f", "B.g"]:
        problems.append(f"WGSL rules: B in the uniform address space breaks the constraints at e (A at 40), f (at 64, "
                        f"inside A's 16-rounded end 72) and g (stride 24): {uni}")
    # The shader checks see a wrong declaration, in a ported shader (sprite.wgsl) and in one not ported yet.
    bad = dict(SHADER_STRUCTS)
    bad[("gpu_particles.wgsl", "Particle")] = [("position", "vec3<f32>"), ("velocity", "vec4<f32>"),
                                               ("color", "vec4<f32>")]
    badv = dict(VERTEX_FORMATS)
    badv["Vertex2D"] = ("sprite.wgsl", [("position", "float32x3", 1), ("tex_coords", "float32x2", 1),
                                        ("color", "float32x4", 1)])
    found = check_shaders(bad, badv)
    if len(found) != 2:
        problems.append(f"shader checks: a wrong struct and a wrong vertex format should give 2 problems ({found})")
    return problems


def model_rows():
    """{type: (size, [field offsets], what)}: each type's correct layout, and problems."""
    problems, rows = [], {}
    for name, (kind, key) in MODEL.items():
        if kind == "vertex":
            stride, offs = vertex_layout(name, problems)
            file = VERTEX_FORMATS[name][0]
            rows[name] = (stride, offs, f"vertex attributes ({file or 'mabda 1.0 instancing'})")
        else:
            _a, sz, offs = struct_layout(key[0], key[1], problems, kind)   # sz is a multiple of the alignment,
            src = f"{key[0]} {key[1]}" if key[0] else f"{key[1]}, no shader"
            rows[name] = (sz, offs, f"WGSL {kind} ({src})")              # so a storage array strides sz
    return rows, problems


def size_of(t):
    if t in SIZES:
        return SIZES[t]
    for name, fields in BASE:
        if name == t:
            return sum(size_of(ft) for _, ft in fields)
    for name, _mod, fields in TABLE:
        if "Sr" + name == t:
            return sum(size_of(ft) * max(n, 1) for _, ft, n in fields)
    raise KeyError(t)


def first_scalar(t):
    """The path to a type's first scalar field (`.x`, `.c0.x`, or '' for a scalar) and that scalar's type."""
    if t in SIZES:
        return "", t
    for name, fields in BASE:
        if name == t:
            f, ft = fields[0]
            sub, st = first_scalar(ft)
            return "." + f + sub, st
    for name, _mod, fields in TABLE:
        if "Sr" + name == t:
            f, ft, n = fields[0]
            sub, st = first_scalar(ft)
            return "." + (f"{f}_0" if n else f) + sub, st
    raise KeyError(t)


def check_table():
    rows, problems = model_rows()
    problems += self_test() + check_shaders() + shared_problems(os.path.join(ROOT, "shaders"))
    rows = {k: (v[0], v[1]) for k, v in rows.items()}
    names = [t for t, _m, _f in TABLE]
    if sorted(names) != sorted(rows):
        problems.append(f"TABLE has {sorted(set(names) ^ set(rows))} where the model differs")
    for name, _mod, fields in TABLE:
        if name not in rows:
            continue
        size, offs = rows[name]
        at, mine = 0, []
        for _f, ft, n in fields:
            mine.append(at)
            at += size_of(ft) * max(n, 1)
        if at != size or mine != offs:
            problems.append(f"{name}: the table lays out size {at}, offsets {mine}; the model says {size}, {offs}")
    return problems


def cyrius_fields(fields):
    out = []
    for f, ft, n in fields:
        if n:
            out += [f"{f}_{k}: {ft}" for k in range(n)]
        else:
            out.append(f"{f}: {ft}")
    return out


def wrap_struct(name, decls):
    """`struct Name { a: T; b: T; … }`, wrapped to 120 columns."""
    head = f"struct {name} {{"
    parts = [d + ";" for d in decls]
    line = head + " " + " ".join(parts) + " }"
    if len(line) <= 120:
        return [line]
    lines, cur = [head], "   "
    for p in parts:
        if len(cur) + 1 + len(p) > 120:
            lines.append(cur)
            cur = "   "
        cur += " " + p
    lines.append(cur)
    lines.append("}")
    return lines


def golden_tsv():
    """tests/golden/layout.tsv from the model: one row a type, in TABLE's order (size, then each field's offset)."""
    rows, _p = model_rows()
    out = ["# soorat golden corpus, format 1: layout",
           "# expected: the correct value (ADR 0003): each GPU type's size and field offsets, WGSL's memory layout of its "
           "shader struct or its vertex attributes' formats packed (scripts/oracle/gen_layout.py's model)",
           "# regenerate: python3 -I -B scripts/oracle/gen_layout.py . (never patch a row)",
           "# columns: fn<TAB>class<TAB>inputs<TAB>outputs<TAB>note (tokens: scripts/oracle/README.md)",
           f"# rows: {len(TABLE)}"]
    for name, _mod, fields in TABLE:
        size, offs, what = rows[name]
        toks = [f"i:{size}", f"v:{len(offs)}"] + [f"i:{o}" for o in offs]
        out.append(f"layout::{name}\tA\t-\t{' '.join(toks)}\tsize {size}; {' '.join(f for f, _t, _n in fields)}; "
                   f"{what}")
    return "\n".join(out) + "\n"


def layout_cyr():
    out = [
        "# layout.cyr — the GPU-facing `#[repr(C)]` types of Rust 1.2.0 (M1 part b): GENERATED by",
        "# scripts/oracle/gen_layout.py from its table, which it checks against the GPU's layout (WGSL's memory layout of",
        "# each type's shader struct, or its vertex attributes' formats: ADR 0003). Do not edit.",
        "#",
        "# Each type is a packed nested f32 struct with Rust's size and field offsets (probe P1, port-parity §1.1).",
        "# `[f32; 2 | 3 | 4]` is SrV2 / SrV3 / SrV4, `[u32; 4]` SrU4 and a 4×4 matrix SrM4 (four SrV4 columns). Cyrius",
        "# has no array fields, so an array field `f: [T; n]` is the indexed fields `f_0` … `f_<n−1>`. A vertex or",
        "# uniform buffer is bytes: write an f32 field with store32 at its offset (`sizeof(SrVertex3D)` is the stride);",
        "# tests/layout_probe.cyr measures every offset, and tests/parity.tcyr checks them against the model's rows.",
        "",
    ]
    for name, fields in BASE:
        out += wrap_struct(name, [f"{f}: {t}" for f, t in fields])
    out.append("")
    for name, mod, fields in TABLE:
        what = f"Rust `{mod}::{name}`" if mod else f"`{name}`, Cyrius only (ADR 0002 #{CYRIUS_ONLY[name]})"
        out.append(f"# {what}: {size_of('Sr' + name)} bytes.")
        out += wrap_struct("Sr" + name, cyrius_fields(fields))
    return "\n".join(out) + "\n"


def probe_cyr():
    out = [
        "# layout_probe.cyr — measures each GPU type of src/layout.cyr in Cyrius: GENERATED by",
        "# scripts/oracle/gen_layout.py. Do not edit.",
        "#",
        "# Probe P1's technique: zero a value, write a distinct marker into each listed field's first scalar, and find",
        "# the marker's byte offset. `_lp_<Type>(out)` writes the size, then the offset of each field the golden row",
        "# lists (an array field: its first element), as 8-byte words at out, and returns the field count.",
        "",
        "# The offset of the first 4-byte window of [base, base + size) that holds marker, or -1.",
        "fn _lp_find(base, size, marker): i64 {",
        "    var i = 0;",
        "    while (i + 4 <= size) {",
        "        if (load32(base + i) == marker) { return i; }",
        "        i = i + 1;",
        "    }",
        "    return 0 - 1;",
        "}",
        "",
        "# The f32 bits of the integer k (a marker for an f32 field).",
        "fn _lp_mk(k): i64 { return f32_from(f64_from(k)); }",
        "",
    ]
    for name, _mod, fields in TABLE:
        t = "Sr" + name
        out += [f"# Measures `{t}`.", f"fn _lp_{name}(out): i64 {{", f"    var t: {t};", "    var base = &t;",
                f"    memset(base, 0, sizeof({t}));"]
        marks = []
        for k, (f, ft, n) in enumerate(fields):
            path, st = first_scalar(ft)
            field = f"{f}_0" if n else f
            mark = f"_lp_mk({k + 1})" if st == "f32" else str(1000 + k)
            out.append(f"    t.{field}{path} = {mark};")
            marks.append(mark)
        out.append(f"    store64(out, sizeof({t}));")
        for k, mark in enumerate(marks):
            out.append(f"    store64(out + {8 * (k + 1)}, _lp_find(base, sizeof({t}), {mark}));")
        out += [f"    return {len(fields)};", "}", ""]
    out += [
        "# Measures the type named by the golden row's fn (`layout::<Type>`) into out; returns its field count, or -1",
        "# for a type the table doesn't hold.",
        "fn _lp_measure(fp, fl, out): i64 {",
    ]
    for name, _mod, _fields in TABLE:
        out.append(f'    if (_lp_name_is(fp, fl, "layout::{name}") == 1) {{ return _lp_{name}(out); }}')
    out += ["    return 0 - 1;", "}", "",
            "# 1 when [p, p + len) is the C string s.",
            "fn _lp_name_is(p, len, s): i64 {",
            "    if (strlen(s) != len) { return 0; }",
            "    return memeq(p, s, len);",
            "}", ""]
    return "\n".join(out)


def main():
    problems = check_table()
    for p in problems:
        print("layout:", p)
    if problems:
        return 1
    outputs = {os.path.join(ROOT, "src", "layout.cyr"): layout_cyr(),
               os.path.join(ROOT, "tests", "layout_probe.cyr"): probe_cyr(),
               os.path.join(ROOT, "tests", "golden", "layout.tsv"): golden_tsv()}
    stale = 0
    for path, text in outputs.items():
        rel = os.path.relpath(path, ROOT)
        if CHECK:
            try:
                with open(path, encoding="utf-8") as f:
                    if f.read() != text:
                        stale += 1
                        print(f"{rel}: stale (run scripts/oracle/gen_layout.py . to regenerate)")
            except FileNotFoundError:
                stale += 1
                print(f"{rel}: missing")
        else:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            print(f"wrote {rel}")
    print("gen_layout:", "ok" if stale == 0 else f"{stale} stale file(s)",
          f"({len(TABLE)} types checked against WGSL's layout and the vertex formats)")
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
