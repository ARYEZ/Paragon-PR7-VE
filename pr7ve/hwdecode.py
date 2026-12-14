"""Hardware decoding (Resolve's Preferences > Decode Options: "Decode H.264/H.265 using NVIDIA"), no Qt.

MLT's avformat producer takes FFmpeg's hardware decoders through its resource's query string, escaped for a plain
file: "<path>\\?hwaccel=cuda" (`resource`). Asked for one that can't start (no card, no driver), it says
"av_hwdevice_ctx_create() failed" and decodes in software: a frame is never lost. Whether it really decodes on the
card is only in MLT's log, so `works` asks a separate process (`try_decoder`, run by `PR7-VE.exe --probe-decoder
NAME` or `python -m pr7ve.hwdecode NAME`, as deliver.py's NVENC probe), which also keeps a driver crash away from
the window.

Modes (the `hw_decode` setting): "auto" = NVIDIA when it works, then on Windows Direct3D 11 (any GPU) when it works,
else none; "nvidia" = NVIDIA when it works; "off" = never.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

MODES = {"auto": "Automatic", "nvidia": "NVIDIA", "off": "Off"}
DEFAULT = "auto"
METHODS = ("cuda", "d3d11va")            # what MLT 7 knows and PR7-VE tries (NVIDIA; Windows' own, any GPU)
SUCCESS = "av_hwdevice_ctx_create() success"     # MLT's info line when the device opened
LOG_INFO = 32                                    # MLT_LOG_INFO

_LOCK = threading.Lock()
_WORKS: dict[str, bool] = {}


def normal(mode) -> str:
    return mode if mode in MODES else DEFAULT


def resource(path: str, method: str | None) -> str:
    """The producer resource reading `path` with `method` ("" / None = software)."""
    return f"{path}\\?hwaccel={method}" if method else path


def candidates(mode: str, windows: bool | None = None) -> tuple[str, ...]:
    """The methods `mode` tries, in order."""
    windows = sys.platform == "win32" if windows is None else windows
    mode = normal(mode)
    if mode == "off":
        return ()
    if mode == "nvidia":
        return ("cuda",)
    return ("cuda", "d3d11va") if windows else ("cuda",)


def probe_command(method: str) -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "--probe-decoder", method]
    return [sys.executable, "-m", "pr7ve.hwdecode", method]


def works(method: str, run=None) -> bool:
    """Does `method` decode on this PC? Asked of a separate process once per run (`run` stands in for
    subprocess.run in tests)."""
    if method not in METHODS:
        return False
    if run is None and os.environ.get("PR7VE_NO_HW_PROBE"):    # tests: no probe processes (conftest)
        return False
    with _LOCK:
        if method not in _WORKS:
            run = run or subprocess.run
            try:
                r = run(probe_command(method), capture_output=True, timeout=60,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                text = (r.stderr or b"") + (r.stdout or b"")
                if isinstance(text, bytes):
                    text = text.decode("utf-8", "replace")
                _WORKS[method] = r.returncode == 0 and SUCCESS in text
            except (OSError, subprocess.TimeoutExpired):
                _WORKS[method] = False
        return _WORKS[method]


def forget():
    """Probe again next time (tests)."""
    with _LOCK:
        _WORKS.clear()


def method(mode: str, run=None, windows: bool | None = None) -> str | None:
    """The method `mode` uses on this PC, or None (software)."""
    for m in candidates(mode, windows):
        if works(m, run):
            return m
    return None


def describe(mode: str, chosen: str | None) -> str:
    names = {"cuda": "NVIDIA (NVDEC)", "d3d11va": "Direct3D 11"}
    if normal(mode) == "off":
        return "Hardware decoding is off: the processor decodes."
    if chosen:
        return f"Decoding on the graphics card: {names[chosen]}."
    if normal(mode) == "nvidia":
        return "No NVIDIA decoder here: the processor decodes."
    return "No hardware decoder here: the processor decodes."


def try_decoder(method: str) -> bool:
    """Run in the probe process only: write a short H.264 file, read it with `method` with MLT's log at info level
    (the parent looks for SUCCESS in it) and check the pictures match the software decode."""
    from . import mlt, sample
    d = tempfile.mkdtemp(prefix="pr7ve-hwdec-")
    path = os.path.join(d, "probe.mp4")
    eng = None
    try:
        sample.write(path, [("#c81e32", 6), ("#e66e1e", 6)], size=(256, 144))
        eng = mlt.Engine(256, 144, (25, 1))
        plain = eng.media(path)
        want = [plain.picture(f, 256, 144).pixel(128, 72) for f in (2, 9)]
        plain.close()
        mlt._lib.mlt_log_set_level(LOG_INFO)
        hw = eng.media(resource(path, method))
        got = [hw.picture(f, 256, 144).pixel(128, 72) for f in (2, 9)]
        hw.close()
        sys.stderr.flush()
        return all(max(abs(a - b) for a, b in zip(w, g)) <= 12 for w, g in zip(want, got))
    except Exception:  # noqa: BLE001 - the probe answers no, never an error
        return False
    finally:
        if eng is not None:
            eng.close()
        for f in Path(d).glob("*"):
            try:
                f.unlink()
            except OSError:
                pass


if __name__ == "__main__":
    sys.exit(0 if len(sys.argv) == 2 and try_decoder(sys.argv[1]) else 1)
