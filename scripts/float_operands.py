#!/usr/bin/env python3
"""Finds the sums and products that Cyrius takes for whole numbers (2.3.0).

    python3 -I -B scripts/float_operands.py .        # exit 1 when there is one

An operator takes its type from its left operand. A function that is declared `: i64` (or not at all) and returns the
bits of an f64, as `_sr_abs64` does, therefore makes `var x: f64 = _sr_abs64(a) * b;` a product of two bit patterns: it
compiles, and x is garbage. Two of these were in the library until 2.3.0 (src/model_pipeline.cyr said of turned and
mirrored models that they weren't, src/animation.cyr's fast path had no bound), and one made a new test pass whatever it
measured. The remedy is a variable: `var aa: f64 = _sr_abs64(a);`, then `aa * b`.

What is looked at: every value that becomes an f64 (`values`). A call of such a function that is the left operand of + - *
or / in it is an error, unless it stands inside the brackets of a call that takes an address, an index or a count, where
whole numbers are meant. Stdlib only.
"""
import glob
import os
import re
import sys

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
FILES = [f for pat in ("src/*.cyr", "tests/*.cyr", "tests/*.tcyr", "tests/*.bcyr", "tests/*.fcyr", "examples/*.cyr")
         for f in sorted(glob.glob(os.path.join(ROOT, pat)))]
LIBS = [os.path.join(ROOT, "lib", f) for f in ("ganita.cyr", "math.cyr", "vec.cyr")]
FN = re.compile(r"^\s*(?:public\s+)?fn\s+(\w+)\s*\(((?:[^()]|\([^()]*\))*)\)\s*(?::\s*([^{]+?))?\s*\{", re.M)
WHOLE = re.compile(r"^(load\d+|store\d+|vec_get|vec_len|f64_from|f32_from_i64|f64_from_i64|\w*_at)$")


def read(path):
    with open(path, encoding="utf-8") as f:
        return "\n".join(line.split("#")[0] if '"' not in line else line for line in f.read().split("\n"))


def closing(s, i):
    """The index of the bracket that closes the one at i, or −1."""
    d = 0
    for k in range(i, len(s)):
        d += (s[k] == "(") - (s[k] == ")")
        if d == 0:
            return k
    return -1


def values(text):
    """(offset, expression) of all that becomes an f64: the values of `var x: f64 = …;`, of assignments to such a variable
    or parameter in the same function, and what a function declared `: f64` returns."""
    heads = list(FN.finditer(text))
    for k, m in enumerate(heads):
        body = text[m.end():heads[k + 1].start() if k + 1 < len(heads) else len(text)]
        floats = set(re.findall(r"\b(\w+)\s*:\s*f64\b", m.group(2) + body))
        for a in re.finditer(r"(?:^|[;{}\n])\s*(?:var\s+)?(\w+)\s*(?::\s*f64\s*)?=([^=;][^;]*);", body):
            if a.group(1) in floats:
                yield m.end() + a.start(1), a.group(2)
        if (m.group(3) or "").strip() == "f64":
            for a in re.finditer(r"\breturn\b([^;]*);", body):
                yield m.end() + a.start(), a.group(1)


def problems(text, types):
    out = []
    for at, v in values(text):
        whole = []                                            # the spans in which whole numbers are meant
        for c in re.finditer(r"\b(\w+)\(", v):
            end = closing(v, c.end() - 1)
            if end > 0 and WHOLE.match(c.group(1)):
                whole.append((c.end(), end))
        for c in re.finditer(r"\b(\w+)\(", v):
            f, end = c.group(1), closing(v, c.end() - 1)
            if end < 0 or types.get(f, "f64") not in ("i64", "none") or any(a <= c.start() < b for a, b in whole):
                continue
            if v[end + 1:].lstrip()[:1] in tuple("+-*/"):
                out.append((text.count("\n", 0, at) + 1, f, " ".join(v.split())))
    return out


def main():
    types = {}
    for p in FILES + LIBS:
        if os.path.exists(p):
            for m in FN.finditer(read(p)):
                types.setdefault(m.group(1), (m.group(3) or "none").strip())
    # It must find what it is for.
    probe = ("fn f(c: f64): f64 {\n var x: f64 = _sr_abs64(a) * (_sr_abs64(b) + c);\n var y: f64 = "
             "f32_to(load32(p + load64(q) * 40));\n var z: f64 = c * _sr_abs64(a);\n z = z + _sr_abs64(a) * c;\n"
             " var k = load64(q) * 2;\n k = load64(q) * 2;\n return _sr_abs64(z) / c;\n}\n")
    assert [p[0] for p in problems(probe, {"_sr_abs64": "i64"})] == [2, 2, 5, 8], problems(probe, {"_sr_abs64": "i64"})
    bad = 0
    for p in FILES:
        for line, f, stmt in problems(read(p), types):
            print(f"{os.path.relpath(p, ROOT)}:{line}: {f} returns {types[f]}, so this is whole-number arithmetic: {stmt}")
            bad += 1
    print(f"float_operands: {'ok' if not bad else str(bad) + ' problem(s)'} ({len(FILES)} files)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
