#!/usr/bin/env bash
# Run in MSYS2's UCRT64 shell (CI): copies MLT (unmodified, MSYS2's build), the modules PR7-VE uses, their data, and
# every DLL they need into engine/ (bin, lib/mlt-7, share/mlt-7). Python then loads it with ctypes: no MSYS2 Python.
set -euo pipefail
OUT=${1:-engine}
P=/ucrt64
MODULES="core avformat xml plus plusgpl resample"
rm -rf "$OUT"; mkdir -p "$OUT/bin" "$OUT/lib/mlt-7" "$OUT/share"
cp "$P/bin/libmlt-7.dll" "$OUT/bin/"
for m in $MODULES; do cp "$P/lib/mlt-7/libmlt$m.dll" "$OUT/lib/mlt-7/"; done
cp -r "$P/share/mlt-7" "$OUT/share/"
cp "$P/bin/ffprobe.exe" "$OUT/bin/" 2>/dev/null || true
# every DLL from /ucrt64/bin they load, recursively (ntldd -R lists the whole tree)
for f in "$OUT"/bin/*.dll "$OUT"/bin/*.exe "$OUT"/lib/mlt-7/*.dll; do
  ntldd -R "$f" | grep -io "[a-z]:[^ ]*ucrt64[\\/]bin[\\/][^ ]*\.dll" || true
done | sort -u | while read -r dll; do cp -n "$(cygpath -u "$dll")" "$OUT/bin/"; done
echo "engine: $(ls "$OUT/bin" | wc -l) DLLs, $(du -sh "$OUT" | cut -f1)"
