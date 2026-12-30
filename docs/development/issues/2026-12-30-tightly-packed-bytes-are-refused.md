# A file whose bytes are tightly packed is refused

**Status:** open.
**Placement:** unpinned.
**Discovered:** 2026-12-30, models in kiran (phase 8.1).
**Severity:** High: many files with a skeleton can't be read, though they are valid.
**Affects:** soorat 2.1.1 (tag `2.1.1`), `src/gltf_check.cyr:1666`.
**Needed by:** kiran 2.0.0. It has a stand-in (`src/models.cyr`, `UPSTREAM(L53)`).

## Summary

`JOINTS_0` as `VEC4` of unsigned bytes in a buffer view without `byteStride` gives `a vertex attribute accessor is not 4-byte aligned`. So do `WEIGHTS_0` and `COLOR_0` with bytes or shorts, and `TEXCOORD_0` with two shorts.

Without a `byteStride` the values of a view are tightly packed (glTF 2.0, §3.6.2.4), so four bytes are 4 apart and two shorts as well, which is what the rule for vertex attributes asks for: offset and stride are multiples of 4. The check refuses every component below 4 bytes when there is no stride:

```
if ((u & _SR_GU_ATTR) != 0 && (off % 4 != 0 || (cs % 4 != 0 && st0 == 0))) {
```

Exporters write such files: a view for each attribute, and no stride.

Khronos's validator (2.0.0-dev.3.10) finds no error and no warning in a file that soorat refuses.

## To see it

A triangle with `POSITION` (view 0, 36 bytes), `JOINTS_0` (`componentType` 5121, `VEC4`, view 1, 12 bytes at 36, no `byteStride`) and `WEIGHTS_0`. With `"byteStride":4` in the second view the same file is read. kiran has it as `BONES` in `tests/models/glb.cyr`.

## What kiran does meanwhile

When soorat refuses a file with this text, kiran writes the missing `byteStride` into the JSON and asks once more.

## What would do

`off % 4 != 0 || st % 4 != 0`: `st` is there already, and is the size of the element when the view names no stride. Three bytes without a stride are refused then as well, rightly.
