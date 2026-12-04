#!/usr/bin/env bash
# soorat probes P4, P5 and P11 (M0, plan §4 step 1), P12 (M6 step 2, handoff.md), P31 and P32 (M6), P33 and P35 (M8), P36 (M9):
# every command, in order.
# Logs go to out/. Needs cyrius 6.7.18, git, python3, and the sibling checkouts under ../../../../ (read only).
#
#   scripts/probes/bundle/run.sh            # everything (about 3 minutes on the dev box)
#   scripts/probes/bundle/run.sh p4|p5|p11|p12|p31|p32|p33|p35|p36  # one probe
#
# P4  one hisab:        p4_h350/ p4_h341/ p4_nopin/   (names.py p4 is the static cross-check)
# P5  mabda on 6.7.18:  p5_fold/ p5_dep/
# P11 the full bundle:  p11_full/ (patched/ and control/ are generated or measurement-only; see below)
# P12 mabda 4.5.0:      p12_mabda450/
# P31 chitra 1.4.1:     p31_chitra/
# P32 ranga 2.4.0:      p32_ranga/
# P33 selah 1.0.1:      p33_selah/
# P35 selah 1.0.2 core: p35_selah_core/
# P36 agnodrm 1.8.1:    p36_agnodrm/
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
REPOS=$(cd "$HERE/../../../.." && pwd)
OUT="$HERE/out"
mkdir -p "$OUT"
TIMEFORMAT='%R'

# Runs "$@" in the current directory; log to $OUT/$name.log, wall seconds appended as "wall_s=…".
logrun() {
    local name=$1; shift
    local t
    { t=$( { time "$@" > "$OUT/$name.log" 2>&1; } 2>&1 ); } 2>/dev/null
    local rc=$?
    echo "wall_s=$t" >> "$OUT/$name.log"
    printf '%-28s rc=%s wall=%ss\n' "$name" "$rc" "$t"
    grep -E '^(warning|error)|FAIL|passed|exceeds|^OK|^p11:' "$OUT/$name.log" | grep -v '✓' | sed 's/^/    /'
}

p4() {
    echo "== P4: one hisab"
    for d in p4_h350 p4_h341 p4_nopin; do
        cmp -s "$HERE/p4_h350/tests/p4_one_hisab.tcyr" "$HERE/$d/tests/p4_one_hisab.tcyr" || echo "  $d: test file drifted from p4_h350's"
        (cd "$HERE/$d" && cyrius deps > "$OUT/${d}_deps.log" 2>&1; grep '^note: hisab' "$OUT/${d}_deps.log" | sed "s/^/  $d: /")
        (cd "$HERE/$d" && logrun "${d}" cyrius test --bounds tests/p4_one_hisab.tcyr)
        (cd "$HERE/$d" && logrun "${d}_bvh" cyrius test --bounds tests/p4_goonj_bvh.tcyr)
    done
    # Static cross-check against the bundles at their tags (git show; nothing is checked out).
    local tmp
    tmp=$(mktemp -d)
    git -C "$REPOS/hisab" show 3.4.1:dist/hisab.cyr > "$tmp/hisab-3.4.1.cyr"
    git -C "$REPOS/hisab" show 3.5.0:dist/hisab.cyr > "$tmp/hisab-3.5.0.cyr"
    git -C "$REPOS/ushma" show 2.0.0:dist/ushma.cyr > "$tmp/ushma.cyr"
    git -C "$REPOS/prakash" show 2.15.2:dist/prakash.cyr > "$tmp/prakash.cyr"
    git -C "$REPOS/prakash" show 2.15.2:dist/prakash-fft.cyr > "$tmp/prakash-fft.cyr"
    git -C "$REPOS/pravash" show 2.0.1:dist/pravash.cyr > "$tmp/pravash.cyr"
    git -C "$REPOS/pravash" show 2.0.1:src/compute_ad.cyr > "$tmp/pravash-compute_ad.cyr"
    git -C "$REPOS/impetus" show 2.0.0:dist/impetus.cyr > "$tmp/impetus.cyr"
    git -C "$REPOS/impetus" show 2.0.0:dist/impetus-3d.cyr > "$tmp/impetus-3d.cyr"
    git -C "$REPOS/goonj" show 2.3.2:dist/goonj.cyr > "$tmp/goonj.cyr"
    (cd "$tmp" && python3 -I "$HERE/names.py" p4 hisab-3.4.1.cyr hisab-3.5.0.cyr ushma.cyr prakash.cyr prakash-fft.cyr \
        pravash.cyr pravash-compute_ad.cyr impetus.cyr impetus-3d.cyr goonj.cyr) > "$OUT/p4_static.log"
    rm -rf "$tmp"
    echo "  static scan: out/p4_static.log"
    grep -E '^fns in old|uses a (fn removed|name only)' "$OUT/p4_static.log" | sort | uniq -c | sed 's/^/    /'
}

p5() {
    echo "== P5: mabda on 6.7.18"
    local fold="$HOME/.cyrius/versions/6.7.18/lib/mabda.cyr"
    if git -C "$REPOS/mabda" show 4.2.0:dist/mabda.cyr | cmp -s - "$fold"; then
        echo "  stdlib fold lib/mabda.cyr == mabda tag 4.2.0 dist/mabda.cyr ($(sha256sum "$fold" | cut -c1-16)…, $(wc -c < "$fold") B)"
    else
        echo "  stdlib fold lib/mabda.cyr DIFFERS from mabda tag 4.2.0 dist/mabda.cyr"
    fi
    sed -n 2p "$fold" | sed 's/^/  fold header: /'
    for d in p5_fold p5_dep; do
        cmp -s "$HERE/p5_fold/tests/p5_mabda.tcyr" "$HERE/$d/tests/p5_mabda.tcyr" || echo "  $d: test file drifted"
        (cd "$HERE/$d" && cyrius deps > "$OUT/${d}_deps.log" 2>&1)
        for i in 1 2 3; do (cd "$HERE/$d" && logrun "${d}_run$i" cyrius -v test --bounds tests/p5_mabda.tcyr); done
        grep -h 'binary:' "$OUT/${d}_run1.log" | sed "s/^/  $d: /"
        local pad
        pad=$(cd "$HERE/$d" && headroom tests/p5_mabda.tcyr --bounds)
        echo "  $d: 24 MiB cap: largest pad that still preprocesses = $pad B -> expanded unit ~ $((25165824 - pad)) B (±4096)" | tee "$OUT/${d}_headroom.log"
    done
}

