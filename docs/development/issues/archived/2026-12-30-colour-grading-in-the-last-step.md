# Colour grading in the last step

**Status:** ✅ **RESOLVED** in 2.2.0 (2026-12-30). See Resolution at the end.
**Placement:** unpinned.
**Discovered:** 2026-12-30, colour grading in kiran (phase 8.2).
**Severity:** Medium: a gap, and no mistake.
**Affects:** soorat 2.1.1 (tag `2.1.1`), `SrPostProcessPipeline`.
**Needed by:** kiran 2.0.0 (`src/soorat.cyr`, `UPSTREAM(L56)`).

## Summary

The last step of a frame, from light to colours, knows an exposure and which curve to take. A game that wants an evening, a memory or a fever dream needs more: brightness, contrast, saturation, vibrance, hue and dark corners. kiran 1.1.0 has all seven as settings, and levels can say them since phase 8.2.

## What kiran does meanwhile

It shows the exposure, and tells once in the log that the others aren't shown. For pictures in memory it does all of them by ranga. On the screen that would take some 500 ms for each frame of 1280 × 720.

## What would do

Six more numbers in `SrPostProcessUniforms`, behind the present four, and a few lines in the shader after the curve, on the encoded colours, so that a picture on the screen looks as one that ranga has changed. With `c` from 0 to 1, and its grey `y` by BT.601 (0.299, 0.587, 0.114), one after the other:

1. brightness `b`: `c + b`;
2. contrast `k`: `(c - 128/255) * k + 128/255`;
3. saturation `s`: `y + s * (c - y)`;
4. vibrance `v`: the same with `1 + v * (1 - (max - min) / max)` in the place of `s`, where `max` and `min` are the largest and the smallest of the three;
5. hue: turned in HSL by so many degrees;
6. vignette `g`: `c * (1 - g * d²)`, where `d` is how far a pixel's middle is from that of the picture, as a part of half the diagonal.

Each is cut off to 0 to 1 before the next. What is neutral is 0 for all but contrast and saturation, which are 1. So that callers of today see no difference, a function of its own should set them, and `SrPostProcessUniforms_new` should begin with what is neutral.

## Resolution

**2.2.0.** The six steps are in the shader after the curve, in this order and by these formulas, on the encoded colours. A
caller sets them with

```text
var g: SrColorGrading;
SrColorGrading_default(&g);                 # what changes nothing
g.saturation = 0.4;
g.vignette = 0.5;
SrPostProcessPipeline_update_grading(post, ctx, &g);
```

Until it is called, and with the default, every byte of a picture is what it was before.

**Two things are other than asked:**

- The numbers are a record of their own (`SrColorGrading`, 32 bytes) in a uniform buffer of their own, and not six more
  behind the present four. `SrPostProcessPipeline_update_uniforms` takes 16 bytes from its caller; with a longer record it
  would read past the end of the one that every caller has today.
- *On the encoded colours* depends on the target. An sRGB format gets linear light and encodes it as it stores, so for the
  two sRGB formats the shader encodes, grades and decodes again. For any other format what the curve gives is what a screen
  shows, and that is graded.

A hue may be any number of degrees, also below 0 or many turns, and a number that isn't finite counts as neutral.
kiran's `exposure` stays where it was, in `SrPostProcessUniforms_new`.

Tests: `tests/gpu_post.cyr` compares each of the six, cut-offs, five of them at once (also into sRGB targets) and the
vignette on a picture that isn't square with the values `scripts/oracle/gen_post.py` derives from these formulas; and a
neutral grading byte for byte with none.
