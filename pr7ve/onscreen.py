"""The viewer's on-screen Transform control (Resolve's Transform overlay), no Qt, no MLT.

The chosen video clip's frame-sized box after its Zoom, Position and Rotation, in project pixels (Y down, as the
screen), worked out the way build.py's `rect` places the picture; a drag inside it moves the clip, a drag on a corner
handle scales it about its middle. Values are the inspector's: Position X right, Y up, Zoom 0.1..ZOOM_MAX."""
from __future__ import annotations

import math

from . import dynzoom, keys

ZOOM_MIN, ZOOM_MAX = 0.1, 4.0          # the inspector's Zoom range
HANDLE = 7.0                           # a corner handle's half size on screen (logical px)


def shown(clip) -> bool:
    """Clips the control is offered for: a video clip with a picture box of its own (a title has its own box, an
    adjustment clip none; Dynamic Zoom drives the box itself)."""
    return clip is not None and dynzoom.of(clip) is None


def box(clip, frame: int, width: int, height: int) -> tuple[list[tuple[float, float]], tuple[float, float]]:
    """(corners top-left, top-right, bottom-right, bottom-left; centre) of the clip's box at timeline `frame`, in
    project pixels. Rotation turns it about its middle (positive = anticlockwise, as the picture turns)."""
    f = max(0, min(clip.frames - 1, frame - clip.start))
    z = keys.value_at(clip, "zoom", f)
    cx = width / 2 + keys.value_at(clip, "x", f)
    cy = height / 2 - keys.value_at(clip, "y", f)
    a = math.radians(keys.value_at(clip, "rotation", f))
    hw, hh = width * z / 2, height * z / 2
    corners = []
    for ux, uy in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)):
        # anticlockwise on screen (Y down): x' = x cos + y sin, y' = -x sin + y cos
        corners.append((cx + ux * math.cos(a) + uy * math.sin(a), cy - ux * math.sin(a) + uy * math.cos(a)))
    return corners, (cx, cy)


def hit(corners, point, scale: float = 1.0) -> str | None:
    """What a press at `point` (project px) takes: "corner<n>" within a handle, "move" inside the box, else None.
    `scale` = project pixels per screen pixel, so handles keep their size on screen."""
    px, py = point
    r = HANDLE * scale
    for n, (x, y) in enumerate(corners):
        if abs(px - x) <= r and abs(py - y) <= r:
            return f"corner{n}"
    inside = False
    for (ax, ay), (bx, by) in zip(corners, corners[1:] + corners[:1]):
        if (ay > py) != (by > py) and px < (bx - ax) * (py - ay) / ((by - ay) or 1e-12) + ax:
            inside = not inside
    return "move" if inside else None


def dragged(start: dict, part: str, press, delta, centre) -> dict:
    """The new values for a drag: `start` = {zoom, x, y} at the press, `press` / `delta` / `centre` in project px
    (screen directions). Moving keeps whole pixels; a corner scales by how much farther from the middle it is."""
    dx, dy = delta
    if part == "move":
        return {"x": round(start["x"] + dx), "y": round(start["y"] - dy)}
    if part.startswith("corner"):
        d0 = math.hypot(press[0] - centre[0], press[1] - centre[1])
        d1 = math.hypot(press[0] + dx - centre[0], press[1] + dy - centre[1])
        if d0 < 1e-6:
            return {}
        z = max(ZOOM_MIN, min(ZOOM_MAX, start["zoom"] * d1 / d0))
        return {"zoom": round(z, 3)}
    return {}
