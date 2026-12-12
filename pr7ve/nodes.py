"""Resolve's COLOR nodes and power windows (no Qt, no MLT).

A clip's grade is a chain of serial nodes; each node sees the picture the node before it made. Node 01 is the clip's
own grade props (`project.GRADE`, what grade.py has always read: old projects, copy / paste and the thumbnails keep
working), its window is `props["window"]`. Nodes 02 ... are `props["nodes"]` = [{"grade": {...}, "window": None |
{...}, "on": bool, "label": str}].

A window limits a node to part of the frame, as Resolve's power windows do:
  shape   "circle" | "linear" (a rectangle) | "polygon" | "gradient"
  x, y    the centre as fractions of the frame (0..1; for a gradient a point on its line)
  w, h    the size as fractions of the frame (circle / linear)
  angle   rotation in degrees (gradient: the direction the correction fades towards)
  soft    the soft edge as a fraction of the frame's height
  invert  the correction goes outside instead
  points  polygon corners as (x, y) fractions
`mask(window, w, h)` is the window as 0..1 per pixel; `map_file` writes it as a 16-bit PGM that MLT's `shape` filter
reads (build.py: mask_start(shape) -> the node's lut3d -> mask_apply(affine)), and `preview` uses the same masks on a
numpy frame for the COLOR page's live preview, so the drag and the render agree.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import tempfile

import numpy as np

from . import grade
from .project import GRADE, EditError

SHAPES = {"circle": "Circle", "linear": "Linear", "polygon": "Polygon", "gradient": "Gradient"}
WINDOW = {"shape": "circle", "x": 0.5, "y": 0.5, "w": 0.4, "h": 0.4, "angle": 0.0, "soft": 0.05, "invert": False,
          "points": ()}
POLYGON = ((0.35, 0.3), (0.65, 0.3), (0.7, 0.7), (0.3, 0.7))
MAP_LONG = 640                  # the longer side of a window map (MLT scales it to the frame; edges are soft anyway)
MAP_VERSION = 2
# MLT's `shape` filter reads the map's luma as video luma: Y = 16 + 219 v, and a = (Y - 16) / 235 (or Y / 255 on a
# full-range frame). Read straight, the alpha would be (16 + 219 v) / 255: 6.7 % of the correction outside a window. Its
# threshold path gives alpha = 1 - smoothstep((a - LO) / (HI - LO)) with mix = HI and softness = (HI - LO) / (1 - HI),
# so with LO above 16 / 255 and HI below 219 / 235 the inside is exactly 1 and the outside exactly 0 on either kind of
# frame, and `map_file` stores, for each mask value, the v that the filter turns back into it (dark = inside).
LO, HI = 0.07, 0.90
A_PER_V = 219 / 235
SHAPE = {"filter.use_luminance": 1, "filter.use_mix": 1, "filter.mix": HI * 100, "filter.softness": (HI - LO) / (1 - HI)}
_T = np.linspace(0.0, 1.0, 4097)
_S3 = _T * _T * (3 - 2 * _T)
KEYS = ("window", "nodes")      # the clip props besides GRADE that make up its grade (copy / paste / reset)
MAX_NODES = 16


# ------------------------------------------------------------------------------------------------------- the nodes
def window_of(value) -> dict | None:
    """A window, normalised (defaults filled in, numbers as floats, points as tuples), or None."""
    if not value:
        return None
    w = dict(WINDOW)
    w.update({k: v for k, v in dict(value).items() if k in WINDOW})
    if w["shape"] not in SHAPES:
        w["shape"] = "circle"
    for k in ("x", "y", "w", "h", "angle", "soft"):
        w[k] = float(w[k])
    w["w"], w["h"] = max(0.005, w["w"]), max(0.005, w["h"])
    w["soft"] = max(0.0, w["soft"])
    w["invert"] = bool(w["invert"])
    w["points"] = tuple((float(x), float(y)) for x, y in (w["points"] or ()))
    if w["shape"] == "polygon" and len(w["points"]) < 3:
        w["points"] = POLYGON
    return w


def new_node(label: str = "") -> dict:
    return {"grade": dict(GRADE), "window": None, "on": True, "label": label}


def chain(clip) -> list[dict]:
    """Every node of a clip, node 01 first: {"grade" (normalised), "window", "on", "label"}."""
    out = [{"grade": grade.of(clip), "window": window_of(clip.get("window")), "on": True, "label": ""}]
    for n in clip.get("nodes") or ():
        out.append({"grade": grade.normal(n.get("grade") or {}), "window": window_of(n.get("window")),
                    "on": bool(n.get("on", True)), "label": str(n.get("label") or "")})
    return out


def active(clip) -> list[dict]:
    """The nodes that change the picture: switched on and not neutral."""
    return [n for n in chain(clip) if n["on"] and not grade.neutral(n["grade"])]


def simple(clip) -> bool:
    """One node, no window: the clip's grade is the one LUT it has always been."""
    return not (clip.get("nodes") or ()) and window_of(clip.get("window")) is None


def neutral(clip) -> bool:
    return not active(clip)


