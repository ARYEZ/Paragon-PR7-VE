#!/usr/bin/env bash
# Builds engine_patch/pr7ve_scale.c (MLT's swscale filter with PR7-VE's RGB fix) into ENGINE's modules folder and
# lists it first among MLT's rescalers in ENGINE's loader files, so every clip MLT resizes goes through it.
# CI (MSYS2 UCRT64) runs it from stage_engine.sh; tests here run it against a local MLT 7.42 build:
#   tools/build_scaler.sh ENGINE [module suffix: dll (default) | so]
set -euo pipefail
OUT=${1:?engine folder}
EXT=${2:-dll}
HERE=$(cd "$(dirname "$0")/.." && pwd)
MODS="$OUT/lib/mlt-7"
[ -d "$MODS" ] || MODS="$OUT/lib/mlt"
DATA="$OUT/share/mlt-7"
[ -d "$DATA" ] || DATA="$OUT/share/mlt"
# shellcheck disable=SC2046
gcc -O2 -shared -fPIC -o "$MODS/libmltpr7ve.$EXT" "$HERE/engine_patch/pr7ve_scale.c" \
  $(pkg-config --cflags --libs mlt-framework-7 libswscale libavformat libavutil)
for f in "$DATA/core/loader.ini" "$DATA/chain_normalizers.ini"; do
  [ -f "$f" ] || continue
  grep -q "pr7ve_swscale" "$f" || sed -i 's/^rescaler=\(movit\.resample,\)\?/rescaler=\1pr7ve_swscale,/' "$f"
  grep -q "^rescaler=.*pr7ve_swscale" "$f" || { echo "rescaler line not changed in $f"; cat "$f"; exit 1; }
  grep "^rescaler=" "$f"
done
