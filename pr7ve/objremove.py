"""Resolve's Object Removal (ResolveFX Revival), no Qt: whatever passes through a box is painted out with the
background the rest of the clip shows there.

Resolve finds the object with Magic Mask and fills it from other frames. PR7-VE has no trained model, so the box is
yours (Center / Width / Height, as Shape Mask's) and the fill is a clean plate: the per-pixel median of SAMPLES frames
spread over the clip. Anything that moves through the box is in a minority of those frames, so the median is the
scene behind it. It needs a camera that holds still (on a tripod) and an object that doesn't stand in one place for
most of the clip. The plate is laid over the clip inside the box, feathered by Softness."""
from __future__ import annotations

import hashlib
import json
import os

import numpy as np

SAMPLES = 25                 # frames the median is taken over (spread evenly over the clip's source frames)
SOFT = 0.1                   # Softness 100: the feather is this share of the frame height
VERSION = 1


def sample_frames(frames: list[int], n: int = SAMPLES) -> list[int]:
    """Up to `n` source frames spread evenly from the first to the last (each once, in order)."""
    if not frames:
        return []
    if len(frames) <= n:
        return sorted(set(frames))
    idx = np.linspace(0, len(frames) - 1, n).round().astype(int)
    return sorted({frames[i] for i in idx})


def plate(pictures) -> np.ndarray:
    """The per-pixel median of H x W x 3 uint8 pictures."""
    stack = np.stack([np.asarray(p, dtype=np.uint8)[..., :3] for p in pictures])
    return np.median(stack, axis=0).round().astype(np.uint8)


def box_alpha(e: dict, width: int, height: int) -> np.ndarray:
    """The box's coverage 0..1 per pixel: Center X / Y in % of the half frame from the middle (Y up), Width / Height
    in % of the frame height (Shape Mask's units), its edge feathered over Softness x SOFT x the height."""
    cx = width / 2 + e["x"] / 100 * width / 2
    cy = height / 2 - e["y"] / 100 * height / 2
    hw = e["width"] / 100 * height / 2
    hh = e["height"] / 100 * height / 2
    soft = max(e["softness"] / 100 * SOFT * height, 1e-6)
    x = np.arange(width) + 0.5
    y = np.arange(height) + 0.5
    ax = np.clip((hw - np.abs(x - cx)) / soft + 0.5, 0.0, 1.0)
    ay = np.clip((hh - np.abs(y - cy)) / soft + 0.5, 0.0, 1.0)
    return ay[:, None] * ax[None, :]


def patch(clean: np.ndarray, e: dict) -> np.ndarray:
    """The plate as RGBA: see-through outside the box."""
    h, w, _ = clean.shape
    a = (box_alpha(e, w, h) * 255).round().astype(np.uint8)
    return np.dstack([clean, a])


def key(path: str, sources: list[int], e: dict, width: int, height: int) -> str:
    st = os.stat(path)
    params = {k: e[k] for k in ("x", "y", "width", "height", "softness")}
    text = json.dumps([VERSION, str(path), st.st_size, st.st_mtime_ns, sources, params, width, height], sort_keys=True)
    return hashlib.sha1(text.encode()).hexdigest()[:16]


def read(engine, path: str, sources: list[int]) -> list[np.ndarray]:
    """The file's pictures at those frames, at the engine's size."""
    src = engine.media(str(path))
    try:
        src["audio_index"] = -1
        out = []
        for n in sources:
            pic = src.picture(max(0, min(n, src.length - 1)))
            out.append(np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3])
        return out
    finally:
        src.close()


def file(engine, path: str, sources: list[int], e: dict, folder: str, write_png) -> str:
    """The patch PNG for this clip at the engine's size, made once per content."""
    out = os.path.join(folder, f"removal-{key(path, sources, e, engine.width, engine.height)}.png")
    if not os.path.exists(out):
        write_png(out, patch(plate(read(engine, path, sources)), e))
    return out
