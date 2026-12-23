"""Resolve's Retime and Scaling > Scaling (no Qt, no MLT): how a clip whose shape isn't the project's fills the frame.

  Fit      the whole picture, with black bars (the default: "" = Project Settings, which is Fit here)
  Fill     the frame covered, the picture's overflow cut off; nothing squashed
  Stretch  the picture squashed / pulled to the frame's shape
  Crop     one source pixel = one project pixel, centred (bigger media cut off, smaller with a border)

MLT letterboxes a picture to the frame's shape before any filter of ours sees it. So build.py gives a scaled clip its
own producer with `force_aspect_ratio` = `stretch_factor` (the picture then arrives filling the frame: Stretch), and
for Fill / Crop an affine with distort on and a box of the picture's real shape (`box`), which undoes the stretch."""
from __future__ import annotations

MODES = {"": "Project Settings", "fit": "Fit", "fill": "Fill", "stretch": "Stretch", "crop": "Crop"}
# Project Settings > Mismatched resolution files (Resolve's names), what a clip set to "Project Settings" does
MISMATCH = {"fit": "Scale entire image to fit", "fill": "Scale full frame with crop", "crop": "Center crop with no resizing",
            "stretch": "Stretch frame to all corners"}


def project_mode(project) -> str:
    m = getattr(project, "mismatch", "fit")
    return m if m in MISMATCH else "fit"


def mode(clip, project=None) -> str:
    """The clip's own mode, else (Project Settings) the project's Mismatched resolution choice."""
    m = clip.props.get("scaling", "") if hasattr(clip, "props") else ""
    if m in MODES and m:
        return m
    return project_mode(project) if project is not None else "fit"


def active(clip, media, project) -> str | None:
    """The clip's mode when it changes anything (a video file or picture of known size, a mode other than Fit, and a
    shape or size the mode acts on), else None."""
    m = mode(clip, project)
    if m == "fit" or media.kind not in ("file", "subclip") or not media.video or not media.width or not media.height:
        return None
    pw, ph = project.width or 1, project.height or 1
    from .clipattrs import oriented                      # a picture turned a quarter (Clip Attributes) swaps sides
    mw, mh = oriented(media)
    same_shape = abs(mw * ph - mh * pw) <= max(mw, pw) // 200
    if m in ("fill", "stretch") and same_shape:
        return None
    if m == "crop" and same_shape and mw == pw:
        return None
    return m


def stretch_factor(mw: int, mh: int, w: int, h: int) -> float:
    """The pixel aspect that makes an mw x mh picture show at the frame's w : h shape."""
    return (w / h) / (mw / mh)


def box(m: str, mw: int, mh: int, w: int, h: int, pw: int, ph: int) -> tuple[float, float, float, float]:
    """Where the picture goes in a w x h frame (the engine's size; the project is pw x ph): left, top, width, height,
    always centred."""
    if m == "stretch":
        bw, bh = float(w), float(h)
    elif m == "fill":
        s = max(w / mw, h / mh)
        bw, bh = mw * s, mh * s
    elif m == "crop":
        bw, bh = mw * w / pw, mh * h / ph
    else:                                                   # fit
        s = min(w / mw, h / mh)
        bw, bh = mw * s, mh * s
    return (w - bw) / 2, (h - bh) / 2, bw, bh
