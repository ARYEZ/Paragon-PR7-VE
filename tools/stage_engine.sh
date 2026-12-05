#!/usr/bin/env bash
# Run in MSYS2's UCRT64 shell (CI): copies MLT (unmodified, MSYS2's build), the modules PR7-VE uses, their data, and
# every DLL they need into engine/ (bin, lib/mlt-7, share/mlt-7). Python then loads it with ctypes: no MSYS2 Python.
set -euo pipefail
OUT=${1:-engine}
P=/ucrt64
MODULES="core avformat xml plus plusgpl resample"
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
cp "$P/bin/ffprobe.exe" "$OUT/bin/" 2>/dev/null || true
# every DLL from /ucrt64/bin they load, recursively (ntldd -R lists the whole tree)
for f in "$OUT"/bin/*.dll "$OUT"/bin/*.exe "$OUT"/lib/mlt-7/*.dll; do
  ntldd -R "$f" | grep -io "[a-z]:[^ ]*ucrt64[\\/]bin[\\/][^ ]*\.dll" || true
done | sort -u | while read -r dll; do cp -n "$(cygpath -u "$dll")" "$OUT/bin/"; done
# a module with a missing DLL is skipped by MLT without a word: refuse to stage one
# (each module's own imports; Windows' API-set names api-ms-win-* / ext-ms-win-* never resolve in ntldd and are fine)
missing=$(for f in "$OUT"/lib/mlt-7/*.dll; do
  ntldd "$f" | grep -i "not found" | grep -viE "^\s*(api|ext)-ms-win-" | sed "s|^|$(basename "$f"): |"
done | sort -u)
[ -z "$missing" ] || { echo "missing DLLs:"; echo "$missing"; exit 1; }
echo "engine: $(ls "$OUT/bin" | wc -l) DLLs, $(du -sh "$OUT" | cut -f1)"
