"""Resolve's Dynamic Zoom (the inspector's DYNAMIC ZOOM section): a slow push in or pull out across a clip.

`props["dynamic_zoom"]` = {"on", "ease" (keys.EASES: Resolve's Linear / Ease In / Ease Out / Ease In and Out),
"start", "end"}; start and end are the part of the picture shown at the clip's first and last frame, as
(centre x, centre y, size): fractions of the frame, the box keeping the frame's shape. Resolve draws them over the
viewer as two boxes (start and end); here the start box is pearl and the end box orange.

It acts before the clip's Transform (zoom, position), as Resolve's does: the picture is first framed on the box, then
transformed. `rects` gives the affine rect (left, top, width, height in engine pixels) at the clip's first and last
frame; build.py writes them as two MLT keys eased by MLT itself, or per frame when the Transform is keyframed too.
No Qt and no MLT here.
"""

from __future__ import annotations

from . import keys
from .project import EditError

DEFAULT = {"on": False, "ease": "linear", "start": (0.5, 0.5, 1.0), "end": (0.5, 0.5, 0.8)}
SIZE_MIN, SIZE_MAX = 0.05, 2.0


def of(clip) -> dict | None:
    """The clip's dynamic zoom when it's on, else None."""
    d = clip.props.get("dynamic_zoom")
    if not d or not d.get("on"):
        return None
    return normal(d)


def normal(d) -> dict:
    d = dict(DEFAULT, **(d or {}))
    out = {"on": bool(d["on"]), "ease": d["ease"] if d["ease"] in keys.EASES else "linear"}
    for k in ("start", "end"):
        x, y, s = (float(v) for v in d[k])
        out[k] = (x, y, min(SIZE_MAX, max(SIZE_MIN, s)))
    return out


def settings(clip) -> dict:
    """What the inspector shows (on or off)."""
    return normal(clip.props.get("dynamic_zoom"))


def change(clip, **values) -> dict:
    """The props after a change (on, ease, start, end); raises EditError on a bad ease."""
    d = settings(clip)
    if "ease" in values and values["ease"] not in keys.EASES:
        raise EditError("There's no such ease.")
    d.update(values)
    return {"dynamic_zoom": normal(d)}


def swap(clip) -> dict:
    """Resolve's SWAP: the end box becomes the start (a push in turns into a pull out)."""
    d = settings(clip)
    return {"dynamic_zoom": {**d, "start": d["end"], "end": d["start"]}}


def framed(box, w: float, h: float) -> tuple[float, float, float, float]:
    """The picture's rect (left, top, width, height) that fills a w x h frame with `box`."""
    x, y, s = box
    pw, ph = w / s, h / s
    return (-(x - s / 2) * pw, -(y - s / 2) * ph, pw, ph)


def transformed(rect, z: float, dx: float, dy: float, w: float, h: float):
    """The Transform on top: zoom `z` about the frame's centre, then moved by (dx, dy) engine pixels (y down)."""
    left, top, rw, rh = rect
    return ((left - w / 2) * z + w / 2 + dx, (top - h / 2) * z + h / 2 + dy, rw * z, rh * z)


def box_at(d: dict, t: float) -> tuple[float, float, float]:
    """The box shown at 0..1 of the clip, eased. The picture's rect moves in a straight line between the two (MLT
    interpolates the affine rect, so the viewer's box and the render agree); the box is read back from it."""
    e = keys.eased(t, d["ease"])
    a, b = framed(d["start"], 1.0, 1.0), framed(d["end"], 1.0, 1.0)
    left, top, pw, _ph = (u + (v - u) * e for u, v in zip(a, b))
    s = 1.0 / pw
    return (s / 2 - left * s, s / 2 - top * s, s)


def outline(box) -> list[tuple[float, float]]:
    """The box's corners as frame fractions, for the viewer."""
    x, y, s = box
    return [(x - s / 2, y - s / 2), (x + s / 2, y - s / 2), (x + s / 2, y + s / 2), (x - s / 2, y + s / 2)]
