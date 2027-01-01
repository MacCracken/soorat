#!/usr/bin/env python3
"""soorat golden corpus: the correctness reference (ADR 0003).

    python3 -I -B scripts/oracle/validate.py .           # check every row; exit 1 on any difference
    python3 -I -B scripts/oracle/validate.py . --write   # rewrite every module's outputs from the reference

**The oracle is correctness** (ADR 0003): an expected output is its definition's exact value, rounded once to the
output type, never Rust's output. Each module's `*_reference` computes its outputs from exact rationals, or from
decimal at a precision raised until the rounding is decided, and rounds by integer arithmetic. A non-numeric output
follows its specification through an independent model (glTF 2.0: `GlModel`; RFC 8259 and serde's derive: `json`;
the render graph's documented contract). `--write` writes the outputs into the rows (`rederive_module`); the check
fails on any difference. Every row is class A, compared bit for bit by tests/parity*.tcyr.

A row's inputs are the corpus's own: those the deleted Rust generator wrote (ADR 0003 keeps them, as inputs are
valid), and the rows emitted here for edges and near-ties (note prefix `EMITTED`). `constants.tsv` is each
declaration in rust-old/src evaluated exactly (`constants_table`). tests/golden/layout.tsv has its own model,
scripts/oracle/gen_layout.py. Stdlib only.
"""
import base64
import contextlib
import io
import json as _json
import decimal
import itertools
import math
import multiprocessing
import os
import re
import random
import struct
import sys

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else ".")
WRITE = "--write" in sys.argv
GOLDEN = os.path.join(ROOT, "tests", "golden")


# ── f32 helpers ──────────────────────────────────────────────────────────────────────

def r32(x):
    """Round an f64 to the nearest f32 (ties to even), as Python's C cast does; overflow gives ±inf."""
    if math.isnan(x):
        return x
    try:
        return struct.unpack("<f", struct.pack("<f", x))[0]
    except OverflowError:
        return math.copysign(math.inf, x)


def bits(x):
    return struct.unpack("<I", struct.pack("<f", x))[0] if not math.isnan(x) else 0x7FC00000


def from_bits(b):
    return struct.unpack("<f", struct.pack("<I", b))[0]


F32_1E_10 = from_bits(0x2EDBE6FF)   # Rust's 1e-10f32
F32_EPS = from_bits(0x34000000)     # f32::EPSILON
F32_0_99 = from_bits(0x3F7D70A4)    # 0.99f32


def fmax(a, b):
    """Rust's f32::max / IEEE maxNum: a NaN operand is ignored."""
    if math.isnan(a):
        return b
    if math.isnan(b):
        return a
    return a if a >= b else b


# ── the formulas, parameterized by the rounding applied after each operation ─────────
# `q` is r32 for Rust's f32 path and the identity for the f64 path; `out` rounds results to f32.

def mul_mat4(a, b, q):
    r = [0.0] * 16
    for col in range(4):
        for row in range(4):
            s = 0.0
            for k in range(4):
                s = q(s + q(a[k * 4 + row] * b[col * 4 + k]))
            r[col * 4 + row] = s
    return r


def normalize3(v, q):
    x, y, z = v
    ln = q(math.sqrt(q(q(q(x * x) + q(y * y)) + q(z * z)))) if not math.isnan(q(q(q(x * x) + q(y * y)) + q(z * z))) else math.nan
    if ln < F32_1E_10:
        return [0.0, 0.0, 1.0]
    return [q(x / ln), q(y / ln), q(z / ln)]


def cross(a, b, q):
    return [q(q(a[1] * b[2]) - q(a[2] * b[1])), q(q(a[2] * b[0]) - q(a[0] * b[2])), q(q(a[0] * b[1]) - q(a[1] * b[0]))]


def perspective_90(near, far, q):
    if abs(q(near - far)) < F32_1E_10:
        return [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0]
    nf = q(1.0 / q(near - far))
    return [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, q(far * nf), -1.0, 0, 0, q(q(near * far) * nf), 0]


def dot3(a, b, q):
    return q(q(q(a[0] * b[0]) + q(a[1] * b[1])) + q(a[2] * b[2]))


def look_at(pos, d, up, q):
    f = normalize3(d, q)
    s = normalize3(cross(f, up, q), q)
    u = cross(s, f, q)
    return [s[0], u[0], -f[0], 0.0, s[1], u[1], -f[1], 0.0, s[2], u[2], -f[2], 0.0,
            -dot3(s, pos, q), -dot3(u, pos, q), dot3(f, pos, q), 1.0]


def compose_trs(t, r, s, q):
    x, y, z, w = r
    r00 = q(1.0 - q(2.0 * q(q(y * y) + q(z * z))))
    r01 = q(2.0 * q(q(x * y) + q(w * z)))
    r02 = q(2.0 * q(q(x * z) - q(w * y)))
    r10 = q(2.0 * q(q(x * y) - q(w * z)))
    r11 = q(1.0 - q(2.0 * q(q(x * x) + q(z * z))))
    r12 = q(2.0 * q(q(y * z) + q(w * x)))
    r20 = q(2.0 * q(q(x * z) + q(w * y)))
    r21 = q(2.0 * q(q(y * z) - q(w * x)))
    r22 = q(1.0 - q(2.0 * q(q(x * x) + q(y * y))))
    return [q(s[0] * r00), q(s[0] * r01), q(s[0] * r02), 0.0,
            q(s[1] * r10), q(s[1] * r11), q(s[1] * r12), 0.0,
            q(s[2] * r20), q(s[2] * r21), q(s[2] * r22), 0.0,
            t[0], t[1], t[2], 1.0]


def normal_to_basis(n, q):
    rf = [0.0, 1.0, 0.0] if abs(n[1]) < F32_0_99 else [1.0, 0.0, 0.0]
    rx = q(q(n[1] * rf[2]) - q(n[2] * rf[1]))
    ry = q(q(n[2] * rf[0]) - q(n[0] * rf[2]))
    rz = q(q(n[0] * rf[1]) - q(n[1] * rf[0]))
    ss = q(q(q(rx * rx) + q(ry * ry)) + q(rz * rz))
    rlen = fmax(q(math.sqrt(ss)) if not math.isnan(ss) else math.nan, F32_EPS)
    right = [q(rx / rlen), q(ry / rlen), q(rz / rlen)]
    ux = q(q(right[1] * n[2]) - q(right[2] * n[1]))
    uy = q(q(right[2] * n[0]) - q(right[0] * n[2]))
    uz = q(q(right[0] * n[1]) - q(right[1] * n[0]))
    us = q(q(q(ux * ux) + q(uy * uy)) + q(uz * uz))
    ulen = fmax(q(math.sqrt(us)) if not math.isnan(us) else math.nan, F32_EPS)
    return right + [q(ux / ulen), q(uy / ulen), q(uz / ulen)]


def ident(x):
    return x


def evaluate(fn, ins, q):
    """`ins` is the flat list of f32 inputs (sequence markers dropped)."""
    if fn == "mul_mat4":
        return mul_mat4(ins[0:16], ins[16:32], q)
    if fn == "normalize3":
        return normalize3(ins[0:3], q)
    if fn == "cross":
        return cross(ins[0:3], ins[3:6], q)
    if fn == "perspective_90":
        return perspective_90(ins[0], ins[1], q)
    if fn == "look_at":
        return look_at(ins[0:3], ins[3:6], ins[6:9], q)
    if fn == "compose_trs":
        return compose_trs(ins[0:3], ins[3:7], ins[7:10], q)
    if fn == "normal_to_basis":
        return normal_to_basis(ins[0:3], q)
    if fn == "flatten_mat4":
        return list(ins[0:16])
    raise KeyError(fn)


# ── math: the correctness reference (ADR 0003) ───────────────────────────────────────
# The expected outputs of the `math` rows. No floating-point operation is used: every input f32 is an exact rational,
# every + - x / is exact (`Fraction`), and each output is rounded once to f32, correctly (ties to even), by integer
# arithmetic. Every output of these functions is either a rational z or z / sqrt(W) for rationals z and W > 0, so
# rounding never needs an approximation of a root:
# - normalize3(v) = v / sqrt(A), A = |v|^2.
# - look_at: f = d / sqrt(A); c = f x up = (d x up) / sqrt(A), so s = c / |c| = e / sqrt(B), e = d x up, B = |e|^2;
#   u = s x f = (e x d) / sqrt(A·B); the translations are (e·pos) / sqrt(B), ((e x d)·pos) / sqrt(A·B), (d·pos) / sqrt(A).
# - normal_to_basis: right = r / sqrt(R), r = n x ref; up = (r x n) / sqrt(|r x n|^2) (or the EPS-clamped forms).
# A positive scale never changes a sign, so the sign of an exact zero follows IEEE 754's rules applied to the scaled
# components (x + (-x) = +0, (-0) + (-0) = -0, a product's sign is the xor). The guards compare exact values with the
# function's own constants (1e-10f32, f32::EPSILON, 0.99f32): the constants are the definition, not a computation.
# A row with a non-finite input follows IEEE 754's special-value rules, which the f64 evaluation gives exactly: NaN
# propagates, and the only other outputs such a row has are zeros and infinities (0 / EPS where `max` drops a NaN
# length), each exact.

from fractions import Fraction as _Q

_Q_1E_10 = _Q(F32_1E_10)
_Q_EPS = _Q(F32_EPS)
_Q_0_99 = _Q(F32_0_99)


def _z(x):
    """An f32 (as a float) as an exact value with its IEEE sign: (Fraction, sign bit)."""
    return (_Q(x), 1 if math.copysign(1.0, x) < 0 else 0)


_Z0 = (_Q(0), 0)
_Z1 = (_Q(1), 0)


def _zadd(a, b):
    v = a[0] + b[0]
    if v != 0:
        return (v, 1 if v < 0 else 0)
    return (v, 1 if a[0] == 0 and b[0] == 0 and a[1] and b[1] else 0)


def _zneg(a):
    return (-a[0], 1 - a[1])


def _zsub(a, b):
    return _zadd(a, _zneg(b))


def _zmul(a, b):
    return (a[0] * b[0], a[1] ^ b[1])


def _zdiv(a, b):
    return (a[0] / b[0], a[1] ^ b[1])


def _zcross(a, b):
    return [_zsub(_zmul(a[1], b[2]), _zmul(a[2], b[1])),
            _zsub(_zmul(a[2], b[0]), _zmul(a[0], b[2])),
            _zsub(_zmul(a[0], b[1]), _zmul(a[1], b[0]))]


def _zdot(a, b):
    return _zadd(_zadd(_zmul(a[0], b[0]), _zmul(a[1], b[1])), _zmul(a[2], b[2]))


def _qsq(v):
    """|v|^2 = (x^2 + y^2) + z^2, exact."""
    return v[0][0] * v[0][0] + v[1][0] * v[1][0] + v[2][0] * v[2][0]


def round_sqrt_f32(t, neg):
    """(-1)^neg · sqrt(t), t >= 0 a Fraction, rounded once to the nearest f32 (ties to even): exact integer
    arithmetic, subnormals and overflow to infinity included."""
    if t == 0:
        return -0.0 if neg else 0.0
    n, d = t.numerator, t.denominator
    et = n.bit_length() - d.bit_length()        # floor(log2 t) is et or et - 1
    if (n if et >= 0 else n << -et) < (d << et if et >= 0 else d):
        et -= 1
    qe = max(et >> 1, -126) - 23                 # the quantum of the result's binade: 2^qe
    s = t / (_Q(4) ** qe)                         # t / 4^qe
    k = math.isqrt(s.numerator // s.denominator)  # floor(sqrt(t) / 2^qe)
    lhs, rhs = 4 * s, (2 * k + 1) ** 2            # sqrt(t)/2^qe against k + 1/2
    if lhs > rhs or (lhs == rhs and k & 1):
        k += 1
    mag = _Q(k) * (_Q(2) ** qe)
    if mag >= 2 ** 128:
        return -math.inf if neg else math.inf
    x = float(mag)
    assert _Q(x) == mag and r32(x) == x, (t, x)
    return -x if neg else x


def _out(z, w=None):
    """An exact output z (rational) or z / sqrt(w) (w > 0), correctly rounded to f32."""
    if z[0] == 0:
        return -0.0 if z[1] else 0.0
    t = z[0] * z[0] if w is None else z[0] * z[0] / w
    return round_sqrt_f32(t, z[1])


def _ref_normalize3(v):
    a = _qsq(v)
    if a < _Q_1E_10 * _Q_1E_10:                  # sqrt(a) < 1e-10f32: the Z-up fallback
        return [0.0, 0.0, 1.0]
    return [_out(c, a) for c in v]


def _ref_look_at(pos, d, up):
    a = _qsq(d)
    if a < _Q_1E_10 * _Q_1E_10:
        fz, wf = [_Z0, _Z0, _Z1], _Q(1)
    else:
        fz, wf = d, a
    cz = _zcross(fz, up)                          # c = cz / sqrt(wf)
    b = _qsq(cz)
    if b < _Q_1E_10 * _Q_1E_10 * wf:             # |c| < 1e-10f32
        sz, ws = [_Z0, _Z0, _Z1], _Q(1)
    else:
        sz, ws = cz, b                            # s = c / |c| = cz / sqrt(b)
    uz, wu = _zcross(sz, fz), ws * wf             # u = s x f
    o = [None] * 16
    for i in range(3):
        o[4 * i] = _out(sz[i], ws)
        o[4 * i + 1] = _out(uz[i], wu)
        o[4 * i + 2] = _out(_zneg(fz[i]), wf)
        o[4 * i + 3] = 0.0
    o[12] = _out(_zneg(_zdot(sz, pos)), ws)
    o[13] = _out(_zneg(_zdot(uz, pos)), wu)
    o[14] = _out(_zdot(fz, pos), wf)
    o[15] = 1.0
    return o


def _ref_mul_mat4(a, b):
    r = [0.0] * 16
    for col in range(4):
        for row in range(4):
            s = _Z0                               # Rust's `let mut sum = 0.0`
            for k in range(4):
                s = _zadd(s, _zmul(a[k * 4 + row], b[col * 4 + k]))
            r[col * 4 + row] = _out(s)
    return r


def _ref_perspective_90(near, far):
    diff = _zsub(near, far)
    if abs(diff[0]) < _Q_1E_10:
        return [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0]
    nf = _zdiv(_Z1, diff)
    return [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, _out(_zmul(far, nf)), -1.0,
            0.0, 0.0, _out(_zmul(_zmul(near, far), nf)), 0.0]


def _ref_compose_trs(t, r, s):
    x, y, z, w = r
    two = (_Q(2), 0)

    def one_minus(p, q):
        return _zsub(_Z1, _zmul(two, _zadd(_zmul(p, p), _zmul(q, q))))

    def twice(p, q, sign):
        m = _zmul(p[0], p[1]), _zmul(q[0], q[1])
        return _zmul(two, _zadd(m[0], m[1]) if sign > 0 else _zsub(m[0], m[1]))

    rot = [one_minus(y, z), twice((x, y), (w, z), 1), twice((x, z), (w, y), -1),
           twice((x, y), (w, z), -1), one_minus(x, z), twice((y, z), (w, x), 1),
           twice((x, z), (w, y), 1), twice((y, z), (w, x), -1), one_minus(x, y)]
    o = []
    for c in range(3):
        o += [_out(_zmul(s[c], rot[3 * c + i])) for i in range(3)] + [0.0]
    return o + [None, None, None, 1.0]            # the translation is copied as bits by the caller


def _ref_normal_to_basis(n):
    rf = [_Z0, _Z1, _Z0] if abs(n[1][0]) < _Q_0_99 else [_Z1, _Z0, _Z0]
    rz = _zcross(n, rf)
    big_r = _qsq(rz)
    if big_r >= _Q_EPS * _Q_EPS:                  # rlen = max(sqrt(R), EPS) = sqrt(R)
        rightz, wr = rz, big_r
    else:
        rightz, wr = [_zdiv(c, (_Q_EPS, 0)) for c in rz], _Q(1)
    vz = _zcross(rightz, n)                       # right x n = vz / sqrt(wr)
    qv = _qsq(vz)
    if qv >= _Q_EPS * _Q_EPS * wr:                # ulen = max(|right x n|, EPS) = |right x n|
        upz, wup = vz, qv
    else:
        upz, wup = [_zdiv(c, (_Q_EPS, 0)) for c in vz], wr
    return [_out(c, wr) for c in rightz] + [_out(c, wup) for c in upz]


def math_reference(fn, ins):
    """The correctly rounded outputs of one `math` row (ADR 0003), from its f32 inputs."""
    if any(math.isnan(v) or math.isinf(v) for v in ins):
        if fn not in ("normalize3", "normal_to_basis"):
            raise ValueError(f"math reference: {fn} has no special-value rule for a non-finite input")
        out = [r32(v) for v in evaluate(fn, ins, ident)]
        if not all(math.isnan(v) or v == 0.0 or math.isinf(v) for v in out):
            raise ValueError(f"math reference: {fn} with a non-finite input gave an inexact output")
        return out
    z = [_z(v) for v in ins]
    if fn == "mul_mat4":
        return _ref_mul_mat4(z[0:16], z[16:32])
    if fn == "normalize3":
        return _ref_normalize3(z[0:3])
    if fn == "cross":
        return [_out(c) for c in _zcross(z[0:3], z[3:6])]
    if fn == "perspective_90":
        return _ref_perspective_90(z[0], z[1])
    if fn == "look_at":
        return _ref_look_at(z[0:3], z[3:6], z[6:9])
    if fn == "compose_trs":
        o = _ref_compose_trs(z[0:3], z[3:7], z[7:10])
        o[12:15] = ins[0:3]
        return o
    if fn == "normal_to_basis":
        return _ref_normal_to_basis(z[0:3])
    if fn == "flatten_mat4":
        return list(ins[0:16])                    # a copy, bit for bit
    raise KeyError(fn)


EMITTED = "ADR 0003: "   # the note prefix of a row emitted here (its inputs built in Python), not recorded from Rust


def rederive_module(module, expected, derive, extra=(), rename=None, renote=None):
    """A re-derived module (ADR 0003): every row of tests/golden/<module>.tsv gets the outputs `derive(fn, ins, outs)`
    returns (its correct values, as a token list), class A; the inputs and notes are kept. `extra` rows (fn, inputs,
    an output template, a note starting EMITTED) replace the previously emitted ones at the end of the file. `rename`
    (fn, inputs) gives a row's name, for rows that wait on a dependency, and `renote` (fn, inputs, note) its note.
    --write writes the file and removes any retired side table (.e.tsv, .cr.tsv, .r.tsv); the check fails on any
    difference, or on a side table present. Returns the failure count."""
    path = os.path.join(GOLDEN, f"{module}.tsv")
    _, body = rows(path)
    body = [r for r in body if not r[4].startswith(EMITTED)] + [[fn, "A", ins, outs, note] for fn, ins, outs, note in extra]
    if rename is not None:
        body = [[rename(fn, ins), cls, ins, outs, note] for fn, cls, ins, outs, note in body]
    if renote is not None:
        body = [[fn, cls, ins, outs, renote(fn, ins, note)] for fn, cls, ins, outs, note in body]
    out_rows = [f"{fn}\tA\t{ins}\t{derive(fn, ins, outs)}\t{note}" for fn, cls, ins, outs, note in body]
    head = [f"# soorat golden corpus, format 1: {module}",
            f"# expected: the correct value (ADR 0003): {expected}",
            "# regenerate: python3 -I -B scripts/oracle/validate.py . --write (never patch a row)",
            "# columns: fn<TAB>class<TAB>inputs<TAB>outputs<TAB>note (tokens: scripts/oracle/README.md)",
            f"# rows: {len(out_rows)}"]
    text = "\n".join(head + out_rows) + "\n"
    sides = [os.path.join(GOLDEN, module + ext) for ext in (".e.tsv", ".cr.tsv", ".r.tsv")]
    failures = 0
    if WRITE:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"wrote {path} ({len(out_rows)} rows)")
        for s in sides:
            if os.path.exists(s):
                os.remove(s)
                print(f"removed {s} (retired by ADR 0003: the rows hold the correct value)")
    else:
        with open(path, encoding="utf-8") as f:
            if f.read() != text:
                failures += 1
                print(f"{module}.tsv: outputs differ from the correctness reference (run with --write)")
        for s in sides:
            if os.path.exists(s):
                failures += 1
                print(f"{os.path.basename(s)}: retired by ADR 0003 (run with --write)")
    return failures


def check_math():
    """tests/golden/math.tsv against math_reference (rederive_module). Also reports where the port's method (the
    formula in f64, rounded once) misses the reference."""
    failures = rederive_module(
        "math", "each output is its formula's exact value rounded once to f32 (ties to even), by "
        "scripts/oracle/validate.py's math_reference; inputs: probe P2's grid",
        lambda fn, ins, outs: g_tokens(outs, math_reference(fn, g_values(ins))))
    _, body = rows(os.path.join(GOLDEN, "math.tsv"))
    misses, n_out = 0, 0
    for fn, _cls, ins, _outs, _note in body:
        x = g_values(ins)
        ref = math_reference(fn, x)
        once = [r32(v) for v in evaluate(fn, x, ident)]
        n_out += len(ref)
        misses += sum(1 for a, b in zip(once, ref) if not same([a], [b]))
    print(f"math: {len(body)} rows, {n_out} outputs from the correctness reference; the port's method (f64, "
          f"rounded once) misses it on {misses}")
    return failures


# ── corpus I/O ───────────────────────────────────────────────────────────────────────

def rows(path):
    with open(path, encoding="utf-8") as f:
        lines = f.read().split("\n")
    head = [l for l in lines[:5]]
    body = [l for l in lines[5:] if l and not l.startswith("#")]
    return head, [l.split("\t") for l in body]


def g_values(tokens):
    """f32 values of the `g:` tokens (sequence markers skipped)."""
    out = []
    for t in tokens.split(" "):
        if t.startswith("g:"):
            out.append(from_bits(int(t[2:], 16)))
    return out


def g_tokens(template, values):
    """`template` (a golden row's outputs) with its `g:` tokens replaced, in order, by `values`: the sequence
    structure (`v:3 … v:3 …` for normal_to_basis) stays the golden row's."""
    it = iter(values)
    return " ".join("g:%08x" % bits(next(it)) if t.startswith("g:") else t for t in template.split(" "))


def seq_tokens(vals, idx=None):
    """A fresh `v:n g:…` token list for the f32 values vals, then `v:m i:…` for the indices idx when given: an output
    whose length can differ from Rust's (an f32 overflow Rust guards on, which the exact value doesn't reach)."""
    out = [f"v:{len(vals)}"] + ["g:%08x" % bits(v) for v in vals]
    if idx is not None:
        out += [f"v:{len(idx)}"] + [f"i:{i}" for i in idx]
    return " ".join(out)


def same(a, b):
    return all((math.isnan(x) and math.isnan(y)) or bits(x) == bits(y) for x, y in zip(a, b)) and len(a) == len(b)


# ── color: Rust's f32 sequence (D4 rule a), re-derived ──────────────────────────────

F32_255 = 255.0


def clamp32(x, lo, hi):
    """Rust's f32::clamp: lo when x < lo, hi when x > hi, else x (a NaN and a -0 are kept)."""
    if x < lo:
        return lo
    if x > hi:
        return hi
    return x


def round_away(x):
    """Rust's f32::round on a finite x: halfway cases away from zero, the sign kept."""
    r = math.floor(abs(x) + 0.5)
    return math.copysign(r, x)


def to_u8(c):
    if math.isnan(c):
        return 0
    v = round_away(r32(clamp32(c, 0.0, 1.0) * F32_255))
    return int(min(max(v, 0.0), 255.0))


def heat_map(t):
    t = 0.0 if math.isnan(t) else clamp32(t, 0.0, 1.0)
    if t < 0.25:
        return [0.0, r32(t / 0.25), 1.0, 1.0]
    if t < 0.5:
        s = r32(r32(t - 0.25) / 0.25)
        return [0.0, 1.0, r32(1.0 - s), 1.0]
    if t < 0.75:
        return [r32(r32(t - 0.5) / 0.25), 1.0, 0.0, 1.0]
    s = r32(r32(t - 0.75) / 0.25)
    return [1.0, r32(1.0 - s), 0.0, 1.0]


def signed_color(v):
    v = 0.0 if math.isnan(v) else clamp32(v, -1.0, 1.0)
    if v >= 0.0:
        return [v, 0.0, 0.0, 1.0]
    return [0.0, 0.0, -v, 1.0]


def i_values(tokens):
    return [int(t[2:]) for t in tokens.split(" ") if t.startswith("i:")]


def f64_bits_tokens(tokens):
    return [int(t[2:], 16) for t in tokens.split(" ") if t.startswith("f:")]


# ── color: the correctness reference (ADR 0003) ───────────────────────────────────────
# Each output is its formula's exact value, rounded once (ties to even), with exact arithmetic as for `math`.
# - Constants a standard defines take their exact value: Rec. 709's luma weights are 0.2126, 0.7152 and 0.0722
#   exactly (Rust's f32 weights are 1-ulp approximations of them). 255 and the heat map's 0.25 stops are exact.
# - to_rgba8 is round(clamp(c, 0, 1) · 255) with the product exact, half away from zero (`round`, the documented
#   rounding); NaN → 0.
# - clamp keeps a -0 and a NaN, as `f32::clamp` defines; a NaN `t` makes lerp's outputs NaN.
# A component with a non-finite input follows IEEE 754's special-value rules (the f64 evaluation, which gives
# them exactly: every such output is NaN, infinite or zero).

LUMA_709 = (_Q(2126, 10000), _Q(7152, 10000), _Q(722, 10000))


def _zclamp(x, lo, hi):
    """`f32::clamp` of a non-NaN f32 x to exact bounds: lo below, hi above, else x exactly (a -0 kept; an infinity
    clamps)."""
    if x < float(lo[0]):
        return lo
    if x > float(hi[0]):
        return hi
    return _z(x)


def _finite(*vs):
    return not any(math.isnan(v) or math.isinf(v) for v in vs)


def _ref_heat_map(t):
    t = _Z0 if math.isnan(t) else _zclamp(t, _Z0, _Z1)
    q4 = (_Q(1, 4), 0)
    if t[0] < _Q(1, 4):
        return [0.0, _out(_zdiv(t, q4)), 1.0, 1.0]
    if t[0] < _Q(1, 2):
        s = _zdiv(_zsub(t, q4), q4)
        return [0.0, 1.0, _out(_zsub(_Z1, s)), 1.0]
    if t[0] < _Q(3, 4):
        return [_out(_zdiv(_zsub(t, (_Q(1, 2), 0)), q4)), 1.0, 0.0, 1.0]
    s = _zdiv(_zsub(t, (_Q(3, 4), 0)), q4)
    return [1.0, _out(_zsub(_Z1, s)), 0.0, 1.0]


def _ref_lerp(a, b, t):
    if math.isnan(t):
        return [math.nan] * 4
    tz = _zclamp(t, _Z0, _Z1)
    out = []
    for p, q in zip(a, b):
        if not _finite(p, q):
            v = r32(p + (q - p) * float(tz[0]))
            if not (math.isnan(v) or math.isinf(v) or v == 0.0):
                raise ValueError("color reference: lerp with a non-finite input gave an inexact output")
            out.append(v)
        else:
            out.append(_out(_zadd(_z(p), _zmul(_zsub(_z(q), _z(p)), tz))))
    return out


def _ref_to_u8(c):
    if math.isnan(c):
        return 0
    v = _Q(1) if c > 1.0 else _Q(0) if c < 0.0 else _Q(c)   # clamp (an infinity clamps)
    return math.floor(v * 255 + _Q(1, 2))                    # half away from zero, v >= 0


def color_reference(fn, ins, outs):
    """The correct outputs of one `color` row, as its output token list (`outs` gives the structure)."""
    x = g_values(ins)
    if fn in ("Color::from_rgba8", "Color::from_hex"):
        if fn == "Color::from_hex":
            h = i_values(ins)[0]
            k = [(h >> sh) & 0xFF for sh in (24, 16, 8, 0)]
        else:
            k = i_values(ins)
        return g_tokens(outs, [_out((_Q(b, 255), 0)) for b in k])
    if fn == "Color::to_rgba8":
        return "v:4 " + " ".join(f"i:{_ref_to_u8(c)}" for c in x)
    if fn == "Color::to_wgpu":
        return " ".join("f:%016x" % struct.unpack("<Q", struct.pack("<d", c))[0] for c in x)
    if fn == "Color::luminance":
        if not _finite(*x[0:3]):
            v = r32(((2126.0 * x[0] + 7152.0 * x[1]) + 722.0 * x[2]) / 10000.0)
            if not (math.isnan(v) or math.isinf(v)):
                raise ValueError("color reference: luminance with a non-finite input gave a finite output")
            return g_tokens(outs, [v])
        w = [(c, 0) for c in LUMA_709]
        z = [_z(c) for c in x[0:3]]
        return g_tokens(outs, [_out(_zadd(_zadd(_zmul(w[0], z[0]), _zmul(w[1], z[1])), _zmul(w[2], z[2])))])
    if fn == "Color::lerp":
        return g_tokens(outs, _ref_lerp(x[0:4], x[4:8], x[8]))
    if fn == "visualization_heat_map":
        return g_tokens(outs, _ref_heat_map(x[0]))
    if fn == "signed_value_color":
        return g_tokens(outs, signed_color(x[0]))          # copies and negations only: exact
    if fn == "Color::default":
        return g_tokens(outs, [1.0, 1.0, 1.0, 1.0])
    raise KeyError(fn)


def _gt(v):
    return "g:%08x" % bits(v)


def _next32(x, k=1):
    """The f32 k steps above x on the ordered line."""
    b = bits(x)
    o = b if b < 0x80000000 else 0x80000000 - b
    o += k
    return from_bits(o if o >= 0 else 0x80000000 - o)


def _lum_exact(c):
    z = [_z(v) for v in c]
    w = [(q, 0) for q in LUMA_709]
    return _zadd(_zadd(_zmul(w[0], z[0]), _zmul(w[1], z[1])), _zmul(w[2], z[2]))


def _mid_dist(z):
    """|S - m| / ulp for the exact value z and its nearest f32 midpoint (0 at a tie), as a Fraction."""
    v = z[0]
    if v == 0:
        return _Q(1)
    r = _out(z)
    a, b = (r, _next32(r)) if _Q(r) <= v else (_next32(r, -1), r)
    m = (_Q(a) + _Q(b)) / 2
    return abs(v - m) / (_Q(b) - _Q(a))


def color_extra_rows():
    """Emitted `color` rows (ADR 0003) for what the recorded grid misses: the exact path of `_sr_cr_sum_f32`
    (src/crsum.cyr). Luminance at exact f32 midpoints and within 2^-12 ulp of one (a seeded search), cancellations,
    signed zeros, subnormal and largest results, special values; lerp at constructed ties (t = 1/2 and 1/4 between
    adjacent f32 values, even and odd significands), cancellations, signed zeros, subnormals and special values."""
    out = []
    rnd = __import__("random").Random(20261118)
    ties, near = [], []
    while len(ties) < 6 or len(near) < 4:
        c = [r32(rnd.random()) for _ in range(3)]
        f = (2126.0 * c[0] + 7152.0 * c[1]) + 722.0 * c[2]
        y = f / 10000.0
        r = r32(y)
        nb = _next32(r) if y > r else _next32(r, -1)
        m = (r + nb) / 2
        if abs(y - m) > abs(nb - r) * 2.0 ** -11:
            continue
        d = _mid_dist(_lum_exact(c))
        if d == 0 and len(ties) < 6:
            ties.append(c)
        elif 0 < d < _Q(1, 2 ** 12) and len(near) < 4:
            near.append(c)
    tiny = from_bits(1)
    fmax = from_bits(0x7F7FFFFF)
    lum = [(c, "a tie") for c in ties] + [([-v for v in c], "a negative tie") for c in ties[:3]]
    lum += [(c, "within 2^-12 ulp of a midpoint") for c in near]
    lum += [([0.0, 0.0, 0.0], "all +0"), ([-0.0, -0.0, -0.0], "all -0: -0"), ([-0.0, 0.0, -0.0], "mixed zeros: +0"),
            ([7152.0 * 2.0 ** -20, -2126.0 * 2.0 ** -20, 0.0], "an exact cancellation: +0"),
            ([tiny, 0.0, 0.0], "0.2126 of the least subnormal: +0"),
            ([-tiny, 0.0, 0.0], "its negative: -0"), ([3 * tiny, 0.0, 0.0], "0.6378 of it: the least subnormal"),
            ([tiny, -tiny, 0.0], "-0.5026 of it: minus the least subnormal"),
            ([fmax, fmax, fmax], "the largest f32 in every channel"), ([fmax, 0.0, 0.0], "0.2126 of the largest"),
            ([math.nan, 0.0, 0.0], "NaN"), ([math.inf, 0.0, 0.0], "+inf"), ([math.inf, -math.inf, 0.0], "inf - inf")]
    for c, what in lum:
        ins = "v:4 " + " ".join(_gt(v) for v in c + [1.0])
        out.append(("Color::luminance", ins, "g:00000000", EMITTED + what))
    one = 1.0
    lerps = [
        ([one, 3.0, 0.75, _next32(0.5)], [_next32(one), _next32(3.0), _next32(0.75), _next32(0.5, 2)], 0.5,
         "ties at t = 1/2 between adjacent f32 values (the lower one even, even, even, odd)"),
        ([_next32(one), _next32(3.0), -0.75, -_next32(0.5)], [_next32(one, 2), _next32(3.0, 2), -_next32(0.75), -_next32(0.5, 2)],
         0.5, "ties at t = 1/2 (odd significands; negatives)"),
        ([one, -one, 0.75, 5.0], [_next32(one, 2), -_next32(one, 2), _next32(0.75, 2), _next32(5.0, 2)], 0.25,
         "ties at t = 1/4"),
        ([one, one, 0.75, 0.75], [_next32(one), _next32(one), _next32(0.75), _next32(0.75)],
         float(_Q(1, 2) - _Q(1, 2 ** 25)), "just below a tie (t = 1/2 - 2^-25)"),
        ([one, 0.75, -0.0, -0.0], [-one, -0.25, -one, -0.0], 0.5,
         "1 to -1 (an exact cancellation: +0), 0.75 to -0.25, -0 to -1, -0 to -0 (+0)"),
        ([-0.0, 0.0, -0.0, -0.0], [-one, -0.0, 5.0, -0.0], 0.0, "t = 0: -0, +0, +0 and +0"),
        ([tiny, -tiny, tiny, 0.0], [2 * tiny, -2 * tiny, 3 * tiny, tiny], 0.5,
         "subnormals: 1.5 of the least (a tie), its negative, 2 exactly, 1/2 (a tie with 0)"),
        ([fmax, -fmax, fmax, 1.0], [fmax, fmax, _next32(fmax, -1), 2.0], 0.5,
         "the largest f32: itself, an exact 0, a tie below it, 1.5"),
        ([math.inf, 1.0, math.nan, 1.0], [1.0, math.inf, 0.0, 2.0], 0.5, "inf - inf, +inf, NaN, 1.5"),
        ([1.0, 2.0, 3.0, 4.0], [5.0, 6.0, 7.0, 8.0], math.nan, "t = NaN"),
    ]
    for i in range(6):
        a = [r32(rnd.uniform(-1, 1)) for _ in range(4)]
        b = [r32(rnd.uniform(-1, 1)) for _ in range(4)]
        lerps.append((a, b, r32(rnd.random()), f"mixed signs, seeded {i}"))
    for a, b, tt, what in lerps:
        ins = "v:4 " + " ".join(_gt(v) for v in a) + " v:4 " + " ".join(_gt(v) for v in b) + " " + _gt(tt)
        out.append(("Color::lerp", ins, "v:4 g:00000000 g:00000000 g:00000000 g:00000000", EMITTED + what))
    return out


def check_color():
    """tests/golden/color.tsv against color_reference (rederive_module)."""
    return rederive_module(
        "color", "each output is its formula's exact value rounded once (ties to even), by scripts/oracle/"
        "validate.py's color_reference: Rec. 709's exact luma weights; to_rgba8 rounds half away from zero",
        color_reference, color_extra_rows())


# ── lights: copies, and the spot cones' cos correctly rounded (ADR 0002 #16) ──────────

F32_0_1 = from_bits(0x3DCCCCCD)   # 0.1f32


def light_default():
    return [1.0, 1.0, 1.0, F32_0_1] + [0.0] * 132


_PI_AT = {}


def _dec_pi_at(prec):
    """π to prec + 10 digits (Machin's formula), cached per precision. Each series stops once a term is below
    10^-(prec + 14): the rest cannot change the sum at prec + 10 digits (the same value as running it until a term
    underflows to 0, about a million terms later)."""
    if prec not in _PI_AT:
        with decimal.localcontext() as ctx:
            ctx.prec = prec + 10
            lim = decimal.Decimal(10) ** -(prec + 14)

            def arctan_inv(n):
                x = decimal.Decimal(1) / n
                x2, s, term, k = x * x, decimal.Decimal(0), x, 0
                while term > lim:
                    s += term / (2 * k + 1) if k % 2 == 0 else -term / (2 * k + 1)
                    term *= x2
                    k += 1
                return s

            _PI_AT[prec] = 4 * (4 * arctan_inv(5) - arctan_inv(239))
    return _PI_AT[prec]


def cos_f32_ref(x):
    """cos x correctly rounded to f32, independently of any libm (ADR 0003). The argument is reduced by 2π with π to
    90 + log10|x| digits, so the reduced argument keeps about 90 digits at any f32 size, then the Taylor series runs
    at that precision. The decimal is within 1e-78 of cos x. It is rounded once to f32 by integer arithmetic, after a
    check that no f32 midpoint lies within 1e-70 of it (a cosine of a nonzero f32 is transcendental, so none sits on
    one)."""
    if not math.isfinite(x):
        return math.nan
    if x == 0.0:
        return 1.0
    prec = 90 + max(0, int(math.log10(abs(x))) + 1)
    with decimal.localcontext() as ctx:
        ctx.prec = prec
        two_pi = 2 * _dec_pi_at(prec)
        X = decimal.Decimal(x)
        r = X - two_pi * (X / two_pi).to_integral_value()
        c, term, k = decimal.Decimal(0), decimal.Decimal(1), 1
        while term != 0 and abs(term) > decimal.Decimal(10) ** -(prec + 5):
            c += term
            term = -term * r * r / ((2 * k - 1) * (2 * k))
            k += 1
    q = _Q(c)
    rr = _out((q, 1 if q < 0 else 0))
    eps = _Q(1, 10 ** 70)
    for m in ((_Q(_next32(rr, -1)) + _Q(rr)) / 2, (_Q(rr) + _Q(_next32(rr))) / 2):
        if abs(q - m) < eps:
            raise ValueError(f"cos_f32_ref: cos({x!r}) is within 1e-70 of an f32 midpoint; raise the precision")
    return rr


def lights_reference(fn, ins, outs):
    """The correct outputs of one `lights` row. Every value is a copy, an exact small integer (the light type, the
    count) or a spot cone's cosine (cos_f32_ref)."""
    x = g_values(ins)
    if fn == "GpuLight::directional":
        v = x[0:3] + [0.0] + [0.0] * 4 + x[3:6] + [x[6]] + [0.0] * 4
    elif fn == "GpuLight::point":
        v = x[0:3] + [1.0] + [0.0, 0.0, 0.0, x[7]] + x[3:6] + [x[6]] + [0.0] * 4
    elif fn == "GpuLight::spot":
        v = x[0:3] + [2.0] + x[3:6] + [x[10]] + x[6:9] + [x[9]] + [cos_f32_ref(x[11]), cos_f32_ref(x[12]), 0.0, 0.0]
    elif fn == "LightArrayUniforms::default":
        v = light_default()
    elif fn == "LightArrayUniforms::set_lights":
        n = i_values(ins)[0]
        v = light_default()
        k = min(n, 8)
        v[4] = float(k)
        v[8:8 + 16 * k] = x[0:16 * k]
    elif fn == "LightArrayUniforms::set_ambient":
        v = x[0:3] + [x[3]] + light_default()[4:]
    else:
        raise KeyError(fn)
    return g_tokens(outs, v)


# The f32 arguments whose correctly rounded f64 cosine is exactly an f32 midpoint (probe P13, every non-negative
# finite f32): a narrowed f64 cosine can round them the wrong way.
P13_COS_MIDPOINTS = [0x59443C0A, 0x5F18B878, 0x6115CB11, 0x7A4B1A27]


def lights_extra_rows():
    """Emitted `lights` rows (ADR 0003): spot cones at the arguments the recorded grid misses. These are probe P13's
    midpoint arguments (and their negatives), the largest f32, -1e30, 2^30 and -10^9, 2^20 (ganita's Payne–Hanek
    switch) and its neighbours, the least subnormal, 2^-27 and its neighbours (its cos = 1 cut-off),
    and the f32 nearest π/2 and 3π/2 (cosines near 0)."""
    cones = [from_bits(b) for b in P13_COS_MIDPOINTS]
    cones += [-v for v in cones]
    cones += [from_bits(0x7F7FFFFF), -1.0e30, 2.0 ** 30, -1.0e9, _next32(2.0 ** 20, -1), 2.0 ** 20, _next32(2.0 ** 20),
              from_bits(1),
              _next32(2.0 ** -27, -1), 2.0 ** -27, _next32(2.0 ** -27), r32(math.pi / 2), _next32(r32(math.pi / 2)),
              r32(3 * math.pi / 2)]
    if len(cones) % 2:
        cones.append(0.0)
    out = []
    base = "v:3 g:3f800000 g:40000000 g:40400000 v:3 g:00000000 g:bf800000 g:00000000 v:3 g:3f800000 g:3f000000 g:3e800000 g:40200000 g:41200000"
    tmpl = "v:16 " + " ".join(["g:00000000"] * 16)
    for i in range(0, len(cones), 2):
        ins = f"{base} {_gt(cones[i])} {_gt(cones[i + 1])}"
        out.append(("GpuLight::spot", ins, tmpl, f"{EMITTED}cones {cones[i]!r} and {cones[i + 1]!r}"))
    return out


def check_lights():
    """tests/golden/lights.tsv against lights_reference (rederive_module); lights.cr.tsv is folded in."""
    return rederive_module(
        "lights", "copies, the light types and counts exactly, and each spot cone's cosine correctly rounded to f32 "
        "by scripts/oracle/validate.py's cos_f32_ref (80-digit decimal, no libm)", lights_reference, lights_extra_rows())


# ── lod: f32 squares and comparisons (D4 rule a) ─────────────────────────────────────

def seqs(tokens):
    """The token list split into its `v:` sequences (each a list of tokens) and the trailing scalars."""
    out, cur, left = [], None, 0
    for t in tokens.split(" "):
        if t.startswith("v:"):
            cur, left = [], int(t[2:])
            out.append(cur)
            if left == 0:
                cur = None
            continue
        if cur is not None and left > 0:
            cur.append(t)
            left -= 1
            if left == 0:
                cur = None
        else:
            out.append(t)
    return out


def tok_f32(t):
    return from_bits(int(t[2:], 16))


def lod_select(sq, q):
    for i, s in enumerate(sq):
        if q <= s:
            return i
    return len(sq) - 1 if sq else 0


def _lod_exact_q(cam, obj):
    """|cam − obj|² exactly (a Fraction) for finite f32 positions, else IEEE 754's f64 of Rust's formula (an infinity
    or NaN, exact there)."""
    if all(math.isfinite(v) for v in cam + obj):
        return sum((_Q(a) - _Q(b)) ** 2 for a, b in zip(cam, obj))
    d = [a - b for a, b in zip(cam, obj)]
    return d[0] * d[0] + d[1] * d[1] + d[2] * d[2]


def _lod_pos_row(d, cam, obj, what):
    toks = [f"v:{len(d)}"] + [_gt(x) for x in d] + ["v:3"] + [_gt(x) for x in cam] + ["v:3"] + [_gt(x) for x in obj]
    return ("LodChain::select_from_positions", " ".join(toks), "i:0", f"{EMITTED}{what}")


def lod_extra():
    """Emitted `lod` rows (ADR 0003): select_from_positions where Rust's f32 squared distance falls on the other side
    of a threshold from the exact one (each way), a component whose f32 square underflows beside a threshold of 0, a
    small one f32 absorbs, an exact tie, and a NaN position."""
    h = float.fromhex
    return [
        _lod_pos_row([h("0x1.570f5ap+1"), 10.0], [h("0x1.997e54p+1"), -h("0x1.b46df2p-2"), h("0x1.606b2ep-1")],
                     [h("0x1.53cd44p+1"), h("0x1.707bf6p+0"), h("0x1.44587ap+1")],
                     "the exact squared distance 6.2e-8 past level 0's, where Rust's f32 sum lands within it: level 1"),
        _lod_pos_row([h("0x1.609eccp+0"), 10.0], [h("0x1.800112p-1"), h("0x1.2849cep+0"), h("0x1.141748p+0")],
                     [h("0x1.e66b84p+0"), h("0x1.c4ed22p-1"), h("0x1.c92748p+0")],
                     "the exact squared distance 3.5e-8 within level 0's, where Rust's f32 sum lands past it: level 0"),
        _lod_pos_row([0.0, 1.0], [2.0 ** -80, 0.0, 0.0], [0.0, 0.0, 0.0],
                     "a threshold of 0 and a distance 2^-80, whose f32 square underflows to 0: past it, level 1"),
        _lod_pos_row([1.0, 2.0], [1.0, 2.0 ** -30, 0.0], [0.0, 0.0, 0.0],
                     "a threshold of 1 and a distance² of 1 + 2^-60, which f32 absorbs: past it, level 1"),
        _lod_pos_row([5.0, 6.0], [4.0, 6.0, 1.0], [1.0, 2.0, 1.0],
                     "a distance² of exactly 25 at threshold 5, the object off the origin: level 0"),
        _lod_pos_row([1.0, 2.0], [math.nan, 0.0, 0.0], [0.0, 0.0, 0.0], "a NaN camera: no level matches, the last"),
    ]


def lod_reference(fn, ins, outs):
    """The correct outputs of one `lod` row: LodChain::new stores each squared distance rounded once to f32, select
    compares an f32 exactly, select_from_positions the exact squared distance (its differences and squares the
    function's own steps), TerrainLod compares exactly."""
    parts = seqs(ins)
    if fn in ("LodChain::new", "LodChain::level_count"):
        d = [tok_f32(t) for t in parts[0]]
        if fn == "LodChain::new":
            sq = [r32(v * v) for v in d]
            it = iter(range(len(d)))
            gt = iter(sq)
            return " ".join("i:%d" % next(it) if t.startswith("i:") else "g:%08x" % bits(next(gt)) if t.startswith("g:")
                            else t for t in outs.split(" "))
        return f"i:{len(d)}"
    if fn == "LodChain::select":
        d = [tok_f32(t) for t in parts[0]]
        return f"i:{lod_select([r32(v * v) for v in d], tok_f32(parts[1]))}"
    if fn == "LodChain::select_from_positions":
        d, cam, obj = ([tok_f32(t) for t in p] for p in parts[0:3])
        q = _lod_exact_q(cam, obj)
        return f"i:{lod_select([_Q(r32(v * v)) if math.isfinite(r32(v * v)) else r32(v * v) for v in d], q)}"
    if fn == "TerrainLod::new":
        return "i:1" if len(parts[0]) == len(parts[1]) else "E:Pipeline"
    if fn == "TerrainLod::select_resolution":
        res = [int(t[2:]) for t in parts[0]]
        d = [tok_f32(t) for t in parts[1]]
        q = tok_f32(parts[2])
        return f"i:{next((res[i] for i, v in enumerate(d) if q <= v), res[-1] if res else 8)}"
    raise ValueError(f"lod: {fn}: no reference")


def check_lod():
    """Re-derives every `lod` row (rederive_module) from lod_reference; returns the failure count."""
    if not os.path.exists(os.path.join(GOLDEN, "lod.tsv")):
        return 0
    return rederive_module("lod", "each level, count and squared distance at its exact value (select_from_positions "
                           "compares the exact squared distance: scripts/oracle/validate.py's lod_reference)",
                           lod_reference, lod_extra())



# ── mesh: CameraUniforms::set_model and the uniforms' defaults (src/mesh_uniforms.cyr, M6) ───────────────────────
# set_model's normal matrix is the inverse-transpose of the model's upper-left 3×3, as rows (pbr.wgsl takes
# dot(row_i, n)): for the columns a, b, c, row i = (bc_i, ca_i, ab_i) / det, with bc = b × c, ca = c × a, ab = a × b
# and det = a · bc. When |det| ≤ 1e-10f32 (the code's threshold, as declared) the row is the cofactors themselves
# (det · M⁻ᵀ, which still maps a normal to its direction), as Rust's comment says. Each entry is its exact value rounded
# once; an exact zero takes IEEE 754's sign on the exact terms (the cofactor's, times det's). A non-finite input makes
# det ±∞ or NaN, and IEEE 754's f64 evaluation of the same terms is exact there; a finite cofactor is still rounded
# once (its four factors are finite). The model is copied bit for bit and each row's w is +0. The defaults are Rust's
# literals, FRAC_1_SQRT_2 being 1/√2 rounded once.

_MESH_PAIRS = ((1, 2), (2, 0), (0, 1))            # component i of u × v is u[j]·v[k] − u[k]·v[j], (j, k) = PAIRS[i]


def _mesh_cof(u, v, i):
    """Component i of u × v for f32 u and v, exactly, as a z-value (IEEE 754's sign on an exact zero)."""
    j, k = _MESH_PAIRS[i]
    return _zsub(_zmul(_z(u[j]), _z(v[k])), _zmul(_z(u[k]), _z(v[j])))


def mesh_normal_matrix(m):
    """set_model's three rows (each 4 f32, w = +0) for the 16 f32 of the model m."""
    a, b, c = m[0:3], m[4:7], m[8:11]
    pairs = ((b, c), (c, a), (a, b))              # the rows' entries: bc_i, ca_i, ab_i
    if all(math.isfinite(v) for v in a + b + c):
        det = _zadd(_zadd(_zmul(_z(a[0]), _mesh_cof(b, c, 0)), _zmul(_z(a[1]), _mesh_cof(b, c, 1))),
                    _zmul(_z(a[2]), _mesh_cof(b, c, 2)))
        nonsingular = abs(det[0]) > _Q_1E_10
        return [[_out(_zdiv(_mesh_cof(u, v, i), det)) if nonsingular else _out(_mesh_cof(u, v, i)) for u, v in pairs]
                + [0.0] for i in range(3)]

    def fcof(u, v, i):
        j, k = _MESH_PAIRS[i]
        return u[j] * v[k] - u[k] * v[j]

    det = a[0] * fcof(b, c, 0) + a[1] * fcof(b, c, 1) + a[2] * fcof(b, c, 2)
    if math.isfinite(det):
        raise ValueError("mesh: a non-finite input with a finite det")
    nonsingular = abs(det) > F32_1E_10            # NaN: no
    rows = []
    for i in range(3):
        row = []
        for u, v in pairs:
            f = fcof(u, v, i)
            if not math.isfinite(f):
                row.append(r32(f / det) if nonsingular else r32(f))
            elif nonsingular:                     # finite / ±∞: a zero with the quotient's sign
                z = _mesh_cof(u, v, i)
                row.append(-0.0 if z[1] ^ (1 if det < 0 else 0) else 0.0)
            else:
                row.append(_out(_mesh_cof(u, v, i)))
        rows.append(row + [0.0])
    return rows


_MESH_ID = [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0]


def mesh_reference(fn, ins, outs):
    """The correct outputs of one `mesh` row."""
    if fn == "CameraUniforms::set_model":
        toks = seqs(ins)[0]
        rows = mesh_normal_matrix([tok_f32(t) for t in toks])
        return "v:16 " + " ".join(toks) + " v:12 " + " ".join(_gt(v) for r in rows for v in r)
    if fn == "CameraUniforms::default":
        vals = _MESH_ID + _MESH_ID + [0.0, 0.0, 5.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0]
    elif fn == "LightUniforms::default":
        h = _out((_Q(1), 0), _Q(2))               # FRAC_1_SQRT_2: 1/√2 rounded once
        vals = [1.0, 1.0, 1.0, r32(0.1), 0.0, -h, -h, 0.0, 1.0, 1.0, 1.0, 1.0] + _MESH_ID
    elif fn == "ShadowPassUniforms::default":
        vals = _MESH_ID + [2048.0, 0.0, 0.0, 0.0]
    else:
        raise ValueError(f"mesh: {fn}: no reference")
    return f"v:{len(vals)} " + " ".join(_gt(v) for v in vals)


def _mesh_row(m, what):
    return ("CameraUniforms::set_model", "v:16 " + " ".join(_gt(v) for v in m), "v:16 v:12", f"{EMITTED}{what}")


def _mesh_cols(a, b, c, t=(0.0, 0.0, 0.0)):
    """The model whose upper-left 3×3 has the columns a, b, c (each exactly an f32) and translation t."""
    for v in a + b + c + tuple(t):
        if not math.isnan(v) and r32(v) != v:
            raise ValueError(f"mesh: {v!r} is not an f32")
    return list(a) + [0.0] + list(b) + [0.0] + list(c) + [0.0] + list(t) + [1.0]


def _mesh_trs(t, r, s):
    m = math_reference("compose_trs", [float(v) for v in list(t) + list(r) + list(s)])
    return m


def mesh_extra():
    """The `mesh` rows (all emitted, ADR 0003: set_model is new at M6): the defaults; Rust's test matrices; seeded
    compose_trs and general matrices; the 1e-10f32 threshold exactly and just past it where f64's det lands on the
    other side; a quotient on an f32 midpoint and one 2^-70 past it that f64's quotient puts on the midpoint; cofactors on
    and beside a midpoint; magnitudes whose f32 det overflows or whose cofactors underflow; near-singular integer
    matrices; signed zeros, reflections and non-finite inputs. tests/mesh_uniforms.tcyr widens the port's slack so every
    row also takes its exact path."""
    T = F32_1E_10
    h = _out((_Q(1), 0), _Q(2))
    rows = [("CameraUniforms::default", "v:0", "v:48", f"{EMITTED}the default camera"),
            ("LightUniforms::default", "v:0", "v:28", f"{EMITTED}the default light (FRAC_1_SQRT_2 is 1/√2 rounded once)"),
            ("ShadowPassUniforms::default", "v:0", "v:20", f"{EMITTED}the default shadow pass"),
            _mesh_row(_MESH_ID, "identity"),
            _mesh_row(_mesh_trs((3.0, -2.0, 1.0), (0.0, 0.0, h, h), (1.0, 1.0, 1.0)),
                      "Rust's normal_matrix_follows_rotation: 90° about +Z"),
            _mesh_row(_mesh_trs((0.0, 0.0, 0.0), (0.0, h, 0.0, h), (4.0, 1.0, 0.5)),
                      "Rust's normal_matrix_rotation_with_non_uniform_scale"),
            _mesh_row(_mesh_cols((2.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 0.5)),
                      "Rust's camera_set_model_non_uniform_scale"),
            _mesh_row([0.0] * 16, "Rust's zero matrix: det 0, the cofactors (all zero)"),
            _mesh_row(_mesh_cols((1.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)),
                      "Rust's repeated column: det 0, the cofactors"),
            _mesh_row(_mesh_cols((-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)), "a reflection: det −1"),
            _mesh_row(_mesh_cols((-0.0, 1.0, 0.0), (1.0, -0.0, 0.0), (0.0, 0.0, -1.0)),
                      "signed zeros: an exact zero cofactor's sign by IEEE 754 on the terms"),
            _mesh_row(_mesh_cols((T, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
                      "det exactly 1e-10f32: not past the threshold, the cofactors"),
            _mesh_row(_mesh_cols((_next32(T), 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
                      "det an ulp past 1e-10f32: the inverse-transpose"),
            _mesh_row(_mesh_cols((T, -2.0 ** -100, 0.0), (2.0 ** -36, 1.0, 0.0), (0.0, 0.0, 1.0)),
                      "det = 1e-10f32 + 2^-136, which f64 rounds to the threshold: the inverse-transpose"),
            _mesh_row(_mesh_cols((-T, 2.0 ** -100, 0.0), (2.0 ** -36, 1.0, 0.0), (0.0, 0.0, 1.0)),
                      "det = −1e-10f32 − 2^-136 (f64: −1e-10f32): the inverse-transpose"),
            _mesh_row(_mesh_cols((T, 2.0 ** -100, 0.0), (2.0 ** -36, 1.0, 0.0), (0.0, 0.0, 1.0)),
                      "det = 1e-10f32 − 2^-136: the cofactors"),
            _mesh_row(_mesh_cols((1.0, 1.0, 0.0), (1.0, 1.0, T), (0.0, -1.0, 1.0)),
                      "det (1 + 1e-10f32) − 1, exactly the threshold, where f64's (1 + T) − 1 lands above it: the "
                      "cofactors"),
            _mesh_row(_mesh_cols((1.0, 1.0, 0.0), (2048.0, 2048.0, _next32(T)), (0.0, -1.0, 2048.0)),
                      "det (2^22 + x) − 2^22 with x an ulp past 1e-10f32, which f64 makes 0: the inverse-transpose"),
            _mesh_row(_mesh_cols((1.0, 1.0, 0.0), (65536.0, 65536.0, float.fromhex("0x1.ffdae6p-22")),
                                 (float.fromhex("-0x1.014628p+0"), -1.0, 65536.0)),
                      "det −2.37e-9 beside terms near 2^33: f64's det is 402 times it, inside 4·E, so every entry "
                      "bisects from its sign"),
            _mesh_row(_mesh_cols((1.0, 1.0, 0.0), (489093.15625, 489093.15625, float.fromhex("0x1.56e36ap-7")),
                                 (float.fromhex("-0x1.c7fde8p+0"), -1.0, 489093.15625)),
                      "det well past 4·E but f64's off by more than the slack: a quotient's bracket must widen by "
                      "E/|det|"),
            _mesh_row(_mesh_cols((1.0, 0.0, 0.0), (2.0 ** -24, 2.0, 1.0), (1.0 + 2.0 ** -23, 1.0, 1.0)),
                      "det 1, an entry exactly 1 + 2^-24 (an f32 midpoint): to even, 1"),
            _mesh_row(_mesh_cols((3.0, 0.0, 0.0), (-(2.0 ** -70), 1.0, 74787 * 2.0 ** -12), (673 * 2.0 ** -12, 0.0, 1.0)),
                      "det 3, an entry (3 + 3·2^-24 + 2^-70)/3, just past the midpoint 1 + 2^-24, where f64's "
                      "quotient is the midpoint: up"),
            _mesh_row(_mesh_cols((3.0, 0.0, 0.0), (2.0 ** -70, 1.0, 74787 * 2.0 ** -12), (673 * 2.0 ** -12, 0.0, 1.0)),
                      "the same 2^-70 below the midpoint: down"),
            _mesh_row(_mesh_cols((0.0, 0.0, 0.0), (0.0, 1.0 + 2.0 ** -23, 2.0 ** -24), (0.0, 1.0, 1.0)),
                      "det 0, a cofactor exactly 1 + 2^-24: to even"),
            _mesh_row(_mesh_cols((0.0, 0.0, 0.0), (0.0, 1.0 + 2.0 ** -23, (2.0 ** 24 - 1) * 2.0 ** -48), (0.0, 1.0, 1.0)),
                      "det 0, a cofactor 2^-48 past the midpoint: up"),
            _mesh_row(_mesh_cols((2.0 ** 100, 0.0, 0.0), (0.0, 2.0 ** 100, 0.0), (0.0, 0.0, 2.0 ** 100)),
                      "det 2^300, past f32 (Rust's f32 det overflows and its normal matrix is 0): entries 2^-100"),
            _mesh_row(_mesh_cols((2.0 ** -70, 0.0, 0.0), (0.0, 2.0 ** -70, 0.0), (0.0, 0.0, 2.0 ** -70)),
                      "det 2^-210: the cofactors, 2^-140, subnormal"),
            _mesh_row(_mesh_cols((2.0 ** -80, 0.0, 0.0), (0.0, -(2.0 ** -80), 0.0), (0.0, 0.0, 2.0 ** -80)),
                      "det −2^-240: cofactors ±2^-160 round to signed zeros"),
            _mesh_row(_mesh_cols((2.0 ** -50, 0.0, 0.0), (0.0, 2.0 ** -50, 0.0), (0.0, 0.0, 2.0 ** 100)),
                      "det 1 from entries 2^-50 and 2^100"),
            _mesh_row(_mesh_cols((math.nan, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)), "a NaN entry"),
            _mesh_row(_mesh_cols((1.0, 0.0, 0.0), (0.0, math.inf, 0.0), (0.0, 0.0, 1.0)),
                      "an infinite entry beside zeros: 0 · ∞ in det's terms makes it NaN, the cofactors"),
            _mesh_row(_mesh_cols((1.0, 0.0, 1.0), (1.0, math.inf, 1.0), (-1.0, 1.0, 1.0)),
                      "det +∞ (no 0 · ∞): a finite cofactor over it is a zero of the quotient's sign, ∞/∞ NaN"),
            _mesh_row(_mesh_cols((math.nan, 0.0, 0.0), (0.0, 1.0 + 2.0 ** -23, 2.0 ** -24 * (1.0 - 2.0 ** -18)),
                                 (0.0, 1.0 + 2.0 ** -18, 1.0)),
                      "det NaN: a finite cofactor 1 + 2^-24 + 2^-60, which f64 rounds onto the midpoint, rounded once: "
                      "up"),
            _mesh_row(_mesh_cols((0.0, 0.0, 0.0), (0.0, 1.0 + 2.0 ** -23, 2.0 ** -24 * (1.0 - 2.0 ** -18)),
                                 (0.0, 1.0 + 2.0 ** -18, 1.0)),
                      "det 0: the same cofactor, rounded once: up"),
            _mesh_row(_mesh_cols((0.0, 0.0, 0.0), (0.0, -0.0, 0.0), (0.0, 1.0, 1.0)),
                      "det 0: a cofactor (−0)·1 − 0·1, exactly −0 by IEEE 754 on its terms"),
            _mesh_row(_mesh_cols((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.5, 0.0, -math.inf)), "−∞: 0 · ∞ terms give NaN"),
            _mesh_row(_mesh_cols((1.0, 0.0, 0.0), (0.0, 2.0, 0.0), (0.0, 0.0, 4.0), (math.inf, math.nan, 1.0)),
                      "a non-finite translation: the normal matrix doesn't see it"),
            _mesh_row(_MESH_ID[:15] + [math.nan], "a NaN w: copied"),
        ]
    rng = random.Random(0x6D657368)
    for k in range(48):                           # compose_trs: rotations, scales of both signs, translations
        q = [r32(rng.uniform(-1.0, 1.0)) for _ in range(4)]
        s = [r32(rng.choice((-1.0, 1.0)) * 2.0 ** rng.uniform(-6.0, 6.0)) for _ in range(3)]
        t = [r32(rng.uniform(-100.0, 100.0)) for _ in range(3)]
        rows.append(_mesh_row(_mesh_trs(t, q, s), f"compose_trs case {k}"))
    for k in range(48):                           # general matrices, magnitudes up to 2^±40
        spread = 0.0 if k < 24 else 40.0
        m = [r32(rng.uniform(-8.0, 8.0) * 2.0 ** rng.uniform(-spread, spread)) for _ in range(16)]
        rows.append(_mesh_row(m, f"general case {k}"))
    for k in range(8):                            # det(a, a + e, 2a + e + d) = det(a, e, d) = a2·(e × d)_z: small
        a = [float(2 * rng.randrange(2 ** 19, 2 ** 20)), float(2 * rng.randrange(2 ** 19, 2 ** 20)), 2.0]
        e = [float(2 * rng.randrange(-3, 4)), float(2 * rng.randrange(-3, 4)), 0.0]
        d = [float(2 * rng.randrange(-3, 4)), float(2 * rng.randrange(-3, 4)), 0.0]
        if e[0] * d[1] == e[1] * d[0]:
            d[0] += 2.0                           # keep det(a, e, d) nonzero
        b = [x + y for x, y in zip(a, e)]
        c = [x + y + z for x, y, z in zip(a, b, d)]
        rows.append(_mesh_row(_mesh_cols(tuple(a), tuple(b), tuple(c)),
                              f"near-singular case {k}: entries near 2^22, det a small integer (about 2^-21 of "
                              "its terms' sum), entries large"))
    return rows


def check_mesh():
    """Re-derives every `mesh` row (rederive_module) from mesh_reference; returns the failure count."""
    if not os.path.exists(os.path.join(GOLDEN, "mesh.tsv")):
        return 0
    return rederive_module("mesh", "set_model's normal matrix entries at their exact values rounded once (the cofactor "
                           "over det, or the cofactor when |det| ≤ 1e-10f32), the defaults Rust's literals: "
                           "scripts/oracle/validate.py's mesh_reference", mesh_reference, mesh_extra())

# ── post: the CPU half of hdr.rs and postprocess.rs (M8 part a) ──────────────────────────────────────────────────

def post_reference(fn, ins, outs):
    """The correct outputs of one `post` row: BloomUniforms' texel size the exact 1/width and 1/height rounded once (the
    u32 sides exact; ADR 0003), every other field a copy or a literal; with_bloom_intensity IEEE 754's maximum of the
    intensity and +0 (−0 gives +0), NaN and ±∞ giving +0. ColorGrading (Cyrius only, ADR 0002 #91): what the shader reads,
    the hue the exact remainder of the degrees by 360, over 60, rounded once."""
    rd = Rd(ins)
    if fn == "BloomUniforms::new":
        t, sf, it, w, h = rd.g(), rd.g(), rd.g(), rd.i(), rd.i()
        w, h = w & 0xFFFFFFFF, h & 0xFFFFFFFF
        texel = [0.0, 0.0] if w == 0 or h == 0 else [_rn32_q(_Q(1, w)), _rn32_q(_Q(1, h))]
        vals = [t, sf, it, 0.0] + texel + [0.0, 0.0]
    elif fn == "BloomUniforms::default":
        vals = [1.0, 0.5, r32(0.3), 0.0, _rn32_q(_Q(1, 1920)), _rn32_q(_Q(1, 1080)), 0.0, 0.0]
    elif fn == "PostProcessUniforms::default":
        vals = [1.0, 1.0, 0.0, 0.0]
    elif fn == "PostProcessUniforms::new":
        e, m = rd.g(), rd.i()
        vals = [e, 1.0, 0.0, float(m)]
    elif fn == "PostProcessUniforms::with_bloom_intensity":
        x = rd.g()
        vals = [1.0, 1.0, x if (math.isfinite(x) and x > 0) else 0.0, 0.0]
    elif fn in ("SsaoUniforms::new", "SsaoUniforms::default"):
        if fn == "SsaoUniforms::new":
            r, b, it, n = rd.g(), rd.g(), rd.g(), rd.i() & 0xFFFFFFFF
        else:
            r, b, it, n = 0.5, r32(0.025), 1.0, 16
        vals = [r, b, it, _rn32_q(_Q(n))] + _MESH_ID + _MESH_ID
    elif fn == "GpuParticle::default":
        vals = [0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, r32(0.1), 1.0, 1.0, 1.0, 1.0]
    elif fn == "SimParams::default":
        vals = [_rn32_q(_Q(1, 60)), r32(-9.81), r32(0.98), 0.0]   # particle_count 0: its u32 bits are +0's
    elif fn == "ColorGrading::default":
        vals = [0.0, 1.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    elif fn == "ColorGrading::uniforms":
        x, enc = [rd.g() for _ in range(6)], rd.i()
        plain = [0.0, 1.0, 1.0, 0.0, 0.0, 0.0]
        x = [v if math.isfinite(v) else p for v, p in zip(x, plain)]
        x[4] = _rn32_q(_Q(x[4]) % 360 / 60)
        x = [v + 0.0 for v in x]                               # −0 + 0 is +0
        vals = x + [from_bits(1 if x != plain else 0), from_bits(enc)]    # two u32s, by their bits
    else:
        raise ValueError(f"post: {fn}: no reference")
    return f"v:{len(vals)} " + " ".join(_gt(v) for v in vals)


def post_extra():
    """The `post` rows (all emitted, ADR 0003: the module is new at M8): the defaults; BloomUniforms over zero sides, small
    and screen sizes, sides past 2^24 (Rust's `1.0 / width as f32` rounds the width first: 16,777,217 gives 2^-24, the
    correct quotient one ulp below), u32::MAX and a seeded spread; non-finite parameters copied; PostProcessUniforms'
    modes; with_bloom_intensity on its sanitized values; SsaoUniforms' sample counts past 2^24 (the u32 rounded once)."""
    third = r32(0.3)
    rows = [("BloomUniforms::default", "-", "v:8", f"{EMITTED}the default bloom (1920 × 1080)"),
            ("PostProcessUniforms::default", "-", "v:4", f"{EMITTED}the default post-process (Reinhard)")]

    def bloom(t, sf, it, w, h, what):
        rows.append(("BloomUniforms::new", f"{_gt(t)} {_gt(sf)} {_gt(it)} i:{w} i:{h}", "v:8", f"{EMITTED}{what}"))
    bloom(1.0, 0.5, third, 1920, 1080, "Rust's bloom_uniforms_texel_size")
    bloom(0.5, 0.5, 1.0, 0, 0, "Rust's bloom_uniforms_zero_dimensions: no ∞")
    bloom(1.0, 0.5, third, 0, 5, "a zero width: all zero")
    bloom(1.0, 0.5, third, 5, 0, "a zero height: all zero")
    bloom(1.0, 0.5, third, 1, 1, "1 × 1: exactly 1")
    bloom(1.0, 0.5, third, 3, 7, "thirds and sevenths")
    bloom(1.0, 0.5, third, 16, 4096, "powers of two: exact")
    bloom(1.0, 0.5, third, 16777216, 16777217, "2^24 and 2^24 + 1: Rust's cast rounds the second to 2^24 first")
    bloom(1.0, 0.5, third, 33554431, 8388609, "2^25 − 1 and 2^23 + 1")
    bloom(1.0, 0.5, third, 4294967295, 4294967294, "u32::MAX and one below")
    bloom(math.nan, -math.inf, -0.0, 640, 480, "non-finite and −0 parameters copied")
    rng = random.Random(0x8B1)
    for _ in range(40):
        bloom(1.0, 0.5, third, rng.randrange(1, 1 << 32), rng.randrange(1, 1 << rng.randrange(1, 33)), "seeded sides")
    for e, m, what in ((2.0, 1, "Rust's postprocess_uniforms_aces"), (1.0, 0, "Reinhard"), (0.5, 1, "ACES, half exposure"),
                       (math.inf, 0, "an infinite exposure copied")):
        rows.append(("PostProcessUniforms::new", f"{_gt(e)} i:{m}", "v:4", f"{EMITTED}{what}"))
    rows.append(("ColorGrading::default", "-", "v:8", f"{EMITTED}the grading that changes nothing"))
    for x, enc, what in (
            ((0, 1, 1, 0, 0, 0), 0, "neutral: nothing changes"), ((0, 1, 1, 0, 0, 0), 1, "neutral, an sRGB target"),
            ((0.25, 1.5, 0.5, -0.5, 90, 0.75), 0, "all six: the hue 1.5 sixths of a turn"),
            ((-0.0, 1, 1, -0.0, -0.0, -0.0), 0, "−0 is neutral, and +0 for the shader"),
            ((math.nan, math.nan, math.inf, -math.inf, math.inf, math.nan), 1, "not finite: the neutral ones"),
            ((0, 1, 1, 0, math.nan, 0.5), 0, "only the vignette"), ((0, 1, 1, 0, 720, 0), 0, "two whole turns: none"),
            ((0, 1, 1, 0, -360, 0), 0, "a whole turn back: none"), ((0, 1, 1, 0, -90, 0), 0, "a quarter back: 4.5"),
            ((0, 1, 1, 0, from_bits(0x80000001), 0), 0, "the least turn back: 6 after rounding"),
            ((0, 1, 1, 0, from_bits(1), 0), 0, "the least turn: 0 after rounding"),
            ((0, 1, 1, 0, from_bits(0x7F7FFFFF), 0), 0, "f32::MAX degrees, the exact remainder"),
            ((0, 1, 1, 0, from_bits(0xFF7FFFFF), 0), 0, "f32::MIN degrees"),
            ((0, 1, 1, 0, from_bits(0x43B3FFFF), 0), 0, "an ulp below a whole turn"),
            ((0, 1, 1, 0, from_bits(0xC3B40001), 0), 0, "an ulp past a whole turn back"),
            ((0, from_bits(0x3F800001), 1, 0, 0, 0), 0, "an ulp of contrast is a change")):
        rows.append(("ColorGrading::uniforms", " ".join(_gt(float(v)) for v in x) + f" i:{enc}", "v:8", f"{EMITTED}{what}"))
    rng = random.Random(0x91)
    for _ in range(40):
        deg = r32(rng.uniform(-1, 1) * 10.0 ** rng.randrange(-3, 8))
        rows.append(("ColorGrading::uniforms", " ".join(_gt(v) for v in (0.0, 1.0, 1.0, 0.0, deg, 0.0)) + " i:0", "v:8",
                     f"{EMITTED}a seeded turn"))
    rows.append(("SsaoUniforms::default", "-", "v:36", f"{EMITTED}the default SSAO (radius ½, 16 samples)"))
    rows.append(("GpuParticle::default", "-", "v:12", f"{EMITTED}the default particle (alive, white, size 0.1)"))
    rows.append(("SimParams::default", "-", "v:4", f"{EMITTED}the default step: 1/60 rounded once, −9.81, 0.98, no count"))
    for r, b, it, n, what in ((1.0, r32(0.01), 2.0, 32, "Rust's ssao_uniforms_new"), (0.5, r32(0.025), 1.0, 0, "no samples"),
                              (2.0, 0.0, 0.5, 16777217, "2^24 + 1 samples: rounds to 2^24"),
                              (1.0, 0.0, 1.0, 16777219, "2^24 + 3: rounds to 2^24 + 4"),
                              (1.0, 0.0, 1.0, 4294967295, "u32::MAX: 2^32"),
                              (math.nan, -0.0, math.inf, 7, "non-finite and −0 parameters copied")):
        rows.append(("SsaoUniforms::new", f"{_gt(r)} {_gt(b)} {_gt(it)} i:{n}", "v:36", f"{EMITTED}{what}"))
    for x, what in ((0.75, "Rust's 0.75"), (-1.0, "negative: 0"), (math.nan, "NaN: 0"), (math.inf, "+∞: 0"),
                    (-math.inf, "−∞: 0"), (-0.0, "−0: +0"), (0.0, "+0"), (from_bits(1), "the least subnormal"),
                    (from_bits(0x7F7FFFFF), "f32::MAX"), (1.0, "1")):
        rows.append(("PostProcessUniforms::with_bloom_intensity", _gt(x), "v:4", f"{EMITTED}{what}"))
    return rows


def check_post():
    """Re-derives every `post` row (rederive_module) from post_reference; returns the failure count."""
    if not os.path.exists(os.path.join(GOLDEN, "post.tsv")):
        return 0
    return rederive_module("post", "BloomUniforms' texel size the exact 1/width and 1/height rounded once, SsaoUniforms' "
                           "sample count the u32 rounded once, every other field a copy, a literal or IEEE 754's "
                           "maximum: scripts/oracle/validate.py's post_reference",
                           post_reference, post_extra())


# ── window: WindowConfig (M9 part a) ─────────────────────────────────────────────────────────────────────────────

def _wc_tokens(w, h, title, vsync, resizable):
    return f"v:5 i:{w} i:{h} {s_token(title)} i:{vsync} i:{resizable}"


def window_reference(fn, ins, outs):
    """The correct outputs of one `window` row: the defaults and `new` as declared (the title's bytes copied); the
    aspect ratio the exact quotient of the two u32 sides rounded once to f32 (ADR 0003, as BloomUniforms' texel size),
    1.0 for a zero height; the present mode AutoVsync for vsync, else AutoNoVsync."""
    t = [] if ins == "-" else ins.split(" ")
    if fn == "WindowConfig::default":
        return _wc_tokens(1280, 720, b"Soorat", 1, 1)
    if fn == "WindowConfig::new":
        return _wc_tokens(int(t[1][2:]) & 0xFFFFFFFF, int(t[2][2:]) & 0xFFFFFFFF, s_bytes(t[0]), 1, 1)
    if fn == "WindowConfig::aspect_ratio":
        w, h = int(t[0][2:]) & 0xFFFFFFFF, int(t[1][2:]) & 0xFFFFFFFF
        return _gt(1.0 if h == 0 else _rn32_q(_Q(w, h)))
    if fn == "WindowConfig::present_mode":
        return "e:PresentMode.AutoVsync" if int(t[0][2:]) != 0 else "e:PresentMode.AutoNoVsync"
    raise ValueError(f"window: {fn}: no reference")


def _rust_aspect(w, h):
    """Rust 1.2.0's `width as f32 / height as f32`: each side rounded to f32, then the quotient rounded."""
    return 1.0 if h == 0 else _rn32_q(_Q(int_to_f32(w)) / _Q(int_to_f32(h)))


def window_extra():
    """The `window` rows (all emitted: the module is new at M9): the defaults; `new` over Rust's tests' titles and sizes,
    an empty title, escapes and non-ASCII bytes, the u32 edges; the aspect ratio on Rust's tests' sizes, zero sides,
    sides past 2^24 (where Rust's cast rounds a side first, and a seeded search finds quotients it gets wrong) and a
    seeded spread; the present mode both ways."""
    rows = [("WindowConfig::default", "-", "v:5", f"{EMITTED}the defaults: 1280 × 720, \"Soorat\", vsync, resizable")]
    for title, w, h, what in ((b"My Game", 1920, 1080, "Rust's window_config_new"),
                              (b"Test Window", 800, 600, "Rust's window_config_integration"),
                              (b"Square", 100, 100, "Rust's aspect_ratio's square"), (b"Zero", 100, 0, "a zero height"),
                              (b"", 0, 0, "an empty title, zero sides"),
                              (b"a\"b\\c\x09\xc3\xa9\xf0\x9f\x98\x80", 4294967295, 4294967295,
                               "a quote, a backslash, a tab, \u00e9 and an emoji; u32::MAX sides")):
        rows.append(("WindowConfig::new", f"{s_token(title)} i:{w} i:{h}", "v:5", f"{EMITTED}{what}"))

    def aspect(w, h, what):
        rows.append(("WindowConfig::aspect_ratio", f"i:{w} i:{h}", "g:", f"{EMITTED}{what}"))
    aspect(1280, 720, "Rust's aspect_ratio: 16/9 rounded once")
    aspect(100, 100, "a square: 1")
    aspect(100, 0, "Rust's aspect_ratio_zero_height: 1.0")
    aspect(0, 0, "both zero: 1.0 (the height is checked)")
    aspect(0, 100, "a zero width: +0")
    aspect(800, 600, "Rust's window_config_integration: 4/3")
    aspect(1920, 1080, "1080p: 16/9")
    aspect(4294967295, 1, "u32::MAX / 1: 2^32 rounded once")
    aspect(1, 4294967295, "1 / u32::MAX")
    aspect(4294967295, 4294967294, "u32::MAX / (u32::MAX − 1)")
    rng = random.Random(0x5E9)
    found = 0
    while found < 6:
        w, h = rng.randrange(1 << 24, 1 << 32), rng.randrange(1, 1 << 32)
        if _rust_aspect(w, h) != _rn32_q(_Q(w, h)):
            aspect(w, h, "past 2^24: Rust's cast rounds a side first, an ulp off; the exact quotient rounded once")
            found += 1
    for _ in range(30):
        aspect(rng.randrange(0, 1 << 32), rng.randrange(1, 1 << 32), "seeded sides")
    for v, what in ((1, "vsync: AutoVsync"), (0, "no vsync: AutoNoVsync")):
        rows.append(("WindowConfig::present_mode", f"i:{v}", "e:", f"{EMITTED}{what}"))
    return rows


def check_window():
    """Re-derives every `window` row (rederive_module) from window_reference; returns the failure count."""
    if not os.path.exists(os.path.join(GOLDEN, "window.tsv")):
        return 0
    return rederive_module("window", "WindowConfig's defaults and new as declared; the aspect ratio the exact quotient "
                           "of the u32 sides rounded once to f32, 1.0 for a zero height; the present mode from vsync: "
                           "scripts/oracle/validate.py's window_reference", window_reference, window_extra())


# ── tables: f16 (Python's IEEE half) and sRGB (powf correctly rounded, ADR 0002 #16) ──

def f16_to_f32_ref(h):
    """IEEE binary16 → binary32: struct's `e` for every finite or infinite half; a NaN's bits kept (sign, payload)."""
    if (h >> 10) & 0x1F == 0x1F and h & 0x3FF:
        return from_bits(((h & 0x8000) << 16) | 0x7F800000 | ((h & 0x3FF) << 13))
    return struct.unpack("<e", struct.pack("<H", h))[0]


def f32_to_f16_ref(x):
    """IEEE binary32 → binary16, round to nearest even, overflow → ±inf, a NaN → the quiet NaN 0x7e00 (sign kept)."""
    if math.isnan(x):
        return (0x8000 if math.copysign(1.0, x) < 0 else 0) | 0x7E00
    try:
        return struct.unpack("<H", struct.pack("<e", x))[0]
    except OverflowError:
        return (0x8000 if x < 0 else 0) | 0x7C00


SRGB_KNEE = from_bits(0x3D25AEE6)       # 0.040_45f32
SRGB_12_92 = from_bits(0x414EB852)
SRGB_0_055 = from_bits(0x3D6147AE)
SRGB_1_055 = from_bits(0x3F870A3D)
SRGB_2_4 = from_bits(0x4019999A)
SRGB_INV_2_4 = from_bits(0x3ED55555)    # 1.0f32 / 2.4f32, folded in f32
SRGB_LKNEE = from_bits(0x3B4D2E1C)      # 0.003_130_8f32


def powf_cr(b, e):
    """The correctly rounded f32 pow of two f32s (glibc's f64 pow, correctly rounded, rounded once)."""
    try:
        return r32(math.pow(b, e))
    except (ValueError, OverflowError):
        return math.nan if b < 0 else math.inf


def ulp_step(x, k):
    return from_bits((bits(x) + k) & 0xFFFFFFFF) if not math.isnan(x) else x


def srgb_decode(c, pw=powf_cr):
    if c <= SRGB_KNEE:
        return r32(c / SRGB_12_92)
    return pw(r32(r32(c + SRGB_0_055) / SRGB_1_055), SRGB_2_4)


def srgb_encode(l, pw=powf_cr):
    if l <= SRGB_LKNEE:
        return r32(l * SRGB_12_92)
    return r32(r32(SRGB_1_055 * pw(l, SRGB_INV_2_4)) - SRGB_0_055)


# ── tables: the correctness reference (ADR 0003) ─────────────────────────────────────
# sRGB (IEC 61966-2-1) with the standard's exact constants: knees 0.04045 and 0.0031308, slope 12.92, offset 0.055,
# scale 1.055, exponents 12/5 (2.4) and 5/12 (1/2.4). Rust uses their f32 approximations, and `1.0 / 2.4` in f32. A
# power is rounded with no floating point at all. v = A^(12/5) is above a midpoint m exactly when A^12 > m^5, and
# 1.055·l^(5/12) − 0.055 is above m exactly when l^5 > ((m + 0.055) / 1.055)^12. A float estimate only picks the first
# candidate, which those integer comparisons then confirm or step. The decode table's byte b is exactly b / 255. f16
# is IEEE 754 binary16 with round to nearest even. A NaN narrows to the quiet NaN with its sign, as the function
# defines it (IEEE 754 only recommends keeping the payload).

SRGB_KNEE = _Q(4045, 100000)
SRGB_LKNEE = _Q(31308, 10 ** 7)
SRGB_SLOPE = _Q(1292, 100)
SRGB_A = _Q(55, 1000)
SRGB_B = _Q(1055, 1000)
F32_OVER = _Q(2) ** 128 - _Q(2) ** 103   # the least magnitude that rounds to an f32 infinity (a tie, to even)


def _round_by_cmp(cmp, est):
    """The f32 nearest a positive value v given only cmp(m) = sign(v − m) for rationals m, from a float estimate est
    of v: step to the neighbour while v lies beyond a midpoint; ties to even; v ≥ F32_OVER gives +inf."""
    if cmp(F32_OVER) >= 0:
        return math.inf
    r = r32(min(est, float(from_bits(0x7F7FFFFF)))) if est == est else 1.0
    if r <= 0:
        r = from_bits(1)
    while True:
        up = _next32(r)
        hi = F32_OVER if bits(r) == 0x7F7FFFFF else (_Q(r) + _Q(up)) / 2
        s = cmp(hi)
        if s > 0:
            r = up
            continue
        if s == 0:
            return r if bits(r) % 2 == 0 else up
        dn = _next32(r, -1)
        lo = (_Q(dn) + _Q(r)) / 2
        s = cmp(lo)
        if s < 0:
            r = dn
            continue
        if s == 0:
            return r if bits(r) % 2 == 0 else dn
        return r


def _sgn(a, b):
    return (a > b) - (a < b)


def srgb_eotf_q(c):
    """The sRGB decode of the exact value c (a Fraction), correctly rounded to f32."""
    if c <= SRGB_KNEE:
        z = c / SRGB_SLOPE
        return _out((z, 1 if z < 0 else 0))
    a = (c + SRGB_A) / SRGB_B
    a12 = a ** 12
    return _round_by_cmp(lambda m: _sgn(a12, m ** 5), float(a) ** 2.4 if float(a) < 1e16 else math.inf)


def srgb_to_linear_ref(c):
    if math.isnan(c):
        return math.nan
    if math.isinf(c):
        return c                                          # +inf: (inf + 0.055)^2.4; -inf: -inf / 12.92
    if c == 0.0:
        return c                                          # ±0 / 12.92
    return srgb_eotf_q(_Q(c))


def linear_to_srgb_ref(l):
    if math.isnan(l):
        return math.nan
    if math.isinf(l):
        return l                                          # +inf: 1.055·inf − 0.055; -inf: -inf · 12.92
    if l == 0.0:
        return l
    lq = _Q(l)
    if lq <= SRGB_LKNEE:
        z = lq * SRGB_SLOPE
        return _out((z, 1 if z < 0 else 0))
    l5 = lq ** 5

    def cmp(m):
        bq = (m + SRGB_A) / SRGB_B
        return 1 if bq <= 0 else _sgn(l5, bq ** 12)

    return _round_by_cmp(cmp, 1.055 * l ** (5 / 12) - 0.055)


def srgb8_table_ref():
    return [srgb_eotf_q(_Q(b, 255)) if b else 0.0 for b in range(256)]


def f16_to_f32_ref_exact(h):
    s, e, m = h >> 15, (h >> 10) & 0x1F, h & 0x3FF
    if e == 31:
        v = math.inf if m == 0 else math.nan
    else:
        v = float(_Q(m, 2 ** 24) if e == 0 else _Q(1024 + m) * _Q(2) ** (e - 25))
    return -v if s and not math.isnan(v) else v


def f32_to_f16_ref_exact(x):
    sign = 0x8000 if math.copysign(1.0, x) < 0 else 0
    if math.isnan(x):
        return sign | 0x7E00
    if abs(x) == math.inf:
        return sign | 0x7C00
    return f16_round_q(_Q(abs(x)), sign)


def f16_round_q(q, sign):
    """The binary16 of the exact q ≥ 0 with the sign bit `sign` (0 or 0x8000), ties to even; at or past 65520 (65504
    plus half its ulp) ∞."""
    if q >= _Q(65520):
        return sign | 0x7C00
    e = -14
    while e < 15 and q >= _Q(2) ** (e + 1):
        e += 1
    quantum = _Q(2) ** (e - 10)                          # binade e's ulp; the subnormals share 2^-24
    k, rem = divmod(q, quantum)
    k = int(k)
    if rem * 2 > quantum or (rem * 2 == quantum and k & 1):
        k += 1
    # k counts quanta of binade e: re-encode (a carry to 2^11 moves to the next binade, up to inf)
    if e == -14 and k < 1024:
        return sign | k
    if k == 2048:
        e, k = e + 1, 1024
    if e > 15:
        return sign | 0x7C00
    return sign | ((e + 15) << 10) | (k - 1024)


def tables_reference(fn, ins, outs):
    if fn == "f16_to_f32":
        # A NaN keeps its sign and payload, and a signalling one comes back quiet (IEEE 754-2019 §6.2: a conversion
        # delivers a quiet NaN).
        hs = i_values(ins)
        vals = iter([f16_to_f32_ref_exact(h) for h in hs])
        nan_bits = iter([((h >> 15) << 31) | 0x7FC00000 | ((h & 0x3FF) << 13) for h in hs])
        out = []
        for tok in outs.split(" "):
            if tok.startswith("g:"):
                v, nb = next(vals), next(nan_bits)
                out.append("g:%08x" % (nb if math.isnan(v) else bits(v)))
            else:
                out.append(tok)
        return " ".join(out)
    if fn == "f32_to_f16":
        # A NaN comes back quiet, with its sign and as much of its payload as binary16 holds (IEEE 754-2019 §6.2.3).
        words = [int(t[2:], 16) for t in ins.split(" ") if t.startswith("g:")]
        hs = [((w >> 16) & 0x8000) | 0x7E00 | ((w >> 13) & 0x3FF) if w & 0x7FFFFFFF > 0x7F800000
              else f32_to_f16_ref_exact(v) for w, v in zip(words, g_values(ins))]
        return ("v:64 " if outs.startswith("v:64") else "") + " ".join(f"i:{h}" for h in hs)
    if fn == "srgb_to_linear":
        return g_tokens(outs, [srgb_to_linear_ref(v) for v in g_values(ins)])
    if fn == "linear_to_srgb":
        return g_tokens(outs, [linear_to_srgb_ref(v) for v in g_values(ins)])
    if fn == "srgb8_decode_table":
        return g_tokens(outs, srgb8_table_ref())
    raise KeyError(fn)


# The f32 arguments where narrowing src/tables.cyr's f64 sRGB power gives the wrong f32 (probe P14 over every f32,
# settled by scripts/probes/math/p14_check.py): (argument bits, correct result bits). The port's _SR_SRGB_EXC_* hold
# the same pairs.
P14_SRGB_DEC_EXC = [
    (0x501617DA, 0x673D7BE3), (0x529E6CA9, 0x6D57B6EE), (0x53128C6A, 0x6E6C1675), (0x535C60DB, 0x6F1D21B1),
    (0x591339E9, 0x7CCFD097)]
P14_SRGB_ENC_EXC = [
    (0x5122829B, 0x46DF7D7E), (0x5292D01B, 0x477EC313), (0x5A6C52FA, 0x4AB8B76F), (0x632181AE, 0x4E5EEA1D),
    (0x6A57CBDD, 0x516014D6), (0x7320DE3D, 0x550C321E), (0x737FD37C, 0x552A1771), (0x7677FD72, 0x566D72AA),
    (0x7B295078, 0x586357CB), (0x7C77FD72, 0x58ED72AA)]


def tables_extra_rows():
    """Emitted `tables` rows (ADR 0003): P14's exceptions; the decode's f32 overflow edge (the arguments around
    1.055·F32_OVER^(5/12) − 0.055); the largest f32, 1, the least subnormal, negative values, both zeros and
    infinities, and NaN, through both curves."""
    out = []
    dec = [from_bits(b) for b, _r in P14_SRGB_DEC_EXC]
    enc = [from_bits(b) for b, _r in P14_SRGB_ENC_EXC]
    edge = r32(float(SRGB_B) * float(F32_OVER) ** (5 / 12) - float(SRGB_A))
    dec += [_next32(edge, k) for k in range(-3, 4)]
    for v in (from_bits(0x7F7FFFFF), 1.0, from_bits(1), -from_bits(1), -1.0, -1.0e30, 0.0, -0.0, math.inf, -math.inf,
              math.nan):
        dec.append(v)
        enc.append(v)
    for fn, vals in (("srgb_to_linear", dec), ("linear_to_srgb", enc)):
        for v in vals:
            out.append((fn, _gt(v), "g:00000000", f"{EMITTED}{'c' if fn == 'srgb_to_linear' else 'l'} {v!r}"))
    return out


def check_tables_ref():
    """tests/golden/tables.tsv against tables_reference (rederive_module); tables.cr.tsv is folded in."""
    return rederive_module(
        "tables", "IEEE 754 binary16 conversions, round to nearest even; the sRGB curves (IEC 61966-2-1) with the "
        "standard's exact constants, correctly rounded to f32; the decode table at each byte's exact b / 255. By "
        "scripts/oracle/validate.py's tables_reference", tables_reference, tables_extra_rows())


# ── color_optics: Color ⇄ prakash, the correct value (ADR 0003) ────────────────────────────────────────────────────
#
# Rust 1.2.0's `optics` functions pass prakash's f64 `Rgb` through `Color::from_prakash`, which clamps each channel to
# [0, 1] (Rust's f64::clamp: NaN and -0 kept) and narrows it to f32. The correct value is from_prakash applied to
# prakash's correct result (ADR 0003, the composition rule): each channel's exact value rounded once to f64, then
# clamped and narrowed (ties to even). Rounding the exact value once to f32 gives the same output on every recorded
# row; the two differ only within half an f64 ulp of an f32 midpoint, where emitted rows test the rule.
# - color_temperature_to_rgb is Tanner Helland's fit with his published coefficients, as exact decimals, at
#   t = kelvin / 100 exactly, clamped to [10, 400] (prakash's range). Rust prakash 1.2.0 writes the green exponent
#   above t = 66 as -0.07551484937, where the fit has -0.0755148492, as prakash has since 2.16.0.
# - wavelength_to_rgb is prakash's piecewise-linear approximation, with its intensity fall-off below 420 nm and above
#   700 nm, evaluated exactly (0.3 and 0.7 as exact decimals); None outside 380-780 nm, NaN included.
# - The fit's pow and ln are evaluated in decimal, at a precision raised until both roundings are decided.

TH_RED = ("329.698727446", "-0.1332047592")
TH_GREEN_LO = ("99.4708025861", "161.1195681661")
TH_GREEN_HI = ("288.1221695283", "-0.0755148492")
TH_BLUE = ("138.5177312231", "305.0447927307")


def clamp64(x, lo, hi):
    """Rust's f64::clamp: lo when x < lo, hi when x > hi, else x (NaN and -0 kept)."""
    if x < lo:
        return lo
    if x > hi:
        return hi
    return x


def f64_tok_values(tokens):
    return [struct.unpack("<d", struct.pack("<Q", b))[0] for b in f64_bits_tokens(tokens)]


def _rn32_q(q):
    """A Fraction rounded once to f32 (ties to even)."""
    return _out((q, 1 if q < 0 else 0))


def _f64t(x):
    return "f:%016x" % struct.unpack("<Q", struct.pack("<d", x))[0]


def _bits64(x):
    return struct.unpack("<Q", struct.pack("<d", x))[0]


def _nextf(x, k):
    """The f64 k steps from x."""
    for _ in range(abs(k)):
        x = math.nextafter(x, math.inf if k > 0 else -math.inf)
    return x


def _th_fit_dec(kind, t, green_exp):
    """Tanner Helland's channel `kind` (r, g_lo, g_hi, b) at the Decimal t, in 0..255 units before its clamp, in the
    current decimal context."""
    D = decimal.Decimal
    if kind == "r":
        return D(TH_RED[0]) * (D(TH_RED[1]) * (t - 60).ln()).exp()
    if kind == "g_hi":
        return D(TH_GREEN_HI[0]) * (D(green_exp) * (t - 60).ln()).exp()
    c1, c0 = TH_GREEN_LO if kind == "g_lo" else TH_BLUE
    return D(c1) * (t if kind == "g_lo" else t - 10).ln() - D(c0)


def _th_fit(kind, t, prec, green_exp):
    """(value, error bound) of _th_fit_dec at the exact t (a Fraction), as Fractions, in decimal at prec digits. Its ln
    and exp are correctly rounded, so its five roundings stay far inside the bound."""
    D = decimal.Decimal
    with decimal.localcontext() as ctx:
        ctx.prec = prec
        v = _Q(_th_fit_dec(kind, D(t.numerator) / D(t.denominator), green_exp))
    return v, (abs(v) + 1200) * _Q(10) ** (6 - prec)


def _th_channel(kind, t, green_exp):
    """The channel's exact value after its clamp, over 255: 0 or 1 beyond a clamp bound, else a Fraction inside an
    interval narrow enough that its f64 and f32 roundings are decided."""
    prec = 60
    while True:
        v, err = _th_fit(kind, t, prec, green_exp)
        if v + err < 0:
            return _Q(0)
        if v - err > 255:
            return _Q(1)
        if v - err > 0 and v + err < 255:
            lo, hi = (v - err) / 255, (v + err) / 255
            if float(lo) == float(hi) and _rn32_q(lo) == _rn32_q(hi):
                return v / 255
        prec += 40


def _th_t(kelvin):
    """t = kelvin / 100 exactly, clamped to [10, 400]; None for a NaN."""
    if math.isnan(kelvin):
        return None
    t = _Q(kelvin) / 100 if math.isfinite(kelvin) else _Q(400 if kelvin > 0 else 10)
    return min(max(t, _Q(10)), _Q(400))


def temperature_exact(kelvin, green_exp=TH_GREEN_HI[1]):
    """Tanner Helland's r, g, b at kelvin, each the exact value over 255 after its clamp (Fractions); None for a NaN,
    where every branch test fails and each channel is NaN."""
    t = _th_t(kelvin)
    if t is None:
        return None
    r = _Q(1) if t <= 66 else _th_channel("r", t, green_exp)
    g = _th_channel("g_lo", t, green_exp) if t <= 66 else _th_channel("g_hi", t, green_exp)
    b = _Q(1) if t >= 66 else (_Q(0) if t <= 19 else _th_channel("b", t, green_exp))
    return [r, g, b]


def _wl_factor(x):
    """The intensity fall-off at the exact x nm: (7x - 2540) / 400 below 420, (5700 - 7x) / 800 above 700."""
    if x < 420:
        return _Q(3, 10) + _Q(7, 10) * (x - 380) / 40
    if x > 700:
        return _Q(3, 10) + _Q(7, 10) * (780 - x) / 80
    return _Q(1)


def wavelength_exact(w):
    """prakash's wavelength_to_rgb at w nm, exactly (Fractions); None outside 380-780 nm, NaN included."""
    if not (380.0 <= w <= 780.0):
        return None
    x = _Q(w)
    if x < 440:
        c = [(440 - x) / 60, _Q(0), _Q(1)]
    elif x < 490:
        c = [_Q(0), (x - 440) / 50, _Q(1)]
    elif x < 510:
        c = [_Q(0), _Q(1), (510 - x) / 20]
    elif x < 580:
        c = [(x - 510) / 70, _Q(1), _Q(0)]
    elif x < 645:
        c = [_Q(1), (645 - x) / 65, _Q(0)]
    else:
        c = [_Q(1), _Q(0), _Q(0)]
    f = _wl_factor(x)
    return [v * f for v in c]


def _co_rgba(vals):
    return "v:4 " + " ".join(_gt(v) for v in vals)


def color_optics_reference(fn, ins):
    """The correct outputs of a color_optics row, as tokens."""
    if fn == "Color::from_prakash":
        return _co_rgba([r32(clamp64(c, 0.0, 1.0)) for c in f64_tok_values(ins)] + g_values(ins))
    if fn == "Color::to_prakash":
        return " ".join(_f64t(v) for v in g_values(ins)[0:3])
    x = f64_tok_values(ins)[0]
    if fn == "Color::from_temperature":
        e = temperature_exact(x)
        return _co_rgba(([math.nan] * 3 if e is None else [r32(float(c)) for c in e]) + [1.0])
    if fn == "Color::from_wavelength":
        e = wavelength_exact(x)
        return "n:" if e is None else _co_rgba([r32(float(c)) for c in e] + [1.0])
    raise KeyError(fn)


_TH_RANGES = {"r": (68, 400), "g_lo": (10, 65), "g_hi": (67, 400), "b": (20, 65)}


def _th_solve(kind, m, t0):
    """The t (a Decimal) where the fit's channel over 255 equals m (a Fraction), by Newton's method from t0."""
    D = decimal.Decimal
    with decimal.localcontext() as ctx:
        ctx.prec = 60
        t = D(t0.numerator) / D(t0.denominator)
        mm = D(m.numerator) / D(m.denominator)
        for _ in range(100):
            v = _th_fit_dec(kind, t, TH_GREEN_HI[1]) / 255
            if kind in ("r", "g_hi"):
                dv = v * D((TH_RED if kind == "r" else TH_GREEN_HI)[1]) / (t - 60)
            else:
                dv = D((TH_GREEN_LO if kind == "g_lo" else TH_BLUE)[0]) / (255 * (t if kind == "g_lo" else t - 10))
            step = (v - mm) / dv
            t -= step
            if abs(step) < D(10) ** -45:
                break
        return float(t * 100)


_TIE_NOTE = {"lo": "within half an f64 ulp of an f32 midpoint, the even f32 below it",
             "hi": "within half an f64 ulp of an f32 midpoint, the even f32 above it",
             "off": "between 1/2 and 3/2 f64 ulp from an f32 midpoint"}


def _near_tie_picks(cands, c):
    """From (input, exact value) candidates around the f32 midpoint m above the f32 c: 'lo' or 'hi' (which neighbour
    of m is even) for the nearest when it lies within half an f64 ulp of m, and 'off' for one between 3/5 and 7/5."""
    m = (_Q(c) + _Q(_next32(c))) / 2
    u = _Q(math.ulp(float(m)))
    out = {}
    x, v = min(cands, key=lambda cv: abs(cv[1] - m))
    if 0 < abs(v - m) < u / 2:
        out["lo" if bits(c) % 2 == 0 else "hi"] = x
    for x, v in cands:
        if _Q(3, 5) * u < abs(v - m) < _Q(7, 5) * u:
            out["off"] = x
            break
    return out


def _th_near_ties(rnd):
    """Emitted kelvins at f32 midpoints of each fit branch: two within half an f64 ulp of one (prakash's correct f64 is
    the midpoint, so from_prakash ties to even: below, then above) and one between 1/2 and 3/2 ulp."""
    rows = []
    for kind, (lo, hi) in _TH_RANGES.items():
        got = {}
        while len(got) < 3:
            t0 = _Q(lo) + (_Q(hi) - _Q(lo)) * _Q(rnd.random())
            c = r32(float(_th_channel(kind, t0, TH_GREEN_HI[1])))
            m = (_Q(c) + _Q(_next32(c))) / 2
            k0 = _th_solve(kind, m, t0)
            cands = []
            for j in range(-12, 13):
                k = _nextf(k0, j)
                cands.append((k, _th_fit(kind, _Q(k) / 100, 60, TH_GREEN_HI[1])[0] / 255))
            for key, k in _near_tie_picks(cands, c).items():
                got.setdefault(key, k)
        for key in ("lo", "hi", "off"):
            k = got[key]
            rows.append(("Color::from_temperature", _f64t(k), "", f"{EMITTED}{k!r} K: {kind} {_TIE_NOTE[key]}"))
    return rows


# The channels that are linear in w where prakash's arithmetic is exact, and the two fall-off products that are linear:
# (channel, w from the channel's value m, the open w range). At w(m) for an f32 midpoint m the exact value is m.
_WL_LINEAR = [
    (0, lambda m: 440 - 60 * m, (420, 440)),
    (1, lambda m: 440 + 50 * m, (440, 490)),
    (2, lambda m: 510 - 20 * m, (490, 510)),
    (0, lambda m: 510 + 70 * m, (510, 580)),
    (1, lambda m: 645 - 65 * m, (580, 645)),
    (2, lambda m: (2540 + 400 * m) / 7, (380, 420)),     # b · fall-off = (7w - 2540) / 400
    (0, lambda m: (5700 - 800 * m) / 7, (700, 780)),     # r · fall-off = (5700 - 7w) / 800
]


def _wl_ties(rnd):
    """Emitted wavelengths whose exact channel is an f32 midpoint (so from_prakash ties to even, below and above), on
    each linear piece; and near-ties of the one quadratic piece, r · fall-off below 420 nm."""
    rows = []
    for ch, wof, (lo, hi) in _WL_LINEAR:
        got = {}
        while len(got) < 2:
            w0 = lo + (hi - lo) * rnd.random()
            c = r32(float(wavelength_exact(w0)[ch]))
            m = (_Q(c) + _Q(_next32(c))) / 2
            w = wof(m)
            if w.denominator & (w.denominator - 1) or _Q(float(w)) != w or not lo < w < hi:
                continue
            assert wavelength_exact(float(w))[ch] == m
            got.setdefault("lo" if bits(c) % 2 == 0 else "hi", float(w))
        for key in ("lo", "hi"):
            w = got[key]
            rows.append(("Color::from_wavelength", _f64t(w), "",
                         f"{EMITTED}{w!r} nm: channel {ch} at an f32 midpoint, the even f32 {'below' if key == 'lo' else 'above'} it"))
    got = {}
    D = decimal.Decimal
    while len(got) < 3:
        w0 = 380 + 40 * rnd.random()
        c = r32(float(wavelength_exact(w0)[0]))
        m = (_Q(c) + _Q(_next32(c))) / 2
        with decimal.localcontext() as ctx:         # 7w^2 - 5620w + (1117600 + 24000m) = 0, on w0's side of 2810/7
            ctx.prec = 60
            disc = D(5620) ** 2 - 28 * (D(1117600) + D(24000) * D(m.numerator) / D(m.denominator))
            if disc < 0:
                continue
            wk = float((D(5620) + (disc.sqrt() if w0 * 7 > 2810 else -disc.sqrt())) / 14)
        cands = [(x, wavelength_exact(x)[0]) for x in (_nextf(wk, j) for j in range(-12, 13)) if 380 <= x < 420]
        for key, x in _near_tie_picks(cands, c).items():
            got.setdefault(key, x)
    for key in ("lo", "hi", "off"):
        w = got[key]
        rows.append(("Color::from_wavelength", _f64t(w), "", f"{EMITTED}{w!r} nm: r {_TIE_NOTE[key]}"))
    return rows


def color_optics_extra_rows():
    """Emitted `color_optics` rows (ADR 0003): from_prakash at f32 midpoints (ties to even both ways), just past one,
    the f32 subnormal ties, f64 subnormals and the clamp's edges; the f64 neighbours of every branch and clamp edge of
    both conversions; and the near-ties of _th_near_ties and _wl_ties."""
    out = []
    for i, (rgb, a) in enumerate((((1 - 2.0 ** -25, 0.5 + 2.0 ** -25, 0.5 + 3 * 2.0 ** -25), 0x3E800000),
                                  ((math.nextafter(0.5 + 3 * 2.0 ** -25, 1.0), 2.0 ** -150, 3 * 2.0 ** -150), 1),
                                  ((1 + 2.0 ** -52, 5e-324, -5e-324), 0x3F800000))):
        out.append(("Color::from_prakash", " ".join(_f64t(v) for v in rgb) + " g:%08x" % a, "",
                    f"{EMITTED}f32 midpoints and edges {i}"))
    for k0 in (1000.0, 1900.0, 6600.0, 40000.0):
        for d in (-1, 1):
            k = _nextf(k0, d)
            out.append(("Color::from_temperature", _f64t(k), "", f"{EMITTED}{k!r} K: next to {k0:g} K"))
    for w0 in (380.0, 420.0, 440.0, 490.0, 510.0, 580.0, 645.0, 700.0, 780.0):
        for d in (-1, 1):
            w = _nextf(w0, d)
            out.append(("Color::from_wavelength", _f64t(w), "", f"{EMITTED}{w!r} nm: next to {w0:g} nm"))
    rnd = __import__("random").Random(20261119)
    return out + _th_near_ties(rnd) + _wl_ties(rnd)


def _co_derive(fn, ins, _outs):
    return color_optics_reference(fn, ins)


def check_color_optics():
    """tests/golden/color_optics.tsv against color_optics_reference (rederive_module). Also reports where rounding the
    exact value once to f32 differs from the composition rule."""
    failures = rederive_module(
        "color_optics", "Color::from_prakash of prakash's correct Rgb: each channel's exact value (Tanner Helland's "
        "fit with his published coefficients; prakash's piecewise-linear wavelength approximation) rounded once to "
        "f64, clamped and narrowed to f32 (ties to even), by scripts/oracle/validate.py's color_optics_reference",
        _co_derive, color_optics_extra_rows())
    _, body = rows(os.path.join(GOLDEN, "color_optics.tsv"))
    once, rec_once = 0, 0
    for fn, _cls, ins, _outs, note in body:
        if fn not in ("Color::from_temperature", "Color::from_wavelength"):
            continue
        x = f64_tok_values(ins)[0]
        e = temperature_exact(x) if fn == "Color::from_temperature" else wavelength_exact(x)
        if e is not None and any(r32(float(c)) != _rn32_q(c) for c in e):
            once += 1
            rec_once += not note.startswith(EMITTED)
    print(f"color_optics: {len(body)} rows; rounding the exact value once to f32 differs from the composition rule on "
          f"{once} ({rec_once} recorded)")
    return failures


# ── json: serde's derive semantics for Color, as serde_json 1.0.154 reads ────────────────────────────────


def int_to_f32(n):
    """The f32 nearest the integer n, ties to even (Rust's `n as f32`), exactly: no f64 step."""
    if n == 0:
        return 0.0
    sign = -1.0 if n < 0 else 1.0
    m = abs(n)
    bl = m.bit_length()
    if bl <= 24:
        return sign * float(m)
    sh = bl - 24
    mant, rem, half = m >> sh, m & ((1 << sh) - 1), 1 << (sh - 1)
    if rem > half or (rem == half and mant & 1):
        mant += 1
    return r32(sign * float(mant) * 2.0 ** sh)


class _Num:
    def __init__(self, text, is_int):
        self.text, self.is_int = text, is_int


def _serde_f32(v):
    """A serde f32 field: a number (the integer `n as f32`, the integer -0 as -0.0, a float's f64 `as f32`, refused
    when that f64 is infinite), else None (refused)."""
    if not isinstance(v, _Num):
        return None
    if v.is_int:
        if v.text.lstrip("-") == "0" and v.text.startswith("-"):
            return -0.0
        return int_to_f32(int(v.text))
    x = float(v.text)
    if math.isinf(x):
        return None
    return r32(x)


class _Obj:
    """A JSON object as its (key, value) pairs in document order."""
    def __init__(self, pairs):
        self.pairs = pairs


def _serde_tree(doc):
    """The document as Python values, objects as _Obj and numbers as _Num, or None when it is not one JSON value."""
    def no_const(_c):
        raise ValueError("not JSON")
    try:
        return _json.loads(doc, object_pairs_hook=_Obj, parse_int=lambda t: _Num(t, True),
                           parse_float=lambda t: _Num(t, False), parse_constant=no_const)
    except (ValueError, RecursionError):
        return None


def _serde_fields(v, names):
    """A struct node's fields, as serde's derive reads them: from an object by name (unknown keys ignored, a
    duplicated known field refused), or from an array of exactly len(names); None otherwise."""
    if isinstance(v, _Obj):
        got = {}
        for k, val in v.pairs:
            if k in names:
                if k in got:
                    return None
                got[k] = val
        return [got.get(k) for k in names]
    if isinstance(v, list) and len(v) == len(names):
        return v
    return None


def _serde_f32s(v, names):
    f = _serde_fields(v, names)
    if f is None:
        return None
    out = [_serde_f32(x) for x in f]
    return None if any(o is None for o in out) else out


def _serde_int(v, lo, hi):
    if not isinstance(v, _Num) or not v.is_int or v.text.startswith("-0") and v.text.lstrip("-") == "0":
        return None
    n = int(v.text)
    return n if lo <= n <= hi else None


def serde_color(doc):
    """What serde_json::from_str::<Color>(doc) gives: [r, g, b, a], or None for an error."""
    return _serde_f32s(_serde_tree(doc), ("r", "g", "b", "a"))


def serde_uv(doc):
    return _serde_f32s(_serde_tree(doc), ("u_min", "v_min", "u_max", "v_max"))


def serde_sprite(doc):
    """What serde_json::from_str::<Sprite>(doc) gives: 13 f32, then [texture_id, z_order]; or None."""
    f = _serde_fields(_serde_tree(doc), ("x", "y", "width", "height", "rotation", "color", "texture_id", "z_order", "uv"))
    if f is None:
        return None
    head = [_serde_f32(x) for x in f[0:5]]
    color = _serde_f32s(f[5], ("r", "g", "b", "a"))
    uv = _serde_f32s(f[8], ("u_min", "v_min", "u_max", "v_max"))
    tex = _serde_int(f[6], 0, 2 ** 64 - 1)
    z = _serde_int(f[7], -2 ** 31, 2 ** 31 - 1)
    if any(x is None for x in head) or color is None or uv is None or tex is None or z is None:
        return None
    return head + color + uv, [tex, z]


def serde_window(doc):
    """What serde_json::from_slice::<WindowConfig>(doc) gives: (width, height, title's UTF-8 bytes, vsync, resizable),
    or None. width and height are u32 integers; the title a string, refused when it holds a lone surrogate (serde_json
    refuses one; Python's parser keeps it); vsync, fullscreen and resizable booleans, every field required (an object
    by name, unknown keys ignored, a duplicated field refused; or an array of exactly the six). `fullscreen` isn't
    carried, so its value isn't an output."""
    f = _serde_fields(_serde_tree(doc), ("width", "height", "title", "vsync", "fullscreen", "resizable"))
    if f is None:
        return None
    w, h = _serde_int(f[0], 0, 2 ** 32 - 1), _serde_int(f[1], 0, 2 ** 32 - 1)
    title = f[2] if isinstance(f[2], str) and not any(0xD800 <= ord(c) <= 0xDFFF for c in f[2]) else None
    flags = f[3:6]
    if w is None or h is None or title is None or not all(isinstance(b, bool) for b in flags):
        return None
    return w, h, title.encode("utf-8"), int(flags[0]), int(flags[2])


def json_extra():
    """Emitted `json` rows (ADR 0003): the number reading. A float decimal just above the f32 midpoint 1 + 2^-24 whose
    binary64 is that midpoint, so the f32 is even (1), where rounding the decimal once would give 1 + 2^-23; an integer,
    2^60 + 2^36 + 1, read exactly and rounded once, up to 2^60 + 2^37, where its binary64 (the midpoint) would go down."""
    big = 2 ** 60 + 2 ** 36 + 1
    sprite = (b'{"x":1,"y":2,"width":3,"height":4,"rotation":0.5,"color":[1,0,0,1],"texture_id":%d,"z_order":0,'
              b'"uv":[0,0,1,1]}')
    return [
        ("Color::from_json", s_token(b'{"r":1.0000000596046447753906258,"g":0,"b":0,"a":1}'), "v:4",
         f"{EMITTED}a float 8e-25 above the f32 midpoint 1 + 2^-24: its binary64 is the midpoint, narrowed to even, 1"),
        ("Color::from_json", s_token(b'{"r":%d,"g":0,"b":0,"a":1}' % big), "v:4",
         f"{EMITTED}the integer 2^60 + 2^36 + 1, read exactly and rounded once: up, 2^60 + 2^37"),
        ("Color::from_json", s_token(b'{"r":%d,"g":%d,"b":%d,"a":-0}' % (2 ** 63, 2 ** 63 + 2 ** 39 + 1, 2 ** 64)), "v:4",
         f"{EMITTED}integers above i64::MAX, the second just above an f32 midpoint, and 2^64, above u64's (a float)"),
        ("Color::from_json", s_token(b'{"r":0,"x":1e400,"g":0,"b":0,"a":1}'), "v:4",
         f"{EMITTED}a number past f64's range in an unknown field: skipped"),
        ("Color::from_json", s_token(b'{"r":0,"g":0,"b":-1e400,"a":1}'), "v:4",
         f"{EMITTED}a number past f64's range in a field: refused"),
        ("Color::from_json", s_token(b'{"x":{"r":1,"r":2,"y":[{"a":1,"a":1}]},"r":0,"g":0,"b":0,"a":1}'), "v:4",
         f"{EMITTED}repeated keys inside an unknown field: skipped"),
        ("Color::from_json", s_token(b'{"r":0,"r":0,"g":0,"b":0,"a":1}'), "v:4",
         f"{EMITTED}a repeated field, its value the same: refused"),
        ("Sprite::from_json", s_token(sprite % 2 ** 64), "v:13", f"{EMITTED}texture_id 2^64: past u64, refused"),
        ("Sprite::from_json", s_token(sprite % 2 ** 63), "v:13", f"{EMITTED}texture_id 2^63"),
    ] + window_json_rows()


def window_json_rows():
    """Emitted `json` rows for WindowConfig (M9 part a): serde's derive on the six fields, the u32 and bool types, the
    title's escapes and UTF-8, and what serde_json refuses in a document (a raw control byte, the integer -0)."""
    out = []

    def doc(d, what, fn="WindowConfig::from_json"):
        out.append((fn, s_token(d), "v:5", f"{EMITTED}{what}"))
    doc(b'{"width":800,"height":600,"title":"Test","vsync":true,"fullscreen":false,"resizable":true}',
        "Rust's window_config_serde document")
    doc(b'{"width":1280,"height":720,"title":"Soorat","vsync":true,"fullscreen":false,"resizable":true}', "the defaults")
    doc(b'{"resizable":false,"extra":[1,{"a":null}],"vsync":false,"title":"x","fullscreen":false,"height":2,"width":3}',
        "fields in any order, an unknown field ignored")
    doc(b'[800,600,"T",false,true,false]', "the array form; fullscreen true read and dropped")
    doc(b'{"width":800,"height":600,"title":"T","vsync":true,"fullscreen":true,"resizable":true}',
        "fullscreen true: read and dropped (not carried)")
    doc(b'{"width":800,"height":600,"title":"T","vsync":true,"resizable":true}', "fullscreen missing: refused")
    doc(b'{"width":800,"height":600,"vsync":true,"fullscreen":false,"resizable":true}', "title missing: refused")
    doc(b'{"width":4294967295,"height":0,"title":"","vsync":false,"fullscreen":false,"resizable":false}',
        "u32::MAX and 0, an empty title")
    doc(b'{"width":4294967296,"height":1,"title":"","vsync":false,"fullscreen":false,"resizable":false}',
        "2^32: past u32, refused")
    doc(b'{"width":-1,"height":1,"title":"","vsync":false,"fullscreen":false,"resizable":false}', "-1: refused")
    doc(b'{"width":800.0,"height":1,"title":"","vsync":false,"fullscreen":false,"resizable":false}',
        "800.0: a float, refused for a u32")
    doc(b'{"width":"800","height":1,"title":"","vsync":false,"fullscreen":false,"resizable":false}', "a string width")
    doc(b'{"width":1,"height":1,"title":"","vsync":1,"fullscreen":false,"resizable":false}', "vsync 1: not a boolean")
    doc(b'{"width":1,"height":1,"title":"","vsync":true,"fullscreen":null,"resizable":false}', "fullscreen null")
    doc(b'{"width":1,"height":1,"title":5,"vsync":true,"fullscreen":false,"resizable":false}', "a numeric title")
    doc(b'{"width":1,"width":2,"height":1,"title":"","vsync":true,"fullscreen":false,"resizable":false}',
        "a duplicated field: refused")
    doc(b'[1,2,"a",true,false]', "an array of five: refused")
    doc(b'{"width":1,"height":2,"title":"t","vsync":true,"fullscreen":false,"resizable":true} x', "trailing text")
    doc(b'{"width":1,"height":2,"title":"a\\"b\\\\c\\n\\t\\u0001\\u00e9\\ud83d\\ude00\\/","vsync":true,'
        b'"fullscreen":false,"resizable":true}', "escapes: quote, backslash, \\n, \\t, \\u0001, \\u00e9, a pair, \\/")
    doc(b'{"width":1,"height":2,"title":"\xc3\xa9\xf0\x9f\x98\x80","vsync":true,"fullscreen":false,"resizable":true}',
        "raw UTF-8: \\u00e9 and an emoji")
    doc(b'{"width":1,"height":2,"title":"\\ud800","vsync":true,"fullscreen":false,"resizable":true}',
        "a lone high surrogate: refused")
    doc(b'{"width":1,"height":2,"title":"\\udc00x","vsync":true,"fullscreen":false,"resizable":true}',
        "a lone low surrogate: refused")
    doc(b'{"width":1,"height":2,"title":"a\xffb","vsync":true,"fullscreen":false,"resizable":true}',
        "a byte that is no UTF-8 in the title: refused")
    doc(b'{"width":1,"height":2,"title":"a\x01b","vsync":true,"fullscreen":false,"resizable":true}',
        "a raw control byte in the title: refused")
    doc(b'{"width":-0,"height":2,"title":"","vsync":true,"fullscreen":false,"resizable":true}',
        "-0: serde_json reads -0.0, a float, refused")
    return out


def json_reference(fn, ins, outs):
    """The correct outputs of one `json` row: serde's derive semantics on the RFC 8259 document (Color, UvRect: an
    object by field name, unknown fields ignored, a duplicated field refused, or an array of exactly the fields; Sprite
    the same, with u64 and i32 integers), and each number as the composition rule reads bayan's typed result: an integer
    exactly, then `as f32` once; a float as the binary64 nearest the decimal (RFC 8259 §6's interoperable reading;
    Python's float() rounds once), then narrowed, refused when that f64 is infinite."""
    raw = re.sub(r"%([0-9A-F]{2})", lambda m: chr(int(m.group(1), 16)), ins[2:]).encode("latin-1")
    try:
        doc = raw.decode("utf-8")
    except UnicodeDecodeError:
        return "E:Deserialize"   # RFC 8259 §8.1: UTF-8 (serde_json reads other bytes in an ignored member's value)
    if fn == "WindowConfig::from_json":
        got = serde_window(doc)
        if got is None:
            return "E:Deserialize"
        return _wc_tokens(*got)
    if fn == "Sprite::from_json":
        got = serde_sprite(doc)
        if got is None:
            return "E:Deserialize"
        return " ".join(["v:13"] + ["g:%08x" % bits(v) for v in got[0]] + [f"i:{got[1][0]}", f"i:{got[1][1]}"])
    if fn in ("Color::from_json", "UvRect::from_json"):
        got = serde_color(doc) if fn == "Color::from_json" else serde_uv(doc)
        if got is None:
            return "E:Deserialize"
        return " ".join(["v:4"] + ["g:%08x" % bits(v) for v in got])
    raise ValueError(f"json: {fn}: no reference")


def check_json():
    """Re-derives every `json` row (rederive_module) from json_reference; returns the failure count."""
    if not os.path.exists(os.path.join(GOLDEN, "json.tsv")):
        return 0
    return rederive_module("json", "each struct as serde's derive reads the RFC 8259 document, each number as bayan's "
                           "typed result (an integer exact, a float the binary64 nearest it) then `as f32` "
                           "(scripts/oracle/validate.py's json_reference)", json_reference, json_extra())


# ── sprite (ADR 0003): UvRect, Sprite, sort_by_z and the quads, each output its exact value rounded once ─────────

def trig_cr(fn, x):
    if math.isnan(x) or math.isinf(x):
        return math.nan
    return r32(fn(x))


def _sincos_q(x, digits):
    """(sin x, cos x, err) for the finite f32 x ≠ 0 (a float), as Fractions within err = 10^-digits of the true values,
    with no libm. x is reduced by 2π, with π to digits + 20 + log10|x| digits, so the reduced argument is within
    10^-(digits + 10) at any f32 size. Both Taylor series then run at digits + 10 + log10|x| digits, until a term is
    below 10^-(digits + 8). The total error is far below err."""
    p = digits + max(0, int(math.log10(abs(x))) + 1)
    with decimal.localcontext() as ctx:
        ctx.prec = p + 10
        two_pi = 2 * _dec_pi_at(p + 10)
        X = decimal.Decimal(x)
        r = X - two_pi * (X / two_pi).to_integral_value()
        lim = decimal.Decimal(10) ** -(digits + 8)
        s, term, k = decimal.Decimal(0), r, 1
        while abs(term) > lim:
            s += term
            term = -term * r * r / ((2 * k) * (2 * k + 1))
            k += 1
        c, term, k = decimal.Decimal(0), decimal.Decimal(1), 1
        while abs(term) > lim:
            c += term
            term = -term * r * r / ((2 * k - 1) * (2 * k))
            k += 1
    return _Q(s), _Q(c), _Q(1, 10 ** digits)


_QUAD_SIGNS = ((-1, -1), (1, -1), (1, 1), (-1, 1))   # (kx, ky) = (σx·w/2, σy·h/2): top-left, top-right, …
_ZHALF = (_Q(1, 2), 0)


def _zs(z, sigma):
    return z if sigma > 0 else _zneg(z)


def _quad_ieee(x, y, w, h, sn, cs):
    """Rust's quad formula evaluated in f64 (Python floats) from the f32 inputs, each position rounded to f32: the
    special-value rule. A position whose inputs are not all finite is then exactly infinite or NaN (IEEE 754's
    rules); f64 has no f32 overflow in between, as the exact value has none."""
    hw, hh = w * 0.5, h * 0.5
    cx, cy = x + hw, y + hh
    out = []
    for sx, sy in _QUAD_SIGNS:
        kx, ky = sx * hw, sy * hh
        out += [r32((kx * cs - ky * sn) + cx), r32((kx * sn + ky * cs) + cy)]
    return out


def _quad_coord(base, half, p, u, q, v, trig):
    """((p·u) + (q·v)) + (base + half) at its exact value, rounded once to f32. base, half, p and q are exact
    z-values. u and v are exact z-values (a rotation of ±0) or "S" and "C", sin and cos of the rotation, which
    trig(digits) gives as (S, C, err)."""
    if not isinstance(u, str):
        return _out(_zadd(_zadd(_zmul(p, u), _zmul(q, v)), _zadd(base, half)))
    if p[0] == 0 and q[0] == 0:
        # Both products are signed zeros: their signs are the factors', and sin and cos of a nonzero f32 are nonzero.
        s, c, err = trig(40)
        assert abs(s) > err and abs(c) > err
        sg = {"S": 1 if s < 0 else 0, "C": 1 if c < 0 else 0}
        return _out(_zadd(_zadd((_Q(0), p[1] ^ sg[u]), (_Q(0), q[1] ^ sg[v])), _zadd(base, half)))
    # A nonzero p or q makes the value transcendental (Lindemann–Weierstrass: a·cos θ + b·sin θ is not rational for a
    # rational θ ≠ 0 unless a = b = 0), so it is neither 0 nor an f32 midpoint, and this loop ends.
    digits = 40
    while True:
        s, c, err = trig(digits)
        val = p[0] * (s if u == "S" else c) + q[0] * (s if v == "S" else c) + base[0] + half[0]
        bound = (abs(p[0]) + abs(q[0])) * err
        lo, hi = val - bound, val + bound
        if lo > 0 or hi < 0:
            a, b = _rn32_q(lo), _rn32_q(hi)
            if bits(a) == bits(b):
                return a
        digits *= 2


def quad_positions_ref(x, y, w, h, rot):
    """The 8 position outputs of one sprite's quad (ADR 0003). For each corner (kx, ky) = (±w/2, ±h/2), Rust's formula
    ((kx·cos − ky·sin) + (x + w/2), (kx·sin + ky·cos) + (y + h/2)) at its exact value, rounded once to f32. A rotation
    of ±0 takes (sin, cos) = (0, 1) exactly, as Rust's does; any other takes sin and cos of the f32 rotation, at a
    precision raised until each output's rounding is decided. Zeros take IEEE 754's signs on the formula's operations.
    A position with an input that is not finite takes _quad_ieee's value; a rotation that is not finite makes all
    eight NaN."""
    if not math.isfinite(rot):
        return [math.nan] * 8
    rot0 = rot == 0.0
    out = [None] * 8
    fin = (_finite(x, w, h), _finite(y, w, h))
    if not (fin[0] and fin[1]):
        ieee = _quad_ieee(x, y, w, h, 0.0 if rot0 else math.sin(rot), 1.0 if rot0 else math.cos(rot))
        for j in range(8):
            if not fin[j % 2]:
                if not (math.isnan(ieee[j]) or math.isinf(ieee[j])):
                    raise ValueError(f"sprite reference: a non-finite input gave the finite position {ieee[j]!r}")
                out[j] = ieee[j]
    cache = {}

    def trig(digits):
        if digits not in cache:
            cache[digits] = _sincos_q(rot, digits)
        return cache[digits]

    if rot0:
        sn, cs = _Z0, _Z1
    else:
        sn, cs = "S", "C"
    zw, zh = (_zmul(_z(w), _ZHALF), _zmul(_z(h), _ZHALF)) if _finite(w, h) else (None, None)
    for j, (sx, sy) in enumerate(_QUAD_SIGNS):
        kx, ky = (_zs(zw, sx), _zs(zh, sy)) if zw is not None else (None, None)
        if out[2 * j] is None:
            out[2 * j] = _quad_coord(_z(x), zw, kx, cs, _zneg(ky), sn, trig)
        if out[2 * j + 1] is None:
            out[2 * j + 1] = _quad_coord(_z(y), zh, kx, sn, ky, cs, trig)
    return out


def quad_ref(s):
    """The 32 outputs (4 vertices: position, uv, colour) of the 13-f32 sprite s (x, y, w, h, rotation, colour, uv)."""
    pos = quad_positions_ref(*s[0:5])
    uv = [(s[9], s[10]), (s[11], s[10]), (s[11], s[12]), (s[9], s[12])]
    out = []
    for j, (u, v) in enumerate(uv):
        out += [pos[2 * j], pos[2 * j + 1], u, v] + list(s[5:9])
    return out


def fnv_halves(data):
    h = 0xCBF29CE484222325
    for b in data:
        h = ((h ^ b) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return [h >> 32, h & 0xFFFFFFFF]


def _digest_quad(k):
    """Sprite::new(k, 0, 1, 1)'s 32 outputs. Its exact corners are the integers (k, 0), (k + 1, 0), (k + 1, 1) and
    (k, 1), each an f32 (k < 2^24); a zero there is a cancellation of nonzero terms, so +0. digest_row checks this
    against quad_ref on its first, second and last sprite."""
    return [float(k), 0.0, 0.0, 0.0, float(k + 1), 0.0, 1.0, 0.0, float(k + 1), 1.0, 1.0, 1.0, float(k), 1.0, 0.0, 1.0]


def digest_row(n, u32):
    """The digest outputs for n sprites Sprite::new(k, 0, 1, 1): counts, then the vertex and index FNV-1a halves."""
    m = n if u32 else min(n, 16383)
    vb = bytearray()
    ib = bytearray()
    one = [1.0, 1.0, 1.0, 1.0]
    for k in range(m):
        q = _digest_quad(k)
        vals = []
        for j in range(4):
            vals += q[4 * j:4 * j + 4] + one
        if k in (0, 1, m - 1):
            assert same(vals, quad_ref([float(k), 0.0, 1.0, 1.0, 0.0] + one + [0.0, 0.0, 1.0, 1.0])), k
        vb += struct.pack("<32f", *vals)
        base = k * 4
        idx = [base, base + 1, base + 2, base + 2, base + 3, base]
        ib += struct.pack("<6I" if u32 else "<6H", *idx)
    return [m * 4, m * 6] + fnv_halves(vb) + fnv_halves(ib)


def _sum_ref(a, b, halve):
    """a + b (b/2 when halve) at its exact value rounded once, IEEE 754's zero signs; non-finite inputs by f64 (exact
    there: an infinity or NaN)."""
    if not _finite(a, b):
        return r32(a + (b * 0.5 if halve else b))
    zb = _zmul(_z(b), _ZHALF) if halve else _z(b)
    return _out(_zadd(_z(a), zb))


def sprite_reference(fn, ins, outs):
    """The correct outputs of one `sprite` row (ADR 0003), as its output token list."""
    x = g_values(ins)
    if fn == "UvRect::from_pixel_rect":
        px, py, pw, ph, aw, ah = i_values(ins)
        if aw == 0 or ah == 0:
            v = [0.0, 0.0, 1.0, 1.0]
        else:
            v = [_rn32_q(_Q(px, aw)), _rn32_q(_Q(py, ah)), _rn32_q(_Q(px + pw, aw)), _rn32_q(_Q(py + ph, ah))]
        return g_tokens(outs, v)
    if fn == "UvRect::corners":
        return g_tokens(outs, [x[0], x[1], x[2], x[1], x[2], x[3], x[0], x[3]])
    if fn == "Sprite::center":
        return g_tokens(outs, [_sum_ref(x[0], x[2], True), _sum_ref(x[1], x[3], True)])
    if fn == "Sprite::bounds":
        return g_tokens(outs, [x[0], x[1], _sum_ref(x[0], x[2], False), _sum_ref(x[1], x[3], False)])
    if fn == "Sprite::default":
        return g_tokens(outs, [0.0, 0.0, 64.0, 64.0, 0.0, 1.0, 1.0, 1.0, 1.0, 0.0, 0.0, 1.0, 1.0])
    if fn == "SpriteBatch::sort_by_z":
        zs = i_values(ins)                         # a stable sort by z: equal z keep their order
        return f"v:{len(zs)}" + "".join(f" i:{k}" for k in sorted(range(len(zs)), key=lambda k: zs[k]))
    if fn in ("batch_to_vertices", "batch_to_vertices_u32"):
        n = i_values(ins)[0]
        m = n if fn.endswith("u32") else min(n, 16383)
        vals = []
        for k in range(m):
            vals += quad_ref(x[13 * k:13 * k + 13])
        idx = []
        for k in range(m):
            idx += [4 * k, 4 * k + 1, 4 * k + 2, 4 * k + 2, 4 * k + 3, 4 * k]
        return " ".join([f"v:{len(vals)}"] + [_gt(v) for v in vals] + [f"v:{len(idx)}"] + [f"i:{i}" for i in idx])
    if fn in ("batch_to_vertices_digest", "batch_to_vertices_u32_digest"):
        return " ".join(f"i:{v}" for v in digest_row(i_values(ins)[0], fn.startswith("batch_to_vertices_u32")))
    raise KeyError(fn)


# Probe P16a's quad corners within 2^-31 ulp of an f32 midpoint (scripts/probes/math/p16_quad_ties.py): (θ bits, W,
# kind, whether the f64 corner narrows to the wrong f32). Each is the sprite x = y = 0, width W·2^-20, height 0,
# rotation θ; the kind names the corner coordinate near the midpoint (x+: w/2·(1 + cos θ), x-: w/2·(1 − cos θ), y:
# w/2·sin θ).
P16_QUAD_TIES = [
    (0x3EAB6C28, 12420766, "x+", True), (0x3D950378, 8964506, "x+", False),
    (0x3F46621B, 9768933, "x-", True), (0x3ED2E8DA, 14514043, "x-", True), (0x3FFDFE71, 14154527, "x-", False),
    (0x402BD80B, 15097328, "y", True), (0x3FF23999, 12510268, "y", True), (0x40145F26, 13114098, "y", False),
]
_P16_SLOT = {"x+": 2, "x-": 0, "y": 3}


def _p16_f64_corner(th, hw, kind):
    """The f64 corner src/batch.cyr's fast path computes for a P16a sprite, from correctly rounded f64 sin and cos, in
    Rust's order, narrowed to f32."""
    c, s = cr_cos(th), cr_sin(th)
    if kind == "x+":
        return r32(((hw * c) + (0.0 * s)) + (0.0 + hw))
    if kind == "x-":
        return r32(((-hw * c) + (0.0 * s)) + (0.0 + hw))
    return r32(((hw * s) + (-0.0 * c)) + (0.0 + 0.0))


def _uv_double_roundings(rnd):
    """(n, d) pairs where n/d's f64 quotient is exactly an f32 midpoint m but n/d is not. Every such case needs
    d > 2^29; these have n/d = m ± 2^-25/d for m = M/2^25 with M odd, so M·d ± 1 ≡ 0 mod 2^25. Of the four kinds, by the true side
    (above or below m) and whether ties-to-even narrowing lands on it, one each."""
    want, out = {(1, True), (1, False), (-1, True), (-1, False)}, {}
    while len(out) < 4:
        d = rnd.randrange(2 ** 29 + 1, 2 ** 32, 2)
        t = rnd.choice((1, -1))
        m25 = (-t * pow(d, -1, 2 ** 25)) % 2 ** 25
        if m25 < 2 ** 24:
            continue
        n = (m25 * d + t) // 2 ** 25
        assert n * 2 ** 25 == m25 * d + t and n < d
        assert float(n) / float(d) == m25 / 2 ** 25    # the f64 quotient is the midpoint
        right = bits(r32(float(n) / float(d))) == bits(_rn32_q(_Q(n, d)))
        if (t, right) in want and (t, right) not in out:
            out[(t, right)] = (n, d)
    return [out[k] for k in sorted(out)]


def _spr(x, y, w, h, rot, color=(1.0, 1.0, 1.0, 1.0), uv=(0.0, 0.0, 1.0, 1.0)):
    return [x, y, w, h, rot] + list(color) + list(uv)


def _batch_row(fn, sprites, what):
    ins = f"i:{len(sprites)} " + " ".join(f"v:13 {' '.join(_gt(v) for v in sp)}" for sp in sprites)
    return (fn, ins, "-", f"{EMITTED}{what}")


def sprite_extra_rows():
    """Emitted `sprite` rows (ADR 0003) for what the recorded grid misses:
    - `from_pixel_rect`: quotients whose f64 is exactly an f32 midpoint, one of each kind, and the u32 extremes;
    - `center` at odd subnormal widths (where Rust rounds w/2 first), signed zeros and overflow; `bounds` likewise;
    - quads at rotation 0 whose exact sums Rust rounds twice: a width far above x, ties, overflow, signed zeros,
      subnormals;
    - quads whose corners cancel (x = −w or y = −h at tiny rotations, down to ganita's 2^-27 cut-offs and a subnormal
      rotation), so the f64 corner has few correct bits;
    - huge rotations (ganita's 2^20 Payne–Hanek switch, 1e30, the largest f32) and those nearest π/2 and π;
    - special values; subnormal and overflowing sizes;
    - probe P16a's near-ties (P16_QUAD_TIES)."""
    rnd = __import__("random").Random(20261120)
    out = []
    pairs = _uv_double_roundings(rnd)
    for (n1, d1), (n2, d2) in ((pairs[0], pairs[1]), (pairs[2], pairs[3])):
        out.append(("UvRect::from_pixel_rect", f"v:6 i:{n1} i:{n2 - 7} i:5 i:7 i:{d1} i:{d2}",
                    "v:4 g:00000000 g:00000000 g:00000000 g:00000000",
                    f"{EMITTED}f64 quotients {n1}/{d1} and {n2}/{d2} are f32 midpoints"))
    m32 = 2 ** 32 - 1
    out.append(("UvRect::from_pixel_rect", f"v:6 i:{m32} i:0 i:{m32} i:{m32} i:1 i:{m32}",
                "v:4 g:00000000 g:00000000 g:00000000 g:00000000", f"{EMITTED}u32 extremes"))
    tiny, big = from_bits(1), from_bits(0x7F7FFFFF)
    for (a, b), (c, d) in (((tiny, tiny), (-tiny, 3 * tiny)), ((0.0, -tiny), (big, big)), ((1.0, -2.0), (-0.0, -0.0)),
                           ((2.0 ** 100, tiny), (2.0 ** -126, tiny))):
        ins = f"v:4 {_gt(a)} {_gt(c)} {_gt(b)} {_gt(d)}"
        out.append(("Sprite::center", ins, "g:00000000 g:00000000", f"{EMITTED}x {a!r}, w {b!r}; y {c!r}, h {d!r}"))
    for (a, b), (c, d) in (((big, big), (-0.0, -0.0)), ((1.0, -1.0), (tiny, -tiny))):
        ins = f"v:4 {_gt(a)} {_gt(c)} {_gt(b)} {_gt(d)}"
        out.append(("Sprite::bounds", ins, "g:00000000 g:00000000 g:00000000 g:00000000",
                    f"{EMITTED}x {a!r}, w {b!r}; y {c!r}, h {d!r}"))
    e24 = 2.0 ** 24
    out.append(_batch_row("batch_to_vertices_u32", [
        _spr(1.0, 1.0, 2.0 ** 30, 2.0 ** 30, 0.0), _spr(3e38, -3e38, 3e38, 3e38, 0.0),
        _spr(-0.0, -0.0, -0.0, -0.0, -0.0), _spr(-0.0, -0.0, 0.0, -0.0, 0.0), _spr(5.0, -3.0, -10.0, 6.0, 0.0),
        _spr(tiny, -tiny, tiny, tiny, 0.0), _spr(e24 + 2.0, e24 + 2.0, 1.0, 3.0, 0.0),
        _spr(big, -big, -big, big, -0.0), _spr(-0.0, -0.0, 4.0, 4.0, 0.0), _spr(0.0, -0.0, -4.0, 0.0, -0.0)],
        "rotation 0: exact sums (Rust rounds x + w/2 first)"))
    out.append(_batch_row("batch_to_vertices", [
        _spr(-8.0, 3.0, 8.0, 0.0, 2.0 ** -10), _spr(-8.0, 3.0, 8.0, 0.0, 2.0 ** -20),
        _spr(-8.0, 3.0, 8.0, 0.0, 2.0 ** -27), _spr(-8.0, 3.0, 8.0, 0.0, _next32(2.0 ** -27, -1)),
        _spr(-8.0, 3.0, 8.0, 0.0, 2.0 ** -30), _spr(-8.0, 3.0, 8.0, 0.0, -2.0 ** -12),
        _spr(-8.0, 3.0, 8.0, 0.0, _next32(2.0 ** -26)), _spr(-8.0, 3.0, 8.0, 0.0, tiny),
        _spr(3.0, -6.0, 0.0, 6.0, 2.0 ** -11), _spr(3.0, -6.0, 0.0, 6.0, -2.0 ** -25),
        _spr(-1000.0, -1000.0, 1000.0, 1000.0, 2.0 ** -9), _spr(1.0, 1.0, -2.0, -2.0, 2.0 ** -15)],
        "cancelling corners at small rotations"))
    rots = [1e30, big, -big, _next32(2.0 ** 20, -1), 2.0 ** 20, _next32(2.0 ** 20), r32(math.pi / 2),
            r32(math.pi), -r32(math.pi), r32(3 * math.pi / 2), 1.0, from_bits(0x59443C0A)]
    out.append(_batch_row("batch_to_vertices_u32", [_spr(10.0, 20.0, 30.0, 40.0, r) for r in rots],
                          "huge rotations, and those nearest π/2, π and 3π/2"))
    nan, inf = math.nan, math.inf
    out.append(_batch_row("batch_to_vertices", [
        _spr(1.0, 2.0, 3.0, 4.0, nan), _spr(1.0, 2.0, 3.0, 4.0, -inf), _spr(inf, 2.0, 3.0, 4.0, 0.5),
        _spr(1.0, 2.0, inf, 4.0, 0.0), _spr(1.0, 2.0, 3.0, nan, 0.3), _spr(1.0, -inf, 3.0, 4.0, 0.0),
        _spr(-inf, inf, 3.0, 4.0, 0.0), _spr(1.0, 2.0, -inf, inf, 0.25)], "special values"))
    out.append(_batch_row("batch_to_vertices_u32", [
        _spr(0.0, 0.0, tiny, tiny, 1.0), _spr(tiny, -tiny, 2 * tiny, 2 * tiny, 0.5),
        _spr(0.0, 0.0, big, big, 0.7), _spr(-big, big, big, big, 2.5), _spr(0.0, 0.0, 2.0 ** 127, 2.0 ** 127, 0.785398),
        _spr(2.0 ** -126, 2.0 ** -126, 2.0 ** -125, 2.0 ** -140, 3.0)], "subnormal and overflowing sizes"))
    ties = []
    for th_bits, w_units, kind, f64_wrong in P16_QUAD_TIES:
        th = from_bits(th_bits)
        sp = _spr(0.0, 0.0, w_units * 2.0 ** -20, 0.0, th)
        want = quad_positions_ref(*sp[0:5])[_P16_SLOT[kind]]
        got = _p16_f64_corner(th, sp[2] * 0.5, kind)
        if (bits(got) != bits(want)) != f64_wrong:
            raise ValueError(f"P16_QUAD_TIES: {th_bits:#x}'s f64 corner no longer narrows as recorded")
        ties.append(sp)
    out.append(_batch_row("batch_to_vertices_u32", ties, "probe P16a's corners within 2^-31 ulp of an f32 midpoint"))
    return out


def check_sprite():
    """tests/golden/sprite.tsv against sprite_reference (rederive_module); sprite.cr.tsv is folded in."""
    return rederive_module(
        "sprite", "copies, sort_by_z's stable order, and every coordinate, UV and quad position at its exact value "
        "rounded once to f32 (the quads' sin and cos in decimal, its precision raised until the rounding is decided; "
        "scripts/oracle/validate.py's quad_positions_ref)", sprite_reference, sprite_extra_rows())


# ── text (ADR 0003): glyph rectangles, and the sprites text and UI batches hold, each value rounded once ───────

def _decode_text(tok):
    """A row's `s:` token: percent-escaped bytes, as UTF-8."""
    return re.sub(r"%([0-9A-F]{2})", lambda m: chr(int(m.group(1), 16)), tok[2:]).encode("latin-1").decode("utf-8")


def glyph_uv(fnt, ch):
    """`BitmapFont::glyph_uv`: the glyph's cell in integers (u32 multiplies saturating, as Rust's `saturating_mul`), then
    each coordinate n / atlas size at its exact value rounded once (`from_pixel_rect`)."""
    _tex, gw, gh, cols, aw, ah, first, count = fnt
    if aw == 0 or ah == 0 or cols == 0:
        return [0.0, 0.0, 1.0, 1.0]
    index = ch - first if ch >= first and ch - first < count else 0
    x = min(index % cols * gw, 0xFFFFFFFF)
    y = min(index // cols * gh, 0xFFFFFFFF)
    return [_rn32_q(_Q(x, aw)), _rn32_q(_Q(y, ah)), _rn32_q(_Q(x + gw, aw)), _rn32_q(_Q(y + gh, ah))]


def text_pos(x, i, g, scale):
    """x + i·(g·scale) for the f32 x and scale and the integers i, g ≥ 0, at its exact value rounded once: Rust's
    `x + i as f32 * (glyph_width as f32 * scale)`. Zeros take IEEE 754's signs on those operations; with x or scale
    not finite, the f64 evaluation (an infinity or NaN, exactly)."""
    if not _finite(x, scale):
        v = r32(x + float(i) * (float(g) * scale))
        if not (math.isnan(v) or math.isinf(v)):
            raise ValueError("text reference: a non-finite input gave a finite position")
        return v
    return _out(_zadd(_z(x), _zmul((_Q(i), 0), _zmul((_Q(g), 0), _z(scale)))))


def text_size(g, scale):
    """g·scale (`glyph_width as f32 * scale`) at its exact value rounded once, IEEE 754's zero sign; f64 when scale is
    not finite."""
    if not _finite(scale):
        return r32(float(g) * scale)
    return _out(_zmul((_Q(g), 0), _z(scale)))


def sprite_tokens(x, y, w, h, color, uv, tex, z):
    return [x, y, w, h, 0.0] + color + uv, [tex, z]


def text_reference(fn, ins, outs):
    """The correct outputs of one `text` row (ADR 0003), as its output token list."""
    toks = ins.split(" ")
    if fn == "BitmapFont::glyph_uv":
        ints = i_values(ins)
        return g_tokens(outs, glyph_uv(ints[0:8], ints[8]))
    if fn == "TextBatch::draw_text_z":
        fnt = [int(t[2:]) for t in toks[1:9]]
        text = _decode_text(toks[9])
        x, y, scale = (from_bits(int(t[2:], 16)) for t in toks[10:13])
        color = [from_bits(int(t[2:], 16)) for t in toks[14:18]]
        z = int(toks[18][2:])
        cw, chh = text_size(fnt[1], scale), text_size(fnt[2], scale)
        sprites = []
        for i, ch in enumerate(text):
            if ch == " ":                          # skipped, but it still advances i
                continue
            sprites.append(sprite_tokens(text_pos(x, i, fnt[1], scale), y, cw, chh, color, glyph_uv(fnt, ord(ch)),
                                         fnt[0], z))
        return _sprites_out(sprites)
    if fn == "UiBatch::add_panel":
        v = g_values(ins)
        tex, z = i_values(ins)
        return _sprites_out([sprite_tokens(v[0], v[1], v[2], v[3], v[4:8], [0.0, 0.0, 1.0, 1.0], tex, z)])   # copies
    raise KeyError(fn)


def _sprites_out(sprites):
    """A batch's sprites as output tokens: the count, then each sprite's 13 f32 (`v:13`), texture id and z-order."""
    out = [f"i:{len(sprites)}"]
    for f, (tex, z) in sprites:
        out += ["v:13"] + [_gt(v) for v in f] + [f"i:{tex}", f"i:{z}"]
    return " ".join(out)


def _text_enc(t):
    """A text as a row's `s:` token: printable ASCII but `%` as itself, every other byte as %XX."""
    return "s:" + "".join(c if 0x21 <= ord(c) <= 0x7E and c != "%" else "".join(f"%{b:02X}" for b in c.encode("utf-8"))
                          for c in t)


def _text_row(fnt, text, x, y, scale, what, z=0, color=(1.0, 1.0, 1.0, 1.0)):
    ins = ("v:8 " + " ".join(f"i:{v}" for v in fnt) + f" {_text_enc(text)} {_gt(x)} {_gt(y)} {_gt(scale)} v:4 "
           + " ".join(_gt(c) for c in color) + f" i:{z}")
    return ("TextBatch::draw_text_z", ins, "-", f"{EMITTED}{what}")


def _rust_text_differs(fnt, text, x, scale):
    """Whether Rust 1.2.0's f32 sequence, `x + i as f32 * (glyph_width as f32 * scale)`, misrounds a width or a
    position of this text."""
    cw = r32(r32(float(fnt[1])) * scale)
    if not same([cw], [text_size(fnt[1], scale)]):
        return True
    return any(not same([r32(x + r32(r32(float(i)) * cw))], [text_pos(x, i, fnt[1], scale)])
               for i, ch in enumerate(text) if ch != " ")


def _text_limb_ties(rnd):
    """(glyph width n, scale) pairs, one per sign of r, where n·scale is not an f64 but its f64 rounding is exactly an
    f32 midpoint m, and narrowing m (ties to even) goes the wrong way. With the scale S·2^-23 (S odd, 24 bits) and
    n ≥ 2^31: n·S = q·2^31 + r, r = ±1 and q odd (25 bits), which needs n ≡ r·S^-1 mod 2^31. The f64 keeps 53 of n·S's
    56 bits, so it is q·2^31, and the exact value lies on r's side of it."""
    out = []
    for r in (1, -1):
        while True:
            big_s = rnd.randrange(2 ** 23 + 1, 2 ** 24, 2)
            n = (r * pow(big_s, -1, 2 ** 31)) % 2 ** 31 + 2 ** 31
            q, rem = divmod(n * big_s - r, 2 ** 31)
            if rem or not (q & 1) or not 2 ** 24 <= q < 2 ** 25:
                continue
            even_up = (q + 1) // 2 % 2 == 0      # ties to even goes up
            if even_up == (r < 0):              # narrowing the midpoint lands on the wrong side
                sc = big_s * 2.0 ** -23
                assert float(n) * sc == q * 2.0 ** 8 and r32(float(n) * sc) != text_size(n, sc)
                out.append((n, sc))
                break
    return out


def text_extra_rows():
    """Emitted `text` rows (ADR 0003) for what the recorded grid misses:
    - texts whose glyph positions Rust's f32 sequence misrounds (a seeded search over fonts, scales and positions);
    - a glyph width whose size overflows f32, where Rust's first glyph is 0·∞ = NaN and its exact x is x;
    - glyph widths above 2^31 whose product with the scale rounds in f64 to an f32 midpoint, so that the port
      needs its limbs (_text_limb_ties);
    - signed zeros of x and scale;
    - `glyph_uv` cells whose quotient's f64 is exactly an f32 midpoint, one of each kind (`from_pixel_rect`'s)."""
    rnd = __import__("random").Random(20261201)
    out = []
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    found = 0
    while found < 3:
        gw, gh = rnd.randint(1, 64), rnd.randint(1, 64)
        fnt = [21 + found, gw, gh, 16, 1024, 1024, 32, 96]
        text = "".join(rnd.choice(letters) for _ in range(40))
        scale, x = r32(rnd.uniform(0.05, 5.0)), r32(rnd.uniform(-2000.0, 2000.0))
        if _rust_text_differs(fnt, text, x, scale):
            out.append(_text_row(fnt, text, x, r32(rnd.uniform(-500.0, 500.0)), scale,
                                 f"glyph width {gw} at scale {scale!r}: Rust's f32 sequence misrounds", z=found))
            found += 1
    big = [9, 2 ** 30, 2 ** 30, 1, 2 ** 31, 2 ** 31, 65, 26]
    out.append(_text_row(big, "AB", 5.0, 7.0, r32(1e30), "glyph width 2^30 at scale 1e30: the width overflows"))
    out.append(_text_row([9, 2, 3, 4, 64, 64, 65, 26], "ABC", -5.0, 7.0, r32(3e38),
                         "glyph width 2 at scale 3e38: the width overflows"))
    for n, sc in _text_limb_ties(rnd):
        out.append(_text_row([9, n, 3, 4, 64, 64, 65, 26], "AB", 0.0, 2.0, sc,
                             f"glyph width {n} at scale {sc!r}: its f64 product is an f32 midpoint"))
    for x, scale in ((-0.0, -0.0), (-0.0, -1.0), (0.0, -0.0), (-0.0, 0.0)):
        out.append(_text_row([1, 8, 16, 16, 128, 128, 32, 96], "ab cd", x, -0.0, scale,
                             f"signed zeros: x {x!r}, scale {scale!r}"))
    pairs = _uv_double_roundings(rnd)
    for (n1, d1), (n2, d2) in ((pairs[0], pairs[1]), (pairs[2], pairs[3])):
        fnt = [11, n1, n2, 2, d1, d2, 65, 4]
        out.append(("BitmapFont::glyph_uv", "v:8 " + " ".join(f"i:{v}" for v in fnt) + " i:66",
                    "v:4 g:00000000 g:00000000 g:00000000 g:00000000",
                    f"{EMITTED}glyph 1's cell: f64 quotients {n1}/{d1} and {n2}/{d2} are f32 midpoints"))
    return out


def check_text():
    """tests/golden/text.tsv against text_reference (rederive_module)."""
    return rederive_module(
        "text", "copies, the glyph cells in integers, and every UV, glyph position and size at its exact value rounded "
        "once to f32 (scripts/oracle/validate.py's text_reference)", text_reference, text_extra_rows())


# ── debug (ADR 0003): LineBatch geometry, each coordinate its exact value rounded once ─────────────────────────

TAU32 = from_bits(0x40C90FDB)


def seg_lines(line_list, color):
    out = []
    for a, b in line_list:
        out += list(a) + color + list(b) + color
    return out


def box_lines(lo, hi):
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    pts = [((x0, y0, z0), (x1, y0, z0)), ((x1, y0, z0), (x1, y0, z1)), ((x1, y0, z1), (x0, y0, z1)),
           ((x0, y0, z1), (x0, y0, z0)), ((x0, y1, z0), (x1, y1, z0)), ((x1, y1, z0), (x1, y1, z1)),
           ((x1, y1, z1), (x0, y1, z1)), ((x0, y1, z1), (x0, y1, z0)), ((x0, y0, z0), (x0, y1, z0)),
           ((x1, y0, z0), (x1, y1, z0)), ((x1, y0, z1), (x1, y1, z1)), ((x0, y0, z1), (x0, y1, z1))]
    return pts


# cos and sin of 2π·t, t in [0, 1), where they are rational (Niven's theorem: 0, ±1/2 and ±1 are the only rational
# values at a rational multiple of π). An exact zero is +0.
_NIVEN_COS = {_Q(0): _Q(1), _Q(1, 2): _Q(-1), _Q(1, 4): _Q(0), _Q(3, 4): _Q(0), _Q(1, 3): _Q(-1, 2),
              _Q(2, 3): _Q(-1, 2), _Q(1, 6): _Q(1, 2), _Q(5, 6): _Q(1, 2)}
_NIVEN_SIN = {_Q(0): _Q(0), _Q(1, 2): _Q(0), _Q(1, 4): _Q(1), _Q(3, 4): _Q(-1), _Q(1, 12): _Q(1, 2),
              _Q(5, 12): _Q(1, 2), _Q(7, 12): _Q(-1, 2), _Q(11, 12): _Q(-1, 2)}


def _dec_taylor(r, lim):
    """(sin r, cos r) of the Decimal r by Taylor's series, until a term is below lim (the current context's precision)."""
    s, term, k = decimal.Decimal(0), r, 1
    while abs(term) > lim:
        s += term
        term = -term * r * r / ((2 * k) * (2 * k + 1))
        k += 1
    c, term, k = decimal.Decimal(0), decimal.Decimal(1), 1
    while abs(term) > lim:
        c += term
        term = -term * r * r / ((2 * k - 1) * (2 * k))
        k += 1
    return s, c


def _sincos_2pi(t, digits):
    """(sin 2πt, cos 2πt, err) for the Fraction t in [0, 1), as Fractions within err = 10^-digits: the angle is taken in
    (−π, π], with π to digits + 20 digits, and both series run at digits + 10 (no libm)."""
    if t > _Q(1, 2):
        t -= 1
    with decimal.localcontext() as ctx:
        ctx.prec = digits + 10
        th = 2 * _dec_pi_at(digits + 10) * decimal.Decimal(t.numerator) / decimal.Decimal(t.denominator)
        s, c = _dec_taylor(th, decimal.Decimal(10) ** -(digits + 8))
    return _Q(s), _Q(c), _Q(1, 10 ** digits)


def _zq(v):
    """An exact rational as a z-value: its sign bit is its sign, and a zero is +0."""
    return (v, 1 if v < 0 else 0)


def _circ_coord(c, r, exact, which, trig):
    """c + r·v at its exact value rounded once, IEEE 754's zero signs: v = sin (which 0) or cos (which 1) of the angle.
    `exact` is v as a Fraction where it is rational, else None, and then trig(digits) gives (sin, cos, err) at a
    precision raised until the rounding is decided (c + r·v is then irrational, so the loop ends). c is an f32 and r an
    f32 or f64. An input that is not finite takes the f64 evaluation (an infinity or NaN)."""
    if not _finite(c, r):
        vf = float(exact) if exact is not None else float(trig(40)[which])
        v = r32(c + r * vf)
        if not (math.isnan(v) or math.isinf(v)):
            raise ValueError("debug reference: a non-finite input gave a finite coordinate")
        return v
    if exact is not None:
        return _out(_zadd(_z(c), _zmul(_z(r), _zq(exact))))
    if r == 0.0:
        v, err = trig(40)[which], trig(40)[2]
        assert abs(v) > err
        return _out(_zadd(_z(c), _zmul(_z(r), _zq(v))))
    digits = 40
    while True:
        v, err = trig(digits)[which], trig(digits)[2]
        val = _Q(c) + _Q(r) * v
        bound = abs(_Q(r)) * err
        lo, hi = val - bound, val + bound
        if lo > 0 or hi < 0:
            a, b = _rn32_q(lo), _rn32_q(hi)
            if bits(a) == bits(b):
                return a
        digits *= 2


def circle_ref(c, r, n, color, sphere):
    """`wire_circle` (XZ) or `wire_sphere` (XZ, XY and YZ, interleaved per segment): angle i is exactly 2πi/n (TAU is
    2π, ADR 0003's constants rule), and each coordinate c + r·cos or c + r·sin is rounded once (_circ_coord)."""
    if n == 0:
        return []
    pts = []
    for i in range(n + 1):
        t = _Q(i, n) % 1
        cache = {}

        def trig(d, t=t, cache=cache):
            if d not in cache:
                cache[d] = _sincos_2pi(t, d)
            return cache[d]
        ec, es = _NIVEN_COS.get(t), _NIVEN_SIN.get(t)
        xc = _circ_coord(c[0], r, ec, 1, trig)
        zs = _circ_coord(c[2], r, es, 0, trig)
        if sphere:
            pts.append((xc, zs, _circ_coord(c[1], r, es, 0, trig), _circ_coord(c[1], r, ec, 1, trig)))
        else:
            pts.append((xc, zs))
    lines = []
    for i in range(1, n + 1):
        p, q = pts[i - 1], pts[i]
        lines.append(((p[0], c[1], p[1]), (q[0], c[1], q[1])))
        if sphere:
            lines.append(((p[0], p[2], c[2]), (q[0], q[2], c[2])))
            lines.append(((c[0], p[3], p[1]), (c[0], q[3], q[1])))
    return seg_lines(lines, color)


def _sum_ref2(a, b, sub):
    """a + b (a − b when sub) at its exact value rounded once, IEEE 754's zero signs; f64 when not finite."""
    if not _finite(a, b):
        return r32(a - b if sub else a + b)
    return _out(_zsub(_z(a), _z(b)) if sub else _zadd(_z(a), _z(b)))


def capsule_ref(c, hh, r, n, color):
    """`wire_capsule`: circles about (c0, c1 ± hh, c2), each y rounded once, then the four vertical lines at the
    cardinal points c + r·(±1, +0) and c + r·(+0, ±1)."""
    ty, by = _sum_ref2(c[1], hh, False), _sum_ref2(c[1], hh, True)
    out = circle_ref((c[0], ty, c[2]), r, n, color, False) + circle_ref((c[0], by, c[2]), r, n, color, False)
    lines = []
    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        x = _circ_coord(c[0], r, _Q(dx), 1, None)
        z = _circ_coord(c[2], r, _Q(dz), 1, None)
        lines.append(((x, ty, z), (x, by, z)))
    return out + seg_lines(lines, color)


def grid_ref(h, sp, color):
    """`grid`: count = ceil(h / sp) exactly (Rust's `as i32`: saturating, NaN 0), and line i at i·sp rounded once."""
    if sp <= 0.0 or h <= 0.0:
        return []
    if math.isnan(h) or math.isnan(sp):
        count = 0
    elif not _finite(h, sp):
        q = h / sp
        count = 0 if math.isnan(q) else max(-2 ** 31, min(2 ** 31 - 1, math.ceil(q) if math.isfinite(q) else 2 ** 31))
    else:
        count = max(-2 ** 31, min(2 ** 31 - 1, math.ceil(_Q(h) / _Q(sp))))
    lines = []
    for i in range(-count, count + 1):
        pos = _out(_zmul(_zq(_Q(i)), _z(sp))) if _finite(sp) else r32(float(i) * sp)
        lines.append(((pos, 0.0, -h), (pos, 0.0, h)))
        lines.append(((-h, 0.0, pos), (h, 0.0, pos)))
    return seg_lines(lines, color)


def collider_ref(kind, dims, pos, color):
    """`collider` over impetus's shapes: its f64 dimensions combined with the f32 position exactly, rounded once (the
    composition rule: they are impetus's values, not soorat's to round first)."""
    if kind == 0:
        lo = [_sum_ref2(p, h, True) for p, h in zip(pos, dims)]
        hi = [_sum_ref2(p, h, False) for p, h in zip(pos, dims)]
        return seg_lines(box_lines(lo, hi), color)
    if kind == 1:
        return circle_ref(pos, dims[0], 16, color, True)
    if kind == 2:
        return capsule_ref(pos, dims[0], dims[1], 16, color)
    if kind == 6:
        a = [_sum_ref2(v, p, False) for v, p in zip(dims[0:3], pos)]
        b = [_sum_ref2(v, p, False) for v, p in zip(dims[3:6], pos)]
        return seg_lines([(a, b)], color)
    return []


def debug_reference(fn, ins, outs):
    """The correct outputs of one `debug` or `debug_collider` row (ADR 0003): a fresh vertex list."""
    x = g_values(ins)
    if fn == "LineBatch::line":
        v = seg_lines([(x[0:3], x[3:6])], x[6:10])
    elif fn == "LineBatch::wire_box":
        v = seg_lines(box_lines(x[0:3], x[3:6]), x[6:10])
    elif fn == "LineBatch::grid":
        v = grid_ref(x[0], x[1], x[2:6])
    elif fn in ("LineBatch::wire_circle", "LineBatch::wire_sphere"):
        v = circle_ref(x[0:3], x[3], i_values(ins)[0], x[4:8], fn.endswith("sphere"))
    elif fn == "LineBatch::wire_capsule":
        v = capsule_ref(x[0:3], x[3], x[4], i_values(ins)[0], x[5:9])
    elif fn == "LineBatch::collider":
        v = collider_ref(i_values(ins)[0], f64_tok_values(ins), x[0:3], x[3:7])
    else:
        raise KeyError(fn)
    return " ".join([f"v:{len(v)}"] + [_gt(c) for c in v])


# Probe P18's circle vertices within 2^-34 ulp of an f32 midpoint (scripts/probes/math/p18_circle_ties.py): (n, i, W,
# whether r times the correctly rounded f64 cosine narrows to the wrong f32). Each is a circle of n segments about
# (0, 5, 0), radius W·2^-20, whose vertex i has x = r·cos(2πi/n) near the midpoint.
P18_CIRCLE_TIES = [(159, 1, 11905484, False), (97, 26, 16770362, True), (99, 34, 9952070, True),
                   (107, 44, 10072597, True)]


def _debug_row(fn, ins, what):
    return (fn, ins, "-", f"{EMITTED}{what}")


def _circle_ins(c, r, n, color=(1.0, 1.0, 1.0, 1.0)):
    return f"v:3 {' '.join(_gt(v) for v in c)} {_gt(r)} i:{n} v:4 {' '.join(_gt(v) for v in color)}"


def debug_extra_rows():
    """Emitted `debug` rows (ADR 0003) for what the recorded grid misses:
    - probe P18's near-ties (P18_CIRCLE_TIES), which the port's accurate path decides;
    - exact midpoints at Niven angles: c + r·(±1/2) on an f32 midpoint, as a circle and a sphere, which ties to even,
      each with its even neighbour above and below;
    - grids whose exact ceil(half_extent / spacing) is one more than Rust's f32 quotient's ceiling (0.3 / 0.1 and
      0.6 / 0.2: the quotient is just above an integer and rounds onto it), and one exact quotient."""
    out = []
    for n, i, w, f64_wrong in P18_CIRCLE_TIES:
        r = w * 2.0 ** -20
        want = circle_ref((0.0, 5.0, 0.0), r, n, [1.0, 1.0, 1.0, 1.0], False)[14 * (i - 1) + 7]
        got = r32(r * float(_sincos_2pi(_Q(i, n), 40)[1]))
        if (bits(got) != bits(want)) != f64_wrong:
            raise ValueError(f"P18_CIRCLE_TIES: ({n}, {i})'s f64 vertex no longer narrows as recorded")
        out.append(_debug_row("LineBatch::wire_circle", _circle_ins((0.0, 5.0, 0.0), r, n),
                              f"probe P18: vertex {i} of {n} within 2^-34 ulp of an f32 midpoint"))
    e24 = 2.0 ** 24
    out.append(_debug_row("LineBatch::wire_circle", _circle_ins((e24 + 2.0, 1.0, e24 + 2.0), 2.0, 12),
                          "12 segments: c + 2·(1/2) = 2^24 + 3, an f32 midpoint, at 30° and 60°"))
    out.append(_debug_row("LineBatch::wire_sphere", _circle_ins((e24 + 2.0, e24 + 6.0, -(e24 + 2.0)), 2.0, 12),
                          "12 segments: the three planes' Niven midpoints"))
    out.append(_debug_row("LineBatch::wire_circle", _circle_ins((-(e24 + 2.0), 0.0, e24 - 1.0), -2.0, 6),
                          "6 segments, negative radius: cos = ±1/2 onto midpoints"))
    # The same ties with the even neighbour on the other side, so that a value a hair off the midpoint, either way,
    # misrounds one of each pair: only the exact path rounds both.
    out.append(_debug_row("LineBatch::wire_circle", _circle_ins((e24 + 4.0, 1.0, e24 + 4.0), 2.0, 12),
                          "12 segments: c + 2·(1/2) = 2^24 + 5, the midpoint below an odd neighbour"))
    out.append(_debug_row("LineBatch::wire_circle", _circle_ins((-(e24 + 4.0), 0.0, e24 + 1.0), -2.0, 6),
                          "6 segments, negative radius: the other parity"))
    for h, sp in ((r32(0.3), r32(0.1)), (r32(0.6), r32(0.2)), (0.75, 0.25)):
        out.append(_debug_row("LineBatch::grid", f"{_gt(h)} {_gt(sp)} v:4 g:3f800000 g:3f800000 g:3f800000 g:3f800000",
                              f"grid {h!r} / {sp!r}: count ceil({float(_Q(h) / _Q(sp))!r})"))
    return out


def check_debug(name):
    """tests/golden/<name>.tsv (`debug` or `debug_collider`) against debug_reference (rederive_module); its .cr.tsv
    is folded in."""
    return rederive_module(
        name, "copies, the grid's count as the exact ceiling, and every coordinate at its exact value rounded once to "
        "f32: circle angles exactly 2πi/n, their sin and cos rational where Niven's theorem allows and decimal at a "
        "precision raised until the rounding is decided elsewhere (scripts/oracle/validate.py's debug_reference)",
        debug_reference, debug_extra_rows() if name == "debug" else [])


# ── primitives (ADR 0003): each vertex value its exact value rounded once ───────────────────────────────────────

_SC2PI = {}


def _sc2pi(t, digits):
    """_sincos_2pi(t mod 1, digits), cached: a mesh's vertices share their angles."""
    key = (t % 1, digits)
    if key not in _SC2PI:
        _SC2PI[key] = _sincos_2pi(key[0], digits)
    return _SC2PI[key]


def _trig_exact(t, which):
    """sin (which 0) or cos (which 1) of 2πt as a Fraction where Niven's theorem makes it rational, else None."""
    return (_NIVEN_SIN if which == 0 else _NIVEN_COS).get(t % 1)


def _prod_ref(scale, factors):
    """scale · Π f at its exact value rounded once: scale a positive Fraction, each f the sin (which 0) or cos (which 1)
    of 2πt for (t, which) in factors. Exact where every factor is rational. A zero factor (exact, +0) makes a signed
    zero: IEEE 754's product sign, the factors' signs xor-ed. Otherwise decimal, at a precision raised until the
    rounding is decided. A product of sines and cosines of rational multiples of π that is rational is a short dyadic
    such as 1/4 (sin 18°·cos 36°), never an f32 midpoint, so the loop ends."""
    ex = [_trig_exact(t, w) for t, w in factors]

    def approx(k, d):
        t, w = factors[k]
        sv, cv, err = _sc2pi(t, d)
        return (sv if w == 0 else cv), err
    if any(e == 0 for e in ex if e is not None):
        sign = 0
        for k, e in enumerate(ex):
            v = e if e is not None else approx(k, 40)[0]
            sign ^= 1 if v < 0 else 0
        return -0.0 if sign else 0.0
    if all(e is not None for e in ex):
        val = scale
        for e in ex:
            val *= e
        return _rn32_q(val)
    digits = 40
    while True:
        val, top = scale, scale
        for k, e in enumerate(ex):
            v, err = (e, _Q(0)) if e is not None else approx(k, digits)
            val *= v
            top *= abs(v) + err
        bound = top - abs(val)
        lo, hi = val - bound, val + bound
        if lo > 0 or hi < 0:
            a, b = _rn32_q(lo), _rn32_q(hi)
            if bits(a) == bits(b):
                return a
        digits *= 2
        if digits > 5000:
            raise ValueError(f"primitives reference: {factors} undecided at 5000 digits")


def _affine_ref(a, b, t, which):
    """a + b·f (Fractions a, b; f the sin or cos of 2πt) at its exact value rounded once, IEEE 754's zero signs."""
    e = _trig_exact(t, which)
    if e is not None:
        return _out(_zadd(_zq(a), _zmul(_zq(b), _zq(e))))
    digits = 40
    while True:
        sv, cv, err = _sc2pi(t, digits)
        val = a + b * (sv if which == 0 else cv)
        bound = abs(b) * err
        lo, hi = val - bound, val + bound
        if lo > 0 or hi < 0:
            x, y = _rn32_q(lo), _rn32_q(hi)
            if bits(x) == bits(y):
                return x
        digits *= 2


def _vtx_ref(pos, nrm, uv):
    return list(pos) + list(nrm) + list(uv) + WHITE4


def sphere_ref(seg, rings):
    """`sphere`: ring y at φ = π·y/rings (2π·y/(2·rings)), column x at θ = 2π·x/segments (π exact: ADR 0003's
    constants rule); the normal (sin φ cos θ, cos φ, sin φ sin θ), the position half of it, UV (x/segments,
    y/rings), each rounded once."""
    seg, rings = max(seg, 3), max(rings, 2)
    vs = []
    h = _Q(1, 2)
    for y in range(rings + 1):
        tp = _Q(y, 2 * rings)
        for x in range(seg + 1):
            tt = _Q(x, seg)
            sx, cy, sz = [(tp, 0), (tt, 1)], [(tp, 1)], [(tp, 0), (tt, 0)]
            vs.append(_vtx_ref((_prod_ref(h, sx), _prod_ref(h, cy), _prod_ref(h, sz)),
                               (_prod_ref(_Q(1), sx), _prod_ref(_Q(1), cy), _prod_ref(_Q(1), sz)),
                               (_rn32_q(_Q(x, seg)), _rn32_q(_Q(y, rings)))))
    return vs, lattice(rings, seg)


def cylinder_ref(seg):
    """`cylinder`: angle i exactly 2πi/segments; side rings (cos/2, ±1/2, sin/2), normal (cos, 0, sin), UV
    (i/segments, 0 or 1); caps at ±1/2, normal ±Y, ring UV (1/2 + cos/2, 1/2 + sin/2), each rounded once."""
    seg = max(seg, 3)
    h, one = _Q(1, 2), _Q(1)
    vs = []
    for yi in (0, 1):
        for i in range(seg + 1):
            t = _Q(i, seg)
            vs.append(_vtx_ref((_prod_ref(h, [(t, 1)]), yi - 0.5, _prod_ref(h, [(t, 0)])),
                               (_prod_ref(one, [(t, 1)]), 0.0, _prod_ref(one, [(t, 0)])),
                               (_rn32_q(_Q(i, seg)), float(yi))))
    idx = []
    ring = seg + 1
    for i in range(seg):
        idx += [i, i + ring, i + 1, i + ring, i + ring + 1, i + 1]
    for cy, ny, top in ((0.5, 1.0, True), (-0.5, -1.0, False)):
        center = len(vs)
        vs.append(_vtx_ref((0.0, cy, 0.0), (0.0, ny, 0.0), (0.5, 0.5)))
        for i in range(seg):
            t = _Q(i, seg)
            vs.append(_vtx_ref((_prod_ref(h, [(t, 1)]), cy, _prod_ref(h, [(t, 0)])), (0.0, ny, 0.0),
                               (_affine_ref(h, h, t, 1), _affine_ref(h, h, t, 0))))
        for i in range(seg):
            nxt = i + 1 if i + 1 < seg else 0
            idx += [center, center + 1 + nxt, center + 1 + i] if top else [center, center + 1 + i, center + 1 + nxt]
    return vs, idx


def plane_ref(divs):
    """`plane`: vertex (x, z) at (x/n − 1/2, 0, z/n − 1/2), UV (x/n, z/n), each rounded once."""
    divs = max(divs, 1)
    cols = divs + 1
    vs = []
    for z in range(cols):
        for x in range(cols):
            tx, tz = _Q(x, divs), _Q(z, divs)
            vs.append(_vtx_ref((_out(_zsub(_zq(tx), _ZHALF)), 0.0, _out(_zsub(_zq(tz), _ZHALF))), (0.0, 1.0, 0.0),
                               (_rn32_q(tx), _rn32_q(tz))))
    idx = []
    for z in range(divs):
        for x in range(divs):
            tl = z * cols + x
            idx += [tl, tl + cols, tl + 1, tl + 1, tl + cols, tl + cols + 1]
    return vs, idx


def primitives_reference(fn, ins, outs):
    """The correct outputs of one `primitives` row (ADR 0003): a fresh vertex and index list."""
    iv = i_values(ins)
    if fn == "cube":
        vs, idx = cube_ref()
    elif fn == "sphere":
        vs, idx = sphere_ref(*iv)
    elif fn == "plane":
        vs, idx = plane_ref(iv[0])
    elif fn == "cylinder":
        vs, idx = cylinder_ref(iv[0])
    else:
        raise KeyError(fn)
    f = flat(vs)
    return " ".join([f"v:{len(f)}"] + [_gt(v) for v in f] + [f"v:{len(idx)}"] + [f"i:{i}" for i in idx])


# Probe P19's sphere whose normal products come nearest an f32 midpoint among segments ≤ 64 and rings ≤ 64
# (scripts/probes/math/p19_sphere_ties.py): sin φ·cos θ at 2^-22.1 ulp from one, inside src/primitives.cyr's fast-path
# band, so its accurate path decides them.
P19_SPHERE_TIES = [(37, 64)]


def primitives_extra_rows():
    """Emitted `primitives` rows (ADR 0003) for what the recorded grid misses: probe P19's sphere; sphere(10, 10), whose
    sin 18°·cos 36° is exactly 1/4, a rational product of irrational factors; spheres and cylinders of 12 and 6, rich in
    Niven angles (exact 0, ±1/2, ±1, and their signed zeros); and a plane of 33 subdivisions (odd 2x − n quotients)."""
    out = []
    for seg, rings in P19_SPHERE_TIES:
        out.append(("sphere", f"i:{seg} i:{rings}", "-", f"{EMITTED}probe P19: sphere({seg}, {rings}), normals 2^-22 "
                    "ulp from f32 midpoints"))
    for seg, rings, what in ((10, 10, "sin 18°·cos 36° = 1/4 exactly"), (12, 12, "Niven angles"),
                             (6, 6, "Niven angles")):
        out.append(("sphere", f"i:{seg} i:{rings}", "-", f"{EMITTED}sphere({seg}, {rings}): {what}"))
    for seg in (12, 6):
        out.append(("cylinder", f"i:{seg}", "-", f"{EMITTED}cylinder({seg}): Niven angles"))
    out.append(("plane", "i:33", "-", f"{EMITTED}plane(33)"))
    return out


def check_primitives():
    """tests/golden/primitives.tsv against primitives_reference (rederive_module); primitives.e.tsv is retired."""
    return rederive_module(
        "primitives", "the cube's constants, and every position, normal and UV at its exact value rounded once to f32: "
        "the angles exactly π·y/rings and 2π·x/segments, their sin and cos rational where Niven's theorem allows and "
        "decimal elsewhere (scripts/oracle/validate.py's primitives_reference)", primitives_reference,
        primitives_extra_rows())


# ── viz: the correctness reference (ADR 0003) ─────────────────────────────────────────
# - unit_t is t = (v − min) / (max − min) at its exact value, rounded once to f32 and clamped to [0, 1]. Its guard
#   compares the exact range with f64::EPSILON (2^-52, exactly). signed_t and magnitude_t are v / s and |v| / s,
#   s = max(|min|, |max|) (exact), rounded once and clamped.
# - A zero takes IEEE 754's sign on the formula: v − min's (+0 for a cancellation), and f32::clamp keeps a −0. Infinite
#   bounds follow IEEE 754's special-value rules on the exact intermediates: a finite numerator over an infinite range
#   is a zero of its sign, ∞/∞ is NaN.
# - xz_heatmap_mesh's cell edges are origin + i·d and x0 + d = origin + (i + 1)·d, each at its exact value rounded once,
#   the zeros signed as Rust's operations sign them; its UVs are i / n. With an origin or step not finite: the f64
#   evaluation, exact there.
# - heat_rgba is the colour reference's heat map. The rest are exact operations: copies, clamps, integer products.
# - heightfield_mesh is the height-field section's (below).

_EPS64_Q = _Q(1, 2 ** 52)


def _clamp_kept(x, lo, hi):
    """f32::clamp on an f32 x: a NaN and a −0 kept."""
    if math.isnan(x) or lo <= x <= hi:
        return x
    return lo if x < lo else hi


def _zero_of(z):
    """A zero with the z-value z's sign."""
    return -0.0 if z[1] else 0.0


def unit_t_exact(v, mn, mx):
    """`unit_t` (v, min, max f64) at its exact value: see the section's notes."""
    if not math.isfinite(v) or math.isnan(mn) or math.isnan(mx):
        return 0.0
    if math.isinf(mn) or math.isinf(mx):
        rng = mx - mn                              # IEEE 754's, exact: ±∞ or NaN
        if math.isnan(rng) or rng <= 2.0 ** -52:
            return 0.0
        if math.isinf(mn):                         # min = −∞: (v + ∞) / ∞
            return math.nan
        return _zero_of(_zsub(_z(v), _z(mn)))      # a finite v − min over +∞
    r = _Q(mx) - _Q(mn)
    if r <= _EPS64_Q:
        return 0.0
    n = _zsub(_z(v), _z(mn))
    return _clamp_kept(_out((n[0] / r, n[1])), 0.0, 1.0)


def signed_t_exact(v, mn, mx, mag):
    """`signed_t` (mag false) or `magnitude_t` (mag true) at its exact value."""
    sc = abs_scale(mn, mx)
    if not math.isfinite(v) or math.isnan(sc) or sc <= 2.0 ** -52:
        return 0.0
    n = _z(abs(v)) if mag else _z(v)
    if math.isinf(sc):
        return _zero_of(n)
    q = _out((n[0] / _Q(sc), n[1]))
    return _clamp_kept(q, 0.0, 1.0) if mag else _clamp_kept(q, -1.0, 1.0)


def _xz_edges(o, i, d):
    """Cell i's two edges along one axis: origin + i·d and (that) + d, each rounded once to f32."""
    if not _finite(o, d):
        x0 = o + float(i) * d
        x1 = x0 + d
        if math.isfinite(x0) or math.isfinite(x1):
            raise ValueError("viz reference: a non-finite input gave a finite edge")
        return r32(x0), r32(x1)
    z0 = _zadd(_z(o), _zmul((_Q(i), 0), _z(d)))
    return _out(z0), _out(_zadd(z0, _z(d)))


def xz_ref(nx, nz, ox, oz, gy, dx, dz):
    """`xz_heatmap_mesh` with the golden rows' colour (ix / 16, iz / 16, 0.5, 1)."""
    if nx * nz == 0 or nx * nz >= 2 ** 64 or nx * nz > 0x3FFFFFFF:
        return [], []
    vs, idx = [], []
    for iz in range(nz):
        z0, z1 = _xz_edges(oz, iz, dz)
        v0, v1 = _rn32_q(_Q(iz, nz)), _rn32_q(_Q(iz + 1, nz))
        for ix in range(nx):
            col = [_rn32_q(_Q(ix, 16)), _rn32_q(_Q(iz, 16)), 0.5, 1.0]
            x0, x1 = _xz_edges(ox, ix, dx)
            u0, u1 = _rn32_q(_Q(ix, nx)), _rn32_q(_Q(ix + 1, nx))
            base = len(vs)
            for pos, uv in (((x0, gy, z0), (u0, v0)), ((x1, gy, z0), (u1, v0)), ((x1, gy, z1), (u1, v1)),
                            ((x0, gy, z1), (u0, v1))):
                vs.append(list(pos) + [0.0, 1.0, 0.0] + list(uv) + col)
            idx += [base + i for i in (0, 3, 2, 0, 2, 1)]
    return vs, idx


def _mesh_tokens(vs, idx):
    f = flat(vs)
    return " ".join([f"v:{len(f)}"] + [_gt(v) for v in f] + [f"v:{len(idx)}"] + [f"i:{i}" for i in idx])


def viz_reference(fn, ins, outs):
    """The correct outputs of one `viz` row (ADR 0003), as a token list."""
    toks = ins.split(" ")
    if fn in ("unit_t", "signed_t", "magnitude_t"):
        v, mn, mx = f64_tok_values(ins)
        return _gt(unit_t_exact(v, mn, mx) if fn == "unit_t" else signed_t_exact(v, mn, mx, fn == "magnitude_t"))
    if fn == "finite_min_max":
        lo = hi = None
        for v in (v for v in f64_tok_values(ins) if math.isfinite(v)):   # f64::min / max: a ±0 tie takes v
            lo = v if lo is None or not lo < v else lo
            hi = v if hi is None or not hi > v else hi
        return "n:" if lo is None else f"{_f64t(lo)} {_f64t(hi)}"
    if fn in ("grid_len", "grid_is_backed"):
        iv = i_values(ins)
        dims = iv if fn == "grid_len" else iv[:-1]
        prod = 1
        for d in dims:
            prod *= d
        if fn == "grid_len":
            return "n:" if prod >= 2 ** 64 else f"i:{prod}"
        return f"i:{1 if 0 < prod < 2 ** 64 and prod <= iv[-1] else 0}"
    if fn == "lattice_indices":
        idx = lattice(*i_values(ins))
        return " ".join([f"v:{len(idx)}"] + [f"i:{i}" for i in idx])
    if fn in ("heat_rgba", "signed_rgba"):
        t = g_values(ins)[0]
        c = _ref_heat_map(t) if fn == "heat_rgba" else signed_color(t)     # signed: copies and negations, exact
        return " ".join(["v:4"] + [_gt(x) for x in c[0:3]] + [toks[1]])
    if fn == "with_alpha":
        a = g_values(ins)[4]
        return " ".join(toks[0:4] + [_gt(_clamp_kept(a, 0.0, 1.0) if math.isfinite(a) else 0.0)])
    if fn == "xz_heatmap_mesh":
        nx, nz = i_values(ins)
        return _mesh_tokens(*xz_ref(nx, nz, *g_values(ins)[0:5]))
    if fn == "heightfield_mesh":
        cols, rows = i_values(ins)
        x = g_values(ins)
        return _mesh_tokens(*heightfield_ref(cols, rows, *x[0:4], x[4:]))
    raise KeyError(fn)


# Probe P20's normalizations whose f64 evaluation narrows to the wrong f32 (scripts/probes/math/p20_viz_ties.py): the
# f64 quotient lands on an f32 midpoint the exact one is beside. (fn, v, min, max), as f64 bits.
P20_VIZ_TIES = [
    ("unit_t", 0xc03b3285faa48fe4, 0xc04d227e8080969d, 0xc0243d5cd366a1f9),
    ("unit_t", 0xc03ce5cd220d69be, 0xc04b9900088baf57, 0xc02c9483aac2d951),
    ("unit_t", 0x402b78a91ea1e3b7, 0x4018476167a68af1, 0x404a4ab5761183f5),
    ("unit_t", 0xc01066719c6ffb80, 0xc054563d356b8d0b, 0x4048b94fb75b862d),
    ("signed_t", 0x4026723f114ed34b, 0xc074186e3893d50f, 0x4084186e3893d50f),
    ("signed_t", 0x3fc780779d0b293c, 0xc053ad001f330b93, 0x4063ad001f330b93),
    ("signed_t", 0x40741f74047ec250, 0xc07c02dae762fee3, 0x408c02dae762fee3),
    ("signed_t", 0xbffaa81985aca37c, 0xc06a38eb5285880d, 0x407a38eb5285880d),
    ("signed_t", 0xb775944b6e5d6fa8, 0xc05b591617464177, 0x406b591617464177),
    ("signed_t", 0x37b5957a5ebeb64c, 0xc07bb256732955b7, 0x408bb256732955b7),
    ("signed_t", 0x379f97e8ae0ee8fc, 0xc0695a9c3b6eac87, 0x40795a9c3b6eac87),
    ("signed_t", 0x378ebf2456e56e05, 0xc059fa34ab6c8221, 0x4069fa34ab6c8221),
    ("magnitude_t", 0xbf92786843b9a836, 0xc00765b822f9625d, 0x401765b822f9625d),
    ("magnitude_t", 0xc03a08236fb375e1, 0xc041bac29ba548bf, 0x4051bac29ba548bf),
    ("magnitude_t", 0xbff6c9088577d516, 0xc072356ecb4aae49, 0x4082356ecb4aae49),
    ("magnitude_t", 0xc01b906c0b2de5c1, 0xc0396a5a230409cb, 0x40496a5a230409cb),
    ("magnitude_t", 0xb79e50f82edcb903, 0xc07b856b4968253b, 0x408b856b4968253b),
    ("magnitude_t", 0xb7a39b9b7d361c35, 0xc068aa9792d238df, 0x4078aa9792d238df),
    ("magnitude_t", 0xb78d64861819edad, 0xc0625a3d3fc0447b, 0x40725a3d3fc0447b),
    ("magnitude_t", 0xb79100d0872a51fa, 0xc07766f877f82ec3, 0x408766f877f82ec3),
]

# Hand-built normalizations (fn, v, min, max as f64 bits, what): the guard on the exact range, a range past f64's
# largest (with t at an f32 midpoint, ± a term 2^-2098 that only exact arithmetic over the whole f64 range keeps),
# infinite bounds, and the zeros' signs.
VIZ_CORNERS = [
    ("unit_t", 0x3ca0000000000000, 0x8000000000000001, 0x3cb0000000000000,
     "range 2^-52 + 2^-1074 > f64::EPSILON (its f64 rounding is EPSILON)"),
    ("unit_t", 0x3ca0000000000000, 0x0000000000000000, 0x3cb0000000000000, "range exactly f64::EPSILON"),
    ("unit_t", 0x0000000000000000, 0xffe8000000000000, 0x7fe8000000000000, "range 3·2^1023, past f64's largest"),
    ("unit_t", 0x7fd0000000000000, 0xffe8000000000000, 0x7fe8000000000000, "v − min = 2^1024, past f64's largest"),
    ("unit_t", 0x7fe8000000000000, 0xffe8000000000000, 0x7ff0000000000000, "finite v − min = 3·2^1023 over +∞"),
    ("unit_t", 0xbff0000000000000, 0x0000000000000000, 0x7ff0000000000000, "negative v − min over +∞: −0"),
    ("unit_t", 0x3fe0000000000000, 0xfff0000000000000, 0x3ff0000000000000, "min = −∞: ∞/∞"),
    ("unit_t", 0x8000000000000000, 0x0000000000000000, 0x3ff0000000000000, "−0 − +0 = −0, kept by clamp"),
    ("unit_t", 0xb370000000000000, 0x0000000000000000, 0x3ff0000000000000, "t = −2^-200 rounds to −0"),
    ("unit_t", 0x3690000000000000, 0x0000000000000000, 0x3ff0000000000000, "t = 2^-150, a tie: +0"),
    ("unit_t", 0x3feffffff0000000, 0x0000000000000000, 0x3ff0000000000000, "t = 1 − 2^-25, a tie: 1"),
    ("unit_t", 0x0000000000000001, 0xffe0000010000000, 0x7fdfffffe0000000,
     "range 2^1024, t = (0.5 + 2^-25) + 2^-2098: just above an f32 midpoint"),
    ("unit_t", 0x8000000000000001, 0xffe0000010000000, 0x7fdfffffe0000000,
     "range 2^1024, t = (0.5 + 2^-25) − 2^-2098: just below an f32 midpoint"),
    ("unit_t", 0x0000000000000000, 0xffe0000010000000, 0x7fdfffffe0000000,
     "range 2^1024, t = 0.5 + 2^-25 exactly: a tie, to even"),
    ("signed_t", 0xbff0000000000000, 0xfff0000000000000, 0x0000000000000000, "scale +∞: −0"),
    ("signed_t", 0x8000000000000000, 0xbff0000000000000, 0x3ff0000000000000, "−0 / 1 = −0"),
    ("signed_t", 0x3ca0000000000000, 0x0000000000000000, 0x3cb0000000000001, "scale just above f64::EPSILON"),
    ("magnitude_t", 0x8000000000000000, 0xbff0000000000000, 0x3ff0000000000000, "|−0| = +0"),
]

# An xz_heatmap_mesh step, −16519105·2^-55 (24 bits; 65 · 16519105 = 2^30 + 1), whose 65th multiple puts an edge 2^-55
# past an f32 midpoint: 1 + 65·step = 1 − 2^-25 − 2^-55. Its f64 sum is the midpoint 1 − 2^-25, which ties to 1; the
# exact sum rounds to 1 − 2^-24.
_XZ_TIE_STEP = 0xaffc0fc1


def viz_extra_rows():
    """Emitted `viz` rows (ADR 0003) for what the recorded grid misses: probe P20's ties, VIZ_CORNERS, and heatmaps
    with an edge 2^-55 from an f32 midpoint (each axis), signed zeros, and infinite steps."""
    out = []
    for fn, v, mn, mx in P20_VIZ_TIES:
        out.append((fn, f"f:{v:016x} f:{mn:016x} f:{mx:016x}", "-", f"{EMITTED}probe P20: the f64 quotient is an f32 "
                    "midpoint, the exact one beside it"))
    for fn, v, mn, mx, what in VIZ_CORNERS:
        out.append((fn, f"f:{v:016x} f:{mn:016x} f:{mx:016x}", "-", f"{EMITTED}{what}"))
    one, step = "g:3f800000", f"g:{_XZ_TIE_STEP:08x}"
    out.append(("xz_heatmap_mesh", f"i:66 i:1 v:5 {one} g:3f800000 g:00000000 {step} g:3f800000",
                "-", f"{EMITTED}66 × 1: x edge 65 is 1 − 2^-25 − 2^-55"))
    out.append(("xz_heatmap_mesh", f"i:1 i:66 v:5 g:3f800000 {one} g:00000000 g:3f800000 {step}",
                "-", f"{EMITTED}1 × 66: z edge 65 is 1 − 2^-25 − 2^-55"))
    out.append(("xz_heatmap_mesh", "i:2 i:2 v:5 g:80000000 g:80000000 g:80000000 g:80000000 g:00000000",
                "-", f"{EMITTED}2 × 2: −0 origins, a −0 and a +0 step"))
    out.append(("xz_heatmap_mesh", "i:2 i:1 v:5 g:00000000 g:3f800000 g:7fc00000 g:7f800000 g:ff800000",
                "-", f"{EMITTED}2 × 1: steps +∞ and −∞ (0·∞ is NaN), y NaN"))
    out.append(("xz_heatmap_mesh", "i:7 i:3 v:5 g:bf800000 g:40400000 g:00000000 g:3dcccccd g:3eaaaaab",
                "-", f"{EMITTED}7 × 3: UVs i/7 and i/3"))
    return out


def check_viz():
    """tests/golden/viz.tsv against viz_reference (rederive_module); viz.e.tsv is retired."""
    return rederive_module(
        "viz", "each normalization's exact quotient rounded once to f32 and clamped, the heatmap's edges and UVs and "
        "the height field's positions, normals and UVs at their exact values rounded once, the colours the colour "
        "reference's, the sizes and indices exact (scripts/oracle/validate.py's viz_reference)", viz_reference,
        viz_extra_rows() + heightfield_extra_rows())


# ── heightfield_mesh and terrain: the correctness reference (ADR 0003) ────────────────────────────
# A vertex is (x, y, z), its normal (s, 1, s')/√(1 + s² + s'²), its UV (ix/(cols − 1), iz/(rows − 1)) and colour.
# - The slopes are neg_slope's exact values: s = (h[lo] − h[hi]) / span, span = (hi − lo)·d exactly. The guard takes the
#   exact span: NaN, or |span| ≤ f32::EPSILON (2^-23, the declared threshold), gives +0. An infinite span gives a zero
#   of the difference's sign over the span's. Each normal component is rounded once from its exact value (`_out`).
# - heightfield_mesh's struct fields and the heights its callback returns are inputs (f32); a non-finite height is +0.
#   Its x is origin + ix·dx rounded once, as the heatmap's edges.
# - generate_terrain's HeightField is its own intermediate, so its formula is exact end to end: vertex ix at
#   −ww·0.5 + ix·(ww/w) (Rust's order for the zeros' signs), the heights h·scale exactly (a non-finite product is +0,
#   a missing sample +0), the slopes over those exact heights and the span k·ww/w. y is h·scale rounded once, which
#   overflows to ±∞ where the exact height exceeds the largest f32. With a non-finite world size: Rust's operations
#   in f64, exact there.
# The zeros' signs follow Rust's operations (z-values).

_EPS32_Q = _Q(1, 2 ** 23)


def _hf_slope(hlo, hhi, k, d):
    """neg_slope's exact value as a z-value: (hlo − hhi) / (k·d), hlo and hhi z-values. d is the spacing: a z-value, or
    a float when it is not finite (NaN or ±∞)."""
    if isinstance(d, float):
        if math.isnan(d) or k == 0:                # a NaN span (0·∞ too)
            return _Z0
        diff = _zsub(hlo, hhi)
        return (_Q(0), diff[1] ^ (1 if d < 0 else 0))      # finite / ±∞
    span = _zmul((_Q(k), 0), d)
    if abs(span[0]) <= _EPS32_Q:
        return _Z0
    return _zdiv(_zsub(hlo, hhi), span)


def _hf_core(cols, rows, xs, zs, hz, ys, dx, dz, color):
    """The height-field mesh: per-column x and per-row z (f32), exact heights hz (z-values) with their output y (f32),
    spacings dx, dz (as _hf_slope takes them) and color(ix, iz, y)."""
    iu, iv = max(cols - 1, 1), max(rows - 1, 1)
    vs = []
    for iz in range(rows):
        for ix in range(cols):
            lo, hi = max(ix - 1, 0), min(ix + 1, cols - 1)
            sx = _hf_slope(hz[iz * cols + lo], hz[iz * cols + hi], hi - lo, dx)
            lo, hi = max(iz - 1, 0), min(iz + 1, rows - 1)
            sz = _hf_slope(hz[lo * cols + ix], hz[hi * cols + ix], hi - lo, dz)
            w = 1 + sx[0] * sx[0] + sz[0] * sz[0]
            y = ys[iz * cols + ix]
            vs.append([xs[ix], y, zs[iz], _out(sx, w), _out(_Z1, w), _out(sz, w), _rn32_q(_Q(ix, iu)),
                       _rn32_q(_Q(iz, iv))] + color(ix, iz, y))
    idx = []
    for iz in range(rows - 1):
        for ix in range(cols - 1):
            tl = iz * cols + ix
            idx += [tl, tl + cols, tl + 1, tl + 1, tl + cols, tl + cols + 1]
    return vs, idx


def _spacing(d):
    return _z(d) if math.isfinite(d) else d


def heightfield_ref(cols, rows, ox, oz, dx, dz, heights):
    """`heightfield_mesh` with the golden rows' callbacks: heights row-major, colour (y, ix, iz, 1)."""
    n = cols * rows
    if n == 0 or n > 0xFFFFFFFF:
        return [], []
    hs = [h if math.isfinite(h) else 0.0 for h in heights[:n]]
    xs = [_xz_edges(ox, ix, dx)[0] for ix in range(cols)]
    zs = [_xz_edges(oz, iz, dz)[0] for iz in range(rows)]
    return _hf_core(cols, rows, xs, zs, [_z(h) for h in hs], hs, _spacing(dx), _spacing(dz),
                    lambda ix, iz, y: [y, r32(float(ix)), r32(float(iz)), 1.0])


def _terrain_axis(world, cells):
    """generate_terrain's vertex coordinates along one axis (cells + 1 of them) and its spacing ww/w for _hf_slope."""
    if not math.isfinite(world):
        o, d = -world * 0.5, world / cells
        cs = [r32(o + float(i) * d) for i in range(cells + 1)]
        if any(math.isfinite(c) for c in cs):
            raise ValueError("terrain reference: a non-finite world size gave a finite coordinate")
        return cs, d
    o = _zmul(_zneg(_z(world)), _ZHALF)
    d = _zdiv(_z(world), (_Q(cells), 0))
    return [_out(_zadd(o, _zmul((_Q(i), 0), d))) for i in range(cells + 1)], d


def terrain_ref(w, d, ww, wd, scale, heights):
    """`generate_terrain`'s vertices and indices."""
    if w == 0 or d == 0:
        return [], []
    cols, rows = w + 1, d + 1
    xs, dx = _terrain_axis(ww, w)
    zs, dz = _terrain_axis(wd, d)
    hz = []
    for i in range(cols * rows):                   # a missing sample is Rust's literal 0.0, not 0·scale
        h = heights[i] if i < len(heights) else None
        hz.append(_zmul(_z(h), _z(scale)) if h is not None and _finite(h, scale) else _Z0)
    return _hf_core(cols, rows, xs, zs, hz, [_out(h) for h in hz], dx, dz, lambda ix, iz, y: list(WHITE4))


def terrain_reference(fn, ins, outs):
    """The correct outputs of one `terrain` row (ADR 0003)."""
    iv = i_values(ins)
    if fn == "TerrainConfig::default":
        return "i:64 i:64 v:3 g:42800000 g:42800000 g:41200000"      # 64, 64, 64.0, 64.0, 10.0
    if fn == "flat_heightmap":
        return f"i:{(iv[0] + 1) * (iv[1] + 1)}"
    if fn == "generate_terrain":
        x = g_values(ins)
        return _mesh_tokens(*terrain_ref(iv[0], iv[1], *x[0:3], x[3:]))
    raise KeyError(fn)


def _hf_ins(cols, rows, ox, oz, dx, dz, heights):
    return " ".join([f"i:{cols}", f"i:{rows}", "v:4"] + [_gt(v) for v in (ox, oz, dx, dz)] + [f"v:{len(heights)}"]
                    + [_gt(h) for h in heights])


def _terrain_ins(w, d, ww, wd, scale, heights):
    return " ".join([f"i:{w}", f"i:{d}", "v:3"] + [_gt(v) for v in (ww, wd, scale)] + [f"v:{len(heights)}"]
                    + [_gt(h) for h in heights])


# Probe P21's normals within 2^-31 to 2^-36 ulp of an f32 midpoint whose f64 evaluation narrows wrong
# (scripts/probes/math/p21_normal_ties.py): (component, h0, h1) as f32 bits, the slope h0 − h1 over a spacing of 1.
P21_NORMAL_TIES = [("x", 0x40583e22, 0x33addcb4), ("x", 0x3f892a7a, 0xb259497a),
                   ("y", 0x3f0d968b, 0xb2aee958), ("y", 0x3e9e7e6e, 0x32672fc8)]


def heightfield_extra_rows():
    """Emitted `heightfield_mesh` rows (ADR 0003): slopes whose f32 difference or square overflows, negative and
    infinite spacings, the span guard's edge, and an edge 2^-55 past an f32 midpoint."""
    big = from_bits(0x7F7FFFFF)                    # the largest f32
    rows = [
        ((2, 1, 0.0, 0.0, 1.0, 1.0, [big, -big]), "h[lo] − h[hi] = 2·(the largest f32): its f32 difference overflows"),
        ((2, 1, 0.0, 0.0, 1.0, 1.0, [2.0 ** 64, 0.0]), "slope 2^64: its f32 square overflows"),
        ((3, 2, 0.0, 0.0, -1.0, -0.5, [0.0] * 6), "flat, negative spacings: −0 slopes"),
        ((2, 2, 0.0, 0.0, math.inf, -math.inf, [1.0, 2.0, -3.0, 4.0]), "spacings +∞ and −∞"),
        ((3, 1, 0.0, 0.0, 2.0 ** -24, 1.0, [0.0, 1.0, 2.0]), "span 2·2^-24 = f32::EPSILON: the guard"),
        ((3, 1, 0.0, 0.0, from_bits(0x34000001), 1.0, [0.0, 1.0, 2.0]), "span just above f32::EPSILON"),
        ((66, 1, 1.0, 0.0, from_bits(_XZ_TIE_STEP), 1.0, [0.0] * 66), "x edge 65 is 1 − 2^-25 − 2^-55"),
    ]
    for which, h0, h1 in P21_NORMAL_TIES:
        rows.append(((2, 1, 0.0, 0.0, 1.0, 1.0, [from_bits(h0), from_bits(h1)]),
                     f"probe P21: normal {which} near an f32 midpoint"))
    which, h0, h1 = P21_NORMAL_TIES[0]
    rows.append(((1, 2, 0.0, 0.0, 1.0, 1.0, [from_bits(h0), from_bits(h1)]), "probe P21: normal z near an f32 midpoint"))
    return [("heightfield_mesh", _hf_ins(*a), "-", f"{EMITTED}{what}") for a, what in rows]


def terrain_extra_rows():
    """Emitted `generate_terrain` rows (ADR 0003): a far edge Rust's spacing misses, an exact f32 midpoint, a height
    past the largest f32, missing samples under a negative scale, and zero and infinite world sizes."""
    rows = [
        ((7, 3, 1.0, 1.0, 1.0, [0.0] * 32), "7 cells over 1: vertex i at (2i − 7)/14, which a spacing of RN(1/7) misses by up to 5 ulp"),
        ((8, 1, 5592407.0, 2.0, 1.0, [0.0] * 18), "x(1) = −3·5592407/8, an f32 midpoint: ties to even"),
        ((1, 1, 1.0, 1.0, 1e30, [1e10, 0.0, 0.0, 0.0]), "height 1e40 overflows f32: y = +∞, the slope finite"),
        ((2, 1, 2.0, 1.0, -1.0, [0.0, 1.0]), "scale −1, 4 samples missing: 0·−1 = −0, a missing one +0"),
        ((2, 2, 0.0, -0.0, 1.0, [1.0] * 9), "world sizes +0 and −0: every coordinate +0, the slopes guarded"),
        ((2, 1, math.inf, 1.0, 1.0, [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]), "world width +∞"),
    ]
    _w, h0, h1 = P21_NORMAL_TIES[1]
    hs = [from_bits(h0), from_bits(h1)] * 2
    rows.append(((1, 1, 1.0, 1.0, 1.0, hs), "probe P21: normal x near an f32 midpoint"))
    return [("generate_terrain", _terrain_ins(*a), "-", f"{EMITTED}{what}") for a, what in rows]


def check_terrain():
    """tests/golden/terrain.tsv against terrain_reference (rederive_module); terrain.e.tsv is retired."""
    return rederive_module(
        "terrain", "the default and the height map's length exact; every terrain position, normal and UV at its exact "
        "value rounded once: vertex i at −world/2 + i·world/cells, the heights h·scale exactly, the normals from the "
        "exact slopes (scripts/oracle/validate.py's terrain_reference)", terrain_reference, terrain_extra_rows())


# ── mesh helpers, and the measurement models ──────────────────────────────────────────────────────────────────────
# A model with an `f32` flag evaluates Rust's f32 sequence (true) or the f64-once method the port used before
# ADR 0003 (false). Neither is an expected value: the probes in scripts/probes/math/ use them to measure Rust and
# that method against the correctness reference.

EPS32 = from_bits(0x34000000)
WHITE4 = [1.0, 1.0, 1.0, 1.0]


def _q(f32):
    """The rounding after each operation: r32 for Rust's f32 path, none for the f64 path."""
    return r32 if f32 else (lambda x: x)


def vtx(pos, nrm, uv, col):
    return [r32(x) for x in list(pos) + list(nrm) + list(uv)] + list(col)


def lattice(rows, cols):
    out, stride = [], cols + 1
    for r in range(rows):
        for c in range(cols):
            tl = r * stride + c
            out += [tl, tl + 1, tl + stride, tl + 1, tl + stride + 1, tl + stride]
    return out


def xz_mesh(nx, nz, ox, oz, gy, dx, dz, f32, color=None):
    q = _q(f32)
    if nx == 0 or nz == 0:
        return [], []
    inx, inz = q(1.0 / nx), q(1.0 / nz)
    vs, idx = [], []
    for iz in range(nz):
        z0 = q(oz + q(iz * dz))
        z1 = q(z0 + dz)
        v0, v1 = q(iz * inz), q((iz + 1) * inz)
        for ix in range(nx):
            col = [r32(ix / 16.0), r32(iz / 16.0), 0.5, 1.0] if color is None else color(ix, iz)
            x0 = q(ox + q(ix * dx))
            x1 = q(x0 + dx)
            u0, u1 = q(ix * inx), q((ix + 1) * inx)
            base = len(vs)
            for pos, uv in (((x0, gy, z0), (u0, v0)), ((x1, gy, z0), (u1, v0)), ((x1, gy, z1), (u1, v1)), ((x0, gy, z1), (u0, v1))):
                vs.append(vtx(pos, (0.0, 1.0, 0.0), uv, col))
            idx += [base + i for i in (0, 3, 2, 0, 2, 1)]
    return vs, idx


def flat(vs):
    return [x for v in vs for x in v]


def unit_t_ref(v, mn, mx):
    rng = mx - mn
    if not math.isfinite(v) or math.isnan(rng) or rng <= 2.220446049250313e-16:
        return 0.0
    return clamp32(r32((v - mn) / rng), 0.0, 1.0)


def abs_scale(mn, mx):
    a, b = abs(mn), abs(mx)
    if math.isnan(a):
        return b
    if math.isnan(b):
        return a
    return a if a >= b else b


def signed_t_ref(v, mn, mx, mag):
    sc = abs_scale(mn, mx)
    if not math.isfinite(v) or math.isnan(sc) or sc <= 2.220446049250313e-16:
        return 0.0
    return clamp32(r32(abs(v) / sc), 0.0, 1.0) if mag else clamp32(r32(v / sc), -1.0, 1.0)


# ── animation (M3 part b) ─────────────────────────────────────────────────────────────────────────────────────────

F32_9995 = from_bits(0x3F7FDF3B)     # 0.9995f32
F32_1E_12 = from_bits(0x2B8CBCCC)    # 1e-12f32
IDENT4 = [0.0, 0.0, 0.0, 1.0]
IDENT16 = [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0]


class Rd:
    """Reads a token list in order (scripts/oracle/src/m_anim.rs's encodings)."""

    def __init__(self, text):
        self.t = [] if text == "-" else text.split(" ")
        self.k = 0

    def tok(self, kind):
        t = self.t[self.k]
        self.k += 1
        assert t.startswith(kind + ":"), (kind, t)
        return t[2:]

    def i(self):
        return int(self.tok("i"))

    def g(self):
        return from_bits(int(self.tok("g"), 16))

    def gs(self):
        return [self.g() for _ in range(int(self.tok("v")))]

    def f(self):
        return struct.unpack("<d", struct.pack("<Q", int(self.tok("f"), 16)))[0]

    def fs(self):
        return [self.f() for _ in range(int(self.tok("v")))]

    def nums_one(self):
        """One value, an f32 (`g:`) or an f64 (`f:`)."""
        return self.f() if self.t[self.k].startswith("f:") else self.g()

    def nums(self):
        """`v:n` then n values, each an f32 (`g:`) or an f64 (`f:`)."""
        return [self.f() if self.t[self.k].startswith("f:") else self.g() for _ in range(int(self.tok("v")))]

    def ints(self):
        return [self.i() for _ in range(int(self.tok("v")))]

    def track(self):
        return [(self.g(), self.gs()) for _ in range(self.i())]

    def joint(self):
        return {"parent": self.i(), "ib": self.gs(), "t": self.gs(), "r": self.gs(), "s": self.gs()}

    def skeleton(self):
        return [self.joint() for _ in range(self.i())]


def partition_point(keys, time):
    """Rust 1.100's `partition_point(|k| k.time <= time)`: its branch-free binary search, so an unsorted track gives
    Rust's index too."""
    size, base = len(keys), 0
    while size > 1:
        half = size // 2
        if keys[base + half][0] <= time:
            base += half
        size -= half
    return base + (1 if keys[base][0] <= time else 0)


def bracket_ref(keys, time):
    """("At", value) / ("Between", a, b, t), or None: Rust's `bracket` in f32 (probe P22's model of Rust)."""
    if not keys:
        return None
    if len(keys) == 1 or math.isnan(time) or time <= keys[0][0]:
        return ("At", keys[0][1])
    if time >= keys[-1][0]:
        return ("At", keys[-1][1])
    hi = min(max(partition_point(keys, time), 1), len(keys) - 1)
    a, b = keys[hi - 1], keys[hi]
    dt = r32(b[0] - a[0])
    t = clamp32(r32(r32(time - a[0]) / dt), 0.0, 1.0) if abs(dt) > F32_EPS else 0.0
    return ("Between", a[1], b[1], t)


_DEC_PREC = 80
_DEC_PI = None


def _dec_pi():
    """π to 80+ digits (Machin's formula), computed once."""
    global _DEC_PI
    if _DEC_PI is None:
        with decimal.localcontext() as ctx:
            ctx.prec = _DEC_PREC + 10

            def arctan_inv(n):
                x = decimal.Decimal(1) / n
                x2, s, t, k = x * x, decimal.Decimal(0), x, 0
                while t != 0:
                    s += t / (2 * k + 1) if k % 2 == 0 else -t / (2 * k + 1)
                    t *= x2
                    k += 1
                    if abs(t) < decimal.Decimal(10) ** -(_DEC_PREC + 8):
                        break
                return s
            _DEC_PI = 4 * (4 * arctan_inv(5) - arctan_inv(239))
    return _DEC_PI


def _dec_sin_cos(x):
    """(sin x, cos x) of the Decimal x to about 80 digits: reduced by 2π, then Taylor."""
    pi = _dec_pi()
    x = x - 2 * pi * (x / (2 * pi)).to_integral_value()
    s, c = decimal.Decimal(0), decimal.Decimal(0)
    term, k = x, 1
    while term != 0 and abs(term) > decimal.Decimal(10) ** -(_DEC_PREC + 5):
        s += term
        term = -term * x * x / ((2 * k) * (2 * k + 1))
        k += 1
    term, k = decimal.Decimal(1), 1
    while term != 0 and abs(term) > decimal.Decimal(10) ** -(_DEC_PREC + 5):
        c += term
        term = -term * x * x / ((2 * k - 1) * (2 * k))
        k += 1
    return s, c


def cr_sin(x):
    """sin x correctly rounded to f64 (exact decimal arithmetic, then Python's correctly rounded conversion)."""
    if not math.isfinite(x):
        return math.nan
    if x == 0.0:
        return x
    with decimal.localcontext() as ctx:
        ctx.prec = _DEC_PREC
        return float(_dec_sin_cos(decimal.Decimal(x))[0])


def cr_cos(x):
    """cos x correctly rounded to f64 (exact decimal arithmetic, then Python's correctly rounded conversion)."""
    if not math.isfinite(x):
        return math.nan
    with decimal.localcontext() as ctx:
        ctx.prec = _DEC_PREC
        return float(_dec_sin_cos(decimal.Decimal(x))[1])


def cr_acos(x):
    """acos x correctly rounded to f64: Newton on cos θ = x from glibc's acos, in 80-digit decimals."""
    if math.isnan(x) or abs(x) > 1.0:
        return math.nan
    if x == 1.0:
        return 0.0
    with decimal.localcontext() as ctx:
        ctx.prec = _DEC_PREC
        if x == -1.0:
            return float(_dec_pi())
        dx = decimal.Decimal(x)
        th = decimal.Decimal(math.acos(x))
        for _ in range(8):
            s, c = _dec_sin_cos(th)
            th = th + (c - dx) / s
        return float(th)


def sin64(x):
    return cr_sin(x)


def slerp64(a, b, t):
    """Rust's slerp in f64 from the f32 inputs (constants widened), with correctly rounded acos and sin (cr_acos,
    cr_sin: ganita's), rounded once (D4 rule b; src/animation.cyr)."""
    c = ((a[0] * b[0] + a[1] * b[1]) + a[2] * b[2]) + a[3] * b[3]
    if c < 0.0:
        b = [-x for x in b]
        c = -c
    if c > F32_9995:
        wa, wb = 1.0 - t, t
    else:
        cc = clamp32(c, -1.0, 1.0)
        th = cr_acos(cc)
        sn = sin64(th)
        wa = sin64((1.0 - t) * th) / sn if sn != 0.0 else math.nan
        wb = sin64(t * th) / sn if sn != 0.0 else math.nan
    q = [wa * x + wb * y for x, y in zip(a, b)]
    ln = math.sqrt(((q[0] * q[0] + q[1] * q[1]) + q[2] * q[2]) + q[3] * q[3]) if not math.isnan(q[0] + q[1] + q[2] + q[3]) else math.nan
    if math.isfinite(ln) and ln > F32_1E_12:
        return [r32(x / ln) for x in q]
    return list(IDENT4)


def build_ref(mode, times, width, flat_values):
    values = [flat_values[i:i + width] for i in range(0, len(flat_values), width)] if width else []
    if mode == 0:
        return list(zip(times, values))
    if mode == 2:
        return list(zip(times, values[1::3]))
    n = min(len(times), len(values))
    out = []
    for k in range(n):
        if k > 0:
            out.append((times[k], values[k - 1]))
        out.append((times[k], values[k]))
    return out


# ── animation: the correctness reference (ADR 0003) ───────────────────────────────────────────────
# - bracket's t is (time − ta) / (tb − ta) at its exact value rounded once, clamped to [0, 1] (a −0 kept), 0 where the
#   exact |tb − ta| ≤ f32::EPSILON (as declared). The key and its neighbour are Rust's partition point (comparisons
#   only). With a key time not finite: Rust's operations in f64, exact there (t is then ±0 or NaN).
# - interpolate_keyframes is va + (vb − va)·t with t that exact quotient, not bracket's rounded one (bracket is the
#   function's own step), rounded once; zeros signed as Rust's operations sign them. A non-finite value: f64, exact.
# - local_transform is compose_trs (math's reference): each entry's exact value rounded once, the translation copied.

def _bracket_exact(keys, time):
    """("At", value) / ("Between", a, b, t), t a z-value, or ("f", float) when the key times are not finite; None for
    no keys."""
    if not keys:
        return None
    if len(keys) == 1 or math.isnan(time) or time <= keys[0][0]:
        return ("At", keys[0][1])
    if time >= keys[-1][0]:
        return ("At", keys[-1][1])
    hi = min(max(partition_point(keys, time), 1), len(keys) - 1)
    a, b = keys[hi - 1], keys[hi]
    ta, tb = a[0], b[0]
    if not _finite(ta, tb, time):
        dt = tb - ta
        if not abs(dt) > F32_EPS:
            return ("Between", a[1], b[1], _Z0)
        tq = (time - ta) / dt
        if not (math.isnan(tq) or tq == 0.0):
            raise ValueError("animation reference: non-finite key times gave a finite nonzero t")
        return ("Between", a[1], b[1], ("f", tq))
    dt = _Q(tb) - _Q(ta)
    if not abs(dt) > _Q_EPS:
        return ("Between", a[1], b[1], _Z0)
    t = _zdiv(_zsub(_z(time), _z(ta)), (dt, 1 if dt < 0 else 0))
    if t[0] < 0:
        t = _Z0
    elif t[0] > 1:
        t = _Z1
    return ("Between", a[1], b[1], t)


def _t_out(t):
    return t[1] if t[0] == "f" else _out(t)


def _lerp_exact(br):
    """interpolate_keyframes's values from _bracket_exact's result."""
    if br is None:
        return []
    if br[0] == "At":
        return list(br[1])
    _, a, b, t = br
    out = []
    for x, y in zip(a, b):
        if t[0] == "f" or not _finite(x, y):
            tf = t[1] if t[0] == "f" else (-0.0 if t[1] else 0.0) if t[0] == 0 else float(t[0])
            v = x + (y - x) * tf                   # t is ±0 or NaN, or a value is not finite: exact in f64
            if not _finite(x, y) and math.isfinite(v):
                raise ValueError("animation reference: a non-finite lerp gave a finite value")
            out.append(r32(v))
        else:
            out.append(_out(_zadd(_z(x), _zmul(_zsub(_z(y), _z(x)), t))))
    return out


def _local_exact(j):
    """local_transform's 16 entries: compose_trs's, each at its exact value rounded once where its own inputs are
    finite, else the f64 evaluation (exact there: an infinity or NaN); the translation copied."""
    t, r, sc = j["t"], j["r"], j["s"]
    x, y, z, w = range(4)                          # indices into r
    # entry (column c, row i): its rotation term as (kind, components), kind 0: 1 − 2(p² + q²); +1/−1: 2(pq ± uv)
    rot = [(0, (y, z)), (1, (x, y, w, z)), (-1, (x, z, w, y)),
           (-1, (x, y, w, z)), (0, (x, z)), (1, (y, z, w, x)),
           (1, (x, z, w, y)), (-1, (y, z, w, x)), (0, (x, y))]
    two = (_Q(2), 0)
    out = []
    for c in range(3):
        for i in range(3):
            kind, ix = rot[3 * c + i]
            args = [r[k] for k in ix] + [sc[c]]
            if _finite(*args):
                v = [_z(r[k]) for k in ix]
                if kind == 0:
                    e = _zsub(_Z1, _zmul(two, _zadd(_zmul(v[0], v[0]), _zmul(v[1], v[1]))))
                else:
                    m1, m2 = _zmul(v[0], v[1]), _zmul(v[2], v[3])
                    e = _zmul(two, _zadd(m1, m2) if kind > 0 else _zsub(m1, m2))
                out.append(_out(_zmul(_z(sc[c]), e)))
            else:
                v = [r[k] for k in ix]
                e = 1.0 - 2.0 * (v[0] * v[0] + v[1] * v[1]) if kind == 0 else \
                    2.0 * (v[0] * v[1] + v[2] * v[3] if kind > 0 else v[0] * v[1] - v[2] * v[3])
                f = sc[c] * e
                if math.isfinite(f):
                    raise ValueError("animation reference: a non-finite input gave a finite entry")
                out.append(r32(f))
        out.append(0.0)
    return out + list(t) + [1.0]


# ── slerp's reference (Part 0c, ADR 0002 #45) ────────────────────────────────────────────────────
# slerp is its formula on exact values: c = a·b; b and c negated when c < 0; the nlerp weights (1 − t, t) when
# c > 0.9995f32, else sin((1 − t)θ)/sin θ and sin(tθ)/sin θ with θ = acos(c) (c then lies in [0, 0.9995f32], so the
# clamp never acts); q = wa·a + wb·b; q/|q| rounded once when |q| > 1e-12f32, else the identity. t is exact: an f32
# (slerp) or interpolate_rotation's exact quotient (bracket's t is its own step). Normalizing cancels a positive common
# factor of the weights, so where their ratio is rational the output is (αa + βb)/|αa + βb| for exact α, β, with
# |q|² = κ·|αa + βb|² for a rational κ: the nlerp branch; t = 0, ½ or 1; and θ = π/2 or π/3 (c = 0 or ½) with 2t an
# integer, where sin((1 − t)θ) and sin(tθ) are 0, ±½, ±√2/2, ±√3/2 or ±1 (Niven). Those rows are exact (Fractions).
# Elsewhere the weights are evaluated in decimal at increasing precision until each output rounds the same across
# its error bound (_slerp_ziv). Zeros are signed as Rust's operations sign them on the exact values; an exact zero
# weight sin(kπ), k ≠ 0, is +0. A non-finite input gives the identity: Rust's operations in f64 (exact there) then
# put ±∞ or NaN in c or in q.

_Q_9995 = _Q(F32_9995)
_Q_L2 = _Q(F32_1E_12) ** 2
_DPI = {}
_SIN_PI4 = (0, 1, 1, 1, 0, -1, -1, -1)            # sin(kπ/4), divided by √2/2 for an odd k
_SIN_PI6 = (0, _Q(1, 2), 1, 1, 1, _Q(1, 2), 0, _Q(-1, 2), -1, -1, -1, _Q(-1, 2))   # sin(kπ/6), by √3/2 for an even k


def _dpi(prec):
    """π as a Decimal to prec digits (Machin's formula), cached."""
    if prec not in _DPI:
        with decimal.localcontext() as ctx:
            ctx.prec = prec + 10
            eps = decimal.Decimal(10) ** -(prec + 8)

            def atan_inv(n):
                x = decimal.Decimal(1) / n
                x2, s, p, k = x * x, decimal.Decimal(0), x, 0
                while p > eps:
                    s += p / (2 * k + 1) if k % 2 == 0 else -p / (2 * k + 1)
                    p *= x2
                    k += 1
                return s
            _DPI[prec] = 4 * (4 * atan_inv(5) - atan_inv(239))
    return _DPI[prec]


def _dsc(x):
    """(sin x, cos x) for the Decimal x to the current context's precision: x reduced by π/2 (with π carried to the
    digits of x beyond it), then Taylor series."""
    D = decimal.Decimal
    prec = decimal.getcontext().prec
    mag = max(0, x.adjusted())
    with decimal.localcontext() as ctx:
        ctx.prec = prec + mag + 10
        h = _dpi(prec + mag + 10) / 2
        k = int((x / h).to_integral_value(rounding=decimal.ROUND_HALF_EVEN))
        r = x - k * h
        eps = D(10) ** -(prec + 5)
        s, c = D(0), D(0)
        term, n = r, 1
        while abs(term) > eps:
            s += term
            term = -term * r * r / ((n + 1) * (n + 2))
            n += 2
        term, n = D(1), 0
        while abs(term) > eps:
            c += term
            term = -term * r * r / ((n + 1) * (n + 2))
            n += 2
    s, c = ((s, c), (c, -s), (-s, -c), (-c, s))[k % 4]
    return +s, +c


def _dacos(c):
    """acos c for the Decimal c in [0, 1), to the current context's precision: Newton on cos θ = c from the f64 acos."""
    th = decimal.Decimal(math.acos(float(c)))
    eps = decimal.Decimal(10) ** -(decimal.getcontext().prec - 2)
    for _ in range(64):
        s, co = _dsc(th)
        d = (co - c) / s
        th += d
        if abs(d) < eps:
            break
    return th


def _dq(q):
    return decimal.Decimal(q.numerator) / decimal.Decimal(q.denominator)


def _slerp_nonfinite(a, b, t):
    """A non-finite input: Rust's operations in f64 (exact there). c is then ±∞ or NaN (a non-finite a or b), or t
    is, so a weight or a component of q is not finite, and the result is the identity."""
    c = ((a[0] * b[0] + a[1] * b[1]) + a[2] * b[2]) + a[3] * b[3]
    if c < 0.0:
        b, c = [-y for y in b], -c
    if c > F32_9995:
        wa, wb = 1.0 - t, t
    elif _finite(c, t):
        raise ValueError("slerp reference: finite inputs taken as non-finite")
    else:
        wa = wb = math.nan                             # acos(NaN), or sin(±∞)
    if _finite(*[wa * x + wb * y for x, y in zip(a, b)]):
        raise ValueError("slerp reference: a non-finite input gave a finite q")
    return list(IDENT4)


def _slerp_ziv(A, B, c, t):
    """slerp's outputs where its weights are transcendental: q = sin((1 − t)θ)·a + sin(tθ)·b (the common 1/sin θ
    dropped) in decimal at p digits plus the digits of t; each q_j within δ(|a_j| + |b_j|) of its exact value,
    δ = 10^(10 − p), so each output within (E_j + |x_j|·ΣE)/(|q| − ΣE). p grows until every output, and the guard
    |q|² > (1e-12f32)²·(1 − c²) (|q|/sin θ > 1e-12f32, sin θ = √(1 − c²)), is decided."""
    T = t[0]
    extra = len(str(abs(T.numerator) // T.denominator)) + 10
    s2 = 1 - c * c
    for p in (30, 60, 120, 240, 480, 960, 1920):
        with decimal.localcontext() as ctx:
            ctx.prec = p + extra
            th = _dacos(_dq(c))
            dt = _dq(T)
            u = _dsc((1 - dt) * th)[0]
            v = _dsc(dt * th)[0]
            q = [u * _dq(x[0]) + v * _dq(y[0]) for x, y in zip(A, B)]
            n = sum(x * x for x in q).sqrt()
        dl = _Q(1, 10 ** (p - 10))
        e = [dl * (abs(x[0]) + abs(y[0])) for x, y in zip(A, B)]
        es, nq = sum(e), _Q(n)
        if nq - es <= 0:
            continue
        lo2, hi2 = (nq - es) ** 2, (nq + es) ** 2
        if lo2 > _Q_L2 * s2:
            pass
        elif hi2 <= _Q_L2 * s2:
            return list(IDENT4)
        else:
            continue
        out = []
        for j in range(4):
            if A[j][0] == 0 and B[j][0] == 0:
                if abs(_Q(u)) <= dl or abs(_Q(v)) <= dl:
                    break
                neg = (int(u < 0) ^ A[j][1]) & (int(v < 0) ^ B[j][1])
                out.append(-0.0 if neg else 0.0)
                continue
            x = _Q(q[j]) / nq
            b = (e[j] + abs(x) * es) / (nq - es) * (1 + _Q(1, 10 ** (p - 12)))
            r0, r1 = _rn32_q(x - b), _rn32_q(x + b)
            if bits(r0) != bits(r1):
                break
            out.append(r0)
        if len(out) == 4:
            return out
    raise ValueError("slerp reference: undecided at 1920 digits")


def slerp_exact(a, b, t):
    """slerp's correct outputs (ADR 0003) for the f32 quaternions a and b at t: an f32 (float) or an exact z-value."""
    if isinstance(t, float):
        if not math.isfinite(t):
            return _slerp_nonfinite(a, b, t)
        t = _z(t)
    if not _finite(*a, *b):
        return _slerp_nonfinite(a, b, float(t[0]))
    A, B = [_z(x) for x in a], [_z(y) for y in b]
    c = sum(x[0] * y[0] for x, y in zip(A, B))
    if c < 0:
        B, c = [_zneg(y) for y in B], -c
    T, t2 = t[0], 2 * t[0]
    if c > _Q_9995:
        al, be, kappa = _zsub(_Z1, t), t, _Q(1)
    elif T == 0:
        al, be, kappa = _Z1, t, _Q(1)
    elif T == 1:
        al, be, kappa = _Z0, _Z1, _Q(1)
    elif t2 == 1:
        al, be, kappa = _Z1, _Z1, 1 / (2 * (1 + c))
    elif c in (0, _Q(1, 2)) and t2.denominator == 1:
        ku, kv = int(2 - t2), int(t2)
        tab, n = (_SIN_PI4, 8) if c == 0 else (_SIN_PI6, 12)
        kappa = _Q(1) if kv % 2 == 0 else _Q(1, 2) if c == 0 else _Q(4, 3)
        al, be = (_Q(tab[ku % n]), 0), (_Q(tab[kv % n]), 0)
        al, be = (al[0], int(al[0] < 0)), (be[0], int(be[0] < 0))
    else:
        return _slerp_ziv(A, B, c, t)
    q = [_zadd(_zmul(al, x), _zmul(be, y)) for x, y in zip(A, B)]
    s = sum(v[0] * v[0] for v in q)
    if not kappa * s > _Q_L2:
        return list(IDENT4)
    return [_out(v, s) for v in q]


def sample_exact(dur, channels, joints, time):
    """AnimationClip::sample's correct pose (each joint's translation, rotation, scale): the time wrapped into
    [0, duration) at its exact value, time − ⌊time/d⌋·d (fmod's exact remainder r, plus d when r < 0, not rounded: the
    wrap is sample's own step), then each channel's exact interpolation there. A non-finite time or a duration ≤ 0
    samples at 0; an infinite duration wraps a negative time to ∞, as Rust's operations do (exactly)."""
    if dur > 0.0 and math.isfinite(time):
        r = math.fmod(time, dur)                   # exact; an infinite duration: r + ∞ = ∞ (IEEE, exact there)
        w = r if r >= 0.0 or math.isnan(r) else (r + dur if math.isinf(dur) else _Q(r) + _Q(dur))
    else:
        w = 0.0
    pose = [[list(j["t"]), list(j["r"]), list(j["s"])] for j in joints]
    for ji, prop, keys in channels:
        if ji >= len(joints):
            continue
        v = rotation_keys_exact(keys, w) if prop == 1 else _lerp_exact(_bracket_exact(keys, w))
        if prop == 1 and len(v) >= 4:
            pose[ji][1] = v[0:4]
        elif prop != 1 and len(v) >= 3:
            pose[ji][0 if prop == 0 else 2] = v[0:3]
    return pose


def rotation_keys_exact(keys, time):
    """interpolate_rotation's correct values: slerp at the bracket's exact t when both keys have 4 components, else
    the exact lerp."""
    br = _bracket_exact(keys, time)
    if br is not None and br[0] == "Between" and len(br[1]) >= 4 and len(br[2]) >= 4:
        t = br[3]
        return slerp_exact(br[1][0:4], br[2][0:4], t[1] if t[0] == "f" else t)
    return _lerp_exact(br)

def _gs_tokens(vals):
    return " ".join([f"v:{len(vals)}"] + [_gt(v) for v in vals])


# ── animation's world transforms: the exact chain (ADR 0003) ──────────────────────────────────────
# A world transform is the product of the exact local matrices along its chain, rounded once: Rust's f32 world[parent]
# is the function's own intermediate. Values are dyadic rationals (m, e) = m·2^e, or a float ±∞ / NaN, with IEEE 754's
# special-value rules on the exact values (∞·0 is NaN, ∞ − ∞ is NaN). A root's output is its local transform's (its
# zeros signed as compose_trs's); every product's exact zero is +0, as mul_mat4's sum starts at +0.

def _xr(x):
    """An f32 (float) as an exact dyadic (m, e), or itself when not finite."""
    if not math.isfinite(x):
        return x
    if x == 0.0:
        return (0, 0)
    m, e = math.frexp(x)
    return (int(m * 2 ** 53), e - 53)


def _xr_mul(a, b):
    if isinstance(a, float) or isinstance(b, float):
        if (isinstance(a, float) and math.isnan(a)) or (isinstance(b, float) and math.isnan(b)):
            return math.nan
        sa = (a < 0) if isinstance(a, float) else (a[0] < 0)
        sb = (b < 0) if isinstance(b, float) else (b[0] < 0)
        if (not isinstance(a, float) and a[0] == 0) or (not isinstance(b, float) and b[0] == 0):
            return math.nan
        return -math.inf if sa != sb else math.inf
    return (a[0] * b[0], a[1] + b[1])


def _xr_add(a, b):
    if isinstance(a, float) or isinstance(b, float):
        if isinstance(a, float) and isinstance(b, float):
            return a + b                           # ∞ + ∞, ∞ − ∞ (NaN), NaN: IEEE 754's
        return a if isinstance(a, float) else b
    if a[0] == 0:
        return b
    if b[0] == 0:
        return a
    e = min(a[1], b[1])
    return ((a[0] << (a[1] - e)) + (b[0] << (b[1] - e)), e)


def _xr_round(v):
    """v rounded once to f32: an exact zero is +0."""
    if isinstance(v, float):
        return v
    return _rn32_q(_Q(v[0]) * _Q(2) ** v[1]) if v[0] != 0 else 0.0


def _xr_local(j):
    """local_transform's 16 entries exactly (compose_trs's formula), column-major."""
    x, y, z, w = (_xr(v) for v in j["r"])
    one, two = (1, 0), (2, 0)

    def one_minus(p, q):
        return _xr_add(one, _xr_mul((-2, 0), _xr_add(_xr_mul(p, p), _xr_mul(q, q))))

    def twice(p, q, u, v, sub):
        uv = _xr_mul(u, v)
        if sub:
            uv = _xr_mul((-1, 0), uv)
        return _xr_mul(two, _xr_add(_xr_mul(p, q), uv))
    rot = [one_minus(y, z), twice(x, y, w, z, 0), twice(x, z, w, y, 1),
           twice(x, y, w, z, 1), one_minus(x, z), twice(y, z, w, x, 0),
           twice(x, z, w, y, 0), twice(y, z, w, x, 1), one_minus(x, y)]
    out = []
    for c in range(3):
        sc = _xr(j["s"][c])
        out += [_xr_mul(sc, rot[3 * c + i]) for i in range(3)] + [(0, 0)]
    return out + [_xr(v) for v in j["t"]] + [(1, 0)]


def _xr_mul_mat4(a, b):
    """mul_mat4 on exact matrices (column-major: entry col·4 + row = Σ_k a[k·4 + row]·b[col·4 + k])."""
    out = []
    for col in range(4):
        for row in range(4):
            acc = (0, 0)
            for k in range(4):
                acc = _xr_add(acc, _xr_mul(a[k * 4 + row], b[col * 4 + k]))
            out.append(acc)
    return out


def world_exact(joints, resolve):
    """The first MAX_JOINTS joints' world transforms: (exact matrices, the parent each was multiplied by, or −1)."""
    js = joints[:128]
    n = len(js)
    world, via = [None] * n, [-1] * n
    if not resolve and all(j["parent"] < 0 or j["parent"] < i for i, j in enumerate(js)):
        for i, j in enumerate(js):
            if j["parent"] >= 0:
                world[i], via[i] = _xr_mul_mat4(world[j["parent"]], _xr_local(j)), j["parent"]
            else:
                world[i] = _xr_local(j)
        return world, via

    def parent_of(i):
        p = js[i]["parent"]
        return p if 0 <= p < n and p != i else None
    state = [0] * n
    for start in range(n):
        if state[start] == 2:
            continue
        chain, k = [], start
        while True:
            state[k] = 1
            chain.append(k)
            p = parent_of(k)
            if p is not None and state[p] == 0:
                k = p
            else:
                break
        for k in reversed(chain):
            p = parent_of(k)
            if p is not None and state[p] == 2:
                world[k], via[k] = _xr_mul_mat4(world[p], _xr_local(js[k])), p
            else:
                world[k] = _xr_local(js[k])
            state[k] = 2
    return world, via


def world_out(joints, resolve, joint_matrices):
    """world_transforms(_resolved) or compute_joint_matrices, each entry rounded once."""
    world, via = world_exact(joints, resolve)
    out = []
    for i, (m, j) in enumerate(zip(world, joints[:128])):
        if joint_matrices:
            out += [_xr_round(v) for v in _xr_mul_mat4(m, [_xr(v) for v in j["ib"]])]
        elif via[i] < 0:
            out += _local_exact(j)                 # a root: its local transform, zeros signed as compose_trs's
        else:
            out += [_xr_round(v) for v in m]
    return out


# Probe P22's brackets where Rust's f32 t is the wrong f32 (scripts/probes/math/p22_bracket_ties.py): (ta, tb, time) as
# f32 bits, ta a hair below zero so Rust's subtractions round.
P22_BRACKET_TIES = [(0xb519e47c, 0x4070c9a2, 0x40250091), (0xb561a14d, 0x40240f7d, 0x3f4be1ce),
                    (0xb510f9e9, 0x403c7035, 0x3fe6c555)]
# Probe P22's lerps (keys at 0 and 1) whose f64 evaluation narrows to the wrong f32: (va, vb, time) as f32 bits.
P22_LERP_TIES = [(0x329209a3, 0x3f3c2e36, 0x3eee91a3), (0xb2da2356, 0x3f91d32e, 0x3eed664f),
                 (0x3124945e, 0x3fdd869f, 0x3ee71e1c)]
# Probe P22's cancelling rotations: y the f32 nearest 1/√2, and z with 1 − 2(y² + z²) = 9.3·10^-10 (which Rust's f32
# sum rounds to 0) or 4.6·10^-15 (which the f64 evaluation narrows wrong too).
P22_CANCEL_YZ = (0x3f3504f3, 0x39074c17)
P22_CANCEL_YZ2 = (0x3f3504f3, 0x39092d22)


def _track_tokens(keys, time):
    out = [f"i:{len(keys)}"]
    for t, v in keys:
        out += [_gt(t), f"v:{len(v)}"] + [_gt(x) for x in v]
    return " ".join(out + [_gt(time)])


def _joint_tokens(t, r, sc, parent=-1, ib=None):
    ib = IDENT16 if ib is None else ib
    return " ".join([f"i:{parent}", _gs_tokens(ib), _gs_tokens(t), _gs_tokens(r), _gs_tokens(sc)])


def _skel_tokens(joints):
    """A skeleton's tokens: (parent, t, r, s[, ib]) per joint, the inverse bind the identity unless given."""
    out = [f"i:{len(joints)}"]
    for jt in joints:
        parent, t, r, sc = jt[0:4]
        ib = jt[4] if len(jt) > 4 else IDENT16
        out.append(_joint_tokens(t, r, sc, parent, ib))
    return " ".join(out)


def world_extra_rows():
    """Emitted world-transform rows (ADR 0003): chains whose f64 product can't decide an entry, so the port's exact
    fallback does; exact zeros under the mask; an infinite translation."""
    ident_q, one3 = [0.0, 0.0, 0.0, 1.0], [1.0, 1.0, 1.0]
    rows = [
        ([(-1, [1e6, 0.0, 0.0], [0.0, 0.0, 2.0 ** -30, 1.0], one3), (0, [-1e6, 0.0, 0.0], ident_q, one3)],
         "the child's x is 10^6·(1 − (1 − 2^-59)) = 1.7·10^-12: its f64 product is 0"),
        ([(-1, [1.0, 0.0, 0.0], ident_q, one3), (0, [2.0 ** -24, 0.0, 0.0], ident_q, one3),
          (1, [2.0 ** -60, 0.0, 0.0], ident_q, one3)],
         "x = 1 + 2^-24 + 2^-60, past a midpoint its f64 sum lands on"),
        ([(-1, [1.0, 0.0, 0.0], ident_q, one3), (0, [2.0 ** -24, 0.0, 0.0], ident_q, one3)],
         "x = 1 + 2^-24, an exact tie: to even"),
        ([(-1, [0.0, 0.0, 0.0], [0.5, 0.5, 0.5, 0.5], [-1.0, 1.0, 1.0]), (0, [1.0, 2.0, 3.0], [0.5, 0.5, 0.5, 0.5], one3),
          (1, [0.0, 0.0, 0.0], [0.5, 0.5, 0.5, 0.5], one3)],
         "120° turns: exact zeros (masked), a −0 in the root, +0 in its children"),
        ([(-1, [math.inf, 0.0, 0.0], ident_q, one3), (0, [1.0, 0.0, 0.0], ident_q, one3)],
         "an infinite translation: ∞, and ∞·0 = NaN in the joint matrices"),
        ([(-1, [1.0, 0.0, 0.0], [0.0, 0.0, 2.0 ** -30, 1.0], one3), (0, [2.0 ** -24, 0.0, 0.0], ident_q, one3),
          (1, [2.0 ** -90, 0.0, 0.0], ident_q, one3)],
         "x = 1 + 2^-24·(1 − 2^-59) + 2^-90, 2^-83 below a midpoint: the double-double tier's low parts decide"),
    ]
    out = []
    for joints, what in rows:
        for fn in ("world_transforms", "world_transforms_resolved", "Skeleton::compute_joint_matrices"):
            out.append((fn, _skel_tokens(joints), "-", f"{EMITTED}{what}"))
    rng = random.Random(23)                        # per-axis scales: the f64 bounds widen, the double-double tier decides
    chain = []
    for i in range(40):
        q = [rng.uniform(-1.0, 1.0) for _ in range(4)]
        nq = math.sqrt(sum(c * c for c in q))
        chain.append((i - 1, [r32(rng.uniform(-100.0, 100.0)) for _ in range(3)], [r32(c / nq) for c in q],
                      [r32(rng.uniform(0.8, 1.25)) for _ in range(3)]))
    for fn in ("world_transforms", "world_transforms_resolved", "Skeleton::compute_joint_matrices"):
        out.append((fn, _skel_tokens(chain), "-", f"{EMITTED}40 joints, per-axis scales 0.8–1.25 (seeded)"))
    ib = [2.0, 0.0, 0.0, 0.0, 0.0, 0.5, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, -1e6, 3.0, 0.0, 1.0]
    out.append(("Skeleton::compute_joint_matrices",
                _skel_tokens([(-1, [1e6, 0.0, 0.0], [0.0, 0.0, 2.0 ** -30, 1.0], one3, ib)]), "-",
                f"{EMITTED}an inverse bind that cancels the root's x: 10^6 − 10^6 + ..."))
    return out


def animation_extra_rows():
    """Emitted `animation` rows (ADR 0003) for what the recorded grid misses: probe P22's brackets, the span guard
    at and just past f32::EPSILON, a lerp that cancels to 2^-24 and its zeros, and local transforms whose
    1 − 2(y² + z²) cancels."""
    f = from_bits
    out = []
    for ta, tb, time in P22_BRACKET_TIES:
        keys = [(f(ta), [0.0, 10.0, -1.0]), (f(tb), [1.0, -3.0, 7.0])]
        for fn in ("bracket", "interpolate_keyframes"):
            out.append((fn, _track_tokens(keys, f(time)), "-", f"{EMITTED}probe P22: Rust's f32 t is the wrong f32"))
    for ta, what in ((-(2.0 ** -100), "span 2^-23 + 2^-100 > f32::EPSILON (its f32 and f64 roundings are EPSILON)"),
                     (0.0, "span exactly f32::EPSILON")):
        keys = [(ta, [0.0, 4.0]), (2.0 ** -23, [1.0, -4.0])]
        for fn in ("bracket", "interpolate_keyframes"):
            out.append((fn, _track_tokens(keys, 2.0 ** -24), "-", f"{EMITTED}{what}"))
    keys = [(0.0, [1.0, 0.0, -0.0, 3.0]), (1.0, [f(0xbf7ffffe), -0.0, -0.0, 3.0])]
    out.append(("interpolate_keyframes", _track_tokens(keys, 0.5), "-",
                f"{EMITTED}1 + (−1 + 2^-23 − 1)·0.5 = 2^-24, and zeros: Rust's signs"))
    for va, vb, time in P22_LERP_TIES:
        out.append(("interpolate_keyframes", _track_tokens([(0.0, [f(va)]), (1.0, [f(vb)])], f(time)), "-",
                    f"{EMITTED}probe P22: the f64 evaluation narrows to the wrong f32"))
    for yz, what in ((P22_CANCEL_YZ, "9.3·10^-10, which Rust's f32 rounds to 0"),
                     (P22_CANCEL_YZ2, "4.6·10^-15, which the f64 evaluation narrows wrong")):
        y, z = (f(b) for b in yz)
        out.append(("local_transform", _joint_tokens([1.0, -2.0, 0.5], [0.0, y, z, 0.25], [1.0, 3.0, -2.0]), "-",
                    f"{EMITTED}probe P22: 1 − 2(y² + z²) = {what}"))
    out.append(("local_transform", _joint_tokens([0.0, 0.0, 0.0], [0.0, 0.5, 0.5, 0.0], [-2.0, 3.0, 1.0]), "-",
                f"{EMITTED}1 − 2(0.25 + 0.25) = +0, times −2: −0"))
    return out


# Probe P23 (scripts/probes/math/p23_slerp_ties.py): slerps (a, b, t as f32 bits) and rotation tracks (a, b at key
# times 0 and 3, the time) where a component cancels and the f64 evaluation narrows to the wrong f32; the _NLERP ones
# above c = 0.9995f32.
P23_SLERP_CANCEL = [
    ((0x3f04bc23, 0xbdd48739, 0x3f5686de, 0xbe09fb4a), (0x3e060267, 0xbe6dd851, 0xbf700650, 0x3dccdc4d), 0x3e99999a),
    ((0x3e08ddca, 0x3e966008, 0xbed7b0d6, 0x3f58fb89), (0x3e94f2c4, 0x3f515d8a, 0x3e494121, 0x3e939c9b), 0x3f333333),
    ((0xbeb9239b, 0x3eb48ba3, 0x3f444f4b, 0x3ecac85e), (0x3edc895a, 0x3f679568, 0x3e8bd8de, 0xbdb3febc), 0x3ee66666),
    ((0xbf340c0a, 0xbe8513bd, 0xbe7701a6, 0xbf1dba9d), (0x3d8a7ebb, 0x3f72194c, 0x3e25c8b6, 0x3e8c13af), 0x49742400),
    ((0xbea9a6e4, 0xbeff16ad, 0x3ed0a26e, 0x3f309c0a), (0x3d850a13, 0xbe268b1b, 0x3f745d64, 0xbe76f4fb), 0xd42e9f7c),
]
P23_NLERP_CANCEL = [
    ((0x3a1da277, 0xbd3eff52, 0xbf30b352, 0x3f38d6b7), (0xbd45c8c1, 0xbd3effa7, 0xbf30b327, 0x3f38d62a), 0x3c4985f1),
]
P23_ROT_NLERP = [
    ((0x3bfea01e, 0xbe18fca3, 0xbce53d08, 0xbf7cfa24), (0xbc267c64, 0xbe18fac0, 0xbce53148, 0xbf7cfa97), 0x3fa66666),
]
P23_ROT_CANCEL = [
    ((0xbee5f8bb, 0xbe0821a2, 0xbe88afc5, 0x3f579ab5), (0xbf220e25, 0x3e99450c, 0xbdfe3abb, 0x3f0ec52d), 0x3f666666),
    ((0xbe807734, 0x3e2a426e, 0x3e95a412, 0x3f68612d), (0xbf181519, 0xbf127e7a, 0xbdee39cf, 0x3f03166d), 0x400ccccd),
]


def _slerp_tokens(a, b, t):
    return " ".join([f"v:4"] + [_gt(x) for x in a] + ["v:4"] + [_gt(y) for y in b] + [_gt(t)])


def slerp_extra_rows():
    """Emitted `slerp` and `interpolate_rotation` rows (ADR 0003): probe P23's cancellations, the exact zeros (a
    cancellation, a zero weight, signed zeros), the guard at and just past its edge, and t far outside [0, 1]."""
    f = from_bits
    out = []
    for a, b, t in P23_SLERP_CANCEL:
        out.append(("slerp", _slerp_tokens([f(x) for x in a], [f(y) for y in b], f(t)), "-",
                    f"{EMITTED}probe P23: a component cancels; the f64 evaluation narrows to the wrong f32"))
    for a, b, t in P23_NLERP_CANCEL:
        out.append(("slerp", _slerp_tokens([f(x) for x in a], [f(y) for y in b], f(t)), "-",
                    f"{EMITTED}probe P23: nlerp; x cancels; the f64 evaluation narrows to the wrong f32"))
    for a, b, time in P23_ROT_CANCEL + P23_ROT_NLERP:
        keys = [(0.0, [f(x) for x in a]), (3.0, [f(y) for y in b])]
        out.append(("interpolate_rotation", _track_tokens(keys, f(time)), "-",
                    f"{EMITTED}probe P23: t = time/3 exactly; a component cancels"))
    s6, s8, lv = r32(0.6), r32(0.8), F32_1E_12
    rows = [
        ([s6, 0.0, 0.0, s8], [-s6, 0.0, 0.0, s8], 0.5, "t = ½: x cancels exactly to +0"),
        ([s6, -0.0, 0.0, s8], [-s6, -0.0, 0.0, s8], 0.5, "t = ½: y is (−0) + (−0) = −0"),
        ([2.0 ** -10, 0.0, 0.0, 1.0], [-3 * 2.0 ** -10, 0.0, 0.0, 1.0], 0.25, "nlerp: ¾·2^-10 − ¾·2^-10 = +0"),
        ([0.5, 0.5, 0.5, 0.5], [0.5, 0.5, 0.5, -0.5], 2.0, "c = ½, t = 2: q ∝ b − a, x, y, z cancel to +0"),
        ([-s6, 0.0, 0.0, s8], [0.0, s6, s8, 0.0], 3.0, "c = 0, t = 3: sin(−π) = +0, so x = (−0) + (−0) = −0"),
        ([-0.0, 0.0, s6, s8], [-0.0, 0.0, -s6, s8], 0.3, "x = u·(−0) + v·(−0) = −0"),
        ([-0.0, 0.0, s6, s8], [-0.0, 0.0, -s6, s8], -0.5, "v < 0: x = (−0) + (+0) = +0"),
        ([0.0, -0.0, s6, s8], [1.0, 0.0, 0.0, 0.0], -0.0, "t = −0: x = (+0) + (−0) = +0, y = (−0) + (−0) = −0"),
        ([lv, 0.0, 0.0, 0.0], [1.0, 0.0, 0.0, 0.0], 0.0, "t = 0: |q| = 1e-12f32 exactly, not above it: identity"),
        ([_next32(lv), 0.0, 0.0, 0.0], [1.0, 0.0, 0.0, 0.0], 0.0, "t = 0: |q| one ulp above 1e-12f32"),
        ([lv, 0.0, 0.0, 0.0], [0.0, lv, 0.0, 0.0], 0.5, "t = ½, c = 0: len = |a + b|/√2 = 1e-12f32 exactly: identity"),
        ([lv, 0.0, 0.0, 0.0], [0.0, _next32(lv), 0.0, 0.0], 0.5, "t = ½, c = 0: len just above 1e-12f32"),
        ([2.0 ** -140, 0.0, 0.0, 1.0], [2.0 ** -140, 0.0, s6, s8], 0.3, "x subnormal"),
        ([0.0, 0.0, 0.0, 1.0], [0.0, 0.0, s6, s8], 1e6, "t = 10^6: arguments reduced by multiples of π/2"),
    ]
    for a, b, t, what in rows:
        out.append(("slerp", _slerp_tokens(a, b, r32(t)), "-", f"{EMITTED}{what}"))
    keys = [(0.0, [2.0 ** -10, 0.0, 0.0, 1.0]), (3.0, [-(2.0 ** -9), 0.0, 0.0, 1.0])]
    out.append(("interpolate_rotation", _track_tokens(keys, 1.0), "-",
                f"{EMITTED}nlerp at t = 1/3: ⅔·2^-10 − ⅓·2^-9 = +0"))
    keys = [(0.0, [0.0, 0.0, 0.0, 1.0]), (2.0, [0.0, 0.0, s6, s8])]
    out.append(("interpolate_rotation", _track_tokens(keys, 1.0), "-", f"{EMITTED}t = 1/2 from keys at 0 and 2"))
    return out


def _sample_tokens(dur, channels, joints, time):
    out = [_gt(dur), f"i:{len(channels)}"]
    for ji, prop, keys in channels:
        out += [f"i:{ji}", f"i:{prop}", f"i:{len(keys)}"]
        for t, v in keys:
            out += [_gt(t), f"v:{len(v)}"] + [_gt(x) for x in v]
    return " ".join(out + [_skel_tokens(joints), _gt(time)])


def sample_extra_rows():
    """Emitted `AnimationClip::sample` rows (ADR 0003): times whose exact wrap Rust's f32 rem_euclid rounds: to the
    duration itself (−2^-30 and −2^-149 mod 2), and to a key (1 − 2^-24 − 2 wraps to 1 + 2^-24, an f64 but not an
    f32). −2^-149 mod 2 = 2 − 2^-149 is not an f64 either."""
    f = from_bits
    j1 = [(-1, [0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0], [1.0, 1.0, 1.0])]
    z3, o3 = [0.0, 0.0, 0.0], [1.0, 1.0, 1.0]
    a, b = [2.0 ** -10, 0.0, 0.0, 1.0], [0.0, 0.0, 0.0, 1.0]
    s6, s8 = r32(0.6), r32(0.8)
    rows = [
        ([(0, 0, [(0.0, z3), (f(0x3FFFFFF0), z3), (2.0, o3)])], f(0xB0800000),
         "−2^-30 wraps to 2 − 2^-30, not 2: t = 1 − 2^-11 on the last span"),
        ([(0, 0, [(0.0, o3), (f(0x3FFFFFFE), o3), (2.0, z3)]),
          (0, 1, [(0.0, a), (f(0x3FFFFFFE), a), (2.0, b)])], f(0x80000001),
         "−2^-149 wraps to 2 − 2^-149 (no f64): 2^-127 left of 1 → 0, and of the nlerp's x"),
        ([(0, 0, [(0.0, [3.0, 3.0, 3.0]), (1.0, [f(0x3F8CCCCD)] * 3), (2.0, [f(0x40133333)] * 3)]),
          (0, 1, [(0.0, b), (1.0, b), (2.0, [0.0, 0.0, s6, s8])]),
          (0, 2, [(0.0, o3), (1.0, o3), (2.0, [2.0, 2.0, 2.0])])], f(0xBF7FFFFF),
         "1 − 2^-24 − 2 wraps to 1 + 2^-24 (an f64, not an f32): t = 2^-24 past the key at 1"),
    ]
    return [("AnimationClip::sample", _sample_tokens(2.0, ch, j1, t), "-", f"{EMITTED}{what}") for ch, t, what in rows]


def check_animation():
    """tests/golden/animation.tsv against animation_reference (rederive_module): every function at its exact value
    rounded once."""
    return rederive_module(
        "animation", "each bracket's t, interpolated value, slerp, local and world transform, joint matrix and sampled "
        "pose at its exact value rounded once (scripts/oracle/validate.py's animation_reference)", animation_reference,
        animation_extra_rows() + world_extra_rows() + slerp_extra_rows() + sample_extra_rows())


def animation_reference(fn, ins, outs):
    """The correct outputs of one `animation` row (ADR 0003)."""
    rd = Rd(ins)
    if fn == "Joint::default":                     # Rust's `impl Default for Joint`
        return _joint_tokens([0.0] * 3, IDENT4, [1.0] * 3, -1, IDENT16)
    if fn == "JointUniforms::default":
        return _gs_tokens([0.0] * 4) + " " + _gs_tokens(IDENT16 * 128)
    if fn == "JointUniforms::set_joints":          # the first min(n, 128) matrices, the rest the identity
        n, ms = rd.i(), rd.gs()
        c = min(n, 128)
        return _gs_tokens([float(c), 0.0, 0.0, 0.0]) + " " + _gs_tokens(ms[:16 * c] + IDENT16 * (128 - c))
    if fn == "build_keyframes":                    # glTF sampler pairing (build_ref)
        mode, times, width, vals = rd.i(), rd.gs(), rd.i(), rd.gs()
        ref = build_ref(mode, times, width, vals)
        return " ".join([f"i:{len(ref)}"] + [_gt(t) + " " + _gs_tokens(v) for t, v in ref])
    if fn in ("bracket", "interpolate_keyframes"):
        keys, time = rd.track(), rd.g()
        br = _bracket_exact(keys, time)
        if fn == "interpolate_keyframes":
            return _gs_tokens(_lerp_exact(br))
        if br is None:
            return "n:"
        if br[0] == "At":
            return "s:At " + _gs_tokens(br[1])
        return "s:Between " + _gs_tokens(br[1]) + " " + _gs_tokens(br[2]) + " " + _gt(_t_out(br[3]))
    if fn == "local_transform":
        return _gs_tokens(_local_exact(rd.joint()))
    if fn == "slerp":
        a, b, t = rd.gs(), rd.gs(), rd.g()
        return _gs_tokens(slerp_exact(a, b, t))
    if fn == "interpolate_rotation":
        keys, time = rd.track(), rd.g()
        return _gs_tokens(rotation_keys_exact(keys, time))
    if fn == "AnimationClip::sample":
        dur = rd.g()
        channels = [(rd.i(), rd.i(), rd.track()) for _ in range(rd.i())]
        joints, time = rd.skeleton(), rd.g()
        return _gs_tokens([v for p in sample_exact(dur, channels, joints, time) for part in p for v in part])
    if fn in ("world_transforms", "world_transforms_resolved", "Skeleton::compute_joint_matrices"):
        return _gs_tokens(world_out(rd.skeleton(), fn == "world_transforms_resolved",
                                    fn == "Skeleton::compute_joint_matrices"))
    raise KeyError(fn)


# ── gltf (0e): the glTF 2.0 specification's model ─────────────────────────────────────────
# The expected verdict and outputs of soorat's two loaders come from an independent model of the glTF 2.0
# specification (https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html; its JSON schemas, with each enum closed as
# the normative Properties Reference lists it), never from gltf-json (ADR 0003). By the user's decision (2026-12-02),
# a document that breaks any MUST decidable exactly from its JSON and binary data is refused: the container (GLB 2:
# header, chunk order and alignment, the BIN chunk), the JSON Encoding rules (RFC 8259, UTF-8; an integer MAY be
# written 100.0 or 1e2; a duplicate key's later value wins; `extras` any type), the schema (`null` is not an optional
# property's value), every index in range, and the prose: buffer-view and accessor bounds, alignment and strides, the
# attribute, index, morph and animation-output type tables, counts per topology, min/max equal to the data, sparse
# indices increasing, animation inputs increasing and finite, the node hierarchy a forest, skins with a common
# ancestor, matrices with last row (0, 0, 0, 1) and no zero column or determinant. Not checked: the MUSTs with no
# exact test ("close to one", "unit within the margin of floating-point precision") and image contents.
# The readers: a triangle list with positions becomes vertices (position, normal, TEXCOORD_0, COLOR_0; implicit flat
# normals when NORMAL is absent) and indices; images are their bytes (a view's, a data URL's; external: empty).
# Normalized integers are c/k rounded once; JSON decimals their binary64, narrowed; a node matrix is decomposed as
# `Transform::decomposed` does with every step exact. Fixtures: tests/golden/gltf/ (the recorded 146, and
# scripts/oracle/gen_gltf.py's spec_* families).

# ── refusal ────────────────────────────────────────────────────────────────────────────

class GlRefuse(Exception):
    """The document breaks a glTF 2.0 MUST (or needs what the loader can't read); args[0] says which."""


def _no(cond, why):
    if cond:
        raise GlRefuse(why)


# ── JSON (RFC 8259 and the spec's JSON Encoding rules) ─────────────────────────────────────

class GlNum:
    """A JSON number: its decimal text, exact (rule 5: an integer property MAY be written 100.0 or 1e2)."""
    __slots__ = ("text", "d")

    def __init__(self, text):
        self.text = text
        self.d = decimal.Decimal(text)

    def is_int(self):
        return self.d == self.d.to_integral_value()

    def f64(self):
        return float(self.text)            # rule 7: the binary64 nearest the decimal (overflow: ±inf)

    def f32(self):
        return r32(self.f64())            # soorat's f32, narrowed once from that binary64

    def __repr__(self):
        return f"GlNum({self.text})"


def _reject_constant(c):
    raise GlRefuse(f"{c} is not JSON")


def gl_json(raw):
    """The RFC 8259 document in raw (UTF-8, rule 1): a duplicate key's later value wins (rule 4); numbers as GlNum."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise GlRefuse("the JSON is not UTF-8")
    old = sys.getrecursionlimit()
    sys.setrecursionlimit(max(old, 200000))
    try:
        return _json.loads(text, parse_float=GlNum, parse_int=GlNum, parse_constant=_reject_constant,
                           object_pairs_hook=dict)
    except ValueError as e:
        raise GlRefuse(f"not RFC 8259 JSON ({e})")
    finally:
        sys.setrecursionlimit(old)


# ── the container (GLB 2 or JSON text) ────────────────────────────────────────────────────

GLB_MAGIC, CHUNK_JSON, CHUNK_BIN = 0x46546C67, 0x4E4F534A, 0x004E4942


class GlDoc:
    def __init__(self, data):
        self.glb = data[:4] == b"glTF"
        self.bin = None
        if self.glb:
            text = self._glb(data)
        else:
            text = data
        self.root = gl_json(text)

    def _glb(self, data):
        _no(len(data) < 12, "a GLB header is 12 bytes")
        _magic, version, length = struct.unpack_from("<III", data, 0)
        _no(version != 2, f"GLB container version {version} (this loader reads version 2)")
        _no(length != len(data), f"the GLB header's length {length} is not the file's {len(data)}")
        chunks, off = [], 12
        while off < length:
            _no(length - off < 8, "a chunk header past the end of the GLB")
            cl, ct = struct.unpack_from("<II", data, off)
            _no(cl > length - off - 8, "a chunk past the end of the GLB")
            _no(cl % 4 != 0, "a chunk's end not 4-byte aligned")
            chunks.append((ct, data[off + 8:off + 8 + cl]))
            off += 8 + cl
        _no(not chunks or chunks[0][0] != CHUNK_JSON, "the first chunk is not JSON")
        for k, (ct, _) in enumerate(chunks[1:], 1):
            _no(ct == CHUNK_JSON, "a second JSON chunk")
            _no(ct == CHUNK_BIN and k != 1, "a BIN chunk not second")
        if len(chunks) > 1 and chunks[1][0] == CHUNK_BIN:
            self.bin = chunks[1][1]
        return chunks[0][1]


# ── the schema (the published JSON schemas; enums closed as the Properties Reference lists them) ──────────────────

VERSION_RE = r"^(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})$"
ID = ("id",)
COMPONENT_TYPES = (5120, 5121, 5122, 5123, 5125, 5126)
ACCESSOR_TYPES = ("SCALAR", "VEC2", "VEC3", "VEC4", "MAT2", "MAT3", "MAT4")


def _o(child, props, req=(), dep=None):
    p = {"extensions": ("ext",), "extras": ("any",)}
    if child:
        p["name"] = ("str", None, None)
    p.update(props)
    return {"props": p, "req": tuple(req), "dep": dep or {}}


def _arr(item, lo=None, hi=None, unique=False):
    return ("arr", item, lo, hi, unique)


def _int(lo=None, hi=None, mult=None, enum=None):
    return ("int", lo, hi, mult, enum)


def _num(lo=None, hi=None, xlo=None):
    return ("num", lo, hi, xlo)


def _str(enum=None, pattern=None):
    return ("str", enum, pattern)


_TEXINFO = {"index": ID, "texCoord": _int(0)}

GL_SCHEMA = {
    "glTF": _o(False, {
        "extensionsUsed": _arr(_str(), 1, None, True), "extensionsRequired": _arr(_str(), 1, None, True),
        "accessors": _arr(("obj", "accessor"), 1), "animations": _arr(("obj", "animation"), 1),
        "asset": ("obj", "asset"), "bufferViews": _arr(("obj", "bufferView"), 1), "buffers": _arr(("obj", "buffer"), 1),
        "cameras": _arr(("obj", "camera"), 1), "images": _arr(("obj", "image"), 1),
        "materials": _arr(("obj", "material"), 1), "meshes": _arr(("obj", "mesh"), 1), "nodes": _arr(("obj", "node"), 1),
        "samplers": _arr(("obj", "sampler"), 1), "scene": ID, "scenes": _arr(("obj", "scene"), 1),
        "skins": _arr(("obj", "skin"), 1), "textures": _arr(("obj", "texture"), 1)}, ["asset"], {"scene": ["scenes"]}),
    "accessor": _o(True, {
        "bufferView": ID, "byteOffset": _int(0), "componentType": _int(enum=COMPONENT_TYPES), "normalized": ("bool",),
        "count": _int(1), "type": _str(ACCESSOR_TYPES), "max": _arr(_num(), 1, 16), "min": _arr(_num(), 1, 16),
        "sparse": ("obj", "accessor.sparse")}, ["componentType", "count", "type"], {"byteOffset": ["bufferView"]}),
    "accessor.sparse": _o(False, {
        "count": _int(1), "indices": ("obj", "accessor.sparse.indices"), "values": ("obj", "accessor.sparse.values")},
        ["count", "indices", "values"]),
    "accessor.sparse.indices": _o(False, {"bufferView": ID, "byteOffset": _int(0),
                                          "componentType": _int(enum=(5121, 5123, 5125))}, ["bufferView", "componentType"]),
    "accessor.sparse.values": _o(False, {"bufferView": ID, "byteOffset": _int(0)}, ["bufferView"]),
    "animation": _o(True, {"channels": _arr(("obj", "animation.channel"), 1),
                           "samplers": _arr(("obj", "animation.sampler"), 1)}, ["channels", "samplers"]),
    "animation.channel": _o(False, {"sampler": ID, "target": ("obj", "animation.channel.target")}, ["sampler", "target"]),
    "animation.channel.target": _o(False, {"node": ID, "path": _str(("translation", "rotation", "scale", "weights"))},
                                   ["path"]),
    "animation.sampler": _o(False, {"input": ID, "interpolation": _str(("LINEAR", "STEP", "CUBICSPLINE")), "output": ID},
                            ["input", "output"]),
    "asset": _o(False, {"copyright": _str(), "generator": _str(), "version": _str(None, VERSION_RE),
                        "minVersion": _str(None, VERSION_RE)}, ["version"]),
    "buffer": _o(True, {"uri": _str(), "byteLength": _int(1)}, ["byteLength"]),
    "bufferView": _o(True, {"buffer": ID, "byteOffset": _int(0), "byteLength": _int(1), "byteStride": _int(4, 252, 4),
                            "target": _int(enum=(34962, 34963))}, ["buffer", "byteLength"]),
    "camera": _o(True, {"orthographic": ("obj", "camera.orthographic"), "perspective": ("obj", "camera.perspective"),
                        "type": _str(("perspective", "orthographic"))}, ["type"]),
    "camera.orthographic": _o(False, {"xmag": _num(), "ymag": _num(), "zfar": _num(xlo=0), "znear": _num(0)},
                              ["xmag", "ymag", "zfar", "znear"]),
    "camera.perspective": _o(False, {"aspectRatio": _num(xlo=0), "yfov": _num(xlo=0), "zfar": _num(xlo=0),
                                     "znear": _num(xlo=0)}, ["yfov", "znear"]),
    "image": _o(True, {"uri": _str(), "mimeType": _str(("image/jpeg", "image/png")), "bufferView": ID}, [],
                {"bufferView": ["mimeType"]}),
    "material": _o(True, {
        "pbrMetallicRoughness": ("obj", "material.pbrMetallicRoughness"), "normalTexture": ("obj", "material.normalTextureInfo"),
        "occlusionTexture": ("obj", "material.occlusionTextureInfo"), "emissiveTexture": ("obj", "material.textureInfo"),
        "emissiveFactor": _arr(_num(0, 1), 3, 3), "alphaMode": _str(("OPAQUE", "MASK", "BLEND")), "alphaCutoff": _num(0),
        "doubleSided": ("bool",)}),
    "material.pbrMetallicRoughness": _o(False, {
        "baseColorFactor": _arr(_num(0, 1), 4, 4), "baseColorTexture": ("obj", "material.textureInfo"),
        "metallicFactor": _num(0, 1), "roughnessFactor": _num(0, 1),
        "metallicRoughnessTexture": ("obj", "material.textureInfo")}),
    "material.textureInfo": _o(False, dict(_TEXINFO), ["index"]),
    "material.normalTextureInfo": _o(False, dict(_TEXINFO, scale=_num()), ["index"]),
    "material.occlusionTextureInfo": _o(False, dict(_TEXINFO, strength=_num(0, 1)), ["index"]),
    "mesh": _o(True, {"primitives": _arr(("obj", "mesh.primitive"), 1), "weights": _arr(_num(), 1)}, ["primitives"]),
    "mesh.primitive": _o(False, {"attributes": ("map", ID, 1), "indices": ID, "material": ID,
                                 "mode": _int(enum=(0, 1, 2, 3, 4, 5, 6)), "targets": _arr(("map", ID, 0), 1)},
                         ["attributes"]),
    "node": _o(True, {"camera": ID, "children": _arr(ID, 1, None, True), "skin": ID, "matrix": _arr(_num(), 16, 16),
                      "mesh": ID, "rotation": _arr(_num(-1, 1), 4, 4), "scale": _arr(_num(), 3, 3),
                      "translation": _arr(_num(), 3, 3), "weights": _arr(_num(), 1)}, [],
               {"skin": ["mesh"], "weights": ["mesh"]}),
    "sampler": _o(True, {"magFilter": _int(enum=(9728, 9729)),
                         "minFilter": _int(enum=(9728, 9729, 9984, 9985, 9986, 9987)),
                         "wrapS": _int(enum=(10497, 33071, 33648)), "wrapT": _int(enum=(10497, 33071, 33648))}),
    "scene": _o(True, {"nodes": _arr(ID, 1, None, True)}),
    "skin": _o(True, {"inverseBindMatrices": ID, "skeleton": ID, "joints": _arr(ID, 1, None, True)}, ["joints"]),
    "texture": _o(True, {"sampler": ID, "source": ID}),
}


def _is_num(v):
    return isinstance(v, GlNum)


def _ukey(v):
    """JSON Schema's equality for uniqueItems: numbers by value."""
    if isinstance(v, GlNum):
        return ("n", v.d.normalize() if v.d else decimal.Decimal(0))
    if isinstance(v, list):
        return ("a", tuple(_ukey(x) for x in v))
    if isinstance(v, dict):
        return ("o", tuple(sorted((k, _ukey(x)) for k, x in v.items())))
    return ("v", v)


def _val(v, t, path):
    kind = t[0]
    if kind == "any":
        return
    if kind == "ext":
        _no(not isinstance(v, dict), f"{path}: not an object")
        for k, x in v.items():
            _no(not isinstance(x, dict), f"{path}.{k}: an extension is not an object")
        return
    if kind in ("id", "int"):
        _no(not _is_num(v) or not v.is_int(), f"{path}: not an integer")
        lo, hi, mult, enum = (0, None, None, None) if kind == "id" else t[1:]
        _no(lo is not None and v.d < lo, f"{path}: below {lo}")
        _no(hi is not None and v.d > hi, f"{path}: above {hi}")
        _no(mult is not None and v.d % mult != 0, f"{path}: not a multiple of {mult}")
        _no(enum is not None and v.d not in enum, f"{path}: not an allowed value")
        return
    if kind == "num":
        _no(not _is_num(v), f"{path}: not a number")
        lo, hi, xlo = t[1:]
        _no(lo is not None and v.d < lo, f"{path}: below {lo}")
        _no(hi is not None and v.d > hi, f"{path}: above {hi}")
        _no(xlo is not None and v.d <= xlo, f"{path}: not above {xlo}")
        return
    if kind == "str":
        _no(not isinstance(v, str), f"{path}: not a string")
        enum, pattern = t[1:]
        _no(enum is not None and v not in enum, f"{path}: not an allowed value")
        _no(pattern is not None and not re.search(pattern, v), f"{path}: not a version string")
        return
    if kind == "bool":
        _no(not isinstance(v, bool), f"{path}: not a boolean")
        return
    if kind == "arr":
        _no(not isinstance(v, list), f"{path}: not an array")
        item, lo, hi, unique = t[1:]
        _no(lo is not None and len(v) < lo, f"{path}: fewer than {lo} items")
        _no(hi is not None and len(v) > hi, f"{path}: more than {hi} items")
        _no(unique and len({_ukey(x) for x in v}) != len(v), f"{path}: items not unique")
        for i, x in enumerate(v):
            _val(x, item, f"{path}[{i}]")
        return
    if kind == "map":
        _no(not isinstance(v, dict), f"{path}: not an object")
        _no(len(v) < t[2], f"{path}: empty")
        for k, x in v.items():
            _val(x, t[1], f"{path}.{k}")
        return
    if kind == "obj":
        _no(not isinstance(v, dict), f"{path}: not an object")
        s = GL_SCHEMA[t[1]]
        for r in s["req"]:
            _no(r not in v, f"{path}: no {r}")
        for k, deps in s["dep"].items():
            _no(k in v and any(d not in v for d in deps), f"{path}: {k} without {deps}")
        for k, x in v.items():
            if k in s["props"]:
                _val(x, s["props"][k], f"{path}.{k}")
        if t[1] == "node":
            _no("matrix" in v and any(k in v for k in ("translation", "rotation", "scale")),
                f"{path}: a matrix and TRS properties")
        if t[1] == "image":
            _no(("uri" in v) == ("bufferView" in v), f"{path}: not exactly one of uri and bufferView")
        return
    raise AssertionError(kind)


def gl_schema(root):
    _val(root, ("obj", "glTF"), "$")


# ── accessors' layout (§3.6.2) ─────────────────────────────────────────────────────────────

CSIZE = {5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4}
CFMT = {5120: "b", 5121: "B", 5122: "h", 5123: "H", 5125: "I", 5126: "f"}
NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT2": 4, "MAT3": 9, "MAT4": 16}
EFFECTIVE = {(5120, False): "sint8", (5120, True): "snorm8", (5121, False): "uint8", (5121, True): "unorm8",
             (5122, False): "sint16", (5122, True): "snorm16", (5123, False): "uint16", (5123, True): "unorm16",
             (5125, False): "uint32", (5126, False): "float32"}
INDEX_TYPES = {"uint8", "uint16", "uint32"}
RESTART = {"uint8": 255, "uint16": 65535, "uint32": 4294967295}
NORM = {"snorm8": (127, -127), "unorm8": (255, 0), "snorm16": (32767, -32767), "unorm16": (65535, 0)}

ATTR_TABLE = {"POSITION": ({"VEC3"}, {"float32"}), "NORMAL": ({"VEC3"}, {"float32"}),
              "TANGENT": ({"VEC4"}, {"float32"}), "TEXCOORD": ({"VEC2"}, {"float32", "unorm8", "unorm16"}),
              "COLOR": ({"VEC3", "VEC4"}, {"float32", "unorm8", "unorm16"}), "JOINTS": ({"VEC4"}, {"uint8", "uint16"}),
              "WEIGHTS": ({"VEC4"}, {"float32", "unorm8", "unorm16"})}
_SNU = {"float32", "snorm8", "snorm16", "unorm8", "unorm16"}
MORPH_TABLE = {"POSITION": ({"VEC3"}, {"float32"}), "NORMAL": ({"VEC3"}, {"float32"}),
               "TANGENT": ({"VEC3"}, {"float32"}), "TEXCOORD": ({"VEC2"}, _SNU), "COLOR": ({"VEC3", "VEC4"}, _SNU)}
OUTPUT_TABLE = {"translation": ("VEC3", {"float32"}), "rotation": ("VEC4", _SNU), "scale": ("VEC3", {"float32"}),
                "weights": ("SCALAR", _SNU)}
_INDEXED = ("TEXCOORD", "COLOR", "JOINTS", "WEIGHTS")
_SEM_RE = re.compile(r"^(TEXCOORD|COLOR|JOINTS|WEIGHTS)_(0|[1-9][0-9]{0,8})$")


def semantic(name):
    """(semantic, set) for a semantic this Specification defines, (None, None) for another name (application-specific,
    extension-defined, or outside the Specification: allowed); refuses an indexed name without a valid index."""
    if name in ("POSITION", "NORMAL", "TANGENT"):
        return name, None
    if name.startswith(tuple(s + "_" for s in _INDEXED)):
        m = _SEM_RE.match(name)
        _no(m is None, f"the attribute {name!r}: not a valid indexed semantic")
        return m.group(1), int(m.group(2))
    return None, None


def elem_size(ct, typ):
    cs = CSIZE[ct]
    if typ.startswith("MAT"):
        n = int(typ[3])
        return n * (-(-cs * n // 4) * 4)
    return cs * NCOMP[typ]


def comp_offsets(ct, typ):
    """Each component's byte offset in an element (column-major matrices, columns padded to 4 bytes)."""
    cs = CSIZE[ct]
    if typ.startswith("MAT"):
        n = int(typ[3])
        col = -(-cs * n // 4) * 4
        return [c * col + r * cs for c in range(n) for r in range(n)]
    return [k * cs for k in range(NCOMP[typ])]


def _i(v, dflt=None):
    return dflt if v is None else int(v.d)


def _parse_data_url(uri):
    """(media type, bytes) of a data: URL (RFC 2397: "data:" [mediatype] [";base64"] "," data), or None for another
    IRI or a data: URL that doesn't parse or decode: like an external file, a resource this loader can't resolve
    (§3.8.3: an image's content is then implementation-dependent; a buffer's data is unavailable). The media type is
    the text before the first ";" as written (RFC 2045: compared ignoring case). Percent-encoded data is the IRI's
    bytes, each "%" HEXDIG HEXDIG one byte (RFC 3986 §2.1) and each non-ASCII character its UTF-8 bytes (RFC 3987
    §3.1's mapping of an IRI to a URI)."""
    if not uri.lower().startswith("data:"):
        return None
    head, sep, body = uri[5:].partition(",")
    if not sep:
        return None
    parts = head.split(";")
    b64 = len(parts) > 1 and parts[-1].lower() == "base64"
    if b64:
        parts = parts[:-1]
    media = parts[0].lower() if parts[0] else "text/plain"
    try:
        if b64:
            return media, base64.b64decode(body, validate=True)
        raw = body.encode("utf-8")
    except ValueError:
        return None
    data, i = bytearray(), 0
    while i < len(raw):
        if raw[i] == 0x25:
            h = raw[i + 1:i + 3]
            if len(h) != 2 or any(c not in b"0123456789ABCDEFabcdef" for c in h):
                return None
            data.append(int(h, 16))
            i += 3
        else:
            data.append(raw[i])
            i += 1
    return media, bytes(data)


# ── the model ─────────────────────────────────────────────────────────────────────────────

def effective(a):
    return EFFECTIVE.get((_i(a["componentType"]), bool(a.get("normalized", False))))


class GlModel:
    """A glTF 2.0 document checked against every MUST decidable exactly from its JSON and binary data (refusing with
    GlRefuse), with readers for soorat's loaders."""

    def __init__(self, data):
        self.doc = GlDoc(data)
        self.r = self.doc.root
        gl_schema(self.r)
        self.coll = {k: self.r.get(k, []) for k in ("accessors", "animations", "buffers", "bufferViews", "cameras",
                                                    "images", "materials", "meshes", "nodes", "samplers", "scenes",
                                                    "skins", "textures")}
        self._refs()
        self._asset_and_extensions()
        self._buffers()
        self._uses()
        self._views()
        self._accessors()
        self._meshes()
        self._hierarchy()
        self._skins()
        self._animations()
        self._cameras()
        self._materials()

    def c(self, k):
        return self.coll[k]

    # ── references (§3.3: every index points at an existing element) ──
    def _refs(self):
        def chk(v, coll, path, within=None):
            if v is None:
                return
            n = len(within) if within is not None else len(self.c(coll))
            _no(v.d >= n, f"{path}: index {v.text} out of range ({n} {coll})")

        r = self.r
        chk(r.get("scene"), "scenes", "$.scene")
        for i, s in enumerate(self.c("scenes")):
            for k, x in enumerate(s.get("nodes", [])):
                chk(x, "nodes", f"scenes[{i}].nodes[{k}]")
        for i, n in enumerate(self.c("nodes")):
            chk(n.get("camera"), "cameras", f"nodes[{i}].camera")
            chk(n.get("mesh"), "meshes", f"nodes[{i}].mesh")
            chk(n.get("skin"), "skins", f"nodes[{i}].skin")
            for k, x in enumerate(n.get("children", [])):
                chk(x, "nodes", f"nodes[{i}].children[{k}]")
        for i, s in enumerate(self.c("skins")):
            chk(s.get("inverseBindMatrices"), "accessors", f"skins[{i}].inverseBindMatrices")
            chk(s.get("skeleton"), "nodes", f"skins[{i}].skeleton")
            for k, x in enumerate(s["joints"]):
                chk(x, "nodes", f"skins[{i}].joints[{k}]")
        for i, m in enumerate(self.c("meshes")):
            for j, p in enumerate(m["primitives"]):
                for k, x in p["attributes"].items():
                    chk(x, "accessors", f"meshes[{i}].primitives[{j}].attributes.{k}")
                chk(p.get("indices"), "accessors", f"meshes[{i}].primitives[{j}].indices")
                chk(p.get("material"), "materials", f"meshes[{i}].primitives[{j}].material")
                for t, tg in enumerate(p.get("targets", [])):
                    for k, x in tg.items():
                        chk(x, "accessors", f"meshes[{i}].primitives[{j}].targets[{t}].{k}")
        for i, a in enumerate(self.c("accessors")):
            chk(a.get("bufferView"), "bufferViews", f"accessors[{i}].bufferView")
            if "sparse" in a:
                chk(a["sparse"]["indices"]["bufferView"], "bufferViews", f"accessors[{i}].sparse.indices.bufferView")
                chk(a["sparse"]["values"]["bufferView"], "bufferViews", f"accessors[{i}].sparse.values.bufferView")
        for i, v in enumerate(self.c("bufferViews")):
            chk(v["buffer"], "buffers", f"bufferViews[{i}].buffer")
        for i, t in enumerate(self.c("textures")):
            chk(t.get("sampler"), "samplers", f"textures[{i}].sampler")
            chk(t.get("source"), "images", f"textures[{i}].source")
        for i, im in enumerate(self.c("images")):
            chk(im.get("bufferView"), "bufferViews", f"images[{i}].bufferView")
        for i, m in enumerate(self.c("materials")):
            for path, ti in self._texinfos(m):
                chk(ti["index"], "textures", f"materials[{i}].{path}.index")
        for i, an in enumerate(self.c("animations")):
            for k, ch in enumerate(an["channels"]):
                chk(ch["sampler"], "samplers", f"animations[{i}].channels[{k}].sampler", an["samplers"])
                chk(ch["target"].get("node"), "nodes", f"animations[{i}].channels[{k}].target.node")
            for k, s in enumerate(an["samplers"]):
                chk(s["input"], "accessors", f"animations[{i}].samplers[{k}].input")
                chk(s["output"], "accessors", f"animations[{i}].samplers[{k}].output")

    @staticmethod
    def _texinfos(m):
        out = []
        pbr = m.get("pbrMetallicRoughness", {})
        for k in ("baseColorTexture", "metallicRoughnessTexture"):
            if k in pbr:
                out.append((f"pbrMetallicRoughness.{k}", pbr[k]))
        for k in ("normalTexture", "occlusionTexture", "emissiveTexture"):
            if k in m:
                out.append((k, m[k]))
        return out

    # ── asset version (§3.2) and extensions (§3.12) ──
    def _asset_and_extensions(self):
        asset = self.r["asset"]

        def ver(s):
            a, b = s.split(".")
            return int(a), int(b)
        v = ver(asset["version"])
        if "minVersion" in asset:
            mv = ver(asset["minVersion"])
            _no(mv > v, "asset.minVersion is greater than asset.version")
            _no(mv > (2, 0), f"asset.minVersion {asset['minVersion']}: this loader supports glTF 2.0")
        else:
            _no(v[0] != 2, f"asset.version {asset['version']}: this loader supports glTF 2.0")
        used = set(self.r.get("extensionsUsed", []))
        req = self.r.get("extensionsRequired", [])
        # Each required name must also be in extensionsUsed (§3.12), but this loader supports no extension, so any
        # required one is refused first.
        if req:
            raise GlRefuse(f"the required extension {req[0]} is not supported")
        missing = sorted(set(self._ext_names(self.r, "glTF")) - used)
        _no(bool(missing), f"the extension {missing[0] if missing else ''} is not listed in extensionsUsed")

    def _ext_names(self, v, typ):
        """The extension names used by the glTF objects in v (typed by the schema), extras and extensions excluded."""
        s = GL_SCHEMA[typ]
        out = list(v.get("extensions", {}).keys())
        for k, x in v.items():
            t = s["props"].get(k)
            if t is None:
                continue
            if t[0] == "obj":
                out += self._ext_names(x, t[1])
            elif t[0] == "arr" and t[1][0] == "obj":
                for y in x:
                    out += self._ext_names(y, t[1][1])
        return out

    # ── buffers (§3.6.1) ──
    def _buffers(self):
        self.bufdata = []
        for i, b in enumerate(self.c("buffers")):
            bl = _i(b["byteLength"])
            uri = b.get("uri")
            data = None
            if uri is None:
                if self.doc.glb and i == 0:
                    _no(self.doc.bin is None, "buffers[0] is GLB-stored but the GLB has no BIN chunk")
                    _no(len(self.doc.bin) < bl, "the BIN chunk is shorter than buffers[0].byteLength")
                    data = self.doc.bin
            else:
                du = _parse_data_url(uri)
                if du is not None:
                    _no(du[0] not in ("application/octet-stream", "application/gltf-buffer"),
                        f"buffers[{i}]: a data URL of media type {du[0]}")
                    _no(len(du[1]) < bl, f"buffers[{i}]: the data URL holds fewer than byteLength bytes")
                    data = du[1]
            self.bufdata.append(None if data is None else data[:bl])

    def view_bytes(self, vi):
        v = self.c("bufferViews")[vi]
        data = self.bufdata[_i(v["buffer"])]
        if data is None:
            return None
        off = _i(v.get("byteOffset"), 0)
        return data[off:off + _i(v["byteLength"])]

    # ── what each accessor and view is used for ──
    def _uses(self):
        A = self.c("accessors")
        self.acc_use = [set() for _ in A]
        self.view_use = [set() for _ in self.c("bufferViews")]
        self.attr_views = {}
        for m in self.c("meshes"):
            for p in m["primitives"]:
                if "indices" in p:
                    self.acc_use[_i(p["indices"])].add("index")
                for x in p["attributes"].values():
                    self.acc_use[_i(x)].add("attribute")
                for tg in p.get("targets", []):
                    for x in tg.values():
                        self.acc_use[_i(x)].add("attribute")
        for s in self.c("skins"):
            if "inverseBindMatrices" in s:
                self.acc_use[_i(s["inverseBindMatrices"])].add("ibm")
        for an in self.c("animations"):
            for s in an["samplers"]:
                self.acc_use[_i(s["input"])].add("input")
                self.acc_use[_i(s["output"])].add("output")
        for ai, a in enumerate(A):
            if "bufferView" in a:
                self.view_use[_i(a["bufferView"])].add(("accessor", ai))
            if "sparse" in a:
                self.view_use[_i(a["sparse"]["indices"]["bufferView"])].add(("sparse", ai))
                self.view_use[_i(a["sparse"]["values"]["bufferView"])].add(("sparse", ai))
        for ii, im in enumerate(self.c("images")):
            if "bufferView" in im:
                self.view_use[_i(im["bufferView"])].add(("image", ii))

    # ── buffer views (§3.6.1.2) ──
    def _views(self):
        B = self.c("buffers")
        for vi, v in enumerate(self.c("bufferViews")):
            off, ln = _i(v.get("byteOffset"), 0), _i(v["byteLength"])
            _no(off + ln > _i(B[_i(v["buffer"])]["byteLength"]), f"bufferViews[{vi}] runs past its buffer")
            stride = _i(v.get("byteStride"))
            _no(stride is not None and stride > ln, f"bufferViews[{vi}].byteStride exceeds its byteLength")
            kinds = set()
            for kind, k in self.view_use[vi]:
                if kind == "accessor":
                    u = self.acc_use[k]
                    if u:          # an accessor nothing uses holds no kind of data
                        kinds |= {x for x in u if x in ("index", "attribute", "ibm")} or {"other"}
                else:
                    kinds.add(kind)
            for special in ("index", "attribute", "ibm"):
                _no(special in kinds and len(kinds) > 1, f"bufferViews[{vi}] holds {special} data and other data")
            _no("image" in kinds and len(self.view_use[vi]) > 1 and any(k != "image" for k, _ in self.view_use[vi]),
                f"bufferViews[{vi}] is an image's and an accessor's")
            if "target" in v:
                t = _i(v["target"])
                ok = kinds <= {"index"} if t == 34963 else kinds <= {"attribute"}
                _no(not ok, f"bufferViews[{vi}].target doesn't match its data")
            if stride is not None:
                _no(bool(kinds - {"attribute"}), f"bufferViews[{vi}] defines byteStride for non-attribute data")
            nattr = sum(1 for kind, k in self.view_use[vi] if kind == "accessor" and "attribute" in self.acc_use[k])
            _no(nattr > 1 and stride is None, f"bufferViews[{vi}] is shared by vertex attributes without byteStride")

    # ── accessors (§3.6.2) ──
    def _accessors(self):
        V_ = self.c("bufferViews")
        self.elems = {}
        for ai, a in enumerate(self.c("accessors")):
            ct, typ, cnt = _i(a["componentType"]), a["type"], _i(a["count"])
            norm = a.get("normalized", False)
            _no(norm and ct in (5125, 5126), f"accessors[{ai}] is normalized with componentType {ct}")
            _no(ct == 5125 and self.acc_use[ai] - {"index"}, f"accessors[{ai}]: UNSIGNED_INT outside indices")
            _no(ct == 5125 and not self.acc_use[ai], f"accessors[{ai}]: UNSIGNED_INT outside indices")
            cs, size = CSIZE[ct], elem_size(ct, typ)
            for k in ("min", "max"):
                _no(k in a and len(a[k]) != NCOMP[typ], f"accessors[{ai}].{k} has {len(a.get(k, []))} components")
            if "bufferView" in a:
                v = V_[_i(a["bufferView"])]
                off, voff = _i(a.get("byteOffset"), 0), _i(v.get("byteOffset"), 0)
                stride = _i(v.get("byteStride"))
                st = size if stride is None else stride
                _no(off % cs or voff % cs, f"accessors[{ai}]: an offset not a multiple of its component size")
                _no(off + (cnt - 1) * st + size > _i(v["byteLength"]), f"accessors[{ai}] runs past its buffer view")
                _no(stride is not None and stride < size, f"accessors[{ai}]: byteStride below the element size")
                if "attribute" in self.acc_use[ai]:
                    _no(off % 4 or st % 4, f"accessors[{ai}]: vertex attribute not 4-byte aligned")
            if "sparse" in a:
                sp = a["sparse"]
                sc = _i(sp["count"])
                _no(sc > cnt, f"accessors[{ai}].sparse.count exceeds count")
                si, sv = sp["indices"], sp["values"]
                ict = _i(si["componentType"])
                isz = CSIZE[ict]
                iv, vv = V_[_i(si["bufferView"])], V_[_i(sv["bufferView"])]
                ioff, voff2 = _i(si.get("byteOffset"), 0), _i(sv.get("byteOffset"), 0)
                _no(ioff % isz or _i(iv.get("byteOffset"), 0) % isz, f"accessors[{ai}]: sparse indices misaligned")
                _no(voff2 % cs or _i(vv.get("byteOffset"), 0) % cs, f"accessors[{ai}]: sparse values misaligned")
                _no(ioff + sc * isz > _i(iv["byteLength"]), f"accessors[{ai}]: sparse indices past their view")
                _no(voff2 + sc * size > _i(vv["byteLength"]), f"accessors[{ai}]: sparse values past their view")
            els = self._read_raw(ai)
            self.elems[ai] = els
            if els is None:
                continue
            if "min" in a or "max" in a:
                self._bounds(ai, a, els)

    def _read_raw(self, ai):
        """The accessor's elements (lists of raw component values, sparse applied), or None when a buffer it reads
        isn't available (external or undefined); checks the sparse indices (strictly increasing, below count)."""
        a = self.c("accessors")[ai]
        ct, typ, cnt = _i(a["componentType"]), a["type"], _i(a["count"])
        offs, fmt = comp_offsets(ct, typ), "<" + CFMT[ct]
        size = elem_size(ct, typ)

        def elems(data, start, stride, n):
            return [[struct.unpack_from(fmt, data, start + i * stride + o)[0] for o in offs] for i in range(n)]
        if "bufferView" in a:
            vb = self.view_bytes(_i(a["bufferView"]))
            if vb is None:
                return None
            v = self.c("bufferViews")[_i(a["bufferView"])]
            out = elems(vb, _i(a.get("byteOffset"), 0), _i(v.get("byteStride"), size), cnt)
        else:
            out = [[0] * len(offs) for _ in range(cnt)]
        if "sparse" in a:
            sp = a["sparse"]
            sc = _i(sp["count"])
            ib, vb2 = self.view_bytes(_i(sp["indices"]["bufferView"])), self.view_bytes(_i(sp["values"]["bufferView"]))
            if ib is None or vb2 is None:
                return None
            ict = _i(sp["indices"]["componentType"])
            idx = [struct.unpack_from("<" + CFMT[ict], ib, _i(sp["indices"].get("byteOffset"), 0) + k * CSIZE[ict])[0]
                   for k in range(sc)]
            _no(any(b <= x for x, b in zip(idx, idx[1:])), f"accessors[{ai}]: sparse indices not strictly increasing")
            _no(any(x >= cnt for x in idx), f"accessors[{ai}]: a sparse index past count")
            vals = elems(vb2, _i(sp["values"].get("byteOffset"), 0), size, sc)
            for x, val in zip(idx, vals):
                out[x] = val
        return out

    def _bounds(self, ai, a, els):
        """§3.6.2.5: min/max match the accessed values exactly (integer types, as integers before normalization) or,
        for floats, after rounding to float32."""
        ct = _i(a["componentType"])
        for k, pick in (("min", min), ("max", max)):
            if k not in a:
                continue
            for c, jv in enumerate(a[k]):
                col = [e[c] for e in els]
                _no(any(isinstance(x, float) and math.isnan(x) for x in col), f"accessors[{ai}].{k}: NaN data")
                actual = pick(col)
                if ct == 5126:
                    ok = jv.f32() == actual
                else:
                    ok = jv.d == actual
                _no(not ok, f"accessors[{ai}].{k}[{c}] = {jv.text} doesn't match the data ({actual})")

    def eff(self, ai):
        """The accessor's elements as effective values: floats (normalized integers c/k rounded once to f32, §3.6.2.2),
        or integers."""
        a = self.c("accessors")[ai]
        els = self.elems[ai]
        if els is None:
            return None
        e = effective(a)
        if e in NORM:
            k, lo = NORM[e]
            return [[_rn32_q(_Q(max(c, lo), k)) for c in el] for el in els]
        return els

    # ── meshes (§3.7.2) ──
    def _meshes(self):
        A = self.c("accessors")
        self.mesh_targets = []
        for mi, m in enumerate(self.c("meshes")):
            ntargets = None
            for pi, p in enumerate(m["primitives"]):
                where = f"meshes[{mi}].primitives[{pi}]"
                at = p["attributes"]
                sets = {}
                counts = set()
                for name, x in at.items():
                    sem, k = semantic(name)
                    a = A[_i(x)]
                    counts.add(_i(a["count"]))
                    if sem is None:
                        continue
                    types, comps = ATTR_TABLE[sem]
                    _no(a["type"] not in types or effective(a) not in comps, f"{where}.attributes.{name}: wrong type")
                    if k is not None:
                        sets.setdefault(sem, set()).add(k)
                    self._finite(_i(x), f"{where}.attributes.{name}")
                    els = self.elems[_i(x)]
                    if sem == "POSITION":
                        _no("min" not in a or "max" not in a, f"{where}: POSITION without min and max")
                    if sem == "TANGENT" and els is not None:
                        _no(any(abs(e[3]) != 1.0 for e in els), f"{where}: a TANGENT w that is not ±1")
                    if sem == "COLOR" and k == 0 and els is not None and effective(a) == "float32":
                        _no(any(not 0.0 <= c <= 1.0 for e in els for c in e), f"{where}: COLOR_0 outside [0, 1]")
                    if sem == "WEIGHTS" and els is not None:
                        _no(any(c < 0 for e in els for c in e), f"{where}: a negative weight")
                for sem, ks in sets.items():
                    _no(ks != set(range(len(ks))), f"{where}: {sem}_n indices with a gap")
                _no(sets.get("JOINTS", set()) != sets.get("WEIGHTS", set()), f"{where}: JOINTS_n without WEIGHTS_n")
                _no(len(counts) > 1, f"{where}: attribute accessors of different counts")
                nverts = counts.pop()
                self._weights(where, at)
                if "indices" in p:
                    ia = A[_i(p["indices"])]
                    _no(ia["type"] != "SCALAR" or effective(ia) not in INDEX_TYPES, f"{where}.indices: wrong type")
                    iels = self.elems[_i(p["indices"])]
                    if iels is not None:
                        _no(any(e[0] >= nverts for e in iels), f"{where}: an index past the vertex count")
                        _no(any(e[0] == RESTART[effective(ia)] for e in iels), f"{where}: a primitive restart index")
                    n = _i(ia["count"])
                else:
                    n = nverts
                mode = _i(p.get("mode"), 4)
                need = {0: n >= 1, 1: n % 2 == 0, 2: n >= 2, 3: n >= 2, 4: n % 3 == 0, 5: n >= 3, 6: n >= 3}[mode]
                _no(not need, f"{where}: {n} vertices for mode {mode}")
                tg = p.get("targets")
                if tg is not None:
                    _no(ntargets is not None and len(tg) != ntargets, f"meshes[{mi}]: primitives of different morph counts")
                    ntargets = len(tg)
                    for t, target in enumerate(tg):
                        for name, x in target.items():
                            _no(name not in at, f"{where}.targets[{t}].{name}: not among the attributes")
                            sem, _k = semantic(name)
                            a = A[_i(x)]
                            _no(_i(a["count"]) != nverts, f"{where}.targets[{t}].{name}: a different count")
                            if sem is None:
                                continue
                            _no(sem not in MORPH_TABLE, f"{where}.targets[{t}].{name}: not morphable")
                            types, comps = MORPH_TABLE[sem]
                            _no(a["type"] not in types or effective(a) not in comps, f"{where}.targets[{t}].{name}: wrong type")
                            if sem == "POSITION":
                                _no("min" not in a or "max" not in a, f"{where}.targets[{t}]: POSITION without min and max")
                            self._finite(_i(x), f"{where}.targets[{t}].{name}")
            nt = ntargets or 0
            self.mesh_targets.append(nt)
            _no("weights" in m and len(m["weights"]) != nt, f"meshes[{mi}].weights doesn't match its morph targets")

    def _finite(self, ai, where):
        a = self.c("accessors")[ai]
        els = self.elems[ai]
        if _i(a["componentType"]) == 5126 and els is not None:
            _no(any(not math.isfinite(c) for e in els for c in e), f"{where}: an infinite or NaN value")

    def _weights(self, where, at):
        """§3.7.3.3: weights unorm-only sum to exactly 1; joints with nonzero weight unique per vertex."""
        A = self.c("accessors")
        pairs = []
        k = 0
        while f"JOINTS_{k}" in at and f"WEIGHTS_{k}" in at:
            pairs.append((_i(at[f"JOINTS_{k}"]), _i(at[f"WEIGHTS_{k}"])))
            k += 1
        if not pairs:
            return
        if any(self.elems[j] is None or self.elems[w] is None for j, w in pairs):
            return
        allu = all(effective(A[w]) in ("unorm8", "unorm16") for _j, w in pairs)
        n = len(self.elems[pairs[0][0]])
        for vtx in range(n):
            total, seen = _Q(0), set()
            for j, w in pairs:
                e = effective(A[w])
                for jc, wc in zip(self.elems[j][vtx], self.elems[w][vtx]):
                    wq = _Q(wc, NORM[e][0]) if e in NORM else _Q(wc)
                    total += wq
                    if wq != 0:
                        _no(jc in seen, f"{where}: a joint repeated with nonzero weight")
                        seen.add(jc)
            _no(allu and total != 1, f"{where}: unorm weights that don't sum to 1")

    # ── nodes (§3.5) ──
    def _hierarchy(self):
        N = self.c("nodes")
        self.parent = [None] * len(N)
        for i, n in enumerate(N):
            for c in n.get("children", []):
                c = _i(c)
                _no(self.parent[c] is not None, f"nodes[{c}] has two parents")
                self.parent[c] = i
        for i in range(len(N)):
            seen, k = set(), i
            while k is not None:
                _no(k in seen, f"nodes[{i}]: a cycle in the node hierarchy")
                seen.add(k)
                k = self.parent[k]
        for si, s in enumerate(self.c("scenes")):
            for x in s.get("nodes", []):
                _no(self.parent[_i(x)] is not None, f"scenes[{si}]: nodes[{x.text}] is not a root")
        for i, n in enumerate(N):
            if "matrix" in n:
                m = [x.f64() for x in n["matrix"]]
                _no((m[3], m[7], m[11], m[15]) != (0.0, 0.0, 0.0, 1.0), f"nodes[{i}].matrix: last row not (0, 0, 0, 1)")
                # no column all zeros (§3.5.2) follows: such a column makes the determinant zero
                f = [r32(x) for x in m]
                _no(_det3(f) == 0, f"nodes[{i}].matrix: a zero determinant")
            if "mesh" in n:
                nt = self.mesh_targets[_i(n["mesh"])]
                _no("weights" in n and len(n["weights"]) != nt, f"nodes[{i}].weights doesn't match the morph targets")
        self.roots = [self._root(i) for i in range(len(N))]

    def _root(self, i):
        while self.parent[i] is not None:
            i = self.parent[i]
        return i

    def ancestors(self, i):
        out = []
        while i is not None:
            out.append(i)
            i = self.parent[i]
        return out

    def scene_nodes(self, si):
        s = self.c("scenes")[si]
        roots = {_i(x) for x in s.get("nodes", [])}
        return {i for i in range(len(self.c("nodes"))) if self.roots[i] in roots}

    # ── skins (§3.7.3) ──
    def _skins(self):
        A, N = self.c("accessors"), self.c("nodes")
        for si, s in enumerate(self.c("skins")):
            js = [_i(x) for x in s["joints"]]
            _no(len({self.roots[j] for j in js}) > 1, f"skins[{si}]: joints without a common ancestor")
            if "skeleton" in s:
                sk = _i(s["skeleton"])
                _no(any(sk not in self.ancestors(j) for j in js), f"skins[{si}].skeleton is not every joint's ancestor")
            if "inverseBindMatrices" in s:
                ai = _i(s["inverseBindMatrices"])
                a = A[ai]
                _no(a["type"] != "MAT4" or effective(a) != "float32", f"skins[{si}].inverseBindMatrices: wrong type")
                _no(_i(a["count"]) < len(js), f"skins[{si}].inverseBindMatrices: fewer than the joints")
                els = self.elems[ai]
                if els is not None:
                    for e in els[:len(js)]:
                        _no(any(not math.isfinite(c) for c in e), f"skins[{si}]: an infinite or NaN bind matrix")
                        _no((e[3], e[7], e[11], e[15]) != (0.0, 0.0, 0.0, 1.0), f"skins[{si}]: a bind matrix's last row")
        for ni, n in enumerate(N):
            if "skin" not in n:
                continue
            s = self.c("skins")[_i(n["skin"])]
            js = [_i(x) for x in s["joints"]]
            m = self.c("meshes")[_i(n["mesh"])]
            for p in m["primitives"]:
                at = p["attributes"]
                _no("JOINTS_0" not in at or "WEIGHTS_0" not in at, f"nodes[{ni}]: a skinned primitive without JOINTS_0")
                k = 0
                while f"JOINTS_{k}" in at:
                    els = self.elems[_i(at[f"JOINTS_{k}"])]
                    if els is not None:
                        _no(any(c >= len(js) for e in els for c in e), f"nodes[{ni}]: a joint index past the skin's")
                    k += 1
            for si2, _sc in enumerate(self.c("scenes")):
                members = self.scene_nodes(si2)
                if ni in members:
                    _no(any(j not in members for j in js), f"nodes[{ni}]: its skin's joints outside its scene")

    # ── animations (§3.11) ──
    def _animations(self):
        A, N = self.c("accessors"), self.c("nodes")
        for ani, an in enumerate(self.c("animations")):
            targets = set()
            for ci, ch in enumerate(an["channels"]):
                where = f"animations[{ani}].channels[{ci}]"
                t = ch["target"]
                path = t["path"]
                s = an["samplers"][_i(ch["sampler"])]
                if "node" not in t:
                    continue
                node = _i(t["node"])
                _no((node, path) in targets, f"{where}: a target animated twice")
                targets.add((node, path))
                nd = N[node]
                has_morph = "mesh" in nd and self.mesh_targets[_i(nd["mesh"])] > 0
                if path == "weights":
                    _no(not has_morph, f"{where}: weights of a node without morph targets")
                else:
                    _no("matrix" in nd, f"{where}: {path} of a node with a matrix")
                oa = A[_i(s["output"])]
                typ, comps = OUTPUT_TABLE[path]
                _no(oa["type"] != typ or effective(oa) not in comps, f"{where}: an output of the wrong type for {path}")
                width = self.mesh_targets[_i(nd["mesh"])] if path == "weights" else 1
                keys = _i(A[_i(s["input"])]["count"])
                need = keys * width * (3 if s.get("interpolation", "LINEAR") == "CUBICSPLINE" else 1)
                _no(_i(oa["count"]) != need, f"{where}: {_i(oa['count'])} outputs for {keys} keyframes")
            for si, s in enumerate(an["samplers"]):
                where = f"animations[{ani}].samplers[{si}]"
                ia = A[_i(s["input"])]
                _no(ia["type"] != "SCALAR" or effective(ia) != "float32", f"{where}.input: not float scalars")
                _no("min" not in ia or "max" not in ia, f"{where}.input: no min and max")
                els = self.elems[_i(s["input"])]
                if els is not None:
                    ts = [e[0] for e in els]
                    _no(any(not math.isfinite(x) for x in ts), f"{where}.input: an infinite or NaN time")
                    _no(any(x < 0 for x in ts), f"{where}.input: a negative time")
                    _no(any(b <= x for x, b in zip(ts, ts[1:])), f"{where}.input: times not strictly increasing")
                _no(s.get("interpolation") == "CUBICSPLINE" and _i(ia["count"]) < 2, f"{where}: CUBICSPLINE with one key")
                self._finite(_i(s["output"]), f"{where}.output")

    # ── cameras (§3.10) ──
    def _cameras(self):
        for i, c in enumerate(self.c("cameras")):
            t = c["type"]
            _no(t not in c, f"cameras[{i}]: type {t} without its {t} object")
            other = "orthographic" if t == "perspective" else "perspective"
            _no(other in c, f"cameras[{i}]: both projections")
            if t == "orthographic":
                o = c["orthographic"]
                _no(o["xmag"].d == 0 or o["ymag"].d == 0, f"cameras[{i}]: a zero magnification")
                _no(o["zfar"].d <= o["znear"].d, f"cameras[{i}]: zfar not beyond znear")
            else:
                p = c["perspective"]
                _no("zfar" in p and p["zfar"].d <= p["znear"].d, f"cameras[{i}]: zfar not beyond znear")

    # ── materials (§3.9): a primitive using a texture's set has that TEXCOORD ──
    def _materials(self):
        M = self.c("materials")
        for mi, m in enumerate(self.c("meshes")):
            for pi, p in enumerate(m["primitives"]):
                if "material" not in p:
                    continue
                for path, ti in self._texinfos(M[_i(p["material"])]):
                    k = _i(ti.get("texCoord"), 0)
                    _no(f"TEXCOORD_{k}" not in p["attributes"], f"meshes[{mi}].primitives[{pi}]: no TEXCOORD_{k} for {path}")


def _det3(f):
    """The exact determinant of the upper-left 3x3 of the column-major f32 matrix f (Fractions)."""
    q = [_Q(x) for x in f]
    a, b, c = q[0:3], q[4:7], q[8:11]
    return (a[0] * (b[1] * c[2] - b[2] * c[1]) - b[0] * (a[1] * c[2] - a[2] * c[1]) + c[0] * (a[1] * b[2] - a[2] * b[1]))


# ── exact arithmetic for the readers ───────────────────────────────────────────────────────

def _rn32_signed(sign, cmp_abs, est):
    """sign · (the f32 nearest a value ≥ 0 known through cmp_abs(m) = sign(|v| − m))."""
    if cmp_abs(_Q(0)) == 0:
        return 0.0
    r = _round_by_cmp(cmp_abs, abs(est))
    return -r if sign < 0 else r


def rn32_sqrt(a):
    """√a rounded once to f32, a ≥ 0 rational."""
    return _rn32_signed(1, lambda m: _sgn(a, m * m) if m >= 0 else 1, math.sqrt(float(a)))


def rn32_over_sqrt(num, t):
    """num / √t rounded once to f32 (rationals, t > 0)."""
    s = 1 if num > 0 else -1
    n2 = num * num
    return _rn32_signed(s, lambda m: _sgn(n2, m * m * t) if m >= 0 else 1,
                        float(num) / math.sqrt(float(t)) if num else 0.0)


def flat_normal(p0, p1, p2):
    """The unit normal of the triangle (p0, p1, p2), counter-clockwise front (§3.7.2.1's implicit flat normals): each
    component of (p1 − p0) × (p2 − p0) / |…| rounded once; (0, 0, 0) for a triangle of zero area, which renders no
    fragment (its normal is never used)."""
    a = [_Q(x) for x in p0]
    u = [_Q(x) - y for x, y in zip(p1, a)]
    v = [_Q(x) - y for x, y in zip(p2, a)]
    c = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
    s = c[0] * c[0] + c[1] * c[1] + c[2] * c[2]
    if s == 0:
        return [0.0, 0.0, 0.0]
    return [rn32_over_sqrt(x, s) for x in c]


class Rad:
    """An element of Q(√a0, √a1, √a2) (a_i > 0 rational): Σ c_S·√(Π_{i∈S} a_i) over subsets S (bit masks), exact."""

    def __init__(self, a, terms=None):
        self.a = a
        self.t = {k: v for k, v in (terms or {}).items() if v != 0}

    @staticmethod
    def of(a, q, mask=0):
        return Rad(a, {mask: _Q(q)})

    def __add__(self, o):
        o = o if isinstance(o, Rad) else Rad.of(self.a, o)
        t = dict(self.t)
        for k, v in o.t.items():
            t[k] = t.get(k, 0) + v
        return Rad(self.a, t)

    def __neg__(self):
        return Rad(self.a, {k: -v for k, v in self.t.items()})

    def __sub__(self, o):
        return self + (-(o if isinstance(o, Rad) else Rad.of(self.a, o)))

    def __mul__(self, o):
        if not isinstance(o, Rad):
            return Rad(self.a, {k: v * o for k, v in self.t.items()})
        t = {}
        for k1, v1 in self.t.items():
            for k2, v2 in o.t.items():
                c = v1 * v2
                for i in range(3):
                    if k1 & k2 & (1 << i):
                        c *= self.a[i]
                t[k1 ^ k2] = t.get(k1 ^ k2, 0) + c
        return Rad(self.a, t)

    def sign(self, n=3):
        """Exact: sign(P + Q·√a_{n−1}) from sign P, sign Q and sign(P² − Q²·a_{n−1}), recursively."""
        if n == 0:
            return _sgn(self.t.get(0, 0), 0)
        bit = 1 << (n - 1)
        p = Rad(self.a, {k: v for k, v in self.t.items() if not k & bit})
        q = Rad(self.a, {k ^ bit: v for k, v in self.t.items() if k & bit})
        sp, sq = p.sign(n - 1), q.sign(n - 1)
        if sq == 0 or sp == sq:
            return sp if sq == 0 else sq
        if sp == 0:
            return sq
        return sp * (p * p - q * q * self.a[n - 1]).sign(n - 1)

    def approx(self):
        return sum(float(v) * math.sqrt(math.prod(float(self.a[i]) for i in range(3) if k >> i & 1))
                   for k, v in self.t.items())


def _rn32_rad_sqrt_half(t):
    """√t / 2 rounded once (t ≥ 0 in Q(√a…))."""
    return _rn32_signed(1, lambda m: (t - 4 * m * m).sign() if m > 0 else (1 if t.sign() > 0 else 0),
                        math.sqrt(max(t.approx(), 0.0)) / 2)


def _rn32_rad_over_sqrt(num, t):
    """num / (2√t) rounded once (t > 0)."""
    sn = num.sign()
    if sn == 0:
        return 0.0
    n2 = num * num
    return _rn32_signed(sn, lambda m: (n2 - t * (4 * m * m)).sign() if m > 0 else 1,
                        num.approx() / (2 * math.sqrt(t.approx())))


def decompose_exact(f):
    """The node matrix f (16 f32, column-major) decomposed as `Transform::decomposed` does, each output its exact
    value rounded once: t = column 3; s = the lengths of columns 0-2, the third signed by the 3x3 determinant; the
    columns divided by s give R, whose quaternion is Shepperd's (the trace branch when tr ≥ 0, else the largest
    diagonal's), every comparison exact in Q(√|c0|², √|c1|², √|c2|²). A valid matrix has no zero column and a nonzero
    determinant."""
    q = [_Q(x) for x in f]
    cols = [q[4 * c:4 * c + 3] for c in range(3)]
    A = [sum(x * x for x in col) for col in cols]
    sig = 1 if _det3(f) > 0 else -1
    scale = [rn32_sqrt(A[0]), rn32_sqrt(A[1]), sig * rn32_sqrt(A[2])]
    trans = [f[12], f[13], f[14]]

    def R(c, r):          # f[4c + r] / s_c = (f / A_c)·√A_c
        return Rad.of(A, cols[c][r] / A[c] * (sig if c == 2 else 1), 1 << c)
    xx, xy, xz = R(0, 0), R(0, 1), R(0, 2)
    yx, yy, yz = R(1, 0), R(1, 1), R(1, 2)
    zx, zy, zz = R(2, 0), R(2, 1), R(2, 2)
    if (xx + yy + zz).sign() >= 0:
        t, k, terms = xx + yy + zz + 1, 3, {0: yz - zy, 1: zx - xz, 2: xy - yx}
    elif (xx - yy).sign() > 0 and (xx - zz).sign() > 0:
        t, k, terms = xx - yy - zz + 1, 0, {1: yx + xy, 2: xz + zx, 3: yz - zy}
    elif (yy - zz).sign() > 0:
        t, k, terms = yy - xx - zz + 1, 1, {2: zy + yz, 0: yx + xy, 3: zx - xz}
    else:
        t, k, terms = zz - xx - yy + 1, 2, {0: xz + zx, 1: zy + yz, 3: xy - yx}
    out = [None] * 4
    out[k] = _rn32_rad_sqrt_half(t)
    for idx, num in terms.items():
        out[idx] = _rn32_rad_over_sqrt(num, t)
    return trans, out, scale


# ── soorat's loaders on the model ─────────────────────────────────────────────────────────

def _need(x, what):
    _no(x is None, f"{what}: its data is in an external resource, which this loader doesn't read")
    return x


def gl_meshes_ref(g):
    """load_gltf_meshes: each triangle-list primitive with positions (§3.7.2.1: others are not triangles, or are
    skipped for want of positions) as vertices (position, normal, TEXCOORD_0, COLOR_0) and indices; images' bytes
    (a buffer view's, a data URL's; an external or unresolvable image is empty, §3.8.3)."""
    images = []
    for im in g.c("images"):
        if "bufferView" in im:
            vb = g.view_bytes(_i(im["bufferView"]))
            images.append(list(vb) if vb is not None else [])
        else:
            du = _parse_data_url(im["uri"])
            images.append(list(du[1]) if du is not None else [])
    meshes = []
    for m in g.c("meshes"):
        for p in m["primitives"]:
            if _i(p.get("mode"), 4) != 4 or "POSITION" not in p["attributes"]:
                continue
            at = p["attributes"]
            pos = _need(g.eff(_i(at["POSITION"])), "POSITION")
            n = len(pos)
            ix = [e[0] for e in _need(g.eff(_i(p["indices"])), "indices")] if "indices" in p else list(range(n))
            uv = _need(g.eff(_i(at["TEXCOORD_0"])), "TEXCOORD_0") if "TEXCOORD_0" in at else None
            col = _need(g.eff(_i(at["COLOR_0"])), "COLOR_0") if "COLOR_0" in at else None
            nrm = _need(g.eff(_i(at["NORMAL"])), "NORMAL") if "NORMAL" in at else None

            def vertex(j, normal):
                c = (list(col[j]) + [1.0])[:4] if col is not None else [1.0, 1.0, 1.0, 1.0]
                return list(pos[j]) + list(normal) + (list(uv[j]) if uv is not None else [0.0, 0.0]) + c
            vs = []
            if nrm is not None:
                for j in range(n):
                    vs += vertex(j, nrm[j])
                idx = ix
            else:
                for t in range(0, len(ix), 3):
                    a, b, c = ix[t:t + 3]
                    fn = flat_normal(pos[a], pos[b], pos[c])
                    for j in (a, b, c):
                        vs += vertex(j, fn)
                idx = list(range(len(ix)))
            mat = p.get("material")
            meshes.append((vs, idx, None if mat is None else _i(mat)))
    return meshes, images


def gl_anims_ref(g):
    """load_gltf_animations: a skeleton per skin (a joint's parent is its parent node when that is a joint of the
    skin; a joint below a non-joint node below a joint can't be represented and is refused), its bind matrices
    (identity when undefined, §3.7.3.1) and local TRS (a matrix decomposed); a clip per animation (name or "unnamed";
    duration the latest key time of every non-ignored channel, §3.11.3) with the channels that animate a TRS property
    of a joint of the first skin, keyframes as build_keyframes lays them out (CUBICSPLINE: the values)."""
    N = g.c("nodes")
    skels, first = [], None
    for s in g.c("skins"):
        js = [_i(x) for x in s["joints"]]
        jon = {nd: q for q, nd in enumerate(js)}
        ibm = None
        if "inverseBindMatrices" in s:
            ibm = _need(g.eff(_i(s["inverseBindMatrices"])), "inverseBindMatrices")
        joints = []
        for q, nd in enumerate(js):
            par = g.parent[nd]
            pj = jon.get(par, -1) if par is not None else -1
            if pj == -1:
                _no(any(a in jon for a in g.ancestors(nd)[1:]), "a joint whose parent node is not a joint, below a joint")
            node = N[nd]
            if "matrix" in node:
                t, r, sc = decompose_exact([x.f32() for x in node["matrix"]])
            else:
                t = [x.f32() for x in node["translation"]] if "translation" in node else [0.0, 0.0, 0.0]
                r = [x.f32() for x in node["rotation"]] if "rotation" in node else [0.0, 0.0, 0.0, 1.0]
                sc = [x.f32() for x in node["scale"]] if "scale" in node else [1.0, 1.0, 1.0]
            joints.append((pj, list(ibm[q]) if ibm is not None else IDENT16, t, r, sc))
        skels.append(joints)
        if first is None:
            first = jon
    clips = []
    for an in g.c("animations"):
        chans, dur = [], 0.0
        for ch in an["channels"]:
            t = ch["target"]
            if "node" not in t:
                continue
            s = an["samplers"][_i(ch["sampler"])]
            times = [e[0] for e in _need(g.eff(_i(s["input"])), "an animation input")]
            dur = max(dur, times[-1])
            ji = (first or {}).get(_i(t["node"]))
            prop = {"translation": 0, "rotation": 1, "scale": 2}.get(t["path"])
            if ji is None or prop is None:
                continue
            vals = _need(g.eff(_i(s["output"])), "an animation output")
            mode = {"STEP": 1, "CUBICSPLINE": 2}.get(s.get("interpolation"), 0)
            width = 4 if prop == 1 else 3
            chans.append((ji, prop, build_ref(mode, times, width, [c for e in vals for c in e])))
        clips.append((an["name"] if "name" in an else "unnamed", dur, chans))
    return skels, clips


def _gl_place(g, nd):
    """Node nd's global transform (16 f32): the exact product of the local transforms from its root down, each entry
    rounded once, an exact zero +0."""
    return [_xr_round(v) for v in _gl_exact(g, nd)]


def _gl_exact(g, nd):
    """That product itself, 16 exact numbers."""
    N = g.c("nodes")
    chain = g.ancestors(nd)[::-1]
    _no(len(chain) > 128, f"nodes[{nd}] is drawn from more than 128 nodes deep, the loader's own limit")

    def joint(i, par):
        n = N[i]
        return {"parent": par, "ib": IDENT16, "t": [x.f32() for x in n["translation"]] if "translation" in n else [0.0] * 3,
                "r": [x.f32() for x in n["rotation"]] if "rotation" in n else [0.0, 0.0, 0.0, 1.0],
                "s": [x.f32() for x in n["scale"]] if "scale" in n else [1.0] * 3}
    m = None
    for i in chain:
        loc = [_xr(x.f32()) for x in N[i]["matrix"]] if "matrix" in N[i] else _xr_local(joint(i, -1))
        m = loc if m is None else _xr_mul_mat4(m, loc)
    return m


def _xr_flips(m):
    """1 when the determinant of the exact matrix m's upper-left 3 x 3 is negative."""
    q = [_Q(v[0]) * _Q(2) ** v[1] for v in m]
    a, b, c = q[0:3], q[4:7], q[8:11]
    d = (a[0] * (b[1] * c[2] - b[2] * c[1]) - b[0] * (a[1] * c[2] - a[2] * c[1]) + c[0] * (a[1] * b[2] - a[2] * b[1]))
    return 1 if d < 0 else 0


def gl_model_ref(g):
    """load_gltf_model beside the two loaders' own results: (pieces, materials, skinned, above, nodes, joint nodes).
    - a piece per kept primitive of the mesh of each node of the scene to be seen (`scene`, else the first, else every
      node: §3.5.1), by node and primitive: (mesh, node, skin or -1, mirrored, place), a skinned one's place the
      identity (§3.7.3.3), mirrored where the determinant of what puts it there is negative (§3.7.4's winding rule): the
      node's global transform, or a skinned one's first joint's at rest, its global transform times its inverse bind
      (2.0.1 names the node there too, whose transform a skinned mesh ignores; the geometry is what turns);
    - a material's numbers, alpha mode, sidedness and five pictures (§3.9, §5.19, §5.26), defaults filled in;
    - skinned: per kept primitive its tangents and weights, and its joints, in the mesh's vertex order, or None;
    - above: per skeleton and joint the global transform of its root joint's parent node, or the identity;
    - nodes: every node of the file (§3.5), by its number: its name's UTF-8 or None (§5.25: optional, and not unique), the
      node whose child it is or -1, and its local transform (§3.5.3): its matrix's numbers, or T·R·S, each entry rounded
      once (local_transform's reference);
    - joint nodes: per skeleton the numbers of its joints' nodes, in the skin's order (§3.7.3.1)."""
    N, first, kept = g.c("nodes"), [], []
    for m in g.c("meshes"):
        first.append(len(kept))
        kept += [p for p in m["primitives"] if _i(p.get("mode"), 4) == 4 and "POSITION" in p["attributes"]]
    first.append(len(kept))
    skinned = []
    for p in kept:
        at = p["attributes"]
        if "JOINTS_0" not in at or "WEIGHTS_0" not in at:
            skinned.append(None)
            continue
        jn, wt = _need(g.eff(_i(at["JOINTS_0"])), "JOINTS_0"), _need(g.eff(_i(at["WEIGHTS_0"])), "WEIGHTS_0")
        order, tan = range(len(jn)), None
        if "NORMAL" in at:
            tan = _need(g.eff(_i(at["TANGENT"])), "TANGENT") if "TANGENT" in at else None
        elif "indices" in p:
            order = [e[0] for e in _need(g.eff(_i(p["indices"])), "indices")]
        fl, ints = [], []
        for j in order:
            fl += (list(tan[j]) if tan is not None else [0.0] * 4) + list(wt[j])
            ints += list(jn[j])
        skinned.append((fl, ints))
    above = []
    for s in g.c("skins"):
        js = [_i(x) for x in s["joints"]]
        on, mats = set(js), []
        for nd in js:
            while g.parent[nd] in on:
                nd = g.parent[nd]
            mats.append(IDENT16 if g.parent[nd] is None else _gl_place(g, g.parent[nd]))
        above.append(mats)
    mats = []
    for m in g.c("materials"):
        pbr = m.get("pbrMetallicRoughness", {})

        def num(o, k, d):
            return o[k].f32() if k in o else d

        def pic(o, k):
            if k not in o:
                return {}, [-1, 0, 10497, 10497, -1, -1]
            t = g.c("textures")[_i(o[k]["index"])]
            if "source" not in t:
                return {}, [-1, 0, 10497, 10497, -1, -1]
            sm = g.c("samplers")[_i(t["sampler"])] if "sampler" in t else {}
            return o[k], [_i(t["source"]), _i(o[k].get("texCoord"), 0), _i(sm.get("wrapS"), 10497),
                          _i(sm.get("wrapT"), 10497), _i(sm.get("magFilter"), -1), _i(sm.get("minFilter"), -1)]
        ni, nt = pic(m, "normalTexture")
        oi, ot = pic(m, "occlusionTexture")
        nums = ([x.f32() for x in pbr["baseColorFactor"]] if "baseColorFactor" in pbr else [1.0] * 4) + \
            ([x.f32() for x in m["emissiveFactor"]] if "emissiveFactor" in m else [0.0] * 3) + \
            [num(m, "alphaCutoff", 0.5), num(pbr, "metallicFactor", 1.0), num(pbr, "roughnessFactor", 1.0),
             num(ni, "scale", 1.0), num(oi, "strength", 1.0)]
        mats.append((nums, {"OPAQUE": 0, "MASK": 1, "BLEND": 2}[m.get("alphaMode", "OPAQUE")],
                     1 if m.get("doubleSided", False) else 0,
                     [pic(pbr, "baseColorTexture")[1], pic(pbr, "metallicRoughnessTexture")[1], nt, ot,
                      pic(m, "emissiveTexture")[1]]))
    scenes, pieces = g.c("scenes"), []
    seen = g.scene_nodes(_i(g.r.get("scene"), 0)) if scenes else set(range(len(N)))
    for ni, n in enumerate(N):
        if ni not in seen or "mesh" not in n:
            continue
        me = _i(n["mesh"])
        rng = range(first[me], first[me + 1])
        if not rng:
            continue
        skin = _i(n["skin"]) if "skin" in n else -1
        if skin >= 0:
            sk = g.c("skins")[skin]
            jm = _gl_exact(g, _i(sk["joints"][0]))
            if "inverseBindMatrices" in sk:
                ib = _need(g.eff(_i(sk["inverseBindMatrices"])), "inverseBindMatrices")[0]
                jm = _xr_mul_mat4(jm, [_xr(x) for x in ib])
            place, flip = IDENT16, _xr_flips(jm)
        else:
            place, flip = _gl_place(g, ni), _xr_flips(_gl_exact(g, ni))
        pieces += [(k, ni, skin, flip, place) for k in rng]
    nodes = []
    for ni, n in enumerate(N):
        loc = [x.f32() for x in n["matrix"]] if "matrix" in n else _local_exact(
            {"t": [x.f32() for x in n["translation"]] if "translation" in n else [0.0] * 3,
             "r": [x.f32() for x in n["rotation"]] if "rotation" in n else [0.0, 0.0, 0.0, 1.0],
             "s": [x.f32() for x in n["scale"]] if "scale" in n else [1.0] * 3})
        nodes.append((n["name"].encode("utf-8") if "name" in n else None, -1 if g.parent[ni] is None else g.parent[ni],
                      loc))
    return pieces, mats, skinned, above, nodes, [[_i(x) for x in s["joints"]] for s in g.c("skins")]


# ── gltf: the rows ──────────────────────────────────────────────────────────────────────

def _gl_model_tokens(pieces, mats, skinned, above, nodes, joint_nodes):
    out = [f"i:{len(pieces)}"]
    for k, ni, skin, flip, place in pieces:
        out += [f"i:{k}", f"i:{ni}", f"i:{skin}", f"i:{flip}", "v:16"] + ["g:%08x" % bits(x) for x in place]
    out.append(f"i:{len(mats)}")
    for nums, mode, both, pics in mats:
        out += ["v:12"] + ["g:%08x" % bits(x) for x in nums] + [f"i:{mode}", f"i:{both}"]
        out += [f"i:{x}" for p in pics for x in p]
    out.append(f"i:{len(skinned)}")
    for s in skinned:
        if s is None:
            out.append("n:")
            continue
        out += [f"v:{len(s[0])}"] + ["g:%08x" % bits(x) for x in s[0]] + [f"v:{len(s[1])}"] + [f"i:{x}" for x in s[1]]
    out.append(f"i:{len(above)}")
    for ms in above:
        out += [f"v:{16 * len(ms)}"] + ["g:%08x" % bits(x) for m in ms for x in m]
    out.append(f"i:{len(nodes)}")
    for name, parent, loc in nodes:
        out += ["n:" if name is None else s_token(name), f"i:{parent}", "v:16"] + ["g:%08x" % bits(x) for x in loc]
    for js in joint_nodes:
        out += [f"v:{len(js)}"] + [f"i:{x}" for x in js]
    return " ".join(out)


def _gl_mesh_tokens(meshes, images):
    out = [f"i:{len(meshes)}"]
    for vs, ix, mat in meshes:
        out += [f"v:{len(vs)}"] + ["g:%08x" % bits(x) for x in vs]
        out += [f"v:{len(ix)}"] + [f"i:{i}" for i in ix]
        out.append("n:" if mat is None else f"i:{mat}")
    out.append(f"i:{len(images)}")
    for im in images:
        out += [f"v:{len(im)}"] + [f"i:{b}" for b in im]
    return " ".join(out)


def _gl_anim_tokens(skels, clips):
    out = [f"i:{len(skels)}"]
    for joints in skels:
        out.append(f"i:{len(joints)}")
        for par, ib, t, r, s_ in joints:
            out.append(f"i:{par}")
            for part in (ib, t, r, s_):
                out += [f"v:{len(part)}"] + ["g:%08x" % bits(x) for x in part]
    out.append(f"i:{len(clips)}")
    for name, dur, chans in clips:
        out += [s_token(name.encode("utf-8")), "g:%08x" % bits(dur), f"i:{len(chans)}"]
        for ji, prop, keys in chans:
            out += [f"i:{ji}", f"i:{prop}", f"i:{len(keys)}"]
            for tm, val in keys:
                out += ["g:%08x" % bits(tm), f"v:{len(val)}"] + ["g:%08x" % bits(x) for x in val]
    return " ".join(out)


_GL_CACHE = {}


def gltf_verdict(fn, name):
    """(outputs, why) for one loader on one fixture: the tokens, or E:Model and the reason."""
    key = (fn, name)
    if key not in _GL_CACHE:
        with open(os.path.join(GOLDEN, "gltf", name), "rb") as f:
            data = f.read()
        try:
            g = GlModel(data)
            if fn == "load_gltf_meshes":
                out = _gl_mesh_tokens(*gl_meshes_ref(g))
            elif fn == "load_gltf_model":
                gl_meshes_ref(g), gl_anims_ref(g)              # what those loaders refuse, this one does
                out = _gl_model_tokens(*gl_model_ref(g))
            else:
                out = _gl_anim_tokens(*gl_anims_ref(g))
            why = "valid glTF 2.0; loads"
        except GlRefuse as e:
            out, why = "E:Model", "refused: " + e.args[0]
        _GL_CACHE[key] = (out, why)
    return _GL_CACHE[key]


def _gl_name(ins):
    return s_bytes(ins).decode("utf-8")


def gltf_reference(fn, ins, outs):
    return gltf_verdict(fn, _gl_name(ins))[0]


def gltf_note(fn, ins, note):
    name = _gl_name(ins)
    lead = EMITTED if note.startswith(EMITTED) else ""
    return f"{lead}{name}: {gltf_verdict(fn, name)[1]}"


def gltf_extra():
    """The rows of gen_gltf.py's fixtures (spec_*), both loaders each, then load_gltf_model's of every fixture."""
    every = sorted(n for n in os.listdir(os.path.join(GOLDEN, "gltf")) if n.endswith((".glb", ".gltf")))
    return [(fn, s_token(n.encode()), "", f"{EMITTED}{n}") for n in every if n.startswith("spec_")
            for fn in ("load_gltf_meshes", "load_gltf_animations")] + \
        [("load_gltf_model", s_token(n.encode()), "", f"{EMITTED}{n}") for n in every]


def check_gltf():
    """Re-derives every `gltf` row from GlModel (rederive_module) and checks gen_gltf.py's fixtures are current;
    returns the failure count."""
    if not os.path.exists(os.path.join(GOLDEN, "gltf.tsv")):
        return 0
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import gen_gltf
    stale = 0
    for name, data in gen_gltf.fixtures():
        try:
            with open(os.path.join(GOLDEN, "gltf", name), "rb") as f:
                stale += f.read() != data
        except FileNotFoundError:
            stale += 1
    if stale:
        print(f"gltf: {stale} fixtures differ from scripts/oracle/gen_gltf.py's (run it)")
    failures = stale + rederive_module(
        "gltf", "each verdict and output from the glTF 2.0 specification (scripts/oracle/validate.py's GlModel): a "
        "document breaking a MUST decidable from its JSON and binary data is refused (E:Model), as is one beyond the "
        "loaders (external buffer data, a joint under a non-joint under a joint); numbers exact, rounded once (a "
        "normalized integer c/k, a JSON decimal's binary64 narrowed, a matrix's decomposition, flat normals)",
        gltf_reference, gltf_extra(), renote=gltf_note)
    _, body = rows(os.path.join(GOLDEN, "gltf.tsv"))
    loads = sum(1 for r in body if not r[3].startswith("E:"))
    print(f"gltf: {len(body)} rows from the glTF 2.0 model, {loads} loading and {len(body) - loads} refused")
    return failures


# ── shadow (M4 part a) ────────────────────────────────────────────────────────────────────────────────────────────

F32_0_001 = from_bits(0x3A83126F)    # 0.001f32


def cr_pow(x, y):
    """x^y correctly rounded to f64 for the splits' x ≥ 1 (decimal ln and exp at 60 digits)."""
    if math.isnan(x) or math.isnan(y):
        return math.nan
    if y == 0.0 or x == 1.0:
        return 1.0
    if math.isinf(x):
        return math.inf if y > 0 else 0.0
    with decimal.localcontext() as ctx:
        ctx.prec = 60
        return float((decimal.Decimal(x).ln() * decimal.Decimal(y)).exp())


def directional_ref(d, c, e, n, f, q):
    if math.isnan(e) or e <= 0:
        return list(IDENT16)
    span = abs(q(f - n))
    if math.isnan(span) or span < F32_1E_10:
        return list(IDENT16)
    dd = normalize3(d, q)
    up_ref = [1.0, 0.0, 0.0] if abs(dd[1]) > F32_0_99 else [0.0, 1.0, 0.0]
    right = normalize3(cross(dd, up_ref, q), q)
    up = cross(right, dd, q)
    sx = q(1.0 / e)
    sz = q(1.0 / q(f - n))
    return [q(sx * right[0]), q(sx * up[0]), q(sz * dd[0]), 0.0,
            q(sx * right[1]), q(sx * up[1]), q(sz * dd[1]), 0.0,
            q(sx * right[2]), q(sx * up[2]), q(sz * dd[2]), 0.0,
            q(-sx * dot3(right, c, q)), q(-sx * dot3(up, c, q)), q(sz * q(-dot3(dd, c, q) - n)), 1.0]


def splits_ref(n, f, cnt, lam, q, pw):
    """compute_practical_splits; pw(x, y, i) is the pow of split i."""
    near = n if (n > 0 and math.isfinite(n)) else F32_0_001
    far = fmax(f, near) if math.isfinite(f) else near
    lam = 0.5 if math.isnan(lam) else clamp32(lam, 0.0, 1.0)
    count = max(cnt, 1)
    out = [near]
    for i in range(1, count):
        ratio = q(i / count)
        log = q(near * pw(q(far / near), ratio, i))
        uni = q(near + q(q(far - near) * ratio))
        out.append(q(q(lam * log) + q(q(1.0 - lam) * uni)))
    out.append(far)
    return out


# ── shadow: the correctness reference (ADR 0003) ────────────────────────────────────────────────────────────
# - The uniforms' defaults are constants; atlas_columns and tile_viewport(_in) integers.
# - tile_uv(_in): [col·t/s, row·t/s, t/s, t/s] (s = max(size, 1)), each exact value rounded once: the u32 → f32 casts
#   and the scale are the function's own steps.
# - PointShadowMap::new: perspective_90(near, far) × look_at(position, axis, axis) per cube face, the projection and
#   the view its own steps, so each entry is its exact value rounded once: Rust's operations on exact values, IEEE
#   754's rules where an infinity or NaN enters (0·∞ = NaN), mul_mat4's zeros +0 (its sum starts at +0).
# - directional_light_matrix(_at): directional_exact (normalize cancels |d|: each entry z/√W for exact z and W).
# - compute_practical_splits: splits_exact (each split its exact value rounded once by an exact comparator).

def _xa(a, b):
    """a + b on exact values (Fractions) or IEEE specials (floats)."""
    if isinstance(a, float) or isinstance(b, float):
        return float(a) + float(b)
    return a + b


def _xm(a, b):
    """a·b on exact values or IEEE specials (0·∞ is NaN)."""
    if isinstance(a, float) or isinstance(b, float):
        return float(a) * float(b)
    return a * b


def _xv(x):
    return x if not math.isfinite(x) else _Q(x)


def _xout(x):
    return r32(x) if isinstance(x, float) else _rn32_q(x)


def point_shadow_exact(p, n, f):
    """PointShadowMap::new's six face matrices (96 f32), each entry its exact value rounded once."""
    nn, ff, pp = _xv(n), _xv(f), [_xv(x) for x in p]
    d = _xa(nn, _xm(ff, _Q(-1)) if not isinstance(ff, float) else -ff)
    if isinstance(d, float) or abs(d) >= _Q(F32_1E_10):
        if isinstance(d, float) or isinstance(nn, float) or isinstance(ff, float):
            nf = 1.0 / float(d) if float(d) != 0.0 else math.copysign(math.inf, float(d))
            a10, a14 = float(ff) * nf, (float(nn) * float(ff)) * nf
        else:
            a10, a14 = ff / d, nn * ff / d
        proj = [_Q(1), _Q(0), _Q(0), _Q(0), _Q(0), _Q(1), _Q(0), _Q(0), _Q(0), _Q(0), a10, _Q(-1), _Q(0), _Q(0), a14, _Q(0)]
    else:
        proj = [_Q(1) if i % 5 == 0 else _Q(0) for i in range(16)]
    faces = [([1, 0, 0], [0, -1, 0]), ([-1, 0, 0], [0, -1, 0]), ([0, 1, 0], [0, 0, 1]),
             ([0, -1, 0], [0, 0, -1]), ([0, 0, 1], [0, -1, 0]), ([0, 0, -1], [0, -1, 0])]
    out = []
    for fd, up in faces:
        fv = [_Q(x) for x in fd]
        sv = [fv[1] * up[2] - fv[2] * up[1], fv[2] * up[0] - fv[0] * up[2], fv[0] * up[1] - fv[1] * up[0]]
        uv = [sv[1] * fv[2] - sv[2] * fv[1], sv[2] * fv[0] - sv[0] * fv[2], sv[0] * fv[1] - sv[1] * fv[0]]

        def dot(a, b):
            return _xa(_xa(_xm(a[0], b[0]), _xm(a[1], b[1])), _xm(a[2], b[2]))
        ds, du, df = dot(sv, pp), dot(uv, pp), dot(fv, pp)
        neg = lambda x: -x
        view = [sv[0], uv[0], -fv[0], _Q(0), sv[1], uv[1], -fv[1], _Q(0), sv[2], uv[2], -fv[2], _Q(0),
                neg(ds), neg(du), df, _Q(1)]
        for col in range(4):
            for row in range(4):
                acc = _Q(0)
                for k in range(4):
                    acc = _xa(acc, _xm(proj[k * 4 + row], view[col * 4 + k]))
                out.append(_xout(acc))
    return out


def _zsgnf(z):
    """The IEEE sign bit of a z-value: its value's sign, or its zero's."""
    return z[1] if z[0] == 0 else (1 if z[0] < 0 else 0)


def _t2_cmp(xq, nq, dq, aq, m):
    """sign((−P/√A − n)/D − m) for X = −P (xq), n, D and A > 0 exact: sign(D)·sign(X − Y√A), Y = n + m·D."""
    y = nq + m * dq
    if xq >= 0 and y <= 0:
        s = 0 if (xq == 0 and y == 0) else 1
    elif xq <= 0 and y >= 0:
        s = -1
    else:
        s = _sgn(xq * xq, y * y * aq)
        if xq < 0:
            s = -s
    return s if dq > 0 else -s


def directional_exact(d, c, e, n, f):
    """directional_light_matrix_at's 16 outputs, each its exact value rounded once (ADR 0003). With e = d × up_ref and
    g = e × d (normalizing cancels |d|): sx·right = e/(extent·√B), sx·up = g/(extent·√(AB)), sz·d̂ = d/((far − near)·√A),
    the x and y translations −(e·c)/(extent·√B) and −(g·c)/(extent·√(AB)), and the z one (−(d·c)/√A − near)/(far − near)
    (A = |d|², B = |e|²); Rust's zero signs (z-values); the Z-up fallbacks of normalize3 below 1e-10f32 (exactly);
    the up switch |d̂.y| > 0.99f32 exact. An infinite extent or depth bound makes sx or sz a zero (each entry then a
    zero signed by its other factor's exact sign, or NaN against an infinity); a non-finite direction or centre:
    Rust's operations in f64, exact there (a non-finite centre leaves the rotation exact and makes each translation
    NaN or ±∞, signed by the exact zero pattern f64 shares)."""
    if math.isnan(e) or e <= 0:
        return list(IDENT16)
    if not _finite(n, f):
        span = abs(f - n)
        if math.isnan(span):
            return list(IDENT16)
    elif abs(_Q(f) - _Q(n)) < _Q(F32_1E_10):
        return list(IDENT16)
    if not _finite(*d):
        return [r32(v) for v in directional_ref(d, c, e, n, f, ident)]
    c_fin = _finite(*c)
    L2 = _Q(F32_1E_10) ** 2
    dz = [_z(x) for x in d]
    cz = [_z(x) for x in c] if c_fin else None
    a = sum(x[0] * x[0] for x in dz)
    if a < L2:
        ddz, af = [_Z0, _Z0, _Z1], _Q(1)
    else:
        ddz, af = dz, a
    yy = ddz[1][0] ** 2
    upz = [_Z1, _Z0, _Z0] if yy > _Q(F32_0_99) ** 2 * af else [_Z0, _Z1, _Z0]
    ez = _zcross(ddz, upz)
    b = sum(x[0] * x[0] for x in ez)
    if b < L2 * af:
        rz, bf = [_Z0, _Z0, _Z1], _Q(1)
    else:
        rz, bf = ez, b
    gz = _zcross(rz, ddz)
    inf_e = math.isinf(e)
    span_inf = not _finite(n, f)
    eq = None if inf_e else _Q(e)
    if span_inf:
        sz_sign = 0 if (f - n) > 0 else 1                 # sz = 1/(far − near) = ±0
    else:
        dq = _Q(f) - _Q(n)

    def sx_entry(z, w):
        if inf_e:
            return -0.0 if _zsgnf(z) else 0.0             # (+0)·value
        return _out(z, eq * eq * w)

    def sz_entry(z):
        if span_inf:
            return -0.0 if (_zsgnf(z) ^ sz_sign) else 0.0
        zz = _zmul(z, (_Q(1 if dq > 0 else -1), 0 if dq > 0 else 1))
        return _out(zz, dq * dq * af)
    out = [0.0] * 16
    for j in range(3):
        out[4 * j] = sx_entry(rz[j], bf)
        out[4 * j + 1] = sx_entry(gz[j], af * bf)
        out[4 * j + 2] = sz_entry(ddz[j])
    out[15] = 1.0
    if not c_fin:
        f64 = directional_ref(d, c, e, n, f, ident)
        out[12], out[13], out[14] = r32(f64[12]), r32(f64[13]), r32(f64[14])
        return out
    out[12] = sx_entry(_zneg(_zdot(rz, cz)), bf)
    out[13] = sx_entry(_zneg(_zdot(gz, cz)), af * bf)
    pz = _zdot(ddz, cz)                                   # dot(d̂, c)·√A
    nz = _z(n) if math.isfinite(n) else None
    if span_inf:
        if nz is None:                                    # (±∞)·(±0)
            out[14] = math.nan
        else:
            iz = _t2_inner_sign(pz, nz, af)
            out[14] = -0.0 if (iz ^ sz_sign) else 0.0
    else:
        rt = math.isqrt(af.numerator) if af.denominator == 1 else None
        sq = _sqrt_q(af)
        if pz[0] == 0 or sq is not None:
            inner = _zsub(_zneg(pz) if pz[0] == 0 else (-(pz[0] / sq), 1 if pz[0] > 0 else 0), nz)
            out[14] = _out(_zdiv(inner, (dq, 1 if dq < 0 else 0)))
        else:
            xq, nq = -pz[0], nz[0]
            est = float((-float(pz[0]) / math.sqrt(float(af)) - n) / float(dq))
            sg = _t2_cmp(xq, nq, dq, af, _Q(0))
            if sg >= 0:
                out[14] = _round_by_cmp(lambda m: _t2_cmp(xq, nq, dq, af, m), est)
            else:
                out[14] = -_round_by_cmp(lambda m: -_t2_cmp(xq, nq, dq, af, -m), -est)
    return out


def _sqrt_q(q):
    """√q when q ≥ 0 is the square of a rational, else None."""
    if q < 0:
        return None
    a, b = math.isqrt(q.numerator), math.isqrt(q.denominator)
    return _Q(a, b) if a * a == q.numerator and b * b == q.denominator else None


def _t2_inner_sign(pz, nz, af):
    """The IEEE sign bit of (−P/√A) − n, P a z-value (dot(d̂, c)·√A) and n a z-value: exact (zero by IEEE's rules on
    the operands' zeros, a cancellation +0)."""
    xq, nq = -pz[0], nz[0]
    if xq == 0 and nq == 0:
        return (1 - pz[1]) & (1 - nz[1])                   # (−dot) − n of two zeros: −0 iff −dot = −0 and n = +0
    s = _t2_cmp(xq, nq, _Q(1), af, _Q(0))
    return 1 if s < 0 else 0


def _cot_q(x, prec):
    """cot x for an f32 x in (0, π/2) as a Fraction, within 10^-prec of it, relatively: the Taylor series of sin and cos
    in decimal arithmetic."""
    with decimal.localcontext() as ctx:
        ctx.prec = prec + 80
        X = decimal.Decimal(x)
        x2, lim = X * X, decimal.Decimal(10) ** -(prec + 70)
        co, si, t, k = decimal.Decimal(0), decimal.Decimal(0), decimal.Decimal(1), 0
        while abs(t) > lim:
            if k % 2 == 0:
                co += -t if k % 4 == 2 else t
            else:
                si += -t if k % 4 == 3 else t
            k += 1
            t = t * X / k
        return _Q(co) / _Q(si)


def _cot_over_root(theta, num, s):
    """cot θ·num/√s rounded once to f32 (θ an f32 in (0, π/2), num and s > 0 rational): cot θ·num as a rational within
    10^-prec, its two ends each rounded exactly; they agree unless a midpoint lies between them, which more digits
    settle (cot θ is transcendental)."""
    if num == 0:
        return 0.0
    for prec in (60, 200, 800):
        c = _cot_q(theta, prec) * num
        e = _Q(1, 10 ** (prec - 2))
        lo, hi = rn32_over_sqrt(c * (1 - e), s), rn32_over_sqrt(c * (1 + e), s)
        if lo == hi:
            return lo
    raise ValueError("_cot_over_root: more digits, please")


def spot_exact(p, d, theta, n, f):
    """sr_spot_light_matrix's 16 outputs (Cyrius only, 2.4.0): perspective(2θ, near, far) × look_at(p, d, up), the up
    axis directional_exact's, each entry its exact value rounded once and every zero +0; the identity for what is no
    spot light."""
    if not _finite(*p, *d, theta, n, f) or not 0 < n < f or not 0 < theta <= from_bits(0x3FC90FDA):
        return list(IDENT16)
    dq, pq, nq, fq = [_Q(x) for x in d], [_Q(x) for x in p], _Q(n), _Q(f)
    a = sum(x * x for x in dq)
    if a < _Q(F32_1E_10) ** 2:
        dq, a = [_Q(0), _Q(0), _Q(1)], _Q(1)
    up = [1, 0, 0] if dq[1] ** 2 > _Q(F32_0_99) ** 2 * a else [0, 1, 0]
    e = [dq[1] * up[2] - dq[2] * up[1], dq[2] * up[0] - dq[0] * up[2], dq[0] * up[1] - dq[1] * up[0]]
    g = [e[1] * dq[2] - e[2] * dq[1], e[2] * dq[0] - e[0] * dq[2], e[0] * dq[1] - e[1] * dq[0]]
    b = sum(x * x for x in e)
    dot = lambda v: sum(x * y for x, y in zip(v, pq))
    span = fq - nq
    out = []
    for j in range(3):
        out += [_cot_over_root(theta, e[j], b), _cot_over_root(theta, g[j], a * b),
                rn32_over_sqrt(fq * dq[j] / span, a), rn32_over_sqrt(dq[j], a)]
    dp = dot(dq)
    s0 = _t2_cmp(-fq * dp, fq * nq, span, a, _Q(0))
    est = (-float(fq * dp) / math.sqrt(float(a)) - float(fq * nq)) / float(span)
    if s0 == 0:
        z = 0.0
    elif s0 > 0:
        z = _round_by_cmp(lambda m: _t2_cmp(-fq * dp, fq * nq, span, a, m), abs(est))
    else:
        z = -_round_by_cmp(lambda m: -_t2_cmp(-fq * dp, fq * nq, span, a, -m), abs(est))
    out += [_cot_over_root(theta, -dot(e), b), _cot_over_root(theta, -dot(g), a * b), z, rn32_over_sqrt(-dp, a)]
    return [0.0 if v == 0 else v for v in out]


def splits_sanitize(near, far, cnt, lam):
    """compute_practical_splits' guards (comparisons only): near (0.001f32 unless finite and positive), far (at least
    near; near when not finite), λ (0.5 for NaN, else clamped to [0, 1], a −0 kept) and the count (at least 1)."""
    n = near if (near > 0 and math.isfinite(near)) else F32_0_001
    f = fmax(far, n) if math.isfinite(far) else n
    lam = 0.5 if math.isnan(lam) else clamp32(lam, 0.0, 1.0)
    return n, f, lam, max(cnt, 1)


def splits_cmp(nq, fq, lq, n, i, m):
    """sign(s_i − m) for split i of n, s_i = λ·near·(far/near)^(i/n) + (1 − λ)·(near + (far − near)·i/n) (exact
    near, far, λ and a rational m): with W = n·((1 − λ)·U − m) and K = λ·near·n, s_i − m has the sign of K·R + W
    (R = (far/near)^(p/q) > 0, i/n = p/q in lowest terms): W's when λ = 0, +1 when W ≥ 0 (and λ > 0), else that of
    far^p·K^q − near^p·|W|^q (both sides raised to the q-th power)."""
    w = (1 - lq) * (nq * n + (fq - nq) * i) - n * m
    if lq == 0:
        return _sgn(w, 0)
    if w >= 0:
        return 1
    g = math.gcd(i, n)
    p, q = i // g, n // g
    k = lq * nq * n
    return _sgn(fq ** p * k ** q, nq ** p * (-w) ** q)


def splits_exact(near, far, cnt, lam):
    """compute_practical_splits' max(count, 1) + 1 distances (ADR 0003): near, each split i at its exact value
    λ·near·(far/near)^(i/n) + (1 − λ)·(near + (far − near)·i/n) rounded once (i/n exact: the casts are the function's
    own steps; splits_cmp decides each midpoint, ties to even), and far, after Rust's guards (splits_sanitize)."""
    n_, f_, l_, n = splits_sanitize(near, far, cnt, lam)
    nq, fq, lq = _Q(n_), _Q(f_), _Q(l_)
    out = [n_]
    for i in range(1, n):
        est = float(l_ * n_ * cr_pow(f_ / n_, i / n) + (1 - l_) * (n_ + (f_ - n_) * (i / n)))
        out.append(_round_by_cmp(lambda m, i=i: splits_cmp(nq, fq, lq, n, i, m), est))
    out.append(f_)
    return out


def shadow_reference(fn, ins, outs):
    """The correct outputs of one `shadow` row (ADR 0003)."""
    rd = Rd(ins)
    if fn == "ShadowUniforms::default":
        return g_tokens(outs, IDENT16 * 2)
    if fn == "CascadeUniforms::default":
        return g_tokens(outs, [10.0, 30.0, 100.0, 500.0] + IDENT16 * 4)
    if fn == "PointShadowMap::new":
        p, n, f = rd.gs(), rd.g(), rd.g()
        return g_tokens(outs, point_shadow_exact(p, n, f))
    if fn == "compute_practical_splits":
        n, f, cnt, lam = rd.g(), rd.g(), rd.i(), rd.g()
        return g_tokens(outs, splits_exact(n, f, cnt, lam))
    if fn in ("directional_light_matrix", "directional_light_matrix_at"):
        d = rd.gs()
        c = rd.gs() if fn == "directional_light_matrix_at" else [0.0, 0.0, 0.0]
        e, n, f = rd.g(), rd.g(), rd.g()
        return g_tokens(outs, directional_exact(d, c, e, n, f))
    if fn == "spot_light_matrix":
        p, d, th, n, f = rd.gs(), rd.gs(), rd.g(), rd.g(), rd.g()
        return g_tokens(outs, spot_exact(p, d, th, n, f))
    if fn == "atlas_columns":
        sz, t = rd.i(), rd.i()
        return f"i:{max(sz // max(t, 1), 1)}"
    if fn in ("tile_viewport", "tile_uv"):
        sz, t, i = rd.i(), rd.i(), rd.i()
        cols = max(sz // max(t, 1), 1)
    elif fn == "tile_viewport_in":
        cols, t, i = rd.i(), rd.i(), rd.i()
        sz = 0
    else:
        cols, t, sz, i = rd.i(), rd.i(), rd.i(), rd.i()
    cols = max(cols, 1)
    col, row = i % cols, i // cols
    if fn.startswith("tile_viewport"):
        sat = lambda x: min(x, 0xFFFFFFFF)
        return " ".join(f"i:{v}" for v in (sat(col * t), sat(row * t), t, t))
    sc = _Q(t, max(sz, 1))
    return g_tokens(outs, [_rn32_q(col * sc), _rn32_q(row * sc), _rn32_q(sc), _rn32_q(sc)])


_TINY = from_bits(1)                                     # 2^-149
# Probe P26's splits: (near, far, count, λ) bits and what each shows.
P26_ROWS = [
    (0x3f800000, 0x3f800003, 2, 0x00000001, "λ 2^-149, U = (near + far)/2 a midpoint, R irrational: just below it"),
    (0x3f400000, 0x3f403003, 2, 0x00000001, "λ 2^-149, U a midpoint, R = 1 + 2^-11 rational: just below it"),
    (0x40400000, 0x41c00000, 3, 0x3efffffc, "a tie: split 1 = 10 − 4λ exactly (R = 2), to even"),
    (0x40400000, 0x41c00000, 3, 0x3efffff4, "a tie: split 1 = 10 − 4λ exactly (R = 2), to even"),
    (0x3f800000, 0x71800000, 100, 0x3f400000, "far/near 2^100, count 100: R = 2^i, rational at every i"),
    (0x3f800000, 0x40400000, 97, 0x3e99999a, "count 97: q prime"),
    (0x3f000000, 0x49742400, 300, 0x3f666666, "count 300"),
    (0x00000001, 0x7f7fffff, 8, 0x3f000000, "near 2^-149, far the largest f32"),
    (0x00000001, 0x7f7fffff, 3, 0x3f800000, "near 2^-149, far the largest f32, λ 1"),
    (0x3dcccccd, 0x42c80000, 4, 0x00000001, "λ 2^-149: 1 − λ inexact in f64"),
    (0x3dcccccd, 0x42c80000, 4, 0x80000000, "λ −0 (clamp keeps it)"),
    (0x40a00000, 0x40a00000, 4, 0x3f000000, "far = near: every split near"),
]
# Probe P25's directions (f32 bits; centre 0, extent 1, near 0, far 1): the up switch within 2^-55 of 0.99f32, |d|
# within 2^-70 of 1e-10f32 (both below it, where f64 says above), right.x within 2^-50 of a midpoint.
P25_SWITCH = [(0x3d974cb0, 0x3f04b9e6, 0x37003418), (0x3dc2b548, 0x3f2ace52, 0x36fd83e3),
              (0x3d9d6bd8, 0x3f0a18ac, 0x366651cd)]
P25_GUARD = [(0x2edbe6fe, 0x2927c5ac, 0x22eac7b9), (0x2edbe6fd, 0x296d4402, 0x22f5aa91),
             (0x2edbe6f5, 0x2a04a2b1, 0x23e5a843)]
P25_MIDPOINT = [(0x3f31f1fb, 0x00000000, 0x3ef61a00), (0x3eff2f9c, 0x00000000, 0x3eb2df7a),
                (0x3f18b6e6, 0x00000000, 0x3f50ea4b)]
# Probe P25's near-midpoints that the port's own fast path narrows wrong without its slack: (d, c, near, far) bits,
# extent 1 (the x, y and z translations), and (d, near, far) for d̂_x/(far − near) with far − near inexact in f64 (its
# low part deciding the comparison).
P25_X = [((0x4b000b73, 0, 0x4b44f1b7), (0x49c15838, 0, 0xc921ac30), 0, 0x3f800000),
         ((0x4b10c5db, 0, 0x4b1ea821), (0xca5af654, 0, 0xcabd946c), 0, 0x3f800000)]
P25_Y = [((0x4a8df172, 0x3f800000, 0x4ac2154a), (0x49a1f730, 0, 0x4a31029c), 0, 0x3f800000),
         ((0x4ac2a8de, 0x3f800000, 0x4aed7bda), (0x493ea0d0, 0, 0x4a930ae8), 0, 0x3f800000)]
P25_Z = [((0x4b140ff5, 0x3f800000, 0x4b36f71d), (0xc9944620, 0, 0x496ffa40), 0x2f858eec, 0x3f800000),
         ((0x4b7c57a1, 0x3f800000, 0x4b1e9505), (0xc86c8cc0, 0, 0x48bc3420), 0xb1cae035, 0x3f800000)]
P25_DEPTH = [((0x3f7fec0b, 0x3f165e6c, 0x3f011347), 0x2a906321, 0x3fb97417),
             ((0x3f7e38a7, 0x3f518a31, 0x3eb13a37), 0xab36f4f4, 0x3fa5d239)]
_P25_GX, _P25_GZ = from_bits(0x3fa83432), from_bits(0x35d8fa59)   # probe P25: g·c = −z·ulp(z), below f64's rounding
P25_HAND = [
    ([1.0, 2.0, 3.0], None, 1.0, _TINY, F32_1E_10, "far − near = 1e-10f32 − 2^-149 exactly: below it, the identity"),
    ([1.0, 2.0, 3.0], [1.0, 77.0, 3.0], 2.0, 0.5, 10.0, "e·c = 0 exactly: the x translation −0"),
    ([1.0, 2.0, 3.0], [3.0, 2.0 ** -40, -1.0], 2.0, 0.5, 10.0, "g·c = 10·2^-40: the y translation cancels"),
    ([2.0, 3.0, 6.0], [2.0, 3.0, 6.0], 1.0, -7.0, 1.0, "−d̂·c − near = 0 exactly (|d| = 7): the z translation +0"),
    ([2.0, 3.0, 6.0], [2.0 * 2.0 ** -24, 3.0 * 2.0 ** -24, 6.0 * 2.0 ** -24], 1.0, -3.0 - 2.0 ** -20, -(2.0 ** -20),
     "the z translation exactly 1 + 3·2^-24, a tie near carries: to even, up"),
    ([2.0, 3.0, 6.0], [-18.0 * 2.0 ** -24, -17.0 * 2.0 ** -24, -58720252.0 * 2.0 ** -24], 1.0, 0.0, 3.0,
     "the z translation exactly 1 + 3·2^-24, a tie d·c carries: to even, up"),
    ([4.0, 0.0, 3.0], [19.0 * 2.0 ** -24, 0.0, -6.25 + 2.0 ** -21], 5.0, 0.0, 1.0,
     "the x translation exactly 1 + 2^-24, a tie: to even, down"),
    ([4.0, 0.0, 3.0], [25.0 * 2.0 ** -24, 0.0, -6.25], 5.0, 0.0, 1.0,
     "the x translation exactly 1 + 3·2^-24, a tie: to even, up"),
    ([1.0, 2.0, 3.0], [3.0, 2.0 ** -40, -1.0], math.inf, 0.5, 10.0, "extent ∞: zeros signed by the exact values"),
    ([1.0, 2.0, 3.0], [1.0, 77.0, 3.0], math.inf, 0.5, 10.0, "extent ∞ and e·c = 0 exactly"),
    ([2.0, 3.0, 6.0], [2.0, 3.0, 6.0], 1.0, -7.0, math.inf, "far ∞ and −d̂·c − near = 0 exactly: +0"),
    ([1.0, 2.0, 3.0], [math.inf, 0.0, 0.0], 2.0, 0.5, 10.0, "an infinite centre: the rotation exact, ±∞ translations"),
    ([1.0, 2.0, 3.0], [math.nan, 1.0, 0.0], 2.0, 0.5, 10.0, "a NaN centre: the rotation exact, NaN translations"),
    ([1.0, 2.0, 3.0], [1.0, 1.0, 1.0], _TINY, 0.5, 10.0, "extent 2^-149: the entries overflow to ±∞"),
    ([1.0, 2.0, 3.0], [2.0 ** -100, 2.0 ** -99, -(2.0 ** -98)], 1.5 * 2.0 ** 127, 0.5, 10.0,
     "extent 1.5·2^127: subnormal entries"),
    ([_P25_GX, 1.0, _P25_GZ], [_P25_GX, 1.0, _next32(_P25_GZ)], 2.0, 0.5, 10.0,
     "g·c = −z·ulp(z), below f64's rounding of g_y: the y translation exact"),
    ([_P25_GX, 1.0, _P25_GZ], [_P25_GX, 1.0, _next32(_P25_GZ)], math.inf, 0.5, 10.0,
     "extent ∞ and g·c = −z·ulp(z), below f64's rounding: +0"),
]


# Spot lights (2.4.0), each (position, direction, cone, near, far): cones whose cotangent is within 2^-49.2 to 2^-51.6
# of a midpoint of two f32 (a search over every f32 cone above 2^-7), lamps that f64 arithmetic gets wrong,
# exact zeros, exact ties, cancellations, the up switch, the guards, and what is no spot light.
SPOT_NEAR = [0x3D7F9AA0, 0x3D9FB485, 0x3E1A2931, 0x3E73136C]
# Lamps for each of whose entries (x, y, z and w of a column, then of the translation) f64 arithmetic alone gives the
# wrong f32, found by a search over a billion: position, direction, cone, near and far as bits. None came up for the
# first three.
SPOT_WRONG = [
    ("a column's w", (0x40f06f9c, 0xc11060db, 0x3f7e00c4), (0x3e1c7918, 0x3f519aa0, 0xbcfcb440), 0x3e304578, 0x3ed058aa,
     0x41aa77b9),
    ("the x translation", (0x407b16a7, 0xc1107266, 0x3f8c990c), (0x3f53d3da, 0x3df09bd0, 0x3edb71b0), 0x3e408c33,
     0x3ef91486, 0x41e176ce),
    ("the x translation", (0xc050ce42, 0x40a55e4e, 0x411b7050), (0x3ee44114, 0x3e8bb810, 0x3f090cb6), 0x3fa91f9b,
     0x3de3c98b, 0x42414f28),
    ("the y translation", (0x4086f026, 0xc04abdf9, 0x3f38e0d4), (0xbeb95060, 0x3e703a40, 0x3f261eac), 0x3f883363,
     0x3e39a768, 0x41bd449b),
    ("the y translation", (0xc0fcbcbe, 0xc100b83b, 0x40dc7f6e), (0x3eb00bc0, 0x3f3ef2b4, 0xbf220bda), 0x3e6a2b35,
     0x3ecca302, 0x4093571c),
    ("the z translation", (0x408fc09e, 0xc0ee0096, 0x4029951b), (0x3eb7c690, 0xbed428c4, 0xbf659620), 0x3ecff105,
     0x3e41253f, 0x41b2bde4),
    ("the w translation", (0xc11d5ae9, 0xc1088a29, 0xbd7c0940), (0x3f61d28a, 0xbf4e617c, 0x3f7f415e), 0x3f55bee2,
     0x3efb2bb2, 0x414b2dee),
]
SPOT_HAND = [
    ([0.0, 3.0, 0.0], [0.0, -1.0, 0.0], 0.6, 0.1, 20.0, "a lamp that looks straight down"),
    ([0.0, 3.0, 0.0], [0.0, 1.0, 0.0], 0.6, 0.1, 20.0, "straight up"),
    ([1.0, 2.0, 3.0], [0.0, 0.0, 0.0], 0.5, 0.25, 8.0, "no direction: the Z axis"),
    ([1.0, 2.0, 3.0], [1e-11, 2e-11, 0.0], 0.5, 0.25, 8.0, "a direction shorter than 1e-10: the Z axis"),
    ([1.0, 2.0, 3.0], [3.0, 0.0, 4.0], 0.5, 0.25, 8.0, "|d| = 5: rational entries"),
    ([2.0, 3.0, 6.0], [-2.0, -3.0, -6.0], 0.4, 7.0, 21.0, "(d·p)/|d| + near = 0 exactly: the z translation +0"),
    ([4.0, 1.0, -3.0], [3.0, 0.0, 4.0], 0.5, 0.25, 8.0, "d·p = 0 and e·p a sum that cancels in part"),
    ([3.0, 2.0 ** -40, 1.0], [3.0, 0.0, 1.0], 0.5, 0.25, 8.0, "e·p = 0 exactly: the x translation +0"),
    ([3.0, 2.0 ** -40, -1.0], [1.0, 2.0, 3.0], 0.5, 0.25, 8.0, "g·p = 10·2^-40: the y translation cancels"),
    ([0.0, 0.0, 1.0 + 3 * 2.0 ** -23], [0.0, 0.0, 1.0], 0.5, 2.0, 3.0,
     "far/(far − near) = 3: 3·(p + near) = 9 + 9·2^-23, off the f32 grid"),
    ([0.0, 0.0, 0.0], [0.0, 0.0, 1.0], 0.5, 1.0 + 2.0 ** -23, 2.0 + 2.0 ** -22,
     "far − near = near: far/(far − near) = 2, far·near/(far − near) = far"),
    ([5.0 * 2.0 ** -24, 0.0, 6.25], [3.0, 0.0, 4.0], 0.5, 0.25, 8.0, "(d·p)/|d| = 5 + 3·2^-24"),
    ([0.0, 0.0, 1.0 + 2.0 ** -23], [0.0, 0.0, 2.0 ** -20], 0.5, 1.0, 1.5,
     "far/(far − near) = 3 and 3·(2 + 2^-23) = 6 + 3·2^-23"),
    ([25.0 * 2.0 ** -24, 0.0, 6.25], [4.0, 0.0, 3.0], 0.5, 0.25, 8.0, "(d·p)/|d| = 3.75 + 5·2^-22"),
    ([19.0 * 2.0 ** -24, 0.0, 1.25], [3.0, 0.0, 4.0], 0.5, 0.25, 8.0, "(d·p)/|d| = 1 + 11.4·2^-24"),
    ([5.0 * 2.0 ** -24, 0.0, 1.25], [3.0, 0.0, 4.0], 0.5, 0.25, 8.0, "(d·p)/|d| = 1 + 3·2^-24, a tie: to even, up"),
    ([-15.0 * 2.0 ** -24, 0.0, 1.25 + 2.0 ** -22 * 3.125], [3.0, 0.0, 4.0], 0.5, 0.25, 8.0,
     "(d·p)/|d| = 1 + 2^-24, a tie: to even, down"),
    ([1e30, -1e30, 1e30], [1e30, 2e30, -1e30], 0.5, 1e-30, 1e30, "large numbers"),
    ([1.0, 2.0, 3.0], [1.0, 2.0, 3.0], from_bits(1), 0.5, 10.0, "a cone of 2^-149: its entries are ±∞"),
    ([1.0, 2.0, 3.0], [1.0, 2.0, 3.0], from_bits(0x3FC90FDA), 0.5, 10.0, "the widest cone below a right angle"),
    ([2.0 ** -149, 0.0, 2.0 ** -149], [1.0, 2.0, 3.0], 1.5, 0.5, 10.0, "entries below the smallest f32"),
    ([1.0, 2.0, 3.0], [1.0, 2.0, 3.0], from_bits(0x3FC90FDB), 0.5, 10.0, "a right angle: the identity"),
    ([1.0, 2.0, 3.0], [1.0, 2.0, 3.0], 0.0, 0.5, 10.0, "no cone: the identity"),
    ([1.0, 2.0, 3.0], [1.0, 2.0, 3.0], -0.5, 0.5, 10.0, "a negative cone: the identity"),
    ([1.0, 2.0, 3.0], [1.0, 2.0, 3.0], math.nan, 0.5, 10.0, "a cone that is no number: the identity"),
    ([1.0, 2.0, 3.0], [1.0, 2.0, 3.0], 0.5, 0.0, 10.0, "near 0: the identity"),
    ([1.0, 2.0, 3.0], [1.0, 2.0, 3.0], 0.5, -1.0, 10.0, "near below 0: the identity"),
    ([1.0, 2.0, 3.0], [1.0, 2.0, 3.0], 0.5, 10.0, 10.0, "near = far: the identity"),
    ([1.0, 2.0, 3.0], [1.0, 2.0, 3.0], 0.5, 1.0, math.inf, "far ∞: the identity"),
    ([1.0, math.inf, 3.0], [1.0, 2.0, 3.0], 0.5, 1.0, 10.0, "an infinite place: the identity"),
    ([1.0, 2.0, 3.0], [1.0, math.nan, 3.0], 0.5, 1.0, 10.0, "a direction that is no number: the identity"),
]


def spot_rows():
    """The `spot_light_matrix` rows' inputs and notes: SPOT_NEAR, SPOT_WRONG, SPOT_HAND, and 160 lamps by a fixed sequence."""
    rows = []
    for b in SPOT_NEAR:
        for p, d in (([1.0, 1.0, 1.0], [0.0, 0.0, 1.0]), ([0.0, 3.0, 0.0], [0.0, -1.0, 0.0])):
            rows.append((p, d, from_bits(b), 0.125, 16.0, "a cotangent near a midpoint, past f64's reach"))
    for what, p, d, th, n, f in SPOT_WRONG:
        rows.append(([from_bits(b) for b in p], [from_bits(b) for b in d], from_bits(th), from_bits(n), from_bits(f),
                     f"f64 arithmetic alone gets {what} wrong"))
    rows += SPOT_HAND
    state = 20261230

    def u():
        nonlocal state
        state = (state * 6364136223846793005 + 1442695040888963407) % 2 ** 64
        return (state >> 40) / 2 ** 24
    for i in range(160):
        p = [r32(20 * u() - 10) for _ in range(3)]
        d = [r32(2 * u() - 1) for _ in range(3)]
        if i % 8 == 0:
            d = [r32(x / 16) if k != 1 else r32(math.copysign(1.0, x)) for k, x in enumerate(d)]
        n = r32(0.02 + u() * 0.5)
        rows.append((p, d, r32(0.05 + 1.45 * u()), n, r32(n + 1.0 + 60 * u() ** 2), "a lamp"))
    return rows


def shadow_extra_rows():
    """Emitted `shadow` rows (ADR 0003): atlas UVs whose f32 casts and products round; point lights at a −0, an
    infinite and a huge position; directional lights at probe P25's near-ties and the hand-built exact zeros, ties,
    cancellations, guards and infinities (P25_HAND); spot lights (spot_rows); probe P26's splits (P26_ROWS)."""
    rows = []
    for cols, t, sz, i in ((3, 0x1000001, 0x3000001, 7), (5, 2049, 10247, 13), (1000, 3, 3001, 999 * 1000 + 777),
                           (65535, 65537, 0xFFFFFFFF, 0xFFFFFFFF)):
        rows.append(("tile_uv_in", f"i:{cols} i:{t} i:{sz} i:{i}", "v:4 g:0 g:0 g:0 g:0",
                     f"{EMITTED}casts above 2^24, or a product col·(t/s) Rust rounds twice"))
    for p, n, f, what in (([-0.0, 0.0, -0.0], 0.5, 100.0, "a −0 position: +0 entries"),
                          ([math.inf, 1.0, 2.0], 0.1, 10.0, "an infinite x: the translations NaN or ±∞"),
                          ([1e30, -1e30, 3.0], 0.25, 3e38, "huge position and far"),
                          ([1.0, 2.0, 3.0], 0.0, F32_1E_10, "near − far = −1e-10f32 exactly: not below it, projected"),
                          ([1.0, 2.0, 3.0], 0.0, _next32(F32_1E_10, -1), "|near − far| an ulp below 1e-10f32: identity")):
        rows.append(("PointShadowMap::new", "v:3 " + " ".join(_gt(r32(x)) for x in p) + f" {_gt(r32(n))} {_gt(r32(f))}",
                     "v:96 " + " ".join(["g:0"] * 96), f"{EMITTED}{what}"))
    out16 = "v:16 " + " ".join(["g:0"] * 16)
    for group, what in ((P25_SWITCH, "probe P25: |d̂.y| within 2^-55 of 0.99f32, above it"),
                        (P25_GUARD, "probe P25: |d| within 2^-70 of 1e-10f32, below it: the Z-up fallback"),
                        (P25_MIDPOINT, "probe P25: right.x within 2^-50 of a midpoint")):
        for b in group:
            ins = "v:3 " + " ".join(f"g:{x:08x}" for x in b) + " g:3f800000 g:00000000 g:3f800000"
            rows.append(("directional_light_matrix", ins, out16, f"{EMITTED}{what}"))
    for group, what in ((P25_X, "the x translation"), (P25_Y, "the y translation"), (P25_Z, "the z translation")):
        for d, c, n, f in group:
            ins = ("v:3 " + " ".join(f"g:{x:08x}" for x in d) + " v:3 " + " ".join(f"g:{x:08x}" for x in c)
                   + f" g:3f800000 g:{n:08x} g:{f:08x}")
            rows.append(("directional_light_matrix_at", ins, out16,
                         f"{EMITTED}probe P25: {what} near a midpoint, past f64's reach"))
    for d, n, f in P25_DEPTH:
        ins = "v:3 " + " ".join(f"g:{x:08x}" for x in d) + f" g:3f800000 g:{n:08x} g:{f:08x}"
        rows.append(("directional_light_matrix", ins, out16,
                     f"{EMITTED}probe P25: d̂_x/(far − near) within 2^-58 of a midpoint, far − near inexact in f64"))
    for p, d, th, n, f, what in spot_rows():
        ins = ("v:3 " + " ".join(_gt(r32(x)) for x in p) + " v:3 " + " ".join(_gt(r32(x)) for x in d)
               + f" {_gt(r32(th))} {_gt(r32(n))} {_gt(r32(f))}")
        rows.append(("spot_light_matrix", ins, out16, f"{EMITTED}{what}"))
    for nb, fb, cnt, lb, what in P26_ROWS:
        rows.append(("compute_practical_splits", f"g:{nb:08x} g:{fb:08x} i:{cnt} g:{lb:08x}",
                     f"v:{max(cnt, 1) + 1} " + " ".join(["g:0"] * (max(cnt, 1) + 1)), f"{EMITTED}probe P26: {what}"))
    for d, c, e, n, f, what in P25_HAND:
        ins = "v:3 " + " ".join(_gt(r32(x)) for x in d)
        if c is not None:
            ins += " v:3 " + " ".join(_gt(r32(x)) for x in c)
        ins += f" {_gt(r32(e))} {_gt(r32(n))} {_gt(r32(f))}"
        rows.append(("directional_light_matrix" if c is None else "directional_light_matrix_at", ins, out16,
                     f"{EMITTED}{what}"))
    return rows


def check_shadow():
    """tests/golden/shadow.tsv against shadow_reference (rederive_module): every row at its exact value."""
    return rederive_module(
        "shadow", "the uniforms, the atlas, the point-light and directional matrices and the cascade splits at their "
        "exact values rounded once (scripts/oracle/validate.py's shadow_reference)", shadow_reference,
        shadow_extra_rows())


# ── env, pbr_material, pbr_optics (M4 part b) ─────────────────────────────────────────────────────────────────

def _srgb8_table():
    """Rust 1.2.0's decode table, srgb_to_linear(b as f32 / 255) in its f32 sequence (powf correctly rounded): probe
    P24's model of Rust's chain (env_chain), with env_decode, env_encode and env_downsample. tests/golden/tables.tsv's
    row holds the correct table (ADR 0003)."""
    return [srgb_decode(r32(i / 255.0)) for i in range(256)]


def env_decode(fmt, b):
    out = []
    if fmt == 0:
        tab = _srgb8_table()
        for k in range(len(b) // 4):
            px = b[4 * k:4 * k + 4]
            out += [tab[px[0]], tab[px[1]], tab[px[2]], r32(px[3] / 255.0)]
    else:
        for k in range(len(b) // 8):
            px = b[8 * k:8 * k + 8]
            out += [f16_to_f32_ref(px[i] | (px[i + 1] << 8)) for i in (0, 2, 4, 6)]
    return out


def env_encode(fmt, t, pw=powf_cr):
    out = []
    for k in range(len(t) // 4):
        px = t[4 * k:4 * k + 4]
        if fmt == 0:
            out += [to_u8(srgb_encode(px[0], pw)), to_u8(srgb_encode(px[1], pw)), to_u8(srgb_encode(px[2], pw)), to_u8(px[3])]
        else:
            for c in px:
                h = f32_to_f16_ref(c)
                out += [h & 0xFF, h >> 8]
    return out


def env_downsample(t, size):
    if size == 0 or len(t) < 4 * size * size:
        return []
    last, dst, out = size - 1, max(size // 2, 1), []
    for y in range(dst):
        y0, y1 = min(2 * y, last), min(2 * y + 1, last)
        for x in range(dst):
            x0, x1 = min(2 * x, last), min(2 * x + 1, last)
            for c in range(4):
                a, b = t[4 * (y0 * size + x0) + c], t[4 * (y0 * size + x1) + c]
                d, e = t[4 * (y1 * size + x0) + c], t[4 * (y1 * size + x1) + c]
                out.append(r32(0.25 * r32(r32(r32(a + b) + d) + e)))
    return out


def mip_count(w, h):
    return 1 if w == 0 or h == 0 else max(w, h).bit_length()


def env_chain(fmt, face, size, pw=powf_cr):
    levels, n = [], mip_count(size, size)
    if n <= 1:
        return levels
    level, ls = env_decode(fmt, face), size
    for _ in range(1, n):
        level = env_downsample(level, ls)
        ls = max(ls // 2, 1)
        levels.append((ls, env_encode(fmt, level, pw)))
    return levels


# ── env: the correctness reference (ADR 0003) ─────────────────────────────────────────────────────────────────
# - decode_face: an sRGB colour byte decodes to srgb_to_linear(b / 255) with b / 255 exact (tables' correct table,
#   srgb8_table_ref); alpha is b / 255 rounded once; a half widens exactly.
# - encode_face: an sRGB colour byte is round(255·clamp(srgb(l), 0, 1)) half away from zero on the exact srgb(l)
#   (IEC 61966-2-1's exact constants, tables' constants rule): the count of the 255 thresholds at or below l, each the
#   smallest f32 at or above srgb⁻¹((k − ½)/255) (srgb8_encode_thresholds). Alpha is round(255·clamp(a, 0, 1)) half
#   away, exact; a half is the f32's correctly rounded binary16.
# - downsample: each channel (a + b + c + d)/4 at its exact value rounded once; zeros signed as Rust's sum signs them,
#   a non-finite tap by IEEE 754 (f64, exact there).
# - face_mip_chain: each level the exact average of the one before (the box filter, the decode and the levels' values
#   are the chain's own steps), encoded once (env_chain_exact).

_SRGB8_ENC = []


def srgb8_encode_thresholds():
    """The 255 encode thresholds (f32 values): entry k − 1 is the smallest f32 l ≥ 0 whose exact sRGB byte is at least
    k, i.e. the smallest f32 at or above srgb⁻¹((k − ½)/255). Up to the knee (k ≤ 10) that is (k − ½)/(255·12.92),
    rational; past it ((k − ½)/255 + 0.055)/1.055)^(12/5), decided exactly by l^5 against its base's 12th power."""
    if not _SRGB8_ENC:
        for k in range(1, 256):
            y = _Q(2 * k - 1, 510)
            if y / SRGB_SLOPE <= SRGB_LKNEE:
                t = y / SRGB_SLOPE
                f = _rn32_q(t)
                if _Q(f) < t:
                    f = _next32(f)
                if _Q(_next32(f, -1)) >= t:
                    raise ValueError("encode threshold: not the smallest")
            else:
                z12 = ((y + SRGB_A) / SRGB_B) ** 12
                f = r32(float((y + SRGB_A) / SRGB_B) ** 2.4)
                while _Q(f) ** 5 < z12:
                    f = _next32(f)
                while _Q(_next32(f, -1)) ** 5 >= z12:
                    f = _next32(f, -1)
                if not _Q(f) > SRGB_LKNEE:
                    raise ValueError("encode threshold: below the knee")
            _SRGB8_ENC.append(f)
    return _SRGB8_ENC


def srgb_byte_exact(l):
    """An sRGB colour byte: round(255·clamp(srgb(l), 0, 1)) half away from zero on the exact srgb(l); NaN → 0."""
    if math.isnan(l) or l <= 0.0:
        return 0
    t = srgb8_encode_thresholds()
    return sum(1 for x in t if x <= l)


def env_reference(fn, ins, outs):
    """The correct outputs of one `env` row (ADR 0003)."""
    rd = Rd(ins)
    if fn == "mip_level_count":
        return f"i:{mip_count(rd.i(), rd.i())}"
    if fn == "decode_face":
        fmt = rd.i()
        b = [rd.i() for _ in range(int(rd.tok("v")))]
        out = []
        if fmt == 0:
            tab = srgb8_table_ref()
            for k in range(len(b) // 4):
                px = b[4 * k:4 * k + 4]
                out += [tab[px[0]], tab[px[1]], tab[px[2]], _rn32_q(_Q(px[3], 255))]
        else:
            for k in range(len(b) // 8):
                out += [f16_to_f32_ref_exact(b[8 * k + i] | (b[8 * k + i + 1] << 8)) for i in (0, 2, 4, 6)]
        return _gs_tokens(out)
    if fn == "encode_face":
        fmt, t = rd.i(), rd.gs()
        out = []
        for k in range(len(t) // 4):
            px = t[4 * k:4 * k + 4]
            if fmt == 0:
                out += [srgb_byte_exact(px[0]), srgb_byte_exact(px[1]), srgb_byte_exact(px[2]), _ref_to_u8(px[3])]
            else:
                for c in px:
                    h = f32_to_f16_ref_exact(c)
                    out += [h & 0xFF, h >> 8]
        return " ".join([f"v:{len(out)}"] + [f"i:{x}" for x in out])
    if fn == "face_mip_chain":
        fmt, size = rd.i(), rd.i()
        face = [rd.i() for _ in range(int(rd.tok("v")))]
        levels = env_chain_exact(fmt, face, size)
        toks = [f"i:{len(levels)}"]
        for sz, b in levels:
            toks += [f"i:{sz}", f"v:{len(b)}"] + [f"i:{x}" for x in b]
        return " ".join(toks)
    if fn == "downsample":
        size, t = rd.i(), rd.gs()
        if size == 0 or len(t) < 4 * size * size:
            return _gs_tokens([])
        last, dst, out = size - 1, max(size // 2, 1), []
        for y in range(dst):
            y0, y1 = min(2 * y, last), min(2 * y + 1, last)
            for x in range(dst):
                x0, x1 = min(2 * x, last), min(2 * x + 1, last)
                for c in range(4):
                    v = [t[4 * (y0 * size + x0) + c], t[4 * (y0 * size + x1) + c],
                         t[4 * (y1 * size + x0) + c], t[4 * (y1 * size + x1) + c]]
                    if not _finite(*v):
                        f = 0.25 * (((v[0] + v[1]) + v[2]) + v[3])
                        if math.isfinite(f):
                            raise ValueError("env reference: a non-finite tap gave a finite average")
                        out.append(r32(f))
                    else:
                        z = [_z(x) for x in v]
                        sm = _zadd(_zadd(_zadd(z[0], z[1]), z[2]), z[3])
                        out.append(_out((sm[0] / 4, sm[1])))
        return _gs_tokens(out)
    raise KeyError(fn)


# Probe P24 (scripts/probes/math/p24_chain_ties.py): sRGB faces (size, bytes) whose chain Rust's per-level f32
# rounding encodes to a wrong colour byte near a threshold, and one whose bytes ≤ 10 average to k + ½.
P24_CHAIN_COLOUR = [
    (2, [25, 234, 105, 5, 132, 191, 34, 183, 248, 33, 195, 109, 50, 110, 245, 46]),
    (2, [204, 231, 142, 201, 71, 166, 76, 7, 177, 170, 210, 51, 222, 237, 37, 205]),
    (4, [54, 59, 242, 32, 70, 117, 254, 216, 189, 92, 168, 39, 214, 83, 93, 221, 190, 206, 96, 72, 92, 232, 221, 247,
         46, 7, 239, 253, 66, 251, 78, 172, 182, 68, 114, 217, 164, 247, 232, 90, 198, 240, 245, 226, 141, 55, 162, 192,
         225, 113, 223, 101, 94, 63, 120, 181, 100, 138, 9, 201, 50, 80, 173, 200]),
    (4, [255, 222, 3, 181, 211, 90, 148, 220, 79, 203, 161, 85, 165, 43, 87, 3, 198, 107, 56, 220, 33, 181, 235, 120,
         93, 100, 145, 145, 249, 100, 32, 164, 91, 205, 22, 129, 61, 129, 228, 225, 208, 106, 185, 69, 133, 80, 178,
         122, 27, 158, 75, 34, 188, 79, 94, 152, 9, 179, 182, 137, 18, 196, 240, 212]),
]
P24_CHAIN_TIE = [5, 5, 5, 255, 3, 3, 3, 255, 4, 4, 4, 255, 6, 6, 6, 255]


def _face_tokens(fmt, size, face):
    return " ".join([f"i:{fmt}", f"i:{size}", f"v:{len(face)}"] + [f"i:{b}" for b in face])


def env_extra_rows():
    """Emitted `env` rows (ADR 0003): every exact encode threshold and its predecessor, alpha near a half, and
    downsamples whose f32 sum rounds (a tie, a cancellation, zeros)."""
    th = srgb8_encode_thresholds()
    vals = []
    for f in th:
        vals += [f, f, f, 0.5, _next32(f, -1), _next32(f, -1), _next32(f, -1), 0.5]
    rows = [("encode_face", "i:0 " + _gs_tokens(vals[:1024]), "-", f"{EMITTED}the exact thresholds 1–128 and their predecessors"),
            ("encode_face", "i:0 " + _gs_tokens(vals[1024:]), "-", f"{EMITTED}the exact thresholds 129–255 and their predecessors")]
    al = []
    for k in (0, 1, 127, 254):
        m = _Q(2 * k + 1, 510)                     # alpha's (k + ½)/255: never an f32, so its neighbours
        f = _rn32_q(m)
        for g in (_next32(f, -1), f, _next32(f)):
            al += [0.0, 0.0, 0.0, g]
    rows.append(("encode_face", "i:0 " + _gs_tokens(al), "-", f"{EMITTED}alpha around (k + ½)/255"))
    e24 = 2.0 ** -24
    taps = [1.0, e24, e24, e24, 1e8, 1.0, -1e8, 1.0, -0.0, -0.0, -0.0, -0.0, 0.0, -0.0, -0.0, -0.0]
    t2 = []                                        # a 2×2 image: texel (x, y), channel c holds taps[4c + 2y + x]
    for y in range(2):
        for x in range(2):
            t2 += [taps[4 * c + 2 * y + x] for c in range(4)]
    rows.append(("downsample", "i:2 " + _gs_tokens(t2), "-",
                 f"{EMITTED}(1 + 3·2^-24)/4: a tie; (10^8 + 1 − 10^8 + 1)/4 = 1/2; four −0; +0 and three −0"))
    for size, face in P24_CHAIN_COLOUR:
        rows.append(("face_mip_chain", _face_tokens(0, size, face), "-",
                     f"{EMITTED}probe P24: a colour level near a threshold, which Rust's f32 chain misses"))
    rows.append(("face_mip_chain", _face_tokens(0, 2, P24_CHAIN_TIE), "-",
                 f"{EMITTED}probe P24: bytes 5, 3, 4, 6 average 4.5 exactly (rational): 5, half away; Rust 4"))
    rows.append(("face_mip_chain", _face_tokens(0, 2, [0, 0, 0, 0, 0, 0, 0, 1] * 2), "-",
                 f"{EMITTED}alpha bytes 0, 1, 0, 1 average ½ exactly: 1, half away (not ties to even)"))
    rng = random.Random(2401)
    rows.append(("face_mip_chain", _face_tokens(0, 4, [rng.randrange(11) for _ in range(64)]), "-",
                 f"{EMITTED}every byte ≤ 10 (seeded): two levels of the rational branch"))
    edge = sum(([b, b, b, 255] for b in [11] * 61 + [0] * 3), [])
    rows.append(("face_mip_chain", _face_tokens(0, 8, edge), "-",
                 f"{EMITTED}61 bytes 11 and 3 bytes 0: the byte average 10.48 rounds to 10, the exact value to 11"))

    def f16_face(vals):
        out = []
        for v in vals:
            out += [v & 0xFF, v >> 8] * 4
        return out
    rows.append(("face_mip_chain", _face_tokens(1, 2, f16_face([0x6800, 0x3C00, 0x0001, 0x0000])), "-",
                 f"{EMITTED}probe P24: (2048 + 1 + 2^-24 + 0)/4 = 512.25 + 2^-26 rounds up; Rust's f32 sum loses 2^-24"))
    rows.append(("face_mip_chain", _face_tokens(1, 4, f16_face([0x8000] * 16)), "-",
                 f"{EMITTED}every half −0: −0 at each level"))
    rows.append(("face_mip_chain", _face_tokens(1, 2, f16_face([0x8000, 0x0000, 0x8000, 0x8000])), "-",
                 f"{EMITTED}−0, +0, −0, −0: +0"))
    rows.append(("face_mip_chain", _face_tokens(1, 2, f16_face([0x7C00, 0xFC00, 0xFE00, 0x3C00])), "-",
                 f"{EMITTED}∞, −∞, a −NaN and 1: IEEE 754's NaN"))
    # IEEE 754 leaves a NaN's sign open, and x86 and ARM differ; the chain's fixed rule (_f16_avg) decides it.
    rows.append(("face_mip_chain", _face_tokens(1, 2, f16_face([0x7C00, 0xFC00, 0x7E00, 0x3C00])), "-",
                 f"{EMITTED}∞, −∞, a +NaN and 1: the NaN tap's sign, not ∞ + −∞'s (−NaN on x86)"))
    rows.append(("face_mip_chain", _face_tokens(1, 2, f16_face([0x7C00, 0x3C00, 0xFC00, 0x0000])), "-",
                 f"{EMITTED}∞, 1, −∞, 0: the invalid operation's NaN, positive on every target"))
    rows.append(("face_mip_chain", _face_tokens(1, 2, f16_face([0x3C00, 0xFE00, 0x7E00, 0x7C00])), "-",
                 f"{EMITTED}1, −NaN, +NaN, ∞: the first NaN tap's sign"))
    rows.append(("face_mip_chain", _face_tokens(1, 2, f16_face([0x7C00, 0x7C00, 0x0001, 0x7C00])), "-",
                 f"{EMITTED}three +∞ and 2^-24: +∞"))
    rows.append(("face_mip_chain", _face_tokens(1, 4, f16_face([0x7BFF] * 15 + [0x0001])), "-",
                 f"{EMITTED}65504 fifteen times and 2^-24: no overflow, the sums exact"))
    return rows


_D_DEC = {}


def _srgb_dec_d(b, prec):
    """D(b), the exact sRGB decode of b / 255, as a Decimal to prec digits: 5b/16473 up to the knee (b ≤ 10), else
    ((40b + 561)/10761)^(12/5) (decimal's power, within an ulp at prec)."""
    key = (b, prec)
    if key not in _D_DEC:
        with decimal.localcontext() as ctx:
            ctx.prec = prec
            if b <= 10:
                _D_DEC[key] = decimal.Decimal(5 * b) / 16473
            else:
                _D_DEC[key] = (decimal.Decimal(40 * b + 561) / 10761) ** decimal.Decimal("2.4")
    return _D_DEC[key]


def _srgb_thr_d(k, prec):
    """The exact encode threshold T_k = srgb⁻¹((k − ½)/255) to prec digits: (2k − 1)·5/32946 up to the knee (k ≤ 10),
    else ((40k + 541)/10761)^(12/5)."""
    key = (-k, prec)
    if key not in _D_DEC:
        with decimal.localcontext() as ctx:
            ctx.prec = prec
            if k <= 10:
                _D_DEC[key] = decimal.Decimal(5 * (2 * k - 1)) / 32946
            else:
                _D_DEC[key] = (decimal.Decimal(40 * k + 541) / 10761) ** decimal.Decimal("2.4")
    return _D_DEC[key]


def _chain_srgb_byte(w):
    """The sRGB byte of Σ w_b·D(b) (w: byte → exact weight, summing to 1): with every byte ≤ 10 the value is
    (5/16473)·x for x = Σ w_b·b, so the byte is ⌊x + ½⌋ (T_k is (5/16473)(k − ½) there); otherwise it is irrational
    and never on a threshold (no fifth-root class of 40b + 561 or 40k + 541 meets another), so decimal at growing
    precision decides it."""
    if max(w) <= 10:
        x = sum(wt * b for b, wt in w.items())
        return math.floor(x + _Q(1, 2))
    for prec in (40, 80, 160, 320, 640, 1280):
        with decimal.localcontext() as ctx:
            ctx.prec = prec + 10
            v = sum(_dq(wt) * _srgb_dec_d(b, prec + 10) for b, wt in w.items())
        tol = decimal.Decimal(10) ** -(prec - 5)
        cnt, ok = 0, True
        for k in range(1, 256):
            d = v - _srgb_thr_d(k, prec + 10)
            if abs(d) <= tol:
                ok = False
                break
            cnt += d > 0
        if ok:
            return cnt
    raise ValueError("env reference: an sRGB chain byte undecided at 1280 digits")


def _chain_box(vals, size, comb):
    """One downsample of a size × size list (Rust's: empty for size 0 or a short list), each output comb(4 taps)."""
    if size == 0 or len(vals) < size * size:
        return []
    last, dst, out = size - 1, max(size // 2, 1), []
    for y in range(dst):
        y0, y1 = min(2 * y, last), min(2 * y + 1, last)
        for x in range(dst):
            x0, x1 = min(2 * x, last), min(2 * x + 1, last)
            out.append(comb([vals[y0 * size + x0], vals[y0 * size + x1], vals[y1 * size + x0], vals[y1 * size + x1]]))
    return out


def _f16_avg(taps):
    """(a + b + c + d)/4 of exact f16 values (z-values, or float specials): exact, zeros signed by Rust's sum; a special
    by IEEE 754 (the finite taps' exact values cannot change it). IEEE 754 leaves a NaN's sign open (§6.3), and the
    host's arithmetic would decide it (∞ + −∞ is −NaN on x86, +NaN on ARM), so no float arithmetic touches a special
    here: the first NaN tap in tap order gives its sign (§6.2.3: an input NaN propagates); +∞ and −∞ without a NaN give
    the invalid operation's NaN, positive; otherwise the infinity."""
    specials = [t for t in taps if isinstance(t, float)]
    if specials:
        for t in specials:
            if math.isnan(t):
                return math.copysign(math.nan, math.copysign(1.0, t))
        if math.inf in specials and -math.inf in specials:
            return math.copysign(math.nan, 1.0)
        return specials[0]
    sm = _zadd(_zadd(_zadd(taps[0], taps[1]), taps[2]), taps[3])
    return (sm[0] / 4, sm[1])


def env_chain_exact(fmt, face, size):
    """face_mip_chain's correct levels: each the exact average of the level before (the box filter is the chain's own
    step, so are decode and the levels' values: ADR 0003), encoded once. sRGB: a colour channel is Σ w_b·D(b) with
    exact weights, alpha a weighted byte average x (its byte ⌊x + ½⌋, half away); f16: exact dyadics, ties to even."""
    n = mip_count(size, size)
    if n <= 1:
        return []
    if fmt == 0:
        level = [tuple([{face[4 * k + c]: _Q(1)} for c in range(3)] + [_Q(face[4 * k + 3])])
                 for k in range(len(face) // 4)]

        def comb(taps):
            out = []
            for c in range(3):
                w = {}
                for t in taps:
                    for b, wt in t[c].items():
                        w[b] = w.get(b, 0) + wt / 4
                out.append(w)
            return tuple(out + [sum(t[3] for t in taps) / 4])

        def enc(texels):
            out = []
            for t in texels:
                out += [_chain_srgb_byte(t[0]), _chain_srgb_byte(t[1]), _chain_srgb_byte(t[2]),
                        math.floor(t[3] + _Q(1, 2))]
            return out
    else:
        def half(h):
            v = f16_to_f32_ref_exact(h)
            if math.isnan(v):
                return math.copysign(math.nan, -1.0 if h & 0x8000 else 1.0)   # a NaN keeps its sign, as decode does
            return v if not math.isfinite(v) else _z(v)

        level = [tuple(half(face[8 * k + i] | (face[8 * k + i + 1] << 8)) for i in (0, 2, 4, 6))
                 for k in range(len(face) // 8)]

        def comb(taps):
            return tuple(_f16_avg([t[c] for t in taps]) for c in range(4))

        def enc(texels):
            out = []
            for t in texels:
                for v in t:
                    h = f32_to_f16_ref_exact(v) if isinstance(v, float) else f16_round_q(abs(v[0]), 0x8000 * v[1])
                    out += [h & 0xFF, h >> 8]
            return out
    levels, ls = [], size
    for _ in range(1, n):
        level = _chain_box(level, ls, comb)
        ls = max(ls // 2, 1)
        levels.append((ls, enc(level)))
    return levels


def check_env():
    """tests/golden/env.tsv against env_reference (rederive_module): every row at its exact value."""
    return rederive_module(
        "env", "each decoded texel, encoded byte, downsampled value and mip level at its exact value rounded once "
        "(scripts/oracle/validate.py's env_reference; a mip level is the exact average of the exactly decoded texels)",
        env_reference, env_extra_rows())


def material_ref(c, rough, metallic, pad0=0.0):
    return list(c) + [metallic, rough, pad0, 0.0]


def f64_div(a, b):
    if b == 0.0:
        if a == 0.0 or math.isnan(a):
            return math.nan
        return math.copysign(math.inf, a) * math.copysign(1.0, b)
    return a / b


# ── pbr_optics (ADR 0003, Part 0c): F0 and the BRDF LUT at their correct values ─────────────────────────────────────
# Both pass prakash's typed f64 results through soorat's own steps (ADR 0003's composition rule): each is prakash's
# formula evaluated exactly, rounded once to f64, then soorat's step applied exactly (narrowing F0 to f32; the LUT's
# byte, (v.clamp(0, 1)·255).round()). The LUT's formula is Cyrius prakash's pbr_integrate_brdf_lut (ADR 0002
# #27): Hammersley points, GGX half-vectors at φ = 2π·ξ₂ (τ exact: the constants rule), Smith with the image-based-
# lighting k = α/2, and the declared f64 guards (1e-15, the n·v floor 1/1000) as they are.

_PBR_EPS15 = struct.unpack("<d", struct.pack("<Q", 0x3CD203AF9EE75616))[0]   # prakash's _pbr_eps15(), as declared
_PBR_NDV_MIN = 1.0 / 1000.0                       # prakash's _pbr_r(1, 1000): the f64 quotient, as declared


def ior_f0_ref(ior):
    """MaterialUniforms::from_ior's _pad0: prakash 1.2.0's ior_to_f0, ((1 − n)/(1 + n))², exact and rounded once to
    f64, then narrowed to f32. n = −1 gives 2/+0 squared, +∞; a non-finite n IEEE 754's f64 formula (NaN)."""
    if not math.isfinite(ior) or ior == -1.0:
        q = f64_div(1.0 - ior, 1.0 + ior)
        return r32(q * q)
    n = _Q(ior)
    return r32(float(((1 - n) / (1 + n)) ** 2))


def _lut_q8(f):
    """soorat's byte step on an f64 f: (f.clamp(0, 1)·255).round() exactly, halves away from zero (no f64 f lands on
    one: (2k + 1)/510 is not dyadic). NaN gives 0."""
    if math.isnan(f):
        return 0
    v = _Q(min(max(f, 0.0), 1.0)) * 255
    k = math.floor(v)
    return k + (1 if v - k >= _Q(1, 2) else 0)


def _ivq(dn, up, q):
    """The Fraction q as a Decimal interval at the contexts' precision."""
    a, b = decimal.Decimal(q.numerator), decimal.Decimal(q.denominator)
    return dn.divide(a, b), up.divide(a, b)


_BRDF_ROW = {}
_BRDF_COS = {}


def _brdf_cos(i, P):
    """cos φ for sample i, φ = 2π·ξ₂ (ξ₂ the radical inverse of i), as a Fraction interval (lo, hi); cached."""
    key = (i, P)
    if key not in _BRDF_COS:
        _s, c, err = _sincos_2pi(_Q(int(f"{i:032b}"[::-1], 2), 2 ** 32), P + 5)
        _BRDF_COS[key] = (c - err, c + err)
    return _BRDF_COS[key]


def _brdf_row(rough, n, P):
    """The per-sample data of one roughness at P digits: for each i, the intervals of cos θ and h.x = sin θ·cos φ
    (ξ₁ = i/n, ξ₂ the radical inverse of i, cos²θ = (1 − ξ₁)/(1 + (α² − 1)ξ₁) exactly, so sin θ = √(1 − cos²θ) takes
    no cancellation), and k = α/2, 1 − k, the guard; cached."""
    key = (rough, n, P)
    if key in _BRDF_ROW:
        return _BRDF_ROW[key]
    if len(_BRDF_ROW) > 256:
        _BRDF_ROW.clear()
    dn = decimal.Context(prec=P, rounding=decimal.ROUND_FLOOR, Emin=-10 ** 6, Emax=10 ** 6)
    up = decimal.Context(prec=P, rounding=decimal.ROUND_CEILING, Emin=-10 ** 6, Emax=10 ** 6)
    r = _Q(rough)
    a = r * r
    a2 = a * a
    samples = []
    for i in range(n):
        xi1 = _Q(i, n)
        q = (1 - xi1) / (1 + (a2 - 1) * xi1)
        ql, qh = _ivq(dn, up, q)
        ct = (dn.sqrt(ql), up.sqrt(qh))
        sl, sh = _ivq(dn, up, 1 - q)
        st = (dn.sqrt(max(sl, 0)), up.sqrt(sh))
        cq0, cq1 = _brdf_cos(i, P)
        cl, ch = _ivq(dn, up, cq0)[0], _ivq(dn, up, cq1)[1]
        if cl >= 0:
            h0 = (dn.multiply(st[0], cl), up.multiply(st[1], ch))
        elif ch <= 0:
            h0 = (dn.multiply(st[1], cl), up.multiply(st[0], ch))
        else:
            h0 = (dn.multiply(st[1], cl), up.multiply(st[1], ch))
        samples.append((ct, h0))
    k = _ivq(dn, up, a / 2)
    omk = _ivq(dn, up, 1 - a / 2)
    eps = decimal.Decimal(_PBR_EPS15)
    _BRDF_ROW[key] = (dn, up, samples, k, omk, eps)
    return _BRDF_ROW[key]


def _brdf_iv(ndv0, rough, n, P):
    """prakash's pbr_integrate_brdf_lut(ndv0, rough, n) (f64 arguments) as intervals of (scale, bias) at P
    digits, every operation rounded outward; None where a branch (n·l > 0) isn't decided at P."""
    dn, up, samples, k, omk, eps = _brdf_row(rough, n, P)
    nv = _PBR_NDV_MIN if ndv0 < _PBR_NDV_MIN else 1.0 if ndv0 > 1.0 else ndv0   # f64_clamp
    ndv = decimal.Decimal(nv)
    z = decimal.Decimal(0)
    one = decimal.Decimal(1)
    vl, vh = _ivq(dn, up, 1 - _Q(nv) * _Q(nv))
    v0 = (dn.sqrt(max(vl, z)), up.sqrt(vh))

    def g1(cl, ch):                               # G1 at the interval [cl, ch] of n·x in [0, 1]: increasing
        dl = up.add(up.add(up.multiply(cl, omk[1]), k[1]), eps)
        dh = dn.add(dn.add(dn.multiply(ch, omk[0]), k[0]), eps)
        return dn.divide(cl, dl), up.divide(ch, dh)
    gv = g1(ndv, ndv)
    s0 = s1 = b0 = b1 = z
    for (ct, h0) in samples:
        if h0[0] >= 0:
            p0, p1 = dn.multiply(v0[0], h0[0]), up.multiply(v0[1], h0[1])
        elif h0[1] <= 0:
            p0, p1 = dn.multiply(v0[1], h0[0]), up.multiply(v0[0], h0[1])
        else:
            p0, p1 = dn.multiply(v0[1], h0[0]), up.multiply(v0[1], h0[1])
        d0 = dn.add(p0, dn.multiply(ndv, ct[0]))
        d1 = up.add(p1, up.multiply(ndv, ct[1]))
        vd0, vd1 = max(d0, z), max(d1, z)
        l0 = dn.subtract(dn.multiply(dn.multiply(2, vd0), ct[0]), ndv)
        l1 = up.subtract(up.multiply(up.multiply(2, vd1), ct[1]), ndv)
        if l1 <= 0:
            continue
        if l0 <= 0:
            return None
        gl = g1(min(l0, one), min(l1, one))
        g0, g1_ = dn.multiply(gv[0], gl[0]), up.multiply(gv[1], gl[1])
        den0 = dn.add(dn.multiply(ct[0], ndv), eps)
        den1 = up.add(up.multiply(ct[1], ndv), eps)
        gs0 = dn.divide(dn.multiply(g0, vd0), den1)
        gs1 = up.divide(up.multiply(g1_, vd1), den0)
        x0, x1 = max(dn.subtract(one, vd1), z), up.subtract(one, vd0)
        f0 = dn.multiply(x0, dn.multiply(dn.multiply(x0, x0), dn.multiply(x0, x0)))
        f1 = up.multiply(x1, up.multiply(up.multiply(x1, x1), up.multiply(x1, x1)))
        s0 = dn.add(s0, dn.multiply(gs0, max(dn.subtract(one, f1), z)))
        s1 = up.add(s1, up.multiply(gs1, up.subtract(one, f0)))
        b0 = dn.add(b0, dn.multiply(gs0, f0))
        b1 = up.add(b1, up.multiply(gs1, f1))
    nn = decimal.Decimal(n)
    return (dn.divide(s0, nn), up.divide(s1, nn)), (dn.divide(b0, nn), up.divide(b1, nn))


def brdf_lut_ref(size, n):
    """generate_brdf_lut(size, n)'s bytes at their correct values: each texel's (scale, bias) from _brdf_iv at rising
    precision until both ends of each interval, rounded to f64 (float() of a Decimal is correctly rounded), quantize
    to one byte; blue 0, alpha 255. n = 0 gives (0, 0) (prakash writes zeros)."""
    out = []
    for y in range(size):
        rough = (y + 0.5) / size
        for x in range(size):
            ndv0 = (x + 0.5) / size
            if n <= 0:
                out += [0, 0, 0, 255]
                continue
            P = 30
            while True:
                iv = _brdf_iv(ndv0, rough, n, P)
                if iv is not None:
                    bs = [(_lut_q8(float(lo)), _lut_q8(float(hi))) for lo, hi in iv]
                    if all(a == b for a, b in bs):
                        out += [bs[0][0], bs[1][0], 0, 255]
                        break
                P *= 2
                if P > 2000:
                    raise ValueError("pbr_optics reference: a LUT byte undecided at 2000 digits")
    return out


def _po_ior_row(ior, what, c=(0.25, 0.5, 0.75, 1.0), rough=0.5):
    toks = ["v:4"] + [_gt(x) for x in c] + [_f64t(ior), _gt(rough)]
    return ("MaterialUniforms::from_ior", " ".join(toks), "v:4 " + " ".join(["g:00000000"] * 8), f"{EMITTED}{what}")


def pbr_optics_extra():
    """Emitted `pbr_optics` rows (ADR 0003): F0 where its f64 is an f32 midpoint (the composition rule: rounded once to
    f64 it lands on the tie, so the narrowing goes to even, where rounding once to f32 would not), where the f64
    formula's three roundings land on the wrong side, at its extremes (2^±108, 1 from both sides), exact values and
    non-finite indices."""
    h = float.fromhex
    return [
        _po_ior_row(h("0x1.33333050a8e6ap+0"), "F0's f64 is the f32 midpoint itself: narrowed to even (0x3c07679e), "
                    "where rounding F0 once would go down"),
        _po_ior_row(h("0x1.33333085e6596p+0"), "F0 just above a midpoint, where the f64 formula ((1 − n)/(1 + n))² "
                    "rounds three times and lands below it"),
        _po_ior_row(h("0x1.c35f37882587dp+1"), "F0 near a midpoint where the f64 formula's error passes 2^-52 of it, on "
                    "the wrong side"),
        _po_ior_row(-h("0x1.ffffff1000008p-27"), "n ≈ −2^-26: F0 just under 1 + 2^-24 + 2^-53 (the f64 midpoint above an "
                    "f32 midpoint), so its f64 is the f32 midpoint, narrowed to even, 1"),
        _po_ior_row(-h("0x1.ffffff1000009p-27"), "n ≈ −2^-26: F0 just over 1 + 2^-24 + 2^-53, so its f64 is past the f32 "
                    "midpoint, 1 + 2^-23; 1 − n is inexact (its low part decides)"),
        _po_ior_row(h("0x1.0000004800001p-27"), "n ≈ 2^-27: F0 just over 1 − 2^-25 − 2^-54, its f64 the f32 midpoint, "
                    "to even 1; 1 + n's low part decides"),
        _po_ior_row(h("0x1.0000004800002p-27"), "n ≈ 2^-27: F0 just under 1 − 2^-25 − 2^-54, so 1 − 2^-24"),
        _po_ior_row(-1 + 2.0 ** -53, "1 + n = 2^-53: F0 = (2 − 2^-53)²·2^106, near 2^108"),
        _po_ior_row(-1 - 2.0 ** -52, "1 + n = −2^-52: F0 near 2^106"),
        _po_ior_row(1 + 2.0 ** -52, "1 − n = −2^-52: F0 near 2^-106"),
        _po_ior_row(1 - 2.0 ** -53, "1 − n = 2^-53: F0 near 2^-108"),
        _po_ior_row(5e-324, "n subnormal: F0 = 1 − 4·2^-1074 + …, 1"),
        _po_ior_row(1e300, "n = 10^300: F0 = 1 − 4·10^-300 + …, 1"),
        _po_ior_row(-1e300, "n = −10^300: F0 = (1 + 2·10^-300 …)², 1"),
        _po_ior_row(-math.inf, "n = −∞: −∞/∞ squared, NaN"),
        _po_ior_row(3.0, "n = 3: (−2/4)² = ¼ exactly"),
        _po_ior_row(-0.5, "n = −½: (1.5/0.5)² = 9 exactly"),
        _po_ior_row(-3.0, "n = −3: (4/−2)² = 4 exactly"),
    ]


def pbr_optics_reference(fn, ins, outs):
    """The correct outputs of one `pbr_optics` row."""
    rd = Rd(ins)
    if fn == "MaterialUniforms::from_ior":
        c = rd.gs()
        ior = struct.unpack("<d", struct.pack("<Q", int(rd.tok("f"), 16)))[0]
        rough = rd.g()
        return g_tokens(outs, material_ref(c, rough, 0.0, ior_f0_ref(ior)))
    if fn == "generate_brdf_lut":
        size, n = rd.i(), rd.i()
        b = brdf_lut_ref(size, n)
        return " ".join([f"v:{len(b)}"] + [f"i:{v}" for v in b])
    raise ValueError(f"pbr_optics: {fn}: no reference")


# ── acoustic (M5 part a) ──────────────────────────────────────────────────────────────────────────────────────────

F32_0_2 = from_bits(0x3E4CCCCD)       # 0.2f32
F32_1E_10 = from_bits(0x2EDBE6FF)     # 1e-10f32


def fmin(a, b):
    """Rust's f32::min / IEEE minNum: a NaN operand is ignored."""
    if math.isnan(a):
        return b
    if math.isnan(b):
        return a
    return a if a <= b else b


def lerp_color(a, b, t):
    """`Color::lerp` in Rust's f32 sequence, t clamped first."""
    t = clamp32(t, 0.0, 1.0)
    return [r32(p + r32(r32(q - p) * t)) for p, q in zip(a, b)]


def ray_lines(src, paths, ca, cb, f32):
    """`ray_paths_to_lines`' vertices: Rust's f32 band average (f32 true), or the f64 one rounded once (the old f64-once method)."""
    out = []
    for path in paths:
        prev, energy = src, 1.0
        for p, e in path:
            col = lerp_color(ca, cb, r32(1.0 - energy))
            out += prev + col + p + col
            prev = p
            sm = -0.0
            for x in e:
                sm = r32(sm + x) if f32 else sm + x
            avg = r32(sm / 8.0) if f32 else sm / 8.0
            energy = r32(clamp32(avg, 0.0, 1.0)) if math.isfinite(avg) else 0.0
    return out


def portal_lines(pos, n, w, h, col, length, q):
    """`portal_to_lines`' vertices: q = r32 is Rust's f32 sequence, q = ident the f64 formula (rounded once after)."""
    bas = normal_to_basis(n, q)
    rt, up = bas[0:3], bas[3:6]
    hw, hh = q(w * 0.5), q(h * 0.5)
    sr = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    cs = [[q(q(pos[i] + q(a * q(rt[i] * hw))) + q(b * q(up[i] * hh))) for i in range(3)] for a, b in sr]
    tip = [q(pos[i] + q(n[i] * length)) for i in range(3)]
    hs = q(length * F32_0_2)
    back = [q(tip[i] - q(n[i] * hs)) for i in range(3)]
    arm1 = [q(back[i] + q(rt[i] * hs)) for i in range(3)]
    arm2 = [q(back[i] - q(rt[i] * hs)) for i in range(3)]
    segs = [(cs[0], cs[1]), (cs[1], cs[2]), (cs[2], cs[3]), (cs[3], cs[0]), (pos, tip), (tip, arm1), (tip, arm2)]
    return [r32(v) for a, b in segs for v in [*a, *col, *b, *col]]


def decay_vertices(steps):
    out = []
    for k in range(1, len(steps)):
        out += steps[k - 1][0] + steps[k][1] + steps[k][0] + steps[k][1]
    return out


# ── coupled_decay_to_lines: the correctness reference (ADR 0003) ───────────────────────────────────────────────────
# t = i·T/(n − 1) exactly. A term's factor is 10^x with x = −6t/RT60 (τ = RT60/(6 ln 10), ln 10 exact: the constants
# rule), 1 for RT60 = +∞ (x = 0), or e^(−t·2^23) for RT60 ≤ 0 or NaN (τ = f32::EPSILON). E = aₑ·Fₑ + aₗ·Fₗ (aₑ the
# clamped early amplitude, aₗ = 1 − aₑ), raised to 1e-10f32 by Rust's NaN-ignoring max; db = 10·log10 E,
# dn = clamp(db / min(D, −1), 0, 1), the point (o.x + t·x_scale, o.y − dn·y_scale, o.z), and the colour
# early.lerp(late, 1 − f) with f = aₑFₑ/E (½ at the floor). Each output rounded once.
# - log10 E is rational exactly when E is one 10^x term (aₑ or aₗ zero) or both exponents are equal (t = 0 among
#   them: e^0 = 10^0): a·10^x + (1 − a)·10^y = 10^r has no dyadic a in (0, 1). Then y is exact.
# - f is rational exactly when it is 0, 1 or ½, both factors are equal (f = aₑ), or both are powers of 10 an integer
#   k apart (f = aₑ/(aₑ + aₗ·10^k)); then the colour is exact. Elsewhere y and f are transcendental (e^q for a
#   nonzero rational q is: Lindemann), never on a midpoint, and decimal interval arithmetic at rising precision decides
#   each rounding. A term more than P + 60 digits below the other is the interval [0, its bound]: its exp, as large as
#   e^(−10^7), is never computed.

_DC_C10 = _Q(F32_1E_10)


def _dc_rn32(q):
    """The Fraction q rounded once to f32 (ties to even), fast: float(q) is q correctly rounded to f64 (CPython), and
    an f32 midpoint between q and it would be an f64 within half an ulp of it, so it alone; only there (or past f64's
    range) the exact _rn32_q. A zero is +0."""
    try:
        x = q.numerator / q.denominator
    except OverflowError:
        return _rn32_q(q)
    if x == 0.0 or math.isinf(x):
        return _rn32_q(q)
    y = r32(x)
    if y != x:
        o = ulp_step(y, 1)                             # y's f32 neighbour on x's side (ulp_step steps the bits, so
        if (o - x) * (y - x) > 0:                      # for a negative y +1 moves away from zero)
            o = ulp_step(y, -1)
        if (y + o) / 2 == x:
            return _rn32_q(q)
    return y


def _dc_out(z):
    """The z-value z rounded once: its signed zero, else _dc_rn32."""
    if z[0] == 0:
        return -0.0 if z[1] else 0.0
    return _dc_rn32(z[0])


def _dc_lerp(a, b, t):
    """_ac_lerp, rounded by _dc_rn32."""
    if not _finite(a, b):
        return _ac_lerp(a, b, t)
    return _dc_out(_zadd(_z(a), _zmul(_zsub(_z(b), _z(a)), (t, 0))))
_DC_LOG10E_LO = _Q(4342, 10000)                     # log10 e > 0.4342


def _dc_kind(rt):
    """A term's factor: 'p' (10^(−6t/RT60)), 'one' (RT60 = +∞) or 'e' (e^(−t·2^23): RT60 ≤ 0 or NaN)."""
    if math.isnan(rt) or rt <= 0.0:
        return "e"
    return "one" if math.isinf(rt) else "p"


def _dc_x(kind, rt, t):
    """The factor's exponent of 10 as a Fraction, or None for an e^(−t·2^23) factor at t > 0."""
    if kind == "one" or t == 0:
        return _Q(0)
    if kind == "p":
        return -6 * t / _Q(rt)
    return None


def _dc_dec(q):
    return decimal.Decimal(q.numerator) / decimal.Decimal(q.denominator)


_DC_LN10 = {}


def _dc_ln10(P):
    if P not in _DC_LN10:
        with decimal.localcontext() as ctx:
            ctx.prec = P + 40
            _DC_LN10[P] = decimal.Decimal(10).ln()
    return _DC_LN10[P]


_DC_LC10 = {}


def _dc_lc10(P):
    """log10 1e-10f32 at P + 30 digits, cached."""
    if P not in _DC_LC10:
        _DC_LC10[P] = _dc_log10(_DC_C10, P)
    return _DC_LC10[P]


def _dc_log10(q, P):
    """log10 of the Fraction q > 0 at P + 30 digits, as a Fraction (within a relative 10^-(P+20))."""
    with decimal.localcontext() as ctx:
        ctx.prec = P + 30
        ctx.Emin, ctx.Emax = -10 ** 15, 10 ** 15
        return _Q(_dc_dec(q).log10())


def _dc_ub(kind, rt, t):
    """An upper bound on log10 of the factor."""
    x = _dc_x(kind, rt, t)
    return x if x is not None else -t * 2 ** 23 * _DC_LOG10E_LO


def _dc_term(kind, rt, a, t, P):
    """a·F as an interval (lo, hi) of Fractions, F at P + 30 digits (relatively within 10^-(P+20))."""
    if a == 0:
        return _Q(0), _Q(0)
    x = _dc_x(kind, rt, t)
    with decimal.localcontext() as ctx:
        ctx.prec = P + 30
        ctx.Emin, ctx.Emax = -10 ** 15, 10 ** 15
        f = (-(_dc_dec(t) * (2 ** 23))).exp() if x is None else (_dc_dec(x) * _dc_ln10(P)).exp()
        v = _Q(_dc_dec(a) * f)
    r = abs(v) * _Q(1, 10 ** (P + 20))
    return v - r, v + r


_DC_NUM = {}


def _dc_num(kinds, rts, ae, al, t, P):
    """Intervals of aₑFₑ and aₗFₗ: each within a relative 10^-(P+20) of its value, or [0, bound] for a term more than
    P + 60 digits below the other. Memoized for the current step (the floor test, y and the colours share it)."""
    key = (kinds, rts, ae, t, P)
    if key not in _DC_NUM:
        if len(_DC_NUM) > 64:
            _DC_NUM.clear()
        _DC_NUM[key] = _dc_num1(kinds, rts, ae, al, t, P)
    return _DC_NUM[key]


def _dc_num1(kinds, rts, ae, al, t, P):
    ub = [_dc_ub(kinds[0], rts[0], t), _dc_ub(kinds[1], rts[1], t)]
    amp = (ae, al)
    big = 0 if ub[0] >= ub[1] else 1
    sm = 1 - big
    out = [None, None]
    out[big] = _dc_term(kinds[big], rts[big], amp[big], t, P)
    lb = None
    if out[big][1] > 0 and ub[sm] < ub[big] - (P + 40):
        lb = _dc_log10(out[big][1], P)
    if lb is not None and ub[sm] < lb - (P + 60):     # bounded by 10^(lb − P − 59), a short number
        out[sm] = (_Q(0), amp[sm] * _Q(10) ** (math.floor(lb) - P - 59))
    else:
        out[sm] = _dc_term(kinds[sm], rts[sm], amp[sm], t, P)
    return out[0], out[1]


def _dc_decide(f):
    """The f32 nearest the value f(P) brackets ((lo, hi) as Fractions) at rising precision."""
    P = 40
    while P <= 4000:
        lo, hi = f(P)
        a, b = _dc_rn32(lo), _dc_rn32(hi)
        if bits(a) == bits(b):
            return a
        P *= 2
    raise ValueError("decay reference: undecided at 4000 digits")


def _dc_step(kinds, rts, ae, al, t):
    """(floor, log10 E exactly or None, f exactly or None) for a finite t and a non-NaN aₑ."""
    xe, xl = _dc_x(kinds[0], rts[0], t), _dc_x(kinds[1], rts[1], t)
    lex = None
    if ae == 0 and xl is not None:
        lex = xl
    elif al == 0 and xe is not None:
        lex = xe
    elif xe is not None and xe == xl:
        lex = xe
    if lex is not None:                                # E = 10^lex against the floor (log10 1e-10f32 irrational)
        P = 40
        while True:
            lc = _dc_lc10(P)
            if lex > lc + _Q(1, 10 ** P):
                break
            if lex < lc - _Q(1, 10 ** P):
                return True, None, None
            P *= 2
    else:
        ub = [_dc_ub(k, r, t) for k, r in zip(kinds, rts)]
        if all(u < -12 for u in ub):                   # each factor below 10^-12: E below the floor
            return True, None, None
        P = 40
        while True:
            te, tl = _dc_num(kinds, rts, ae, al, t, P)
            if te[0] + tl[0] > _DC_C10:
                break
            if te[1] + tl[1] < _DC_C10:
                return True, None, None
            P *= 2
            if P > 4000:
                raise ValueError("decay reference: E against the floor undecided")
    fex = None
    if ae == 0:
        fex = _Q(0)
    elif al == 0:
        fex = _Q(1)
    elif (xe is not None and xe == xl) or (kinds[0] == "e" and kinds[1] == "e"):
        fex = ae
    elif xe is not None and xl is not None and (xl - xe).denominator == 1 and abs(xl - xe) <= 2000:
        fex = ae / (ae + al * _Q(10) ** int(xl - xe))
    return False, lex, fex


def decay_exact(dc_in, prm):
    """coupled_decay_to_lines' vertices at their exact values (the section's notes)."""
    rte, rtl, ae0 = dc_in[0], dc_in[1], dc_in[2]
    org, tr, dbr, xs, ys, steps, ce, cl = prm
    if steps < 2 or tr <= 0.0:
        return []
    dmin = fmin(dbr, -1.0)
    kinds, rts = (_dc_kind(rte), _dc_kind(rtl)), (rte, rtl)
    ae = None if math.isnan(ae0) else _Q(clamp32(ae0, 0.0, 1.0))
    al = None if ae is None else 1 - ae
    tfin = math.isfinite(tr)
    pts = []
    for i in range(steps):
        t = _Q(i) * _Q(tr) / (steps - 1) if tfin else None
        if tfin and _finite(org[0], xs):
            x = _dc_out(_zadd(_z(org[0]), _zmul((t, 0), _z(xs))))
        elif tfin:
            x = r32(org[0] + float(t) * xs)
        else:
            x = r32(org[0] + (float(i) * (tr / float(steps - 1))) * xs)
        if ae is None or not tfin:                     # E NaN, or a factor e^(−∞) = 0: the floor
            floor, lex, fex = True, None, None
        else:
            floor, lex, fex = _dc_step(kinds, rts, ae, al, t)
        if lex is not None:
            dz = _zdiv(_zmul((_Q(10), 0), _zq(lex) if lex != 0 else _Z0), _z(dmin))
            if dz[0] > 1:
                dz = _Z1
            y = _dc_out(_zsub(_z(org[1]), _zmul(dz, _z(ys)))) if _finite(org[1], ys) else \
                r32(org[1] - _bl_stand(dz) * ys)
        elif not _finite(org[1], ys) or ys == 0:       # dn > 0: a stand-in of 1
            y = _dc_out(_zsub(_z(org[1]), _z(ys))) if _finite(org[1], ys) else r32(org[1] - ys)
        else:
            def ybr(P, t=t, floor=floor):
                if floor:
                    lv = _dc_lc10(P)
                    l0, l1 = lv - (abs(lv) + 1) * _Q(1, 10 ** (P + 10)), lv + (abs(lv) + 1) * _Q(1, 10 ** (P + 10))
                else:
                    te, tl = _dc_num(kinds, rts, ae, al, t, P)
                    e0, e1 = _dc_log10(te[0] + tl[0], P), _dc_log10(te[1] + tl[1], P)
                    l0 = e0 - (abs(e0) + 1) * _Q(1, 10 ** (P + 10))
                    l1 = e1 + (abs(e1) + 1) * _Q(1, 10 ** (P + 10))
                dm = _Q(dmin)                          # negative: dn = 10·L/dm decreases as L grows
                lo, hi = min(max(10 * l1 / dm, _Q(0)), _Q(1)), min(max(10 * l0 / dm, _Q(0)), _Q(1))
                ya, yb = _Q(org[1]) - hi * _Q(ys), _Q(org[1]) - lo * _Q(ys)
                return min(ya, yb), max(ya, yb)
            y = _dc_decide(ybr)
        col = []
        for a, b in zip(ce, cl):
            if floor:
                col.append(_dc_lerp(a, b, _Q(1, 2)))
            elif fex is not None:
                col.append(_dc_lerp(a, b, 1 - fex))
            elif not _finite(a, b) or a == b:          # 1 − f in (0, 1): a nonzero stand-in, or nothing to scale
                col.append(_dc_lerp(a, b, _Q(1, 2)))
            else:
                def cbr(P, a=a, b=b, t=t):
                    te, tl = _dc_num(kinds, rts, ae, al, t, P)
                    e0, e1 = te[0] + tl[0], te[1] + tl[1]
                    f = (te[0] / e1, te[1] / e0)       # f = aₑFₑ/E and 1 − f = aₗFₗ/E as intervals
                    u = (tl[0] / e1, tl[1] / e0)
                    qa, qb = _Q(a), _Q(b)              # a + (b − a)(1 − f) = a·f + b·(1 − f): no cancellation
                    pa = sorted((qa * f[0], qa * f[1]))
                    pb = sorted((qb * u[0], qb * u[1]))
                    return pa[0] + pb[0], pa[1] + pb[1]
                col.append(_dc_decide(cbr))
        pts.append(([x, y, org[2]], col))
    return decay_vertices(pts)


def pressure_slice_ref(dims, vals, org, sp, y, mode, alpha, f32):
    """`pressure_map_slice`'s mesh: Rust's f32 slice height (f32 true) or the f64 one rounded once (the old f64-once method)."""
    nx, ny, nz = dims
    n = nx * ny * nz
    if y >= ny or n == 0 or n > len(vals):
        return [], []
    sl = [vals[iz * ny * nx + y * nx + ix] for iz in range(nz) for ix in range(nx)]
    fin = [v for v in sl if math.isfinite(v)]
    mn, mx = (0.0, 0.0)
    if fin:
        mn, mx = fin[0], fin[0]
        for v in fin[1:]:
            mn = v if v <= mn else mn
            mx = v if v >= mx else mx

    def color(ix, iz):
        v = sl[iz * nx + ix]
        if mode == 1:
            return signed_color(signed_t_ref(v, mn, mx, False))[0:3] + [alpha]
        return heat_map(unit_t_ref(v, mn, mx))[0:3] + [alpha]
    gy = r32(org[1] + r32(y * sp)) if f32 else r32(org[1] + y * sp)
    return xz_mesh(nx, nz, org[0], org[2], gy, sp, sp, f32, color)


# ── directivity_balloon_to_mesh: the correctness reference (ADR 0003) ──────────────────────────────────────────────
# θ = π·i/lat and φ = 2π·j/lon exactly (π exact: the constants rule); the direction (sin θ cos φ, cos θ, sin θ sin φ)
# exactly; the front normalized exactly (its guard on the exact length); the lookup angle acos(dir·front) exactly, its
# nearest azimuth by exact distances (the first of equal ones); the gain the exact band mean S/8 (goonj's f64 gains, a
# missing or non-finite one 1, the sum from −0 as Rust's); the radius base + gain·scale, each position centre +
# dir·radius, the normal the direction, the UVs j/lon and i/lat and the colour the heat map of the gain, each rounded
# once. A direction component is rational only where Niven's theorem or the pentagon pair cos 36° − cos 72° = ½ makes it
# so (a k/4: Conway and Jones); `_bl_d` takes such a value exactly when it lies within 10^-150 of a k/4 at 200 digits.

_BL_TIE_DIGITS = 400


def _bl_factors(ti, tj, k):
    """Direction component k's factors (t, which): sin (0) or cos (1) of 2πt."""
    return [[(ti, 0), (tj, 1)], [(ti, 1)], [(ti, 0), (tj, 0)]][k]


_BL_D = {}


def _bl_d(ti, tj, k, digits):
    """Direction component k as (value, err): an exact Fraction (err 0) where it is rational, else an approximation at
    digits with its bound."""
    key = (ti, tj, k)
    fs = _bl_factors(ti, tj, k)
    ex = [_trig_exact(t, w) for t, w in fs]
    if all(e is not None for e in ex):
        v = _Q(1)
        for e in ex:
            v *= e
        return v, _Q(0)
    if any(e == 0 for e in ex if e is not None):
        return _Q(0), _Q(0)
    if key not in _BL_D:                           # rational? (a k/4 within 10^-150 at 200 digits)
        val, top = _Q(1), _Q(1)
        for (t, w), e in zip(fs, ex):
            sv, cv, err = _sc2pi(t, 200)
            v = e if e is not None else (sv if w == 0 else cv)
            er = _Q(0) if e is not None else err
            val *= v
            top *= abs(v) + er
        q = _Q(round(val * 4), 4)
        _BL_D[key] = q if abs(val - q) < _Q(1, 10 ** 150) else None
    if _BL_D[key] is not None:
        return _BL_D[key], _Q(0)
    val, top = _Q(1), _Q(1)
    for (t, w), e in zip(fs, ex):
        sv, cv, err = _sc2pi(t, digits)
        v = e if e is not None else (sv if w == 0 else cv)
        er = _Q(0) if e is not None else err
        val *= v
        top *= abs(v) + er
    return val, top - abs(val)


def _bl_zero_sign(ti, tj, k):
    """The IEEE sign bit of an exactly zero direction component: its factors' signs xor-ed (a zero factor is +0)."""
    sign = 0
    for t, w in _bl_factors(ti, tj, k):
        e = _trig_exact(t, w)
        v = e if e is not None else (_sc2pi(t, 40)[0] if w == 0 else _sc2pi(t, 40)[1])
        sign ^= 1 if v < 0 else 0
    return sign


def _dec_sqrt_q(x, digits):
    """√x (a Fraction ≥ 0) as a Fraction within 10^-digits·max(1, √x)."""
    with decimal.localcontext() as ctx:
        ctx.prec = digits + 20
        r = (decimal.Decimal(x.numerator) / decimal.Decimal(x.denominator)).sqrt()
    return _Q(r)


def _dec_cos_q(m, digits):
    """cos m (a Fraction, |m| ≤ 4) as (Fraction, err)."""
    with decimal.localcontext() as ctx:
        ctx.prec = digits + 10
        _, c = _dec_taylor(decimal.Decimal(m.numerator) / decimal.Decimal(m.denominator),
                           decimal.Decimal(10) ** -(digits + 8))
    return _Q(c), _Q(1, 10 ** digits)


def _bl_c(ti, tj, fq, F, digits):
    """dir·front at digits as (value, err): (Σ d_k·f_k)/√F, f Fractions, F = Σ f²."""
    val, err = _Q(0), _Q(0)
    for k in range(3):
        if fq[k] == 0:
            continue
        v, e = _bl_d(ti, tj, k, digits)
        val += v * fq[k]
        err += e * abs(fq[k])
    s = _dec_sqrt_q(F, digits)
    se = _Q(1, 10 ** digits) * max(_Q(1), s)
    c = val / s
    return c, (err + abs(val) * se / s) / (s - se) + _Q(1, 10 ** digits)


def _bl_side(ti, tj, fq, F, m):
    """The sign of θL − m, θL = acos(dir·front) ∈ [0, π], m a Fraction: 0 for a tie (m = 0 with dir·front = 1, or
    undecided at _BL_TIE_DIGITS, where the port takes the tie too)."""
    if m < 0:
        return 1
    if m == 0:
        c, e = _bl_c(ti, tj, fq, F, _BL_TIE_DIGITS)
        return 0 if c + e >= 1 - _Q(1, 10 ** 300) else 1
    if m > _Q(_dec_pi_at(60)) + _Q(1, 10 ** 50):
        return -1
    digits = 40
    while digits <= _BL_TIE_DIGITS:
        c, e = _bl_c(ti, tj, fq, F, digits)
        cm, ce = _dec_cos_q(m, digits)
        if c - e > cm + ce:
            return -1
        if c + e < cm - ce:
            return 1
        digits *= 2
    return 0


def _bl_nearest(az, side):
    """nearest_index(azimuths, θL) at exact distances: the first finite azimuth of least |a − θL|. side(m) is the sign
    of θL − m (memoized here)."""
    memo = {}
    best = None
    for k, a in enumerate(az):
        if not math.isfinite(a):
            continue
        if best is None:
            best = k
            continue
        b = az[best]
        if a == b:
            continue
        m = (_Q(a) + _Q(b)) / 2
        if m not in memo:
            memo[m] = side(m)
        s = memo[m]
        if s != 0 and ((a < b and s < 0) or (a > b and s > 0)):
            best = k
    return best


def _bl_gain(az, el, gains, azi, eli):
    """The band mean S/8 as a z-value (the sum from −0, so S is −0 only when every term is −0), or 1 (a literal) when
    the azimuth or elevation is missing."""
    if azi is None or eli is None:
        return _Z1
    flat_i = eli * len(az) + azi
    terms = [g[flat_i] if flat_i < len(g) and math.isfinite(g[flat_i]) else 1.0 for g in gains]
    s = sum((_Q(v) for v in terms), _Q(0))
    if s != 0:
        return (s / 8, 1 if s < 0 else 0)
    return (_Q(0), 1 if all(v == 0 and math.copysign(1.0, v) < 0 for v in terms) else 0)


def _bl_pos(c, ti, tj, k, rz):
    """c + d_k·r at its exact value rounded once (rz the radius as a z-value)."""
    d, e = _bl_d(ti, tj, k, 40)
    if e == 0:
        dz = (d, _bl_zero_sign(ti, tj, k)) if d == 0 else _zq(d)
        return _out(_zadd(_z(c), _zmul(dz, rz)))
    if rz[0] == 0:
        return _out(_zadd(_z(c), (_Q(0), (1 if d < 0 else 0) ^ rz[1])))
    digits = 40
    while True:
        d, e = _bl_d(ti, tj, k, digits)
        val = _Q(c) + d * rz[0]
        bound = abs(rz[0]) * e
        lo, hi = val - bound, val + bound
        if lo > 0 or hi < 0:
            x, y = _rn32_q(lo), _rn32_q(hi)
            if bits(x) == bits(y):
                return x
        digits *= 2
        if digits > 5000:
            raise ValueError("balloon reference: a position undecided at 5000 digits")


def _bl_stand(z):
    """An f64 stand-in for the exact z-value z in IEEE 754 arithmetic with an infinity: its sign, or its signed zero."""
    if z[0] == 0:
        return -0.0 if z[1] else 0.0
    return -1.0 if z[0] < 0 else 1.0


def balloon_exact(az, el, gains, center, front, base, scale, lat, lon):
    """directivity_balloon_to_mesh at its exact values (the section's notes)."""
    if lat < 2 or lon < 3:
        return [], []
    lat, lon = min(lat, 1024), min(lon, 1024)
    fmode, fq, F = "f", None, None
    if any(math.isnan(x) for x in front):
        fmode = "z"
    elif any(math.isinf(x) for x in front):
        fmode = "nan"                              # front/∞: a NaN component, so every dir·front is NaN
    else:
        fq = [_Q(x) for x in front]
        F = sum((x * x for x in fq), _Q(0))
        if F <= _Q(1, 2 ** 46):                    # |front| ≤ f32::EPSILON, exactly
            fmode = "z"
    if fmode == "z":
        fq, F, fmode = [_Q(0), _Q(0), _Q(1)], _Q(1), "f"
    eli = None
    for k, e in enumerate(el):
        if math.isfinite(e) and (eli is None or abs(e) < abs(el[eli])):
            eli = k
    rfin = math.isfinite(base) and math.isfinite(scale)
    vs = []
    for i in range(lat + 1):
        ti = _Q(i, 2 * lat)
        for j in range(lon + 1):
            tj = _Q(j, lon)
            if fmode == "nan":
                azi = next((k for k, a in enumerate(az) if math.isfinite(a)), None)
            else:
                azi = _bl_nearest(az, lambda m: _bl_side(ti, tj, fq, F, m))
            gz = _bl_gain(az, el, gains, azi, eli)
            nrm = [_prod_ref(_Q(1), _bl_factors(ti, tj, k)) for k in range(3)]
            pos = []
            for k in range(3):
                if rfin and math.isfinite(center[k]):
                    pos.append(_bl_pos(center[k], ti, tj, k, _zadd(_z(base), _zmul(gz, _z(scale)))))
                elif rfin:                         # a non-finite centre plus a finite d·r
                    pos.append(r32(center[k]))
                else:                              # base + gain·scale is ±∞ or NaN: IEEE 754 on stand-ins
                    r = base + _bl_stand(gz) * scale
                    d, e = _bl_d(ti, tj, k, 40)
                    ds = (-0.0 if _bl_zero_sign(ti, tj, k) else 0.0) if d == 0 else (-1.0 if d < 0 else 1.0)
                    pos.append(r32(center[k] + ds * r))
            vs.append(vtx(pos, nrm, (_rn32_q(_Q(j, lon)), _rn32_q(_Q(i, lat))), heat_exact(gz)))
    return vs, lattice(lat, lon)


# ── M5's producer-free modules: acoustic, thermo, fluid (the correctness reference, ADR 0003) ─────────────────────
# Each heat map is `visualization_heat_map` (_ref_heat_map: every channel one exact operation, so exact). The defaults
# are the code's constants: Rust's decimal literals each rounded once to f32 (ADR 0003's constants rule), its enums and
# integers as declared, max_density and max_pressure 1000 as f64.

def _lit32(text):
    """A decimal literal as Rust's f32: its exact value rounded once."""
    return _rn32_q(_Q(text))


def _c4(r, g, b, a):
    return "v:4 " + " ".join(_gt(_lit32(x)) for x in (r, g, b, a))


def m5_core_reference(fn, ins, outs):
    """The correct outputs of one `acoustic`, `thermo` or `fluid` row (built here, tokens and all)."""
    red, green, white = _c4("1", "0", "0", "1"), _c4("0", "1", "0", "1"), _c4("1", "1", "1", "1")
    if fn in ("acoustic_heat_map", "thermal_heat_map", "fluid_heat_map", "em_heat_map"):
        return "v:4 " + " ".join(_gt(x) for x in _ref_heat_map(g_values(ins)[0]))
    if fn == "AcousticVisParams::default":
        return f"e:AcousticColorMode.Pressure {_c4('0.392', '0.584', '0.929', '1.0')} {_gt(_lit32('1.0'))}"
    if fn == "EmVisParams::default":
        return f"e:EmColorMode.Magnitude {_c4('0.392', '0.584', '0.929', '1.0')} {_gt(_lit32('1.0'))}"
    if fn == "DecayCurveParams::default":
        head = " ".join(_gt(_lit32(x)) for x in ("0", "0", "0", "3.0", "-60.0", "1.0", "1.0"))
        return f"v:3 {head} i:100 {green} {red}"
    if fn == "ThermalVisParams::default":
        return f"e:ThermalColorMode.Temperature {red} {_gt(_lit32('1.0'))}"
    if fn == "CycleDiagramParams::default":
        head = " ".join(_gt(_lit32(x)) for x in ("0", "0", "0", "1.0", "1.0"))
        return f"v:3 {head} {red} {_c4('0.2', '0.5', '1.0', '1.0')}"
    if fn == "ParticleColorParams::default":
        return f"e:FluidColorMode.Solid {white} {_gt(_lit32('10.0'))} {_f64t(1000.0)} {_f64t(1000.0)}"
    raise KeyError(fn)


def m5_heat_extra(module, fn):
    """Emitted heat-map rows for `module`: the edges its recorded rows miss (±0, the smallest subnormal and normal,
    each stop and an ulp either side, the ends, ±∞, NaN)."""
    path = os.path.join(GOLDEN, f"{module}.tsv")
    have = set()
    if os.path.exists(path):
        _, body = rows(path)
        have = {ins for f, _c, ins, _o, note in body if f == fn and not note.startswith(EMITTED)}
    edges = [0.0, -0.0, from_bits(1), from_bits(0x00800000), 0.25, 0.5, 0.75, 1.0, _next32(1.0, -1), -1.0, 2.0,
             math.inf, -math.inf, math.nan]
    for stop in (0.25, 0.5, 0.75):
        edges += [_next32(stop, -1), _next32(stop, 1)]
    out = []
    for t in edges:
        ins = _gt(t)
        if ins not in have:
            have.add(ins)
            out.append((fn, ins, "v:4 g:0 g:0 g:0 g:0", f"{EMITTED}t {t!r}: an edge of the heat map's bands"))
    return out


# ── acoustic_render: the correctness reference (ADR 0003), bite by bite ───────────────────────────────────────
# - goonj's values are inputs (f64 in Cyrius goonj; the rows hold f32 values); the `into()` casts, the f32 arithmetic on
#   them and soorat's own sub-calls (Color::lerp, unit_t, the heat map, signed_t, xz_heatmap_mesh) are the functions'
#   own steps, so each output is its exact value rounded once.
# - ray_paths_to_lines: a segment's colour start.lerp(end, 1 − e) channel by channel, e = Σ energies / 8 clamped to
#   [0, 1] (0 when not finite) exactly: a + (b − a)·(1 − e) = (8b + (a − b)·Σe)/8.
# - pressure_map_slice: the slice's height origin.y + y·spacing and its edges origin + (i ∓ ½)·spacing exact; a colour the
#   heat map of unit_t's exact quotient, or signed_rgba of signed_t's exact quotient (its branch on the quotient's
#   sign: a negative one that rounds to −0 is blue).
# - portal_to_lines: normal_to_basis's two normalizations exact (portal_exact: a coordinate is a rational part and up to
#   two terms k/√s, signed by two squarings).
# - mode_pattern_to_mesh: its HeightField (origin −size·0.5, spacing size/(n − 1)) and the heights v·height_scale are
#   its own intermediates, as generate_terrain's, so every vertex is exact through _hf_core; a colour the heat map of
#   the exact v·0.5 + 0.5 or signed_rgba of v.
# - directivity_balloon_to_mesh: balloon_exact (its section above).
# - coupled_decay_to_lines: decay_exact (its section above).


def _ac_lerp(a, b, t):
    """Color::lerp's channel a + (b − a)·t at its exact value rounded once (t a Fraction in [0, 1]); IEEE 754's zero
    on the exact terms; a non-finite channel by IEEE 754 on stand-ins (t counts by being zero or not)."""
    if not _finite(a, b):
        tf = 0.0 if t == 0 else 1.0
        return r32(a + (b - a) * tf)
    return _out(_zadd(_z(a), _zmul(_zsub(_z(b), _z(a)), (t, 0))))


def ray_exact(src, paths, ca, cb):
    """ray_paths_to_lines at its exact values: the energy after a bounce Σe/8 clamped to [0, 1] (0 when the sum is not
    finite), each segment coloured ca.lerp(cb, 1 − e)."""
    out = []
    for path in paths:
        prev, e = src, _Q(1)
        for pt, en in path:
            col = [_ac_lerp(x, y, 1 - e) for x, y in zip(ca, cb)]
            out += prev + col + pt + col
            prev = pt
            if all(math.isfinite(x) for x in en):
                e = min(max(sum((_Q(x) for x in en), _Q(0)) / 8, _Q(0)), _Q(1))
            else:
                sf = -0.0
                for x in en:
                    sf += x
                e = _Q(0) if not math.isfinite(sf) else min(max(_Q(sf) / 8, _Q(0)), _Q(1))
    return out


def pressure_slice_exact(dims, vals, org, sp, y, mode, alpha):
    """pressure_map_slice at its exact values: y = origin.y + y·spacing and the edges origin + (i ∓ ½)·spacing exactly
    (_th_edges), UVs i/n, a colour the heat map of unit_t's exact quotient (grid_t_exact) or signed_rgba(signed_t)."""
    nx, ny, nz = dims
    n = nx * ny * nz
    if y >= ny or n == 0 or n > len(vals) or nx * nz > MAX_QUADS_N:
        return [], []
    sl = [vals[iz * ny * nx + y * nx + ix] for iz in range(nz) for ix in range(nx)]
    fin = [v for v in sl if math.isfinite(v)]
    mn, mx = (0.0, 0.0)
    if fin:
        mn, mx = fin[0], fin[0]
        for v in fin[1:]:
            mn = v if v <= mn else mn
            mx = v if v >= mx else mx

    def color(ix, iz):
        v = sl[iz * nx + ix]
        if mode == 1:
            return signed_exact(signed_t_z(v, mn, mx)) + [alpha]
        return heat_exact(grid_t_exact(v, mn, mx))[0:3] + [alpha]
    gy = _th_out(_th_op('+', _th_z(org[1]), _th_op('*', (_Q(y), 0), _th_z(sp))))
    vs, idx = [], []
    for iz in range(nz):
        z0, z1 = _th_edges(org[2], iz, sp)
        v0, v1 = _rn32_q(_Q(iz, nz)), _rn32_q(_Q(iz + 1, nz))
        for ix in range(nx):
            col = color(ix, iz)
            x0, x1 = _th_edges(org[0], ix, sp)
            u0, u1 = _rn32_q(_Q(ix, nx)), _rn32_q(_Q(ix + 1, nx))
            b = len(vs)
            for pos, uv in (((x0, gy, z0), (u0, v0)), ((x1, gy, z0), (u1, v0)), ((x1, gy, z1), (u1, v1)),
                            ((x0, gy, z1), (u0, v1))):
                vs.append(list(pos) + [0.0, 1.0, 0.0] + list(uv) + col)
            idx += [b + i for i in (0, 3, 2, 0, 2, 1)]
    return vs, idx


def signed_t_z(v, mn, mx):
    """signed_t's exact quotient v / max(|min|, |max|) as a z-value; a float where signed_t's value is a literal 0 (a
    non-finite v, a scale NaN or ≤ f64::EPSILON) or IEEE 754's zero over an infinite scale."""
    sc = abs_scale(mn, mx)
    if not math.isfinite(v) or math.isnan(sc) or sc <= 2.0 ** -52:
        return 0.0
    if math.isinf(sc):
        return _zero_of(_z(v))
    return _zdiv(_z(v), (_Q(sc), 0))


def signed_exact(t):
    """signed_value_color's r, g, b at the exact t (a z-value, or a float that is exactly the value): t clamped to
    [−1, 1], red (t, 0, 0) where t ≥ 0 (a −0 included), else blue (0, 0, −t), each channel rounded once. The branch
    takes t's exact sign: a negative t that rounds to −0 is blue, (0, 0, +0)."""
    if isinstance(t, float):
        return signed_color(t)[0:3]
    q = min(max(t[0], _Q(-1)), _Q(1))
    if q < 0:
        return [0.0, 0.0, _out((-q, 0))]
    return [_out((q, t[1])), 0.0, 0.0]


def _mode_axis(size, n):
    """mode_pattern_to_mesh's vertex coordinates along an axis of n samples, −size·0.5 + i·(size/(n − 1)) (one sample:
    Rust's spacing 0.0, so −size·0.5 + 0·0), and that spacing as _hf_slope takes it."""
    if n > 1:
        return _terrain_axis(size, n - 1)
    if not math.isfinite(size):
        return [r32(-size * 0.5 + 0.0 * 0.0)], 0.0
    return [_out(_zadd(_zmul(_zneg(_z(size)), _ZHALF), _zmul(_Z0, _Z0)))], _Z0


def mode_color_exact(v, mode, alpha):
    """mode_pattern_to_mesh's colour of a finite sample v: Pressure and Energy the heat map of the exact v·0.5 + 0.5,
    SignedPressure signed_rgba of v (its branch on v's sign)."""
    if mode == 1:
        return signed_exact(_z(v)) + [alpha]
    return heat_exact(_zadd(_zmul(_z(v), _ZHALF), _ZHALF))[0:3] + [alpha]


def mode_pattern_exact(dims, pat, w, d, hs, mode, alpha):
    """mode_pattern_to_mesh at its exact values: the HeightField is the function's own intermediate (as
    generate_terrain's), so vertex i of an axis sits at −size·0.5 + i·(size/(n − 1)) exactly; a height is the sample v
    (0 when not finite) times height_scale exactly, every height +0 when the scale is not finite (v·scale is then
    never finite); the slopes are over those exact heights and the exact spacing; a colour comes from the exact v."""
    cols, rws = dims
    n = cols * rws
    if n == 0 or n > len(pat) or n > 0xFFFFFFFF:
        return [], []
    sm = [v if math.isfinite(v) else 0.0 for v in pat[:n]]
    xs, dx = _mode_axis(w, cols)
    zs, dz = _mode_axis(d, rws)
    hz = [_zmul(_z(v), _z(hs)) if math.isfinite(hs) else _Z0 for v in sm]
    return _hf_core(cols, rws, xs, zs, hz, [_out(h) for h in hz], dx, dz,
                    lambda ix, iz, y: mode_color_exact(sm[iz * cols + ix], mode, alpha))


def _sgq(x):
    """The sign of a Fraction: −1, 0 or 1."""
    return (x > 0) - (x < 0)


def _sgn_r1(c, k, s):
    """The sign of c + k/√s (Fractions, s > 0), exactly."""
    sc, sk = _sgq(c), _sgq(k)
    if sk == 0 or sc == sk:
        return sc if sc != 0 else sk
    if sc == 0:
        return sk
    return sc * _sgq(c * c * s - k * k)


def _sgn_rad(c, terms):
    """The sign of c + Σ k/√s over up to two terms (k, s) (Fractions, s > 0), exactly: u = c + k1/√s1 by one squaring,
    then u + k2/√s2 by comparing u² with k2²/s2, P + Q·√s1 after clearing s1·s2."""
    terms = [(k, q) for k, q in terms if k != 0]
    if not terms:
        return _sgq(c)
    if len(terms) == 1:
        return _sgn_r1(c, *terms[0])
    (k1, s1), (k2, s2) = terms
    su, sy = _sgn_r1(c, k1, s1), _sgq(k2)
    if su == 0 or su == sy:
        return sy if su == 0 else su
    pp = c * c * s1 * s2 + k1 * k1 * s2 - k2 * k2 * s1
    qq = 2 * c * k1 * s2
    return su * _sgn_r1(pp, qq * s1, s1)


def _portal_coord(c0, terms, chain_zero):
    """c0 + Σ k/√s rounded once to f32: chain_zero is the IEEE 754 zero of Rust's chain when every term is a zero, else
    None (an exact zero then is a cancellation's +0)."""
    if all(k == 0 for k, _ in terms) and c0 == 0:
        return _out(chain_zero) if chain_zero is not None else 0.0
    return _rn32_by_sign(lambda m: _sgn_rad(c0 - m, terms))


def portal_exact(pos, n, w, h, col, length):
    """portal_to_lines at its exact values: normal_to_basis's right = r/max(√R, ε) and up = w/(rlen·max(|u|, ε)), r =
    n × ref and w = r × n exact (|u|² = R·N/rlen², as r ⊥ n), so a corner coordinate is p ± r·hw·ρ ± w·hh·υ with ρ and
    υ among 1/√R, 1/√(RN), 1/(ε√R) and rationals; the tip p + n·len and the arms p + n·(len − hs) ± r·hs·ρ. Each rounded
    once by exact signs (_sgn_rad). A non-finite input: the f64 evaluation in Rust's order, exact there."""
    if not all(math.isfinite(x) for x in list(pos) + list(n) + [w, h, length]):
        return portal_lines(pos, n, w, h, col, length, ident)
    e = _Q(F32_EPS)
    e2 = e * e
    rf = [_Z0, _Z1, _Z0] if abs(_Q(n[1])) < _Q_0_99 else [_Z1, _Z0, _Z0]
    nz = [_z(x) for x in n]
    rz = [_zsub(_zmul(nz[1], rf[2]), _zmul(nz[2], rf[1])), _zsub(_zmul(nz[2], rf[0]), _zmul(nz[0], rf[2])),
          _zsub(_zmul(nz[0], rf[1]), _zmul(nz[1], rf[0]))]
    r = [z[0] for z in rz]
    nq = [_Q(x) for x in n]
    R = sum(x * x for x in r)
    N = sum(x * x for x in nq)
    wv = [r[1] * nq[2] - r[2] * nq[1], r[2] * nq[0] - r[0] * nq[2], r[0] * nq[1] - r[1] * nq[0]]
    # up's zero signs: u_i = right_j·n_k − right_k·n_j, right keeping r's signs; a zero w_i has two zero products
    uz = []
    for i, (j, k) in enumerate(((1, 2), (2, 0), (0, 1))):
        uz.append(_zsub(_zmul((_Q(0), rz[j][1]), nz[k]), _zmul((_Q(0), rz[k][1]), nz[j])) if wv[i] == 0 else None)
    rho = ("r", R) if R >= e2 else ("q", 1 / e)
    if R >= e2:
        ups = ("r", R * N) if N >= e2 else ("rk", R, 1 / e)
    else:
        ups = ("r", R * N) if R * N >= e2 * e2 else ("q", 1 / e2)

    def term(k, f):
        """k times the factor f: (rational part, [radical terms])."""
        if f[0] == "q":
            return k * f[1], []
        if f[0] == "r":
            return _Q(0), [(k, f[1])]
        return _Q(0), [(k * f[2], f[1])]
    hw, hh = _Q(w) / 2, _Q(h) / 2
    hwz, hhz = _zmul(_z(w), _ZHALF), _zmul(_z(h), _ZHALF)
    corners = []
    for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        pt = []
        for i in range(3):
            c1, t1 = term(a * r[i] * hw, rho)
            c2, t2 = term(b * wv[i] * hh, ups)
            p = _Q(pos[i])
            terms = t1 + t2
            if len(terms) == 2 and terms[0][1] == terms[1][1]:
                terms = [(terms[0][0] + terms[1][0], terms[0][1])]
            # Rust's chain (p ∓ right·hw) ∓ up·hh on zeros
            ch = None
            if (r[i] == 0 or hw == 0) and (wv[i] == 0 or hh == 0) and pos[i] == 0:
                t1z = _zmul((_Q(0), rz[i][1]), hwz)
                t2z = _zmul(uz[i] if uz[i] is not None else (_Q(0), 0), hhz)
                z = (_zadd if a > 0 else _zsub)(_z(pos[i]), t1z)
                ch = (_zadd if b > 0 else _zsub)(z, t2z)
            pt.append(_portal_coord(p + c1 + c2, terms, ch))
        corners.append(pt)
    lz = _z(length)
    hsz = _zmul(lz, _z(F32_0_2))
    tipz = [_zadd(_z(pos[i]), _zmul(nz[i], lz)) for i in range(3)]
    tip = [_out(z) for z in tipz]
    arms = []
    for sg in (1, -1):
        pt = []
        for i in range(3):
            backz = _zsub(tipz[i], _zmul(nz[i], hsz))
            c1, t1 = term(sg * r[i] * hsz[0], rho)
            ch = None
            if backz[0] == 0 and (r[i] == 0 or hsz[0] == 0):
                ch = (_zadd if sg > 0 else _zsub)(backz, _zmul((_Q(0), rz[i][1]), hsz))
            pt.append(_portal_coord(backz[0] + c1, t1, ch))
        arms.append(pt)
    pos32 = [r32(x) for x in pos]
    segs = [(corners[0], corners[1]), (corners[1], corners[2]), (corners[2], corners[3]), (corners[3], corners[0]),
            (pos32, tip), (tip, arms[0]), (tip, arms[1])]
    return [v for a, b in segs for v in [*a, *col, *b, *col]]


def acoustic_render_reference(fn, ins, outs):
    """The correct outputs of one `acoustic_render` row (ADR 0003), as a fresh token list."""
    rd = Rd(ins)
    if fn == "ray_paths_to_lines":
        src = rd.gs()
        paths = []
        for _ in range(rd.i()):
            paths.append([(rd.gs(), rd.gs()) for _ in range(rd.i())])
        return seq_tokens(ray_exact(src, paths, rd.gs(), rd.gs()))
    if fn == "pressure_map_slice":
        dims = [rd.i(), rd.i(), rd.i()]
        vs, idx = pressure_slice_exact(dims, rd.gs(), rd.gs(), rd.g(), rd.i(), rd.i(), rd.g())
        return seq_tokens(flat(vs), idx)
    if fn == "portal_to_lines":
        return seq_tokens(portal_exact(rd.gs(), rd.gs(), rd.g(), rd.g(), rd.gs(), rd.g()))
    if fn == "mode_pattern_to_mesh":
        dims = [rd.i(), rd.i()]
        vs, idx = mode_pattern_exact(dims, rd.nums(), rd.g(), rd.g(), rd.g(), rd.i(), rd.g())
        return seq_tokens(flat(vs), idx)
    if fn == "coupled_decay_to_lines":
        dc_in = [rd.nums_one() for _ in range(4)]
        prm = (rd.gs(), rd.g(), rd.g(), rd.g(), rd.g(), rd.i(), rd.gs(), rd.gs())
        return seq_tokens(decay_exact(dc_in, prm))
    if fn == "directivity_balloon_to_mesh":
        az, el = rd.nums(), rd.nums()
        bands = [rd.nums() for _ in range(8)]
        vs, idx = balloon_exact(az, el, bands, rd.gs(), rd.gs(), rd.g(), rd.g(), rd.i(), rd.i())
        return seq_tokens(flat(vs), idx)
    raise KeyError(fn)


def _ac_ray_row(src, paths, ca, cb, what):
    toks = ["v:3"] + [_gt(x) for x in src] + [f"i:{len(paths)}"]
    for path in paths:
        toks.append(f"i:{len(path)}")
        for pt, en in path:
            toks += ["v:3"] + [_gt(x) for x in pt] + [f"v:{len(en)}"] + [_gt(x) for x in en]
    toks += ["v:4"] + [_gt(x) for x in ca] + ["v:4"] + [_gt(x) for x in cb]
    return ("ray_paths_to_lines", " ".join(toks), "v:0", f"{EMITTED}probe P30: {what}")


def _ac_slice_row(dims, vals, org, sp, y, mode, alpha, what):
    toks = [f"i:{d}" for d in dims] + [f"v:{len(vals)}"] + [_gt(v) for v in vals] + ["v:3"] + [_gt(x) for x in org]
    toks += [_gt(sp), f"i:{y}", f"i:{mode}", _gt(alpha)]
    return ("pressure_map_slice", " ".join(toks), "v:0 v:0", f"{EMITTED}probe P30: {what}")


def _ac_portal_row(pos, n, w, h, length, what):
    toks = ["v:3"] + [_gt(x) for x in pos] + ["v:3"] + [_gt(x) for x in n] + [_gt(w), _gt(h), "v:4"]
    toks += [_gt(x) for x in (1.0, 0.5, 0.25, 1.0)] + [_gt(length)]
    return ("portal_to_lines", " ".join(toks), "v:0", f"{EMITTED}probe P30: {what}")


def _ac_mode_row(dims, pat, w, d, hs, mode, alpha, what):
    """A mode_pattern_to_mesh row: a sample that is an f32 is written `g:`, any other (goonj's f64) `f:`."""
    toks = [f"i:{x}" for x in dims] + [f"v:{len(pat)}"]
    toks += [_gt(v) if math.isnan(v) or r32(v) == v else _f64t(v) for v in pat]
    toks += [_gt(w), _gt(d), _gt(hs), f"i:{mode}", _gt(alpha)]
    return ("mode_pattern_to_mesh", " ".join(toks), "v:0 v:0", f"{EMITTED}probe P30: {what}")


def acoustic_mode_extra():
    """Emitted mode_pattern_to_mesh rows (ADR 0003): y = v·height_scale near an f32 midpoint (probe P27's heights), the
    heat map of v·0.5 + 0.5 where f64 drops v's low bits, signed colours of zeros and of a negative v that rounds to
    −0, a one-sample axis whose −size·0.5 ties, probe P21's normal near-ties under height scales 1 and −1, non-finite
    and zero height scales and samples, an infinite width beside a negative scale, and samples past f32's range."""
    big, tiny = 2.0 ** 1000, 2.0 ** -1000
    (h0, y0), (h1, y1) = P27_HEIGHTS
    rows = [
        _ac_mode_row([2, 1], [h0, 0.25], 1.0, 1.0, y0, 0, 1.0, "v·3 within f64's reach of an f32 midpoint"),
        _ac_mode_row([2, 1], [h1, -0.25], 1.0, 1.0, y1, 2, 1.0, "v·5 within f64's reach of an f32 midpoint"),
        _ac_mode_row([4, 2], [2.0 ** -60, -(2.0 ** -60), 1 - 2.0 ** -53, -1 + 2.0 ** -53, -1.0, -0.5, 0.0, 0.5], 4.0,
                     2.0, 0.5, 0, 0.75, "t = v/2 + ½ just off ½ (f64's v + 1 drops 2^-60), just under 1 and above 0; "
                     "every band's edge"),
        _ac_mode_row([3, 2], [1.0, 1.5, -1.0, -1.5, 3.0, -3e38], 2.0, 2.0, 1.0, 2, 1.0, "Energy: samples at and past ±1 "
                     "(the heat map clamps)"),
        _ac_mode_row([4, 2], [-(2.0 ** -200), -0.0, 2.0 ** -200, -(2.0 ** -150), -(2.0 ** -149), -1.5, 1.5, 0.0], 3.0,
                     1.0, 1.0, 1, 0.5, "signed: a negative v that rounds to −0 is blue (0, 0, +0); −0 red; clamps"),
        _ac_mode_row([1, 1], [0.5], 2.0 ** -149, -(2.0 ** -149), 2.0, 0, 1.0,
                     "one sample: −size·0.5 = ∓2^-150 ties to ∓0 (Rust's −0 + 0·0 is +0)"),
        _ac_mode_row([1, 2], [0.5, -0.5], 0.0, -0.0, 2.0, 0, 1.0, "one column of size +0 (−0·0.5 + 0·0 is +0), a "
                     "depth −0"),
    ]
    for comp, a, b in P21_NORMAL_TIES[0:3:2]:
        for sc in (1.0, -1.0):
            rows.append(_ac_mode_row([2, 1], [from_bits(a), from_bits(b)], 1.0, 1.0, sc, 0, 1.0,
                                     f"probe P21's {comp} normal near-tie, height scale {sc:g}"))
    rows += [
        _ac_mode_row([3, 2], [0.5, math.nan, math.inf, -math.inf, -0.0, 0.0], 2.0, 2.0, -2.0, 1, 1.0,
                     "non-finite samples are 0: y = 0·(−2) = −0; zero differences' signs over a negative scale"),
        _ac_mode_row([3, 2], [0.5, -0.25, 1.0, 0.0, -1.0, 0.75], 2.0, 2.0, math.inf, 0, 1.0,
                     "an infinite height scale: every v·scale non-finite, every height +0"),
        _ac_mode_row([3, 2], [0.5, -0.25, 1.0, 0.0, -1.0, 0.75], 2.0, 2.0, math.nan, 2, 1.0, "a NaN height scale"),
        _ac_mode_row([3, 2], [0.5, -0.25, 1.0, 0.0, -0.0, 0.75], 2.0, 2.0, -0.0, 0, 1.0,
                     "height scale −0: heights ±0, zero slopes signed by IEEE 754 on the exact products"),
        _ac_mode_row([3, 2], [0.5, -0.25, 1.0, 0.0, -1.0, 0.75], math.inf, 2.0, -2.0, 0, 1.0,
                     "an infinite width beside a negative scale: x NaN, x slopes zeros of (h·g)'s difference over +∞"),
        _ac_mode_row([3, 2], [0.5, 1.0, 0.25, -0.5, -1.0, 0.75], math.inf, 2.0, 0.0, 0, 1.0,
                     "an infinite width beside a scale of +0: h·0 − h'·0 is +0 (or −0 − +0), not (h − h')·0"),
        _ac_mode_row([3, 2], [0.5, -0.25, 1.0, 0.0, -1.0, 0.75], -2.0, math.nan, 0.5, 1, 1.0,
                     "a negative width and a NaN depth"),
        _ac_mode_row([3, 2], [1e300, 0.0, -1e300, 2.0 ** -1074, 1e-300, -(2.0 ** 1023)], 1.0, 2.0, 1.0, 0, 1.0,
                     "f64 samples past f32's range: y ±∞, slopes past f64's square"),
        _ac_mode_row([2, 2], [1e300, 0.0, 1e300, 0.0], 1.0, -2.0, 1.0, 0, 1.0,
                     "slopes past f64's square beside z slopes of −0 (equal samples over a negative depth)"),
        _ac_mode_row([3, 3], [big, big * 1.5, big, big * 0.5, big, big * 2, big, big, big], 2.0, 2.0, 0.75, 0, 1.0,
                     "samples near 2^1000: moderate slopes over heights whose squares pass f64's range"),
        _ac_mode_row([3, 3], [tiny, tiny * 1.5, tiny, tiny * 0.5, tiny, tiny * 2, tiny, tiny, tiny], 2.0 ** -120,
                     2.0 ** -120, 2.0 ** -20, 0, 1.0, "samples near 2^-1000 over spacings near 2^-120"),
    ]
    sub = 3 * 2.0 ** -1074
    for (comp, a, b), sc in ((P21_NORMAL_TIES[0], 1.0), (P21_NORMAL_TIES[2], 0.75)):
        c = sub - (from_bits(a) - from_bits(b)) / sc
        rows.append(_ac_mode_row([2, 2], [sub, 5 * 2.0 ** -1074, c, 0.25], 1.0, 1.0, sc, 0, 1.0,
                                 f"vertex 0's z slope at probe P21's {comp} near-tie, its x slope from subnormal "
                                 f"samples (−2^-1073·{sc:g}): the exact path carries both"))
    return rows


def _ac_balloon_row(az, el, bands, center, front, base, scale, lat, lon, what):
    """A directivity_balloon_to_mesh row: a table value that is an f32 is written `g:`, any other (goonj's f64) `f:`."""
    def num(v):
        return _gt(v) if math.isnan(v) or r32(v) == v else _f64t(v)
    toks = [f"v:{len(az)}"] + [num(v) for v in az] + [f"v:{len(el)}"] + [num(v) for v in el]
    for b in bands:
        toks += [f"v:{len(b)}"] + [num(v) for v in b]
    toks += ["v:3"] + [_gt(x) for x in center] + ["v:3"] + [_gt(x) for x in front]
    toks += [_gt(base), _gt(scale), f"i:{lat}", f"i:{lon}"]
    return ("directivity_balloon_to_mesh", " ".join(toks), "v:0 v:0", f"{EMITTED}probe P30: {what}")


def _bl_split(x):
    """Three f64 summing to the Fraction x within 2^-150 of it, relatively."""
    out = []
    for _ in range(3):
        f = float(x)
        out.append(f)
        x -= _Q(f)
    return out


def acoustic_balloon_extra():
    """Emitted directivity_balloon_to_mesh rows (ADR 0003): rational direction products (sin 60° cos 30° and
    sin 60° sin 60° = ¾, the pentagon's sin 18° cos 36° = ¼) putting a position exactly on an f32 midpoint; positions
    2^-70 either side of a midpoint for an irrational d (r composed of f64 gains); lookups 2^-54 or so either side of an
    azimuth midpoint, and the exact tie m = 0 at d·front = 1; heat-map channels past f64's sum of the gains; zero signs;
    non-finite sizes, centres and fronts; the front's ε guard either side; elevation ties; gains past f64's sum."""
    z8 = [[0.0]] * 8
    one8 = [[1.0]] * 8
    rows = [
        _ac_balloon_row([0.0], [0.0], one8, (1.0, 0.0, 1.0), (0.0, 0.0, 1.0), 2.0 ** -22, 0.0, 3, 12,
                        "sin 60° cos 30° = ¾ (x) and sin 60° sin 60° = ¾ (z) at vertex (1, 1) and (1, 2): 1 + ¾·2^-22, "
                        "an f32 midpoint, to even"),
        _ac_balloon_row([0.0], [0.0], one8, (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), 3 * 2.0 ** -22, 0.0, 10, 10,
                        "the pentagon's sin 18° cos 36° = ¼ at vertex (1, 1): 1 + ¼·3·2^-22, an f32 midpoint"),
        _ac_balloon_row([0.0], [0.0], one8, (1 + 2.0 ** -23, 0.0, 1 + 2.0 ** -23), (0.0, 0.0, 1.0), 2.0 ** -22, 0.0, 3,
                        12, "the ¾ products' twins: 1 + 2^-23 + ¾·2^-22, a midpoint whose even neighbour lies below"),
        _ac_balloon_row([0.0], [0.0], one8, (1 + 2.0 ** -23, 0.0, 0.0), (0.0, 0.0, 1.0), 3 * 2.0 ** -22, 0.0, 10, 10,
                        "the pentagon's twin: 1 + 2^-23 + ¼·3·2^-22, its even neighbour below"),
    ]
    th = _bl_d(_Q(3, 16), _Q(3, 16), 2, 60)[0]          # front +Z, vertex (3, 3) of 8 × 16: d·f = sin² 67.5°
    tl = math.acos(float(th))
    for nudge in (0, 1):
        b = tl + 0.25
        a = 2 * tl - b
        if nudge:
            b = math.nextafter(b, math.inf)
        rows.append(_ac_balloon_row([a, b], [0.0], [[0.25, 0.75]] * 8, (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), 1.0, 1.0,
                                    8, 16, f"acos(sin² 67.5°) within f64's reach of the azimuth midpoint (nudge "
                                    f"{nudge}): the exact comparison"))
    x = _Q(1, 2 ** 20)                                  # front (0, ±1, 2^-20): at the poles θ = atan 2^-20 or π − it
    at = sum((_Q((-1) ** k, 2 * k + 1) * x ** (2 * k + 1) for k in range(12)), _Q(0))
    for fy, th in ((1.0, at), (-1.0, _Q(_dec_pi_at(80)) - at)):
        for sg in (1, -1):
            a = float(th - _Q(1, 4))
            b = float(2 * (th + sg * _Q(1, 2 ** 36)) - _Q(a))
            side = "below" if sg > 0 else "above"
            rows.append(_ac_balloon_row([a, b], [0.0], [[0.25, 0.75]] * 8, (0.0, 0.0, 0.0), (0.0, fy, 2.0 ** -20), 1.0,
                                        1.0, 2, 3, f"front (0, {fy:g}, 2^-20): the pole's θ 2^-36 {side} the azimuth "
                                        f"midpoint, where f64's acos near ±1 errs by about 2^-32"))
    for lt in (64, 50, 40):                             # front +Y: ring 1's θ is π/lat, f64's c the fast cos of it
        th = _Q(_dec_pi_at(80)) / lt
        for sg in (1, -1):
            a = float(th - _Q(1, 4))
            b = float(2 * (th + sg * _Q(1, 2 ** 52)) - _Q(a))
            side = "below" if sg > 0 else "above"
            rows.append(_ac_balloon_row([a, b], [0.0], [[0.25, 0.75]] * 8, (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), 1.0, 1.0,
                                        lt, 3, f"front +Y, lat {lt}: ring 1's θ = π/{lt} 2^-52 {side} the azimuth "
                                        f"midpoint, about f64's error in acos of the fast cos"))
    rows.append(_ac_balloon_row([-0.25, 0.25, 1.0], [0.0], [[0.25, 0.75, 0.5]] * 8, (0.0, 0.0, 0.0), (0.0, 3.0, 0.0),
                                1.0, 1.0, 4, 6, "front (0, 3, 0): at the pole d·front = 1 exactly, so θ = 0 ties −¼ "
                                "and ¼ (the first wins)"))
    d0 = _bl_d(_Q(2, 14), _Q(1, 9), 0, 100)[0]          # vertex (2, 1) of 7 × 9: sin(2π/7)·cos(2π/9), irrational
    for sg in (1, -1):
        r = (_Q(1, 2 ** 24) + sg * _Q(1, 2 ** 70)) / d0
        g = _bl_split(r)
        rows.append(_ac_balloon_row([0.0], [0.0], [[g[0]], [g[1]], [g[2]]] + [[0.0]] * 5, (1.0, 0.0, 0.0),
                                    (0.0, 0.0, 1.0), 0.0, 8.0, 7, 9, f"x at vertex (2, 1) is 1 + 2^-24 "
                                    f"{'+' if sg > 0 else '−'} 2^-70: r is three f64 gains, f64's sum drops the last"))
    rows += [
        _ac_balloon_row([0.0], [0.0], [[1 + 2.0 ** -24], [2.0 ** -69]] + [[0.0]] * 6, (0.0, 0.0, 0.0), (0.0, 0.0, 1.0),
                        1.0, 0.0, 2, 3, "S = 1 + 2^-24 + 2^-69: green S/2 just past the midpoint 0.5 + 2^-25 (f64's "
                        "sum ties it)"),
        _ac_balloon_row([0.0], [0.0], [[4.0], [-(2.0 ** -60)]] + [[0.0]] * 6, (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), 1.0,
                        0.0, 2, 3, "S = 4 − 2^-60: blue (4 − S)/2 = 2^-61, where f64's S is 4, a band edge"),
        _ac_balloon_row([0.0], [0.0], [[2.0], [4.0], [-6.0]] + [[0.0]] * 5, (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), 1.0, 0.0,
                        2, 3, "S = 0 by cancellation: +0 (t = +0)"),
        _ac_balloon_row([0.0], [0.0], [[-0.0]] * 8, (-0.0, -0.0, -0.0), (0.0, 0.0, 1.0), -0.0, 0.0, 2, 4,
                        "every gain −0 (green −0), base −0 and scale 0 (r = −0), a −0 centre: IEEE 754's zeros"),
        _ac_balloon_row([0.0], [0.0], one8, (1.0, 2.0, 3.0), (0.0, 0.0, 1.0), math.inf, 1.0, 2, 4,
                        "base +∞: every position ±∞, NaN where d is an exact zero"),
        _ac_balloon_row([0.0], [0.0], [[1.0], [-1.0]] + [[0.0]] * 6, (1.0, 2.0, 3.0), (0.0, 0.0, 1.0), 1.0, math.inf,
                        2, 4, "scale +∞ beside a gain of exactly 0: 0·∞, every position NaN"),
        _ac_balloon_row([0.0], [0.0], one8, (1.0, 2.0, 3.0), (0.0, 0.0, 1.0), 1.0, math.nan, 2, 3, "scale NaN"),
        _ac_balloon_row([0.0], [0.0], one8, (math.inf, math.nan, -math.inf), (0.0, 0.0, 1.0), 1.0, 1.0, 2, 3,
                        "a non-finite centre beside a finite radius"),
        _ac_balloon_row([math.nan, 0.5, 1.0], [0.0], [[0.25, 0.5, 0.75]] * 8, (0.0, 0.0, 0.0), (math.inf, 0.0, 0.0),
                        1.0, 1.0, 2, 4, "front (∞, 0, 0): every d·front NaN, the first finite azimuth"),
        _ac_balloon_row([0.0, 1.0, 2.0], [0.0], [[0.25, 0.5, 0.75]] * 8, (0.0, 0.0, 0.0), (2.0 ** -23, 0.0, 0.0), 1.0,
                        1.0, 3, 4, "|front| = f32::EPSILON exactly: not past it, so +Z"),
        _ac_balloon_row([0.0, 1.0, 2.0], [0.0], [[0.25, 0.5, 0.75]] * 8, (0.0, 0.0, 0.0),
                        (from_bits(0x34000001), 0.0, 0.0), 1.0, 1.0, 3, 4, "|front| an ulp past f32::EPSILON: +X"),
        _ac_balloon_row([0.0, 1.0], [math.nan, -0.5, 0.5, 0.75], [[0.25, 0.5, 0.75, 1.0, 0.1, 0.2, 0.3, 0.4]] * 8,
                        (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), 1.0, 1.0, 2, 3,
                        "elevations NaN, −½, ½: the nearest to 0 is −½ (the first of a tie)"),
        _ac_balloon_row([0.0, 1.0, 0.0, -1.0], [0.0], [[0.25, 0.5, 0.75, 1.0]] * 8, (0.0, 0.0, 0.0), (0.0, 1.0, 0.0),
                        1.0, 1.0, 2, 4, "azimuths repeated (0 twice) and negative: at the pole θ = 0, the first 0"),
        _ac_balloon_row([0.0], [0.0], [[1e308], [-1e308], [1e308], [-1e308], [1.0]] + [[0.0]] * 3, (1.0, 2.0, 3.0),
                        (0.0, 0.0, 1.0), 1.0, 1.0, 2, 3, "Σ|gain| past f64's largest, S = 1: the f64 path's bound is "
                        "NaN where d is an exact zero (the poles)"),
        _ac_balloon_row([0.0], [0.0], [[1e308], [1e308], [-1e308], [-1e308], [3.0]] + [[0.0]] * 3, (0.0, 0.0, 0.0),
                        (0.0, 0.0, 1.0), 1.0, 1.0, 2, 3, "S = 3 from gains whose partial sums pass f64's largest: "
                        "blue (4 − S)/2 = ½ by big numbers"),
        _ac_balloon_row([0.0], [0.0], [[1.7e308], [1.7e308], [-1e308]] + [[0.0]] * 5, (1.0, 1.0, 1.0),
                        (0.0, 0.0, 1.0), 0.0, 2.0 ** -100, 3, 4,
                        "gains past f64's sum: S exact, positions by big numbers, the heat map clamped to 1"),
        _ac_balloon_row([0.0], [0.0], z8, (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), 1.0, 1.0, 2, 3,
                        "every gain 0: t = +0, the heat map's blue"),
    ]
    return rows


def _ac_decay_row(dc, org, tr, dbr, xs, ys, steps, ce, cl, what):
    """A coupled_decay_to_lines row: a goonj value that is an f32 is written `g:`, any other (f64) `f:`."""
    def num(v):
        return _gt(v) if math.isnan(v) or r32(v) == v else _f64t(v)
    toks = [num(v) for v in dc] + ["v:3"] + [_gt(x) for x in org] + [_gt(tr), _gt(dbr), _gt(xs), _gt(ys), f"i:{steps}"]
    toks += ["v:4"] + [_gt(x) for x in ce] + ["v:4"] + [_gt(x) for x in cl]
    return ("coupled_decay_to_lines", " ".join(toks), "v:0", f"{EMITTED}probe P30: {what}")


def _dc_tune(f, lo, hi, target):
    """The f64 in [lo, hi] at which the increasing (or decreasing) f(x) crosses target, by bisection on f64 bits: the
    pair of neighbours either side of it."""
    def key(x):
        return struct.unpack("<q", struct.pack("<d", x))[0]
    def unkey(k):
        return struct.unpack("<d", struct.pack("<q", k))[0]
    a, b = key(lo), key(hi)
    up = f(lo) < f(hi)
    while b - a > 1:
        m = (a + b) // 2
        if (f(unkey(m)) < target) == up:
            a = m
        else:
            b = m
    return unkey(a), unkey(b)


def acoustic_decay_extra():
    """Emitted coupled_decay_to_lines rows (ADR 0003): x and a rational y on f32 midpoints where f64's inexact steps
    round the wrong way, dn exactly 1; a transcendental y and colour tuned (through goonj's f64 RT60 and amplitude) to
    within f64's reach of a midpoint; rational colours (f = aₑ on a midpoint, factors 10^k apart); the floor (a NaN
    amplitude, T infinite or NaN, a fast decay); RT60 +∞, NaN, negative and both 0; dB ranges NaN and above −1;
    non-finite scales and colours; −0 channels."""
    g, r = (0.0, 1.0, 0.0, 1.0), (1.0, 0.0, 0.0, 1.0)
    o = (0.0, 0.0, 0.0)
    rows = [
        _ac_decay_row([1.0, 2.0, 0.5, 0.5], (1.0, 0.0, 0.0), 2.0 ** -24, -60.0, 3.0, 1.0, 4, g, r,
                      "x = 1 + 3·(2^-24/3) = 1 + 2^-24, a midpoint (to even, down)"),
        _ac_decay_row([2.0, 2.0, 1.0, 0.5], (0.0, 1.0, 0.0), 3.0, -60.0, 1.0, -(2.0 ** -23), 4, g, r,
                      "one term: dn = ½ at t = 1, y = 1 + 2^-24 a midpoint (to even, down)"),
        _ac_decay_row([3.0, 3.0, 0.25, 0.5], (0.0, 1.0, 0.0), 3.0, -60.0, 1.0, -9 * 2.0 ** -24, 4, g, r,
                      "equal RT60s: dn = ⅓ at t = 1, y = 1 + 3·2^-24 (to even, up)"),
        _ac_decay_row([1.0, 1.0, 1.0, 0.5], (0.0, 0.0, 0.0), 3.0, -60.0, 1.0, 1.0, 4, g, r,
                      "dn exactly 1 at t = 3 (x = −6): the clamp's edge"),
        _ac_decay_row([1e-30, 2.0, 1.0, 0.5], (0.0, 0.0, 0.0), 3.0, -60.0, 1.0, 1.0, 4, g, r,
                      "one term past the floor: E = 10^(−6·10^30·t), y at log10 1e-10f32"),
        _ac_decay_row([2.0, 2.0, 2.0 ** -25, 0.5], o, 3.0, -60.0, 1.0, 1.0, 3, (0.0, 0.0, 0.0, 1.0), (1.0, 1.0, 1.0, 1.0),
                      "equal factors, f = aₑ = 2^-25: the late channel 1 − 2^-25, a midpoint (to even)"),
        _ac_decay_row([1.0, 2.0, 0.5, 0.5], o, 3.0, -60.0, 1.0, 1.0, 4, (0.0, 0.25, 1.0, 1.0), (1.0, 0.75, -2.0, 1.0),
                      "RT60s 1 and 2: the factors 10^(3t) apart, t an integer: f = aₑ/(aₑ + aₗ·10^(3t))"),
        _ac_decay_row([math.inf, 2.0, 0.5, 0.5], o, 3.0, -60.0, 1.0, 1.0, 4, g, r, "RT60 early +∞: a factor of 1"),
        _ac_decay_row([math.nan, -1.0, 0.5, 0.5], o, 3.0, -60.0, 1.0, 1.0, 4, g, r,
                      "RT60s NaN and −1: both e^(−t·2^23), equal, so f = aₑ"),
        _ac_decay_row([0.5, 2.0, math.nan, 0.5], o, 3.0, -60.0, 1.0, 1.0, 4, g, r, "a NaN amplitude: the floor"),
        _ac_decay_row([0.5, 2.0, 0.5, 0.5], (1.0, 2.0, 3.0), math.inf, -60.0, 1.0, 1.0, 3, g, r,
                      "T = +∞: t NaN then ∞, the floor"),
        _ac_decay_row([0.5, 2.0, 0.5, 0.5], (1.0, 2.0, 3.0), math.nan, -60.0, 1.0, 1.0, 3, g, r, "T NaN"),
        _ac_decay_row([0.5, 2.0, 0.5, 0.5], o, 3.0, math.nan, 1.0, 1.0, 4, g, r, "dB range NaN: min(NaN, −1) = −1"),
        _ac_decay_row([0.5, 2.0, 0.5, 0.5], o, 3.0, -0.25, 1.0, 1.0, 4, g, r, "dB range above −1"),
        _ac_decay_row([0.5, 2.0, 0.5, 0.5], (math.inf, 1.0, math.nan), 3.0, -60.0, math.nan, math.inf, 3, g, r,
                      "non-finite origin and scales"),
        _ac_decay_row([0.5, 2.0, 0.5, 0.5], o, 3.0, -60.0, 1.0, 0.0, 3, (math.inf, -0.0, 0.5, math.nan),
                      (1.0, -0.0, 0.5, 1.0), "y_scale 0; channels ∞, −0 = −0 (+0) and equal"),
        _ac_decay_row([4.0, 2.0, 1.0, 0.5], (-0.0, -0.0, -0.0), 3.0, -60.0, -0.0, 1.0, 3, (-0.0, -0.0, 0.0, 1.0),
                      (-3.0, 0.0, -0.0, 1.0), "zeros (RT60 early 4, above the floor): f = 1 (t = 0 for the lerp): "
                      "−0 + (−3 − −0)·(+0) = −0"),
        # 2.0.1 audit M5: an RT60 below 6·ln 10/DBL_MAX (about 7.7e-308), whose 6·ln 10/RT60 overflows f64
        _ac_decay_row([5e-310, 2.0, 0.5, 0.5], o, 3.0, -60.0, 1.0, 1.0, 4, g, r,
                      "RT60 early 5e-310: its factor 1 at t = 0, 10^(−3.6e310·t) after, the late term alone"),
        _ac_decay_row([5e-310, 1e-309, 0.5, 0.5], o, 3.0, -60.0, 1.0, 1.0, 4, g, r,
                      "both RT60s subnormal: E = 1 at t = 0, the floor after"),
        _ac_decay_row([5e-324, 2.0, 1.0, 0.5], (1.0, 2.0, 0.0), 3.0, -60.0, 1.0, 1.0, 3, g, r,
                      "RT60 early the least subnormal, one term (aₑ = 1): 1 at t = 0, the floor after"),
        _ac_decay_row([1e-300, 1e9, 0.5, 0.5], o, 1e10, -60.0, 1e-9, 1.0, 4, g, r,
                      "RT60 early 1e-300 over T = 1e10: t·6·ln 10/RT60 past f64 at every t > 0"),
    ]
    # A transcendental y tuned through goonj's f64 RT60 to within f64's reach of a midpoint (step 1 of 4, T = 3).
    base = ([0.5, None, 0.7, 0.5], (0.0, 1.0, 0.0), 3.0, -60.0, 1.0, -0.125, 4, g, r)
    def yval(rt):
        t, ae = _Q(1), _Q(r32(0.7))
        with decimal.localcontext() as ctx:
            ctx.prec = 60
            ln10 = decimal.Decimal(10).ln()
            fe = (_dc_dec(-6 * t / _Q(0.5)) * ln10).exp()
            fl = (_dc_dec(-6 * t / _Q(rt)) * ln10).exp()
            e = _dc_dec(ae) * fe + _dc_dec(1 - ae) * fl
            return 1 - (10 * e.log10() / -60) * decimal.Decimal(-0.125)
    lo32 = r32(float(yval(2.0)))
    mid = lo32 + (ulp_step(lo32, 1) - lo32) / 2
    a, b = _dc_tune(yval, 1.5, 2.5, mid)
    for rt in (a, b):
        rows.append(_ac_decay_row([0.5, rt, r32(0.7), 0.5], *base[1:], what=f"RT60 late tuned so step 1's y lies "
                                  f"within f64's reach of the midpoint {mid!r}"))
    # A transcendental colour tuned through the amplitude: the red channel aₗFₗ/E of green → red near a midpoint.
    def cval(ae):
        t = _Q(1)
        with decimal.localcontext() as ctx:
            ctx.prec = 60
            ln10 = decimal.Decimal(10).ln()
            fe = (_dc_dec(-6 * t / _Q(0.5)) * ln10).exp()
            fl = (_dc_dec(-6 * t / _Q(2.0)) * ln10).exp()
            ee, el = _dc_dec(_Q(ae)) * fe, _dc_dec(1 - _Q(ae)) * fl
            return el / (ee + el)
    c0 = r32(float(cval(0.7)))
    cm = c0 + (ulp_step(c0, 1) - c0) / 2
    a, b = _dc_tune(cval, 0.6, 0.8, cm)
    for ae in (a, b):
        rows.append(_ac_decay_row([0.5, 2.0, ae, 0.5], o, 3.0, -60.0, 1.0, 1.0, 4, g, r,
                                  f"amplitude tuned so step 1's red channel lies within f64's reach of {cm!r}"))
    rows += acoustic_decay_pins()
    return rows


def acoustic_decay_pins():
    """Emitted coupled_decay_to_lines rows that pin the port's paths (ADR 0003; port-parity §6.18's mutation sweep).
    The tuned inputs are f64 neighbours either side of where the exact value crosses its target (bisection at 60
    digits), chosen where f64 lands on the wrong side; their outputs are decay_exact's like any row's."""
    g, r = (0.0, 1.0, 0.0, 1.0), (1.0, 0.0, 0.0, 1.0)
    o = (0.0, 0.0, 0.0)
    h = float.fromhex
    t1 = r32(1 + 2.0 ** -23)
    a1, a3 = 6 + 2.0 ** -20, 6 + 3 * 2.0 ** -20       # (a + 10b)/11 = 1 + 2^-24 and 1 + 3·2^-24 for these b
    b1, b3 = 0.5 - 2.0 ** -25, 0.5 - 3 * 2.0 ** -25
    rows = [
        _ac_decay_row([1.0, 2.0, 1.0, 0.5], o, t1, -60.0, 79.0, -79.0, 80, g, r,
                      "one term (aₑ = 1): x = y = 3T = 3 + 3·2^-23 at step 3 of 79, a midpoint (to even, up) that "
                      "f64's T/79 rounds down"),
        _ac_decay_row([2.0, 1.0, 0.0, 0.5], o, t1, -60.0, 79.0, -79.0, 80, g, r,
                      "one term (aₑ = 0): y = 3T = 3 + 3·2^-23 at step 3 of 79, as above"),
        _ac_decay_row([1.0, 2.0, 1.0, 0.5], (0.0, -0.0, 0.0), 3.0, -60.0, 1.0, 0.0, 8, g, r,
                      "one term, o.y −0 and y_scale +0: y = −0 − dn·(+0) = −0 exactly (steps 1–3) and at the floor "
                      "(4–7)"),
        _ac_decay_row([0.5, 2.0, 0.5, 0.5], (0.0, -0.0, 0.0), 3.0, -60.0, 1.0, 0.0, 8, g, r,
                      "two terms, o.y −0 and y_scale +0: dn > 0, y = −0 − (+0) = −0 (+0 at t = 0, where dn = −0)"),
        _ac_decay_row([1.0, 2.0, 1.0, 0.5], o, 3.0, -60.0, 1.0, 1.0, 3, (1.0, 0.0, 0.0, 1.0), (math.inf, 0.0, 0.0, 1.0),
                      "aₑ = 1 (t = 1 − f = 0) beside a late channel +∞: 1 + (∞ − 1)·0 = NaN"),
        _ac_decay_row([0.5, 2.0, 1.0, 0.5], (math.inf, -math.inf, 0.0), 3.0, -60.0, 1.0, 1.0, 4, g, r,
                      "o.x +∞ beside a finite x_scale; o.y −∞ exactly (t = 0) and at the floor (aₑ = 1, RT60 ½)"),
        _ac_decay_row([0.5, 2.0, 0.5, 0.5], (-math.inf, 0.0, 0.0), 3.0, -60.0, 1.0, 1.0, 3, g, r,
                      "o.x −∞ beside a finite x_scale: x = −∞"),
        _ac_decay_row([0.5, 2.0, 0.5, 0.5], (1.0, 0.0, 0.0), 3.0, -60.0, math.inf, 1.0, 3, g, r,
                      "x_scale +∞ beside a finite origin: x = 1 + 0·∞ = NaN at t = 0, then +∞"),
        _ac_decay_row([0.75, 1.0, 0.5, 0.5], o, 3.0, -60.0, 1.0, 1.0, 7, (a1, a3, 0.0, 1.0), (b1, b3, 1.0, 1.0),
                      "RT60s ¾ and 1 over 6 steps: the factors 10^i apart (f64's k at step 1 is 1 − 2^-52); at step 1 "
                      "(a + 10b)/11 is the midpoint 1 + 2^-24 (to even, down) and 1 + 3·2^-24 (up)"),
        _ac_decay_row([math.inf, 6.0, 0.5, 0.5], o, 3.0, -60.0, 1.0, 1.0, 4, (b1, b3, 0.0, 1.0), (a1, a3, 1.0, 1.0),
                      "RT60 early +∞ (a factor 1), late 6: k = −i; at step 1 (10a + b)/11 on the same two midpoints"),
        _ac_decay_row([50.0, 100.0, 0.5, 0.5], o, 3.0, math.nan, 1.0, 1.0, 4, g, r,
                      "dB range NaN beside a slow decay: min(NaN, −1) = −1, so dn = −10·log10 E stays below 1"),
        _ac_decay_row([2.0, 2.0, 2.0 ** -25 + 2.0 ** -77, 0.5], o, 3.0, -60.0, 1.0, 1.0, 3, (0.0, 1.0, 0.0, 1.0),
                      (1.0, 0.0, 0.0, 1.0), "equal factors, f = aₑ = 2^-25 + 2^-77: the red channel 1 − aₑ just under the "
                      "midpoint 1 − 2^-25 (aₗ's f64 is 1 − 2^-25 itself; its low part −2^-77 decides it)"),
        _ac_decay_row([0.5, 2.0, math.nan, 0.5], o, 3.0, -60.0, 1.0, 1.0, 3, (math.inf, math.nan, 1.0, -0.0),
                      (1.0, 0.0, -math.inf, 0.0), "the floor beside non-finite channels: ∞ + (1 − ∞)·½ = NaN, NaN, "
                      "1 + (−∞)·½ = −∞, and −0 → +0 is +0"),
        _ac_decay_row([2.0, 2.0, 2.0 ** -1000, 0.5], o, 3.0, -60.0, 1.0, 1.0, 3, (-(2.0 ** -149), 0.0, 0.0, 1.0),
                      (0.0, 1.0, 0.0, 1.0), "equal factors, f = aₑ = 2^-1000: the red channel −2^-149·aₑ, below f64's "
                      "range (TwoProduct can't split it), rounds to −0"),
        _ac_decay_row([0.5, 2.0, math.nan, 0.5], o, 3.0, -60.0, 1.0, 1.0, 3, (1.0, -0.5, 0.0, 1.0),
                      (-1.0, 0.25, 0.0, 1.0), "the floor (a NaN amplitude): (1 + −1)/2 = +0, (−½ + ¼)/2 = −⅛"),
        _ac_decay_row([math.nan, -1.0, 2.0 ** -25, 0.5], o, 2.0 ** -24, -60.0, 1.0, 1.0, 2,
                      (0.0, -1 + 2.0 ** -23, 0.0, 1.0), (1.0, 1 + 2.0 ** -23, 1.0, 1.0),
                      "RT60s NaN and −1 (both e^(−t·2^23)) at t = 2^-24, f = aₑ = 2^-25: the channels 1 − 2^-25 (to "
                      "even, up) and 1 + 2^-24 (to even, down)"),
        _ac_decay_row([1.0, 2 + 8 * 2.0 ** -51, h("0x1.ffb064ab4e579p-11"), 0.5], o, 3.0, -60.0, 1.0, 1.0, 4,
                      (1.0, 0.0, 0.0, 1.0), (2.0 ** -10, 1.0, 0.0, 1.0),
                      "RT60 late 2 + 2^-48: k = 3 + 3·2^-49 at step 1, within f64's reach of 3 and no integer; the "
                      "amplitude tuned so the red channel lies just under a midpoint, which 10^3 exactly would cross"),
        _ac_decay_row([1.0, 2 - 2.0 ** -52, h("0x1.ffb064ab4e505p-11"), 0.5], o, 3.0, -60.0, 1.0, 1.0, 4,
                      (1.0, 0.0, 0.0, 1.0), (2.0 ** -10, 1.0, 0.0, 1.0),
                      "RT60 late 2 − 2^-52: k = 3 − 3·2^-53 at step 1, no integer, though 6iT·(RT60ₗ − RT60ₑ) and "
                      "k·fs·RT60ₑ·RT60ₗ both round to 18 − 2^-48; the amplitude tuned so 10^3 exactly would cross "
                      "the red channel's midpoint"),
        _ac_decay_row([0.75, 1.0, 0.5, 0.5], o, 3.0, -60.0, 1.0, 1.0, 7, (83341640.0, 0.0, 0.0, 1.0),
                      (-8334164.0, 1.0, 0.0, 1.0), "factors 10^i apart; at step 1 (a + 10b)/11 = 0 exactly (+0) from a "
                      "and b near 2^26, where f64's f = 1/11 leaves 2^-30"),
    ]
    for rl in (h("0x1.f40090ca0fbe1p+9"), h("0x1.f40090ca0fbe2p+9")):
        rows.append(_ac_decay_row([500.0, rl, r32(0.7), 0.5], o, 3.0, -60.0, 1.0, 1024.0, 4, g, r,
                                  "E near 1 (dn ≈ 0.0017, y_scale 1024): RT60 late tuned so step 1's y straddles a "
                                  "midpoint; f64's log10 error (y_scale·2^-56) puts one on the wrong side"))
    for ae in (h("0x1.b33332565e824p-1"), h("0x1.b33332565e825p-1")):
        rows.append(_ac_decay_row([2.0, 2.5, ae, 0.5], o, 3.0, -60.0, 1.0, 1.0, 4, (1.0, 0.0, 0.0, 1.0),
                                  (-1.0, 1.0, 0.0, 1.0), "a cancelling channel (1 → −1): c = 2f − 1 ≈ 0.175, the "
                                  "amplitude tuned so step 1 straddles a midpoint; f64's f errs far past |c|·2^-52"))
    for rl in (h("0x1.db1a1c5f7f37ep+0"), h("0x1.db1a1c5f7f37fp+0")):
        rows.append(_ac_decay_row([0.5, rl, 0.5, 0.5], o, 3.0, -60.0, 1.0, 1.0, 4, g, r,
                                  "two terms: RT60 late tuned so E straddles 1e-10f32 at step 3 (the floor's edge); "
                                  "f64's E is below it for both"))
    for rl in (h("0x1.944898bfac633p+1"), h("0x1.944898bfac634p+1")):
        rows.append(_ac_decay_row([0.5, rl, 0.5, 0.5], (0.0, 1 + 2.0 ** -23, 0.0), 3.0, -60.0, 1.0, -(2.0 ** -24), 4,
                                  g, r, "dn straddling 1 at step 3 (E about 10^-6): y = 1 + 2^-23 + dn·2^-24 just "
                                  "under the midpoint (down) or clamped onto it (to even, up); f64's dn is 1 + 2^-52 "
                                  "for both"))
    for re_ in (h("0x1.ccccccd148624p+0"), h("0x1.ccccccd148625p+0")):
        rows.append(_ac_decay_row([re_, 2.0, 1.0, 0.5], o, 3.0, -60.0, 1.0, 1.0, 4, g, r,
                                  "one term: RT60 early tuned so x = −18/RT60 straddles log10 1e-10f32 at step 3 (the "
                                  "floor's edge, green or the ½ blend); f64's x is not below f64's log10 for either"))
    return rows


def acoustic_render_extra():
    """Emitted acoustic_render rows (ADR 0003): ray colours at and just past a midpoint (an energy 2^-60 that f64's
    sum drops), the clamp's ends exactly and just inside, zeros; pressure slices at the heat map's band edges, with
    f64-only origins' cousins (large indices), signed zeros and non-finite values, and a negative quotient below
    2^-150; room modes (acoustic_mode_extra) and balloons (acoustic_balloon_extra)."""
    m = 0.5 + 3 * 2.0 ** -25                          # an f32 midpoint whose even neighbour lies above it
    e8 = 8 * (1 - m)                                  # 4 − 3·2^-22, an f32: S/8 = 1 − m, so t = m
    z8 = [0.0] * 6
    pt = (1.0, 2.0, 3.0)
    up, down = (0.0, 0.0, 0.0, 0.0), (1.0, 1.0, 1.0, 1.0)
    rows = [
        _ac_ray_row((0.0, 0.0, 0.0), [[(pt, [e8, 0.0] + z8), (pt, [e8, 2.0 ** -60] + z8), (pt, [e8, -(2.0 ** -60)] + z8),
                                       (pt, [0.0] * 8)]], up, down,
                    "t = m, an f32 midpoint (a tie), then m − 2^-63 and m + 2^-63, which f64's sum drops"),
        _ac_ray_row((0.0, 0.0, 0.0), [[(pt, [8.0] + [0.0] * 7), (pt, [8.0, 2.0 ** -60] + z8),
                                       (pt, [8.0, -(2.0 ** -60)] + z8), (pt, [0.0] * 8), (pt, [2.0 ** -60] + [0.0] * 7),
                                       (pt, [-(2.0 ** -60), 2.0 ** -70] + z8), (pt, [0.0] * 8)]], (0.25, -0.0, 1.0, 0.0),
                    (0.75, 0.0, -2.0, 1.0), "S = 8 exactly (t = 0), just past and just inside it; S = 0, 2^-60 and "
                    "−2^-60 + 2^-70 (t = 1 or just inside)"),
        _ac_ray_row((-0.0, 0.0, -0.0), [[(pt, [-0.0] * 8), (pt, [1.0] * 8), (pt, [0.5] * 8)]], (-0.0, 0.0, -0.0, 0.0),
                    (-0.0, -0.0, 0.0, 0.0), "zero colours: every channel a zero, IEEE 754's signs along a + (b − a)·t"),
        _ac_ray_row((0.0, 0.0, 0.0), [[(pt, [3e38] * 8), (pt, [-3e38] * 4 + [3e38] * 4), (pt, [1e-45] * 8)]],
                    (0.0, 0.5, 1.0, 1.0), (1.0, 0.5, 0.0, 1.0), "energies past f32's sum (exact: e = 1), cancelling, "
                    "and subnormal"),
        _ac_portal_row((0.0, 1.0, 1.0), (0.0, 3.0, 4.0), 5 * 2.0 ** -25, 2.0 ** -23, 1.0,
                       "normal (0, 3, 4): right (0, ⅘, −⅗) and up (1, 0, 0) rational; corner y 1 + 2^-24 a tie"),
        _ac_portal_row((0.0, 1.0 + 2.0 ** -23, 1.0), (0.0, 3.0, 4.0), 5 * 2.0 ** -25, 2.0 ** -23, 0.75,
                       "corner y 1 + 3·2^-24 a tie (to even, up)"),
        _ac_portal_row((0.5, -0.25, 2.0), (1e-8, 0.0, 2e-8), 1.0, 1.0, 1.0,
                       "|n| below f32::EPSILON: right r/ε and up w/ε², both floors (rational)"),
        _ac_portal_row((0.5, -0.25, 2.0), (1e-9, 0.5, 1e-9), 3.0, 0.75, 1.0,
                       "|r| below ε, |u| = |r||n|/ε above it: right r/ε, up w/√(R·N)"),
        _ac_portal_row((-0.0, -0.0, -0.0), (-0.0, 0.0, 1.0), 2.0, -0.0, -0.0,
                       "zeros: a −0 position, normal (−0, 0, 1), height −0 and arrow −0"),
        _ac_slice_row([5, 1, 1], [0.0, 1.0, 2.0, 3.0, 4.0], (0.0, 0.0, 0.0), 1.0, 0, 0, 1.0,
                      "t at 0, ¼, ½, ¾ and 1 exactly: every band's edge"),
        _ac_slice_row([3, 1, 1], [-0.0, 0.0, 1.0], (-0.0, -0.0, -0.0), -0.0, 0, 1, 0.5,
                      "signed: −0, +0 and 1 over a scale of 1; origin and spacing −0"),
        _ac_slice_row([2, 3, 1], [1.0, 2.0, 0.5, 3e38, math.nan, -math.inf], (1e30, -3.0, 1e-30), 1e30, 2, 0, 1.0,
                      "a slice of NaN and −∞ (the zero colour), origin and spacing 10^30 apart in exponent"),
        _ac_slice_row([4, 1, 1], [-(2.0 ** -149), 2.0, -(2.0 ** -126), 0.5], (0.0, 0.0, 0.0), 1.0, 0, 1, 1.0,
                      "signed: −2^-149 over a scale of 2 is −2^-150, which rounds to −0: blue (0, 0, +0)"),
    ]
    return rows + acoustic_mode_extra() + acoustic_balloon_extra() + acoustic_decay_extra()


def check_acoustic():
    """Re-derives every `acoustic` and `acoustic_render` row; returns the failure count."""
    bad = rederive_module("acoustic", "each heat-map colour and default at its exact value "
                          "(scripts/oracle/validate.py's m5_core_reference)", m5_core_reference,
                          m5_heat_extra("acoustic", "acoustic_heat_map"))
    if os.path.exists(os.path.join(GOLDEN, "acoustic_render.tsv")):
        bad += rederive_module("acoustic_render", "each output at its exact value rounded once "
                               "(scripts/oracle/validate.py's acoustic_render_reference)", acoustic_render_reference,
                               acoustic_render_extra())
    return bad


# ── thermo (M5 part c) ────────────────────────────────────────────────────────────────────────────────────────────

EPS64 = 2.220446049250313e-16
F32_0_1 = from_bits(0x3DCCCCCD)   # 0.1f32


def thermal_grid_ref(dims, vals, org, sp, lo, hi, y, mode, base, alpha, f32):
    nx, ny = dims
    if nx * ny == 0 or nx * ny > len(vals):
        return [], []

    def color(ix, iy):
        t = unit_t_ref(vals[iy * nx + ix], lo, hi)
        if mode == 1:
            a = r32(t * alpha)
            return base[0:3] + [clamp32(a, 0.0, 1.0) if math.isfinite(a) else 0.0]
        return heat_map(t)[0:3] + [alpha]
    return xz_mesh(nx, ny, r32(org[0]), r32(org[1]), y, r32(sp[0]), r32(sp[1]), f32, color)


def profile_lines(temps, dx, org, dirv, lo, hi, f32):
    if len(temps) < 2:
        return []
    rng = fmax(hi - lo, EPS64)
    out = []
    for i in range(len(temps) - 1):
        n0, n1 = r32((temps[i] - lo) / rng), r32((temps[i + 1] - lo) / rng)
        col = heat_map(r32(r32(n0 + n1) * 0.5))
        if f32:
            dq = r32(dx)
            d0, d1 = r32(i * dq), r32((i + 1) * dq)
            p0 = [r32(r32(org[k]) + r32(r32(dirv[k]) * d0)) for k in range(3)]
            p1 = [r32(r32(org[k]) + r32(r32(dirv[k]) * d1)) for k in range(3)]
        else:
            d0, d1 = i * dx, (i + 1) * dx
            p0 = [r32(org[k] + dirv[k] * d0) for k in range(3)]
            p1 = [r32(org[k] + dirv[k] * d1) for k in range(3)]
        out += p0 + col + p1 + col
    return out


def finite_bounds(vs):
    fin = [v for v in vs if math.isfinite(v)]
    if not fin:
        return None
    lo = hi = fin[0]
    for v in fin[1:]:
        lo = v if v <= lo else lo
        hi = v if v >= hi else hi
    return lo, hi


def network_positions(n, center, radius, f32, alt=None):
    """Each node's (x, z): Rust's f32 (cosf and sinf correctly rounded, or alt[k] = (dc, ds) ulps off) or f64 with cos
    and sin correctly rounded, unrounded."""
    out = []
    for k in range(n):
        if f32:
            ang = r32(r32(TAU32 * k) / n)
            dc, ds = alt[k] if alt else (0, 0)
            c, sn = ulp_step(trig_cr(math.cos, ang), dc), ulp_step(trig_cr(math.sin, ang), ds)
            out.append((r32(center[0] + r32(radius * c)), r32(center[2] + r32(radius * sn))))
        else:
            ang = (TAU32 * k) / n
            out.append((center[0] + radius * cr_cos(ang), center[2] + radius * cr_sin(ang)))
    return out


def network_lines(temps, edges, conds, center, radius, ns, f32, pos):
    n = len(temps)
    if n == 0:
        return []
    mn, mx = 1.7976931348623157e308, -1.7976931348623157e308
    for t in temps:
        mn = t if t < mn else mn
        mx = t if t > mx else mx
    rng = fmax(mx - mn, EPS64)
    maxc = 0.0
    for c in conds:
        maxc = fmax(maxc, c)
    maxc = fmax(maxc, EPS64)
    cy = center[1]
    raise_y = r32(cy + r32(ns * F32_0_1)) if f32 else r32(cy + ns * F32_0_1)
    out = []
    for i, (a, b) in enumerate(edges):
        if a >= n or b >= n:
            continue
        ta, tb = r32((temps[a] - mn) / rng), r32((temps[b] - mn) / rng)
        col = heat_map(r32(r32(ta + tb) * 0.5))
        pa, pb = pos[a], pos[b]
        out += [r32(pa[0]), cy, r32(pa[1])] + col + [r32(pb[0]), cy, r32(pb[1])] + col
        cond = conds[i] if i < len(conds) else 0.0
        if cond / maxc > 0.5:
            out += [r32(pa[0]), raise_y, r32(pa[1])] + col + [r32(pb[0]), raise_y, r32(pb[1])] + col
    for k in range(n):
        col = heat_map(r32((temps[k] - mn) / rng))
        x, z = pos[k]
        q = r32 if f32 else (lambda v: v)
        xr, zr = r32(x), r32(z)
        for a0, a1 in (([r32(q(x) - ns), cy, zr], [r32(q(x) + ns), cy, zr]),
                       ([xr, r32(cy - ns), zr], [xr, r32(cy + ns), zr]),
                       ([xr, cy, r32(q(z) - ns)], [xr, cy, r32(q(z) + ns)])):
            out += a0 + col + a1 + col
    return out


# ── thermo_render: the correctness reference (ADR 0003) ────────────────────────────────────────────────────────
# - ushma's values are inputs (f64); the `as f32` casts, the f32 arithmetic on them and soorat's own sub-calls
#   (unit_t, the heat map, with_alpha, xz_heatmap_mesh) are the functions' own steps, so each output is its exact
#   value rounded once. A guard tests its exact operand against its threshold in its declared type (f64::EPSILON).
# - thermal_grid_to_mesh: the cell edges origin + (i ∓ ½)·spacing and UVs i/n exact; a colour the heat map of the exact
#   clamped t (unit_t's quotient), or alpha = clamp(t·alpha) exactly.
# - temperature_profile_to_lines: sample i at origin + direction·(i·dx), its segment coloured by the heat map of the
#   exact mean of the two normalized temperatures.
# - cycle_diagram_to_lines: a point at origin + ((p − min)/r)·scale, r = max(max − min, f64::EPSILON) exactly; the P-v
#   origin origin.x + pv_offset exactly.
# - A non-finite input: Rust's operations in f64, exact there.
# - thermal_network_to_lines: node i at center + radius·(cos, sin)(2πi/n), 2π exact (the constants rule, as debug's
#   circles); edge and node colours as the profile's mean place; the raised line where cond > max_cond/2 exactly.
# - heat_flux_to_arrows: |q| = √(qx² + qy²) exactly, the largest the stored maximum or the largest exact |q|; every
#   coordinate B + W/√R and the colour's channels decided by exact signs of squares (_fl_coord, _fl_heat).


def _th_z(x):
    """A float as a z-value when finite, else the float itself (IEEE's arithmetic then applies)."""
    return _z(x) if math.isfinite(x) else x


def _th_proxy(z):
    """A z-value's stand-in beside an infinity or NaN: ±1 when nonzero (IEEE 754's result there depends only on its
    sign and that it is finite and nonzero, so an exact value past f64's range keeps it), else its signed zero."""
    if z[0] == 0:
        return -0.0 if z[1] else 0.0
    return 1.0 if z[0] > 0 else -1.0


def _th_op(op, a, b):
    """op ('+', '-' or '*') on z-values, or IEEE 754's on floats when either is not finite (a z-value by _th_proxy)."""
    if isinstance(a, float) or isinstance(b, float):
        fa = a if isinstance(a, float) else _th_proxy(a)
        fb = b if isinstance(b, float) else _th_proxy(b)
        r = fa + fb if op == '+' else (fa - fb if op == '-' else fa * fb)
        return r if not math.isfinite(r) else _z(r)
    return {'+': _zadd, '-': _zsub, '*': _zmul}[op](a, b)


def _th_out(v):
    """A z-value rounded once to f32, or a float (non-finite) narrowed."""
    return r32(v) if isinstance(v, float) else _out(v)


def _th_range(lo, hi):
    """(max − min).max(f64::EPSILON) exactly: a positive Fraction, or a float when an end is not finite."""
    if _finite(lo, hi):
        return max(_Q(hi) - _Q(lo), _EPS64_Q)
    return fmax(hi - lo, EPS64)


def _th_norm(t, lo, rng):
    """(t − min)/range exactly (a z-value), or IEEE 754's quotient when a term is not finite. A range that fell back to
    f64::EPSILON (max −∞ or NaN: f64::max ignores a NaN) is exact; an infinite one gives a finite t − min a zero of its
    sign."""
    if isinstance(rng, float) and math.isfinite(rng):
        rng = _Q(rng)
    if isinstance(rng, float) or not _finite(t, lo):
        d = _th_op('-', _th_z(t), _th_z(lo))
        r = rng if isinstance(rng, float) else 1.0
        x = (d if isinstance(d, float) else _th_proxy(d)) / r
        return x if not math.isfinite(x) else _z(x)
    return _zdiv(_zsub(_z(t), _z(lo)), (rng, 0))


def grid_t_exact(v, mn, mx):
    """unit_t's exact quotient, clamped (a −0 kept, NaN kept as a float): its guards as unit_t_exact's."""
    if not math.isfinite(v) or math.isnan(mn) or math.isnan(mx):
        return _Z0
    if math.isinf(mn) or math.isinf(mx):
        u = unit_t_exact(v, mn, mx)                   # exact there: NaN, or a zero
        return u if math.isnan(u) else _z(u)
    r = _Q(mx) - _Q(mn)
    if r <= _EPS64_Q:
        return _Z0
    t = _zdiv(_zsub(_z(v), _z(mn)), (r, 0))
    if t[0] < 0:
        return _Z0
    if t[0] > 1:
        return _Z1
    return t


def _th_edges(o, i, d):
    """The two edges along one axis of the cell of value i, which was taken at origin + i·d (ushma's nodes; goonj's layers
    and bijli's vectors, whose arrows start there): half a spacing to both sides, origin + (i ∓ ½)·d exactly, each rounded once to
    f32 (an infinity or NaN by IEEE 754 on the exact terms). ADR 0002 #98: 1.2.0's cells begin at the point."""
    return tuple(_th_out(_th_op('+', _th_z(o), _th_op('*', _z(i + s / 2), _th_z(d)))) for s in (-1, 1))


def thermal_grid_exact(dims, vals, org, sp, lo, hi, y, mode, base, alpha):
    nx, ny = dims
    if nx * ny == 0 or nx * ny > len(vals) or nx * ny > MAX_QUADS_N:
        return [], []

    def color(ix, iy):
        t = grid_t_exact(vals[iy * nx + ix], lo, hi)
        if mode == 1:
            if isinstance(t, float) or not math.isfinite(alpha):
                return list(base[0:3]) + [0.0]          # with_alpha: a non-finite alpha is 0
            a = _zmul(t, _z(alpha))
            a = _Z0 if a[0] < 0 else (_Z1 if a[0] > 1 else a)
            return list(base[0:3]) + [_out(a)]
        return heat_exact(t)[0:3] + [alpha]
    vs, idx = [], []
    for iz in range(ny):
        z0, z1 = _th_edges(org[1], iz, sp[1])
        v0, v1 = _rn32_q(_Q(iz, ny)), _rn32_q(_Q(iz + 1, ny))
        for ix in range(nx):
            col = color(ix, iz)
            x0, x1 = _th_edges(org[0], ix, sp[0])
            u0, u1 = _rn32_q(_Q(ix, nx)), _rn32_q(_Q(ix + 1, nx))
            b = len(vs)
            for pos, uv in (((x0, y, z0), (u0, v0)), ((x1, y, z0), (u1, v0)), ((x1, y, z1), (u1, v1)),
                            ((x0, y, z1), (u0, v1))):
                vs.append(list(pos) + [0.0, 1.0, 0.0] + list(uv) + col)
            idx += [b + i for i in (0, 3, 2, 0, 2, 1)]
    return vs, idx


def profile_exact(temps, dx, org, dirv, lo, hi):
    if len(temps) < 2:
        return []
    rng = _th_range(lo, hi)
    out = []
    for i in range(len(temps) - 1):
        n0, n1 = _th_norm(temps[i], lo, rng), _th_norm(temps[i + 1], lo, rng)
        col = heat_exact(_th_op('*', _th_op('+', n0, n1), _ZHALF))
        ends = []
        for k in (i, i + 1):
            d = _th_op('*', (_Q(k), 0), _th_z(dx))
            ends.append([_th_out(_th_op('+', _th_z(org[c]), _th_op('*', _th_z(dirv[c]), d))) for c in range(3)])
        out += ends[0] + col + ends[1] + col
    return out


def diagram_exact(pts, ox, oy, oz, xs, ys, color):
    """draw_diagram_lines at its exact values: ox a z-value or float (origin.x, or origin.x + pv_offset exactly)."""
    if len(pts) < 2:
        return []
    bx, by = finite_bounds([p[0] for p in pts]), finite_bounds([p[1] for p in pts])
    if bx is None or by is None:
        return []
    rx = max(_Q(bx[1]) - _Q(bx[0]), _EPS64_Q)
    ry = max(_Q(by[1]) - _Q(by[0]), _EPS64_Q)
    out = []
    for p, q2 in zip(pts, pts[1:]):
        if not all(math.isfinite(c) for c in p + q2):
            continue
        ends = []
        for e in (p, q2):
            ux = _zdiv(_zsub(_z(e[0]), _z(bx[0])), (rx, 0))
            uy = _zdiv(_zsub(_z(e[1]), _z(by[0])), (ry, 0))
            ends.append([_th_out(_th_op('+', ox, _th_op('*', ux, _th_z(xs)))),
                         _th_out(_th_op('+', _th_z(oy), _th_op('*', uy, _th_z(ys)))), oz])
        out += ends[0] + list(color) + ends[1] + list(color)
    return out


def cycle_exact(ts, pv, origin, xs, ys, tsc, pvc, off):
    pvx = _th_op('+', _th_z(origin[0]), _th_z(off))
    return (diagram_exact(ts, _th_z(origin[0]), origin[1], origin[2], xs, ys, tsc)
            + diagram_exact(pv, pvx, origin[1], origin[2], xs, ys, pvc))


def _nw_coord(c, r, t, which, s=None):
    """(c + r·v) + s at its exact value rounded once, v the sin (which 0) or cos (which 1) of 2πt (TAU exactly 2π, the
    constants rule), IEEE 754's zero signs on Rust's two operations (s None: c + r·v alone). c, r and s are f32 values.
    Irrational v: decimal at a precision raised until the rounding is decided (c + r·v is transcendental, never on a
    midpoint). A non-finite input: the f64 evaluation, an infinity or NaN."""
    exact = _trig_exact(t, which)
    sv = 0.0 if s is None else s
    if not _finite(c, r, sv):
        vf = float(exact) if exact is not None else float(_sc2pi(t, 40)[which])
        x = c + r * vf
        if s is not None:
            x = x + s
        if math.isfinite(x):
            raise ValueError("network reference: a non-finite input gave a finite coordinate")
        return r32(x)
    if exact is not None or r == 0.0:
        v = exact if exact is not None else _sc2pi(t, 40)[which]
        z = _zadd(_z(c), _zmul(_z(r), _zq(v)))
        return _out(z if s is None else _zadd(z, _z(s)))
    digits = 40
    while True:
        st = _sc2pi(t, digits)
        val = _Q(c) + _Q(r) * st[which] + _Q(sv)
        bound = abs(_Q(r)) * st[2]
        lo, hi = val - bound, val + bound
        if lo > 0 or hi < 0:
            a, b = _rn32_q(lo), _rn32_q(hi)
            if bits(a) == bits(b):
                return a
        digits *= 2


def network_exact(temps, edges, conds, center, radius, ns):
    """thermal_network_to_lines at its exact values: node i at center + radius·(cos, ·, sin)(2πi/n) (_nw_coord), a
    cross's ends that ± node_size, the raised edge's y center.y + node_size·0.1f32 and its x and z the node's + 0; an
    edge coloured by the heat map of its nodes' exact mean place, a node by its own; the raised line where
    cond > max_cond/2 exactly."""
    n = len(temps)
    if n == 0:
        return []
    mn, mx = 1.7976931348623157e308, -1.7976931348623157e308
    for t in temps:
        mn = t if t < mn else mn
        mx = t if t > mx else mx
    rng = _th_range(mn, mx)
    maxc = 0.0
    for c in conds:
        maxc = fmax(maxc, c)
    maxc = fmax(maxc, EPS64)
    cx, cy, cz = center
    pts = [(_Q(i, n), _nw_coord(cx, radius, _Q(i, n), 1), _nw_coord(cz, radius, _Q(i, n), 0)) for i in range(n)]

    def place(t):
        return _th_norm(t, mn, rng)

    def color(a, b):
        return heat_exact(_th_op('*', _th_op('+', place(temps[a]), place(temps[b])), _ZHALF))
    ry = _th_out(_th_op('+', _th_z(cy), _th_op('*', _th_z(ns), _th_z(F32_0_1))))
    out = []
    for i, (a, b) in enumerate(edges):
        if a >= n or b >= n:
            continue
        col = color(a, b)
        (ta, xa, za), (tb, xb, zb) = pts[a], pts[b]
        out += [xa, cy, za] + col + [xb, cy, zb] + col
        cond = conds[i] if i < len(conds) else 0.0
        if _finite(cond, maxc) and 2 * _Q(cond) > _Q(maxc):
            out += [_nw_coord(cx, radius, ta, 1, 0.0), ry, _nw_coord(cz, radius, ta, 0, 0.0)] + col
            out += [_nw_coord(cx, radius, tb, 1, 0.0), ry, _nw_coord(cz, radius, tb, 0, 0.0)] + col
    for k, (t, x, z) in enumerate(pts):
        col = heat_exact(place(temps[k]))
        lines = (([_nw_coord(cx, radius, t, 1, -ns), cy, z], [_nw_coord(cx, radius, t, 1, ns), cy, z]),
                 ([x, _th_out(_th_op('-', _th_z(cy), _th_z(ns))), z], [x, _th_out(_th_op('+', _th_z(cy), _th_z(ns))), z]),
                 ([x, cy, _nw_coord(cz, radius, t, 0, -ns)], [x, cy, _nw_coord(cz, radius, t, 0, ns)]))
        for a0, a1 in lines:
            out += a0 + col + a1 + col
    return out


def _rn32_by_sign(cmp):
    """The f32 nearest a value v (ties to even), from cmp(m) = the sign of v − m for a Fraction m: bisection over every
    f32 (an infinity stands for ±2^128, so the midpoint past the largest is f32's rounding bound). A nonzero v that
    rounds to zero keeps its sign (cmp(0))."""
    def val(o):
        b = o if o >= 0 else 0x80000000 - o
        f = from_bits(b)
        return _Q(2 ** 128) * (1 if f > 0 else -1) if math.isinf(f) else _Q(f)
    lo, hi = -0x7F800000, 0x7F800000
    while lo < hi:
        mid = (lo + hi) // 2
        c = cmp((val(mid) + val(mid + 1)) / 2)
        if c > 0:
            lo = mid + 1
        elif c < 0:
            hi = mid
        else:
            lo = hi = mid if (mid & 1) == 0 else mid + 1
    if lo == 0:
        return -0.0 if cmp(_Q(0)) < 0 else 0.0
    return from_bits(lo if lo >= 0 else 0x80000000 - lo)


def _sign_root(a, b, R):
    """The sign of a·√R + b for Fractions a, b and R > 0, exactly (squaring when the terms' signs differ)."""
    if a == 0 or b == 0 or (a > 0) == (b > 0):
        return (a > 0) - (a < 0) if a != 0 else (b > 0) - (b < 0)
    d = a * a * R - b * b
    s = (d > 0) - (d < 0)
    return s if a > 0 else -s


def _fl_coord(Bz, W, R, chain):
    """B + W/√R rounded once to f32 (Bz a z-value; W, R Fractions, R > 0): a flux arrow's coordinate. chain lists
    Rust's later terms as (op '+' or '-', the zero's sign, or None for a nonzero term): an exact zero is +0 unless every
    term is a zero, then IEEE 754's sign along the chain. Rational when W = 0 or R a square; else irrational."""
    B = Bz[0]
    if W == 0 and B == 0:
        if any(sg is None for _, sg in chain):
            return 0.0
        z = Bz
        for op, sg in chain:
            z = (_zadd if op == '+' else _zsub)(z, (_Q(0), sg))
        return _out(z)
    return _rn32_by_sign(lambda m: _sign_root(B - m, W, R))


def _fl_heat(X, clamped):
    """The heat map of t = √X (X = |q|²/max² < 1), or of t = 1 when clamped: each channel p·t + q rounded once."""
    if clamped:
        return heat_exact(_Z1)

    def chan(p, q):
        return _rn32_by_sign(lambda m: _sign_root(_Q(p), _Q(q) - m, X))
    if 16 * X < 1:
        return [0.0, chan(4, 0), 1.0, 1.0]
    if 4 * X < 1:
        return [0.0, 1.0, chan(-4, 2), 1.0]
    if 16 * X < 9:
        return [chan(4, -2), 1.0, 0.0, 1.0]
    return [1.0, chan(-4, 4), 0.0, 1.0]


def _fl_proxy_axis(b, u, w, sgn_perp, L, hs):
    """A non-finite arrow axis in Rust's order, IEEE 754 on stand-ins (b the base, u this axis's direction, w the other's,
    perp = sgn_perp·w): [tip, arm1, arm2] narrowed."""
    tip = b + u * L
    back = tip - u * hs
    perp = sgn_perp * w
    return [r32(tip), r32(back + perp * hs), r32(back - perp * hs)]


def flux_exact(dims, vecs, sp, mm, y, scale):
    """heat_flux_to_arrows at its exact values: |q| = √(qx² + qy²) exactly (so a vector past f32's range draws), the
    largest the stored max_magnitude when finite and positive, else the largest finite exact |q|, at least
    f32::EPSILON; t = |q|/max clamped to 1; base (ix·dx, y, iy·dy); u·len = q·S/max unclamped, q·S/|q| clamped; the
    head 0.2f32 of it. Each coordinate B + W/√R by exact signs (_fl_coord); the colour the heat map of the exact t.
    A non-finite spacing or scale: IEEE 754 on the exact terms, a finite one counting by its sign (_th_proxy)."""
    nx, ny = dims
    if nx * ny == 0 or nx * ny > len(vecs):
        return []
    e2 = _Q(EPS32) ** 2
    if math.isfinite(mm) and mm > 0.0:
        RM = _Q(mm) ** 2
    else:
        fin = [_Q(v[0]) ** 2 + _Q(v[1]) ** 2 for v in vecs if _finite(v[0], v[1])]
        RM = max(fin) if fin else _Q(0)
    RM = max(RM, e2)
    h = _Q(F32_0_2)
    S = scale
    sgn = lambda x: 1 if math.copysign(1.0, x) < 0 else 0
    out = []
    for iy in range(ny):
        for ix in range(nx):
            qx, qy = vecs[iy * nx + ix]
            if not _finite(qx, qy):
                continue
            Qq = _Q(qx) ** 2 + _Q(qy) ** 2
            if Qq < e2:
                continue
            clamped = Qq >= RM
            R = Qq if clamped else RM
            col = _fl_heat(Qq / RM, clamped)
            coords = []
            for bz, u, w, sp_ in ((_th_op('*', (_Q(ix), 0), _th_z(sp[0])), qx, qy, -1.0),
                                  (_th_op('*', (_Q(iy), 0), _th_z(sp[1])), qy, qx, 1.0)):
                if not math.isfinite(S) or isinstance(bz, float):
                    b = bz if isinstance(bz, float) else _th_proxy(bz)
                    L = 1.0 * S
                    coords.append([r32(b)] + _fl_proxy_axis(b, _th_proxy(_z(u)), _th_proxy(_z(w)), sp_, L,
                                                            L * F32_0_2))
                    continue
                sS, su, sw = sgn(S), sgn(u), sgn(w)
                zS, zu, zw = S == 0.0, u == 0.0, w == 0.0
                lu = (su ^ sS) if (zu or zS) else None              # u·len, and u·hs (hs's sign is S's)
                pw = ((sw ^ (1 if sp_ < 0 else 0)) ^ sS) if (zw or zS) else None   # perp·hs
                Sq, U, Wv = _Q(S), _Q(u), _Q(w)
                tip = _fl_coord(bz, Sq * U, R, [('+', lu)])
                a1 = _fl_coord(bz, Sq * (U * (1 - h) + _Q(sp_) * Wv * h), R, [('+', lu), ('-', lu), ('+', pw)])
                a2 = _fl_coord(bz, Sq * (U * (1 - h) - _Q(sp_) * Wv * h), R, [('+', lu), ('-', lu), ('-', pw)])
                coords.append([_out(bz), tip, a1, a2])
            (bx, tx, a1x, a2x), (bzc, tz, a1z, a2z) = coords
            out += [bx, y, bzc] + col + [tx, y, tz] + col
            out += [tx, y, tz] + col + [a1x, y, a1z] + col
            out += [tx, y, tz] + col + [a2x, y, a2z] + col
    return out


def thermo_render_reference(fn, ins, outs):
    """The correct outputs of one `thermo_render` row (ADR 0003), as a fresh token list."""
    rd = Rd(ins)
    if fn == "thermal_grid_to_mesh":
        dims = [rd.i(), rd.i()]
        vs, idx = thermal_grid_exact(dims, rd.fs(), [rd.f(), rd.f()], [rd.f(), rd.f()], rd.f(), rd.f(), rd.g(), rd.i(),
                                     rd.gs(), rd.g())
        return seq_tokens(flat(vs), idx)
    if fn == "temperature_profile_to_lines":
        return seq_tokens(profile_exact(rd.fs(), rd.f(), rd.fs(), rd.fs(), rd.f(), rd.f()))
    if fn == "cycle_diagram_to_lines":
        tsf, pvf = rd.fs(), rd.fs()
        ts = [tsf[k:k + 2] for k in range(0, len(tsf), 2)]
        pv = [pvf[k:k + 2] for k in range(0, len(pvf), 2)]
        return seq_tokens(cycle_exact(ts, pv, rd.gs(), rd.g(), rd.g(), rd.gs(), rd.gs(), rd.g()))
    if fn == "thermal_network_to_lines":
        temps, ef, conds = rd.fs(), rd.ints(), rd.fs()
        edges = [ef[k:k + 2] for k in range(0, len(ef), 2)]
        return seq_tokens(network_exact(temps, edges, conds, rd.gs(), rd.g(), rd.g()))
    if fn == "heat_flux_to_arrows":
        dims = [rd.i(), rd.i()]
        vf = rd.fs()
        vecs = [vf[k:k + 2] for k in range(0, len(vf), 2)]
        return seq_tokens(flux_exact(dims, vecs, [rd.f(), rd.f()], rd.f(), rd.g(), rd.g()))
    raise KeyError(fn)


# Probe P28's inputs (scripts/probes/math/p28_thermo.py): values whose heat-map channel (bands 1–4, max 0.7 for band 1
# and 3 otherwise), t·0.1f32, or a profile's mean place lies within f64's reach of an f32 midpoint.
P28_BANDS = [float.fromhex(h) for h in ("0x1.66666a9999999p-4", "0x1.1ffffee000001p+0", "0x1.e000011ffffffp+0",
                                         "0x1.4fffff6ffffffp+1")]
P28_ALPHA = float.fromhex("0x1.e0000527fffeap+0")
_F64_MAX = float.fromhex("0x1.fffffffffffffp+1023")
V_ALPHA_01 = float.fromhex("0x1.99999a0000000p-4")  # 0.1f32


def _th_grid_row(nx, ny, vals, org, sp, lo, hi, what, mode=0, alpha=1.0):
    ins = " ".join([f"i:{nx}", f"i:{ny}", f"v:{len(vals)}"] + [_f64t(v) for v in vals]
                   + [_f64t(x) for x in (org[0], org[1], sp[0], sp[1], lo, hi)] + [_gt(0.0), f"i:{mode}", "v:4"]
                   + [_gt(c) for c in (1.0, 0.0, 0.0, 1.0)] + [_gt(alpha)])
    return ("thermal_grid_to_mesh", ins, "v:0 v:0", f"{EMITTED}probe P28: {what}")


def _th_profile_row(temps, dx, org, dirv, lo, hi, what):
    ins = " ".join([f"v:{len(temps)}"] + [_f64t(t) for t in temps] + [_f64t(dx), "v:3"] + [_f64t(x) for x in org]
                   + ["v:3"] + [_f64t(x) for x in dirv] + [_f64t(lo), _f64t(hi)])
    return ("temperature_profile_to_lines", ins, "v:0", f"{EMITTED}probe P28: {what}")


def _th_cycle_row(ts, pv, origin, xs, ys, off, what):
    ins = " ".join([f"v:{2 * len(ts)}"] + [_f64t(c) for p in ts for c in p] + [f"v:{2 * len(pv)}"]
                   + [_f64t(c) for p in pv for c in p] + ["v:3"] + [_gt(x) for x in origin] + [_gt(xs), _gt(ys), "v:4"]
                   + [_gt(c) for c in (0.2, 0.5, 1.0, 1.0)] + ["v:4"] + [_gt(c) for c in (1.0, 0.5, 0.2, 1.0)]
                   + [_gt(off)])
    return ("cycle_diagram_to_lines", ins, "v:0", f"{EMITTED}probe P28: {what}")


def _th_network_row(temps, edges, conds, center, radius, ns, what):
    ins = " ".join([f"v:{len(temps)}"] + [_f64t(t) for t in temps] + [f"v:{2 * len(edges)}"]
                   + [f"i:{k}" for e in edges for k in e] + [f"v:{len(conds)}"] + [_f64t(c) for c in conds] + ["v:3"]
                   + [_gt(x) for x in center] + [_gt(radius), _gt(ns)])
    return ("thermal_network_to_lines", ins, "v:0", f"{EMITTED}probe P29: {what}")


def _th_flux_row(nx, ny, vecs, sp, mm, scale, what, y=0.0):
    ins = " ".join([f"i:{nx}", f"i:{ny}", f"v:{2 * len(vecs)}"] + [_f64t(c) for v in vecs for c in v]
                   + [_f64t(sp[0]), _f64t(sp[1]), _f64t(mm), _gt(y), _gt(scale)])
    return ("heat_flux_to_arrows", ins, "v:0", f"{EMITTED}probe P29: {what}")


def thermo_render_extra():
    """Emitted `thermo_render` rows (ADR 0003): probe P28's channel near-ties, and hand-built ties, band boundaries,
    edges, samples and diagram points near a midpoint, cancellations and zero signs, ranges at f64::EPSILON and past
    f64's largest, and non-finite terms whose f64 evaluation overflows into a NaN."""
    mid = 1.0 + 3 * 2.0 ** -24                       # an f32 midpoint whose even neighbour lies above it
    m = 0.5 + 3 * 2.0 ** -25                         # a midpoint in (½, 1)
    ties = [3 * m / 4, 3 * (2 - m) / 4, 3 * (m + 2) / 4, 3 * (4 - m) / 4]
    nb = lambda x, k: x + k * math.ulp(x)
    o3 = -0.30000000000000004                        # −RN(3·0.1): o + 3·0.1 is a tiny nonzero exactly
    inf, nan = math.inf, math.nan
    rows = [
        _th_grid_row(1, 1, [P28_BANDS[0]], (0.0, 0.0), (1.0, 1.0), 0.0, 0.7, "green 4t within f64's reach of a midpoint"),
        _th_grid_row(3, 1, P28_BANDS[1:], (0.0, 0.0), (1.0, 1.0), 0.0, 3.0,
                     "blue, red and the last band's green within f64's reach of a midpoint"),
        _th_grid_row(4, 1, ties, (0.0, 0.0), (1.0, 1.0), 0.0, 3.0, "each band's channel exactly a midpoint: ties to even"),
        _th_grid_row(9, 1, [nb(0.75, -1), 0.75, nb(0.75, 1), nb(1.5, -1), 1.5, nb(1.5, 1), nb(2.25, -1), 2.25,
                            nb(2.25, 1)], (0.0, 0.0), (1.0, 1.0), 0.0, 3.0, "t at ¼, ½ and ¾ and an ulp either side"),
        _th_grid_row(1, 1, [P28_ALPHA], (0.0, 0.0), (1.0, 1.0), 0.0, 3.0, "t·0.1f32 within f64's reach of a midpoint",
                     1, V_ALPHA_01),
        _th_grid_row(5, 1, [nb(1.0, -1), 1.0, nb(1.0, 1), 0.5, 2.9], (0.0, 0.0), (1.0, 1.0), 0.0, 3.0,
                     "alpha 3: t·3 against 1 at t = ⅓ and an ulp either side", 1, 3.0),
        _th_grid_row(1, 1, [1.5], (0.0, 0.0), (1.0, 1.0), 0.0, 3.0, "alpha −0: t·(−0) = −0", 1, -0.0),
        _th_grid_row(1, 1, [1.5], (0.0, 0.0), (1.0, 1.0), 0.0, 3.0, "alpha −1: clamped to +0", 1, -1.0),
        _th_grid_row(2, 2, [1.5] * 4, (mid, -mid), (-(2.0 ** -60), 2.0 ** -60), 0.0, 3.0,
                     "edges at a midpoint (a tie) and 2^-60 inside it, which f64 drops"),
        _th_grid_row(4, 1, [1.0] * 4, (o3, -0.0), (0.1, -0.0), 0.0, 3.0,
                     "x = RN(−0.3) + 3·0.1, a tiny nonzero f64 cancels to +0; z = −0 + i·(−0)"),
        _th_grid_row(3, 1, [1.0] * 3, (-_F64_MAX, 0.0), (0.6 * _F64_MAX, 1.0), 0.0, 3.0,
                     "edges past f64's largest (i·dx overflows; the exact edge is ±∞ or finite)"),
        _th_grid_row(3, 1, [1.0] * 3, (-inf, 0.0), (_F64_MAX, 1.0), 0.0, 3.0,
                     "origin −∞ with a finite spacing: −∞ (f64's i·dx overflows into ∞ − ∞)"),
        _th_grid_row(2, 1, [2.0 ** -53, 0.3 * 2.0 ** -52], (0.0, 0.0), (1.0, 1.0), -(2.0 ** -1074), 2.0 ** -52,
                     "a range of f64::EPSILON + 2^-1074: wider, so t ≈ ½ and ≈ 0.3"),
        _th_grid_row(1, 1, [0.5 + 2.0 ** -53], (0.0, 0.0), (1.0, 1.0), 0.5, 0.5 + 2.0 ** -52,
                     "a range of exactly f64::EPSILON: not wider, so t = 0"),
        _th_grid_row(2, 1, [1.0, 1.0], (-1e-50, 1e-50), (1.5e-50, -1.5e-50), 0.0, 3.0,
                     "edges ∓10^-50 and ±5·10^-51: zeros of their exact values' signs"),
        _th_grid_row(1, 1, [2.0 ** -53], (0.0, 0.0), (1.0, 1.0), 2.0 ** -1074, 2.0 ** -52,
                     "a range of f64::EPSILON − 2^-1074: t = 0"),
        _th_grid_row(5, 1, [-1e308, 0.0, 1e307, 1.5e308, 5e307], (0.0, 0.0), (1.0, 1.0), -_F64_MAX, _F64_MAX,
                     "a range past f64's largest"),
        _th_grid_row(2, 1, [2.0 ** -1074, -0.0], (0.0, 0.0), (1.0, 1.0), 0.0, 1.0, "t = 2^-1074 (green +0) and −0 at +0"),
        _th_grid_row(1, 1, [0.5], (0.0, 0.0), (1.0, 1.0), -(2.0 ** -60), 1.0,
                     "t = (½ + 2^-60)/(1 + 2^-60), just past ½ (red 2^-59), where f64's rounded terms give ½ exactly"),
        _th_profile_row([P28_BANDS[0]] * 2, 1.0, (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), 0.0, 0.7,
                        "the mean place's green within f64's reach of a midpoint"),
        _th_profile_row([P28_BANDS[1]] * 2, 1.0, (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), 0.0, 3.0,
                        "the mean place's blue within f64's reach of a midpoint"),
        _th_profile_row([1.0, 2.0, 3.0], 2.0 ** -31, (mid, 0.0, -mid), (-(2.0 ** -30), 1.0, 2.0 ** -30), 0.0, 3.0,
                        "samples 2^-61 and 2^-60 inside a midpoint, which f64 drops"),
        _th_profile_row([0.0, 1.0, 2.0, 3.0], 0.1, (o3, -0.0, 0.0), (1.0, -0.0, -0.0), 0.0, 3.0,
                        "x = RN(−0.3) + 3·0.1 exactly; zero products' signs"),
        _th_profile_row([0.0, 1.0], -0.0, (-0.0, -0.0, 0.0), (-0.0, 1.0, -0.0), 0.0, 1.0, "dx −0: every product a zero"),
        _th_profile_row([-0.0, -0.0, 0.0, 1.0, 0.5, -0.5, -1.0], 1.0, (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), 0.0, 1.0,
                        "mean places −0, +0, ½ (red +0), a cancellation to +0 and a negative one (clamped)"),
        _th_profile_row([nb(1.0, 1), 1.0, 1.0 + 2.0 ** -51], 1.0, (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), 1.0, 1.0,
                        "a range at f64::EPSILON: places ½ and 1.5"),
        _th_profile_row([2.0 ** -54, 2.0 ** -53], 1.0, (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), 0.0, nan,
                        "max NaN: the range f64::EPSILON (f64::max ignores the NaN), exactly"),
        _th_profile_row([2.0 ** -54, 2.0 ** -53], 1.0, (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), 0.0, -inf,
                        "max −∞: the range f64::EPSILON, exactly"),
        _th_profile_row([0.0, 0.0, 1e308], 1.0, (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), -_F64_MAX, _F64_MAX,
                        "a range past f64's largest"),
        _th_profile_row([inf, -1e300], 1.0, (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), 1e300, nan,
                        "∞ beside a place f64 overflows to −∞: ∞, not NaN"),
        _th_profile_row([0.0, 1.0], 1e300, (inf, 0.0, 0.0), (-1e300, 0.0, 0.0), 0.0, 1.0,
                        "origin ∞ plus a product f64 overflows to −∞: ∞, not NaN"),
        _th_profile_row([0.0, 1.0, 2.0], 1e308, (0.0, 0.0, 0.0), (1e-300, 0.0, 0.0), 0.0, 1.0,
                        "k·dx past f64's largest times a tiny direction: 2·10^8, where f64 reaches ∞"),
        _th_profile_row([0.0, 1.0, 2.0], 2.0 ** 450, (-(2.0 ** 900), 0.0, 0.0), (2.0 ** 450, 0.0, 0.0), 0.0, 1.0,
                        "−2^900 + k·2^900: −∞, an exact +0, ∞"),
        _th_profile_row([0.0, 1.0], 2.0 ** 1000, (0.0, 0.0, 0.0), (-(2.0 ** 1000), 2.0 ** 1000, 0.0), 0.0, 1.0,
                        "direction·dx of 2^2000: ∓∞"),
        _th_profile_row([0.0, 1.0, 2.0], 1.5 * 2.0 ** 1023, (1.5 * 2.0 ** 100, 0.0, 0.0), (-(2.0 ** -924), 0.0, 0.0),
                        0.0, 1.0, "2·dx past f64's largest, cancelling the origin exactly: +0, where f64 reaches −∞"),
        _th_profile_row([1.0, 2.0 ** -60], 1.0, (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), 0.0, 1.0,
                        "mean place (1 + 2^-60)/2, just past ½ (red 2^-59), where f64's rounded sum gives ½ exactly"),
        _th_profile_row([-0.0, -0.0, 1.0, -3.0], 1.0, (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), 0.0, inf,
                        "max ∞: every place a zero of t − min's sign (−0 for −0 − 0)"),
        _th_cycle_row([(0.0, 0.0), (1.5 + 2.0 ** -52, 1.0), (3.0, 2.0)], [(0.0, 0.0), (1.5, 1.0), (3.0, 2.0)],
                      (1.0, 0.0, 0.0), 2.0 ** -23, 1.0, 2.0 ** -80,
                      "x 2^-76.6 above a midpoint (T-s), and origin.x + pv_offset = 1 + 2^-80, which f64 drops (P-v)"),
        _th_cycle_row([(0.0, 0.0), (1.0, 1.5 + 2.0 ** -52), (2.0, 3.0)], [(0.0, 0.0), (1.0, 1.0)],
                      (0.0, 1.0, 0.0), 1.0, 2.0 ** -23, 0.0, "y just above a midpoint"),
        _th_cycle_row([(-0.0, -0.0), (0.0, 0.0)], [(-0.0, -0.0), (0.0, 0.0)], (-0.0, -0.0, -0.0), -0.0, -0.0, 0.0,
                      "zeros: −0 + place·(−0) is −0 (T-s), (−0 + 0) + … is +0 (P-v)"),
        _th_cycle_row([(5.0, 1.0), (5.0, 2.0)], [(1.0, 1.0), (1.0, 1.0 + 2.0 ** -52)], (0.5, 0.5, 0.0), 3.0, 3.0, 1.0,
                      "ranges of 0 and f64::EPSILON (exactly EPSILON)"),
        _th_cycle_row([(-_F64_MAX, 0.0), (0.0, 1.0), (_F64_MAX, 2.0)], [(0.0, -_F64_MAX), (1.0, _F64_MAX)],
                      (0.0, 0.0, 0.0), 1.0, 1.0, 0.0, "a range past f64's largest"),
        _th_cycle_row([(0.0, 0.0), (2.0 ** -1074, 1.0), (2.0 ** 1000, 2.0)], [(0.0, 0.0), (1.0, 1.0)],
                      (0.0, 0.0, 0.0), inf, 1.0, 0.0, "x_scale ∞: a place f64 underflows to 0 is ∞, not NaN; 0·∞ NaN"),
    ]
    for n, i, w, _ in P18_CIRCLE_TIES:
        rows.append(_th_network_row([300.0 + k % 7 for k in range(n)], [[0, i]], [1.0], (0.0, 5.0, 0.0),
                                    w * 2.0 ** -20, 2.0 ** -17,
                                    f"probe P18's circle near-tie as node {i} of {n}; its cross's ends 2^-17 away"))
    # Flux: a channel tie (|q| = a·M exactly, qy = 0) and, with qy = a·2^-30, |q| = a(1 + 2^-61) − …, just past it,
    # which f64 rounds onto the tie; each band, the midpoint's even neighbour on the side the tie rounds away from.
    lo_even, hi_even = 0.5 + 2.0 ** -25, 0.5 + 3 * 2.0 ** -25
    for band, (k, q0, m) in enumerate(((4, 0, lo_even), (-4, 2, hi_even), (4, -2, lo_even), (-4, 4, hi_even)), 1):
        a = (m - q0) / k
        rows.append(_th_flux_row(2, 1, [(a, 0.0), (a, a * 2.0 ** -30)], (1.0, 1.0), 1.0, 1.0,
                                 f"band {band}: the channel a midpoint (a tie), then just past it, which f64 drops"))
    big = 2.0 ** 80
    rows += [
        _th_flux_row(2, 1, [(0.0, 0.0), (1.0, 2.0 ** -30)], (3 * 2.0 ** -24, 1.0), 0.0, 1.0,
                     "the largest, so clamped: tip 3·2^-24 + (1 − 2^-61), just below a midpoint whose even neighbour "
                     "is above (a zero vector beside it draws nothing)"),
        _th_flux_row(2, 1, [(3.0, 4.0), (5.0, 2.0 ** -30)], (1.0, 1.0), math.nan, 1.0,
                     "the largest of |q| = 5 and √(25 + 2^-60): the second, so the first is just unclamped"),
        _th_flux_row(3, 1, [(EPS32, 0.0), (EPS32 * (1 - 2.0 ** -53), 0.0), (3 * 2.0 ** -25, 4 * 2.0 ** -25)],
                     (1.0, 1.0), 1.0, 1.0, "|q| = f32::EPSILON (drawn), an ulp below (not), 5·2^-25 (drawn)"),
        _th_flux_row(2, 1, [(1.0, 0.0), (0.0, 2e-10)], (1.0, 1.0), 1e-10, 1.0,
                     "a stored maximum below f32::EPSILON, which floors it"),
        _th_flux_row(2, 1, [(1e300, 1e300), (-3.0, 4.0)], (1.0, 1.0), math.inf, 2.0,
                     "|q| = √2·10^300, finite (Rust's f32 skips it): the largest, past the fast path's range"),
        _th_flux_row(2, 1, [(1e300, -1e300), (1e-300, 1e-300)], (2.0 ** -300, 2.0 ** 300), 1e300, 0.5,
                     "magnitudes past the fast path's range both ways, spacings too"),
        _th_flux_row(2, 2, [(0.0, 3.0), (-0.0, -3.0), (4.0, -0.0), (-4.0, 0.0)], (-1.0, -0.0), 4.0, -0.0,
                     "zero components, spacings −1 and −0, scale −0: every term a zero; IEEE 754's signs"),
        _th_flux_row(2, 2, [(1.0, 2.0), (3.0, -1.0), (-2.0, 0.5), (0.25, 0.0)], (math.inf, 0.75), 4.0, 1.0,
                     "dx ∞: x a NaN at ix = 0 and ∞ past it; z exact"),
        _th_flux_row(2, 1, [(1.0, 2.0), (0.0, -1.0)], (1.0, 1.0), 4.0, math.inf,
                     "scale ∞: tips ±∞, and 0·∞ NaN where a component is zero"),
        _th_flux_row(2, 1, [(big, big * 2.0 ** -40), (big * 3, 1.0)], (2.0 ** -24, 1.0), 0.0, 1.5,
                     "2^80-sized vectors: the measured largest, and a tip 2^-24 + 1.5·(1 − 2^-81)"),
        _th_flux_row(1, 1, [(0.0, float.fromhex("0x1.4000065400007p-2"))], (1.0, 1.0), 1.0, 1.0,
                     "an arm's z qy·(1 − 0.2f32) by an f32 midpoint, which Rust's order in f64 rounds past"),
        _th_flux_row(1, 1, [(float.fromhex("0x1.bb67ae8584cabp+0"), 1.0)], (1.0, 1.0), math.nan, 3 * 2.0 ** -149,
                     "scale 3·2^-149: the tip's z just below ½·scale, a midpoint of f32's subnormals f64 rounds onto"),
        _th_flux_row(2, 1, [(0.0, 0.0), (7.0, 24.0)], (-7 / 32, 1.0), 32.0, 1.0,
                     "tip −7/32 + 7·1/32 exactly 0 (+0), where Rust's order in f64 reaches 2.8·10^-17"),
        _th_flux_row(2, 1, [(1.0, 0.0), (1.5e308, -1.5e308)], (1.0, 1.0), 1.0, 1.0,
                     "|q| past f64's range (its f64 ∞) under a stored largest of 1: clamped, its direction (1, −1)/√2"),
        _th_flux_row(3, 1, [(1.5e308, 1.5e308), (1.5e308, 0.0), (1e300, 1.0)], (1.0, 1.0), math.nan, 1.0,
                     "the largest |q| ≈ 2.1·10^308 past f64's range (its f64 ∞): the others' t 0.71 and 5·10^-9, not 0"),
    ]
    rows += [
        _th_network_row([1.0, 2.0, 3.0, 4.0], [[0, 1], [2, 3]], [1.0, 1.0], (-2.0, 0.0, -0.0), 2.0, 0.0,
                        "exact cos and sin (Niven): node 0's x −2 + 2 cancels to +0, z −0 + 2·(+0) is +0"),
        _th_network_row([-0.0, 0.0, 1.0, 2.0], [[0, 1]], [1.0], (-0.0, -0.0, -0.0), -0.0, -0.0,
                        "zeros: node 0 at (−0, −0, −0), its raised x −0 + 0 = +0, its cross's x −0 − (−0) = +0"),
        _th_network_row([5.0] * 6, [[0, 1], [4, 5]], [2.0, 2.0], (1.0, 0.0, 0.0), 2.0 ** -23, 2.0 ** -23,
                        "cos 60° = ½: x = 1 + 2^-24, a midpoint (ties to even), and the cross's 1 + 3·2^-24"),
        _th_network_row([5.0] * 6, [], [], (1.0 + 2.0 ** -23, 0.0, 0.0), 2.0 ** -23, 2.0 ** -80,
                        "cos 60° = ½ puts x on a midpoint; the cross's x − 2^-80 lies just below it, which f64 drops"),
        _th_network_row([1.0, 2.0, 3.0, 4.0], [[0, 1]], [1.0], (0.0, 0.0, 0.0), math.inf, 1.0,
                        "radius ∞: cos 90° is exactly 0, so ∞·0 is NaN (Rust's f32 cosine, −4.4·10^-8, gives −∞)"),
        _th_network_row([math.nan, -0.0, 0.0, math.inf], [[0, 1], [1, 2], [2, 3]], [0.0, 1.0, math.nan], (0.0, 0.0, 0.0),
                        1.0, 0.25, "temperatures NaN (skipped by the min and max), −0, +0 and ∞; a NaN conductance"),
        _th_network_row([1.0, 1.0 + 2.0 ** -52], [[0, 1], [1, 0], [0, 0]], [3.0, 1.5 + 2.0 ** -52, 1.5],
                        (0.0, 0.0, 0.0), 1.0, 0.25,
                        "a range of f64::EPSILON exactly; conductances max/2 + an ulp (a second line) and max/2 (none)"),
    ]
    return rows


def check_thermo():
    """Re-derives every `thermo` and `thermo_render` row (class A); returns the rows that differ."""
    bad = rederive_module("thermo", "each heat-map colour and default at its exact value "
                          "(scripts/oracle/validate.py's m5_core_reference)", m5_core_reference,
                          m5_heat_extra("thermo", "thermal_heat_map"))
    if os.path.exists(os.path.join(GOLDEN, "thermo_render.tsv")):
        bad += rederive_module("thermo_render", "each output at its exact value rounded once "
                               "(scripts/oracle/validate.py's thermo_render_reference: ushma's values exact, the casts, "
                               "the f32 steps and soorat's sub-calls the functions' own steps, 2π exact)",
                               thermo_render_reference, thermo_render_extra())
    return bad


# ── em (2.2.0, D7) ───────────────────────────────────────────────────────────────────────────────────────────────
# bijli's values are inputs (f64; a charge's f32), the casts, the f32 steps and soorat's sub-calls the functions' own
# steps, π exact; each output is its exact value rounded once. The simulation's (x, y, z) is drawn at (x, z, y) (ADR 0002
# #12). Slices: a cell's edges origin + (i ∓ ½)·spacing (_th_edges), its colour of |v| or v over the slice's largest. Field
# lines: the points narrowed, a piece's colour of the exact magnitude/largest. Charges: circle_ref with the radius
# magnitude · size_scale exact. The balloon and the arrows: below.

_EM_TIE = 320                                            # digits past which a value is taken to be the tie it is at


def em_round(val, zero_neg=False):
    """RN32 of the real number val(digits) → (Fraction, error), its digits raised until both ends round alike; at _EM_TIE
    digits the midpoint, or the zero, between them is taken to be the value (−0 when zero_neg)."""
    digits = 40
    while True:
        v, e = val(digits)
        if e == 0:
            return _rn32_q(v) if v != 0 else (-0.0 if zero_neg else 0.0)
        lo, hi = v - e, v + e
        if lo > 0 or hi < 0:
            a, b = _rn32_q(lo), _rn32_q(hi)
            if bits(a) == bits(b):
                return a
            if digits >= _EM_TIE:
                return a if bits(a) & 1 == 0 else b
        elif digits >= _EM_TIE:
            return -0.0 if zero_neg else 0.0
        digits *= 2


def em_product(factors, digits):
    """Π of factors, each a Fraction or (t, which) for sin (0) or cos (1) of 2πt, as (value, error)."""
    v, top = _Q(1), _Q(1)
    for f in factors:
        if isinstance(f, tuple):
            x = _trig_exact(*f)
            if x is None:
                s, c, e = _sc2pi(f[0], digits)
                x = s if f[1] == 0 else c
            else:
                e = _Q(0)
        else:
            x, e = f, _Q(0)
        v *= x
        top *= abs(x) + e
    return v, top - abs(v)


def em_sum(terms, digits):
    """Σ of products (em_product's factor lists) as (value, error)."""
    parts = [em_product(t, digits) for t in terms]
    return sum(p[0] for p in parts), sum(p[1] for p in parts)


def em_nearest(angles, j, lon):
    """The index of the finite angle nearest 2πj/lon round the circle, the first of equally near ones, or None."""
    best = None
    fin = [abs(a) for a in angles if math.isfinite(a)]
    if not fin:
        return None
    digits = _EM_TIE + 60 + max(0, int(math.log10(max(fin))) if max(fin) > 1 else 0)
    two_pi = 2 * _Q(_dec_pi_at(digits))
    phi = two_pi * _Q(j, lon)
    near = _Q(1, 10 ** (_EM_TIE + 20))                      # below any difference of two f64
    dist = {}
    for i, a in enumerate(angles):
        if not math.isfinite(a):
            continue
        if a not in dist:
            d = (_Q(a) - phi) % two_pi
            dist[a] = min(d, two_pi - d)
        if best is None or dist[a] < dist[angles[best]] - near:
            best = i
    return best


def em_heat(gain, ti):
    """The heat map of T = gain · sin(2π·ti), gain a Fraction in [0, 1]."""
    s = _trig_exact(ti, 0)
    if gain == 0 or s is not None:
        return heat_exact((gain * (s or 0), 0))
    q = None
    for digits in (60, _EM_TIE):
        t4, e = em_product([4 * gain, (ti, 0)], digits)
        q = round(t4)
        if abs(t4 - q) > e:
            break
    else:
        return heat_exact((_Q(q, 4), 0))                 # on a band's edge
    band = math.floor(t4)
    up = lambda c: em_round(lambda d: em_sum([[4 * gain, (ti, 0)], [_Q(-c)]], d))
    down = lambda c: em_round(lambda d: em_sum([[-4 * gain, (ti, 0)], [_Q(c)]], d))
    return [[0.0, up(0), 1.0, 1.0], [0.0, 1.0, down(2), 1.0], [up(2), 1.0, 0.0, 1.0], [1.0, down(4), 0.0, 1.0]][band]


def em_balloon_exact(angles, gains, max_gain, center, base, scale, lat, lon):
    """radiation_pattern_to_mesh: vertex (i, j) at θ = π·i/lat and φ = 2π·j/lon is center + d·(base + g·sin θ·scale), d =
    (sin θ cos φ, cos θ, sin θ sin φ), g the nearest angle's gain over the largest, 0 to 1. A coordinate is c + D·base +
    D·sin θ·g·scale, evaluated to as many digits as its rounding takes."""
    if lat < 2 or lon < 3 or not angles:
        return [], []
    lat, lon = min(lat, 1024), min(lon, 1024)
    top = max_gain
    if not (math.isfinite(top) and top > 0):
        fin = [g for g in gains if math.isfinite(g)]
        top = max(fin) if fin and max(fin) > 0 else 1.0
    col = []
    for j in range(lon + 1):
        k = em_nearest(angles, j, lon)
        g = gains[k] if k is not None and k < len(gains) and math.isfinite(gains[k]) else 0.0
        col.append(min(max(_Q(g) / _Q(top), _Q(0)), _Q(1)))
    vs = []
    for i in range(lat + 1):
        ti = _Q(i, 2 * lat)
        for j in range(lon + 1):
            tj, g = _Q(j, lon), col[j]
            nrm = [_prod_ref(_Q(1), _bl_factors(ti, tj, k)) for k in range(3)]
            pos = []
            for k in range(3):
                fs = _bl_factors(ti, tj, k)
                d40 = em_product(fs, 40)[0]
                ex = [_trig_exact(*f) for f in fs]
                dneg = _bl_zero_sign(ti, tj, k) if any(e == 0 for e in ex) else (1 if d40 < 0 else 0)
                dzero = any(e == 0 for e in ex)
                s40 = em_product([(ti, 0)], 40)[0]
                c = center[k]
                if not _finite(c, base, scale):          # IEEE 754 on stand-ins of the factors' signs
                    ds = (-1.0 if dneg else 1.0) * (0.0 if dzero else 1.0)
                    pos.append(r32(c + ds * (base + (0.0 if g * s40 == 0 else 1.0) * scale)))
                    continue
                if dzero or (base == 0 and (scale == 0 or g * s40 == 0)):      # a zero radius or direction: exact zeros
                    r = _zadd(_z(base), _zmul(_z(scale), (g * _Q(s40), 0)))
                    pos.append(_out(_zadd(_z(c), (_Q(0), dneg ^ r[1]))))
                    continue
                zn = dneg == 1 and c == 0 and math.copysign(1.0, c) < 0
                pos.append(em_round(lambda d: em_sum([[_Q(c)], fs + [_Q(base)], fs + [(ti, 0), g * _Q(scale)]], d), zn))
            vs.append(vtx(pos, nrm, (_rn32_q(_Q(j, lon)), _rn32_q(_Q(i, lat))), em_heat(g, ti)))
    return vs, lattice(lat, lon)


def em_basis_f64(n, refx):
    """normal_to_basis in f64, in its order: for the signs of its zeros."""
    f = (1.0, 0.0, 0.0) if refx else (0.0, 1.0, 0.0)

    def cross_unit(a, b):
        c = [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
        ln = math.sqrt(c[0] * c[0] + c[1] * c[1] + c[2] * c[2])
        return [x / ln for x in c]
    r = cross_unit(n, f)
    return r, cross_unit(r, n)


def em_arrows_exact(dims, vecs, org, sp, mm, scale):
    """vector_field_to_arrows, from the definition: u = v/|v|, length t·scale with t = min(|v|/largest, 1), the head h =
    0.2f32 of it: back = tip − u·head, its ends back ± right·head and back + up·head, right = u × ref and up = right × u
    normalized (ref +Y, or +X where |u.y| ≥ 0.99f32). Each coordinate is a rational plus k/√s terms (squares of lengths
    under the roots), rounded once by exact signs (_sgn_rad)."""
    nx, ny, nz = dims
    n = nx * ny * nz
    if n == 0 or n > len(vecs):
        return []
    norm = lambda v: sum(_Q(x) ** 2 for x in v)
    dot = lambda a, b: sum(x * y for x, y in zip(a, b))
    cross = lambda a, b: [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
    if math.isfinite(mm) and mm > 0:
        M2 = _Q(mm) ** 2
    else:
        fin = [norm(v) for v in vecs[:n] if _finite(*v)]
        M2 = max(fin) if fin else _Q(0)
    M2 = max(M2, _Q(EPS32) ** 2)
    h, S = _Q(F32_0_2), scale
    out = []
    o = [org[0], org[2], org[1]]
    for iz in range(nz):
        for iy in range(ny):
            for ix in range(nx):
                raw = vecs[(iz * ny + iy) * nx + ix]
                if not _finite(*raw):
                    continue
                v = [raw[0], raw[2], raw[1]]
                q = [_Q(x) for x in v]
                N = norm(v)
                if N < _Q(EPS32) ** 2:
                    continue
                t2 = min(N / M2, _Q(1))                   # t²
                col = _fl_heat(N / M2, N >= M2)
                refx = q[1] ** 2 >= _Q_0_99 ** 2 * N
                r = cross(q, [_Q(1), _Q(0), _Q(0)] if refx else [_Q(0), _Q(1), _Q(0)])
                w = cross(r, q)
                k = [ix, iz, iy]
                big = max(abs(x) for x in v)
                m, e = math.frexp(big)
                uf = [math.ldexp(x, -e) for x in v]
                ln = math.sqrt(sum(x * x for x in uf))
                uf = [x / ln for x in uf]
                rf, wf = em_basis_f64(uf, refx)
                pts = [[], [], [], [], []]
                for a in range(3):
                    basef = o[a] + k[a] * sp
                    tf = 1.0 * S                          # stands for the length: its sign, zero or infinity
                    hf = tf * F32_0_2
                    chain = [basef, basef + uf[a] * tf]
                    bk = chain[1] - uf[a] * hf
                    chain += [bk + rf[a] * hf, bk - rf[a] * hf, bk + wf[a] * hf]
                    if not _finite(o[a], sp, S):
                        for p, x in zip(pts, chain):
                            p.append(r32(x))
                        continue
                    B, sq = _Q(o[a]) + k[a] * _Q(sp), _Q(S)
                    pts[0].append(_rn32_q(B) if B != 0 else r32(basef if (o[a] == 0 and k[a] * sp == 0) else 0.0))
                    still = o[a] == 0 and k[a] * sp == 0
                    # u·len = v·S·√(t²/N); a head term q̂·h·S·t = q·h·S·√(t²/|q|²)
                    along = lambda f: (q[a] * sq * f * t2 / N, t2 / N) if q[a] * sq != 0 else None
                    side = lambda x, f: (x[a] * sq * f * t2 / dot(x, x), t2 / dot(x, x)) if x[a] * sq != 0 else None
                    for z, terms in enumerate(([along(1)], [along(1 - h), side(r, h)], [along(1 - h), side(r, -h)],
                                               [along(1 - h), side(w, h)]), 1):
                        terms = [x for x in terms if x is not None]
                        if not terms:
                            pts[z].append(_rn32_q(B) if B != 0 else r32(chain[z] if still else 0.0))
                            continue
                        pts[z].append(_rn32_by_sign(lambda mid: _sgn_rad(B - mid, terms)))
                for a, b in ((0, 1), (1, 2), (1, 3), (1, 4)):
                    out += pts[a] + col + pts[b] + col
    return out


def em_slice_exact(nx, ny, cells, org, sp, y, mode, alpha):
    """A layer's heatmap: Magnitude the heat map of |v|/largest, Signed signed_exact of v/largest (signed_t_z)."""
    fin = [v for v in cells if math.isfinite(v)]
    mn, mx = (min(fin), max(fin)) if fin else (0.0, 0.0)
    vs, idx = [], []
    for iy in range(ny):
        z0, z1 = _th_edges(org[1], iy, sp)
        v0, v1 = _rn32_q(_Q(iy, ny)), _rn32_q(_Q(iy + 1, ny))
        for ix in range(nx):
            v = cells[iy * nx + ix]
            col = (signed_exact(signed_t_z(v, mn, mx)) if mode == 1 else heat_exact(signed_t_z(abs(v), mn, mx))[0:3])
            x0, x1 = _th_edges(org[0], ix, sp)
            u0, u1 = _rn32_q(_Q(ix, nx)), _rn32_q(_Q(ix + 1, nx))
            b = len(vs)
            for pos, uv in (((x0, y, z0), (u0, v0)), ((x1, y, z0), (u1, v0)), ((x1, y, z1), (u1, v1)),
                            ((x0, y, z1), (u0, v1))):
                vs.append(list(pos) + [0.0, 1.0, 0.0] + list(uv) + list(col) + [alpha])
            idx += [b + i for i in (0, 3, 2, 0, 2, 1)]
    return vs, idx


def em_lines_exact(lines):
    """field_lines_to_lines: each piece in the heat map of its first point's magnitude over the largest finite one."""
    fin = [m for _, ms in lines for m in ms if math.isfinite(m)]
    top = max(fin) if fin and max(fin) > 0 else None
    out = []
    for pts, ms in lines:
        p32 = [[r32(p[0]), r32(p[2]), r32(p[1])] for p in pts]
        for k in range(len(pts) - 1):
            if not _finite(*p32[k], *p32[k + 1]):
                continue
            m = ms[k] if k < len(ms) else 0.0
            if top is None:
                t = 0.0
            else:
                t = _zdiv(_z(m), (_Q(top), 0)) if math.isfinite(m) else m
            col = heat_exact(t)
            out += p32[k] + col + p32[k + 1] + col
    return out


def em_charges_exact(charges, scale, segments):
    """charges_to_lines: a wire sphere each, red or (0.2, 0.3, 1), radius magnitude · scale exactly, at least 0.01f32."""
    out = []
    n = min(max(segments, 4), 1024)
    for x, y, z, q, m in charges:
        r = m * scale                                     # exact in f64: two f32
        r = r if r > r32(0.01) else r32(0.01)
        col = [1.0, 0.0, 0.0, 1.0] if q >= 0 else [r32(0.2), r32(0.3), 1.0, 1.0]
        out += circle_ref((x, z, y), r, n, col, True)
    return out


def em_render_reference(fn, ins, outs):
    """The correct outputs of one `em_render` row (ADR 0003), as a fresh token list."""
    rd = Rd(ins)
    if fn == "field_slice_2d_to_mesh":
        nx, ny = rd.i(), rd.i()
        vals = rd.fs()
        org, sp, y, mode, alpha = [rd.f(), rd.f()], rd.f(), rd.g(), rd.i(), rd.g()
        if nx * ny == 0 or nx * ny > len(vals):
            return seq_tokens([], [])
        vs, idx = em_slice_exact(nx, ny, vals[:nx * ny], org, sp, y, mode, alpha)
        return seq_tokens(flat(vs), idx)
    if fn == "field_slice_3d_to_mesh":
        nx, ny, nz = rd.i(), rd.i(), rd.i()
        vals = rd.fs()
        org, sp = [rd.f(), rd.f(), rd.f()], rd.f()
        z, y, mode, alpha = rd.i(), rd.g(), rd.i(), rd.g()
        if nx * ny * nz == 0 or nx * ny * nz > len(vals) or not 0 <= z < nz:
            return seq_tokens([], [])
        vs, idx = em_slice_exact(nx, ny, vals[z * nx * ny:(z + 1) * nx * ny], org, sp, y, mode, alpha)
        return seq_tokens(flat(vs), idx)
    if fn == "field_lines_to_lines":
        lines = []
        for _ in range(rd.i()):
            p = rd.fs()
            lines.append(([p[k:k + 3] for k in range(0, len(p), 3)], rd.fs()))
        return seq_tokens(em_lines_exact(lines))
    if fn == "charges_to_lines":
        c = rd.gs()
        return seq_tokens(em_charges_exact([c[k:k + 5] for k in range(0, len(c), 5)], rd.g(), rd.i()))
    if fn == "radiation_pattern_to_mesh":
        vs, idx = em_balloon_exact(rd.fs(), rd.fs(), rd.f(), rd.gs(), rd.g(), rd.g(), rd.i(), rd.i())
        return seq_tokens(flat(vs), idx)
    if fn == "vector_field_to_arrows":
        dims = [rd.i(), rd.i(), rd.i()]
        v = rd.fs()
        vecs = [v[k:k + 3] for k in range(0, len(v), 3)]
        return seq_tokens(em_arrows_exact(dims, vecs, [rd.f(), rd.f(), rd.f()], rd.f(), rd.f(), rd.g()))
    raise KeyError(fn)


def _em_slice_row(dims, vals, org, sp, what, z=0, y=0.0, mode=0, alpha=1.0):
    toks = [f"i:{d}" for d in dims] + [f"v:{len(vals)}"] + [_f64t(v) for v in vals] + [_f64t(x) for x in org] + [_f64t(sp)]
    toks += ([f"i:{z}"] if len(dims) == 3 else []) + [_gt(y), f"i:{mode}", _gt(alpha)]
    return (f"field_slice_{len(dims)}d_to_mesh", " ".join(toks), "v:0 v:0", f"{EMITTED}{what}")


def _em_lines_row(lines, what):
    toks = [f"i:{len(lines)}"]
    for pts, ms in lines:
        toks += [f"v:{3 * len(pts)}"] + [_f64t(c) for p in pts for c in p] + [f"v:{len(ms)}"] + [_f64t(m) for m in ms]
    return ("field_lines_to_lines", " ".join(toks), "v:0", f"{EMITTED}{what}")


def _em_charges_row(charges, scale, segments, what):
    toks = [f"v:{5 * len(charges)}"] + [_gt(r32(c)) for q in charges for c in q] + [_gt(r32(scale)), f"i:{segments}"]
    return ("charges_to_lines", " ".join(toks), "v:0", f"{EMITTED}{what}")


def _em_balloon_row(angles, gains, top, what, center=(0.0, 0.0, 0.0), base=1.0, scale=1.0, lat=4, lon=8):
    toks = [f"v:{len(angles)}"] + [_f64t(a) for a in angles] + [f"v:{len(gains)}"] + [_f64t(g) for g in gains]
    toks += [_f64t(top), "v:3"] + [_gt(r32(c)) for c in center] + [_gt(r32(base)), _gt(r32(scale)), f"i:{lat}", f"i:{lon}"]
    return ("radiation_pattern_to_mesh", " ".join(toks), "v:0 v:0", f"{EMITTED}{what}")


def _em_arrows_row(dims, vecs, what, org=(0.0, 0.0, 0.0), sp=1.0, mm=0.0, scale=1.0):
    toks = [f"i:{d}" for d in dims] + [f"v:{3 * len(vecs)}"] + [_f64t(c) for v in vecs for c in v]
    toks += [_f64t(x) for x in org] + [_f64t(sp), _f64t(mm), _gt(r32(scale))]
    return ("vector_field_to_arrows", " ".join(toks), "v:0", f"{EMITTED}{what}")


def em_render_extra():
    """The `em_render` rows (all emitted, ADR 0003: the module is new at 2.2.0): the inputs of Rust's tests, seeded
    spreads, and hand-built ties, zeros, limits and extremes."""
    nan, inf, pi = math.nan, math.inf, math.pi
    nz = -0.0
    rng = random.Random(0xE3)
    u = lambda a=1.0: rng.uniform(-a, a)
    rows = [
        _em_slice_row([2, 2], [nan, -1.0, inf, 1.0], (0.0, 0.0), 1.0, "Rust's field_slice_winding_and_non_finite"),
        _em_slice_row([2, 2], [nan, -1.0, inf, 1.0], (0.0, 0.0), 1.0, "the same, Signed", mode=1),
        _em_slice_row([2, 1], [-1.0, 1.0], (0.0, 0.0), 1.0, "Rust's magnitude_mode_uses_absolute_value"),
        _em_slice_row([0, 0], [], (0.0, 0.0), 1.0, "Rust's field_slice_2d_empty"),
        _em_slice_row([3, 3], [0.0, 0.5, 0.3, 1.0], (0.0, 0.0), 1.0, "Rust's field_slice_2d_mismatched_dimensions"),
        _em_slice_row([2, 2], [-1.0, 0.0, 0.0, 1.0], (0.0, 0.0), 0.5, "Rust's field_slice_2d_signed_mode", y=1.0, mode=1),
        _em_slice_row([3, 2], [0.25, 0.5, 0.75, 1.0, -0.25, -0.75], (-1.5, 2.25), 0.1, "the bands' edges", alpha=0.5),
        _em_slice_row([4, 1], [nz, 1e-300, -1e-300, 1.0], (0.0, 0.0), 1.0, "−0, and values that round to ±0", mode=1),
        _em_slice_row([4, 1], [nz, 1e-300, -1e-300, 1.0], (0.0, 0.0), 1.0, "−0 and tiny values by magnitude"),
        _em_slice_row([2, 1], [1e-17, -2e-17], (0.0, 0.0), 1.0, "a largest below f64::EPSILON: no colour"),
        _em_slice_row([3, 1], [1.7e308, -1.7e308, 1e300], (1e308, -1e308), 1e307, "at the end of f64's range", mode=1),
        _em_slice_row([2, 2], [1.0, 2.0, 3.0, 4.0], (nan, 0.0), inf, "an origin that is NaN, an infinite spacing"),
        _em_slice_row([2, 2, 2], [0.0] * 8, (0.0, 0.0, 0.0), 1.0, "Rust's field_slice_3d_basic"),
        _em_slice_row([2, 2, 2], [1.0] * 8, (0.0, 0.0, 0.0), 1.0, "Rust's field_slice_3d_out_of_bounds", z=5),
        _em_slice_row([2, 2, 2], [1.0] * 7, (0.0, 0.0, 0.0), 1.0, "a value short", z=1),
        _em_slice_row([3, 2, 3], [float(k) for k in range(18)], (0.5, -0.5, 9.0), 0.25,
                      "layer 1 of 3, normalized over itself, at y_pos whatever its own height", z=1, y=3.0),
    ]
    for mode in (0, 1):
        for _ in range(4):
            nx, ny = rng.randrange(1, 7), rng.randrange(1, 7)
            rows.append(_em_slice_row([nx, ny], [u(3.0) for _ in range(nx * ny)], (u(9.0), u(9.0)), abs(u()), "seeded",
                                      y=r32(u()), mode=mode))
        rows.append(_em_slice_row([4, 3, 2], [u(1e-9) for _ in range(24)], (u(9.0), u(9.0), u(9.0)), 0.125,
                                  "seeded, a weak field", z=mode, mode=mode))
    line = lambda m: ([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]], [m, m])
    rows += [
        _em_lines_row([], "Rust's field_lines_empty"),
        _em_lines_row([line(1.0), line(10.0)], "Rust's field_lines_share_one_normalization"),
        _em_lines_row([([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [2.0, 0.5, 0.0]], [1.0, 0.8, 0.5])], "Rust's field_lines_single"),
        _em_lines_row([([[0.0, 0.0, 0.0]], [1.0])], "Rust's field_lines_too_short"),
        _em_lines_row([([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0], [7.0, 8.0, 9.0]], [0.5])], "fewer magnitudes than points"),
        _em_lines_row([([[1.0, 2.0, 3.0], [4.0, 5.0, nan], [7.0, 8.0, 9.0], [1e300, 0.0, 0.0], [1.0, 1.0, 1.0],
                         [0.1, 0.2, 0.3]], [1.0, 1.0, 1.0, 1.0, 0.25, 1.0])], "points that aren't finite in f32"),
        _em_lines_row([([[0.0, 0.0, float(k)] for k in range(9)], [nan, inf, -inf, -1.0, nz, 0.5, 1.0, 2.0])],
                      "magnitudes NaN, ±∞, negative and −0: the largest is 2"),
        _em_lines_row([([[0.0, 0.0, 0.0], [1.0, 1.0, 1.0]], [-1.0, -2.0]), ([], [])], "no magnitude above 0"),
        _em_lines_row([([[0.0, 0.0, 0.0], [1.0, 1.0, 1.0], [2.0, 1.0, 1.0]], [1e-20, 3e-20])], "a weak field, 10^-20"),
        _em_lines_row([([[0.0, 0.0, 0.0]] * 4, [5e-324, 1e-323, 2e-323])], "subnormal magnitudes: ¼ and ½ exactly"),
        _em_lines_row([([[0.0, 0.0, 0.0]] * 5, [1.7e308, 4.25e307, 8.5e307, 1.7e308])], "magnitudes past 10^307"),
        _em_lines_row([([[u(5.0) for _ in range(3)] for _ in range(20)], [abs(u(7.0)) for _ in range(20)]),
                       ([[u(5.0) for _ in range(3)] for _ in range(12)], [abs(u(2.0)) for _ in range(12)])], "seeded"),
    ]
    # Magnitudes whose heat-map channel lies within f64's reach of an f32 midpoint: 4t = mid(1 ± 2^-54).
    for top in (0.7, 3.0, 5.9e-3):
        ms = []
        for t in (_Q(1, 5), _Q(3, 10), _Q(3, 5), _Q(9, 10)):
            ch = _rn32_q(4 * t)
            mid = (_Q(ch) + _Q(_next32(ch, 1))) / 2
            f = float(mid / 4 * _Q(top))
            ms += [f, math.nextafter(f, 0.0), math.nextafter(f, 1.0)]
        rows.append(_em_lines_row([([[float(k), 0.0, 0.0] for k in range(len(ms) + 2)], ms + [top])],
                                  f"channels beside f32 midpoints, the largest {top}"))
    rows += [
        _em_charges_row([], 1.0, 4294967295, "Rust's charges_clamp_segments and charges_empty"),
        _em_charges_row([(0.0, 0.0, 0.0, 1.0, 1.0), (2.0, 0.0, 0.0, -1.0, 1.0)], 0.5, 8, "Rust's charges_positive_negative"),
        _em_charges_row([(1.0, 2.0, 3.0, 0.0, 0.1), (1.0, 2.0, 3.0, -0.0, 0.1), (4.0, 5.0, 6.0, nan, 0.3)], 0.1, 3,
                        "charges ±0 (red) and NaN (blue); 3 segments are 4; a radius of 0.1f32 · 0.1f32"),
        _em_charges_row([(0.0, 1.0, -1.0, 1.0, nan), (0.0, 1.0, -1.0, 1.0, 0.0), (0.0, 1.0, -1.0, 1.0, -5.0)], 1.0, 5,
                        "magnitudes NaN, 0 and negative: 0.01"),
        _em_charges_row([(0.0, 1.0, -1.0, -1.0, 3e38)], 1e10, 4, "a radius past f32's range: ∞, and the centre's own 0s"),
        _em_charges_row([(u(3.0), u(3.0), u(3.0), u(), abs(u())) for _ in range(5)], 0.37, 12, "seeded"),
    ]
    q4 = [0.0, pi / 2, pi, 3 * pi / 2]
    rows += [
        _em_balloon_row(q4, [0.0, 0.0, 0.0, 1.0], 1.0, "Rust's radiation_pattern_uses_azimuth_with_wraparound"),
        _em_balloon_row([0.0, 3.0], [4.0, 2.0], 0.0, "Rust's radiation_pattern_bad_max_gain_is_measured", lat=2, lon=3),
        _em_balloon_row([], [], 0.0, "Rust's radiation_pattern_empty", lon=6),
        _em_balloon_row([0.0, pi / 2, pi], [1.0, 0.5, 0.2], 1.0, "Rust's radiation_pattern_basic", base=0.5, scale=2.0,
                        lon=6),
        _em_balloon_row([0.0], [1.0], 1.0, "Rust's radiation_pattern_min_segments", lat=1, lon=2),
        _em_balloon_row([0.5, -0.5, 6.0], [1.0, 0.25, 0.5], 1.0, "φ = 0 as near to 0.5 as to −0.5: the first", lon=5),
        _em_balloon_row([-0.5, 0.5], [0.25, 1.0], 1.0, "the same two the other way round", lon=5),
        _em_balloon_row([pi + 0.25, pi - 0.25, -pi - 0.25, -pi + 0.25], [0.2, 0.4, 0.6, 0.8], 1.0,
                        "beside half a turn: near ties that π's rounding decides", lon=4),
        _em_balloon_row([1.0, -1.0], [0.3, 0.9], 1.0, "φ = 0 and half a turn, both as near to ±1", lon=8),
        _em_balloon_row([1e22, -1e22, 1e300, 5e-324], [0.1, 0.4, 0.7, 1.0], 1.0, "angles of many turns", lon=9),
        _em_balloon_row([1.5e308, 3.0], [1.0, 0.25], 1.0, "an angle past 2^1000", lat=2, lon=3),
        _em_balloon_row([9.7e-247, -3.9e-249, 5e-324, 1e-323], [0.2, 0.4, 0.6, 0.8], 1.0,
                        "angles next to 0, each at its own distance", lat=2, lon=3),
        _em_balloon_row([1e-323, 5e-324, -5e-324, 2.0], [0.2, 0.4, 0.6, 0.8], 1.0, "the smallest there are", lat=2, lon=3),
        _em_balloon_row([0.0, 2.0, 4.0], [2.0 ** -122 * (1 + 2.0 ** -24), 3 * 2.0 ** -152, 2.0 ** -140], 1.0,
                        "gains whose colour is next to none: ties in f32's smallest numbers", lat=2, lon=3),
        _em_balloon_row([0.0, 2.0, 4.0], [2.0 ** -122 * 1.2345678901, 7.7e-38, 1.1e-44], 0.7,
                        "gains as small, off the middle too", lat=4, lon=3),
        _em_balloon_row([pi, -pi], [0.25, 1.0], 1.0, "f64's π and −π, beside half a turn from φ = 0 and 2π: the first",
                        lat=2, lon=6),
        _em_balloon_row([0.0], [2.0 ** -126], 1.0, "sin 60° · sin 60° = ¾ of base is a midpoint, which next to no gain leaves",
                        base=1.0 + 3 * 2.0 ** -23, scale=2.0 ** -23, lat=3, lon=6),
        _em_balloon_row([nan, inf, 1.0, -inf], [9.0, 9.0, 0.5, 9.0], 1.0, "angles that aren't finite don't count"),
        _em_balloon_row([nan, inf], [1.0, 1.0], 1.0, "no finite angle: the bare sphere"),
        _em_balloon_row([0.0, 2.0, 4.0], [0.5, nan], inf, "a gain that is NaN, one that is missing, an infinite largest"),
        _em_balloon_row([0.0, 2.0, 4.0], [-1.0, -2.0, -3.0], nan, "no gain above 0"),
        _em_balloon_row([0.0, 2.0, 4.0], [5.0, 1e300, 1e-300], 2.0, "gains past the largest, and next to nothing"),
        _em_balloon_row(q4, [1.0, 0.25, 0.5, 0.75], 1.0, "sin² 45° = ½ exactly, and the bands' edges", lat=4),
        _em_balloon_row([0.0], [0.5], 1.0, "sin 45° · ½ and sin 30° · ½ = ¼", lat=12, lon=4),
        _em_balloon_row([0.0], [1.0], 1.0, "1 + 2^-24·sin² 45°·2 is a midpoint: ties to even", center=(0.0, 1.0, 0.0),
                        base=0.0, scale=2.0 ** -23, lat=4, lon=4),
        _em_balloon_row([0.0], [1.0], 1.0, "the radius −1 + sin θ: exactly 0 at the equator, from −0 too",
                        center=(-0.0, 0.0, -0.0), base=-1.0, scale=1.0, lat=4, lon=6),
        _em_balloon_row([0.0, 3.0], [1.0, 0.5], 1.0, "no radius at all, about −0", center=(-0.0, -0.0, -0.0), base=0.0,
                        scale=0.0, lat=3, lon=3),
        _em_balloon_row([0.0, 3.0], [1.0, 0.5], 1.0, "an infinite scale", center=(1.0, 2.0, 3.0), scale=inf, lat=3, lon=4),
        _em_balloon_row([0.0, 3.0], [1.0, 0.0], 1.0, "a NaN base, an infinite centre", center=(inf, 2.0, nan), base=nan,
                        lat=2, lon=4),
        _em_balloon_row([0.0, 3.0], [1.0, 0.5], 1.0, "an infinite centre", center=(inf, 2.0, -inf), lat=2, lon=4),
    ]
    for k in range(6):
        n = rng.randrange(2, 40)
        rows.append(_em_balloon_row([u(7.0) for _ in range(n)], [abs(u(4.0)) for _ in range(n)], [0.0, 4.0][k % 2],
                                    "seeded", center=(u(5.0), u(5.0), u(5.0)), base=abs(u()), scale=u(3.0),
                                    lat=rng.randrange(2, 9), lon=rng.randrange(3, 13)))
    rows.append(_em_balloon_row([2 * pi * k / 16 for k in range(16)], [abs(math.cos(2 * pi * k / 16)) for k in range(16)],
                                1.0, "a dipole's sixteen angles under 32 columns: every other one half way between two",
                                lat=6, lon=32))
    s2 = math.sqrt(2.0)
    rows += [
        _em_arrows_row([0, 0, 0], [], "Rust's vector_field_empty"),
        _em_arrows_row([1, 1, 1], [(100.0, 0.0, 0.0)], "Rust's arrows_bounded_when_max_magnitude_is_stale", scale=2.0),
        _em_arrows_row([2, 2, 1], [(1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), (1.0, 1.0, 0.0)],
                       "Rust's vector_field_basic", mm=s2),
        _em_arrows_row([2, 1, 1], [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0)], "Rust's vector_field_zero_vectors_skipped", mm=1.0),
        _em_arrows_row([3, 1, 1], [(nan, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, nan, 0.0)], "Rust's vector_field_nan_magnitude",
                       mm=1.0),
        _em_arrows_row([3, 3, 3], [(1.0, 0.0, 0.0)] * 26, "a vector short: nothing"),
        _em_arrows_row([2, 2, 2], [(float(k), 1.0, 2.0) for k in range(8)], "the grid's axes: z is the height",
                       org=(10.0, 20.0, 30.0), sp=0.5, scale=0.4),
        _em_arrows_row([1, 1, 1], [(1.0, 2.0, 2.0)], "|v| = 3: every root of the tip a rational", scale=3.0),
        _em_arrows_row([4, 1, 1], [(0.25, 0.0, 0.0), (0.5, 0.0, 0.0), (0.75, 0.0, 0.0), (1.0, 0.0, 0.0)], "the bands' edges"),
        _em_arrows_row([3, 1, 1], [(3.0, 0.0, 4.0), (0.0, 3.0, 4.0), (10.0, 0.0, 0.0)], "|v| half of the largest: exactly"),
        _em_arrows_row([2, 1, 1], [(2.0 ** -23, 0.0, 0.0), (math.nextafter(2.0 ** -23, 0.0), 0.0, 0.0)],
                       "f32::EPSILON long is drawn, an ulp shorter isn't"),
        _em_arrows_row([1, 1, 1], [(1e-8, 1e-8, 1e-8)], "shorter than that: nothing", mm=1e-8),
        _em_arrows_row([2, 1, 1], [(1.0, 1.0, 1.0), (math.nextafter(1.0, 0.0), 1.0, 1.0)],
                       "a stored largest of √3 rounded up: neither reaches it", mm=math.sqrt(3.0)),
        _em_arrows_row([3, 1, 1], [(1.0, 1.0, 1.0), (1.0, -1.0, 1.0), (-1.0, 1.0, math.nextafter(1.0, 2.0))],
                       "three lengths an ulp of f64 apart, or equal, the largest measured"),
        _em_arrows_row([2, 1, 1], [(1.0, 0.0, 0.0), (1.5e308, -1.5e308, 1.5e308)], "|v| past f64's range"),
        _em_arrows_row([2, 1, 1], [(1.0, 0.0, 0.0), (1e300, 1.0, 1e-300)], "components 600 orders apart"),
        _em_arrows_row([1, 1, 1], [(1.0, 0.0, 0.0)], "a stored largest of 1.7·10^308: next to no length", mm=1.7e308),
        _em_arrows_row([1, 1, 1], [(0.3, -0.7, 0.2)], "a scale of 0", scale=0.0, org=(-0.0, -0.0, -0.0), sp=-0.0),
        _em_arrows_row([1, 1, 1], [(-0.0, 0.0, 3.0)], "straight up, from −0", org=(-0.0, -0.0, -0.0)),
        _em_arrows_row([1, 1, 1], [(0.0, -0.0, -3.0)], "straight down, a negative scale", scale=-1.0),
        _em_arrows_row([2, 1, 1], [(1.0, 0.0, 0.0), (-1.0, 0.0, 0.0)], "tips exactly at 0", org=(-1.0, 0.0, 0.0), sp=2.0),
        _em_arrows_row([1, 1, 1], [(3.0, 4.0, 0.0)], "tip 1 + 2^-24·3/5·…: beside a midpoint", org=(1.0, 1.0, 1.0),
                       scale=2.0 ** -24 * 5 / 3, mm=5.0),
        _em_arrows_row([1, 1, 1], [(1.0, 0.0, 0.0)], "tip 1 + 2^-24, a midpoint exactly, the arms' beside others",
                       org=(1.0, 1.0, 1.0), scale=2.0 ** -24),
        _em_arrows_row([1, 1, 1], [(3.0, 0.0, 4.0)], "a midpoint of the origin's and an arrow of 10^-30",
                       org=(1.0 + 2.0 ** -24, 1.0 + 2.0 ** -24, 1.0 + 2.0 ** -24), scale=1e-30),
        _em_arrows_row([2, 1, 1], [(1.0, 1.0, 1.0)] * 2, "an infinite spacing", sp=inf),
        _em_arrows_row([1, 1, 1], [(1.0, 1.0, 0.0)], "an infinite scale, a NaN origin", scale=inf, org=(0.0, nan, 0.0)),
        _em_arrows_row([2, 1, 1], [(1.0, 1.0, 0.0)] * 2, "bases past f64's range that cancel", org=(-1.7e308, 0.0, 0.0),
                       sp=1.7e308),
    ]
    # Vectors about 8.1° from the vertical: |v.y| = 0.99f32·|v| exactly is (√(1 − c²), c, 0), irrational; beside it.
    c = float(_Q_0_99)
    s = math.sqrt(1.0 - c * c)
    near = [(s, 0.0, c), (math.nextafter(s, 0.0), 0.0, c), (math.nextafter(s, 1.0), 0.0, c), (0.0, s, -c)]
    rows.append(_em_arrows_row([4, 1, 1], near, "beside the angle where the head's reference axis changes"))
    for k in range(10):
        d = [rng.randrange(1, 4) for _ in range(3)]
        n = d[0] * d[1] * d[2]
        big = 10.0 ** rng.randrange(-5, 6)
        vecs = [(u(big), u(big), u(big)) for _ in range(n)]
        top = max(math.sqrt(sum(x * x for x in v)) for v in vecs)
        rows.append(_em_arrows_row(d, vecs, "seeded", org=(u(9.0), u(9.0), u(9.0)), sp=abs(u()), mm=[0.0, top, top / 2][k % 3],
                                   scale=u(2.0)))
    return rows


def check_em():
    """Re-derives every `em` and `em_render` row (class A); returns the rows that differ."""
    bad = rederive_module("em", "each heat-map colour and default at its exact value "
                          "(scripts/oracle/validate.py's m5_core_reference)", m5_core_reference,
                          [("EmVisParams::default", "-", "e:x", f"{EMITTED}the defaults")] + m5_heat_extra("em", "em_heat_map"))
    bad += rederive_module("em_render", "each output at its exact value rounded once "
                           "(scripts/oracle/validate.py's em_render_reference: bijli's values exact, the casts, the f32 "
                           "steps and soorat's sub-calls the functions' own steps, 2π exact)",
                           em_render_reference, em_render_extra())
    return bad


# ── fluid (M5 part d) ─────────────────────────────────────────────────────────────────────────────────────────────

def particle_color(p, mode, base, mv, md, mp, f32):
    """`particle_color`: the base colour, or the heat map of speed, density or pressure over its floored maximum.
    Rust divides the narrowed speed in f32 (f32 true); otherwise the ratio is f64, narrowed once."""
    _pos, vel, d, pr = p
    if mode == 0:
        return list(base)
    if mode == 1:
        sp = math.sqrt((vel[0] * vel[0] + vel[1] * vel[1]) + vel[2] * vel[2])
        mvf = fmax(mv, F32_0_001)
        t = r32(r32(sp) / mvf) if f32 else r32(sp / mvf)
    elif mode == 2:
        t = r32(d / fmax(md, 0.001))
    else:
        t = r32(pr / fmax(mp, 0.001))
    return heat_map(t)


def quads_ref(parts, size, mode, base, mv, md, mp, f32):
    q = _q(f32)
    hs = r32(size * 0.5)
    vs, idx = [], []
    for k, p in enumerate(parts):
        x, y, z = [r32(c) for c in p[0]] if f32 else p[0]
        col = particle_color(p, mode, base, mv, md, mp, f32)
        for (px, pz), uv in (((q(x - hs), q(z - hs)), (0.0, 0.0)), ((q(x + hs), q(z - hs)), (1.0, 0.0)),
                             ((q(x + hs), q(z + hs)), (1.0, 1.0)), ((q(x - hs), q(z + hs)), (0.0, 1.0))):
            vs.append(vtx((px, y, pz), (0.0, 1.0, 0.0), uv, col))
        idx += [4 * k + i for i in (0, 3, 2, 0, 2, 1)]
    return vs, idx


def boards_ref(parts, size, rv, uv, mode, base, mv, md, mp, f32):
    q = _q(f32)
    hs = r32(size * 0.5)
    rr, uu = [q(c * hs) for c in rv], [q(c * hs) for c in uv]
    n = [q(q(rv[1] * uv[2]) - q(rv[2] * uv[1])), q(q(rv[2] * uv[0]) - q(rv[0] * uv[2])),
         q(q(rv[0] * uv[1]) - q(rv[1] * uv[0]))]
    vs, idx = [], []
    for k, p in enumerate(parts):
        pos = [r32(c) for c in p[0]] if f32 else p[0]
        col = particle_color(p, mode, base, mv, md, mp, f32)
        for (a, b), tc in (((-1, -1), (0.0, 0.0)), ((1, -1), (1.0, 0.0)), ((1, 1), (1.0, 1.0)), ((-1, 1), (0.0, 1.0))):
            vs.append(vtx([q(q(pos[i] + a * rr[i]) + b * uu[i]) for i in range(3)], n, tc, col))
        idx += [4 * k + i for i in (0, 1, 2, 2, 3, 0)]
    return vs, idx


MAX_QUADS_N = (2 ** 32 - 1) // 4                         # viz::MAX_QUADS


# ── fluid_render: the correctness reference (ADR 0003) ─────────────────────────────────────────────────────────
# - pravash's FluidParticle fields and ShallowWater values are inputs (f64); `as f32` casts and soorat's sub-calls
#   (the heat map, heightfield_mesh) are the functions' own steps, so each output is its exact value rounded once.
# - speed() is pravash's typed result: its correct value |v| rounded once to f64 (ADR 0003's dependency rule).
# - A particle's colour is the heat map of the exact t (speed / max(max_velocity, 0.001f32), density or pressure over
#   max(max_*, 0.001)): each channel 4t, 2 − 4t, 4t − 2 or 4 − 4t rounded once (t exact, clamped to [0, 1] keeping a
#   −0, NaN → 0).
# - quads: x ± size/2, the f32 y, z ± size/2; billboards: pos ± right·size/2 ± up·size/2 in Rust's order (the zeros'
#   signs) and the normal right × up, each rounded once. A non-finite input: Rust's operations in f64, exact there.
# - shallow_water_to_mesh: the guard on the exact dx (finite and positive), the origin −(nx − 1)·dx·0.5, the heights
#   h·y_scale exactly (a non-finite one +0) through _hf_core: positions, normals and UVs exact, rounded once.

def _rn64_sqrt(q):
    """√q (a Fraction ≥ 0) rounded once to f64 (ties to even; subnormals; ∞ past f64's range)."""
    if q == 0:
        return 0.0
    n, d = q.numerator, q.denominator
    et = n.bit_length() - d.bit_length()
    if (n if et >= 0 else n << -et) < (d << et if et >= 0 else d):
        et -= 1
    qe = max(et >> 1, -1022) - 52
    s = q / (_Q(4) ** qe)
    k = math.isqrt(s.numerator // s.denominator)
    lhs, rhs = 4 * s, (2 * k + 1) ** 2
    if lhs > rhs or (lhs == rhs and k & 1):
        k += 1
    mag = _Q(k) * (_Q(2) ** qe)
    if mag >= 2 ** 1024:
        return math.inf
    return float(mag)


def fl_speed(vel):
    """pravash's speed(): |v| rounded once to f64; Rust's operations in f64 for a non-finite component."""
    if not _finite(*vel):
        return math.sqrt((vel[0] * vel[0] + vel[1] * vel[1]) + vel[2] * vel[2])
    return _rn64_sqrt(sum(_Q(c) ** 2 for c in vel))


def _fl_t(a, b):
    """t = a / b as a z-value (a, b finite, b > 0) or the IEEE quotient (a float) otherwise."""
    if _finite(a, b):
        return _zdiv(_z(a), _z(b))
    return a / b


def heat_exact(t):
    """visualization_heat_map of the exact t (a z-value, or a non-finite float): each channel rounded once."""
    if isinstance(t, float):
        if math.isnan(t) or t < 0:
            t = _Z0
        elif t > 0:
            t = _Z1
        else:
            t = _z(t)
    elif t[0] < 0:
        t = _Z0
    elif t[0] > 1:
        t = _Z1
    q4 = (_Q(1, 4), 0)
    if t[0] < _Q(1, 4):
        return [0.0, _out(_zdiv(t, q4)), 1.0, 1.0]
    if t[0] < _Q(1, 2):
        return [0.0, 1.0, _out(_zsub(_Z1, _zdiv(_zsub(t, q4), q4))), 1.0]
    if t[0] < _Q(3, 4):
        return [_out(_zdiv(_zsub(t, (_Q(1, 2), 0)), q4)), 1.0, 0.0, 1.0]
    return [1.0, _out(_zsub(_Z1, _zdiv(_zsub(t, (_Q(3, 4), 0)), q4))), 0.0, 1.0]


_F64_0_001 = 0.001                                       # max_density.max(0.001): an f64 literal


def fl_color(p, mode, base, mv, md, mp):
    """particle_color at its exact value."""
    _pos, vel, d, pr = p
    if mode == 0:
        return list(base)
    if mode == 1:
        return heat_exact(_fl_t(fl_speed(vel), fmax(mv, F32_0_001)))
    if mode == 2:
        return heat_exact(_fl_t(d, fmax(md, _F64_0_001)))
    return heat_exact(_fl_t(pr, fmax(mp, _F64_0_001)))


def _fl_sum(terms, signs):
    """Σ signs[k]·terms[k] in Rust's left-to-right order, rounded once (terms floats; zeros signed by IEEE's rules on
    the exact values); Rust's operations in f64 when one is not finite."""
    if not _finite(*terms):
        acc = terms[0]
        for x, s in zip(terms[1:], signs[1:]):
            acc = acc + x if s > 0 else acc - x
        return r32(acc)
    acc = _z(terms[0])
    for x, s in zip(terms[1:], signs[1:]):
        acc = _zadd(acc, _z(x)) if s > 0 else _zsub(acc, _z(x))
    return _out(acc)


def quads_exact(parts, size, mode, base, mv, md, mp):
    hs = size * 0.5                                      # exact in f64
    vs, idx = [], []
    for k, p in enumerate(parts[:MAX_QUADS_N]):
        x, y, z = p[0]
        col = fl_color(p, mode, base, mv, md, mp)
        yy = r32(y)
        for (sx, sz), uv in (((-1, -1), (0.0, 0.0)), ((1, -1), (1.0, 0.0)), ((1, 1), (1.0, 1.0)), ((-1, 1), (0.0, 1.0))):
            vs.append([_fl_sum([x, hs], [1, sx]), yy, _fl_sum([z, hs], [1, sz]), 0.0, 1.0, 0.0, uv[0], uv[1]] + col)
        idx += [4 * k + i for i in (0, 3, 2, 0, 2, 1)]
    return vs, idx


def boards_exact(parts, size, rv, uv, mode, base, mv, md, mp):
    hs = size * 0.5
    rr = [c * hs for c in rv]                            # f32 × (f32/2): exact in f64
    uu = [c * hs for c in uv]
    if _finite(*rv, *uv):
        n = [_out(v) for v in _zcross([_z(c) for c in rv], [_z(c) for c in uv])]
    else:
        n = [r32(rv[1] * uv[2] - rv[2] * uv[1]), r32(rv[2] * uv[0] - rv[0] * uv[2]), r32(rv[0] * uv[1] - rv[1] * uv[0])]
    vs, idx = [], []
    for k, p in enumerate(parts[:MAX_QUADS_N]):
        pos = p[0]
        col = fl_color(p, mode, base, mv, md, mp)
        for (a, b), tc in (((-1, -1), (0.0, 0.0)), ((1, -1), (1.0, 0.0)), ((1, 1), (1.0, 1.0)), ((-1, 1), (0.0, 1.0))):
            vs.append([_fl_sum([pos[i], rr[i], uu[i]], [1, a, b]) for i in range(3)] + n + list(tc) + col)
        idx += [4 * k + i for i in (0, 1, 2, 2, 3, 0)]
    return vs, idx


def water_exact(nx, ny, dx, hs, ys, color):
    if nx < 2 or ny < 2 or not (math.isfinite(dx) and dx > 0.0) or nx * ny > len(hs):
        return [], []
    dz = _z(dx)
    ox = _zmul(_zmul(_zneg((_Q(nx - 1), 0)), dz), _ZHALF)
    oz = _zmul(_zmul(_zneg((_Q(ny - 1), 0)), dz), _ZHALF)
    xs = [_out(_zadd(ox, _zmul((_Q(ix), 0), dz))) for ix in range(nx)]
    zs = [_out(_zadd(oz, _zmul((_Q(iz), 0), dz))) for iz in range(ny)]
    hz = [_zmul(_z(h), _z(ys)) if _finite(h, ys) else _Z0 for h in hs[:nx * ny]]
    return _hf_core(nx, ny, xs, zs, hz, [_out(h) for h in hz], dz, dz, lambda ix, iz, y: list(color))


# Probe P27's inputs (scripts/probes/math/p27_fluid.py): a speed m·5 just short of an f64 midpoint (velocity (ε, 3m,
# 4m)), and heights h whose product with y_scale lies within f64's reach of an f32 midpoint.
P27_SPEED = (float.fromhex("0x1.926b6d0000000p-1"), float.fromhex("0x1.48be7f22d1caap-25"))
P27_HEIGHTS = [(float.fromhex("0x1.5555595555555p-1"), 3.0), (float.fromhex("0x1.99999e6666666p-2"), 5.0)]


def _fl_part_tok(pos, vel, d=1000.0, pr=0.0):
    return " ".join(["v:3"] + [_f64t(x) for x in pos] + ["v:3"] + [_f64t(x) for x in vel] + [_f64t(d), _f64t(pr)])


def _fl_quads_row(parts, size, mode, mv, md, what):
    ins = " ".join([f"i:{len(parts)}"] + [_fl_part_tok(*p) for p in parts] + [_gt(size), f"i:{mode}", "v:4"]
                   + [_gt(1.0)] * 4 + [_gt(mv), _f64t(md), _f64t(1000.0)])
    return ("particles_to_quads", ins, "v:0 v:0", f"{EMITTED}probe P27: {what}")


def _fl_boards_row(parts, size, rv, uv, mode, mv, what):
    ins = " ".join([f"i:{len(parts)}"] + [_fl_part_tok(*p) for p in parts] + [_gt(size), "v:3"] + [_gt(x) for x in rv]
                   + ["v:3"] + [_gt(x) for x in uv] + [f"i:{mode}", "v:4"] + [_gt(1.0)] * 4
                   + [_gt(mv), _f64t(1000.0), _f64t(1000.0)])
    return ("particles_to_billboards", ins, "v:0 v:0", f"{EMITTED}probe P27: {what}")


def _fl_water_row(nx, ny, dx, heights, ys, what):
    ins = " ".join([f"i:{nx}", f"i:{ny}", _f64t(dx), f"v:{len(heights)}"] + [_f64t(h) for h in heights]
                   + [_gt(ys), "v:4"] + [_gt(x) for x in (0.2, 0.4, 0.8, 1.0)])
    return ("shallow_water_to_mesh", ins, "v:0 v:0", f"{EMITTED}probe P27: {what}")


def fluid_render_extra_rows():
    """Emitted `fluid_render` rows (ADR 0003): probe P27's near-ties (a corner, a normal, pravash's speed, h·y_scale)
    and hand-built cases for the heat map's exact branches, the scaled maxima, the corners' and the water's zero signs,
    non-finite y scales, and probe P21's normal near-ties under a negative y scale."""
    o, tiny = (0.0, 0.0, 0.0), 2.0 ** -59
    m, eps = P27_SPEED
    rows = [
        _fl_quads_row([((1.0 + 3 * 2.0 ** -24, 0.0, 0.0), o)], tiny, 0, 10.0, 1000.0,
                      "corner x − 2^-60 just below an f32 midpoint (f64 drops the 2^-60)"),
        _fl_quads_row([(o, (eps, 3 * m, 4 * m))], 1.0, 1, 20.0, 1000.0,
                      "speed 5m (|v| just short of an f64 midpoint), green m an f32 midpoint: a tie pravash's √ misses"),
        _fl_quads_row([(o, o, 1.0 + 2.0 ** -24), (o, o, 4.0), (o, o, -0.0), (o, o, 8.0 - 2.0 ** -40),
                       (o, o, 2.0 + 2.0 ** -50), (o, o, 1e-300)], 1.0, 2, 10.0, 8.0,
                      "density over 8: a green tie, t = ½ (red +0), −0, the last band's cancellation, just past ¼, ~0"),
        _fl_quads_row([(o, o, 6e307), (o, o, 1e300), (o, o, 9.9e307)], 1.0, 2, 10.0, 1e308,
                      "max_density 1e308: the quotient's terms scaled into f64's range"),
        _fl_quads_row([(o, (1.0, 0.0, 0.0)), (o, (math.inf, 0.0, 0.0))], 1.0, 1, math.inf, 1000.0,
                      "max_velocity ∞: speed/∞ = +0, ∞/∞ NaN"),
        _fl_boards_row([(o, o)], 1.0, [0.0, 3.0, 2.0 ** -40], [0.0, 2.0 ** -40, 1.0 + 2.0 ** -23], 0, 10.0,
                       "normal x = 3·(1 + 2^-23) − 2^-80: a midpoint less a share f64 drops"),
        _fl_boards_row([((1.0 + 3 * 2.0 ** -24, 0.0, -0.0), o)], tiny, [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], 0, 10.0,
                       "corners x ∓ 2^-60 around an f32 midpoint; z = (−0 ∓ 0) ∓ 0: −0 only for −0 − 0 − 0"),
        _fl_quads_row([((-0.0, 1.0, -0.0), o), ((0.0, 1.0, 0.0), o)], 0.0, 0, 10.0, 1000.0,
                      "size 0: x − 0 and x + 0 at ±0 (−0 − (+0) is −0)"),
    ]
    for h, ys in P27_HEIGHTS:
        rows.append(_fl_water_row(3, 3, 1.0, [h, 0.5, h, 0.25, h, 0.75, h, 1.0, h], ys,
                                  f"h·{ys} within f64's reach of an f32 midpoint"))
    zeros = [0.0, -0.0, 1.5, 1.5, -0.0, 0.0, 2.0, 2.0, -0.0]
    for ys in (-2.0, -0.0, 0.0):
        rows.append(_fl_water_row(3, 3, 0.5, zeros, ys, f"±0 and equal heights under y_scale {ys!r}: the slopes' zero "
                                                        "signs"))
    rows.append(_fl_water_row(3, 3, 0.5, [math.nan, 0.0, -0.0, math.inf, 1.0, 1.0, -0.0, math.nan, 0.0], -2.0,
                              "non-finite heights (+0 at any scale) beside ±0 under y_scale −2"))
    for ys in (math.inf, math.nan):
        rows.append(_fl_water_row(3, 3, 0.5, [1.0, -2.0, 0.0, 3.0, 1.0, 1.0, -0.0, 4.0, 0.5], ys,
                                  f"y_scale {ys!r}: every h·y_scale non-finite, so every height +0"))
    for which, h0, h1 in P21_NORMAL_TIES:
        a, b = from_bits(h0), from_bits(h1)
        rows.append(_fl_water_row(2, 2, 1.0, [a, b, a, b], -1.0,
                                  f"probe P21's normal {which} near an f32 midpoint, under y_scale −1"))
    # pravash's heights and dx span f64's range: the normals' exact path takes any of them (src/viz.cyr's _sr_hf_exact)
    rows.append(_fl_water_row(3, 2, 1.0, [1e300, 0.0, -1e300, 2.0 ** -1074, 1e-300, -(2.0 ** 1023)], 1.0,
                              "heights past f32's range: slopes past f64's square (the exact path)"))
    rows.append(_fl_water_row(3, 2, 2.0 ** 1000, [2.0 ** 1020, 3 * 2.0 ** 1018, -(2.0 ** 1021), 2.0 ** 1019, 0.0,
                                                  -(2.0 ** 1020)], 2.0 ** -10,
                              "dx 2^1000 under y_scale 2^-10: a slope factor below 2^-1000 (the exact path)"))
    rows.append(_fl_water_row(3, 2, 2.0 ** 1023, [1.5 * 2.0 ** 1022, 2.0 ** 1021, 2.0 ** 1022, 3 * 2.0 ** 1020, 0.0,
                                                  1.25 * 2.0 ** 1021], r32(0.7 * 2.0 ** -60),
                              "dx 2^1023 under y_scale 0.7·2^-60: the slope factor y_scale/dx underflows to 0"))
    rows.append(_fl_water_row(3, 2, 2.0 ** 1023, [1.5 * 2.0 ** 1022, 2.0 ** 1021, 2.0 ** 1022, 3 * 2.0 ** 1020, 0.0,
                                                  1.25 * 2.0 ** 1021], r32(0.7 * 2.0 ** -40),
                              "dx 2^1023 under y_scale 0.7·2^-40: a subnormal slope factor of 11 bits, so f64's slopes "
                              "are off by up to 2^-11"))
    sub = 3 * 2.0 ** -1074
    for (which, h0, h1), ys in ((P21_NORMAL_TIES[0], 1.0), (P21_NORMAL_TIES[2], 0.75)):
        c = sub - (from_bits(h0) - from_bits(h1)) / ys
        rows.append(_fl_water_row(2, 2, 1.0, [sub, 5 * 2.0 ** -1074, c, 0.25], ys,
                                  f"vertex 0's z slope at probe P21's {which} near-tie, its x slope from subnormal "
                                  f"heights: the exact path carries both"))
    return rows


def fluid_render_reference(fn, ins, outs):
    """The correct outputs of one `fluid_render` row (ADR 0003), as a fresh token list."""
    rd = Rd(ins)
    if fn == "particles_to_quads":
        vs, idx = quads_exact(read_parts(rd), rd.g(), rd.i(), rd.gs(), rd.g(), rd.f(), rd.f())
    elif fn == "particles_to_billboards":
        vs, idx = boards_exact(read_parts(rd), rd.g(), rd.gs(), rd.gs(), rd.i(), rd.gs(), rd.g(), rd.f(), rd.f())
    elif fn == "shallow_water_to_mesh":
        vs, idx = water_exact(rd.i(), rd.i(), rd.f(), rd.fs(), rd.g(), rd.gs())
    else:
        raise KeyError(fn)
    return seq_tokens(flat(vs), idx)


def read_parts(rd):
    return [(rd.fs(), rd.fs(), rd.f(), rd.f()) for _ in range(rd.i())]


def check_fluid():
    """Re-derives every `fluid` and `fluid_render` row; returns the count of rows that differ."""
    bad = 0
    bad += rederive_module("fluid", "each heat-map colour and default at its exact value "
                           "(scripts/oracle/validate.py's m5_core_reference)", m5_core_reference,
                           m5_heat_extra("fluid", "fluid_heat_map"))
    bad += rederive_module("fluid_render", "each vertex, normal and colour at its exact value rounded once "
                           "(scripts/oracle/validate.py's fluid_render_reference: pravash's values exact, its speed() "
                           "correctly rounded, the casts, the heat map and heightfield_mesh the functions' own steps)",
                           fluid_render_reference, fluid_render_extra_rows())
    return bad


RG_TYPES = ["Shadow", "Geometry", "Ssao", "Bloom", "PostProcess", "Debug", "Ui", "Compute", "Custom"]


def s_token(b):
    """A golden `s:` token of the bytes b: every byte outside 0x21–0x7e, and `%`, as %XX."""
    return "s:" + "".join(chr(c) if 0x21 <= c <= 0x7E and c != 0x25 else "%%%02X" % c for c in b)


def s_bytes(tok):
    """The bytes of a golden `s:` token."""
    t, out, k = tok[2:], bytearray(), 0
    while k < len(t):
        if t[k] == "%":
            out.append(int(t[k + 1:k + 3], 16))
            k += 3
        else:
            out.append(ord(t[k]))
            k += 1
    return bytes(out)


class RenderGraph:
    """Rust 1.2.0's RenderGraph, independently: passes in insertion order, a name index, and the recursive search."""

    def __init__(self):
        self.nodes, self.index = [], {}

    def add_pass(self, name, t):
        if name in self.index:
            node = self.nodes[self.index[name]]
            node["type"], node["on"] = t, True
            return
        self.index[name] = len(self.nodes)
        self.nodes.append({"name": name, "deps": [], "type": t, "on": True})

    def add_dependency(self, name, dep):
        if name in self.index:
            self.nodes[self.index[name]]["deps"].append(dep)

    def set_enabled(self, name, on):
        if name in self.index:
            self.nodes[self.index[name]]["on"] = on

    def execution_order(self):
        visited, path, order = set(), set(), []

        def visit(i):
            if i in visited or not self.nodes[i]["on"] or i in path:
                return
            path.add(i)
            for d in self.nodes[i]["deps"]:
                if d in self.index:
                    visit(self.index[d])
            path.discard(i)
            visited.add(i)
            order.append(self.nodes[i]["name"])

        for i in range(len(self.nodes)):
            if i not in visited and self.nodes[i]["on"]:
                visit(i)
        return order

    @staticmethod
    def built(fn):
        g = RenderGraph()
        if fn in ("RenderGraph::forward", "RenderGraph::forward_with_effects"):
            effects = fn.endswith("effects")
            g.add_pass(b"shadow", 0)
            g.add_pass(b"geometry", 1)
            g.add_dependency(b"geometry", b"shadow")
            if effects:
                g.add_pass(b"ssao", 2)
                g.add_dependency(b"ssao", b"geometry")
                g.add_pass(b"bloom", 3)
                g.add_dependency(b"bloom", b"geometry")
            g.add_pass(b"debug", 5)
            g.add_dependency(b"debug", b"geometry")
            g.add_pass(b"ui", 6)
            g.add_dependency(b"ui", b"debug")
            g.add_pass(b"post_process", 4)
            for d in ([b"ssao", b"bloom"] if effects else []) + [b"ui"]:
                g.add_dependency(b"post_process", d)
        return g


def _rg_contract(g, order):
    """1 when order satisfies RenderGraph::execution_order's documented contract on g: every enabled pass once and no
    other, and each dependency between enabled passes before its pass, except an edge that closes a cycle (the pass
    reachable from its dependency), which the contract skips."""
    on = [n["name"] for n in g.nodes if n["on"]]
    if sorted(order) != sorted(on) or len(set(order)) != len(order):
        return 0
    pos = {n: k for k, n in enumerate(order)}
    edges = {n["name"]: [d for d in n["deps"] if d in g.index and g.nodes[g.index[d]]["on"]] for n in g.nodes if n["on"]}

    def reaches(a, b):
        seen, stack = set(), [a]
        while stack:
            x = stack.pop()
            if x == b:
                return True
            if x in seen:
                continue
            seen.add(x)
            stack += edges.get(x, [])
        return False
    for a, ds in edges.items():
        for d in ds:
            if pos[d] > pos[a] and not reaches(d, a):
                return 0
    return 1


def render_graph_reference(fn, ins, outs):
    """The correct outputs of one `render_graph` row: the script run on the model above (the documented contract,
    ties by insertion and declaration order), each order checked against the contract (_rg_contract)."""
    g = RenderGraph.built(fn)
    toks = [] if ins == "-" else ins.split(" ")
    got, k = [], 0
    while k < len(toks):
        op = int(toks[k][2:])
        if op == 0:
            g.add_pass(s_bytes(toks[k + 1]), int(toks[k + 2][2:]))
            k += 3
        elif op == 1:
            g.add_dependency(s_bytes(toks[k + 1]), s_bytes(toks[k + 2]))
            k += 3
        elif op == 2:
            g.set_enabled(s_bytes(toks[k + 1]), toks[k + 2] == "i:1")
            k += 3
        elif op == 3:
            order = g.execution_order()
            if not _rg_contract(g, order):
                raise ValueError(f"render_graph: {fn} {ins}: the model's order breaks the contract")
            got += [f"v:{len(order)}"] + [s_token(n) for n in order]
            k += 1
        elif op == 4:
            got += [f"i:{len(g.nodes)}", f"i:{sum(1 for n in g.nodes if n['on'])}"]
            k += 1
        else:
            name = s_bytes(toks[k + 1])
            if name not in g.index:
                got.append("n:")
            else:
                nd = g.nodes[g.index[name]]
                got += [s_token(nd["name"]), f"e:PassType.{RG_TYPES[nd['type']]}", f"i:{int(nd['on'])}",
                        f"v:{len(nd['deps'])}"] + [s_token(d) for d in nd["deps"]]
            k += 2
    return " ".join(got) if got else "-"


def _rg_contract_selftest():
    """The contract check rejects what it must: a dependency after its pass (outside a cycle), a missing or a doubled
    pass, a disabled pass; and takes any order of a cycle's passes, whose edges each close it. Returns the failures."""
    g = RenderGraph()
    for n in (b"a", b"b", b"c", b"d", b"off"):
        g.add_pass(n, 8)
    g.add_dependency(b"b", b"a")
    g.add_dependency(b"c", b"b")
    g.add_dependency(b"a", b"c")                  # a cycle a → c → b → a: each of its edges closes it
    g.add_dependency(b"d", b"a")                  # d → a closes no cycle
    g.set_enabled(b"off", False)
    cases = [([b"d", b"a", b"b", b"c"], 0), ([b"c", b"b", b"a", b"d"], 1), ([b"a", b"b", b"c"], 0),
             ([b"a", b"b", b"c", b"d", b"d"], 0), ([b"a", b"b", b"c", b"d", b"off"], 0)]
    h = RenderGraph()
    for n in (b"x", b"y"):
        h.add_pass(n, 8)
    h.add_dependency(b"y", b"x")
    cases2 = [([b"x", b"y"], 1), ([b"y", b"x"], 0)]
    bad = sum(1 for o, want in cases if _rg_contract(g, o) != want)
    bad += sum(1 for o, want in cases2 if _rg_contract(h, o) != want)
    if _rg_contract(g, g.execution_order()) != 1:   # in a cycle, the model's order skips one edge: accepted
        bad += 1
    if bad:
        print(f"render_graph: the contract check misjudged {bad} crafted orders")
    return bad


def check_render_graph():
    """Re-derives every `render_graph` row (rederive_module) from render_graph_reference; returns the failure count."""
    if not os.path.exists(os.path.join(GOLDEN, "render_graph.tsv")):
        return 0
    return _rg_contract_selftest() + rederive_module("render_graph", "each order, count and pass from RenderGraph's documented contract (a "
                           "topological order of the enabled passes, a cycle's closing edge skipped, ties by insertion "
                           "and declaration order: scripts/oracle/validate.py's render_graph_reference)",
                           render_graph_reference)


def pbr_material_reference(fn, ins, outs):
    """The correct outputs of one `pbr_material` row: copies and constants (no arithmetic)."""
    rd = Rd(ins)
    if fn == "MaterialUniforms::default":
        return g_tokens(outs, [1.0, 1.0, 1.0, 1.0, 0.0, 0.5, 0.0, 0.0])
    c, rough = rd.gs(), rd.g()
    return g_tokens(outs, material_ref(c, rough, 1.0 if fn.endswith("metal") else 0.0))


def check_pbr():
    """tests/golden/pbr_material.tsv against pbr_material_reference and pbr_optics.tsv against pbr_optics_reference
    (rederive_module); returns the failure count."""
    bad = rederive_module("pbr_material", "each field a copy or a constant (scripts/oracle/validate.py's "
                          "pbr_material_reference)", pbr_material_reference)
    if os.path.exists(os.path.join(GOLDEN, "pbr_optics.tsv")):
        bad += rederive_module("pbr_optics", "F0 and each LUT byte from prakash's formula evaluated exactly, rounded "
                               "once to f64, then soorat's step (scripts/oracle/validate.py's pbr_optics_reference)",
                               pbr_optics_reference, pbr_optics_extra())
    return bad


def cube_ref():
    faces = [((0, 0, 1), [(-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]),
             ((0, 0, -1), [(1, -1, -1), (-1, -1, -1), (-1, 1, -1), (1, 1, -1)]),
             ((1, 0, 0), [(1, -1, 1), (1, -1, -1), (1, 1, -1), (1, 1, 1)]),
             ((-1, 0, 0), [(-1, -1, -1), (-1, -1, 1), (-1, 1, 1), (-1, 1, -1)]),
             ((0, 1, 0), [(-1, 1, 1), (1, 1, 1), (1, 1, -1), (-1, 1, -1)]),
             ((0, -1, 0), [(-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1)])]
    uvs = [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)]
    vs, idx = [], []
    for n, ps in faces:
        base = len(vs)
        for p, uv in zip(ps, uvs):
            vs.append(vtx(tuple(0.5 * c for c in p), tuple(float(c) for c in n), uv, WHITE4))
        idx += [base, base + 1, base + 2, base + 2, base + 3, base]
    return vs, idx


# ── constants: each public constant's declaration evaluated exactly (ADR 0003's constants rule) ──────────────────
# A constant is the code's own definition: an integer is its expression evaluated exactly (u32::MAX is 2^32 − 1, and
# `/` on unsigned integers truncates), an f32 field its decimal literal rounded once. Each row is paired with its
# declaration in rust-old/src (the functionality reference, whitespace collapsed): check_constants confirms the
# declaration is there and that every public constant has a row, so a value here cannot drift from what the port
# carries. The two `FORMAT` constants name wgpu texture formats, GPU types M6 ports with mabda's.

_CONST_COLORS = [("WHITE", ("1.0", "1.0", "1.0", "1.0")), ("BLACK", ("0.0", "0.0", "0.0", "1.0")),
                 ("RED", ("1.0", "0.0", "0.0", "1.0")), ("GREEN", ("0.0", "1.0", "0.0", "1.0")),
                 ("BLUE", ("0.0", "0.0", "1.0", "1.0")), ("TRANSPARENT", ("0.0", "0.0", "0.0", "0.0")),
                 ("CORNFLOWER_BLUE", ("0.392", "0.584", "0.929", "1.0"))]
_CONST_NOT_ROWS = {"FORMAT": "a wgpu texture format (HdrFramebuffer, DepthBuffer): M6's GPU types"}


def constants_table():
    """{row fn: (its declarations in rust-old/src as [(file, text)], its correct outputs)}."""
    ints = [("MAX_JOINTS", "animation.rs", "usize = 128", 128),
            ("MAX_LIGHTS", "lights.rs", "usize = 8", 8),
            ("MAX_CASCADES", "shadow.rs", "usize = 4", 4),
            ("MAX_PARTICLES", "gpu_particles.rs", "u32 = 65_535 * WORKGROUP_SIZE", 65535 * 64),
            ("MAX_SPRITES_PER_BATCH", "batch.rs", "usize = 16383", 16383),
            ("DEFAULT_SHADOW_MAP_SIZE", "shadow.rs", "u32 = 2048", 2048),
            ("MAX_SEGMENTS", "viz.rs", "u32 = 1024", 1024),
            ("MAX_QUADS", "viz.rs", "usize = (u32::MAX / 4) as usize", (2 ** 32 - 1) // 4)]
    t = {}
    for name, src, decl, val in ints:
        d = [(src, f"pub const {name}: {decl};")]
        if name == "MAX_PARTICLES":
            d.append((src, "const WORKGROUP_SIZE: u32 = 64;"))
        t[f"const::{name}"] = (d, f"i:{val}")
    xz = [0, 3, 2, 0, 2, 1]
    t["const::XZ_QUAD_INDICES"] = ([("viz.rs", f"pub const XZ_QUAD_INDICES: [u32; 6] = [{', '.join(map(str, xz))}];")],
                                   "v:6 " + " ".join(f"i:{i}" for i in xz))
    ident = ["1.0" if c == r else "0.0" for c in range(4) for r in range(4)]
    t["const::IDENTITY_MAT4"] = ([("math_util.rs", f"pub const IDENTITY_MAT4: [f32; 16] = [ {', '.join(ident)}, ];")],
                                 "v:16 " + " ".join(_gt(_lit32(x)) for x in ident))
    for name, (r, g, b, a) in _CONST_COLORS:
        decl = f"pub const {name}: Self = Self {{ r: {r}, g: {g}, b: {b}, a: {a}, }};"
        t[f"const::Color::{name}"] = ([("color.rs", decl)], _c4(r, g, b, a))
    u = ("0.0", "0.0", "1.0", "1.0")
    t["const::UvRect::FULL"] = ([("sprite.rs", "pub const FULL: Self = Self { u_min: %s, v_min: %s, u_max: %s, "
                                 "v_max: %s, };" % u)], _c4(*u))
    return t


def check_constants():
    """tests/golden/constants.tsv against constants_table (rederive_module), each declaration found in rust-old/src,
    and every public constant there a row; returns the failure count."""
    table, bad = constants_table(), 0
    _, body = rows(os.path.join(GOLDEN, "constants.tsv"))
    if sorted(r[0] for r in body) == sorted(table):
        bad += rederive_module("constants", "each constant's declaration evaluated exactly: integers as declared, each "
                               "f32 field its decimal literal rounded once (scripts/oracle/validate.py's "
                               "constants_table)", lambda fn, ins, outs: table[fn][1])
    else:
        bad += 1
        print("constants: the rows are not constants_table's")
    srcdir = os.path.join(ROOT, "rust-old", "src")
    text = {}
    for name in sorted(os.listdir(srcdir)):
        if name.endswith(".rs"):
            with open(os.path.join(srcdir, name), encoding="utf-8") as f:
                text[name] = re.sub(r"\s+", " ", f.read())
    for fn, (decls, _outs) in table.items():
        for src, decl in decls:
            if decl not in text[src]:
                bad += 1
                print(f"constants: {fn}: `{decl}` is not in rust-old/src/{src}")
    rowed = {fn.split("::")[-1] for fn in table}
    for src, body in text.items():
        for m in re.finditer(r"pub const (\w+):", body):
            if m.group(1) not in rowed and m.group(1) not in _CONST_NOT_ROWS:
                bad += 1
                print(f"constants: rust-old/src/{src} declares {m.group(1)}, which has no row")
    return bad


CHECKS = [(check_constants,), (check_math,), (check_color,), (check_lod,),
          (check_mesh,), (check_post,), (check_window,), (check_color_optics,),
          (check_json,), (check_text,), (check_render_graph,), (check_lights,),
          (check_tables_ref,), (check_sprite,), (check_debug, "debug",), (check_debug, "debug_collider",),
          (check_primitives,), (check_viz,), (check_terrain,), (check_env,),
          (check_pbr,), (check_shadow,), (check_gltf,), (check_animation,),
          (check_acoustic,), (check_thermo,), (check_em,), (check_fluid,)]


def run_check(k):
    """Check k's failure count and what it printed."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        n = CHECKS[k][0](*CHECKS[k][1:])
    return n, out.getvalue()


def main():
    # Each check reads and writes its own files only: all at once, one process each, the results in order.
    with multiprocessing.get_context("fork").Pool(min(4, os.cpu_count() or 1)) as pool:
        failures = 0
        for n, text in pool.imap(run_check, range(len(CHECKS))):
            print(text, end="", flush=True)
            failures += n
    print("validate:", "ok" if failures == 0 else f"{failures} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
