"""Pictures laid over a clip by MLT's `watermark` filter (no Qt, no MLT): Resolve's Grid, drawn here with numpy at the
engine's size into an RGBA PNG (written with zlib: no Pillow in the build) and kept in the map folder by what it holds,
so a build never draws the same picture twice."""
from __future__ import annotations

import hashlib
import json
import os
import struct
import tempfile
import zlib

import numpy as np

VERSION = 1


def _folder() -> str:
    d = os.environ.get("PR7VE_LUMAS") or os.path.join(tempfile.gettempdir(), "pr7ve-lumas")
    os.makedirs(d, exist_ok=True)
    return d


def write_png(path: str, rgba: np.ndarray):
    """An 8-bit RGBA PNG, written through a .part name then os.replace."""
    h, w, _ = rgba.shape
    rows = np.concatenate([np.zeros((h, 1), np.uint8), rgba.reshape(h, w * 4)], axis=1)   # filter byte 0 per row

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows.tobytes(), 6)) + chunk(b"IEND", b""))
    tmp = f"{path}.{os.getpid()}.part"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def _coverage(n: int, starts: np.ndarray, width: float) -> np.ndarray:
    """How much of each of n pixels the bands [start, start + width) cover (0..1; anti-aliased edges)."""
    px = np.arange(n, dtype=np.float64)[:, None]
    cover = np.clip(np.minimum(px + 1, starts[None, :] + width) - np.maximum(px, starts[None, :]), 0.0, 1.0)
    return np.clip(cover.sum(axis=1), 0.0, 1.0)


def grid_lines(size: float, cell: float, offset: float, width: float) -> np.ndarray:
    """Where the lines start along one side of `size` pixels: every `cell` px, moved by `offset` (a share of a cell),
    each line centred on its place and `width` px wide; enough lines to cover the edges."""
    first = (offset % 1.0) * cell - width / 2
    k = np.arange(-1, int(size / cell) + 3)
    return first + k * cell


def grid(e: dict, width: int, height: int, scale: float) -> np.ndarray:
    """Resolve's Grid as RGBA: square cells (CELLS across the picture), lines `width` project px wide, the colour at
    Opacity; the rest see-through."""
    cells = max(1.0, float(e["cells"]))
    cell = width / cells
    lw = max(float(e["width"]) * scale, 0.5)
    cols = _coverage(width, grid_lines(width, cell, float(e["offset_x"]) / 100, lw), lw)
    rows = _coverage(height, grid_lines(height, cell, -float(e["offset_y"]) / 100, lw), lw)
    alpha = np.maximum(cols[None, :], rows[:, None]) * min(max(float(e["opacity"]) / 100, 0.0), 1.0)
    c = str(e["color"]).lstrip("#")
    rgb = [int(c[i:i + 2], 16) for i in (0, 2, 4)]
    out = np.zeros((height, width, 4), np.uint8)
    out[..., :3] = rgb
    out[..., 3] = np.round(alpha * 255).astype(np.uint8)
    return out


def file(e: dict, width: int, height: int, scale: float) -> str:
    """The overlay's PNG at the engine's size, drawn once per content."""
    params = {k: v for k, v in e.items() if k not in ("on",)}
    key = json.dumps([VERSION, params, width, height, round(scale, 6)], sort_keys=True)
    path = os.path.join(_folder(), "overlay-" + hashlib.sha1(key.encode()).hexdigest()[:16] + ".png")
    if not os.path.exists(path):
        write_png(path, grid(e, width, height, scale))
    return path
