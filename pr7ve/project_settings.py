"""Resolve's Project Settings > Master Settings: the timeline's resolution and frame rate.

**Resolution** can change at any time. Positions are kept where they are on the picture: a clip's X / Y (and their
keyframes) and a title's position and size are in project pixels, so they are scaled by the new size over the old one.
Effects already scale to the engine's size (build.py), so they need nothing.

**Frame rate** can change only while no timeline holds a clip, as in Resolve ("the timeline frame rate can't be changed
once clips are in a timeline"): every clip's place and length is counted in frames, and a different rate would move
every cut. With nothing placed, the media's lengths (read at the old rate) and the markers are rescaled.

Both work on the project's dict (`changed`), so every place clips live is covered: the open timeline, the stored ones and
compound clips' insides (`compounds`), and the timelines waiting while a compound clip is open (`stack`).
No Qt, no MLT."""
from __future__ import annotations

import copy

from .project import TITLE_MEDIA, EditError, Project

SUBTITLE_MEDIA = "subtitle"          # subtitles.SUBTITLE_MEDIA (not imported: subtitles imports project)

# Resolve's timeline resolutions (the common ones), name -> (width, height)
# Image Scaling > Resize Filter -> MLT's scaler name. Pictures are scaled by each track's `affine` transition, which
# knows only nearest / bilinear / bicubic (anything else falls back to bilinear), so Resolve's Smoother and its
# Lanczos-like Sharper can't be had: Sharper is bicubic here. Bilinear is MLT's own default and what every earlier
# project used, so it stays the default (Resolve's is Sharper).
RESIZE_FILTERS = {"sharper": ("Sharper (bicubic)", "bicubic"), "bilinear": ("Bilinear", "bilinear")}
DEFAULT_RESIZE = "bilinear"


def resize_mlt(p) -> str:
    """The MLT scaler name for the project's resize filter."""
    return RESIZE_FILTERS.get(getattr(p, "resize_filter", DEFAULT_RESIZE), RESIZE_FILTERS[DEFAULT_RESIZE])[1]

RESOLUTIONS = [
    ("1920 × 1080 HD", (1920, 1080)),
    ("3840 × 2160 Ultra HD", (3840, 2160)),
    ("4096 × 2160 DCI 4K", (4096, 2160)),
    ("2560 × 1440 QHD", (2560, 1440)),
    ("1280 × 720 HD", (1280, 720)),
    ("1080 × 1920 Vertical HD", (1080, 1920)),
    ("1080 × 1350 Portrait 4:5", (1080, 1350)),
    ("1080 × 1080 Square", (1080, 1080)),
]
# Resolve's timeline frame rates, as shown -> (numerator, denominator)
RATES = [
    ("23.976", (24000, 1001)), ("24", (24, 1)), ("25", (25, 1)), ("29.97", (30000, 1001)), ("30", (30, 1)),
    ("47.952", (48000, 1001)), ("48", (48, 1)), ("50", (50, 1)), ("59.94", (60000, 1001)), ("60", (60, 1)),
]
LARGEST = 8192                      # FFmpeg's encoders and MLT's consumers refuse much past this


def rate_name(fps) -> str:
    fps = tuple(int(x) for x in fps)
    for name, f in RATES:
        if f == fps:
            return name
    return f"{fps[0] / fps[1]:.3f}".rstrip("0").rstrip(".")


def _all_tracks(d: dict):
    """Every track dict: the open timeline, the stored ones / compound insides, the waiting ones."""
    yield from d["tracks"]
    for c in list(d.get("compounds", {}).values()) + list(d.get("stack", [])):
        yield from c.get("tracks", [])


def has_clips(p: Project) -> bool:
    """Whether any timeline (or compound clip) holds a clip: then the frame rate is locked."""
    return any(t["clips"] for t in _all_tracks(p.to_dict()))


