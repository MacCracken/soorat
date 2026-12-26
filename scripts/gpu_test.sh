#!/bin/sh
# gpu_test.sh — soorat's GPU tests (M6 on): each tests/gpu_<name>.cyr is a program that defines mabda_main and runs
# its checks on a real device, reporting through lib/assert.cyr; its exit code is the number of failed assertions.
#
# A GPU program can't run under `cyrius test`: it is built the way every mabda consumer is (mabda's README,
# docs/stdlib-integration.md; scripts/probes/gpu/build.sh is the same recipe): compiled as an object by cycc, the
# stdlib's libc-named globals localized, and linked with mabda's C launcher and its static wgpu-native. cycc gets the
# unit directly, so the stdlib leaves cyrius would prepend (cyrius.cyml's [deps] and [test] stdlib, in order) are
# written as includes, with thread_local, which the launcher calls; the program includes the rest itself. cycc doesn't
# read [embed] either, so the unit carries the module cbt would generate ahead of the program (the cyrius guide,
# "Embedding data files"): for each `NAME = "path"`, `fn NAME(): i64 { return "…"; }` with the file's bytes escaped
# (printable ASCII as itself except `"` and `\`, every other byte `\xHH`) and `fn NAME_len(): i64 { return N; }`.
#
# The launcher is the pinned tag's (`git show`), so the program and the launcher always agree with lib/mabda.cyr.
# A program that finds no adapter exits 77; that counts as a failure here, because this gate runs on the dev box.
#
# mabda's Wayland client bundle (4.5.1, L36) comes from the same tag, to build/gpu/mabda-wlclient.cyr, which the window
# programs include. It is never a [deps.mabda] module: `cyrius build --features gpu` would prepend it to every gpu
# compile (the maintainer's M9 decision). A window program with no compositor to run against (a tty) prints SKIP and
# exits 0; run it from a Wayland session (Hyprland on the dev box) for the real thing.
#
# `--example NAME ...` builds examples/NAME.cyr instead, the ported Rust examples (rust-old/examples/), the same way
# but without the [embed] module (an example includes the shipped bundle, dist/soorat-gpu.cyr, which carries the
# shaders), and runs each attached to the terminal with no timeout: an example runs until its window is closed. Its
# output is logged to build/logs/example-NAME-<UTC timestamp>.log too.
#
# Usage, from anywhere:  sh scripts/gpu_test.sh [name ...]      (default: every tests/gpu_*.cyr)
#                        sh scripts/gpu_test.sh --example NAME ...
# Needs: the pinned cyrius (cycc), gcc, objcopy, git, python3, and mabda's checkout beside this one ($MABDA, default
# ../mabda) with its static wgpu-native in deps/wgpu-native (mabda's deps/fetch-wgpu.sh). Logs:
# build/logs/gpu-<name>-<UTC timestamp>.log, written before the result is printed.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
MABDA=${MABDA:-$(cd "$ROOT/.." && pwd)/mabda}
TAG=$(sed -n '/^\[deps.mabda\]/,/^$/s/^tag = "\(.*\)"/\1/p' cyrius.cyml)
WGPU="$MABDA/deps/wgpu-native"
OUT=build/gpu
LOGS=build/logs
mkdir -p "$OUT" "$LOGS"
TS=$(date -u +%Y%m%dT%H%M%SZ)

[ -n "$TAG" ] || { echo "gpu_test.sh: no [deps.mabda] tag in cyrius.cyml" >&2; exit 2; }
[ -f "$WGPU/lib/libwgpu_native.a" ] || { echo "gpu_test.sh: no $WGPU/lib/libwgpu_native.a (run mabda's deps/fetch-wgpu.sh)" >&2; exit 2; }
git -C "$MABDA" show "$TAG:deps/wgpu_main.c" > "$OUT/wgpu_main.c"
git -C "$MABDA" show "$TAG:dist/mabda-wlclient.cyr" > "$OUT/mabda-wlclient.cyr"
gcc -c "$OUT/wgpu_main.c" -I"$MABDA/deps" -I"$WGPU/include" -Wall -Wextra -Werror -o "$OUT/wgpu_main.o"

