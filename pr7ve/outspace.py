"""Resolve's Color Management > Output color space (Project Settings), no Qt, no MLT.

The timeline works in Rec.709 Gamma 2.4 (as Resolve's default "DaVinci YRGB" project); the output space changes what
the viewer shows and what DELIVER writes: the picture decoded from Gamma 2.4, its gamut turned (Rec.709 -> P3-D65 /
Rec.2020, Bradford-free since all are D65) and encoded with the space's curve. One 33^3 LUT laid on the whole
timeline after Output Sizing and Blanking (the timeline grade stays in the working space)."""
from __future__ import annotations

import hashlib
import os

import numpy as np

SPACES = {"rec709": "Rec.709 Gamma 2.4", "rec709_22": "Rec.709 Gamma 2.2", "srgb": "sRGB",
          "p3d65": "P3-D65 (Gamma 2.6)", "rec2020": "Rec.2020 Gamma 2.4"}
DEFAULT = "rec709"
# Rec.709 linear RGB -> the target primaries' linear RGB (both D65)
_709_TO_P3 = np.array([[0.822462, 0.177538, 0.0], [0.033194, 0.966806, 0.0], [0.017083, 0.072397, 0.910520]])
_709_TO_2020 = np.array([[0.627404, 0.329283, 0.043313], [0.069097, 0.919540, 0.011362],
                         [0.016391, 0.088013, 0.895595]])
_GAMUT = {"p3d65": _709_TO_P3, "rec2020": _709_TO_2020}
_GAMMA = {"rec709_22": 2.2, "p3d65": 2.6, "rec2020": 2.4}


def normal(space) -> str:
    return space if space in SPACES else DEFAULT


def srgb_encode(lin: np.ndarray) -> np.ndarray:
    lin = np.clip(lin, 0.0, 1.0)
    return np.where(lin <= 0.0031308, lin * 12.92, 1.055 * np.power(lin, 1 / 2.4) - 0.055)


def convert(space: str, rgb: np.ndarray) -> np.ndarray:
    """Rec.709 Gamma 2.4 signal (0..1) -> the space's signal."""
    space = normal(space)
    if space == DEFAULT:
        return np.asarray(rgb, float)
    lin = np.power(np.clip(np.asarray(rgb, float), 0.0, 1.0), 2.4)
    if space in _GAMUT:
        lin = np.clip(lin @ _GAMUT[space].T, 0.0, 1.0)
    if space == "srgb":
        return srgb_encode(lin)
    return np.power(lin, 1 / _GAMMA[space])


def table(space: str, size: int = 33) -> np.ndarray:
    axis = np.linspace(0.0, 1.0, size)
    b, g, r = np.meshgrid(axis, axis, axis, indexing="ij")
    return convert(space, np.stack([r, g, b], axis=-1)).astype(np.float32)


def lut_file(space: str, folder: str) -> str | None:
    """The space's .cube in `folder` (made once); None for the working space itself."""
    space = normal(space)
    if space == DEFAULT:
        return None
    k = hashlib.sha1(f"out1|{space}".encode()).hexdigest()[:16]
    path = os.path.join(folder, f"out-{space}-{k}.cube")
    if not os.path.exists(path):
        os.makedirs(folder, exist_ok=True)
        rows = table(space).reshape(-1, 3)
        body = "\n".join(f"{x:.6f} {y:.6f} {z:.6f}" for x, y, z in rows.tolist())
        part = f"{path}.{os.getpid()}.part"
        with open(part, "w", encoding="ascii", newline="\n") as fh:
            fh.write(f"TITLE \"PR7-VE {SPACES[space]}\"\nLUT_3D_SIZE 33\n{body}\n")
        os.replace(part, path)
    return path
