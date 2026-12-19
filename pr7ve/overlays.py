"""Pictures laid over a clip by MLT's `watermark` filter (no Qt, no MLT): Resolve's Grid and Lens Flare, drawn here with numpy at the
engine's size into an RGBA PNG (written with zlib: no Pillow in the build) and kept in the map folder by what it holds,
so a build never draws the same picture twice."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import struct
import tempfile
import zlib

import numpy as np

VERSION = 2
# Lens Flare: the light's glow (pearl), its halo (peach) and the ghosts along the line through the frame's centre
FLARE_CORE = (255, 244, 236)
FLARE_HALO = (255, 180, 140)
FLARE_GHOSTS = ((0.6, 0.10, (255, 122, 26)), (1.1, 0.05, (240, 56, 140)), (1.45, 0.16, (255, 180, 140)),
                (1.9, 0.07, (255, 122, 26)))       # (place along light -> mirror, radius in heights, colour)
FLARE_GHOST_ALPHA = 0.22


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


def lens_flare(e: dict, width: int, height: int, scale: float = 1.0) -> np.ndarray:
    """Resolve's Lens Flare as RGBA: a bright core and a wide halo round the light (x / y: shares of the picture from
    its centre, y up), and soft discs ("ghosts") on the line from the light through the centre, as a lens's
    reflections fall. Size scales them all (100 = a core a tenth of the height), Brightness the whole picture."""
    size = max(0.05, float(e["size"]) / 100)
    gain = max(0.0, float(e["brightness"]) / 100)
    lx, ly = (0.5 + float(e["x"]) / 100) * width, (0.5 - float(e["y"]) / 100) * height
    cx, cy = width / 2, height / 2
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float64) + 0.5
    acc = np.zeros((height, width, 3))
    total = np.zeros((height, width))

    def add(alpha, colour):
        nonlocal total
        acc[...] += alpha[..., None] * np.array(colour, np.float64)
        total = total + alpha

    d = np.hypot(xx - lx, yy - ly) / height
    add(np.exp(-(d / (0.1 * size)) ** 2), FLARE_CORE)
    add(0.35 * np.exp(-(d / (0.45 * size)) ** 2), FLARE_HALO)
    for t, r, colour in FLARE_GHOSTS:
        gx, gy = lx + (cx - lx) * t, ly + (cy - ly) * t
        dg = np.hypot(xx - gx, yy - gy) / height
        rr = r * size
        add(FLARE_GHOST_ALPHA * np.clip((rr - dg) / (0.35 * rr), 0.0, 1.0), colour)
    alpha = np.clip(total * gain, 0.0, 1.0)
    rgb = acc / np.maximum(total, 1e-9)[..., None]
    out = np.zeros((height, width, 4), np.uint8)
    out[..., :3] = np.clip(np.round(rgb), 0, 255).astype(np.uint8)
    out[..., 3] = np.round(alpha * 255).astype(np.uint8)
    return out


DRAW = {"grid": grid, "lens_flare": lens_flare}


def sequence(png: str, frames: int) -> str:
    """`png` as an FFmpeg picture sequence of at least `frames` frames ("avformat:<folder>/f_%06d.png"), every frame
    the same picture: hard links where the file system has them (no space taken), else copies. Why: MLT's watermark
    asks its picture for the frame the clip is at, and MLT 7.42 (Windows' engine) reads a single picture as a
    one-frame video that is white past frame 0; a sequence has a frame for every position (Smooth Cut's way)."""
    folder = png[:-4] + ".seq"
    os.makedirs(folder, exist_ok=True)
    have = len([n for n in os.listdir(folder) if n.startswith("f_") and n.endswith(".png")])
    for i in range(have, max(1, int(frames))):
        target = os.path.join(folder, f"f_{i:06d}.png")
        if os.path.exists(target):
            continue
        try:
            os.link(png, target)
        except OSError:
            shutil.copyfile(png, target)
    return "avformat:" + os.path.join(folder, "f_%06d.png")


def file(e: dict, width: int, height: int, scale: float) -> str:
    """The overlay's PNG at the engine's size, drawn once per content."""
    params = {k: v for k, v in e.items() if k not in ("on",)}
    key = json.dumps([VERSION, params, width, height, round(scale, 6)], sort_keys=True)
    path = os.path.join(_folder(), "overlay-" + hashlib.sha1(key.encode()).hexdigest()[:16] + ".png")
    if not os.path.exists(path):
        write_png(path, DRAW[e.get("kind", "grid")](e, width, height, scale))
    return path
