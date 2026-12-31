#!/bin/sh
# zero_warnings.sh — runs a command, shows what it prints, and fails when it fails or prints a compiler warning: the gate
# is zero warnings, and cyrius exits 0 with them.
#
#   sh scripts/zero_warnings.sh cyrius build
set -u
log=$(mktemp)
trap 'rm -f "$log" "$log.rc"' EXIT
{ "$@" 2>&1; echo $? > "$log.rc"; } | tee "$log"
rc=$(cat "$log.rc")
if grep -q 'warning:' "$log"; then
    echo "zero_warnings: \`$*\` printed the warnings above" >&2
    [ "$rc" -ne 0 ] || rc=1
fi
exit "$rc"
