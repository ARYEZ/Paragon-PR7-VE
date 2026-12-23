#!/usr/bin/env bash
# Run in MSYS2's UCRT64 shell (CI): copies MLT (unmodified, MSYS2's build), the modules PR7-VE uses, their data, and
# every DLL they need into engine/ (bin, lib/mlt-7, share/mlt-7). Python then loads it with ctypes: no MSYS2 Python.
set -euo pipefail
OUT=${1:-engine}
P=/ucrt64
MODULES="core avformat xml plus plusgpl resample normalize sox rubberband frei0r"   # normalize: the volume filter;
# sox: the EQ; rubberband: timewarp's pitch correction (rbpitch); frei0r: composite modes (its cairoblend plugin)
FREI0R="cairoblend select0r"   # composite modes; the COLOR qualifier
# where MSYS2's package put things (asked, not guessed: the folders differ between MLT builds)
FILES=$(pacman -Ql mingw-w64-ucrt-x86_64-mlt | awk '{print $2}')
LIB=$(echo "$FILES" | grep -iE '/bin/libmlt-?7\.dll$' | head -1)
CORE=$(echo "$FILES" | grep -iE '/libmltcore\.dll$' | head -1)
DATA=$(echo "$FILES" | grep -iE '/share/mlt[^/]*/profiles/$' | head -1)
echo "library: $LIB"; echo "modules: $(dirname "$CORE")"; echo "data: $(dirname "$DATA")"
[ -n "$LIB" ] && [ -n "$CORE" ] && [ -n "$DATA" ] || { echo "MLT's layout not found"; echo "$FILES" | grep -iE 'dll$|profiles/$' | head -40; exit 1; }
rm -rf "$OUT"; mkdir -p "$OUT/bin" "$OUT/lib/mlt-7" "$OUT/share/mlt-7"
cp "$LIB" "$OUT/bin/"
for m in $MODULES; do cp "$(dirname "$CORE")/libmlt$m.dll" "$OUT/lib/mlt-7/"; done
cp -r "$(dirname "$DATA")"/. "$OUT/share/mlt-7/"
# frei0r's plugins are separate DLLs the frei0r module loads from FREI0R_PATH (mlt.py points it at lib/frei0r-1)
mkdir -p "$OUT/lib/frei0r-1"
for f in $FREI0R; do
  src=$(pacman -Ql mingw-w64-ucrt-x86_64-frei0r-plugins | awk '{print $2}' | grep -iE "/$f\.dll$" | head -1)
  [ -n "$src" ] || { echo "frei0r plugin $f not found"; pacman -Ql mingw-w64-ucrt-x86_64-frei0r-plugins | head -20; exit 1; }
  cp "$src" "$OUT/lib/frei0r-1/"
done
cp "$P/bin/ffprobe.exe" "$OUT/bin/" 2>/dev/null || true
cp "$P/bin/ffmpeg.exe" "$OUT/bin/"    # DELIVER remuxes embedded captions with it (deliver.embed_captions)
# PR7-VE's one change to MLT: its swscale filter with the RGB fix (engine_patch/pr7ve_scale.c), first among the rescalers
"$(dirname "$0")/build_scaler.sh" "$OUT"
# every DLL from /ucrt64/bin they load, recursively (ntldd -R lists the whole tree)
for f in "$OUT"/bin/*.dll "$OUT"/bin/*.exe "$OUT"/lib/mlt-7/*.dll "$OUT"/lib/frei0r-1/*.dll; do
  ntldd -R "$f" | grep -io "[a-z]:[^ ]*ucrt64[\\/]bin[\\/][^ ]*\.dll" || true
done | sort -u | while read -r dll; do cp -n "$(cygpath -u "$dll")" "$OUT/bin/"; done
# a module with a missing DLL is skipped by MLT without a word: every DLL a module or our DLLs import must be in
# engine/bin or be Windows' own (System32; api-ms-win-* / ext-ms-win-* are API sets, always there)
SYS=$(cygpath -u "$SYSTEMROOT")/System32
missing=""
for f in "$OUT"/bin/*.dll "$OUT"/lib/mlt-7/*.dll "$OUT"/lib/frei0r-1/*.dll; do
  for dll in $(ntldd "$f" | awk '{print $1}'); do
    case "${dll,,}" in api-ms-win-*|ext-ms-win-*) continue;; esac
    if [ ! -e "$OUT/bin/$dll" ] && [ ! -e "$SYS/$dll" ] && [ ! -e "$SYS/${dll,,}" ]; then
      missing+="$(basename "$f") needs $dll"$'\n'
    fi
  done
done
if [ -n "$missing" ]; then echo "missing DLLs:"; printf "%s" "$missing" | sort -u; exit 1; fi
echo "engine: $(ls "$OUT/bin" | wc -l) DLLs, $(du -sh "$OUT" | cut -f1)"
# what's in it and under which licences: the MSYS2 package (and version) of every file, and those packages' licence
# files (MLT is LGPL with GPL modules; MSYS2's FFmpeg is built with x264 / x265, so GPL: their sources are MSYS2's,
# https://packages.msys2.org, at the versions listed)
mkdir -p "$OUT/licenses"
for f in "$OUT"/bin/* "$OUT"/lib/mlt-7/* "$OUT"/lib/frei0r-1/*; do
  pacman -Qqo "$P/bin/$(basename "$f")" 2>/dev/null || pacman -Qqo "$(dirname "$CORE")/$(basename "$f")" 2>/dev/null \
    || pacman -Qqo "$P/lib/frei0r-1/$(basename "$f")" 2>/dev/null || true
done | sort -u > "$OUT/packages.lst"
{ echo "The engine folder: unmodified MSYS2 (UCRT64) builds, plus lib/mlt-7/libmltpr7ve.dll (MLT's swscale filter with"
  echo "PR7-VE's RGB fix, LGPL 2.1: engine_patch/pr7ve_scale.c in PR7-VE's source) listed first in share/mlt-7's"
  echo "rescalers. Package, version (source: https://packages.msys2.org):"
  xargs -a "$OUT/packages.lst" pacman -Q; } > "$OUT/PACKAGES.txt"
while read -r pkg; do
  short=${pkg#mingw-w64-ucrt-x86_64-}
  [ -d "$P/share/licenses/$short" ] && cp -r "$P/share/licenses/$short" "$OUT/licenses/" || true
done < "$OUT/packages.lst"
rm "$OUT/packages.lst"
echo "packages: $(($(wc -l < "$OUT/PACKAGES.txt") - 1)), licence folders: $(ls "$OUT/licenses" | wc -l)"