def _extra(clip) -> list[dict]:
    return [copy.deepcopy(dict(n)) for n in (clip.get("nodes") or ())]


def node_props(clip, index: int, **values) -> dict:
    """The clip props that set node `index`'s grade values (node 0 = the clip's own props)."""
    if index == 0:
        return dict(values)
    nodes = _extra(clip)
    if not 0 < index <= len(nodes):
        raise EditError("There's no such node.")
    g = dict(nodes[index - 1].get("grade") or {})
    g.update(values)
    nodes[index - 1]["grade"] = g
    return {"nodes": nodes}


def node_grade(clip, index: int) -> dict:
    return chain(clip)[index]["grade"]


def set_window(clip, index: int, window) -> dict:
    """Props for node `index`'s window (None removes it)."""
    w = window_of(window)
    if index == 0:
        return {"window": w}
    nodes = _extra(clip)
    if not 0 < index <= len(nodes):
        raise EditError("There's no such node.")
    nodes[index - 1]["window"] = w
    return {"nodes": nodes}


def add_node(clip, after: int) -> tuple[dict, int]:
    """Resolve's Add Serial Node (Alt+S): a neutral node after `after`; returns (props, the new node's index)."""
    nodes = _extra(clip)
    if len(nodes) + 1 >= MAX_NODES:
        raise EditError(f"A clip can have up to {MAX_NODES} nodes.")
    at = max(0, min(after, len(nodes)))
    nodes.insert(at, new_node())
    return {"nodes": nodes}, at + 1


def delete_node(clip, index: int) -> dict:
    """Deleting node 01 moves node 02 into its place (its grade and window become the clip's own)."""
    nodes = _extra(clip)
    if index == 0:
        if not nodes:
            return {**dict(GRADE), "window": None}
        first = nodes.pop(0)
        return {**grade.normal(first.get("grade") or {}), "window": window_of(first.get("window")), "nodes": nodes}
    if not 0 < index <= len(nodes):
        raise EditError("There's no such node.")
    del nodes[index - 1]
    return {"nodes": nodes}


def toggle_node(clip, index: int) -> dict:
    """Resolve's Ctrl+D: a node off (it passes the picture through) or on again. Node 01 can't be switched off here:
    its grade is the clip's own, so reset it instead."""
    if index == 0:
        raise EditError("Node 01 can't be switched off: reset its grade instead (Shift+Home).")
    nodes = _extra(clip)
    if not 0 < index <= len(nodes):
        raise EditError("There's no such node.")
    nodes[index - 1]["on"] = not nodes[index - 1].get("on", True)
    return {"nodes": nodes}


def grade_props(clip) -> dict:
    """Everything that makes up a clip's grade (Copy Grade / Apply Grade from One Clip Prior)."""
    out = {k: clip.get(k) for k in GRADE}
    out["window"] = window_of(clip.get("window"))
    out["nodes"] = _extra(clip)
    return out


def reset_props() -> dict:
    return {**dict(GRADE), "window": None, "nodes": []}


# ------------------------------------------------------------------------------------------------------ the masks
def _soft(d: np.ndarray, soft: float) -> np.ndarray:
    """0..1 from a signed distance (negative = inside), the edge spread over `soft` either side, smoothstepped."""
    if soft <= 1e-6:
        return (d <= 0).astype(np.float32)
    t = np.clip(0.5 - d / (2 * soft), 0.0, 1.0)
    return (t * t * (3 - 2 * t)).astype(np.float32)


def _segment_distance(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    n = dx * dx + dy * dy or 1e-12
    t = np.clip(((px - ax) * dx + (py - ay) * dy) / n, 0.0, 1.0)
    return np.hypot(px - (ax + t * dx), py - (ay + t * dy))


def mask(window, width: int, height: int) -> np.ndarray:
    """The window as (height, width) float32 0..1: 1 where the node's correction goes. Distances are measured in
    frame heights, so a circle is round on any frame shape and the softness looks the same on every size."""
    w = window_of(window)
    if w is None:
        return np.ones((height, width), np.float32)
    aspect = width / height
    ys, xs = np.mgrid[0:height, 0:width].astype(np.float32)
    px = (xs + 0.5) / height                     # in frame heights
    py = (ys + 0.5) / height
    cx, cy = w["x"] * aspect, w["y"]
    a = math.radians(w["angle"])
    if w["shape"] == "gradient":
        # inside (the correction) on the side the angle points to, fading over the softness around the line
        d = -((px - cx) * math.cos(a) + (py - cy) * math.sin(a))
        m = _soft(d, max(w["soft"], 1e-3))
    elif w["shape"] == "polygon":
        pts = [(x * aspect, y) for x, y in w["points"]]
        inside = np.zeros(px.shape, bool)
        dist = np.full(px.shape, np.inf, np.float32)
        for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):
            cross = ((ay > py) != (by > py)) & (px < (bx - ax) * (py - ay) / ((by - ay) or 1e-12) + ax)
            inside ^= cross
            dist = np.minimum(dist, _segment_distance(px, py, ax, ay, bx, by))
        m = _soft(np.where(inside, -dist, dist), w["soft"])
    else:
        # rotate the pixel into the shape's own axes
        u = (px - cx) * math.cos(a) + (py - cy) * math.sin(a)
        v = -(px - cx) * math.sin(a) + (py - cy) * math.cos(a)
        rx, ry = w["w"] * aspect / 2, w["h"] / 2
        if w["shape"] == "circle":
            r = np.hypot(u / rx, v / ry)
            d = (r - 1.0) * min(rx, ry)          # about the distance to the rim
        else:
            qx, qy = np.abs(u) - rx, np.abs(v) - ry
            outside = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0))
            d = outside + np.minimum(np.maximum(qx, qy), 0)
        m = _soft(d, w["soft"])
    return (1.0 - m) if w["invert"] else m


