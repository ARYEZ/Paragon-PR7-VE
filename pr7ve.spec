# PyInstaller build of PR7-VE: pyinstaller pr7ve.spec  ->  dist/PR7-VE/PR7-VE.exe  (folder build: starts fast)
#
# The video engine travels with it: CI stages MLT and FFmpeg (MSYS2's builds, unmodified) into engine/ with
# tools/stage_engine.sh, and this spec copies that folder to _internal/engine, where mlt.engine_dir() looks.
#
# Windows Defender judges unknown, unsigned programs partly by how they look: a PyInstaller program with no file
# details and the stock (shared, much-copied) starter is a common false positive. So the .exe carries proper
# version details (Properties > Details), and CI builds PyInstaller's starter from source (see build.yml).
import re
import sys
from pathlib import Path

root = Path(SPECPATH)
version = re.search(r'__version__ = "(.+?)"', (root / "pr7ve" / "__init__.py").read_text()).group(1)
nums = tuple(int(x) for x in (version.split(".") + ["0", "0", "0"])[:4])
details = None
if sys.platform == "win32":  # version resources exist only in Windows programs
    from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                     VarFileInfo, VarStruct, VSVersionInfo)
    details = VSVersionInfo(
        ffi=FixedFileInfo(filevers=nums, prodvers=nums),
        kids=[StringFileInfo([StringTable("040904B0", [
            StringStruct("CompanyName", "Paragon"),
            StringStruct("FileDescription", "Paragon PR7-VE video editor"),
            StringStruct("FileVersion", version),
            StringStruct("InternalName", "PR7-VE"),
            StringStruct("LegalCopyright", "Paragon"),
            StringStruct("OriginalFilename", "PR7-VE.exe"),
            StringStruct("ProductName", "Paragon PR7-VE"),
            StringStruct("ProductVersion", version)])]),
              VarFileInfo([VarStruct("Translation", [1033, 1200])])])

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

engine = root / "engine"
if sys.platform == "win32" and not (engine / "bin").is_dir():
    raise SystemExit("engine/ is missing: run tools/stage_engine.sh engine in MSYS2's UCRT64 shell first")

a = Analysis(
    [str(root / "tools" / "launcher.py")],
    pathex=[str(root)],
    datas=[(str(root / "pr7ve" / "fonts"), "pr7ve/fonts"), (str(root / "pr7ve" / "icons"), "pr7ve/icons")]
          + ([(str(engine), "engine")] if engine.is_dir() else [])
          + collect_data_files("faster_whisper"),                 # its voice detector (Silero VAD, ONNX)
    binaries=collect_dynamic_libs("ctranslate2"),                 # Whisper's engine (CUDA used when it's there)
    # QtNetwork's local socket brings the running PR7-VE to the front when it's started again; QtMultimedia plays
    # the viewer's sound.
    # aaf2 (AAF import / export) is imported inside the functions that use it.
    hiddenimports=["PySide6.QtNetwork", "PySide6.QtMultimedia", "faster_whisper", "ctranslate2", "aaf2"],
    excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQml", "PySide6.QtQuick",
              "PySide6.QtPdf", "PySide6.QtPdfWidgets", "PySide6.Qt3DCore", "PIL"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="PR7-VE", console=False, upx=False,  # no UPX: packed
          icon=str(root / "pr7ve" / "icons" / "app.ico"), version=details)          # .exes look worse still
coll = COLLECT(exe, a.binaries, a.datas, name="PR7-VE", upx=False)
