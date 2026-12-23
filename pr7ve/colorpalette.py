"""Resolve FX's Color Palette (no Qt): a strip of swatches showing the main colours of the picture, laid over the
clip. Each analysed frame is read small (LONG on its long side) and split into Colors groups by k-means in RGB
(started from luma quantiles, so the same frame always gives the same swatches); the swatches are ordered dark to
light. A frame is analysed every Update frames and the palette held between, so it doesn't flicker. The strips are
drawn at the engine's size into a numbered PNG sequence, one per wrapper frame (the first held over the head), cached
by file, frames and settings; build.py lays it on with MLT's watermark (Smooth Cut's way)."""
from __future__ import annotations

import hashlib
import json
import os

import numpy as np

LONG = 96                     # frames are analysed this many pixels on their long side
ROUNDS = 12                   # k-means rounds
POSITIONS = ("bottom", "top", "left", "right")
GAP = 0.08                    # the gap between swatches, a share of one swatch's length
VERSION = 1


def dominant(rgb: np.ndarray, k: int) -> list[tuple[int, int, int]]:
    """The picture's k main colours (uint8 RGB), dark to light, each the mean of its group. Fewer when the picture
    holds fewer distinct colours."""
    px = rgb.reshape(-1, 3).astype(np.float32)
    k = max(1, min(int(k), len(px)))
    luma = px @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    order = np.argsort(luma, kind="stable")
    centres = px[order[((np.arange(k) + 0.5) / k * len(px)).astype(int)]].copy()
    for _ in range(ROUNDS):
        d = ((px[:, None, :] - centres[None, :, :]) ** 2).sum(axis=2)
        group = d.argmin(axis=1)
        moved = centres.copy()
        for i in range(k):
            members = px[group == i]
            if len(members):
                moved[i] = members.mean(axis=0)
        if np.allclose(moved, centres, atol=0.25):
            centres = moved
            break
        centres = moved
    d = ((px[:, None, :] - centres[None, :, :]) ** 2).sum(axis=2)
    used = sorted(set(d.argmin(axis=1).tolist()))
    out = {tuple(int(round(v)) for v in np.clip(centres[i], 0, 255)) for i in used}
    return sorted(out, key=lambda c: (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2], c))


def boxes(n: int, w: int, h: int, position: str, size: float) -> list[tuple[int, int, int, int]]:
    """Each swatch's (x0, y0, x1, y1) in pixels: a strip `size` % of the frame height thick along the chosen edge,
    split into n swatches with GAP between them."""
    thick = max(2, round(h * size / 100))
    along = w if position in ("bottom", "top") else h
    step = along / max(1, n)
    gap = step * GAP / 2
    out = []
    for i in range(n):
        a, b = round(i * step + gap), round((i + 1) * step - gap)
        if position == "bottom":
            out.append((a, h - thick, b, h))
        elif position == "top":
            out.append((a, 0, b, thick))
        elif position == "left":
            out.append((0, a, thick, b))
        else:
            out.append((w - thick, a, w, b))
    return out


def strip(colours, w: int, h: int, position: str, size: float) -> np.ndarray:
    """An RGBA picture, see-through but for the swatches."""
    out = np.zeros((h, w, 4), np.uint8)
    for (x0, y0, x1, y1), c in zip(boxes(len(colours), w, h, position, size), colours):
        out[y0:y1, x0:x1, :3] = c
        out[y0:y1, x0:x1, 3] = 255
    return out


def position(e: dict) -> str:
    return POSITIONS[max(0, min(len(POSITIONS) - 1, int(round(e.get("position", 0)))))]


def palettes(pictures: list[np.ndarray], k: int, every: int) -> list[list[tuple[int, int, int]]]:
    """A palette per picture: picture 0, every-th, ... analysed, the others hold the last one."""
    every = max(1, int(round(every)))
    out, last = [], []
    for i, pic in enumerate(pictures):
        if i % every == 0 or not last:
            last = dominant(pic, k)
        out.append(last)
    return out


def size(width: int, height: int) -> tuple[int, int]:
    s = LONG / max(width, height)
    return max(4, round(width * s)), max(4, round(height * s))


def key(path: str, sources: list[int], e: dict, w: int, h: int, head: int, stamp: str | None = None) -> str:
    st = os.stat(stamp or path)
    params = {k: e[k] for k in ("colors", "position", "size", "every")}
    text = json.dumps([VERSION, str(path), st.st_size, st.st_mtime_ns, sources, params, w, h, head], sort_keys=True)
    return hashlib.sha1(text.encode()).hexdigest()[:16]


def frames(engine, path: str, sources: list[int], e: dict, head: int, folder: str, write,
           stamp: str | None = None) -> str:
    """The clip's strips as a numbered PNG sequence (file i = wrapper frame i; the first strip held over `head`),
    drawn once per content into a .part folder, then renamed. `write(path, rgba)` writes one PNG. Returns MLT's
    resource ("avformat:<folder>/f_%05d.png")."""
    from . import magicmask
    w, h = engine.width, engine.height
    out = os.path.join(folder, "palette-" + key(path, sources, e, w, h, head, stamp))
    if not os.path.isdir(out):
        aw, ah = size(w, h)
        pics = magicmask.read(engine, path, sources, aw, ah)
        sets = palettes(pics, int(round(e["colors"])), e["every"])
        sets = [sets[0]] * head + sets
        part = out + f".{os.getpid()}.part"
        os.makedirs(part, exist_ok=True)
        drawn: dict[tuple, str] = {}
        for i, colours in enumerate(sets):
            target = os.path.join(part, f"f_{i:05d}.png")
            first = drawn.get(tuple(colours))
            if first is not None:
                try:
                    os.link(first, target)
                    continue
                except OSError:
                    pass
            write(target, strip(colours, w, h, position(e), e["size"]))
            drawn[tuple(colours)] = target
        try:
            os.replace(part, out)
        except OSError:                      # another build made it meanwhile
            pass
    return "avformat:" + os.path.join(out, "f_%05d.png")
