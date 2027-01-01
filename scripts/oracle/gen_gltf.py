#!/usr/bin/env python3
"""gen_gltf.py — the glTF fixtures that check soorat's loaders against the glTF 2.0 specification (Part 0e, ADR 0003).

    python3 -I -B scripts/oracle/gen_gltf.py .           # write tests/golden/gltf/spec_*.glb and spec_*.gltf
    python3 -I -B scripts/oracle/gen_gltf.py . --check   # fail if a file differs from what this script writes

These are inputs only: every expected output comes from scripts/oracle/validate.py's glTF 2.0 model. Each family is a
valid base document plus variants, the valid ones covering what the loaders read and the invalid ones each breaking one
MUST of the specification (the fixture's name says which), so a verdict is tested on its own rather than masked by
another violation in a shared base. Deterministic: the bytes depend only on this file.
"""

import copy
import json
import os
import struct
import sys

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else ".")
CHECK = "--check" in sys.argv
OUT = os.path.join(ROOT, "tests", "golden", "gltf")


def f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]


# ── JSON text with full control over its form ─────────────────────────────────────────────

class Raw:
    """JSON text emitted verbatim (a number written 3.0 or 1e0, a decimal with many digits)."""

    def __init__(self, text):
        self.text = text


class Pairs:
    """An object written from (key, value) pairs in order, duplicate keys allowed."""

    def __init__(self, pairs):
        self.pairs = pairs


def jtext(v):
    if isinstance(v, Raw):
        return v.text
    if isinstance(v, Pairs):
        return "{" + ", ".join(f"{json.dumps(k)}: {jtext(x)}" for k, x in v.pairs) + "}"
    if isinstance(v, dict):
        return "{" + ", ".join(f"{json.dumps(k)}: {jtext(x)}" for k, x in v.items()) + "}"
    if isinstance(v, list):
        return "[" + ", ".join(jtext(x) for x in v) + "]"
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        r = repr(v)
        return r[:-2] if r.endswith(".0") else r
    if isinstance(v, str):
        return json.dumps(v)
    raise TypeError(type(v))


def pretty(doc):
    """One top-level member per line."""
    if isinstance(doc, Pairs):
        return jtext(doc) + "\n"
    return "{\n" + ",\n".join(f"  {json.dumps(k)}: {jtext(v)}" for k, v in doc.items()) + "\n}\n"


# ── documents and their binary buffer ─────────────────────────────────────────────────────

CT_FMT = {5120: "b", 5121: "B", 5122: "h", 5123: "H", 5125: "I", 5126: "f"}
NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


class Builder:
    def __init__(self):
        self.doc = {"asset": {"version": "2.0", "generator": "soorat scripts/oracle/gen_gltf.py"}}
        self.bin = bytearray()

    def coll(self, key):
        return self.doc.setdefault(key, [])

    def add(self, key, obj):
        self.coll(key).append(obj)
        return len(self.doc[key]) - 1

    def blob(self, data, align=4):
        while len(self.bin) % align:
            self.bin.append(0)
        off = len(self.bin)
        self.bin += data
        return off

    def view(self, data, stride=None, target=None):
        v = {"buffer": 0, "byteOffset": self.blob(data), "byteLength": len(data)}
        if stride is not None:
            v["byteStride"] = stride
        if target is not None:
            v["target"] = target
        return self.add("bufferViews", v)

    def acc(self, view, ct, typ, count, offset=None, norm=False, mn=None, mx=None):
        a = {"bufferView": view, "componentType": ct, "count": count, "type": typ}
        if offset:
            a["byteOffset"] = offset
        if norm:
            a["normalized"] = True
        if mn is not None:
            a["min"], a["max"] = mn, mx
        return self.add("accessors", a)

    def data(self, ct, typ, elems, target=None, norm=False, bounds=False, stride=None):
        """A view of elems (lists of components; tightly packed, or each padded to stride) and its accessor; bounds
        adds min and max."""
        fmt = "<" + CT_FMT[ct]
        raw = b"".join(b"".join(struct.pack(fmt, c) for c in e).ljust(stride or 0, b"\0") for e in elems)
        v = self.view(raw, stride=stride, target=target)
        mn = mx = None
        if bounds:
            cols = list(zip(*elems))
            conv = f32 if ct == 5126 else int
            mn, mx = [conv(min(c)) for c in cols], [conv(max(c)) for c in cols]
        return self.acc(v, ct, typ, len(elems), norm=norm, mn=mn, mx=mx)

    def finish(self):
        if self.bin:
            self.doc["buffers"] = [{"byteLength": len(self.bin)}]
        # the asset member first, then the rest in the order they were added
        return self.doc, bytes(self.bin)


def glb(doc, binary, extra_chunks=()):
    js = pretty(doc).encode("utf-8")
    js += b" " * (-len(js) % 4)
    chunks = [(0x4E4F534A, js)]
    if binary is not None and len(binary):
        chunks.append((0x004E4942, binary + b"\0" * (-len(binary) % 4)))
    chunks += list(extra_chunks)
    body = b"".join(struct.pack("<II", len(d), t) + d for t, d in chunks)
    return struct.pack("<III", 0x46546C67, 2, 12 + len(body)) + body


# ── family 1: spec_ok, a document using every object type, and its variants ───────────────

PNG_BYTES = bytes([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]) + b"soorat image bytes (not decoded)"