def map_size(width: int, height: int, long: int = MAP_LONG) -> tuple[int, int]:
    s = min(1.0, long / max(width, height)) if long else 1.0
    return max(2, round(width * s)), max(2, round(height * s))


def _cache_dir() -> str:
    folder = os.environ.get("PR7VE_LUMAS") or os.path.join(tempfile.gettempdir(), "pr7ve-lumas")
    os.makedirs(folder, exist_ok=True)
    return folder


def map_file(window, width: int, height: int, long: int = MAP_LONG) -> str:
    """The window as a 16-bit PGM at the frame's shape (MLT's `shape` filter stretches it over the frame), kept by what
    it holds. `long` = 0 keeps the frame's own size (crops: edges on whole pixels)."""
    w = window_of(window)
    mw, mh = map_size(width, height, long)
    key = json.dumps([MAP_VERSION, w, mw, mh], sort_keys=True)
    path = os.path.join(_cache_dir(), "window-" + hashlib.sha1(key.encode()).hexdigest()[:16] + ".pgm")
    if not os.path.exists(path):
        t = np.interp(1.0 - mask(w, mw, mh), _S3, _T)           # the inverse of the filter's smoothstep
        v = np.clip((LO + t * (HI - LO)) / A_PER_V, 0.0, 1.0)
        data = np.round(v * 65535).astype(">u2")
        tmp = path + f".{os.getpid()}.part"
        with open(tmp, "wb") as f:
            f.write(f"P5\n{mw} {mh}\n65535\n".encode("ascii"))
            f.write(data.tobytes())
        os.replace(tmp, path)
    return path


# ------------------------------------------------------------------------------------------------------ previewing
def preview(rgb8: np.ndarray, clip, tables: dict | None = None) -> np.ndarray:
    """A picture (h, w, 3 uint8) through the clip's nodes, as the render does: each node's LUT, blended through its
    window. `tables` caches grade.table by grade.key."""
    out = rgb8
    h, w = rgb8.shape[:2]
    for n in active(clip):
        k = grade.key(n["grade"])
        tbl = tables.get(k) if tables is not None else None
        if tbl is None:
            try:
                tbl = grade.table(n["grade"])
            except grade.CubeError:
                tbl = grade.table({**n["grade"], "lut": ""})
            if tables is not None:
                tables[k] = tbl
        done = grade.apply(out, tbl)
        if n["window"] is None:
            out = done
        else:
            m = mask(n["window"], w, h)[..., None]
            out = np.clip(done * m + out * (1 - m) + 0.5, 0, 255).astype(np.uint8)
    return out


def crop_window(fl: float, fr: float, ft: float, fb: float) -> dict:
    """Resolve's Cropping as a hard-edged rectangle: what's kept of the picture, edges as fractions of it."""
    return {"shape": "linear", "x": (fl + 1 - fr) / 2, "y": (ft + 1 - fb) / 2, "w": max(0.0, 1 - fl - fr),
            "h": max(0.0, 1 - ft - fb), "soft": 0.0}


def outline(window, width: int, height: int, steps: int = 96) -> list[tuple[float, float]]:
    """The window's edge as points in frame fractions (x, y), for the viewer's overlay; a gradient gives its line."""
    w = window_of(window)
    if w is None:
        return []
    aspect = width / height
    a = math.radians(w["angle"])
    cx, cy = w["x"] * aspect, w["y"]
    if w["shape"] == "polygon":
        return list(w["points"])
    if w["shape"] == "gradient":
        ux, uy = -math.sin(a), math.cos(a)
        L = 2.0 * max(aspect, 1.0)
        pts = [(cx - ux * L, cy - uy * L), (cx + ux * L, cy + uy * L)]
    else:
        rx, ry = w["w"] * aspect / 2, w["h"] / 2
        if w["shape"] == "circle":
            local = [(rx * math.cos(t), ry * math.sin(t)) for t in (2 * math.pi * i / steps for i in range(steps))]
        else:
            local = [(-rx, -ry), (rx, -ry), (rx, ry), (-rx, ry)]
        pts = [(cx + u * math.cos(a) - v * math.sin(a), cy + u * math.sin(a) + v * math.cos(a)) for u, v in local]
    return [(x / aspect, y) for x, y in pts]
