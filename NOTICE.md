# Notices

- **MLT** (GNU LGPL 2.1; its `plusgpl` module GNU GPL v2+), PR7-VE's engine (Shotcut's and Kdenlive's), and
  **FFmpeg** with the codec libraries it uses (x264, x265, SVT-AV1, dav1d ...; MSYS2's FFmpeg is built with x264 and
  x265, which makes that build GNU GPL), shipped **unmodified** in `_internal\engine`: MSYS2's UCRT64 builds, as
  staged by `tools/stage_engine.sh`. `engine\PACKAGES.txt` lists every package and its version; their licences are in
  `engine\licenses`. The complete source code of each is published by MSYS2 at https://packages.msys2.org (the
  package's page links its source and build recipe) and upstream at https://github.com/mltframework/mlt and
  https://ffmpeg.org. PR7-VE loads MLT's C library with Python's ctypes; it contains none of their code.
- **Qt / PySide6** (LGPL v3), shipped unmodified as separate libraries (the window, and Qt Multimedia for the viewer's
  sound).
- **Inter** typeface (SIL Open Font License 1.1): `pr7ve/fonts/OFL-LICENSE.txt`.
- DaVinci Resolve is the model for how PR7-VE behaves; none of its code or artwork is used.