def problem(p: Project, width: int, height: int, fps) -> str | None:
    """What's wrong with these settings (None when they can be used), in the window's words."""
    try:
        width, height = int(width), int(height)
        num, den = (int(x) for x in fps)
    except (TypeError, ValueError):
        return "The resolution and frame rate must be numbers."
    if not (16 <= width <= LARGEST and 16 <= height <= LARGEST):
        return f"The resolution must be between 16 and {LARGEST} pixels each way."
    if width % 2 or height % 2:
        return "The width and height must be even numbers (video encoders need them even)."
    if num <= 0 or den <= 0 or not 1 <= num / den <= 240:
        return "The frame rate must be between 1 and 240 frames a second."
    if (num, den) != tuple(p.fps) and has_clips(p):
        return ("The frame rate can't change once a timeline has clips in it, as in Resolve: every cut is counted in "
                "frames. Make a new project for another frame rate.")
    return None


def _scale_clip(c: dict, sx: float, sy: float) -> None:
    props = c.setdefault("props", {})
    for key, s in (("x", sx), ("y", sy), ("tx", sx), ("ty", sy), ("size", sy)):
        v = props.get(key)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            props[key] = round(v * s, 6)
    for key, s in (("x", sx), ("y", sy)):
        ks = props.get("keys", {}).get(key)
        if ks:
            props["keys"][key] = [[k[0], round(k[1] * s, 6), *k[2:]] for k in ks]


def _same_tc(frames: int, old_fps, new_fps) -> int:
    """A starting timecode's frames at another rate: the same HH:MM:SS, frames clamped to the new rate."""
    a, b = max(1, round(old_fps[0] / old_fps[1])), max(1, round(new_fps[0] / new_fps[1]))
    secs, f = divmod(frames, a)
    return secs * b + min(f, b - 1)


def _scale_frames(n: int, r: float) -> int:
    return max(1, int(round(n * r)))


def changed(p: Project, width: int, height: int, fps) -> Project:
    """A new project with these master settings (the old one is left alone). EditError when they can't be used."""
    why = problem(p, width, height, fps)
    if why:
        raise EditError(why)
    width, height, fps = int(width), int(height), tuple(int(x) for x in fps)
    d = copy.deepcopy(p.to_dict())
    sx, sy = width / p.width, height / p.height
    if (sx, sy) != (1.0, 1.0):
        for t in _all_tracks(d):
            for c in t["clips"]:
                _scale_clip(c, sx, sy)
        for m in d["media"]:
            if m["id"] in (TITLE_MEDIA, SUBTITLE_MEDIA):     # built-in media are the project's size
                m["width"], m["height"] = width, height
    if fps != tuple(p.fps):                                 # no clips anywhere (problem() checked)
        r = (fps[0] / fps[1]) / (p.fps[0] / p.fps[1])
        for m in d["media"]:
            if m.get("kind", "file") == "file" and not m.get("still"):
                m["frames"] = _scale_frames(int(m["frames"]), r)

        def markers(ms: dict) -> dict:
            out = {}
            for f, v in ms.items():
                v = dict(v) if isinstance(v, dict) else v
                if isinstance(v, dict) and v.get("frames"):
                    v["frames"] = _scale_frames(int(v["frames"]), r)
                out[str(int(round(int(f) * r)))] = v
            return out
        d["markers"] = markers(d.get("markers", {}))
        for c in list(d.get("compounds", {}).values()) + list(d.get("stack", [])):
            if "markers" in c:
                c["markers"] = markers(c["markers"])
            if "at" in c:
                c["at"] = int(round(int(c["at"]) * r))
            if c.get("start_tc"):                           # the same Starting Timecode at the new rate
                c["start_tc"] = _same_tc(int(c["start_tc"]), p.fps, fps)
        d["start_tc"] = _same_tc(int(d.get("start_tc", 0)), p.fps, fps)
    d["width"], d["height"], d["fps"] = width, height, list(fps)
    return Project.from_dict(d)
