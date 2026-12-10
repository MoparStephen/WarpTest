#!/bin/sh
# Build a test variant of WarpTest in a scratch copy and run it headless in Nuance, on
# a hidden desktop so it never takes focus.
# usage: tools/run_test.sh <scratch dir> ["<TEST defines>"] [seconds] [log pattern to stop at]
#   default defines: -DTEST_LOG -DTEST_AUTOPLAY -DTEST_DUMP (all seven warps, ~60 s)
# NUANCE: the Nuance.exe to use (required). NUANCE_CHIP / NUANCE_THREADS pass straight
# through if that build reads them.
# The results (warptest_log.txt, frame dumps) land in the scratch dir.
set -e
here=$(cd "$(dirname "$0")" && pwd)
repo=$(dirname "$here")
dir=$1; defs=${2:--DTEST_LOG -DTEST_AUTOPLAY -DTEST_DUMP}; secs=${3:-90}; pat=${4:-done}
[ -n "$dir" ] && [ -n "$NUANCE" ] || { echo "usage: NUANCE=<Nuance.exe> $0 <scratch dir> [\"<TEST defines>\"] [seconds] [pattern]"; exit 1; }
mkdir -p "$dir"
cp "$repo"/*.c "$repo"/*.h "$repo"/Makefile "$dir"/
cp -r "$repo/tutorial" "$repo/tools" "$dir"/
cd "$dir"
rm -rf ./*.o ./*.cof ./warptest_log.txt ./warp*_o*.raw gen
gmake TEST="$defs" warptest.cof </dev/null 2>&1 | grep -iE "error|undefined" || true
[ -f warptest.cof ] || { echo "build failed"; exit 1; }
powershell -ExecutionPolicy Bypass -File "$(cygpath -w "$here/nuance_hidden.ps1")" \
    -Program "$(cygpath -w "$dir/warptest.cof")" -Nuance "$(cygpath -w "$NUANCE")" \
    -Seconds "$secs" -Pattern "$pat" -Log warptest_log.txt
