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
    z, z_y = keys.zoom_xy(clip, f)
    cx = width / 2 + keys.value_at(clip, "x", f)
    cy = height / 2 - keys.value_at(clip, "y", f)
    a = math.radians(keys.value_at(clip, "rotation", f))
    hw, hh = width * z / 2, height * z_y / 2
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
        k = d1 / d0
        if "zoom_y" in start:                    # Zoom X / Y unlinked: both grow alike, their ratio kept
            k = min(k, ZOOM_MAX / max(start["zoom"], start["zoom_y"]))
            k = max(k, ZOOM_MIN / min(start["zoom"], start["zoom_y"]))
            return {"zoom": round(start["zoom"] * k, 3), "zoom_y": round(start["zoom_y"] * k, 3)}
        z = max(ZOOM_MIN, min(ZOOM_MAX, start["zoom"] * k))
        return {"zoom": round(z, 3)}
    return {}


# ---------------------------------------------------------------------------------------------------------- crop
EDGES = ("top", "right", "bottom", "left")
CROP_KEYS = {"left": "crop_l", "right": "crop_r", "top": "crop_t", "bottom": "crop_b"}


def _turn(clip, frame: int):
    f = max(0, min(clip.frames - 1, frame - clip.start))
    return keys.value_at(clip, "zoom", f), math.radians(keys.value_at(clip, "rotation", f))


def crop_box(clip, frame: int, width: int, height: int) -> list[tuple[float, float]]:
    """The corners of what's left after the Cropping, placed and turned like the picture (project px, Y down)."""
    corners, (cx, cy) = box(clip, frame, width, height)
    z, a = _turn(clip, frame)
    hw, hh = width * z / 2, height * z / 2
    l, r = -hw + clip.get("crop_l") * z, hw - clip.get("crop_r") * z
    t, b = -hh + clip.get("crop_t") * z, hh - clip.get("crop_b") * z
    return [(cx + ux * math.cos(a) + uy * math.sin(a), cy - ux * math.sin(a) + uy * math.cos(a))
            for ux, uy in ((l, t), (r, t), (r, b), (l, b))]


def edge_handles(corners) -> dict[str, tuple[float, float]]:
    """Each edge's middle (the crop handles): top, right, bottom, left."""
    return {e: ((corners[i][0] + corners[(i + 1) % 4][0]) / 2, (corners[i][1] + corners[(i + 1) % 4][1]) / 2)
            for i, e in enumerate(EDGES)}


def crop_hit(corners, point, scale: float = 1.0) -> str | None:
    """The edge whose handle (or line, within a handle's reach) a press at `point` takes, else None."""
    px, py = point
    r = HANDLE * scale
    for e, (x, y) in edge_handles(corners).items():
        if abs(px - x) <= r and abs(py - y) <= r:
            return e
    best, edge = r, None
    for i, e in enumerate(EDGES):
        (ax, ay), (bx, by) = corners[i], corners[(i + 1) % 4]
        L = math.hypot(bx - ax, by - ay) or 1e-9
        t = ((px - ax) * (bx - ax) + (py - ay) * (by - ay)) / (L * L)
        if 0 <= t <= 1:
            d = abs((px - ax) * (by - ay) - (py - ay) * (bx - ax)) / L
            if d <= best:
                best, edge = d, e
    return edge


def crop_dragged(start: dict, edge: str, delta, zoom: float, rotation_deg: float, width: int,
                 height: int) -> dict:
    """The new crop for a drag of one edge: the screen move turned back into the picture's own axes and divided by
    its zoom (crops are in the picture's project pixels); an edge never passes the opposite one."""
    a = math.radians(rotation_deg)
    dx, dy = delta
    du = (dx * math.cos(a) - dy * math.sin(a)) / max(zoom, 1e-6)       # the inverse of box()'s turn
    dv = (dx * math.sin(a) + dy * math.cos(a)) / max(zoom, 1e-6)
    key = CROP_KEYS[edge]
    move = {"left": du, "right": -du, "top": dv, "bottom": -dv}[edge]
    other = {"left": "crop_r", "right": "crop_l", "top": "crop_b", "bottom": "crop_t"}[edge]
    room = (width if edge in ("left", "right") else height) - start[other] - 1
    return {key: float(round(max(0.0, min(room, start[key] + move))))}