def base_ok():
    b = Builder()
    pos = [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [1.0, 0.25, 1.0]]
    nrm = [[0.0, 1.0, 0.0]] * 4
    uv = [[0.0, 0.0], [1.0, 0.0], [0.0, 1.0], [0.5, 0.75]]
    a_pos = b.data(5126, "VEC3", pos, target=34962, bounds=True)
    a_nrm = b.data(5126, "VEC3", nrm, target=34962)
    a_uv = b.data(5126, "VEC2", uv, target=34962)
    a_idx = b.data(5123, "SCALAR", [[0], [2], [1], [1], [2], [3]], target=34963)
    img_view = b.view(PNG_BYTES)
    b.add("meshes", {"name": "quad", "primitives": [{"attributes": {"POSITION": a_pos, "NORMAL": a_nrm,
                                                                    "TEXCOORD_0": a_uv}, "indices": a_idx,
                                                     "material": 0, "mode": 4}]})
    b.add("materials", {"name": "m", "pbrMetallicRoughness": {
        "baseColorFactor": [1.0, 0.5, 0.25, 1.0], "baseColorTexture": {"index": 0, "texCoord": 0},
        "metallicFactor": 0.0, "roughnessFactor": 0.5, "metallicRoughnessTexture": {"index": 0}},
        "normalTexture": {"index": 0, "scale": 1.5}, "occlusionTexture": {"index": 0, "strength": 0.5},
        "emissiveTexture": {"index": 0}, "emissiveFactor": [0.0, 0.1, 0.2], "alphaMode": "MASK",
        "alphaCutoff": 0.5, "doubleSided": True, "extensions": {"EXT_soorat_probe": {"note": "ignored"}}})
    b.add("textures", {"sampler": 0, "source": 0})
    b.add("samplers", {"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33648})
    b.add("images", {"bufferView": img_view, "mimeType": "image/png", "name": "embedded"})
    b.add("cameras", {"type": "perspective", "perspective": {"yfov": 0.8, "znear": 0.01, "zfar": 100.0,
                                                             "aspectRatio": 1.5}})
    b.add("cameras", {"type": "orthographic", "orthographic": {"xmag": 1.0, "ymag": 1.0, "zfar": 100.0,
                                                               "znear": 0.0}})
    b.add("nodes", {"name": "mesh", "mesh": 0, "translation": [1.0, 2.0, 3.0], "rotation": [0.0, 0.0, 0.0, 1.0],
                    "scale": [1.0, 1.0, 1.0]})
    b.add("nodes", {"camera": 0, "children": [2]})
    b.add("nodes", {"camera": 1, "matrix": [0.0, 1.0, 0.0, 0.0, -1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0,
                                            4.0, 5.0, 6.0, 1.0]})
    b.add("scenes", {"name": "s", "nodes": [0, 1]})
    b.doc["scene"] = 0
    b.doc["extensionsUsed"] = ["EXT_soorat_probe"]
    b.doc["extras"] = {"author": "soorat"}
    return b.finish()


def _set(path, value):
    def f(d):
        o = d
        for k in path[:-1]:
            o = o[k]
        if value is _DEL:
            del o[path[-1]]
        else:
            o[path[-1]] = value
    return f


_DEL = object()

OK_VALID = {
    # valid by the JSON Encoding rules and the schema, though serde or gltf-json read them otherwise
    "int_as_decimal": [_set(["accessors", 0, "count"], Raw("4.0")), _set(["meshes", 0, "primitives", 0, "indices"],
                                                                         Raw("3e0")),
                       _set(["bufferViews", 0, "byteOffset"], Raw("0.0e5"))],
    "extras_any": [_set(["extras"], [1, "two", None]), _set(["nodes", 0, "extras"], None),
                   _set(["materials", 0, "extras"], 3.5), _set(["meshes", 0, "extras"], "text"),
                   _set(["scenes", 0, "extras"], False)],
    "extensions_empty": [_set(["nodes", 0, "extensions"], {}), _set(["meshes", 0, "primitives", 0, "extensions"], {})],
    "version_21": [_set(["asset", "version"], "2.1")],
    "min_version_20": [_set(["asset", "minVersion"], "2.0"), _set(["asset", "version"], "3.0")],
    "unknown_members": [_set(["nodes", 0, "futureProperty"], {"x": [1, 2]}), _set(["mystery"], 7)],
    "app_attribute": [_set(["meshes", 0, "primitives", 0, "attributes", "_TEMPERATURE"], 2)],
    "mode_explicit_default": [_set(["meshes", 0, "primitives", 0, "mode"], 4)],
    "no_scene": [_set(["scene"], _DEL)],
    "image_uri": [_set(["images", 0], {"uri": "textures/albedo.png"})],
    "camera_infinite": [_set(["cameras", 0, "perspective", "zfar"], _DEL)],
    # exact JSON numbers, past binary64's resolution
    "count_exponent": [_set(["accessors", 0, "count"], Raw("0.4e1"))],
    "rotation_tiny_below_1": [_set(["nodes", 0, "rotation"], [0.0, 0.0, 0.0, Raw("0.99999999999999999999")])],
    "xmag_tiny": [_set(["cameras", 1, "orthographic", "xmag"], Raw("1e-400"))],
    "zfar_tiny_above": [_set(["cameras", 1, "orthographic", "zfar"], Raw("2.00000000000000000001")),
                        _set(["cameras", 1, "orthographic", "znear"], Raw("2"))],
    "min_version_20_v21": [_set(["asset", "minVersion"], "2.0"), _set(["asset", "version"], "2.1")],
    "min_version_equal": [_set(["asset", "minVersion"], "2.0")],
}

OK_INVALID = {
    # each breaks one MUST (the schema, a reference, or the prose)
    "null_name": [_set(["nodes", 0, "name"], None)],
    "null_sparse": [_set(["accessors", 0, "sparse"], None)],
    "null_count": [_set(["accessors", 0, "count"], None)],
    "count_fraction": [_set(["accessors", 0, "count"], Raw("4.5"))],
    "count_fraction_tiny": [_set(["accessors", 0, "count"], Raw("4.0000000000000000001"))],
    "rotation_above_1_tiny": [_set(["nodes", 0, "rotation"], [0.0, 0.0, 0.0, Raw("1.00000000000000000001")])],
    "alpha_cutoff_tiny_negative": [_set(["materials", 0, "alphaCutoff"], Raw("-1e-400"))],
    "zfar_tiny_below": [_set(["cameras", 1, "orthographic", "zfar"], Raw("1.99999999999999999999")),
                        _set(["cameras", 1, "orthographic", "znear"], Raw("2"))],
    "count_zero": [_set(["accessors", 2, "count"], 0)],
    "extensions_array": [_set(["nodes", 0, "extensions"], [])],
    "extensions_null": [_set(["nodes", 0, "extensions"], None)],
    "extension_not_object": [_set(["materials", 0, "extensions", "EXT_soorat_probe"], 1)],
    "extension_unlisted": [_set(["extensionsUsed"], _DEL)],
    "extensions_used_empty": [_set(["extensionsUsed"], [])],
    "extensions_used_dup": [_set(["extensionsUsed"], ["EXT_soorat_probe", "EXT_soorat_probe"])],
    "extension_required": [_set(["extensionsRequired"], ["EXT_soorat_probe"])],
    "required_not_used": [_set(["extensionsRequired"], ["KHR_other"])],
    "version_3": [_set(["asset", "version"], "3.0")],
    "version_bad": [_set(["asset", "version"], "2.0.1")],
    "min_version_21": [_set(["asset", "minVersion"], "2.1"), _set(["asset", "version"], "2.1")],
    "min_version_above": [_set(["asset", "minVersion"], "2.0"), _set(["asset", "version"], "1.0")],
    "alpha_mode": [_set(["materials", 0, "alphaMode"], "GLASS")],
    "base_color_len3": [_set(["materials", 0, "pbrMetallicRoughness", "baseColorFactor"], [1.0, 1.0, 1.0])],
    "emissive_above_1": [_set(["materials", 0, "emissiveFactor"], [0.0, 1.5, 0.0])],
    "metallic_negative": [_set(["materials", 0, "pbrMetallicRoughness", "metallicFactor"], -0.5)],
    "texcoord_missing": [_set(["materials", 0, "normalTexture", "texCoord"], 1)],
    "texture_index_oob": [_set(["materials", 0, "occlusionTexture", "index"], 1)],
    "texture_source_oob": [_set(["textures", 0, "source"], 4)],
    "sampler_mag": [_set(["samplers", 0, "magFilter"], 9987)],
    "sampler_wrap": [_set(["samplers", 0, "wrapS"], 10)],
    "image_no_mime": [_set(["images", 0, "mimeType"], _DEL)],
    "image_mime_gif": [_set(["images", 0, "mimeType"], "image/gif")],
    "image_both": [_set(["images", 0, "uri"], "x.png")],
    "image_neither": [_set(["images", 0], {"name": "nothing"})],
    "camera_no_projection": [_set(["cameras", 0, "perspective"], _DEL)],
    "camera_both": [_set(["cameras", 1, "perspective"], {"yfov": 1.0, "znear": 0.1})],
    "camera_type": [_set(["cameras", 0, "type"], "fisheye")],
    "camera_zero_xmag": [_set(["cameras", 1, "orthographic", "xmag"], 0.0)],
    "camera_zfar_near": [_set(["cameras", 0, "perspective", "zfar"], 0.005)],
    "camera_yfov_zero": [_set(["cameras", 0, "perspective", "yfov"], 0.0)],
    "node_camera_oob": [_set(["nodes", 1, "camera"], 2)],
    "node_matrix_and_trs": [_set(["nodes", 2, "translation"], [0.0, 0.0, 0.0])],
    "node_rotation_len3": [_set(["nodes", 0, "rotation"], [0.0, 0.0, 1.0])],
    "node_rotation_above_1": [_set(["nodes", 0, "rotation"], [0.0, 0.0, 1.25, 0.0])],
    "matrix_last_row": [_set(["nodes", 2, "matrix", 3], 0.5)],
    "matrix_zero_column": [_set(["nodes", 2, "matrix"], [0.0, 0.0, 0.0, 0.0, -1.0, 0.0, 0.0, 0.0,
                                                         0.0, 0.0, 1.0, 0.0, 4.0, 5.0, 6.0, 1.0])],
    "matrix_singular": [_set(["nodes", 2, "matrix"], [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0,
                                                      0.0, 0.0, 1.0, 0.0, 4.0, 5.0, 6.0, 1.0])],
    # column 2 = column 0 + column 1 exactly (23-bit values): singular, though f64's sum of the six triple products
    # rounds to -2^-52
    "matrix_singular_inexact": [_set(["nodes", 2, "matrix"], [
        0.9181721210479736, 0.5698553323745728, 0.7406629323959351, 0.0,
        0.5907129049301147, 0.9245191812515259, 0.5591104030609131, 0.0,
        0.9181721210479736 + 0.5907129049301147, 0.5698553323745728 + 0.9245191812515259,
        0.7406629323959351 + 0.5591104030609131, 0.0, 4.0, 5.0, 6.0, 1.0])],
    "children_dup": [_set(["nodes", 1, "children"], [2, 2])],
    "two_parents": [_set(["nodes", 0, "children"], [2])],
    "cycle": [_set(["nodes", 2, "children"], [1]), _set(["scenes", 0, "nodes"], [0])],
    "scene_not_root": [_set(["scenes", 0, "nodes"], [0, 1, 2])],
    "scene_nodes_dup": [_set(["scenes", 0, "nodes"], [0, 0])],
    "scene_oob": [_set(["scene"], 1)],
    "scene_without_scenes": [_set(["scenes"], _DEL)],
    "mode_7": [_set(["meshes", 0, "primitives", 0, "mode"], 7)],
    "index_wraps": [_set(["meshes", 0, "primitives", 0, "indices"], 4294967299)],
    "material_wraps": [_set(["meshes", 0, "primitives", 0, "material"], 4294967296)],
    "component_type": [_set(["accessors", 2, "componentType"], 5124)],
    "accessor_type": [_set(["accessors", 2, "type"], "MAT5")],
    "normalized_float": [_set(["accessors", 1, "normalized"], True)],
    "normalized_string": [_set(["accessors", 1, "normalized"], "no")],
    "offset_without_view": [_set(["accessors", 3, "byteOffset"], 0), _set(["accessors", 3, "bufferView"], _DEL)],
    "stride_253": [_set(["bufferViews", 0, "byteStride"], 253)],
    "stride_2": [_set(["bufferViews", 0, "byteStride"], 2)],
    "stride_odd": [_set(["bufferViews", 0, "byteStride"], 14)],
    "stride_on_indices": [_set(["bufferViews", 3, "byteStride"], 4)],
    "target_mismatch": [_set(["bufferViews", 3, "target"], 34962)],
    "target_invalid": [_set(["bufferViews", 0, "target"], 1)],
    "target_on_image": [_set(["bufferViews", 4, "target"], 34962)],
    "view_past_buffer": [_set(["bufferViews", 4, "byteLength"], 4096)],
    "buffer_oob": [_set(["bufferViews", 0, "buffer"], 1)],
    "buffer_no_length": [_set(["buffers", 0, "byteLength"], _DEL)],
    "accessor_past_view": [_set(["accessors", 0, "count"], 5)],
    # an offset near 2^63, whose sum with the length wraps in i64 (2.0.1 audit H1)
    "view_offset_wraps": [_set(["bufferViews", 4, "byteOffset"], 2 ** 63 - 8)],
    "accessor_offset_wraps": [_set(["accessors", 0, "byteOffset"], 2 ** 63 - 4)],
    "accessor_misaligned": [_set(["accessors", 3, "byteOffset"], 1), _set(["accessors", 3, "count"], 2)],
    "indices_float": [_set(["accessors", 3, "componentType"], 5126), _set(["accessors", 3, "count"], 1)],
    "indices_vec2": [_set(["accessors", 3, "type"], "VEC2"), _set(["accessors", 3, "count"], 1)],
    "indices_count": [_set(["accessors", 3, "count"], 2)],
    "position_no_bounds": [_set(["accessors", 0, "min"], _DEL), _set(["accessors", 0, "max"], _DEL)],
    "position_bounds_wrong": [_set(["accessors", 0, "max"], [1.0, 0.5, 1.0])],
    "position_bounds_len2": [_set(["accessors", 0, "min"], [0.0, 0.0])],
    "position_bounds_string": [_set(["accessors", 0, "max"], "1")],
    "attribute_counts": [_set(["accessors", 2, "count"], 3)],
    "attribute_oob": [_set(["meshes", 0, "primitives", 0, "attributes", "NORMAL"], 9)],
    "texcoord_leading_zero": [_set(["meshes", 0, "primitives", 0, "attributes"],
                                   {"POSITION": 0, "NORMAL": 1, "TEXCOORD_00": 2})],
    "texcoord_plus": [_set(["meshes", 0, "primitives", 0, "attributes"], {"POSITION": 0, "NORMAL": 1, "TEXCOORD_+0": 2})],
    "texcoord_gap": [_set(["meshes", 0, "primitives", 0, "attributes"], {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2,
                                                                          "TEXCOORD_2": 2})],
    "texcoord_vec3": [_set(["meshes", 0, "primitives", 0, "attributes"], {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 0})],
    "normal_vec2": [_set(["meshes", 0, "primitives", 0, "attributes"], {"POSITION": 0, "NORMAL": 2, "TEXCOORD_0": 2})],
    "attributes_empty": [_set(["meshes", 0, "primitives", 0, "attributes"], {})],
    "attribute_nested": [_set(["meshes", 0, "primitives", 0, "attributes", "_X"], {"a": 0})],
    "primitives_empty": [_set(["meshes", 0, "primitives"], [])],
    "morph_oob": [_set(["meshes", 0, "primitives", 0, "targets"], [{"POSITION": 7}])],
    "morph_not_attribute": [_set(["meshes", 0, "primitives", 0, "targets"], [{"TANGENT": 1}])],
    "mesh_weights_no_targets": [_set(["meshes", 0, "weights"], [0.5])],
    "name_number": [_set(["meshes", 0, "name"], 5)],
    "asset_missing": [_set(["asset"], _DEL)],
    "asset_version_number": [_set(["asset", "version"], 2)],
    "root_array_empty": [_set(["samplers"], [])],
    "translation_string": [_set(["nodes", 0, "translation"], [0.0, "1", 0.0])],
    "meshes_number": [_set(["meshes"], [1])],
    "component_type_string": [_set(["accessors", 2, "componentType"], "5126")],
    "camera_ortho_missing": [_set(["cameras", 1, "orthographic"], _DEL)],
    "targets_object": [_set(["meshes", 0, "primitives", 0, "targets"], {})],
    "targets_empty": [_set(["meshes", 0, "primitives", 0, "targets"], [])],
    "normal_scale_string": [_set(["materials", 0, "normalTexture", "scale"], "1")],
    "pbr_string": [_set(["materials", 0, "pbrMetallicRoughness"], "x")],
    "samplers_number": [_set(["samplers"], [1])],
    "children_empty": [_set(["nodes", 1, "children"], [])],
    "extensions_used_empty_alone": [_set(["materials", 0, "extensions"], _DEL), _set(["extensionsUsed"], [])],
    "extensions_used_number": [_set(["materials", 0, "extensions"], _DEL), _set(["extensionsUsed"], [1])],
    "target_number": [_set(["meshes", 0, "primitives", 0, "targets"], [5])],
    "node_weights_no_mesh": [_set(["nodes", 1, "weights"], [0.5])],
    "target_index_on_vertex": [_set(["bufferViews", 0, "target"], 34963)],
    "index_bounds_wrong": [_set(["accessors", 3, "min"], [1]), _set(["accessors", 3, "max"], [3])],
    "indices_sint16": [_set(["accessors", 3, "componentType"], 5122)],
    "scene_child_of_node0": [_set(["nodes", 1, "children"], _DEL), _set(["nodes", 0, "children"], [2]),
                             _set(["scenes", 0, "nodes"], [0, 1, 2])],
    "camera_ortho_zfar_equal": [_set(["cameras", 1, "orthographic", "znear"], 100.0)],
    "camera_persp_zfar_equal": [_set(["cameras", 0, "perspective", "zfar"], 0.01)],
    "camera_persp_both": [_set(["cameras", 0, "orthographic"], {"xmag": 1.0, "ymag": 1.0, "zfar": 10.0, "znear": 0.0})],
}


# ── family 2: the meshes the loader reads ────────────────────────────────────────────────

def _quad(b, extra=None, idx=True, ct=5123, mode=4, mat=None):
    pos = [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [1.0, 0.25, 1.0]]
    at = {"POSITION": b.data(5126, "VEC3", pos, target=34962, bounds=True)}
    at.update(extra or {})
    p = {"attributes": at, "mode": mode}
    if idx:
        p["indices"] = b.data(ct, "SCALAR", [[0], [2], [1], [1], [2], [3]], target=34963)
    if mat is not None:
        p["material"] = mat
    return p


def mesh_flat():
    """No NORMAL: implicit flat normals (§3.7.2.1); indexed, non-indexed, a zero-area triangle, tilted planes."""
    b = Builder()
    prims = [_quad(b)]
    tri = [[0.0, 0.0, 0.0], [2.0, 0.0, 0.0], [0.0, 3.0, 1.0], [0.0, 0.0, 0.0], [1.0, 1.0, 1.0], [2.0, 2.0, 2.0]]
    prims.append({"attributes": {"POSITION": b.data(5126, "VEC3", tri, target=34962, bounds=True)}})
    skew = [[f32(0.1), f32(0.2), f32(0.3)], [f32(1.7), f32(-0.4), f32(2.9)], [f32(-3.3), f32(5.1), f32(0.7)]]
    prims.append({"attributes": {"POSITION": b.data(5126, "VEC3", skew, target=34962, bounds=True)}})
    b.add("meshes", {"primitives": prims})
    return b.finish()


UNORM8 = [3, 6, 7, 12, 13, 14, 15, 24, 25, 26, 0, 255]       # c · f32(1/255) misses c/255 rounded once on most
UNORM16 = [257, 261, 265, 269, 273, 277, 281, 285, 0, 65535, 1, 32768]


def mesh_unorm():
    """TEXCOORD_0 and COLOR_0 as normalized integers: each value c/255 or c/65535 rounded once (§3.6.2.2)."""
    b = Builder()
    n = 6
    pos = [[float(i), float(i % 2), float(i // 2)] for i in range(n)]
    prims = []
    for ct, vals in ((5121, UNORM8), (5123, UNORM16)):
        fmt = "<" + CT_FMT[ct]
        st = 4 if ct == 5121 else 8
        uv_raw = b"".join(struct.pack(fmt + CT_FMT[ct], vals[2 * i], vals[2 * i + 1]).ljust(st, b"\0") for i in range(n))
        uv = b.acc(b.view(uv_raw, stride=st, target=34962), ct, "VEC2", n, norm=True)
        cw = 4
        col_raw = b"".join(struct.pack("<" + CT_FMT[ct] * cw, *[vals[(i + k) % len(vals)] for k in range(cw)])
                           .ljust(4 * (2 if ct == 5123 else 1), b"\0") for i in range(n))
        col = b.acc(b.view(col_raw, stride=4 * (2 if ct == 5123 else 1), target=34962), ct, "VEC4", n, norm=True)
        at = {"POSITION": b.data(5126, "VEC3", pos, target=34962, bounds=True),
              "NORMAL": b.data(5126, "VEC3", [[0.0, 0.0, 1.0]] * n, target=34962), "TEXCOORD_0": uv, "COLOR_0": col}
        prims.append({"attributes": at, "indices": b.data(5121, "SCALAR", [[0], [1], [2], [3], [4], [5]],
                                                          target=34963)})
    rgb = [[0.25, 0.5, 1.0]] * n
    at = {"POSITION": b.data(5126, "VEC3", pos, target=34962, bounds=True),
          "NORMAL": b.data(5126, "VEC3", [[0.0, 0.0, 1.0]] * n, target=34962),
          "COLOR_0": b.data(5126, "VEC3", rgb, target=34962)}
    prims.append({"attributes": at})
    b.add("meshes", {"primitives": prims})
    return b.finish()


def tight_attributes():
    """Every narrow vertex attribute whose element is a multiple of 4 bytes, in a view of its own without byteStride:
    tightly packed, so its effective stride is the element size and the 4-byte rule for vertex attributes holds
    (§3.6.2.4). JOINTS_0 u8, WEIGHTS_0 u8 and u16, TEXCOORD_0 u16, COLOR_0 u8 and u16 (VEC4), on a skinned node."""
    b = Builder()
    pos = [[0.0, 0.0, 0.0], [2.0, 0.0, 0.0], [0.0, 2.0, 0.5]]
    prims = []
    for ct, one in ((5121, 255), (5123, 65535)):
        joints = [[1, 0, 0, 0], [0, 1, 0, 0], [1, 0, 0, 0]]
        w = [[one, 0, 0, 0], [one - 100, 100, 0, 0], [one - 3, 3, 0, 0]]
        prims.append({"attributes": {
            "POSITION": b.data(5126, "VEC3", pos, target=34962, bounds=True),
            "NORMAL": b.data(5126, "VEC3", [[0.0, 0.0, 1.0]] * 3, target=34962),
            "JOINTS_0": b.data(ct, "VEC4", joints, target=34962),
            "WEIGHTS_0": b.data(ct, "VEC4", w, target=34962, norm=True),
            "COLOR_0": b.data(ct, "VEC4", [[one, 0, 7, one], [3, 6, 12, 13], [14, 15, 24, 25]], target=34962, norm=True),
            "TEXCOORD_0": b.data(5123, "VEC2", [[257, 65535], [261, 1], [32768, 0]], target=34962, norm=True)}})
    b.add("meshes", {"primitives": prims})
    b.add("nodes", {"mesh": 0, "skin": 0})
    b.add("nodes", {"children": [2]})
    b.add("nodes", {"translation": [0.0, 1.0, 0.0]})
    b.add("skins", {"joints": [1, 2]})
    b.add("scenes", {"nodes": [0, 1]})
    return b.finish()


# ── load_gltf_model's documents (ADR 0002 #90) ────────────────────────────────────────────

def _triangle(b, extra=None, normals=True):
    at = {"POSITION": b.data(5126, "VEC3", [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]], target=34962, bounds=True)}
    if normals:
        at["NORMAL"] = b.data(5126, "VEC3", [[0.0, 0.0, 1.0]] * 3, target=34962)
    at.update(extra or {})
    return at


def model_places():
    """Where the pieces are: two scenes, of which `scene` names the second; a mesh of two triangle lists and a line
    list on two nodes; places through nested translations, rotations and scales (one, 1 + 2^-24, an f32 midpoint), a
    matrix above and below other nodes (one that shears nothing but is no decomposition's exact product), mirrors by a
    negative scale and by a matrix, two mirrors that undo each other; a node of the other scene, one in no scene, and
    one with a mesh nothing of which is read."""
    b = Builder()
    b.add("meshes", {"primitives": [{"attributes": _triangle(b)}, {"attributes": _triangle(b), "mode": 3},
                                    {"attributes": _triangle(b), "material": 0}]})
    b.add("meshes", {"primitives": [{"attributes": _triangle(b)}]})
    b.add("meshes", {"primitives": [{"attributes": _triangle(b), "mode": 0}]})
    b.add("materials", {})
    nodes = [
        {"children": [1, 2], "translation": [1.0, -2.0, 0.5], "rotation": [0.0, f32(0.6), 0.0, f32(0.8)]},
        {"mesh": 0, "translation": [f32(0.1), f32(0.2), f32(0.3)], "scale": [f32(1.1), 2.0, f32(0.7)]},
        {"children": [3], "scale": [-1.0, 1.0, f32(1.3)]},
        {"mesh": 1, "children": [4], "rotation": [f32(0.1), f32(-0.7), f32(0.1), f32(0.7)]},
        {"mesh": 0, "matrix": [f32(0.8), f32(0.6), 0.0, 0.0, f32(0.6), f32(-0.8), 0.0, 0.0, 0.0, 0.0, f32(1.7), 0.0,
                               f32(0.3), -3.0, f32(1e-3), 1.0]},
        {"mesh": 1, "translation": [5.0, 0.0, 0.0]},
        {"mesh": 1},
        {"children": [8], "translation": [1.0, 0.0, -0.0]},
        {"mesh": 1, "translation": [2.0 ** -24, 0.0, 0.0]},
        {"children": [10], "matrix": [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 1.0, 0.0, 0.0, 1.0]},
        {"mesh": 1, "translation": [3 * 2.0 ** -24, 0.0, 0.0]},
        {"mesh": 2},
        {"mesh": 1, "matrix": [f32(0.1), f32(0.2), 0.0, 0.0, f32(-0.2), f32(0.1), 0.0, 0.0, 0.0, 0.0, f32(0.3), 0.0,
                               -0.0, f32(7.1), 0.0, 1.0]}]
    for n in nodes:
        b.add("nodes", n)
    b.add("scenes", {"nodes": [5]})
    b.add("scenes", {"nodes": [9, 0, 7, 11, 12]})
    b.doc["scene"] = 1
    return b.finish()


def model_materials():
    """Every property of a material, five pictures with samplers of their own, a texture without an image, the
    defaults, each alpha mode, and numbers whose decimals round."""
    b = Builder()
    uv = [[0.0, 0.0], [1.0, 0.0], [0.0, 1.0]]
    at = _triangle(b)
    at["TEXCOORD_0"], at["TEXCOORD_1"] = (b.data(5126, "VEC2", uv, target=34962) for _ in range(2))
    b.add("meshes", {"primitives": [{"attributes": at, "material": 0}]})
    png = b"\x89PNG\r\n\x1a\n"
    for k in range(3):
        b.add("images", {"bufferView": b.view(png + bytes([k])), "mimeType": "image/png"})
    b.add("samplers", {})
    b.add("samplers", {"wrapS": 33071, "wrapT": 33648, "magFilter": 9728, "minFilter": 9987})
    b.add("samplers", {"wrapS": 10497, "wrapT": 33071, "minFilter": 9729})
    for t in ({"source": 0}, {"source": 1, "sampler": 1}, {"source": 2, "sampler": 2}, {"sampler": 0},
              {"source": 1, "sampler": 0}):
        b.add("textures", t)
    b.add("materials", {"pbrMetallicRoughness": {
        "baseColorFactor": [0.1, 0.2, 0.3, 0.4], "metallicFactor": 0.6, "roughnessFactor": 0.7,
        "baseColorTexture": {"index": 0}, "metallicRoughnessTexture": {"index": 1}},
        "normalTexture": {"index": 2, "scale": -1.3}, "occlusionTexture": {"index": 1, "strength": 0.35, "texCoord": 1},
        "emissiveTexture": {"index": 4}, "emissiveFactor": [1.0, 0.9, 0.05], "alphaMode": "MASK", "alphaCutoff": 0.33,
        "doubleSided": True})
    b.add("materials", {"alphaMode": "BLEND", "doubleSided": False, "pbrMetallicRoughness": {
        "baseColorFactor": [1, 1, 1, 0.5], "metallicFactor": 0}})
    b.add("materials", {"name": "defaults"})
    b.add("materials", {"alphaMode": "OPAQUE", "normalTexture": {"index": 3, "scale": 0.5}, "pbrMetallicRoughness": {}})
    b.add("nodes", {"mesh": 0})
    b.add("scenes", {"nodes": [0]})
    return b.finish()


def model_bones():
    """Which bones bend a vertex and what they hang on: joints and weights in the vertices' order, with normals and
    tangents, and without normals, where each triangle's corners are vertices of their own, in the indices' order, and
    the tangents are ignored; a skeleton under an armature turned and made a hundredth as large, with a second root
    joint below a node of its own; another under a matrix; one whose root is a root; the skinned node's own transform,
    which counts for nothing."""
    b = Builder()
    j8 = b.data(5121, "VEC4", [[0, 1, 0, 0], [2, 0, 0, 0], [1, 2, 0, 3]], target=34962)
    w8 = b.data(5121, "VEC4", [[128, 127, 0, 0], [255, 0, 0, 0], [3, 250, 0, 2]], target=34962, norm=True)
    tan = b.data(5126, "VEC4", [[1.0, 0.0, 0.0, 1.0], [0.0, 1.0, 0.0, -1.0], [f32(0.6), f32(0.8), 0.0, 1.0]],
                 target=34962)
    first = {"JOINTS_0": j8, "WEIGHTS_0": w8, "TANGENT": tan}
    p4 = [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [1.0, 1.0, f32(0.1)]]
    second = {"POSITION": b.data(5126, "VEC3", p4, target=34962, bounds=True),
              "JOINTS_0": b.data(5123, "VEC4", [[k, 0, 0, 0] for k in range(4)], target=34962),
              "WEIGHTS_0": b.data(5126, "VEC4", [[1.0, 0.0, 0.0, 0.0]] * 4, target=34962),
              "TANGENT": b.data(5126, "VEC4", [[1.0, 0.0, 0.0, 1.0]] * 4, target=34962)}
    b.add("meshes", {"primitives": [{"attributes": _triangle(b, first)}, {
        "attributes": second, "indices": b.data(5121, "SCALAR", [[2], [0], [1], [2], [1], [3]], target=34963)}]})
    b.add("meshes", {"primitives": [{"attributes": _triangle(b)}]})
    c = f32(0.70710678)
    for n in ({"mesh": 0, "skin": 0, "translation": [9.0, 9.0, 9.0]},
              {"children": [2, 5], "rotation": [-c, 0.0, 0.0, c], "scale": [f32(0.01)] * 3},
              {"children": [3, 4], "translation": [0.0, 1.0, 0.0]}, {"translation": [0.0, f32(0.3), 0.0]}, {},
              {"children": [6], "translation": [0.0, f32(-0.7), f32(0.2)]}, {"rotation": [0.0, 0.0, c, c]},
              {"children": [8], "matrix": [0.0, 2.0, 0.0, 0.0, -2.0, 0.0, 0.0, 0.0, 0.0, 0.0, 2.0, 0.0,
                                           f32(0.1), f32(0.2), f32(0.3), 1.0]},
              {"children": [9], "translation": [f32(0.7), 0.0, 0.0]}, {}, {"mesh": 0, "skin": 2}, {"mesh": 1}):
        b.add("nodes", n)
    b.add("skins", {"joints": [2, 3, 6, 4]})
    b.add("skins", {"joints": [9]})
    b.add("skins", {"joints": [1, 2, 3, 4]})
    b.add("scenes", {"nodes": [0, 1, 7, 10, 11]})
    return b.finish()


def model_figure():
    """A figure as Blender exports one: its armature stands on the y axis by a quarter turn about x and is a hundredth
    as large as it is made; one half hangs on the root joint and the other on its child. Beside it a mesh in a place of
    its own, seen from behind. tests/gpu_model_pipeline.cyr draws it: each half and the mesh cover whole pixels."""
    b = Builder()

    def quad(pts, nrm, tris, extra):
        at = {"POSITION": b.data(5126, "VEC3", pts, target=34962, bounds=True),
              "NORMAL": b.data(5126, "VEC3", [nrm] * 4, target=34962)}
        at.update(extra)
        return {"attributes": at, "indices": b.data(5121, "SCALAR", [[i] for i in tris], target=34963)}
    halves = []
    for joint, z0 in ((0, 0.0), (1, -50.0)):
        pts = [[-50.0, -50.0, z0], [0.0, -50.0, z0], [0.0, -50.0, z0 + 50.0], [-50.0, -50.0, z0 + 50.0]]
        halves.append(quad(pts, [0.0, f32(-0.8), f32(0.6)], [0, 1, 2, 0, 2, 3], {
            "JOINTS_0": b.data(5121, "VEC4", [[joint, 0, 0, 0]] * 4, target=34962),
            "WEIGHTS_0": b.data(5121, "VEC4", [[255, 0, 0, 0]] * 4, target=34962, norm=True)}))
        halves[-1]["material"] = joint
    b.add("meshes", {"primitives": halves})
    pts = [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 1.0, 0.0], [0.0, 1.0, 0.0]]
    b.add("meshes", {"primitives": [dict(quad(pts, [0.0, f32(-0.6), f32(-0.8)], [0, 2, 1, 0, 3, 2], {}), material=2)]})
    for e in ([0.5, 0.25, 1.0], [0.25, 0.5, 0.75]):
        b.add("materials", {"emissiveFactor": e})
    b.add("materials", {"emissiveFactor": [1.0, 0.0, 0.5], "doubleSided": True})
    c = f32(0.70710678)
    b.add("nodes", {"name": "figure", "mesh": 0, "skin": 0})
    b.add("nodes", {"name": "armature", "children": [2], "rotation": [-c, 0.0, 0.0, c], "scale": [f32(0.01)] * 3})
    b.add("nodes", {"name": "root", "children": [3], "translation": [0.0, 0.0, 10.0]})
    b.add("nodes", {"name": "tip", "translation": [0.0, 0.0, 20.0]})
    b.add("nodes", {"name": "sign", "mesh": 1, "translation": [0.5, 0.5, 0.75], "scale": [0.25, 0.25, 1.0]})
    ibm = [[1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, z, 1.0] for z in (-10.0, -30.0)]
    b.add("skins", {"joints": [2, 3], "inverseBindMatrices": b.data(5126, "MAT4", ibm)})
    b.add("scenes", {"nodes": [0, 1, 4]})
    return b.finish()


def model_mirrored():
    """Winding (§3.7.4): figures of one mesh, below an armature with a negative scale, one whose bind matrix mirrors as
    well (twice: not at all), one below a mirror given by a matrix, and one that nothing mirrors but its own node,
    which counts for nothing; rigid pieces below one, two and three mirrors."""
    b = Builder()
    bones = {"JOINTS_0": b.data(5121, "VEC4", [[0, 0, 0, 0]] * 3, target=34962),
             "WEIGHTS_0": b.data(5121, "VEC4", [[255, 0, 0, 0]] * 3, target=34962, norm=True)}
    b.add("meshes", {"primitives": [{"attributes": _triangle(b, bones)}]})
    b.add("meshes", {"primitives": [{"attributes": _triangle(b)}]})
    flip = [-1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0]
    for n in ({"children": [1, 2], "scale": [-1.0, 1.0, 1.0]}, {"translation": [0.0, 1.0, 0.0]}, {"mesh": 0, "skin": 0},
              {"mesh": 0, "skin": 1}, {"children": [5], "matrix": [0.0, 1.0, 0, 0, 1.0, 0.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0]},
              {}, {"mesh": 0, "skin": 2}, {}, {"mesh": 0, "skin": 3, "scale": [1.0, -1.0, 1.0]},
              {"mesh": 1, "scale": [1.0, 1.0, -2.0], "children": [10]}, {"mesh": 1, "scale": [-1.0, -3.0, -1.0],
                                                                      "children": [11]},
              {"mesh": 1, "matrix": flip}):
        b.add("nodes", n)
    b.add("skins", {"joints": [1]})
    b.add("skins", {"joints": [1], "inverseBindMatrices": b.data(5126, "MAT4", [flip])})
    b.add("skins", {"joints": [5]})
    b.add("skins", {"joints": [7]})
    b.add("scenes", {"nodes": [0, 3, 4, 6, 7, 8, 9]})
    return b.finish()


def model_wide():
    """12 nested matrices, the first a move by 1 and all with entries down to 2^-137, and below them eight meshes side
    by side, each moved by an odd number of 2^-24: its place is an f32 midpoint but for those entries, which say up or
    down, so every one needs the exact product, of terms hundreds of bits apart. A ninth hangs on the fourth of them."""
    b = Builder()
    b.add("meshes", {"primitives": [{"attributes": _triangle(b)}]})
    for k in range(12):
        t = 2.0 ** -(7 * k + 60)
        b.add("nodes", {"children": [k + 1] + ([20] if k == 3 else []),
                        "matrix": [1.0, t, 0.0, 0.0, t if k % 2 else -t, 1.0, 2.0 ** -90, 0.0, 0.0, 0.0, 1.0, 0.0,
                                   t if k else 1.0, 2.0 ** (k + 1), 0.0, 1.0]})
    b.doc["nodes"][-1]["children"] = list(range(12, 20))
    for k in range(8):
        b.add("nodes", {"mesh": 0, "translation": [2.0 ** -24 * (2 * k + 1), 2.0 ** (k - 12), 1.0]})
    b.add("nodes", {"mesh": 0, "scale": [f32(0.1), f32(0.2), f32(0.3)]})
    b.add("scenes", {"nodes": [0]})
    return b.finish()


def model_names():
    """What nodes are called and what they hang on (§3.5, §5.25), as in a cart whose wheels turn: two nodes of one name,
    one of them without a mesh, which carries a hub; a node without a name and one whose name is empty; a name with
    letters of two, three and four bytes, a quotation mark and a zero byte, on a node that isn't in the scene; local
    transforms by a matrix with a -0 and by each of translation, rotation and scale alone; and two skins of the same
    bones in another order."""
    b = Builder()
    b.add("meshes", {"primitives": [{"attributes": _triangle(b)}]})
    for n in ({"name": "cart", "mesh": 0, "children": [2, 1, 5], "translation": [f32(0.1), 0.5, -2.0]},
              {"name": "wheel", "children": [3], "translation": [-1.0, 0.0, f32(0.3)],
               "rotation": [0.0, 0.0, f32(0.6), f32(0.8)], "scale": [f32(1.1), f32(1.1), 1.0]},
              {"name": "wheel", "mesh": 0, "children": [4],
               "matrix": [0.0, 1.0, 0.0, 0.0, -1.0, -0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 1.0, 0.0, f32(0.3), 1.0]},
              {"name": "hub", "mesh": 0, "scale": [-1.0, f32(0.1), 2.0]},
              {"mesh": 0, "rotation": [f32(0.70710678), 0.0, 0.0, f32(0.70710678)]},
              {"name": ""},
              {"name": "R\u00e4der \u2192 \U0001f6de \"2\"\u0000!", "children": [7]},
              {"name": "arm", "children": [8]}, {"name": "hand", "translation": [0.0, 1.0, 0.0]}):
        b.add("nodes", n)
    b.add("skins", {"joints": [7, 8]})
    b.add("skins", {"joints": [8, 7]})
    b.add("scenes", {"nodes": [0]})
    return b.finish()


def _chain(depth, matrix=None):
    """A mesh on the last of depth nodes, each below the one before; no scenes, so every node is drawn. matrix: the
    index of a node given by one."""
    b = Builder()
    b.add("meshes", {"primitives": [{"attributes": _triangle(b)}]})
    for k in range(depth):
        n = {"translation": [f32(0.1), 0.0, 1.0], "rotation": [0.0, 0.0, f32(0.6), f32(0.8)]}
        if k == matrix:
            n = {"matrix": [f32(0.8), f32(0.6), 0.0, 0.0, f32(-0.6), f32(0.8), 0.0, 0.0, 0.0, 0.0, 1.0, 0.0,
                            f32(0.1), 0.0, 1.0, 1.0]}
        n["children" if k + 1 < depth else "mesh"] = [k + 1] if k + 1 < depth else 0
        b.add("nodes", n)
    return b.finish()


def model_deep():
    """128 nodes deep: as deep as load_gltf_model goes."""
    return _chain(128)


def model_deep_matrix():
    """20 nodes deep with a matrix on the way."""
    return _chain(20, 9)


def model_too_deep():
    """129 nodes deep: valid, and past load_gltf_model's own limit."""
    return _chain(129)


def mesh_layout():
    """Interleaved attributes (one view, byteStride 32), u8/u16/u32 indices, a sparse POSITION over a view and a sparse
    TEXCOORD_0 over zeros, every topology (only triangle lists are read), a primitive without POSITION (skipped)."""
    b = Builder()
    n = 4
    inter = b""
    pos = [[0.0, 0.0, 0.0], [2.0, 0.0, 0.0], [0.0, 2.0, 0.0], [2.0, 2.0, 0.5]]
    for i in range(n):
        inter += struct.pack("<3f3f2f", *pos[i], 0.0, 0.0, 1.0, 0.25 * i, 1.0 - 0.25 * i)
    v = b.view(inter, stride=32, target=34962)
    a_pos = b.acc(v, 5126, "VEC3", n, mn=[0.0, 0.0, 0.0], mx=[2.0, 2.0, 0.5])
    a_nrm = b.acc(v, 5126, "VEC3", n, offset=12)
    a_uv = b.acc(v, 5126, "VEC2", n, offset=24)
    prims = []
    for ct in (5121, 5123, 5125):
        prims.append({"attributes": {"POSITION": a_pos, "NORMAL": a_nrm, "TEXCOORD_0": a_uv},
                      "indices": b.data(ct, "SCALAR", [[0], [1], [2], [2], [1], [3]], target=34963)})
    # sparse POSITION: base positions with element 2 replaced; bounds after substitution
    base = b.data(5126, "VEC3", pos, target=34962)
    sp_pos = copy.deepcopy(b.doc["accessors"][base])
    si = b.view(struct.pack("<H", 2) + b"\0\0")
    sv = b.view(struct.pack("<3f", 0.0, 3.0, -1.0))
    sp_pos["sparse"] = {"count": 1, "indices": {"bufferView": si, "componentType": 5123},
                        "values": {"bufferView": sv}}
    sp_pos["min"], sp_pos["max"] = [0.0, 0.0, -1.0], [2.0, 3.0, 0.5]
    a_sp = b.add("accessors", sp_pos)
    si2 = b.view(struct.pack("<BB", 1, 3) + b"\0\0")
    sv2 = b.view(struct.pack("<4f", 0.5, 0.5, 1.0, 1.0))
    a_zero_uv = b.add("accessors", {"componentType": 5126, "count": n, "type": "VEC2", "sparse": {
        "count": 2, "indices": {"bufferView": si2, "componentType": 5121}, "values": {"bufferView": sv2}}})
    prims.append({"attributes": {"POSITION": a_sp, "TEXCOORD_0": a_zero_uv}, "material": 0,
                  "indices": b.data(5123, "SCALAR", [[0], [1], [2], [2], [1], [3]], target=34963)})
    for mode, cnt in ((0, 4), (1, 4), (2, 4), (3, 4), (5, 4), (6, 4)):
        prims.append({"attributes": {"POSITION": a_pos, "NORMAL": a_nrm}, "mode": mode})
    prims.append({"attributes": {"NORMAL": a_nrm, "TEXCOORD_0": a_uv},
                  "indices": b.data(5123, "SCALAR", [[0], [1], [2], [2], [1], [3]], target=34963)})
    b.add("meshes", {"primitives": prims[:4]})
    b.add("meshes", {"primitives": prims[4:]})
    b.add("materials", {"name": "plain"})
    return b.finish()


def mesh_morph_skin():
    """A morph-target mesh and a skinned mesh (JOINTS_0/WEIGHTS_0, unorm8 weights summing to 255): valid, and the
    loader reads their base attributes."""
    b = Builder()
    pos = [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]
    a_pos = b.data(5126, "VEC3", pos, target=34962, bounds=True)
    a_nrm = b.data(5126, "VEC3", [[0.0, 0.0, 1.0]] * 3, target=34962)
    d = [[0.0, 0.0, 0.5], [0.0, 0.0, 0.25], [0.0, 0.0, 0.0]]
    a_d = b.data(5126, "VEC3", d, target=34962, bounds=True)
    b.add("meshes", {"primitives": [{"attributes": {"POSITION": a_pos, "NORMAL": a_nrm}, "targets": [{"POSITION": a_d}]}],
                     "weights": [0.5]})
    a_j = b.data(5121, "VEC4", [[0, 1, 0, 0], [1, 0, 0, 0], [0, 1, 0, 0]], target=34962, stride=4)
    a_w = b.data(5121, "VEC4", [[128, 127, 0, 0], [255, 0, 0, 0], [3, 252, 0, 0]], target=34962, norm=True, stride=4)
    a_pos2 = b.data(5126, "VEC3", pos, target=34962, bounds=True)
    b.add("meshes", {"primitives": [{"attributes": {"POSITION": a_pos2, "JOINTS_0": a_j, "WEIGHTS_0": a_w}}]})
    ibm = [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0]
    a_ibm = b.data(5126, "MAT4", [ibm, ibm])
    b.add("nodes", {"mesh": 0, "weights": [0.25]})
    b.add("nodes", {"mesh": 1, "skin": 0})
    b.add("nodes", {"children": [3]})
    b.add("nodes", {"translation": [0.0, 1.0, 0.0]})
    b.add("skins", {"joints": [2, 3], "inverseBindMatrices": a_ibm, "skeleton": 2})
    b.add("scenes", {"nodes": [0, 1, 2]})
    return b.finish()


FLAT_NEAR_TIES = [
    # integer positions (exact in f32) whose normal's y component lies so close to an f32 midpoint that an f64
    # estimate (the cross product to 2^-40, its norm and the quotient in f64) rounds it the wrong way: up, up, down,
    # down (found by a search over u × v = n with n chosen beside a midpoint)
    ([2820, 720, -1033], [2820, 1196391, -3113651], [2821, 5237309, 1080104]),
    ([942, -51, 2169], [942, -3921429, -2243248], [943, 7269372, -321518]),
    ([206, -1625, 305], [206, 2031116, -3571164], [207, -5361157, 762437]),
    ([2995, 677, -2908], [2995, -3840824, -3945243], [2996, 4399017, -68626]),
]


def mesh_flat_exact():
    """Implicit flat normals at their exact values: the near ties above; a small triangle far from the origin (its
    products cancel); exponents 2^100 to 2^-120 in one triangle; a component of -2^-160, which rounds to -0, and one of
    -1.3 · 2^-150, which rounds to the f32 subnormal -2^-149; a component of exactly 0 whose f64 products are each -0
    (from -0 coordinates), +0."""
    b = Builder()
    tris = [[[float(c) for c in p] for p in t] for t in FLAT_NEAR_TIES]
    o = [f32(1000.5), f32(2000.25), f32(-3000.125)]
    tris.append([o, [f32(1000.501), o[1], f32(-3000.123)], [o[0], f32(2000.253), f32(-3000.126)]])
    tris.append([[0.0, 0.0, 0.0], [2.0 ** 100, 0.0, 0.0], [0.0, 2.0 ** -100, 2.0 ** -120]])
    tris.append([[0.0, 0.0, 0.0], [0.0, 1.0, 0.0], [2.0 ** 60, 0.0, -2.0 ** -100]])
    tris.append([[0.0, 0.0, 0.0], [0.0, 1.0, 0.0], [2.0 ** 60, 0.0, -f32(1.3) * 2.0 ** -90]])
    tris.append([[0.0, 0.0, 0.0], [1.0, 1.0, -0.0], [0.0, -1.0, -0.0]])
    pos = [p for t in tris for p in t]
    b.add("meshes", {"primitives": [{"attributes": {"POSITION": b.data(5126, "VEC3", pos, target=34962,
                                                                         bounds=True)}}]})
    return b.finish()


def mesh_colors():
    """COLOR_0 as float VEC4, unorm8 VEC3 (alpha 1, each element padded to 4 bytes) and unorm16 VEC3 (padded to 8),
    beside a COLOR_1 the loader doesn't read. The unorm8 primitive has no NORMAL: its flat-shaded corners keep their
    colours and UVs."""
    b = Builder()
    pos = [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [1.0, 1.0, 0.5]]
    n = len(pos)
    nrm = b.data(5126, "VEC3", [[0.0, 0.0, 1.0]] * n, target=34962)
    uv = b.data(5126, "VEC2", [[0.0, 0.0], [1.0, 0.0], [0.0, 1.0], [f32(0.3), f32(0.7)]], target=34962)
    c4 = b.data(5126, "VEC4", [[0.0, 0.25, 1.0, 0.5], [f32(0.1), f32(0.2), f32(0.3), 1.0], [1.0, 1.0, 1.0, 0.0],
                               [0.5, 0.5, 0.5, f32(0.7)]], target=34962)
    c1 = b.data(5126, "VEC3", [[1.0, 0.0, 0.0]] * n, target=34962)
    c8 = b.data(5121, "VEC3", [[3, 6, 7], [12, 13, 14], [255, 0, 128], [24, 25, 26]], target=34962, norm=True,
                stride=4)
    c16 = b.data(5123, "VEC3", [[257, 261, 265], [65535, 0, 32768], [1, 2, 3], [269, 273, 277]], target=34962,
                 norm=True, stride=8)
    prims = []
    for at in ({"NORMAL": nrm, "COLOR_0": c4, "COLOR_1": c1}, {"TEXCOORD_0": uv, "COLOR_0": c8},
               {"NORMAL": nrm, "COLOR_1": c1, "COLOR_0": c16}):
        at["POSITION"] = b.data(5126, "VEC3", pos, target=34962, bounds=True)
        prims.append({"attributes": at, "indices": b.data(5121, "SCALAR", [[0], [1], [2], [2], [1], [3]],
                                                          target=34963)})
    b.add("meshes", {"primitives": prims})
    return b.finish()


def anim_weights():
    """mesh_morph_skin with a clip: a weights channel (not read, but its last key, 3, is the clip's duration,
    §3.11.3), a joint's translation, and a rotation of a node that is not a joint. The joint's translation is integers
    past 2^53, each read as its binary64 (JSON rule 7) and narrowed once: 2^60 + 2^36 + 1 is 2^60 + 2^36 as a
    binary64, an f32 midpoint, so 2^60 (ties to even), where rounding the integer straight to f32 gives 2^60 + 2^37."""
    d, bn = mesh_morph_skin()
    b = Builder()
    b.doc, b.bin = copy.deepcopy(d), bytearray(bn)
    b.doc["nodes"][3]["translation"] = [2 ** 60 + 2 ** 36 + 1, 2 ** 24 + 1, -(2 ** 53 + 1)]

    def times(ts):
        return b.data(5126, "SCALAR", [[t] for t in ts], bounds=True)
    samplers = [{"input": times([0.0, 3.0]), "output": b.data(5126, "SCALAR", [[0.0], [1.0]])},
                {"input": times([0.0, 1.0]), "output": b.data(5126, "VEC3", [[0.0, 0.0, 0.0], [0.0, 2.0, 0.0]])},
                {"input": times([0.0, 2.0]), "output": b.data(5126, "VEC4", [[0.0, 0.0, 0.0, 1.0],
                                                                             [0.0, 0.0, f32(0.6), f32(0.8)]])}]
    b.add("animations", {"name": "morph", "samplers": samplers, "channels": [
        {"sampler": 0, "target": {"node": 0, "path": "weights"}},
        {"sampler": 1, "target": {"node": 3, "path": "translation"}},
        {"sampler": 2, "target": {"node": 1, "path": "rotation"}}]})
    return b.finish()


MESH_INVALID = {
    # (base, edits): a mesh MUST broken
    "index_past_vertices": (mesh_flat, lambda d, bn: _patch_index(d, bn, 0, 7)),
    "index_restart": (mesh_flat, lambda d, bn: _patch_index(d, bn, 0, 65535)),
    "triangles_count": (mesh_flat, lambda d, bn: _set(["accessors", 1, "count"], 5)(d)),
    "nan_position": (mesh_flat, lambda d, bn: _patch_f32(d, bn, 2, 0, float("nan"))),
    "uv_snorm": (mesh_unorm, lambda d, bn: _set(["accessors", 0, "componentType"], 5120)(d)),
    "uv_not_aligned": (mesh_unorm, lambda d, bn: _set(["bufferViews", 0, "byteStride"], _DEL)(d)),
    # tightly packed, an element of 6 or 3 bytes puts the next one off the 4-byte boundary (§3.6.2.4)
    "tight_color_vec3_u16": (tight_attributes, lambda d, bn: _set(["accessors", 10, "type"], "VEC3")(d)),
    "tight_color_vec3_u8": (tight_attributes, lambda d, bn: _set(["accessors", 4, "type"], "VEC3")(d)),
    "color_above_1": (mesh_unorm, lambda d, bn: _patch_f32(d, bn, len(d["accessors"]) - 1, 0, 1.5)),
    "shared_view_no_stride": (mesh_layout, lambda d, bn: _set(["bufferViews", 0, "byteStride"], _DEL)(d)),
    "stride_below_element": (mesh_layout, lambda d, bn: _set(["bufferViews", 0, "byteStride"], 8)(d)),
    "sparse_not_increasing": (mesh_layout, lambda d, bn: _patch_sparse(d, bn)),
    "sparse_count_above": (mesh_layout, lambda d, bn: _set(["accessors", 8, "sparse", "count"], 5)(d)),
    "sparse_bounds_unsubstituted": (mesh_layout, lambda d, bn: _set(["accessors", 7, "max"], [2.0, 2.0, 0.5])(d)),
    "weights_sum": (mesh_morph_skin, lambda d, bn: _patch_u8(d, bn, 4, 0, 100)),
    "joints_without_weights": (mesh_morph_skin, lambda d, bn: _set(["meshes", 1, "primitives", 0, "attributes",
                                                                    "WEIGHTS_0"], _DEL)(d)),
    "skin_needs_joints": (mesh_morph_skin, lambda d, bn: _set(["nodes", 1, "mesh"], 0)(d)),
    "joint_index_past_skin": (mesh_morph_skin, lambda d, bn: _patch_u8(d, bn, 3, 1, 2)),
    "morph_count": (mesh_morph_skin, lambda d, bn: _set(["accessors", 2, "count"], 2)(d)),
    "morph_no_bounds": (mesh_morph_skin, lambda d, bn: _set(["accessors", 2, "min"], _DEL)(d)),
    "node_weights_count": (mesh_morph_skin, lambda d, bn: _set(["nodes", 0, "weights"], [0.25, 0.75])(d)),
    "uint32_attribute": (mesh_layout, lambda d, bn: _set(["meshes", 0, "primitives", 0, "attributes", "_ID"],
                                                         5)(d)),
}


def _acc_byte(d, ai, el, comp):
    a = d["accessors"][ai]
    v = d["bufferViews"][a["bufferView"]]
    cs = {5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4}[a["componentType"]]
    size = cs * NCOMP[a["type"]]
    return v["byteOffset"] + a.get("byteOffset", 0) + el * v.get("byteStride", size) + comp * cs


def _patch_index(d, bn, prim_acc, value):
    off = _acc_byte(d, 1, 0, 0)
    bn[off:off + 2] = struct.pack("<H", value)


def _patch_f32(d, bn, ai, el, value):
    off = _acc_byte(d, ai, el, 0)
    bn[off:off + 4] = struct.pack("<f", value)


def _patch_u8(d, bn, ai, el, value):
    off = _acc_byte(d, ai, el, 0)
    bn[off] = value


def _patch_sparse(d, bn):
    a = d["accessors"][8]
    v = d["bufferViews"][a["sparse"]["indices"]["bufferView"]]
    bn[v["byteOffset"]:v["byteOffset"] + 2] = bytes([3, 1])


# ── family 3: skins and animations ──────────────────────────────────────────────────────

S8 = [9, 13, 18, 26, 36, 52, 72, 104, -104, -128, 127, 0]     # snorm8 values where c · f32(1/127) misses
S16 = [-32672, -32544, -32416, -32288, 32767, -32768, 1, 0]


def anim():
    """A five-joint skin under a non-joint armature node, bind matrices, and clips: translation (float), rotations as
    float, snorm8, unorm8, snorm16, unorm16, LINEAR, STEP and CUBICSPLINE, a channel on a non-joint node that ends
    last (it sets the duration, §3.11.3), an unnamed clip and one named ""."""
    b = Builder()

    def times(ts):
        return b.data(5126, "SCALAR", [[f32(t)] for t in ts], bounds=True)
    t3 = times([0.0, 0.5, 1.25])
    t2 = times([0.0, 1.0])
    t_late = times([0.25, 2.5])
    tr = b.data(5126, "VEC3", [[0.0, 0.0, 0.0], [f32(0.1), 1.0, 0.0], [2.0, f32(0.3), -1.0]])
    q8 = b.data(5120, "VEC4", [S8[0:4], S8[4:8], S8[8:12]], norm=True)
    qu8 = b.data(5121, "VEC4", [UNORM8[0:4], UNORM8[4:8], UNORM8[8:12]], norm=True)
    q16 = b.data(5122, "VEC4", [S16[0:4], S16[4:8], S16[0:4]], norm=True)
    qu16 = b.data(5123, "VEC4", [UNORM16[0:4], UNORM16[4:8], UNORM16[8:12]], norm=True)
    cub = b.data(5126, "VEC4", [[0.0, 0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0], [0.0, 0.0, 0.1, 0.0],
                                [0.0, 0.0, -0.1, 0.0], [0.0, 0.0, f32(0.6), f32(0.8)], [0.0, 0.0, 0.0, 0.0]])
    sc = b.data(5126, "VEC3", [[1.0, 1.0, 1.0], [f32(1.5), 2.0, f32(0.7)]])
    step = b.data(5126, "VEC3", [[0.0, 1.0, 0.0], [0.0, 2.0, 0.0], [0.0, 3.0, 0.0]])
    ibm = []
    for k in range(5):
        ibm.append([1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, -float(k), 0.0, f32(0.5) * k, 1.0])
    a_ibm = b.data(5126, "MAT4", ibm)
    b.add("nodes", {"name": "armature", "children": [1], "translation": [0.0, 0.0, 5.0]})
    b.add("nodes", {"name": "hip", "children": [2, 3], "translation": [0.0, 1.0, 0.0]})
    b.add("nodes", {"name": "spine", "children": [4], "rotation": [0.0, f32(0.6), 0.0, f32(0.8)]})
    b.add("nodes", {"name": "leg", "scale": [1.0, 2.0, f32(0.5)]})
    b.add("nodes", {"name": "head", "translation": [f32(0.1), f32(0.2), f32(0.3)], "rotation": [0.0, 0.0, 0.0, 1.0],
                    "scale": [f32(1.1), 1.0, 1.0], "children": [5]})
    b.add("nodes", {"name": "hat (not a joint)"})
    b.add("skins", {"joints": [1, 2, 3, 4], "inverseBindMatrices": a_ibm, "skeleton": 0})
    b.add("scenes", {"nodes": [0]})
    samplers = [{"input": t3, "output": tr}, {"input": t3, "output": q8}, {"input": t3, "output": qu8,
                                                                          "interpolation": "STEP"},
                {"input": t3, "output": q16}, {"input": t3, "output": qu16},
                {"input": t2, "output": cub, "interpolation": "CUBICSPLINE"}, {"input": t2, "output": sc},
                {"input": t_late, "output": sc}, {"input": t3, "output": step, "interpolation": "STEP"}]
    chans = [(0, 1, "translation"), (1, 1, "rotation"), (2, 2, "rotation"), (3, 3, "rotation"), (5, 4, "rotation"),
             (6, 3, "scale"), (7, 5, "scale"), (8, 4, "translation")]
    b.add("animations", {"name": "walk", "samplers": samplers,
                         "channels": [{"sampler": s, "target": {"node": n, "path": p}} for s, n, p in chans]})
    b.add("animations", {"samplers": [{"input": t2, "output": sc}, {"input": t3, "output": qu16}],
                         "channels": [{"sampler": 0, "target": {"node": 3, "path": "scale"}},
                                      {"sampler": 1, "target": {"path": "rotation"}},
                                      {"sampler": 1, "target": {"node": 4, "path": "rotation"}}]})
    b.add("animations", {"name": "", "samplers": [{"input": t2, "output": sc}],
                         "channels": [{"sampler": 0, "target": {"node": 2, "path": "scale"}}]})
    return b.finish()


def _rot_z(deg):
    import math
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return [f32(c), f32(s), 0.0, 0.0, f32(-s), f32(c), 0.0, 0.0, 0.0, 0.0, 1.0, 0.0]


def matrix_joints():
    """Joints given by matrices, each decomposed exactly: identity; the 120° permutation (trace exactly 0); the three
    180° turns (each diagonal branch); a mirror (negative determinant); rotations by 30° and 75° in f32 (columns not
    exactly unit); a 3-4-5 rotation with scale 5 (rational); a 45° rotation with non-uniform scale."""
    import math
    mats = [
        [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0],
        [0, 1.0, 0, 0, 0, 0, 1.0, 0, 1.0, 0, 0, 0, 1.0, 2.0, 3.0, 1.0],
        [1.0, 0, 0, 0, 0, -1.0, 0, 0, 0, 0, -1.0, 0, 0, 0, 0, 1.0],
        [-1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, -1.0, 0, 0, 0, 0, 1.0],
        [-1.0, 0, 0, 0, 0, -1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0],
        [-2.0, 0, 0, 0, 0, 2.0, 0, 0, 0, 0, 2.0, 0, 0, 0, 0, 1.0],
        _rot_z(30) + [f32(0.5), f32(-0.25), 7.0, 1.0],
        _rot_z(75) + [0.0, 0.0, 0.0, 1.0],
        [3.0, 4.0, 0, 0, -4.0, 3.0, 0, 0, 0, 0, 5.0, 0, 0, 0, 0, 1.0],
    ]
    c, s = math.cos(math.radians(45)), math.sin(math.radians(45))
    sx, sy, sz = 2.0, 3.0, 0.5
    mats.append([f32(sx), 0, 0, 0, 0, f32(sy * c), f32(sy * s), 0, 0, f32(-sz * s), f32(sz * c), 0, 0, 0, 0, 1.0])
    b = Builder()
    for m in mats:
        b.add("nodes", {"matrix": [float(x) for x in m]})
    root = b.add("nodes", {"children": list(range(len(mats)))})
    b.add("skins", {"joints": list(range(len(mats)))})
    b.add("scenes", {"nodes": [root]})
    return b.finish()


def _fbits(b):
    return struct.unpack("<f", struct.pack("<I", b))[0]


# (e1, e2) as f32 bits for columns (1, 0, e1), (0, 1, e2), (0, 0, 1): q_w beside 1 − 2^-25 (two), q_x beside a midpoint
# (two), each so close that an f64 estimate (the port's fast path) rounds it the wrong way; found by a search that
# solves for one coordinate and tries the f32 values around it
DC_NEAR_TIES = [(0x395B6E80, 0x3A2C81C2), (0x396A8756, 0x3A2B42C7), (0x3B4B1380, 0x3A16CBFB),
                (0x395350EF, 0x3A365C92)]


def matrix_exact():
    """Matrix joints whose decomposition needs exact decisions: the trace exactly 0 with a nonzero diagonal (columns of
    length 3); x_00 = x_11 = −1/√2, an irrational tie between diagonal entries; a column of length 2^24 + 1, an f32
    midpoint (ties to even: 2^24), and one 2^-4 longer in its third coordinate, which an f64 sum can't see (2^24 + 2);
    a column whose length rounds past the largest f32 (∞); a quaternion component of −2^-151 (−0); the near ties;
    x_00 = x_11 = x_22 = −1/3 (ties that pick branch 2; the columns are orthogonal, so every branch agrees), and
    x_00 = x_11 = −1/3 above x_22 = −2/3 in columns that aren't (the tie picks branch 1, which differs from branch 0's
    quaternion); a general matrix in branch 0 and in branch 2, and one in
    branch 1 whose x_00 = −0.6 lies below x_11 = −4/√89 though its numerator is the smaller (columns of different
    lengths); x_00 = x_11 exactly in columns of 24-bit integers, of equal length by 50 = 5² + 5² = 1² + 7² (their
    squares' products need more than 53 bits), which picks branch 1."""
    def m(c0, c1, c2, t=(0.0, 0.0, 0.0)):
        return [float(v) for v in list(c0) + [0] + list(c1) + [0] + list(c2) + [0] + list(t) + [1]]
    big = 1.5 * 2.0 ** 127
    mats = [m((1, 2, 2), (2, 1, 2), (2, -1, -2)),
            m((-1, 0, 1), (0, -1, 1), (0, 0, -1)),
            m((2 ** 24 - 1, 2 ** 13, 0), (0, 0, 1), (0, 1, 0)),
            m((2 ** 24 - 1, 2 ** 13, 2.0 ** -4), (0, 0, 1), (0, 1, 0)),
            m((big, big, 0), (0, 0, 1), (-1, 1, 0)),
            m((1, 0, 0), (0, 1, -(2.0 ** -149)), (0, 0, 1))]
    mats += [m((1, 0, _fbits(e1)), (0, 1, _fbits(e2)), (0, 0, 1)) for e1, e2 in DC_NEAR_TIES]
    mats += [m((-1, 2, 2), (2, -1, 2), (2, 2, -1)), m((-1, 2, 2), (2, -1, -2), (1, 2, -2)),
             m((1, 3, 9), (3, -5, 4), (2, 1, -3)),
             m((-4, 1, 2), (2, -3, 1), (1, 2, 5)), m((-3, 4, 0), (3, -4, 8), (0, 3, -4))]
    k = 2 ** 21 + 1
    mats.append(m((-16777215, 5 * k, 5 * k), (k, -16777215, 7 * k), (5, 5, -9)))
    b = Builder()
    for mt in mats:
        b.add("nodes", {"matrix": mt})
    root = b.add("nodes", {"children": list(range(len(mats)))})
    b.add("skins", {"joints": list(range(len(mats)))})
    b.add("scenes", {"nodes": [root]})
    return b.finish()


def float_stress():
    """400 joints whose 4,000 TRS decimals sit beside f32 midpoints: each reads as its binary64 (JSON rule 7), then
    narrows to f32 once; where the binary64 is the midpoint itself, ties go to even. Also the glTF bench's large
    document (tests/gltf.bcyr)."""
    import random
    rng = random.Random(20261202)
    b = Builder()
    from decimal import Decimal, getcontext
    getcontext().prec = 60

    def near_mid(lo, hi):
        x = f32(rng.uniform(lo, hi))
        bx = struct.unpack("<I", struct.pack("<f", x))[0]
        nx = struct.unpack("<f", struct.pack("<I", bx + (1 if x >= 0 else -1)))[0] if x != 0 else 1e-45
        mid = (Decimal(x) + Decimal(nx)) / 2
        k = rng.choice([-1, 1]) * Decimal(rng.choice([1, 3, 7])) * Decimal(10) ** rng.randint(-26, -19) * abs(mid)
        return Raw(format(mid + k, ".25e"))
    joints = []
    for i in range(400):
        node = {"translation": [near_mid(-100, 100) for _ in range(3)],
                "rotation": [near_mid(-0.99, 0.99) for _ in range(4)],
                "scale": [near_mid(0.01, 10) for _ in range(3)]}
        joints.append(b.add("nodes", node))
    root = b.add("nodes", {"children": joints})
    b.add("skins", {"joints": joints})
    b.add("scenes", {"nodes": [root]})
    return b.finish()


ANIM_INVALID = {
    "input_no_bounds": (anim, lambda d, bn: _set(["accessors", 0, "min"], _DEL)(d)),
    "input_bounds_wrong": (anim, lambda d, bn: _set(["accessors", 0, "max"], [1.5])(d)),
    "input_unorm8": (anim, lambda d, bn: _set(["animations", 0, "samplers", 0, "input"], 5)(d)),
    "times_not_increasing": (anim, lambda d, bn: _patch_f32(d, bn, 0, 1, 1.25) or
                             _set(["accessors", 0, "max"], [1.25])(d)),
    "time_negative": (anim, lambda d, bn: _patch_f32(d, bn, 0, 0, -0.5) or _set(["accessors", 0, "min"], [-0.5])(d)),
    "time_nan": (anim, lambda d, bn: _patch_f32(d, bn, 0, 2, float("nan"))),
    "output_count": (anim, lambda d, bn: _set(["animations", 0, "samplers", 0, "input"], 1)(d)),
    "cubic_count": (anim, lambda d, bn: _set(["animations", 0, "samplers", 5, "output"], 4)(d)),
    "translation_unorm8": (anim, lambda d, bn: _set(["accessors", 3, "componentType"], 5121)(d) or
                           _set(["accessors", 3, "normalized"], True)(d)),
    "rotation_vec3": (anim, lambda d, bn: _set(["animations", 0, "samplers", 1, "output"], 3)(d)),
    "rotation_not_normalized": (anim, lambda d, bn: _set(["accessors", 4, "normalized"], _DEL)(d)),
    "target_twice": (anim, lambda d, bn: _set(["animations", 0, "channels", 1, "target", "node"], 2)(d)),
    "weights_no_morph": (anim, lambda d, bn: _set(["animations", 0, "channels", 0, "target", "path"], "weights")(d)),
    "path_unknown": (anim, lambda d, bn: _set(["animations", 0, "channels", 0, "target", "path"], "color")(d)),
    "interpolation_unknown": (anim, lambda d, bn: _set(["animations", 0, "samplers", 0, "interpolation"], "SMOOTH")(d)),
    "channel_sampler_oob": (anim, lambda d, bn: _set(["animations", 0, "channels", 0, "sampler"], 9)(d)),
    "channels_empty": (anim, lambda d, bn: _set(["animations", 2, "channels"], [])(d)),
    "output_nan": (anim, lambda d, bn: _patch_f32(d, bn, 3, 1, float("inf"))),
    "joints_dup": (anim, lambda d, bn: _set(["skins", 0, "joints"], [1, 2, 2, 4])(d)),
    "joints_no_common_ancestor": (anim, lambda d, bn: _set(["skins", 0, "joints"], [1, 2, 3, 4, 6])(d) or
                                  _set(["nodes"], d["nodes"] + [{}])(d) or _set(["skins", 0, "skeleton"], _DEL)(d)),
    "skeleton_not_ancestor": (anim, lambda d, bn: _set(["skins", 0, "skeleton"], 3)(d)),
    "ibm_type": (anim, lambda d, bn: _set(["skins", 0, "inverseBindMatrices"], 8)(d)),
    "ibm_count": (anim, lambda d, bn: _set(["accessors", 11, "count"], 3)(d)),
    "ibm_last_row": (anim, lambda d, bn: _patch_f32_comp(d, bn, 11, 1, 15, 2.0)),
    "matrix_animated": (matrix_joints, lambda d, bn: _add_anim_on(d, bn, 0)),
}


def _patch_f32_comp(d, bn, ai, el, comp, value):
    off = _acc_byte(d, ai, el, comp)
    bn[off:off + 4] = struct.pack("<f", value)


def _add_anim_on(d, bn, node):
    """Appends an input/output pair and a clip translating node: invalid when the node has a matrix."""
    t_off = len(bn) + (-len(bn) % 4)
    raw = struct.pack("<2f", 0.0, 1.0) + struct.pack("<6f", 0, 0, 0, 1, 1, 1)
    bn += b"\0" * (-len(bn) % 4) + raw
    d["buffers"] = [{"byteLength": len(bn)}]
    nv = len(d.setdefault("bufferViews", []))
    d["bufferViews"] += [{"buffer": 0, "byteOffset": t_off, "byteLength": 8},
                         {"buffer": 0, "byteOffset": t_off + 8, "byteLength": 24}]
    na = len(d.setdefault("accessors", []))
    d["accessors"] += [{"bufferView": nv, "componentType": 5126, "count": 2, "type": "SCALAR", "min": [0.0],
                        "max": [1.0]}, {"bufferView": nv + 1, "componentType": 5126, "count": 2, "type": "VEC3"}]
    d["animations"] = [{"samplers": [{"input": na, "output": na + 1}],
                        "channels": [{"sampler": 0, "target": {"node": node, "path": "translation"}}]}]


def joint_intermediate():
    """A joint below a non-joint node below a joint: the skeleton can't represent the middle node's transform, so the
    loader refuses it (valid glTF, beyond soorat's skeleton)."""
    b = Builder()
    b.add("nodes", {"children": [1]})
    b.add("nodes", {"translation": [0.0, 1.0, 0.0], "children": [2]})
    b.add("nodes", {"rotation": [0.0, 0.0, f32(0.6), f32(0.8)]})
    b.add("skins", {"joints": [0, 2]})
    b.add("scenes", {"nodes": [0]})
    return b.finish()


# ── containers ─────────────────────────────────────────────────────────────────────────

def containers(doc, binary):
    """GLB and text containers of spec_ok: (name, bytes)."""
    ok = glb(doc, binary)
    out = [("glb_unknown_chunk.glb", glb(doc, binary, [(0x5A595857, b"\x01\x02\x03\x04")]))]
    js = pretty(doc).encode() + b"   "
    js_nul = pretty(doc).encode()
    js_nul += b"\0" * (-len(js_nul) % 4 or 4)
    out.append(("glb_json_nul_padded.glb", _glb_chunks([(0x4E4F534A, js_nul), (0x004E4942, binary)])))
    bad_len = bytearray(ok)
    bad_len[8:12] = struct.pack("<I", len(ok) + 4)
    out.append(("glb_length_long.glb", bytes(bad_len)))
    out.append(("glb_trailing.glb", ok[:8] + struct.pack("<I", len(ok) + 4) + ok[12:] + b"\0\0\0\0"))
    short_bin = dict(copy.deepcopy(doc))
    short_bin["buffers"] = [{"byteLength": len(binary) + 8}]
    out.append(("glb_bin_short.glb", glb(short_bin, binary)))
    out.append(("glb_bin_first.glb", _glb_chunks([(0x004E4942, binary), (0x4E4F534A, _pad(js))])))
    out.append(("glb_two_json.glb", _glb_chunks([(0x4E4F534A, _pad(js)), (0x4E4F534A, _pad(js)), (0x004E4942, binary)])))
    out.append(("glb_bin_after_unknown.glb", _glb_chunks([(0x4E4F534A, _pad(js)), (0x5A595857, b"abcd"),
                                                          (0x004E4942, binary)])))
    v1 = bytearray(ok)
    v1[4:8] = struct.pack("<I", 1)
    out.append(("glb_version_1.glb", bytes(v1)))
    # text: the same document with its buffer as a data URL, and variants
    import base64
    tdoc = copy.deepcopy(doc)
    tdoc["buffers"] = [{"byteLength": len(binary), "uri": "data:application/octet-stream;base64," +
                        base64.b64encode(binary).decode()}]
    out.append(("text_data_uri.gltf", pretty(tdoc).encode()))
    g2 = copy.deepcopy(tdoc)
    g2["buffers"][0]["uri"] = "data:application/gltf-buffer;base64," + base64.b64encode(binary).decode()
    g2["images"] = [{"uri": "data:image/png;base64," + base64.b64encode(PNG_BYTES).decode()}]
    out.append(("text_data_uri_image.gltf", pretty(g2).encode()))
    # an image's data URL (RFC 2397): percent-encoded bytes, a non-ASCII character standing for its UTF-8 bytes
    # (escaped in the JSON, and raw); a malformed escape or a "base64" without its ";" (so not base64) per the RFC
    for name, uri in (("pct", "data:image/png,%89PNG%0d%0A%1A%0Aé%41"),
                      ("pct_raw_utf8", Raw('"data:,é€%F0%9F%98%80"')), ("pct_truncated", "data:image/png,%4"),
                      ("pct_bad_hex", "data:,%+f"), ("no_semicolon", "data:base64,QQ=="),
                      ("upper", "DATA:IMAGE/PNG;BASE64,QUJD"), ("empty_media", "data:;base64,QUJD")):
        g = copy.deepcopy(g2)
        g["images"] = [{"uri": uri}]
        out.append((f"text_data_uri_image_{name}.gltf", pretty(g).encode()))
    g3 = copy.deepcopy(tdoc)
    g3["buffers"][0]["uri"] = "data:text/plain;base64," + base64.b64encode(binary).decode()
    out.append(("text_data_uri_media.gltf", pretty(g3).encode()))
    g3["buffers"][0]["uri"] = "data: application/octet-stream;base64," + base64.b64encode(binary).decode()
    out.append(("text_data_uri_media_space.gltf", pretty(g3).encode()))
    g4 = copy.deepcopy(tdoc)
    g4["buffers"][0]["uri"] = "data:application/octet-stream;base64," + base64.b64encode(binary[:-8]).decode()
    out.append(("text_data_uri_short.gltf", pretty(g4).encode()))
    g5 = copy.deepcopy(tdoc)
    g5["buffers"][0]["uri"] = "geometry.bin"
    out.append(("text_external_buffer.gltf", pretty(g5).encode()))
    g6 = copy.deepcopy(tdoc)
    g6["buffers"].append({"byteLength": 16, "uri": "unused.bin"})
    out.append(("text_external_unused.gltf", pretty(g6).encode()))
    out.append(("text_nan.gltf", pretty(tdoc).replace('"yfov": 0.8', '"yfov": NaN').encode()))
    out.append(("text_trailing_comma.gltf", pretty(tdoc).replace('"scene": 0', '"scene": 0,').encode()))
    out.append(("text_lone_cr_ws.gltf", pretty(tdoc).replace("\n", "\r").encode()))
    out.append(("text_root_array.gltf", b"[]\n"))
    t = pretty(tdoc).encode()
    for name, bad in (("utf8_bad_continuation", b"q\xc3A"), ("utf8_overlong", b"q\xe0\x80\xaf"),
                      ("utf8_surrogate", b"q\xed\xa0\x80"),
                      ("utf8_surrogate_high", b"q\xed\xbf\xbf"), ("utf8_above_max", b"q\xf4\x90\x80\x80"),
                      ("utf8_edges", b"q\xc2\x80\xe0\xa0\x80\xf0\x90\x80\x80\xf4\x8f\xbf\xbf\xed\x9f\xbf\xee\x80\x80")):
        out.append((f"text_{name}.gltf", t.replace(b'"quad"', b'"' + bad + b'"', 1)))
    out.append(("glb_no_bin_chunk.glb", _glb_chunks([(0x4E4F534A, _pad(pretty(doc).encode()))])))
    tjs = _pad(pretty(tdoc).encode())
    out.append(("glb_data_uri_no_bin.glb", _glb_chunks([(0x4E4F534A, tjs)])))
    out.append(("glb_chunk_past_end.glb", _glb_raw([(0x4E4F534A, tjs)], struct.pack("<II", 64, 0x5A595857) + bytes(8))))
    out.append(("glb_chunk_unaligned.glb", _glb_chunks([(0x4E4F534A, tjs), (0x5A595857, b"abcde")])))
    out.append(("glb_json_typed_bin.glb", _glb_chunks([(0x004E4942, tjs)])))
    out.append(("glb_two_json_data_uri.glb", _glb_chunks([(0x4E4F534A, tjs), (0x4E4F534A, tjs)])))
    out.append(("glb_bin_third_data_uri.glb", _glb_chunks([(0x4E4F534A, tjs), (0x5A595857, b"abcd"),
                                                           (0x004E4942, binary)])))
    ext = copy.deepcopy(tdoc)
    ext["buffers"].append({"byteLength": 64, "uri": "sparse.bin"})
    nb = len(ext["bufferViews"])
    ext["bufferViews"] += [{"buffer": 1, "byteOffset": 0, "byteLength": 10},
                           {"buffer": 1, "byteOffset": 12, "byteLength": 20}]
    ext["accessors"].append({"componentType": 5126, "count": 4, "type": "SCALAR", "sparse": {
        "count": 5, "indices": {"bufferView": nb, "componentType": 5123}, "values": {"bufferView": nb + 1}}})
    out.append(("text_sparse_count_external.gltf", pretty(ext).encode()))
    return out


def _pad(js):
    return js + b" " * (-len(js) % 4)


def _glb_chunks(chunks):
    return _glb_raw(chunks, b"")


def _glb_raw(chunks, tail):
    """A GLB of chunks, then the raw bytes tail (a malformed chunk), the header's length the whole file's."""
    body = b"".join(struct.pack("<II", len(d), t) + d for t, d in chunks) + tail
    return struct.pack("<III", 0x46546C67, 2, 12 + len(body)) + body


# ── isolating variants: each breaks one MUST that no other fixture breaks alone ─────────────────

def _view(d, bn, raw, stride=None, target=None, buffer=0):
    """Appends raw to the GLB-stored buffer as a new view: its index."""
    bn += b"\0" * (-len(bn) % 4)
    off = len(bn)
    bn += raw
    d["buffers"][0]["byteLength"] = len(bn)
    v = {"buffer": buffer, "byteOffset": off, "byteLength": len(raw)}
    if stride is not None:
        v["byteStride"] = stride
    if target is not None:
        v["target"] = target
    d["bufferViews"].append(v)
    return len(d["bufferViews"]) - 1


def _acc(d, view, ct, typ, count, **kw):
    a = {} if view is None else {"bufferView": view}
    a.update({"componentType": ct, "count": count, "type": typ})
    a.update(kw)
    d["accessors"].append(a)
    return len(d["accessors"]) - 1


def _attr(d, name, ai, prim=0):
    d["meshes"][0]["primitives"][prim]["attributes"][name] = ai


def _pad_attr(d, bn, ct, typ, size, stride):
    """An application-specific attribute (`_PAD`, no type table) of 4 elements on its own strided view."""
    raw = bytes(3 * stride + size)
    _attr(d, "_PAD", _acc(d, _view(d, bn, raw, stride=stride), ct, typ, 4))


def _unused_sparse(d, bn, idx_raw, idx_off, val_raw, val_off, count=2, acount=4, idx_len=None):
    iv, vv = _view(d, bn, idx_raw), _view(d, bn, val_raw)
    if idx_len is not None:
        d["bufferViews"][iv]["byteLength"] = idx_len
    sp = {"count": count, "indices": {"bufferView": iv, "componentType": 5123}, "values": {"bufferView": vv}}
    if idx_off:
        sp["indices"]["byteOffset"] = idx_off
    if val_off:
        sp["values"]["byteOffset"] = val_off
    _acc(d, None, 5126, "SCALAR", acount, sparse=sp)


def _external_view(d, off):
    """An unused view of one byte at offset off in an external buffer of 2^53 + 1 bytes."""
    d["buffers"].append({"byteLength": 2 ** 53 + 1, "uri": "external.bin"})
    d["bufferViews"].append({"buffer": len(d["buffers"]) - 1, "byteOffset": off, "byteLength": 1})


def _index_view_shared(d, bn):
    """An animation input read from the index view (target removed): index data and animation data in one view."""
    del d["bufferViews"][3]["target"]
    t = struct.unpack("<f", bytes([0, 0, 2, 0]))[0]
    ai = _acc(d, 3, 5126, "SCALAR", 1, min=[t], max=[t])
    ao = _acc(d, _view(d, bn, struct.pack("<3f", 1.0, 2.0, 3.0)), 5126, "VEC3", 1)
    d["animations"] = [{"samplers": [{"input": ai, "output": ao}],
                        "channels": [{"sampler": 0, "target": {"node": 0, "path": "translation"}}]}]


def _points_strided(d, bn, stride=16):
    """A POINTS primitive of one vertex on a 12-byte view with byteStride stride (16 exceeds its byteLength)."""
    v = _view(d, bn, struct.pack("<3f", 0.5, 0.5, 0.5), stride=stride, target=34962)
    a = _acc(d, v, 5126, "VEC3", 1, min=[0.5, 0.5, 0.5], max=[0.5, 0.5, 0.5])
    d["meshes"][0]["primitives"].append({"attributes": {"POSITION": a}, "mode": 0})


def _anim_input(d, bn, ct, vals, mn, mx, sampler=0):
    fmt = "<" + CT_FMT[ct] * len(vals)
    a = _acc(d, _view(d, bn, struct.pack(fmt, *vals)), ct, "SCALAR", len(vals), min=mn, max=mx)
    d["animations"][0]["samplers"][sampler]["input"] = a


def _cubic_one_key(d, bn):
    _anim_input(d, bn, 5126, [0.0], [0.0], [0.0], sampler=5)
    d["animations"][0]["samplers"][5]["output"] = _acc(d, _view(d, bn, bytes(48)), 5126, "VEC4", 3)


def _weights_no_mesh(d, bn):
    d["animations"][0]["channels"][0]["target"]["path"] = "weights"
    d["animations"][0]["samplers"][0]["output"] = _acc(d, _view(d, bn, bytes(12)), 5126, "SCALAR", 3)


def _morph_second_prim(d, bn):
    p = copy.deepcopy(d["meshes"][0]["primitives"][0])
    p["targets"] = p["targets"] * 2
    d["meshes"][0]["primitives"].append(p)
    del d["meshes"][0]["weights"]          # no weights array, so only the morph counts disagree
    del d["nodes"][0]["weights"]


def _morph_target_count(d, bn):
    v = d["accessors"][2]["bufferView"]
    a = _acc(d, v, 5126, "VEC3", 2, min=[0.0, 0.0, 0.25], max=[0.0, 0.0, 0.5])
    d["meshes"][0]["primitives"][0]["targets"][0]["POSITION"] = a


def _morph_normal_vec4(d, bn):
    a = _acc(d, _view(d, bn, bytes(48), target=34962), 5126, "VEC4", 3)
    d["meshes"][0]["primitives"][0]["targets"][0]["NORMAL"] = a


def restart_u8():
    """256 vertices, so the u8 index 255 (the primitive restart value) is in range."""
    b = Builder()
    pos = [[float(i), float(i % 3), float(i % 5)] for i in range(256)]
    a = b.data(5126, "VEC3", pos, target=34962, bounds=True)
    i = b.data(5121, "SCALAR", [[0], [1], [254]], target=34963)
    b.add("meshes", {"primitives": [{"attributes": {"POSITION": a}, "indices": i}]})
    return b.finish()


def skin_float():
    """A skinned triangle with float WEIGHTS_0 (no exact-sum rule) and u8 JOINTS_0."""
    b = Builder()
    pos = [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]
    a_pos = b.data(5126, "VEC3", pos, target=34962, bounds=True)
    a_j = b.data(5121, "VEC4", [[0, 1, 0, 0]] * 3, target=34962, stride=4)
    a_w = b.data(5126, "VEC4", [[0.75, 0.25, 0.0, 0.0]] * 3, target=34962)
    b.add("meshes", {"primitives": [{"attributes": {"POSITION": a_pos, "JOINTS_0": a_j, "WEIGHTS_0": a_w}}]})
    b.add("nodes", {"mesh": 0, "skin": 0})
    b.add("nodes", {"children": [2]})
    b.add("nodes", {})
    b.add("skins", {"joints": [1, 2]})
    b.add("scenes", {"nodes": [0, 1]})
    return b.finish()


ISOLATED = {
    # (base, edit, valid?): every rule of validate.py's GlModel that no other fixture breaks alone
    "stride_256": (base_ok, lambda d, bn: _pad_attr(d, bn, 5121, "VEC2", 2, 256), False),
    "stride_6": (base_ok, lambda d, bn: _pad_attr(d, bn, 5121, "VEC2", 2, 6), False),
    "stride_below_element_u16": (base_ok, lambda d, bn: _pad_attr(d, bn, 5123, "VEC4", 8, 4), False),
    "alpha_cutoff_string": (base_ok, lambda d, bn: _set(["materials", 0, "alphaCutoff"], "0.5")(d), False),
    "double_sided_string": (base_ok, lambda d, bn: _set(["materials", 0, "doubleSided"], "yes")(d), False),
    "children_number": (base_ok, lambda d, bn: _set(["nodes", 1, "children"], 2)(d), False),
    "base_color_len5": (base_ok, lambda d, bn: _set(["materials", 0, "pbrMetallicRoughness", "baseColorFactor"],
                                                    [1.0, 1.0, 1.0, 1.0, 1.0])(d), False),
    "attributes_array": (base_ok, lambda d, bn: _set(["meshes", 0, "primitives", 0, "attributes"], [0])(d), False),
    "image_data_url_malformed": (base_ok, lambda d, bn: _set(["images", 0], {"uri": "data:image/png;base64AAAA"})(d),
                                 True),
    "stride_above_length": (base_ok, _points_strided, False),
    "index_view_shared": (base_ok, _index_view_shared, False),
    "image_view_accessor": (base_ok, lambda d, bn: _acc(d, 4, 5121, "SCALAR", 4), False),
    "attributes_share_view": (base_ok, lambda d, bn: _attr(d, "_POS2", _acc(d, 0, 5126, "VEC3", 4)), False),
    "normalized_float_unused": (base_ok, lambda d, bn: _acc(d, 0, 5126, "VEC3", 4, normalized=True), False),
    "uint32_attribute_own_view": (base_ok, lambda d, bn: _attr(d, "_ID", _acc(d, _view(d, bn, bytes(16)), 5125,
                                                                                "SCALAR", 4)), False),
    "uint32_unused": (base_ok, lambda d, bn: _acc(d, _view(d, bn, bytes(4)), 5125, "SCALAR", 1), False),
    "offset_misaligned_unused": (base_ok, lambda d, bn: _acc(d, 3, 5123, "SCALAR", 1, byteOffset=1), False),
    "sparse_indices_misaligned": (base_ok, lambda d, bn: _unused_sparse(d, bn, bytes([0, 1, 0, 3, 0, 0]), 1,
                                                                        struct.pack("<2f", 0.5, 1.5), 0), False),
    "sparse_values_misaligned": (base_ok, lambda d, bn: _unused_sparse(d, bn, struct.pack("<2H", 1, 3), 0,
                                                                       bytes(12), 2), False),
    "sparse_indices_past_view": (base_ok, lambda d, bn: _unused_sparse(d, bn, struct.pack("<H", 1), 0,
                                                                       struct.pack("<2f", 0.5, 1.5), 0), False),
    "sparse_values_past_view": (base_ok, lambda d, bn: _unused_sparse(d, bn, struct.pack("<2H", 1, 3), 0,
                                                                      struct.pack("<f", 0.5), 0), False),
    "sparse_index_past_count": (base_ok, lambda d, bn: _unused_sparse(d, bn, struct.pack("<2H", 1, 4), 0,
                                                                      struct.pack("<2f", 0.5, 1.5), 0), False),
    "bounds_nan": (base_ok, lambda d, bn: _acc(d, _view(d, bn, struct.pack("<2f", 1.0, float("nan"))), 5126, "SCALAR",
                                               2, min=[1.0], max=[1.0]), False),
    "tangent": (base_ok, lambda d, bn: _attr(d, "TANGENT", _acc(d, _view(d, bn, struct.pack(
        "<16f", *([1.0, 0.0, 0.0, 1.0] * 2 + [1.0, 0.0, 0.0, -1.0] * 2)), target=34962), 5126, "VEC4", 4)), True),
    "tangent_w": (base_ok, lambda d, bn: _attr(d, "TANGENT", _acc(d, _view(d, bn, struct.pack(
        "<16f", *([1.0, 0.0, 0.0, 1.0] * 3 + [1.0, 0.0, 0.0, 0.5])), target=34962), 5126, "VEC4", 4)), False),
    "attribute_counts_indexed": (base_ok, lambda d, bn: _set(["accessors", 2, "count"], 3)(d) or
                                 _set(["accessors", 3, "count"], 3)(d), False),
    "camera_ortho_zfar": (base_ok, lambda d, bn: _set(["cameras", 1, "orthographic", "zfar"], 1.0)(d) or
                          _set(["cameras", 1, "orthographic", "znear"], 2.0)(d), False),
    "index_restart_u8": (restart_u8, lambda d, bn: _patch_u8_at(d, bn, 1, 2, 255), False),
    "skin_float": (skin_float, lambda d, bn: None, True),
    "weight_negative": (skin_float, lambda d, bn: _patch_f32_comp(d, bn, 2, 1, 0, 1.25) or
                        _patch_f32_comp(d, bn, 2, 1, 1, -0.25), False),
    "joints_unpaired": (mesh_morph_skin, lambda d, bn: _set(["nodes", 1, "skin"], _DEL)(d) or
                        _set(["meshes", 1, "primitives", 0, "attributes", "WEIGHTS_0"], _DEL)(d), False),
    "joint_repeated": (mesh_morph_skin, lambda d, bn: _patch_u8_at(d, bn, 3, 0, 0, comp=1), False),
    "morph_counts_primitives": (mesh_morph_skin, _morph_second_prim, False),
    "morph_target_count": (mesh_morph_skin, _morph_target_count, False),
    "morph_joints": (mesh_morph_skin, lambda d, bn: _set(["meshes", 1, "primitives", 0, "targets"],
                                                         [{"JOINTS_0": 3}])(d), False),
    "morph_normal_vec4": (mesh_morph_skin, _morph_normal_vec4, False),
    "skin_scene": (mesh_morph_skin, lambda d, bn: _set(["scenes"], [{"nodes": [0, 1]}, {"nodes": [2]}])(d), False),
    "ibm_infinite": (anim, lambda d, bn: _patch_f32_comp(d, bn, 11, 0, 0, float("inf")), False),
    "stride_ibm": (anim, lambda d, bn: _set(["bufferViews", d["accessors"][11]["bufferView"], "byteStride"], 64)(d),
                   False),
    "weights_no_mesh": (anim, _weights_no_mesh, False),
    "input_uint8": (anim, lambda d, bn: _anim_input(d, bn, 5121, [0, 1, 2], [0], [2]), False),
    "time_infinite": (anim, lambda d, bn: _anim_input(d, bn, 5126, [0.0, 0.5, float("inf")], [0.0], [Raw("1e39")]),
                      False),
    "cubic_one_key": (anim, _cubic_one_key, False),
    # each of the port's checks broken alone (its mutation sweep)
    "sparse_count_zero": (base_ok, lambda d, bn: _unused_sparse(d, bn, struct.pack("<2H", 1, 3), 0,
                                                                struct.pack("<2f", 0.5, 1.5), 0, count=0), False),
    "view_length_zero": (base_ok, lambda d, bn: d["bufferViews"].append({"buffer": 0, "byteLength": 0}), False),
    "stride_252": (base_ok, lambda d, bn: _pad_attr(d, bn, 5121, "VEC2", 2, 252), True),
    "stride_equals_length": (base_ok, lambda d, bn: _points_strided(d, bn, 12), True),
    "sparse_full_exact": (base_ok, lambda d, bn: _unused_sparse(d, bn, struct.pack("<2H", 0, 1), 0,
                                                                struct.pack("<2f", 0.5, 1.5), 0, count=2, acount=2),
                          True),
    "sparse_indices_overread": (base_ok, lambda d, bn: _unused_sparse(d, bn, struct.pack("<2H", 0, 1), 0,
                                                                      struct.pack("<2f", 0.5, 1.5), 0, idx_len=2),
                                False),
    "sparse_indices_equal": (base_ok, lambda d, bn: _unused_sparse(d, bn, struct.pack("<2H", 1, 1), 0,
                                                                   struct.pack("<2f", 0.5, 1.5), 0), False),
    "unused_accessor_past_view": (base_ok, lambda d, bn: _acc(d, 2, 5126, "VEC2", 5), False),
    # 2.0.1 audit H1: offsets near 2^63, whose sums wrap in i64, and an offset written as a decimal past 2^53, whose
    # binary64 is one less
    "sparse_indices_offset_wraps": (base_ok, lambda d, bn: _unused_sparse(d, bn, struct.pack("<2H", 1, 3),
                                                                          2 ** 63 - 2, struct.pack("<2f", 0.5, 1.5),
                                                                          0), False),
    "sparse_values_offset_wraps": (base_ok, lambda d, bn: _unused_sparse(d, bn, struct.pack("<2H", 1, 3), 0,
                                                                         struct.pack("<2f", 0.5, 1.5), 2 ** 63 - 4),
                                   False),
    "view_offset_decimal_past": (base_ok, lambda d, bn: _external_view(d, Raw("9007199254740993.0")), False),
    "view_offset_decimal_fits": (base_ok, lambda d, bn: _external_view(d, Raw("9007199254740992.0")), True),
    # numbers JSON allows that an i64 or a binary64 can't hold, the integer -0 (-0.0 to a binary64), and decimals after
    # them that only their text decides
    "numbers_past_i64_and_f64": (anim, lambda d, bn: _past_ranges(d), True),
    "view_offset_past_i64": (base_ok, lambda d, bn: _external_view(d, 2 ** 64 - 1), False),
    "view_offset_past_u64": (base_ok, lambda d, bn: _external_view(d, 2 ** 64), False),
    "zfar_past_u64_below": (base_ok, lambda d, bn: (_set(["cameras", 1, "orthographic", "zfar"], 2 ** 64)(d),
                                                    _set(["cameras", 1, "orthographic", "znear"], 2 ** 64 + 1)(d)), False),
    "zfar_past_u64_above": (base_ok, lambda d, bn: (_set(["cameras", 1, "orthographic", "zfar"], 2 ** 64 + 1)(d),
                                                    _set(["cameras", 1, "orthographic", "znear"], 2 ** 64)(d)), True),
    "duplicate_later_invalid": (base_ok, lambda d, bn: _duplicate_count(d, 4, 99), False),
    "duplicate_later_valid": (base_ok, lambda d, bn: _duplicate_count(d, 99, 4), True),
    "children_oob": (base_ok, lambda d, bn: _set(["nodes", 1, "children"], [3])(d), False),
    "node_skin_no_mesh": (mesh_morph_skin, lambda d, bn: _set(["nodes", 1, "mesh"], _DEL)(d), False),
    "normal_infinite": (base_ok, lambda d, bn: _patch_f32(d, bn, 1, 0, float("inf")), False),
    "morph_infinite": (mesh_morph_skin, lambda d, bn: _morph_normal_inf(d, bn), False),
}


def _past_ranges(d):
    d["asset"]["extras"] = [Raw("-0"), Raw("1e400"), Raw("-1e400"), 2 ** 63, 2 ** 64 - 1, -2 ** 63 - 1, 10 ** 40]
    d["nodes"][1]["translation"] = [Raw("-0"), 2 ** 63, 2 ** 64]
    d["nodes"][2]["scale"] = [2 ** 64 - 1, Raw("1e400"), Raw("-1e400")]
    d["scene"] = Raw("0.00e1")


def _duplicate_count(d, first, later):
    a = d["accessors"][2]
    rest = [(k, v) for k, v in a.items() if k != "count"]
    d["accessors"][2] = Pairs([("count", first)] + rest + [("count", later)])


def _morph_normal_inf(d, bn):
    a = _acc(d, _view(d, bn, struct.pack("<9f", 0.0, 0.0, float("inf"), 0, 0, 0, 0, 0, 0), target=34962), 5126,
             "VEC3", 3)
    d["meshes"][0]["primitives"][0]["targets"][0]["NORMAL"] = a


def _text_external(doc, binary, views):
    """doc as a .gltf: its buffer a data URL, but the given views read from an external file (buffer 1)."""
    import base64
    t = copy.deepcopy(doc)
    t["buffers"] = [{"byteLength": len(binary), "uri": "data:application/octet-stream;base64," +
                     base64.b64encode(binary).decode()}, {"byteLength": len(binary), "uri": "external.bin"}]
    for v in views:
        t["bufferViews"][v]["buffer"] = 1
    return pretty(t).encode()


def external_variants():
    """A loader refuses data it needs from an external file: indices, NORMAL, TEXCOORD_0, bind matrices, an
    animation's input and output."""
    out = []
    d, bn = base_ok()
    for name, v in (("indices", 3), ("normal", 1), ("texcoord", 2)):
        out.append((f"spec_text_external_{name}.gltf", _text_external(d, bn, [v])))
    d, bn = anim()
    for name, ai in (("bind_matrices", 11), ("input", 0), ("output", 3)):
        out.append((f"spec_text_external_{name}.gltf", _text_external(d, bn, [d["accessors"][ai]["bufferView"]])))
    return out


def _patch_u8_at(d, bn, ai, el, value, comp=0):
    off = _acc_byte(d, ai, el, comp)
    bn[off] = value


# ── the fixture list ──────────────────────────────────────────────────────────────────────

def _variant(base, edits, name):
    doc, binary = base()
    doc = copy.deepcopy(doc)
    bn = bytearray(binary)
    for e in edits:
        e(doc, bn)
    return name, glb(doc, bytes(bn))


def fixtures():
    out = []
    doc, binary = base_ok()
    out.append(("spec_ok.glb", glb(doc, binary)))
    for k, edits in OK_VALID.items():
        out.append(_variant(base_ok, [lambda d, bn, e=e: e(d) for e in edits], f"spec_ok_{k}.glb"))
    for k, edits in OK_INVALID.items():
        out.append(_variant(base_ok, [lambda d, bn, e=e: e(d) for e in edits], f"spec_bad_{k}.glb"))
    # a duplicate key's later value wins (JSON Encoding rule 4): the earlier ones here would be invalid
    dup = Pairs([("asset", {"version": "1.0"})] + [(k, v) for k, v in doc.items() if k != "accessors"] +
                [("accessors", [Pairs([("count", 99)] + list(doc["accessors"][0].items()))] + doc["accessors"][1:])])
    out.append(("spec_ok_duplicate_keys.glb", glb(dup, binary)))
    for name, data in containers(doc, binary):
        out.append((f"spec_{name}", data))
    for fn, name in ((mesh_flat, "mesh_flat"), (mesh_unorm, "mesh_unorm"), (mesh_layout, "mesh_layout"),
                     (mesh_morph_skin, "mesh_morph_skin"), (anim, "anim"), (matrix_joints, "matrix_joints"), (matrix_exact, "matrix_exact"),
                     (float_stress, "float_stress"), (joint_intermediate, "joint_intermediate"),
                     (mesh_flat_exact, "mesh_flat_exact"), (mesh_colors, "mesh_colors"), (anim_weights, "anim_weights"),
                     (tight_attributes, "tight_attributes"), (model_places, "model_places"),
                     (model_materials, "model_materials"), (model_bones, "model_bones"), (model_deep, "model_deep"), (model_figure, "model_figure"),
                     (model_mirrored, "model_mirrored"), (model_wide, "model_wide"), (model_names, "model_names"),
                     (model_deep_matrix, "model_deep_matrix"), (model_too_deep, "model_too_deep")):
        d, bn = fn()
        out.append((f"spec_{name}.glb", glb(d, bn)))
    for k, (base, edit) in MESH_INVALID.items():
        out.append(_variant(base, [edit], f"spec_bad_{k}.glb"))
    for k, (base, edit) in ANIM_INVALID.items():
        out.append(_variant(base, [edit], f"spec_bad_{k}.glb"))
    for k, (base, edit, valid) in ISOLATED.items():
        out.append(_variant(base, [edit], f"spec_{'ok' if valid else 'bad'}_{k}.glb"))
    out += external_variants()
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    bad = 0
    files = fixtures()
    names = [n for n, _ in files]
    assert len(names) == len(set(names)), "duplicate fixture names"
    for name, data in files:
        path = os.path.join(OUT, name)
        if CHECK:
            try:
                with open(path, "rb") as f:
                    if f.read() != data:
                        bad += 1
                        print(f"{name}: differs from gen_gltf.py's (run without --check)")
            except FileNotFoundError:
                bad += 1
                print(f"{name}: missing (run without --check)")
        else:
            with open(path, "wb") as f:
                f.write(data)
    have = {n for n in os.listdir(OUT) if n.startswith("spec_")}
    stale = sorted(have - set(names))
    for n in stale:
        if CHECK:
            bad += 1
            print(f"{n}: not written by gen_gltf.py")
        else:
            os.remove(os.path.join(OUT, n))
    print(f"gen_gltf: {len(files)} fixtures {'checked' if CHECK else 'written'}" + (f", {bad} differ" if bad else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