# A test unit's expanded size as the 24 MiB cap sees it: the largest comment pad that still preprocesses,
# found by bisection to 4 KiB (a pad past the cap stops at "expanded source exceeds 24MB"). size = 25165824 - pad.
# Run from the project directory; uses build/.
headroom() {
    local unit=$1 lo=0 hi=25165824 mid
    mkdir -p build
    while (( hi - lo > 4096 )); do
        mid=$(( (lo + hi) / 2 ))
        python3 -I -c "import sys; q, r = divmod(int(sys.argv[1]), 100); sys.stdout.write(('#' + 'p' * 98 + '\n') * q + (('#' + 'p' * (r - 2) + '\n') if r >= 2 else '\n' * r))" "$mid" > build/pad.cyr
        { echo 'include "build/pad.cyr"'; cat "$unit"; } > build/p11_pad.tcyr
        if cyrius test $2 build/p11_pad.tcyr 2>&1 | grep -q 'expanded source exceeds'; then hi=$mid; else lo=$mid; fi
    done
    rm -f build/pad.cyr build/p11_pad.tcyr
    echo "$lo"
}

p11() {
    echo "== P11: the full bundle"
    cd "$HERE/p11_full" || return 1
    mkdir -p build patched
    cyrius -v deps > "$OUT/p11_deps.log" 2>&1
    grep -E '^note|tag ' "$OUT/p11_deps.log" | sed 's/^/  /'
    # As declared: the test compile and the production build.
    logrun p11_test cyrius -v test --bounds tests/p11_full.tcyr
    logrun p11_build_asis env CYRIUS_DCE=1 cyrius build src/main.cyr build/p11_asis
    # Measurement-only unit: the same prepends, in the same order (from the -v listing), with ranga's two
    # arity-conflicting fns renamed rg_* in a copy. It is what lets the rest of P11 (run, sizes) be measured.
    sed -E 's/\b(un)?premultiply_alpha\b/rg_\1premultiply_alpha/g' lib/ranga.cyr > patched/ranga.cyr
    gen() {
        awk -v test="$2" '
          /^  stdlib: /            { print "include \"lib/" $2 ".cyr\""; next }
          /^  stdlib \(test\): /   { if (test == 1) print "include \"lib/" $3 ".cyr\""; next }
          /^  [a-z_-]+: [a-z_-]+\.cyr$/ { f = $2; if (f == "ranga.cyr") print "include \"patched/ranga.cyr\""; else print "include \"lib/" f "\""; next }
        ' "$1"
    }
    {
        echo "# GENERATED by ../run.sh from the -v prepend listing of tests/p11_full.tcyr; built with --no-deps."
        echo "# The P11 unit with ranga's premultiply_alpha / unpremultiply_alpha renamed rg_* (patched/ranga.cyr), the"
        echo "# one change that lets it compile. A measurement artifact, not a proposed fix."
        gen "$OUT/p11_test.log" 1
        sed -n '/^include "src/,$p' tests/p11_full.tcyr | sed 's/test_group("p11: /test_group("p11 patched: /'
    } > patched/p11_patched.tcyr
    {
        echo "# GENERATED by ../run.sh (see patched/p11_patched.tcyr); production scope: no assert / bench."
        gen "$OUT/p11_test.log" 0
        sed -n '/^include "src/,$p' src/main.cyr
    } > patched/main_patched.cyr
    for i in 1 2 3; do logrun "p11_patched_test_run$i" cyrius test --no-deps --bounds patched/p11_patched.tcyr; done
    for i in 1 2 3; do logrun "p11_patched_nodce_run$i" env CYRIUS_DCE=0 cyrius build --no-deps patched/main_patched.cyr build/p11_nodce; done
    for i in 1 2 3; do logrun "p11_patched_dce_run$i" env CYRIUS_DCE=1 cyrius build --no-deps patched/main_patched.cyr build/p11_dce; done
    ls -l build/p11_nodce build/p11_dce | awk '{print "  " $5 " B  " $9}'
    ./build/p11_dce | sed 's/^/  run: /'
    logrun p11_control_ranga_alone cyrius test --no-deps --bounds control/ranga_alone.tcyr
    local pad
    pad=$(headroom tests/p11_full.tcyr --bounds)
    echo "  24 MiB cap: largest pad that still preprocesses = $pad B -> expanded unit ~ $((25165824 - pad)) B (±4096)" | tee "$OUT/p11_headroom.log"
    # Names.
    python3 -I "$HERE/names.py" prefixes lib/*.cyr > "$OUT/p11_prefixes.log"
    python3 -I "$HERE/names.py" shared lib/mabda.cyr lib/chitra.cyr lib/prakash.cyr lib/ranga.cyr lib/impetus.cyr \
        lib/pravash.cyr lib/goonj.cyr lib/ushma.cyr lib/selah.cyr lib/agnodrm.cyr lib/samvada.cyr lib/hisab.cyr \
        lib/bayan.cyr lib/sandhi.cyr lib/sigil.cyr lib/sankoch.cyr lib/sakshi.cyr > "$OUT/p11_shared.log"
    grep -v ': 0$' "$OUT/p11_prefixes.log" | sed 's/^/  /'
    tail -1 "$OUT/p11_shared.log" | sed 's/^/  /'
    cd "$HERE" || return 1
}

# P12 (M6 step 2): mabda 4.5.0 as soorat's [deps.mabda]. The compile, the binary with and without DCE, the expanded
# size, and mabda's static data: the compiler's advisory prints a unit's total only past 128 KiB, so each unit gets a
# 128 KiB pad (`var _pad: i64[16384];`, 131,072 B, subtracted), and a unit with the same leaves but no mabda
# (--no-deps, the includes taken from the -v prepend listing) is the baseline.
p12() {
    echo "== P12: mabda 4.5.0 as a dependency"
    cd "$HERE/p12_mabda450" || return 1
    mkdir -p build
    cyrius -v deps > "$OUT/p12_deps.log" 2>&1
    grep -E 'tag 4' "$OUT/p12_deps.log" | sed 's/^/  /'
    if git -C "$REPOS/mabda" show 4.5.0:dist/mabda.cyr | cmp -s - lib/mabda.cyr; then
        echo "  lib/mabda.cyr == mabda tag 4.5.0 dist/mabda.cyr ($(sha256sum lib/mabda.cyr | cut -c1-16)…, $(wc -c < lib/mabda.cyr) B)"
    else
        echo "  lib/mabda.cyr DIFFERS from mabda tag 4.5.0 dist/mabda.cyr"
    fi
    for i in 1 2 3; do logrun "p12_run$i" cyrius -v test --bounds tests/p12_mabda.tcyr; done
    grep -h 'binary:\|unreachable fns' "$OUT/p12_run1.log" | sed 's/^/  /'
    # The prepends as includes; with_mabda=0 drops mabda's.
    gen() {
        awk -v mab="$2" '
          /^  stdlib: /            { print "include \"lib/" $2 ".cyr\""; next }
          /^  stdlib \(test\): /   { print "include \"lib/" $3 ".cyr\""; next }
          /^  mabda: mabda\.cyr$/  { if (mab == 1) print "include \"lib/mabda.cyr\""; next }
        ' "$1"
    }
    { gen "$OUT/p12_run1.log" 1; cat tests/p12_mabda.tcyr; echo 'var _pad: i64[16384];'; } > build/p12_pad.tcyr
    { gen "$OUT/p12_run1.log" 0; echo 'var _pad: i64[16384];'; echo 'alloc_init();'; echo 'assert(1 == 1, "baseline");'; echo 'var r = assert_summary();'; } \
        > build/p12_base.tcyr
    logrun p12_static cyrius test --no-deps --bounds build/p12_pad.tcyr
    logrun p12_static_base cyrius test --no-deps --bounds build/p12_base.tcyr
    local s1 s0
    s1=$(grep -o 'large static data ([0-9]*' "$OUT/p12_static.log" | grep -o '[0-9]*$')
    s0=$(grep -o 'large static data ([0-9]*' "$OUT/p12_static_base.log" | grep -o '[0-9]*$')
    echo "  static data: with mabda $((s1 - 131072)) B, the same leaves without $((s0 - 131072)) B: mabda adds $((s1 - s0)) B" \
        | tee "$OUT/p12_static_data.log"
    # A production unit: the test's includes and mabda_main, reachable from main.
    { sed '/^fn p5_main/,$d' tests/p12_mabda.tcyr
      echo 'fn main(never) { alloc_init(); if (never == 1) { mabda_main(0, 0); } return 0; }'
      echo 'var r = main(0);'
      echo 'sys_exit_group(r);'; } > build/p12_main.cyr
    for i in 1 2 3; do logrun "p12_build_nodce_run$i" env CYRIUS_DCE=0 cyrius build build/p12_main.cyr build/p12_nodce; done
    for i in 1 2 3; do logrun "p12_build_dce_run$i" env CYRIUS_DCE=1 cyrius build build/p12_main.cyr build/p12_dce; done
    ls -l build/p12_nodce build/p12_dce | awk '{print "  " $5 " B  " $9}'
    local pad
    pad=$(headroom tests/p12_mabda.tcyr --bounds)
    echo "  24 MiB cap: largest pad that still preprocesses = $pad B -> expanded unit ~ $((25165824 - pad)) B (±4096)" | tee "$OUT/p12_headroom.log"
    cd "$HERE" || return 1
}

# P31 (M6 part a): chitra 1.4.1, the decoder Texture::from_bytes needs, on soorat's own stdlib leaves; P12's method,
# the baseline dropping chitra and the sankoch zlib bundle it brings.
p31() {
    echo "== P31: chitra 1.4.1 as the gpu profile's image decoder"
    cd "$HERE/p31_chitra" || return 1
    mkdir -p build
    cyrius -v deps > "$OUT/p31_deps.log" 2>&1
    grep -E 'tag [0-9]' "$OUT/p31_deps.log" | sed 's/^/  /'
    wc -c lib/chitra.cyr lib/sankoch-zlib.cyr | sed 's/^/  /'
    for i in 1 2 3; do logrun "p31_run$i" cyrius -v test --bounds tests/p31_chitra.tcyr; done
    grep -h 'binary:\|unreachable fns' "$OUT/p31_run1.log" | sed 's/^/  /'
    gen() {
        awk -v dep="$2" '
          /^  stdlib: /            { print "include \"lib/" $2 ".cyr\""; next }
          /^  stdlib \(test\): /   { print "include \"lib/" $3 ".cyr\""; next }
          /^  (chitra|sankoch): [a-z_-]+\.cyr$/ { if (dep == 1) print "include \"lib/" $2 "\""; next }
        ' "$1"
    }
    { gen "$OUT/p31_run1.log" 1; cat tests/p31_chitra.tcyr; echo 'var _pad: i64[16384];'; } > build/p31_pad.tcyr
    { gen "$OUT/p31_run1.log" 0; echo 'var _pad: i64[16384];'; echo 'alloc_init();'; echo 'assert(1 == 1, "baseline");'; echo 'var r = assert_summary();'; } \
        > build/p31_base.tcyr
    logrun p31_static cyrius test --no-deps --bounds build/p31_pad.tcyr
    logrun p31_static_base cyrius test --no-deps --bounds build/p31_base.tcyr
    local s1 s0
    s1=$(grep -o 'large static data ([0-9]*' "$OUT/p31_static.log" | grep -o '[0-9]*$')
    s0=$(grep -o 'large static data ([0-9]*' "$OUT/p31_static_base.log" | grep -o '[0-9]*$')
    echo "  static data: with chitra $((s1 - 131072)) B, the same leaves without $((s0 - 131072)) B: chitra adds $((s1 - s0)) B" \
        | tee "$OUT/p31_static_data.log"
    { sed '/^fn p31_main/,$d' tests/p31_chitra.tcyr
      echo 'fn main(): i64 { alloc_init(); var e[8]; var img = chitra_image_decode(p31_png(), 70, &e); if (img == 0) { return 1; } return 0; }'
      echo 'var r = main();'
      echo 'sys_exit_group(r);'; } > build/p31_main.cyr
    { gen "$OUT/p31_run1.log" 0 | grep -v '"lib/assert.cyr"\|"lib/bench.cyr"'
      echo 'fn main(): i64 { alloc_init(); return 0; }'
      echo 'var r = main();'
      echo 'sys_exit_group(r);'; } > build/p31_main_base.cyr
    for i in 1 2 3; do logrun "p31_build_dce_run$i" env CYRIUS_DCE=1 cyrius build build/p31_main.cyr build/p31_dce; done
    logrun p31_build_nodce env CYRIUS_DCE=0 cyrius build build/p31_main.cyr build/p31_nodce
    logrun p31_build_base_dce env CYRIUS_DCE=1 cyrius build --no-deps build/p31_main_base.cyr build/p31_base_dce
    ls -l build/p31_nodce build/p31_dce build/p31_base_dce | awk '{print "  " $5 " B  " $9}'
    ./build/p31_dce; echo "  run: exit $? (0 = the PNG decoded)"
    cd "$HERE" || return 1
}

# P32 (M6 part a): ranga 2.4.0, which Texture::from_pixel_buffer reads, on soorat's own stdlib leaves; P31's method.
p32() {
    echo "== P32: ranga 2.4.0 as the ranga profile's dependency"
    cd "$HERE/p32_ranga" || return 1
    mkdir -p build
    cyrius -v deps > "$OUT/p32_deps.log" 2>&1
    grep -E 'tag [0-9]' "$OUT/p32_deps.log" | sed 's/^/  /'
    wc -c lib/ranga.cyr | sed 's/^/  /'
    for i in 1 2 3; do logrun "p32_run$i" cyrius -v test --bounds tests/p32_ranga.tcyr; done
    grep -h 'binary:\|unreachable fns' "$OUT/p32_run1.log" | sed 's/^/  /'
    gen() {
        awk -v dep="$2" '
          /^  stdlib: /            { print "include \"lib/" $2 ".cyr\""; next }
          /^  stdlib \(test\): /   { print "include \"lib/" $3 ".cyr\""; next }
          /^  ranga: ranga\.cyr$/  { if (dep == 1) print "include \"lib/ranga.cyr\""; next }
        ' "$1"
    }
    { gen "$OUT/p32_run1.log" 1; cat tests/p32_ranga.tcyr; echo 'var _pad: i64[16384];'; } > build/p32_pad.tcyr
    { gen "$OUT/p32_run1.log" 0; echo 'var _pad: i64[16384];'; echo 'alloc_init();'; echo 'assert(1 == 1, "baseline");'; echo 'var r = assert_summary();'; } \
        > build/p32_base.tcyr
    logrun p32_static cyrius test --no-deps --bounds build/p32_pad.tcyr
    logrun p32_static_base cyrius test --no-deps --bounds build/p32_base.tcyr
    local s1 s0
    s1=$(grep -o 'large static data ([0-9]*' "$OUT/p32_static.log" | grep -o '[0-9]*$')
    s0=$(grep -o 'large static data ([0-9]*' "$OUT/p32_static_base.log" | grep -o '[0-9]*$')
    echo "  static data: with ranga $((s1 - 131072)) B, the same leaves without $((s0 - 131072)) B: ranga adds $((s1 - s0)) B" \
        | tee "$OUT/p32_static_data.log"
    { echo 'fn main(): i64 { alloc_init(); var e[8]; var b = pixel_buffer_zeroed(2, 1, PF_RGBA8, &e); if (b == 0) { return 1; }'
      echo '    if (pixel_buffer_format(b) != PF_RGBA8 || pixel_buffer_len(b) != 8) { return 2; } return 0; }'
      echo 'var r = main();'
      echo 'sys_exit_group(r);'; } > build/p32_main.cyr
    { gen "$OUT/p32_run1.log" 0 | grep -v '"lib/assert.cyr"\|"lib/bench.cyr"'
      echo 'fn main(): i64 { alloc_init(); return 0; }'
      echo 'var r = main();'
      echo 'sys_exit_group(r);'; } > build/p32_main_base.cyr
    for i in 1 2 3; do logrun "p32_build_dce_run$i" env CYRIUS_DCE=1 cyrius build build/p32_main.cyr build/p32_dce; done
    logrun p32_build_nodce env CYRIUS_DCE=0 cyrius build build/p32_main.cyr build/p32_nodce
    logrun p32_build_base_dce env CYRIUS_DCE=1 cyrius build --no-deps build/p32_main_base.cyr build/p32_base_dce
    ls -l build/p32_nodce build/p32_dce build/p32_base_dce | awk '{print "  " $5 " B  " $9}'
    ./build/p32_dce; echo "  run: exit $? (0 = an RGBA8 PixelBuffer of 8 bytes)"
    cd "$HERE" || return 1
}

# P33 (M8 part e): selah 1.0.1, the screenshot profile's dependency, on soorat's own stdlib leaves; P32's method, the
# baseline dropping selah and the dependencies and leaves it brings.
p33() {
    echo "== P33: selah 1.0.1 as the screenshot profile's dependency"
    cd "$HERE/p33_selah" || return 1
    mkdir -p build
    cyrius -v deps > "$OUT/p33_deps.log" 2>&1
    grep -E 'tag [0-9]' "$OUT/p33_deps.log" | sed 's/^/  /'
    wc -c lib/selah.cyr lib/chitra.cyr lib/ranga.cyr lib/sankoch-zlib.cyr 2>/dev/null | sed 's/^/  /'
    for i in 1 2 3; do logrun "p33_run$i" cyrius -v test --bounds tests/p33_selah.tcyr; done
    grep -h 'binary:\|unreachable fns' "$OUT/p33_run1.log" | sed 's/^/  /'
    gen() {
        awk -v dep="$2" '
          /^  stdlib: /            { print "include \"lib/" $2 ".cyr\""; next }
          /^  stdlib \(test\): /   { print "include \"lib/" $3 ".cyr\""; next }
          /^  (selah|chitra|sankoch|ranga): [a-z_-]+\.cyr$/ { if (dep == 1) print "include \"lib/" $2 "\""; next }
        ' "$1"
    }
    { gen "$OUT/p33_run1.log" 1; cat tests/p33_selah.tcyr; echo 'var _pad: i64[16384];'; } > build/p33_pad.tcyr
    { for l in string fmt alloc vec str syscalls io args math ganita tagged result freelist sakshi fnptr assert bench; do
          echo "include \"lib/$l.cyr\""; done
      echo 'var _pad: i64[16384];'; echo 'alloc_init();'; echo 'assert(1 == 1, "baseline");'; echo 'var r = assert_summary();'; } \
        > build/p33_base.tcyr
    logrun p33_static cyrius test --no-deps --bounds build/p33_pad.tcyr
    logrun p33_static_base cyrius test --no-deps --bounds build/p33_base.tcyr
    local s1 s0
    s1=$(grep -o 'large static data ([0-9]*' "$OUT/p33_static.log" | grep -o '[0-9]*$')
    s0=$(grep -o 'large static data ([0-9]*' "$OUT/p33_static_base.log" | grep -o '[0-9]*$')
    echo "  static data: with selah $((s1 - 131072)) B, soorat's leaves without $((s0 - 131072)) B: selah adds $((s1 - s0)) B" \
        | tee "$OUT/p33_static_data.log"
    # Where it comes from: soorat's leaves plus one piece at a time, the same pad. sandhi is selah's HTTP client (daimon
    # and hoosh) and brings tls and sigil; the rest of the bundle's closure is bayan, random, chrono, chitra, ranga and
    # sankoch; selah's own modules are what is left. selah's core is the bundle cut at its module markers, less
    # http.cyr, capture.cyr and daimon.cyr and its sandhi include (the bundle L32 asks for; capture.cyr holds no static
    # data, its clipboard half none either), with the leaves its spawn and clipboard code use.
    awk '/^include "lib\/sandhi\.cyr"$/ { print "include \"lib/process.cyr\""; print "include \"lib/thread.cyr\"";
                                         print "include \"lib/hashmap.cyr\""; next }
         /^# --- [a-z_]+\.cyr ---$/      { cut = ($3 == "http.cyr" || $3 == "capture.cyr" || $3 == "daimon.cyr") }
         !cut' lib/selah.cyr > build/selah_core.cyr
    piece() {
        local n=$1 f s; shift
        { for f in string fmt alloc vec str syscalls io args math ganita tagged result freelist sakshi fnptr assert bench; do
              echo "include \"lib/$f.cyr\""; done
          for f in "$@"; do echo "include \"$f\""; done
          echo 'var _pad: i64[16384];'; echo 'alloc_init();'; echo 'assert(1 == 1, "piece");'; echo 'var r = assert_summary();'; } \
            > "build/p33_piece_$n.tcyr"
        logrun "p33_piece_$n" cyrius test --no-deps --bounds "build/p33_piece_$n.tcyr" > /dev/null
        s=$(grep -o 'large static data ([0-9]*' "$OUT/p33_piece_$n.log" | grep -o '[0-9]*$')
        echo "$((s - s0))"
    }
    local sigil tls sandhi bayan rest closure full core
    sigil=$(piece sigil lib/sigil.cyr)
    tls=$(piece tls lib/tls.cyr)
    sandhi=$(piece sandhi lib/sandhi.cyr)
    bayan=$(piece bayan lib/bayan.cyr)
    rest=$(piece rest lib/bayan.cyr lib/random.cyr lib/chrono.cyr lib/chitra.cyr lib/ranga.cyr lib/sankoch-zlib.cyr)
    closure=$(piece closure lib/sandhi.cyr lib/bayan.cyr lib/random.cyr lib/chrono.cyr lib/chitra.cyr lib/ranga.cyr \
        lib/sankoch-zlib.cyr)
    full=$(piece full lib/selah.cyr lib/chitra.cyr lib/ranga.cyr lib/sankoch-zlib.cyr)
    core=$(piece core build/selah_core.cyr lib/chitra.cyr lib/ranga.cyr lib/sankoch-zlib.cyr)
    { echo "  over soorat's leaves: sigil $sigil B, tls (with sigil) $tls B, sandhi (with tls, sigil) $sandhi B, bayan $bayan B"
      echo "  selah's closure less sandhi $rest B, with sandhi $closure B; selah's own modules $((full - closure)) B"
      echo "  the bundle $full B; selah's core (less http, capture, daimon and sandhi) $core B"; } \
        | tee -a "$OUT/p33_static_data.log"
    # soorat's gpu,ranga test compile (tests/screenshot.tcyr's includes, on the gate's leaves) alone, with the bundle,
    # and with selah's core: what a [lib.screenshot] compile holds. From the repository root, the bundles included by
    # their relative paths (their own includes resolve to ./lib or the pinned stdlib, as in any soorat compile).
    local root; root=$(cd "$HERE/../../.." && pwd)
    local g gs=""
    for g in none full core; do
        { sed -n '/^include/p' "$root/tests/screenshot.tcyr"
          [ "$g" = full ] && echo 'include "scripts/probes/bundle/p33_selah/lib/selah.cyr"'
          [ "$g" = core ] && echo 'include "scripts/probes/bundle/p33_selah/build/selah_core.cyr"'
          echo 'var _pad: i64[16384];'
          echo 'fn main() { alloc_init(); assert(1 == 1, "gpu"); return assert_summary(); }'
          echo 'var r = main();'; } > "$root/build/p33_gpu_$g.tcyr"
        (cd "$root" && logrun "p33_gpu_$g" cyrius test --bounds --features gpu,ranga "build/p33_gpu_$g.tcyr" > /dev/null)
        gs="$gs $g $(( $(grep -o 'large static data ([0-9]*' "$OUT/p33_gpu_$g.log" | grep -o '[0-9]*$') - 131072 )) B,"
    done
    echo "  soorat's gpu,ranga compile:${gs%,} (the advisory: 131072 B)" | tee -a "$OUT/p33_static_data.log"
    { gen "$OUT/p33_run1.log" 1 | grep -v '"lib/assert.cyr"\|"lib/bench.cyr"'
      sed -n '/^var _P33_PNG/,/^}/p' tests/p33_selah.tcyr
      echo 'fn main(): i64 { alloc_init(); var len = 0; var t, out = selah_annotate_image(p33_png(), 70, vec_new(), SL_FMT_PNG, &len);'
      echo '    if (is_ok(t) != 1) { return 1; } if (load32(out) != 0x474E5089) { return 2; } return 0; }'
      echo 'var r = main();'
      echo 'sys_exit_group(r);'; } > build/p33_main.cyr
    { for l in string fmt alloc vec str syscalls io args math ganita tagged result freelist sakshi fnptr; do
          echo "include \"lib/$l.cyr\""; done
      echo 'fn main(): i64 { alloc_init(); return 0; }'
      echo 'var r = main();'
      echo 'sys_exit_group(r);'; } > build/p33_main_base.cyr
    for i in 1 2 3; do logrun "p33_build_dce_run$i" env CYRIUS_DCE=1 cyrius build --no-deps build/p33_main.cyr build/p33_dce; done
    logrun p33_build_nodce env CYRIUS_DCE=0 cyrius build --no-deps build/p33_main.cyr build/p33_nodce
    logrun p33_build_base_dce env CYRIUS_DCE=1 cyrius build --no-deps build/p33_main_base.cyr build/p33_base_dce
    ls -l build/p33_nodce build/p33_dce build/p33_base_dce | awk '{print "  " $5 " B  " $9}'
    ./build/p33_dce; echo "  run: exit $? (0 = an annotated PNG)"
    python3 -I "$HERE/names.py" shared lib/selah.cyr "$root/lib/mabda.cyr" "$root/src/"*.cyr > "$OUT/p33_names.log" 2>&1
    echo "  names shared with mabda and soorat's src/: $(grep -c . "$OUT/p33_names.log") line(s) (out/p33_names.log)"
    cd "$HERE" || return 1
}

# P35 (M8 part e): selah 1.0.2's core bundle (dist/selah-core.cyr, the L32 fix), the screenshot profile's dependency;
# P33's method: static data on soorat's leaves, soorat's gpu,ranga compile with it, binaries, and the name scans.
p35() {
    echo "== P35: selah 1.0.2's core bundle as the screenshot profile's dependency"
    cd "$HERE/p35_selah_core" || return 1
    mkdir -p build
    cyrius -v deps > "$OUT/p35_deps.log" 2>&1
    wc -c lib/selah-core.cyr lib/chitra.cyr lib/ranga.cyr lib/sankoch-zlib.cyr 2>/dev/null | sed 's/^/  /'
    for i in 1 2 3; do logrun "p35_run$i" cyrius -v test --bounds tests/p35_selah_core.tcyr; done
    grep -h 'binary:' "$OUT/p35_run1.log" | sed 's/^/  /'
    gen() {
        awk '
          /^  stdlib: /            { print "include \"lib/" $2 ".cyr\""; next }
          /^  stdlib \(test\): /   { print "include \"lib/" $3 ".cyr\""; next }
          /^  (selah|chitra|sankoch|ranga): [a-z_-]+\.cyr$/ { print "include \"lib/" $2 "\""; next }
        ' "$1"
    }
    { gen "$OUT/p35_run1.log"; cat tests/p35_selah_core.tcyr; echo 'var _pad: i64[16384];'; } > build/p35_pad.tcyr
    { for l in string fmt alloc vec str syscalls io args math ganita tagged result freelist sakshi fnptr assert bench; do
          echo "include \"lib/$l.cyr\""; done
      echo 'var _pad: i64[16384];'; echo 'alloc_init();'; echo 'assert(1 == 1, "baseline");'; echo 'var r = assert_summary();'; } \
        > build/p35_base.tcyr
    logrun p35_static cyrius test --no-deps --bounds build/p35_pad.tcyr > /dev/null
    logrun p35_static_base cyrius test --no-deps --bounds build/p35_base.tcyr > /dev/null
    local s1 s0
    s1=$(grep -o 'large static data ([0-9]*' "$OUT/p35_static.log" | grep -o '[0-9]*$')
    s0=$(grep -o 'large static data ([0-9]*' "$OUT/p35_static_base.log" | grep -o '[0-9]*$')
    echo "  static data: with the core bundle $((s1 - 131072)) B, soorat's leaves without $((s0 - 131072)) B: it adds $((s1 - s0)) B" \
        | tee "$OUT/p35_static_data.log"
    # soorat's gpu,ranga test compile (tests/screenshot.tcyr's includes) alone and with the core bundle: what a
    # [lib.screenshot] compile holds. From the repository root, the bundle included by its relative path.
    local root; root=$(cd "$HERE/../../.." && pwd)
    local g gs=""
    for g in none core; do
        { sed -n '/^include/p' "$root/tests/screenshot.tcyr"
          [ "$g" = core ] && echo 'include "scripts/probes/bundle/p35_selah_core/lib/selah-core.cyr"'
          echo 'var _pad: i64[16384];'
          echo 'fn main() { alloc_init(); assert(1 == 1, "gpu"); return assert_summary(); }'
          echo 'var r = main();'; } > "$root/build/p35_gpu_$g.tcyr"
        (cd "$root" && logrun "p35_gpu_$g" cyrius test --bounds --features gpu,ranga "build/p35_gpu_$g.tcyr" > /dev/null)
        gs="$gs $g $(( $(grep -o 'large static data ([0-9]*' "$OUT/p35_gpu_$g.log" | grep -o '[0-9]*$') - 131072 )) B,"
    done
    echo "  soorat's gpu,ranga compile:${gs%,} (the advisory: 131072 B)" | tee -a "$OUT/p35_static_data.log"
    { gen "$OUT/p35_run1.log" | grep -v '"lib/assert.cyr"\|"lib/bench.cyr"'
      sed -n '/^var _P35_PNG/,/^}/p' tests/p35_selah_core.tcyr
      echo 'fn main(): i64 { alloc_init(); var len = 0; var t, out = selah_annotate_image(p35_png(), 70, vec_new(), SL_FMT_PNG, &len);'
      echo '    if (is_ok(t) != 1) { return 1; } if (load32(out) != 0x474E5089) { return 2; } return 0; }'
      echo 'var r = main();'
      echo 'sys_exit_group(r);'; } > build/p35_main.cyr
    { for l in string fmt alloc vec str syscalls io args math ganita tagged result freelist sakshi fnptr; do
          echo "include \"lib/$l.cyr\""; done
      echo 'fn main(): i64 { alloc_init(); return 0; }'
      echo 'var r = main();'
      echo 'sys_exit_group(r);'; } > build/p35_main_base.cyr
    for i in 1 2 3; do logrun "p35_build_dce_run$i" env CYRIUS_DCE=1 cyrius build --no-deps build/p35_main.cyr build/p35_dce; done
    logrun p35_build_nodce env CYRIUS_DCE=0 cyrius build --no-deps build/p35_main.cyr build/p35_nodce
    logrun p35_build_base_dce env CYRIUS_DCE=1 cyrius build --no-deps build/p35_main_base.cyr build/p35_base_dce
    ls -l build/p35_nodce build/p35_dce build/p35_base_dce | awk '{print "  " $5 " B  " $9}'
    ./build/p35_dce; echo "  run: exit $? (0 = an annotated PNG)"
    # Names: the core bundle against mabda and soorat's src/, then against the other optional dependencies' bundles
    # (which profiles it can share a compile with).
    python3 -I "$HERE/names.py" shared lib/selah-core.cyr "$root/lib/mabda.cyr" "$root/src/"*.cyr > "$OUT/p35_names.log" 2>&1
    echo "  names shared with mabda and soorat's src/: $(tail -1 "$OUT/p35_names.log")"
    local d
    for d in prakash goonj hisab ushma pravash impetus-3d; do
        python3 -I "$HERE/names.py" shared lib/selah-core.cyr lib/ranga.cyr "$root/lib/$d.cyr" > "$OUT/p35_names_$d.log" 2>&1
        echo "  names the core bundle or ranga shares with $d: $(tail -1 "$OUT/p35_names_$d.log")"
    done
    cd "$HERE" || return 1
}

# P36 (M9 part b): agnodrm 1.8.1's core bundle, the drm profile's dependency; P35's method: static data on soorat's
# leaves, soorat's core test compile with it (the drm profile is over the core), binaries, and the name scans.
p36() {
    echo "== P36: agnodrm 1.8.1's core bundle as the drm profile's dependency"
    cd "$HERE/p36_agnodrm" || return 1
    mkdir -p build
    cyrius -v deps > "$OUT/p36_deps.log" 2>&1
    wc -c lib/agnodrm-core.cyr | sed 's/^/  /'
    for i in 1 2 3; do logrun "p36_run$i" cyrius -v test --bounds tests/p36_agnodrm.tcyr; done
    grep -h 'binary:' "$OUT/p36_run1.log" | sed 's/^/  /'
    gen() {
        awk '
          /^  stdlib: /            { print "include \"lib/" $2 ".cyr\""; next }
          /^  stdlib \(test\): /   { print "include \"lib/" $3 ".cyr\""; next }
          /^  agnodrm: [a-z_-]+\.cyr$/ { print "include \"lib/" $2 "\""; next }
        ' "$1"
    }
    { gen "$OUT/p36_run1.log"; cat tests/p36_agnodrm.tcyr; echo 'var _pad: i64[16384];'; } > build/p36_pad.tcyr
    { for l in string fmt alloc vec str syscalls io args math ganita tagged result freelist sakshi fnptr assert bench; do
          echo "include \"lib/$l.cyr\""; done
      echo 'var _pad: i64[16384];'; echo 'alloc_init();'; echo 'assert(1 == 1, "baseline");'; echo 'var r = assert_summary();'; } \
        > build/p36_base.tcyr
    logrun p36_static cyrius test --no-deps --bounds build/p36_pad.tcyr > /dev/null
    logrun p36_static_base cyrius test --no-deps --bounds build/p36_base.tcyr > /dev/null
    local s1 s0
    s1=$(grep -o 'large static data ([0-9]*' "$OUT/p36_static.log" | grep -o '[0-9]*$')
    s0=$(grep -o 'large static data ([0-9]*' "$OUT/p36_static_base.log" | grep -o '[0-9]*$')
    echo "  static data: with agnodrm $((s1 - 131072)) B, soorat's leaves without $((s0 - 131072)) B: it adds $((s1 - s0)) B" \
        | tee "$OUT/p36_static_data.log"
    # soorat's core test compile (tests/lib.cyr, on the gate's leaves) alone and with agnodrm-core: what a [lib.drm]
    # test compile holds. From the repository root, the bundle included by its relative path.
    local root; root=$(cd "$HERE/../../.." && pwd)
    local g gs=""
    for g in none drm; do
        { echo 'include "tests/lib.cyr"'
          [ "$g" = drm ] && echo 'include "scripts/probes/bundle/p36_agnodrm/lib/agnodrm-core.cyr"'
          echo 'var _pad: i64[16384];'
          echo 'fn main() { alloc_init(); assert(1 == 1, "core"); return assert_summary(); }'
          echo 'var r = main();'; } > "$root/build/p36_core_$g.tcyr"
        (cd "$root" && logrun "p36_core_$g" cyrius test --bounds "build/p36_core_$g.tcyr" > /dev/null)
        gs="$gs $g $(( $(grep -o 'large static data ([0-9]*' "$OUT/p36_core_$g.log" | grep -o '[0-9]*$') - 131072 )) B,"
    done
    echo "  soorat's core test compile:${gs%,} (the advisory: 131072 B)" | tee -a "$OUT/p36_static_data.log"
    { gen "$OUT/p36_run1.log" | grep -v '"lib/assert.cyr"\|"lib/bench.cyr"'
      echo 'var _P36_CARDS: i64[64];'
      echo 'fn main(): i64 { alloc_init(); var t, n = drm_list_devices(&_P36_CARDS, 64); if (is_err_result(t) == 1) { return 0; }'
      echo '    var k = 0; while (k < n) { var ot, fd = drm_open(load64(&_P36_CARDS + k * 8));'
      echo '        if (is_err_result(ot) == 0) { var vt, v = drm_get_driver_version(fd); var ct, c = drm_get_capability(fd, DRM_CAP_PRIME); drm_close(fd); }'
      echo '        k = k + 1; } return 0; }'
      echo 'var r = main();'
      echo 'sys_exit_group(r);'; } > build/p36_main.cyr
    { for l in string fmt alloc vec str syscalls io args math ganita tagged result freelist sakshi fnptr; do
          echo "include \"lib/$l.cyr\""; done
      echo 'fn main(): i64 { alloc_init(); return 0; }'
      echo 'var r = main();'
      echo 'sys_exit_group(r);'; } > build/p36_main_base.cyr
    for i in 1 2 3; do logrun "p36_build_dce_run$i" env CYRIUS_DCE=1 cyrius build --no-deps build/p36_main.cyr build/p36_dce; done
    logrun p36_build_nodce env CYRIUS_DCE=0 cyrius build --no-deps build/p36_main.cyr build/p36_nodce
    logrun p36_build_base_dce env CYRIUS_DCE=1 cyrius build --no-deps build/p36_main_base.cyr build/p36_base_dce
    ls -l build/p36_nodce build/p36_dce build/p36_base_dce | awk '{print "  " $5 " B  " $9}'
    ./build/p36_dce; echo "  run: exit $? (0 = every card listed, opened, queried and closed)"
    # Names: agnodrm-core against mabda and soorat's src/, then against each other optional dependency's bundle.
    python3 -I "$HERE/names.py" shared lib/agnodrm-core.cyr "$root/lib/mabda.cyr" "$root/src/"*.cyr > "$OUT/p36_names.log" 2>&1
    echo "  names shared with mabda and soorat's src/: $(tail -1 "$OUT/p36_names.log")"
    local d
    for d in prakash goonj hisab ushma pravash impetus-3d ranga chitra sankoch-zlib selah-core bayan; do
        python3 -I "$HERE/names.py" shared lib/agnodrm-core.cyr "$root/lib/$d.cyr" > "$OUT/p36_names_$d.log" 2>&1
        echo "  names agnodrm-core shares with $d: $(tail -1 "$OUT/p36_names_$d.log")"
    done
    cd "$HERE" || return 1
}

case "${1:-all}" in
    p4) p4 ;;
    p5) p5 ;;
    p11) p11 ;;
    p12) p12 ;;
    p31) p31 ;;
    p32) p32 ;;
    p33) p33 ;;
    p35) p35 ;;
    p36) p36 ;;
    all) p4; p5; p11; p12; p31; p32; p33; p35; p36 ;;
    *) echo "usage: $0 [p4|p5|p11|p12|p31|p32|p33|p35|p36|all]"; exit 2 ;;
esac
