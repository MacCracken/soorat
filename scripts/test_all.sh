#!/usr/bin/env bash
# test_all.sh — every tests/*.tcyr on one platform, several at a time, with the gate's rule: every file passes, and not one
# compiler warning. CI's test jobs run it, one per platform; by hand it is `cyrius test` in a fraction of the time.
#
#   scripts/test_all.sh [-j JOBS] [flags of cyrius test]
#     scripts/test_all.sh                x86_64 Linux
#     scripts/test_all.sh --bounds       the same, bounds-checked (the f32 and f64 type warnings appear only here)
#     scripts/test_all.sh --aarch64      aarch64 Linux, through /usr/bin/qemu-aarch64 on an x86_64 host
#     scripts/test_all.sh --win          x86_64 Windows, through wine (the kernel's binfmt entry for a PE)
#
# Each file is a `cyrius test` of its own; its output goes to build/logs/test/<platform>/<file>.log and is shown when it
# fails. JOBS is the number of processors, at most 4, unless given. Dead-code elimination is on (CYRIUS_DCE), as in every
# run of the gate: without it a test that includes several large libraries warns about the static data of what it never
# calls. On Windows two warnings are mabda's: two Linux system calls behind its AMD backend, which no test calls there.
set -euo pipefail
cd "$(dirname "$0")/.."
jobs=$(nproc 2>/dev/null || echo 2)
[ "$jobs" -le 4 ] || jobs=4
if [ "${1:-}" = "-j" ]; then jobs=$2; shift 2; fi
export CYRIUS_DCE=1 WINEDEBUG="${WINEDEBUG:--all}" FLAGS="$*"
name=$(printf '%s' "${*:-x86_64}" | tr -cs 'a-z0-9_\n' '-' | sed 's/^-*//; s/-*$//')
export LOGS="build/logs/test/$name"
rm -rf "$LOGS"
mkdir -p "$LOGS"
case " $* " in
    *" --win "*)
        # One wine server for all: each test starting and stopping its own cuts off its neighbours'. It ends by itself, a
        # minute after the last program that uses it. Without that command, one test at a time.
        if command -v wineserver >/dev/null; then wineserver -p60 >/dev/null 2>&1 || true; else jobs=1; fi ;;
esac

one() {
    f=$1
    log="$LOGS/$(basename "$f" .tcyr).log"
    rc=0
    # shellcheck disable=SC2086
    cyrius test $FLAGS "$f" > "$log" 2>&1 || rc=$?
    warnings=$(grep 'warning:' "$log" | grep -cv 'warning:lib/mabda.cyr:.*is not routed on CYRIUS_TARGET_WIN=1' || true)
    passed=$(sed -n 's/^\([0-9]*\) passed, [0-9]* failed.*(.*total)$/\1/p' "$log" | tail -1)
    if [ "$rc" -eq 0 ] && [ "$warnings" -eq 0 ]; then
        printf 'ok    %-28s %s\n' "$(basename "$f")" "${passed:-0}"
    else
        printf 'FAIL  %-28s exit %s, %s warning(s)\n' "$(basename "$f")" "$rc" "$warnings"
        sed 's/^/      | /' "$log" | tail -60
        exit 1
    fi
}
export -f one

start=$SECONDS
status=0
printf '%s\0' tests/*.tcyr | xargs -0 -P "$jobs" -I{} bash -c 'one "$1" || exit 1' _ {} | tee "$LOGS/summary.txt" || status=1
files=$(ls tests/*.tcyr | wc -l)
good=$(grep -c '^ok ' "$LOGS/summary.txt" || true)
total=$(awk '/^ok / {n += $3} END {print n + 0}' "$LOGS/summary.txt")
echo "test_all ($name): $good of $files files passed, $total assertions, $((SECONDS - start)) s"
[ "$status" -eq 0 ] && [ "$good" -eq "$files" ]
