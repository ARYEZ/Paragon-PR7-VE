"""Check a real install of PR7-VE-Setup.exe (CI, Windows): verify_install.py installed|uninstalled

`installed`: the files (the bundled MLT / FFmpeg engine included), the Start menu entry, the uninstall entry, the .pr7ve
file type, the installed exe's encoder check (the software H.264 encoder works; NVENC answers without hanging, the
runner has no NVIDIA card) and its --selftest: a clip written by the bundled engine, imported, cut and dissolved in the
real window, rendered through the DELIVER queue and read back frame by frame.
`uninstalled`: all of it gone."""
import json
import os
import subprocess
import sys
import tempfile
import time
import winreg
from pathlib import Path

HKCU = winreg.HKEY_CURRENT_USER
APP = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "PR7-VE"
SHORTCUT = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Paragon PR7-VE.lnk"
UNINSTALL = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{81B0A48F-F199-4B8E-879D-41691F6BD453}_is1"
PROGID = r"Software\Classes\Paragon.PR7VE.Project"


def value(root, path, name=""):
    try:
        with winreg.OpenKey(root, path) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def check(ok, what, p):
    print(("ok    " if ok else "FAIL  ") + what)
    if not ok:
        p.append(what)


def installed():
    p = []
    exe = APP / "PR7-VE.exe"
    engine = APP / "_internal" / "engine"
    for f in (exe, APP / "unins000.exe", APP / "_internal" / "pr7ve" / "fonts" / "Inter-Regular.ttf",
              engine / "bin" / "libmlt-7.dll", engine / "lib" / "mlt-7" / "libmltavformat.dll",
              engine / "share" / "mlt-7" / "profiles"):
        check(f.exists(), f"file {f}", p)
    check(SHORTCUT.is_file(), "Start menu shortcut", p)
    check(value(HKCU, UNINSTALL, "DisplayName") == "Paragon PR7-VE", "Installed apps entry", p)
    check(value(HKCU, r"Software\Classes\.pr7ve") == "Paragon.PR7VE.Project", ".pr7ve is a PR7-VE project", p)
    command = value(HKCU, PROGID + r"\shell\open\command") or ""
    check(str(exe).lower() in command.lower() and "%1" in command, f"projects open in PR7-VE ({command})", p)
    r = subprocess.run([str(exe), "--probe-encoder", "libx264"], timeout=120, check=False)
    check(r.returncode == 0, f"the installed exe encodes H.264 (--probe-encoder libx264 answered {r.returncode})", p)
    start = time.time()
    try:
        r = subprocess.run([str(exe), "--probe-encoder", "h264_nvenc"], timeout=120, check=False)
        check(True, f"NVENC answered {r.returncode} in {time.time() - start:.0f} s (no NVIDIA card here: not 0 expected)",
              p)
    except subprocess.TimeoutExpired:
        check(False, "NVENC's check hung", p)
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "out.json"
        try:
            subprocess.run([str(exe), "--selftest", str(out)], timeout=900, check=False)
        except subprocess.TimeoutExpired:
            pass
        got = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
        if "error" in got:
            print(got["error"])
            print(got.get("trace", ""))
        print(json.dumps({k: v for k, v in got.items() if k != "trace"}, indent=1))
        check(str(engine).lower() in str(got.get("engine", "")).lower(), "it uses the bundled engine", p)
        check(got.get("clips") == 3, "it cuts the timeline (3 clips after a split)", p)
        check(got.get("job") == "done" and got.get("frames") == 60 and got.get("codec") == "hevc",
              "it renders the In / Out range to H.265 (60 frames)", p)
        check(got.get("colours_ok") is True, "the render's frames are the source frames it should show", p)
        check(got.get("fonts") is True, "its fonts load", p)
    return p


def uninstalled():
    deadline = time.time() + 60
    while True:
        p = []
        check(not (APP / "PR7-VE.exe").exists(), "program files removed", p)
        check(not SHORTCUT.exists(), "Start menu shortcut removed", p)
        check(value(HKCU, UNINSTALL, "DisplayName") is None, "Installed apps entry removed", p)
        check(value(HKCU, PROGID) is None and value(HKCU, r"Software\Classes\.pr7ve") is None,
              "the .pr7ve file type removed", p)
        if not p or time.time() > deadline:
            return p
        print("... waiting for the uninstaller to finish")
        time.sleep(3)


if __name__ == "__main__":
    problems = {"installed": installed, "uninstalled": uninstalled}[sys.argv[1]]()
    print("\nALL OK" if not problems else f"\n{len(problems)} problem(s)")
    sys.exit(1 if problems else 0)
