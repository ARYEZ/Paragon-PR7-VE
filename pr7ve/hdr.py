"""HDR10 / HLG output (Resolve's DELIVER > Advanced: Color Space Tag Rec.2020, Gamma Tag ST2084 / HLG), no Qt, no MLT.

PR7-VE grades in Rec.709 (Gamma 2.4). For an HDR file the finished picture is mapped as BT.2408 says SDR content goes
into HDR: decode the 2.4 gamma, turn Rec.709 primaries into BT.2020, put SDR's white at REFERENCE_NITS (203) and
encode with PQ (ST 2084) or HLG; the file is tagged so players read it as HDR. The mapping is one 33^3 table
(avfilter.lut3d after everything else). MLT's pictures are 8-bit, so the 10-bit file has 8-bit steps."""
from __future__ import annotations

import hashlib
import os

import numpy as np

MODES = {"": "Off (SDR Rec.709)", "hdr10": "HDR10 (PQ, Rec.2020)", "hlg": "HLG (Rec.2020)"}
TAGS = {"hdr10": "smpte2084", "hlg": "arib-std-b67"}       # FFmpeg's color_trc names
REFERENCE_NITS = 203.0          # BT.2408: SDR / graphics white in an HDR picture
PQ_PEAK = 10000.0
HLG_WHITE = 0.75                # BT.2408: HLG's reference white signal

# Rec.709 -> BT.2020 primaries on linear light (ITU-R BT.2087)
M709_2020 = np.array([[0.6274, 0.3293, 0.0433],
                      [0.0691, 0.9195, 0.0114],
                      [0.0164, 0.0880, 0.8956]], np.float64)

_M1, _M2 = 2610 / 16384, 2523 / 4096 * 128
_C1, _C2, _C3 = 3424 / 4096, 2413 / 4096 * 32, 2392 / 4096 * 32
_A, _B, _C = 0.17883277, 0.28466892, 0.55991073


def pq(nits: np.ndarray) -> np.ndarray:
    """ST 2084's inverse EOTF: absolute luminance (cd/m2) -> signal 0..1."""
    y = np.clip(np.asarray(nits, np.float64) / PQ_PEAK, 0.0, 1.0) ** _M1
    return ((_C1 + _C2 * y) / (1 + _C3 * y)) ** _M2


def pq_nits(signal: np.ndarray) -> np.ndarray:
    """ST 2084's EOTF (for tests): signal -> cd/m2."""
    e = np.asarray(signal, np.float64) ** (1 / _M2)
    return PQ_PEAK * (np.maximum(e - _C1, 0) / (_C2 - _C3 * e)) ** (1 / _M1)


def hlg(e: np.ndarray) -> np.ndarray:
    """BT.2100 HLG OETF: scene light 0..1 -> signal 0..1."""
    e = np.clip(np.asarray(e, np.float64), 0.0, 1.0)
    return np.where(e <= 1 / 12, np.sqrt(3 * e), _A * np.log(np.maximum(12 * e - _B, 1e-12)) + _C)


HLG_SCALE = float((np.exp((HLG_WHITE - _C) / _A) + _B) / 12)     # scene light that HLG encodes as its white (0.265)


def convert(mode: str, rgb: np.ndarray) -> np.ndarray:
    """Rec.709 Gamma 2.4 RGB 0..1 -> the HDR signal (BT.2020 primaries)."""
    lin = np.clip(np.asarray(rgb, np.float64), 0.0, 1.0) ** 2.4
    wide = np.clip(lin @ M709_2020.T, 0.0, None)
    if mode == "hdr10":
        return pq(wide * REFERENCE_NITS)
    if mode == "hlg":
        return hlg(wide * HLG_SCALE)
    raise ValueError(f"Unknown HDR mode: {mode}")


def table(mode: str, size: int = 33) -> np.ndarray:
    axis = np.linspace(0.0, 1.0, size)
    b, g, r = np.meshgrid(axis, axis, axis, indexing="ij")
    return convert(mode, np.stack([r, g, b], axis=-1)).astype(np.float32)


def lut_file(mode: str, folder: str) -> str:
    """The table as a .cube in `folder`, made once per mode."""
    k = hashlib.sha1(f"hdr1|{mode}|{REFERENCE_NITS}".encode()).hexdigest()[:16]
    path = os.path.join(folder, f"hdr-{mode}-{k}.cube")
    if not os.path.exists(path):
        os.makedirs(folder, exist_ok=True)
        rows = table(mode).reshape(-1, 3)
        body = "\n".join(f"{x:.6f} {y:.6f} {z:.6f}" for x, y, z in rows.tolist())
        part = f"{path}.{os.getpid()}.part"
        with open(part, "w", encoding="ascii", newline="\n") as fh:
            fh.write(f"TITLE \"PR7-VE {MODES[mode]}\"\nLUT_3D_SIZE 33\n{body}\n")
        os.replace(part, path)
    return path


X265 = {"hdr10": "smpte2084", "hlg": "arib-std-b67"}


def tags(mode: str, encoder: str = "") -> dict:
    """The colour tags an HDR file carries (FFmpeg's names). x265 writes all three into the stream itself (VUI), with
    HDR10's repeat-headers for players that join late. MLT's `colorspace` 2020 as well: Windows' MLT 7.42 + FFmpeg 9
    otherwise tag the file with the matrix MLT converted with (BT.601 for SD), over x265's (0.396.0's CI); Linux's
    7.22 converts a grey the same either way."""
    out = {"color_primaries": "bt2020", "color_trc": TAGS[mode], "colorspace": 2020}
    if encoder == "libx265":
        out["x265-params"] = (f"colorprim=bt2020:transfer={X265[mode]}:colormatrix=bt2020nc:range=limited"
                              + (":hdr10=1:repeat-headers=1" if mode == "hdr10" else ""))
    return out
