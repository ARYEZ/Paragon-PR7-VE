"""Resolve's Smooth Cut (Video Transitions > Dissolve > Smooth Cut), no Qt.

A jump cut (a pause or a stumble taken out of one long shot) makes the picture jump. Smooth Cut hides it: over the
transition each frame is drawn between the outgoing and incoming shot with the motion measured between them
(optflow.py), so a head that moved slides to its new place instead of popping there.

The frames are drawn from what each side shows (its grade, effects and transform included: they are read from the
clips' own MLT wrappers while the timeline is built), at the engine's size, written as a PNG sequence cached by
content (`file`), and laid over the incoming clip's first frames with MLT's `watermark` filter; the transition itself
then shows the incoming side whole. When there's no clip right before (a transition from a gap) it plays as a cross
dissolve."""
from __future__ import annotations

import hashlib
import json
import os

import numpy as np

from . import optflow, overlays, transitions

KIND = "smooth"
VERSION = 1


def share(k: int, n: int, ease: str) -> float:
    """How far frame k of n is from the outgoing side to the incoming one (eased)."""
    return transitions.ease((k + 0.5) / n, ease)


def key(parts) -> str:
    return hashlib.sha1(json.dumps([VERSION, parts], sort_keys=True, default=str).encode()).hexdigest()[:16]


def stamp(path: str):
    """What says a media file changed: (size, modified) or None."""
    try:
        st = os.stat(path)
        return st.st_size, st.st_mtime_ns
    except OSError:
        return None


def folder(k: str) -> str:
    return os.path.join(transitions._cache_dir(), "smooth-" + k)


def pattern(k: str) -> str:
    """The sequence as MLT's avformat reads it (FFmpeg's image2: frame n = file n)."""
    return "avformat:" + os.path.join(folder(k), "f_%05d.png")


def draw(read_a, read_b, n: int, ease: str, write) -> None:
    """Frame k of n = between(A's frame k, B's frame k) at `share`; read_* (k) -> RGBA uint8, write(k, frame)."""
    for k in range(n):
        a, b = read_a(k), read_b(k)
        if a.shape != b.shape:
            write(k, b)
            continue
        ga, gb = optflow.grey(a), optflow.grey(b)
        out = optflow.between(a, b, share(k, n, ease), optflow.flow(ga, gb), optflow.flow(gb, ga))
        out[..., 3] = 255                    # the incoming side covers the frame
        write(k, out)


def file(k: str, read_a, read_b, n: int, ease: str) -> str:
    """The cached sequence's MLT resource, drawn first when it isn't there (written to a .part folder, then
    renamed, so a half-written one is never used)."""
    d = folder(k)
    if not os.path.isdir(d):
        part = d + f".{os.getpid()}.part"
        os.makedirs(part, exist_ok=True)
        draw(read_a, read_b, n, ease, lambda i, a: overlays.write_png(os.path.join(part, f"f_{i:05d}.png"), a))
        try:
            os.replace(part, d)
        except OSError:                      # another build made it meanwhile
            pass
    return pattern(k)


def rgba(picture) -> np.ndarray:
    return np.frombuffer(picture.rgba, np.uint8).reshape(picture.height, picture.width, 4).copy()