# The stdlib leaves of [deps] and [test], in order, then thread_local.
LEAVES=$(python3 -I -c '
import re, sys
text = open("cyrius.cyml", encoding="utf-8").read()
out = []
for sec in ("deps", "test"):
    m = re.search(r"^\[" + sec + r"\]\n(?:.*\n)*?stdlib = \[([^\]]*)\]", text, re.M)
    out += re.findall(r"\"([a-z_0-9-]+)\"", m.group(1)) if m else []
out.append("thread_local")
print(" ".join(dict.fromkeys(out)))
')
# The [embed] module: build/gpu/embeds.cyr.
python3 -I - "$OUT/embeds.cyr" <<'PY'
import re, sys
text = open("cyrius.cyml", encoding="utf-8").read()
m = re.search(r"^\[embed\]\n((?:(?!\[).*\n)*)", text, re.M)
out = []
for name, path in re.findall(r'^([A-Za-z_][A-Za-z0-9_]*) = "([^"]+)"', m.group(1) if m else "", re.M):
    data = open(path, "rb").read()
    lit = "".join(chr(b) if 0x20 <= b <= 0x7E and b not in (0x22, 0x5C) else "\\x%02x" % b for b in data)
    out.append(f'fn {name}(): i64 {{ return "{lit}"; }}\nfn {name}_len(): i64 {{ return {len(data)}; }}\n')
open(sys.argv[1], "w", encoding="ascii").write("".join(out))
PY
LOCALIZE="-L memcpy -L memset -L memchr -L strlen -L strchr -L strstr -L memeq -L atoi -L print_num -L println"

example=0
if [ "${1:-}" = "--example" ]; then
    example=1
    shift
    [ $# -gt 0 ] || { echo "gpu_test.sh: --example needs a name (examples/NAME.cyr)" >&2; exit 2; }
fi
names=${*:-$(for f in tests/gpu_*.cyr; do basename "$f" .cyr | sed 's/^gpu_//'; done)}
failed=0
for n in $names; do
    if [ "$example" -eq 1 ]; then
        src="examples/$n.cyr"
        log="$LOGS/example-$n-$TS.log"
    else
        src="tests/gpu_$n.cyr"
        log="$LOGS/gpu-$n-$TS.log"
    fi
    [ -f "$src" ] || { echo "gpu_test.sh: no $src" >&2; exit 2; }
    {
        echo "object;"
        for l in $LEAVES; do echo "include \"lib/$l.cyr\""; done
        [ "$example" -eq 1 ] || echo "include \"$OUT/embeds.cyr\""
        echo "include \"$src\""
    } > "$OUT/$n.unit.cyr"
    if ! cycc < "$OUT/$n.unit.cyr" > "$OUT/$n.o" 2> "$OUT/$n.cycc.log"; then
        cat "$OUT/$n.cycc.log" > "$log"
        echo "=== gpu $n: COMPILE FAILED ($log)"
        failed=$((failed + 1))
        continue
    fi
    # shellcheck disable=SC2086
    objcopy $LOCALIZE "$OUT/$n.o"
    gcc "$OUT/wgpu_main.o" "$OUT/$n.o" "$WGPU/lib/libwgpu_native.a" -lpthread -ldl -lm -o "$OUT/$n"
    if [ "$example" -eq 1 ]; then
        set +e
        { "./$OUT/$n" 2>&1; echo $? > "$OUT/$n.rc"; } | tee "$log"
        rc=$(cat "$OUT/$n.rc")
        set -e
        if [ "$rc" -eq 0 ]; then echo "=== example $n: ok ($log)"; else echo "=== example $n: FAILED, exit $rc ($log)"; failed=$((failed + 1)); fi
        continue
    fi
    set +e
    timeout 300 "./$OUT/$n" > "$log" 2>&1
    rc=$?
    set -e
    grep -E '^=== |passed|FAIL|SKIP' "$log" | sed 's/^/    /'
    if [ "$rc" -eq 0 ]; then
        echo "=== gpu $n: ok ($log)"
    else
        [ "$rc" -eq 77 ] && echo "    no adapter"
        echo "=== gpu $n: FAILED, exit $rc ($log)"
        failed=$((failed + 1))
    fi
done
echo "gpu_test: $failed program(s) failed"
[ "$failed" -eq 0 ]
