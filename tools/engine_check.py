"""Why MLT makes no clips: loads every module DLL on its own (naming a missing dependency), then asks MLT itself with
its debug log on. CI runs it when the engine tests fail."""
import ctypes
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pr7ve import mlt  # noqa: E402

root = mlt.engine_dir()
print("engine:", root)
if root and os.name == "nt":
    os.add_dll_directory(str(root / "bin"))
    os.environ["PATH"] = str(root / "bin") + os.pathsep + os.environ["PATH"]
    for d in sorted((root / "lib").glob("*/*.dll")):
        try:
            ctypes.CDLL(str(d))
            print("loads:", d.name)
        except OSError as e:
            print("FAILS:", d.name, e)
lib = mlt._load()
print("MLT_REPOSITORY", os.environ.get("MLT_REPOSITORY"), "MLT_DATA", os.environ.get("MLT_DATA"))
lib.mlt_log_set_level.argtypes = [ctypes.c_int]
lib.mlt_log_set_level(48)                       # MLT_LOG_DEBUG
e = mlt.Engine(320, 180)
for what in ("color:#ff0000", "colour:red", "tone:"):
    p = lib.mlt_factory_producer(e.profile, None, what.encode())
    print(what, "->", "ok" if p else "NONE")
p = lib.mlt_factory_producer(e.profile, b"color", b"#ff0000")
print("color directly ->", "ok" if p else "NONE")
