"""Resolve's COLOR nodes and power windows (no Qt, no MLT).

A clip's grade is a chain of serial nodes; each node sees the picture the node before it made. Node 01 is the clip's
own grade props (`project.GRADE`, what grade.py has always read: old projects, copy / paste and the thumbnails keep
working), its window is `props["window"]`. Nodes 02 ... are `props["nodes"]` = [{"grade": {...}, "window": None |
{...}, "on": bool, "label": str}].

A window limits a node to part of the frame, as Resolve's power windows do:
  shape   "circle" | "linear" (a rectangle) | "polygon" | "curve" (a smooth closed curve through the points) |
          "gradient"
  x, y    the centre as fractions of the frame (0..1; for a gradient a point on its line)
  w, h    the size as fractions of the frame (circle / linear)
  angle   rotation in degrees (gradient: the direction the correction fades towards)
  soft    the soft edge as a fraction of the frame's height
  invert  the correction goes outside instead
  points  polygon corners as (x, y) fractions
`mask(window, w, h)` is the window as 0..1 per pixel; `map_file` writes it as a 16-bit PGM that MLT's `shape` filter
reads (build.py: mask_start(shape) -> the node's lut3d -> mask_apply(affine)), and `preview` uses the same masks on a
numpy frame for the COLOR page's live preview, so the drag and the render agree.

A qualifier (Resolve's HSL qualifier) limits a node to the pixels near a colour, worked out from each frame:
  key     the picked colour, (r, g, b) 0..255
  hue     how far round the hue circle from the key's hue is still in (a fraction of the circle, either side)
  sat     how far the colourfulness (chroma) may differ, either side
  lum     how far the brightness may differ, either side
  soft    the soft edge beyond those limits
  invert  everything but those pixels
The render runs frei0r's `select0r` (hue / chroma / intensity space, box shape, slope edge) on the picture that node
gets; `qualifier_matte` is the same arithmetic in numpy (select0r.c's, frei0r 1.8 to 2.x), so the preview agrees. With a
window too, select0r runs after mask_start(shape) and keeps the smaller of the two (its "min" operation).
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

SHAPES = {"circle": "Circle", "linear": "Linear", "polygon": "Polygon", "curve": "Curve", "gradient": "Gradient"}
WINDOW = {"shape": "circle", "x": 0.5, "y": 0.5, "w": 0.4, "h": 0.4, "angle": 0.0, "soft": 0.05, "invert": False,
          "points": (), "track": ()}
TRACK_LONG = 320                # a tracked window's maps (one per frame): smaller, its edges are soft anyway
POLYGON = ((0.35, 0.3), (0.65, 0.3), (0.7, 0.7), (0.3, 0.7))
POINTED = ("polygon", "curve")          # windows drawn through points (dragged one by one on the viewer)
CURVE_STEPS = 16                        # pieces between two of a curve window's points


def curve_points(points, steps: int = CURVE_STEPS) -> list[tuple[float, float]]:
    """Resolve's Curve window: a closed Catmull-Rom spline through the points (it passes through every one), as a
    dense polygon in the same frame fractions."""
    pts = [(float(x), float(y)) for x, y in points]
    n = len(pts)
    if n < 3:
        return pts
    out = []
    for i in range(n):
        (x0, y0), (x1, y1), (x2, y2), (x3, y3) = pts[i - 1], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        for s in range(steps):
            t = s / steps
            t2, t3 = t * t, t * t * t
            out.append((0.5 * (2 * x1 + (x2 - x0) * t + (2 * x0 - 5 * x1 + 4 * x2 - x3) * t2
                               + (3 * x1 - x0 - 3 * x2 + x3) * t3),
                        0.5 * (2 * y1 + (y2 - y0) * t + (2 * y0 - 5 * y1 + 4 * y2 - y3) * t2
                               + (3 * y1 - y0 - 3 * y2 + y3) * t3)))
    return out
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
QUALIFIER = {"key": (200, 40, 40), "hue": 0.06, "sat": 0.2, "lum": 0.35, "soft": 0.15, "invert": False,
             "clean_black": 0.0, "clean_white": 0.0, "blur": 0.0, "key_gain": 1.0, "key_offset": 0.0,
             "mode": "hsl", "red": 0.15, "green": 0.15, "blue": 0.15}
# Resolve's qualifier modes: HSL (select0r's HCI space), RGB (its RGB box: each channel within its range of the key),
# LUM (HCI with hue and chroma wide open: brightness alone)
QUALIFIER_MODES = {"hsl": "HSL", "rgb": "RGB", "lum": "LUM"}
RGB_RANGES = ("red", "green", "blue")
KEY_OUT = {"key_gain": (0.0, 2.0), "key_offset": (-1.0, 1.0)}   # Resolve's Key palette, Key Output
FINESSE = ("clean_black", "clean_white", "blur")     # Resolve's Matte Finesse, 0..1 each
FINESSE_REACH = 0.03            # Blur Radius 1 = the matte averaged over a disc this many frame heights wide
K32 = np.float32(math.sqrt(3.0) / 2.0)
IPI2 = np.float32(0.5 / 3.14159265358979)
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
    if w["shape"] in POINTED and len(w["points"]) < 3:
        w["points"] = POLYGON
    w["track"] = track_of(w["track"])
    return w


def track_of(value) -> tuple:
    """A window's tracking data, normalised: ((frame in the clip, dx, dy), ...) sorted by frame, one per frame; the
    offsets are frame fractions added to the window's x / y."""
    out = {}
    for item in value or ():
        try:
            f, dx, dy = item
            out[int(f)] = (float(dx), float(dy))
        except (TypeError, ValueError):
            continue
    return tuple((f, *out[f]) for f in sorted(out))


def track_offset(window, at: int) -> tuple[float, float]:
    """Where the tracker moved the window at frame `at` of the clip: straight lines between tracked frames, held
    before the first and after the last (Resolve's tracked window stays where tracking stopped)."""
    t = track_of((window or {}).get("track"))
    if not t:
        return 0.0, 0.0
    if at <= t[0][0]:
        return t[0][1], t[0][2]
    if at >= t[-1][0]:
        return t[-1][1], t[-1][2]
    for (f0, x0, y0), (f1, x1, y1) in zip(t, t[1:]):
        if f0 <= at <= f1:
            k = (at - f0) / (f1 - f0)
            return x0 + (x1 - x0) * k, y0 + (y1 - y0) * k
    return 0.0, 0.0


def at_frame(window, at: int | None) -> dict | None:
    """The window as it is at frame `at` of the clip (moved by its tracking; points too), without tracking data."""
    w = window_of(window)
    if w is None:
        return None
    dx, dy = track_offset(w, at) if at is not None else (0.0, 0.0)
    return dict(w, x=w["x"] + dx, y=w["y"] + dy, points=tuple((x + dx, y + dy) for x, y in w["points"]), track=())


def tracked(window) -> bool:
    return bool(window and track_of(window.get("track")))


def set_track(clip, index: int, points: dict, replace: tuple[int, int] | None = None) -> dict:
    """The node's window with tracking `points` ({frame: (dx, dy)}) merged in: tracked frames inside `replace`
    (first, last) are dropped first, so tracking again over a stretch replaces it. Returns props (node_props)."""
    w = chain(clip)[index]["window"]
    if w is None:
        raise EditError("this node has no window to track")
    keep = {f: (dx, dy) for f, dx, dy in w["track"]
            if replace is None or not (replace[0] <= f <= replace[1])}
    keep.update({int(f): (float(d[0]), float(d[1])) for f, d in points.items()})
    return set_window(clip, index, dict(w, track=tuple((f, *keep[f]) for f in sorted(keep))))


def clear_track(clip, index: int) -> dict:
    w = chain(clip)[index]["window"]
    if w is None or not w["track"]:
        raise EditError("this node's window isn't tracked")
    return set_window(clip, index, dict(w, track=()))


def qualifier_of(value) -> dict | None:
    """A qualifier, normalised (defaults filled in, the key as three bytes), or None."""
    if not value:
        return None
    q = dict(QUALIFIER)
    q.update({k: v for k, v in dict(value).items() if k in QUALIFIER})
    q["key"] = tuple(max(0, min(255, int(round(float(c))))) for c in tuple(q["key"])[:3])
    for k in ("hue", "sat", "lum", "soft") + RGB_RANGES:
        q[k] = max(0.0, float(q[k]))
    for k in RGB_RANGES:
        q[k] = min(q[k], 1.0)
    q["mode"] = q["mode"] if q["mode"] in QUALIFIER_MODES else "hsl"
    q["hue"] = min(q["hue"], 0.5)
    q["invert"] = bool(q["invert"])
    for k in FINESSE:
        q[k] = max(0.0, min(1.0, float(q[k])))
    q["clean_white"] = min(q["clean_white"], 0.95 - q["clean_black"])    # something stays between the two
    for k, (lo, hi) in KEY_OUT.items():
        q[k] = max(lo, min(hi, float(q[k])))
    return q


def key_out_on(q) -> bool:
    q = qualifier_of(q)
    return q is not None and (q["key_gain"] != 1 or q["key_offset"] != 0)


def finesse_on(q) -> bool:
    q = qualifier_of(q)
    return q is not None and (any(q[k] > 0 for k in FINESSE) or key_out_on(q))


def finesse_points(q) -> list[tuple[float, float]]:
    """Where Blur Radius averages the matte (frame heights): the middle and two rings of 8 (the outer turned half a
    step), out to blur x FINESSE_REACH. Just the middle with no blur."""
    reach = qualifier_of(q)["blur"] * FINESSE_REACH
    pts = [(0.0, 0.0)]
    if reach > 0:
        for ring, r in enumerate((reach / 2, reach)):
            pts += [(r * math.cos(2 * math.pi * k / 8 + math.pi / 8 * ring),
                     r * math.sin(2 * math.pi * k / 8 + math.pi / 8 * ring)) for k in range(8)]
    return pts


def finesse_expr(q) -> str:
    """geq's alpha for Matte Finesse: each tap's alpha through Clean Black / Clean White (alpha under clean_black x 255
    goes to 0, over 255 - clean_white x 255 to 255, stretched between), then the taps averaged (Blur Radius)."""
    q = qualifier_of(q)
    lo, hi = q["clean_black"] * 255, 255 - q["clean_white"] * 255
    pts = finesse_points(q)
    taps = []
    for ox, oy in pts:
        a = f"alpha(X+({ox:.5f})*H,Y+({oy:.5f})*H)"
        taps.append(a if lo == 0 and hi == 255 else f"clip(({a}-{lo:.3f})*{255 / (hi - lo):.6f},0,255)")
    out = taps[0] if len(taps) == 1 else f"({'+'.join(taps)})/{len(taps)}"
    if key_out_on(q):                                # Key Output: gain, then offset, on the finished matte
        out = f"clip(({out})*{q['key_gain']:.4f}+{q['key_offset'] * 255:.3f},0,255)"
    return out


def finesse_matte(m: np.ndarray, q) -> np.ndarray:
    """The same in numpy on a 0..1 matte (h, w): levels per pixel, then the mean of the shifted copies (edges held)."""
    q = qualifier_of(q)
    lo, hi = q["clean_black"], 1 - q["clean_white"]
    m = np.clip((m.astype(np.float32) - lo) / (hi - lo), 0, 1) if (lo, hi) != (0, 1) else m.astype(np.float32)
    pts = finesse_points(q)
    if len(pts) == 1:
        return _key_out(m, q)
    h, w = m.shape
    acc = np.zeros_like(m)
    ys, xs = np.arange(h), np.arange(w)
    for ox, oy in pts:
        yi = np.clip(np.round(ys + oy * h).astype(int), 0, h - 1)
        xi = np.clip(np.round(xs + ox * h).astype(int), 0, w - 1)
        acc += m[yi][:, xi]
    return _key_out(acc / len(pts), q)


def _key_out(m: np.ndarray, q) -> np.ndarray:
    return np.clip(m * q["key_gain"] + q["key_offset"], 0, 1) if key_out_on(q) else m


def new_node(label: str = "") -> dict:
    return {"grade": dict(GRADE), "window": None, "on": True, "label": label, "qualifier": None}


def chain(clip) -> list[dict]:
    """Every node of a clip, node 01 first: {"grade" (normalised), "window", "on", "label"}."""
    out = [{"grade": grade.of(clip), "window": window_of(clip.get("window")), "on": True,
            "label": str(clip.get("node_label") or ""),
            "qualifier": qualifier_of(clip.get("qualifier"))}]
    for n in clip.get("nodes") or ():
        out.append({"grade": grade.normal(n.get("grade") or {}), "window": window_of(n.get("window")),
                    "on": bool(n.get("on", True)), "label": str(n.get("label") or ""),
                    "parallel": bool(n.get("parallel")), "shared": str(n.get("shared") or ""),
                    "qualifier": qualifier_of(n.get("qualifier")), "outside": bool(n.get("outside")),
                    "mixer": n.get("mixer") if n.get("mixer") in grade.MIXERS else ""})
        if out[-1]["outside"]:                       # Resolve's outside node: the node before's key, turned over
            out[-1]["window"], out[-1]["qualifier"] = outside_key(out[-2])
        src = n.get("key_from")
        if isinstance(src, int) and 0 <= src < len(out) - 1:     # Key Input: an earlier node's key is this one's
            out[-1]["key_from"], out[-1]["key_invert"] = src, bool(n.get("key_invert"))
            if out[-1]["key_invert"]:
                out[-1]["window"], out[-1]["qualifier"] = outside_key(out[src])
            else:
                out[-1]["window"], out[-1]["qualifier"] = out[src]["window"], out[src].get("qualifier")
    return out


def key_sources(clip, index: int) -> list[int]:
    """The earlier nodes whose key node `index` can take (Key Input): those with a window or a qualifier."""
    ch = chain(clip)
    return [i for i in range(min(index, len(ch)))
            if ch[i]["window"] is not None or ch[i].get("qualifier") is not None]


def set_key_input(clip, index: int, source: int | None, invert: bool = False) -> dict:
    """Resolve's key connection: node `index` grades through node `source`'s window and qualifier (inverted: what
    that key leaves out) and follows changes to them; None disconnects it (its own key, if any, comes back).
    EditError for node 01, a later or keyless source, an outside node, or an inverted key with both a window and a
    qualifier (MLT's one mask can't hold "outside the window or outside the colour")."""
    nodes = _extra(clip)
    if index == 0:
        raise EditError("Node 01 is the first node: there's no earlier key to take.")
    if not 0 < index <= len(nodes):
        raise EditError("There's no such node.")
    n = nodes[index - 1]
    if source is None:
        n.pop("key_from", None)
        n.pop("key_invert", None)
        return {"nodes": nodes}
    if n.get("outside"):
        raise EditError("An outside node already takes the key of the node before it.")
    if source not in key_sources(clip, index):
        raise EditError(f"Node {int(source) + 1:02d} has no window or qualifier to take a key from.")
    src = chain(clip)[source]
    if invert and src["window"] is not None and src.get("qualifier") is not None:
        raise EditError(f"Node {source + 1:02d} has a window and a qualifier: its key can be taken as it is, not "
                        "inverted.")
    n["key_from"], n["key_invert"] = int(source), bool(invert)
    return {"nodes": nodes}


def outside_key(source: dict) -> tuple[dict | None, dict | None]:
    """(window, qualifier) of an outside node fed by `source`: its window or its qualifier inverted, so the node grades
    everything the source doesn't. A source with both keeps only its window here: the complement of "window and
    qualifier" is "outside the window or outside the colour", which MLT's one mask can't hold (Alt+O refuses it)."""
    w, q = source.get("window"), source.get("qualifier")
    if w is not None:
        return {**w, "invert": not w["invert"]}, None
    if q is not None:
        return None, {**q, "invert": not q["invert"]}
    return None, None


def add_outside(clip, index: int) -> tuple[dict, int]:
    """Resolve's Add Outside Node (Alt+O): a node after `index` that grades everything outside that node's window or
    qualifier. It follows the node before it: change that one's key and the outside moves with it."""
    ch = chain(clip)
    if not 0 <= index < len(ch):
        raise EditError("There's no such node.")
    src = ch[index]
    if src["window"] is None and src.get("qualifier") is None:
        raise EditError(f"Node {index + 1:02d} has no window or qualifier, so it has no outside.")
    if src["window"] is not None and src.get("qualifier") is not None:
        raise EditError(f"Node {index + 1:02d} has a window and a qualifier: an outside node here takes one of them. "
                        "Put the qualifier in a node of its own first.")
    if in_parallel(clip, index):
        raise EditError("Parallel nodes mix colour only: an outside node needs a serial node with a key.")
    nodes = _extra(clip)
    if len(nodes) + 1 >= MAX_NODES:
        raise EditError(f"A clip can have up to {MAX_NODES} nodes.")
    n = new_node()
    n["outside"] = True
    nodes.insert(index, n)
    _keys_moved(nodes, index + 1, 1)
    return {"nodes": nodes}, index + 1


def is_outside(clip, index: int) -> bool:
    return index > 0 and bool(chain(clip)[index].get("outside"))


def groups(clip) -> list[list[int]]:
    """Node indexes in runs: a node marked parallel shares its input with the one before it (Resolve's parallel
    nodes, joined by a Parallel Mixer)."""
    out: list[list[int]] = []
    for i, n in enumerate(chain(clip)):
        if n.get("parallel") and out:
            out[-1].append(i)
        else:
            out.append([i])
    return out


def in_parallel(clip, index: int) -> bool:
    return any(index in g and len(g) > 1 for g in groups(clip))


def mixer(clip, index: int) -> str:
    """The mixer of the group holding node `index`: "" = Resolve's Parallel Mixer (changes added up), else a Layer
    Mixer mode (grade.LAYER_MODES; later members laid over earlier ones). A node on its own: ""."""
    ch = chain(clip)
    grp = next((g for g in groups(clip) if index in g), [index])
    return next((ch[i]["mixer"] for i in grp[1:] if ch[i].get("mixer")), "")


def set_mixer(clip, index: int, mode: str) -> dict:
    """The group holding node `index` becomes a Layer Mixer with `mode`, or ("") a Parallel Mixer again."""
    if mode and mode not in grade.MIXERS:
        raise EditError("There's no such layer mode.")
    grp = next((g for g in groups(clip) if index in g), None)
    if grp is None or len(grp) < 2:
        raise EditError(f"Node {index + 1:02d} isn't in a parallel or layer group.")
    if mode == grade.SPLIT and len(grp) != 3:
        raise EditError("A Splitter / Combiner takes three nodes: red, green and blue.")
    nodes = _extra(clip)
    for i in grp[1:]:
        if mode:
            nodes[i - 1]["mixer"] = mode
        else:
            nodes[i - 1].pop("mixer", None)
    return {"nodes": nodes}


def add_splitter(clip, index: int) -> tuple[dict, int]:
    """Resolve's Add Splitter / Combiner Nodes: node `index` (on its own, no window or qualifier) grades the red
    channel and two new nodes beside it the green and the blue, each seeing its channel as a grey picture; the
    combiner takes each one's own channel back. Returns (props, the green node's index)."""
    grp = next((g for g in groups(clip) if index in g), None)
    if grp is None:
        raise EditError("There's no such node.")
    if len(grp) > 1:
        raise EditError(f"Node {index + 1:02d} is already in a parallel or layer group.")
    props, at = add_parallel(clip, index)
    nodes = props["nodes"]
    if len(nodes) + 1 >= MAX_NODES:
        raise EditError(f"A clip can have up to {MAX_NODES} nodes.")
    blue = new_node()
    blue["parallel"] = True
    nodes.insert(at, blue)
    _keys_moved(nodes, at + 1, 1)
    for i in (at - 1, at):
        nodes[i]["mixer"] = grade.SPLIT
    nodes[at - 1]["label"] = nodes[at - 1].get("label") or "G"
    nodes[at]["label"] = "B"
    return {"nodes": nodes}, at


def add_layer(clip, index: int) -> tuple[dict, int]:
    """Resolve's Add Layer Node: a node beside `index` (as Add Parallel Node) whose group is a Layer Mixer; the new
    node is laid over the others (Normal: it wins). A group that's already a layer group keeps its mode."""
    mode = mixer(clip, index) or "normal"
    props, at = add_parallel(clip, index)
    nodes = props["nodes"]
    i = at - 1                                       # the new node in `nodes`; its group runs back while parallel
    while i >= 0 and nodes[i].get("parallel"):
        nodes[i]["mixer"] = mode
        i -= 1
    return {"nodes": nodes}, at


def stages(clip) -> list[dict]:
    """What plays, in order: a serial node as itself, or a parallel group's on / graded members as one stage
    {"mix": [grades], "grade": None, "window": None, "qualifier": None} (one member left: that node alone)."""
    ch = chain(clip)
    out = []
    for g in groups(clip):
        layer = next((ch[i]["mixer"] for i in g[1:] if ch[i].get("mixer")), "")
        if layer == grade.SPLIT:                     # channel n = member n: off / neutral members keep their slot
            slots = [ch[i]["grade"] if ch[i]["on"] and not grade.neutral(ch[i]["grade"]) else None for i in g]
            if any(s is not None for s in slots):
                out.append({"mix": slots, "grade": None, "window": None, "qualifier": None, "on": True,
                            "layer": layer})
            continue
        live = [ch[i] for i in g if ch[i]["on"] and (layer or not grade.neutral(ch[i]["grade"]))]
        if len(g) == 1 or len(live) <= 1:            # a neutral layer member passes its input: nothing to play
            out.extend(n for n in live if not grade.neutral(n["grade"]))
        else:
            out.append({"mix": [n["grade"] for n in live], "grade": None, "window": None, "qualifier": None,
                        "on": True, "layer": layer})
    return out


def add_parallel(clip, index: int) -> tuple[dict, int]:
    """Resolve's Add Parallel Node (Alt+P): a neutral node beside `index` (after its group's last member) that gets
    the same input; their changes are added up. Windows, qualifiers and blur don't mix that way: refused here."""
    ch = chain(clip)
    if not 0 <= index < len(ch):
        raise EditError("There's no such node.")
    grp = next(g for g in groups(clip) if index in g)
    for i in grp:
        if ch[i]["window"] is not None or ch[i].get("qualifier") is not None:
            raise EditError(f"Node {i + 1:02d} has a window or a qualifier: parallel nodes here mix colour only.")
    nodes = _extra(clip)
    if len(nodes) + 1 >= MAX_NODES:
        raise EditError(f"A clip can have up to {MAX_NODES} nodes.")
    at = grp[-1]                                     # after the group's last member: index in `nodes` = at
    n = new_node()
    n["parallel"] = True
    nodes.insert(at, n)
    _keys_moved(nodes, at + 1, 1)
    return {"nodes": nodes}, at + 1


def make_serial(clip, index: int) -> dict:
    """A parallel node back in the serial chain (it then takes the group's mixed result)."""
    nodes = _extra(clip)
    if not 0 < index <= len(nodes):
        raise EditError("There's no such node.")
    nodes[index - 1].pop("parallel", None)
    return {"nodes": nodes}


def active(clip) -> list[dict]:
    """The nodes that change the picture: switched on and not neutral."""
    return [n for n in chain(clip) if n["on"] and not grade.neutral(n["grade"])]


def simple(clip) -> bool:
    """One node, no window, no qualifier: the clip's grade is the one LUT it has always been."""
    return (not (clip.get("nodes") or ()) and window_of(clip.get("window")) is None
            and qualifier_of(clip.get("qualifier")) is None)


def neutral(clip) -> bool:
    return not active(clip)


def _extra(clip) -> list[dict]:
    return [copy.deepcopy(dict(n)) for n in (clip.get("nodes") or ())]


LABEL_LONGEST = 24                     # a node label's letters (Resolve's labels are short words: SKIN, SKY, LOOK)


def set_label(clip, index: int, text: str) -> dict:
    """Resolve's Node Label: the props that name node `index` (node 01's name is the clip's `node_label`); '' clears.
    EditError for a node that isn't there or a name too long."""
    text = " ".join(str(text or "").split())
    if len(text) > LABEL_LONGEST:
        raise EditError(f"A node label can be at most {LABEL_LONGEST} letters long.")
    if index == 0:
        return {"node_label": text}
    nodes = _extra(clip)
    if not 0 < index <= len(nodes):
        raise EditError("There's no such node.")
    nodes[index - 1]["label"] = text
    return {"nodes": nodes}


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
    if is_outside(clip, index):
        raise EditError("An outside node follows the node before it: change that node's window.")
    if w is not None and in_parallel(clip, index):
        raise EditError("Parallel nodes mix colour only: make this node serial to give it a window.")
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
    _keys_moved(nodes, at + 1, 1)
    return {"nodes": nodes}, at + 1


def _keys_moved(nodes: list, first: int, delta: int):
    """Key Input sources at chain index `first` or later move by `delta` (a node was put in before them)."""
    for n in nodes:
        if isinstance(n.get("key_from"), int) and n["key_from"] >= first:
            n["key_from"] += delta


def _keys_kept(clip, nodes: list, gone: int):
    """Before node `gone` is deleted: nodes taking its key keep that key as their own; later sources move down.
    `nodes` is the extra list (entry j = chain index j + 1)."""
    ch = chain(clip)
    for j, n in enumerate(nodes):
        src = n.get("key_from")
        if not isinstance(src, int):
            continue
        if src == gone:
            n["window"], n["qualifier"] = ch[j + 1]["window"], ch[j + 1].get("qualifier")
            n.pop("key_from", None)
            n.pop("key_invert", None)
        elif src > gone:
            n["key_from"] = src - 1


def delete_node(clip, index: int) -> dict:
    """Deleting node 01 moves node 02 into its place (its grade and window become the clip's own)."""
    nodes = _extra(clip)
    _keys_kept(clip, nodes, index)
    if index == 0:
        if not nodes:
            return {**dict(GRADE), "window": None, "qualifier": None}
        first = nodes.pop(0)
        if first.get("outside"):                     # its key came from node 01: it keeps that key as its own
            first["window"], first["qualifier"] = chain(clip)[1]["window"], chain(clip)[1]["qualifier"]
        return {**grade.normal(first.get("grade") or {}), "window": window_of(first.get("window")),
                "qualifier": qualifier_of(first.get("qualifier")), "nodes": nodes}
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
    out["qualifier"] = qualifier_of(clip.get("qualifier"))
    out["nodes"] = _extra(clip)
    out["node_label"] = str(clip.get("node_label") or "")
    return out


def graph_nodes(graph: dict) -> list[dict]:
    """A whole grade (`grade_props`' shape: node 01's GRADE keys, window, qualifier, then "nodes") as a list of node
    dicts, node 01 first."""
    first = new_node()
    first["grade"] = {k: copy.deepcopy(graph[k]) for k in GRADE if k in graph}
    first["window"] = window_of(graph.get("window"))
    first["qualifier"] = qualifier_of(graph.get("qualifier"))
    return [first] + [copy.deepcopy(dict(n)) for n in (graph.get("nodes") or ())]


def append_graph(clip, graph: dict) -> dict:
    """Resolve's Append Node Graph (the Gallery's right-click): the still's nodes after the clip's own, which stay as
    they are; the first appended node is serial (it takes the clip's graded picture)."""
    extra = _extra(clip) + graph_nodes(graph)
    if len(extra) + 1 > MAX_NODES:
        raise EditError(f"A clip can have up to {MAX_NODES} nodes: this would make {len(extra) + 1}.")
    extra[len(_extra(clip))].pop("parallel", None)
    return {"nodes": extra}


def reset_props() -> dict:
    return {**dict(GRADE), "window": None, "qualifier": None, "nodes": []}


def reset_keep_nodes(clip) -> dict:
    """Resolve's Reset Grades and Keep Nodes: every node's colour back to neutral; the nodes, their windows,
    qualifiers, labels and on / off states stay."""
    extra = _extra(clip)
    for n in extra:
        n["grade"] = {}
    return {**dict(GRADE), "nodes": extra}


def reset_node(clip, index: int) -> dict:
    """Resolve's Reset Selected Node Grade: that node's colour back to neutral, nothing else."""
    return node_props(clip, index, **dict(GRADE))


def set_qualifier(clip, index: int, qualifier) -> dict:
    """Props for node `index`'s qualifier (None removes it)."""
    q = qualifier_of(qualifier)
    if is_outside(clip, index):
        raise EditError("An outside node follows the node before it: change that node's qualifier.")
    if q is not None and in_parallel(clip, index):
        raise EditError("Parallel nodes mix colour only: make this node serial to give it a qualifier.")
    if index == 0:
        return {"qualifier": q}
    nodes = _extra(clip)
    if not 0 < index <= len(nodes):
        raise EditError("There's no such node.")
    nodes[index - 1]["qualifier"] = q
    return {"nodes": nodes}


# ----------------------------------------------------------------------------------------------------- the qualifier
def _hci(r, g, b):
    a = r - np.float32(0.5) * g - np.float32(0.5) * b
    bb = K32 * (g - b)
    return (np.arctan2(bb, a) * IPI2).astype(np.float32), np.hypot(a, bb).astype(np.float32), \
        (np.float32(0.3333) * (r + g + b)).astype(np.float32)


def select0r_params(q) -> dict:
    """The qualifier as select0r's parameters (by index: names differ between frei0r versions' spellings)."""
    q = qualifier_of(q)
    ranges, space = _ranges(q)
    return {"0": "#%02x%02x%02x" % q["key"], "1": 1.0 if q["invert"] else 0.0, "2": ranges[0], "3": ranges[1],
            "4": ranges[2], "5": q["soft"], "6": space, "7": 0.0, "8": 1.0, "9": 0.0}


def _ranges(q) -> tuple[tuple[float, float, float], float]:
    """The three half-ranges select0r gets and its colour space ("6": 0 = RGB, 1 = HCI) for the qualifier's mode."""
    if q["mode"] == "rgb":
        return (q["red"], q["green"], q["blue"]), 0.0
    if q["mode"] == "lum":
        return (0.5, 1.0, q["lum"]), 1.0          # every hue, every chroma (HCI's chroma is at most 1)
    return (q["hue"], q["sat"], q["lum"]), 1.0


def qualifier_matte(rgb8: np.ndarray, q) -> np.ndarray:
    """What select0r writes as alpha, 0..255 (uint8), for a picture (h, w, 3 uint8): HCI space, box shape, slope."""
    q = qualifier_of(q)
    px = rgb8.astype(np.float32) * np.float32(1 / 256)          # select0r reads bytes / 256
    kr, kg, kb = (np.float32(v / 255) for v in q["key"])       # MLT hands frei0r the colour as bytes / 255
    inv = (lambda d: np.float32(1.0 / d) if d != 0 else np.float32(1e6))
    (d0, d1, d2), space = _ranges(q)
    if space == 0.0:                                            # RGB: a box round the key
        ax = np.abs(px[..., 0] - kr) * inv(np.float32(d0))
        ay = np.abs(px[..., 1] - kg) * inv(np.float32(d1))
        az = np.abs(px[..., 2] - kb) * inv(np.float32(d2))
    else:
        h, c, i = _hci(px[..., 0], px[..., 1], px[..., 2])
        kh, kc, ki = _hci(np.array(kr), np.array(kg), np.array(kb))
        ax = (np.float32(0.5) - np.abs(np.abs(h - kh) - np.float32(0.5))) * inv(np.float32(d0))
        ay = np.abs(c - kc) * inv(np.float32(d1))
        az = np.abs(i - ki) * inv(np.float32(d2))
    dd = np.maximum(np.maximum(ax, ay), az) ** 2
    islp = np.float32(0.2 / q["soft"]) if q["soft"] > 0.000001 else np.float32(200000.0)
    a = np.where(dd < 1, np.float32(1.0), np.maximum(np.float32(0), np.float32(1) - islp * (dd - 1)))
    if q["invert"]:
        a = np.float32(1) - a
    return (a * np.float32(255.0)).astype(np.uint8)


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
    elif w["shape"] in POINTED:
        corners = curve_points(w["points"]) if w["shape"] == "curve" else w["points"]
        pts = [(x * aspect, y) for x, y in corners]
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
    w = dict(window_of(window), track=())
    mw, mh = map_size(width, height, long)
    key = json.dumps([MAP_VERSION, w, mw, mh], sort_keys=True)
    path = os.path.join(_cache_dir(), "window-" + hashlib.sha1(key.encode()).hexdigest()[:16] + ".pgm")
    if not os.path.exists(path):
        _write_map(path, w, mw, mh)
    return path


def _write_map(path: str, w: dict, mw: int, mh: int):
    write_matte(path, mask(w, mw, mh))


def write_matte(path: str, m: np.ndarray):
    """A 0..1 matte (h, w) as the 16-bit PGM MLT's `shape` reads (calibrated as the windows' maps)."""
    mh, mw = m.shape
    t = np.interp(1.0 - np.clip(m, 0.0, 1.0), _S3, _T)      # the inverse of the filter's smoothstep
    v = np.clip((LO + t * (HI - LO)) / A_PER_V, 0.0, 1.0)
    data = np.round(v * 65535).astype(">u2")
    tmp = path + f".{os.getpid()}.part"
    with open(tmp, "wb") as f:
        f.write(f"P5\n{mw} {mh}\n65535\n".encode("ascii"))
        f.write(data.tobytes())
    os.replace(tmp, path)


def track_maps(window, width: int, height: int, head: int, count: int, long: int = TRACK_LONG) -> str:
    """A tracked window as a numbered map sequence (m00000.pgm ...): map i is the window at clip frame i - head (the
    clip's wrapper counts a transition's head frames first). MLT's `shape` filter reads its resource as a producer
    and takes the frame at its own position, so the mask moves frame by frame. Returns FFmpeg's pattern path."""
    w = window_of(window)
    mw, mh = map_size(width, height, long)
    key = json.dumps([MAP_VERSION, w, mw, mh, head, count], sort_keys=True)
    folder = os.path.join(_cache_dir(), "track-" + hashlib.sha1(key.encode()).hexdigest()[:16])
    done = os.path.join(folder, "done")
    if not os.path.exists(done):
        os.makedirs(folder, exist_ok=True)
        for i in range(count):
            _write_map(os.path.join(folder, f"m{i:05d}.pgm"), at_frame(w, i - head), mw, mh)
        open(done, "w").close()
    return os.path.join(folder, "m%05d.pgm")


def frame_maps(windows: list, width: int, height: int, long: int = TRACK_LONG) -> str:
    """A window per frame as a numbered map sequence (as `track_maps`): map i = windows[i] (an animated Shape Mask).
    Returns FFmpeg's pattern path."""
    ws = [window_of(w) for w in windows]
    mw, mh = map_size(width, height, long)
    key = json.dumps([MAP_VERSION, ws, mw, mh], sort_keys=True)
    folder = os.path.join(_cache_dir(), "anim-" + hashlib.sha1(key.encode()).hexdigest()[:16])
    done = os.path.join(folder, "done")
    if not os.path.exists(done):
        os.makedirs(folder, exist_ok=True)
        for i, w in enumerate(ws):
            _write_map(os.path.join(folder, f"m{i:05d}.pgm"), w, mw, mh)
        open(done, "w").close()
    return os.path.join(folder, "m%05d.pgm")


# ------------------------------------------------------------------------------------------------------ previewing
def node_matte(rgb8: np.ndarray, node: dict) -> np.ndarray | None:
    """Where a node's correction goes on this picture (the one the node gets), 0..1 (h, w), None = everywhere: its
    window, its qualifier, or the smaller of the two."""
    h, w = rgb8.shape[:2]
    m = None if node.get("window") is None else mask(node["window"], w, h)
    q = node.get("qualifier")
    if q is not None:
        qm = qualifier_matte(rgb8, q).astype(np.float32) / 255
        m = qm if m is None else np.minimum(m, qm)
        if finesse_on(q):                            # Matte Finesse on the node's matte, as build.py's geq
            m = finesse_matte(m, q)
    return m


def preview(rgb8: np.ndarray, clip, tables: dict | None = None, upto: int | None = None,
            at: int | None = None) -> np.ndarray:
    """A picture (h, w, 3 uint8) through the clip's nodes, as the render does: each node's LUT, blended through its
    window / qualifier. `tables` caches grade.table by grade.key; `upto` stops before that node (what it gets); `at`
    = the frame in the clip (where tracked windows are)."""
    out = rgb8
    chain_ = chain(clip)
    for grp in groups(clip):
        if upto is not None and upto <= grp[-1]:     # a parallel member's input is its group's input
            break
        layer = next((chain_[i]["mixer"] for i in grp[1:] if chain_[i].get("mixer")), "")
        if layer == grade.SPLIT:
            slots = [chain_[i]["grade"] if chain_[i]["on"] and not grade.neutral(chain_[i]["grade"]) else None
                     for i in grp]
            if any(s is not None for s in slots):
                k = "split:" + "|".join(grade.key(s) if s is not None else "-" for s in slots)
                tbl = tables.get(k) if tables is not None else None
                if tbl is None:
                    tbl = grade.mix_table(slots, layer=layer)
                    if tables is not None:
                        tables[k] = tbl
                out = grade.apply(out, tbl)
            continue
        live = [chain_[i] for i in grp if chain_[i]["on"] and (layer or not grade.neutral(chain_[i]["grade"]))]
        if len(live) > 1:                             # the Parallel / Layer Mixer: one table for the group
            k = f"mix:{layer}:" + "|".join(grade.key(n["grade"]) for n in live)
            tbl = tables.get(k) if tables is not None else None
            if tbl is None:
                tbl = grade.mix_table([n["grade"] for n in live], layer=layer)
                if tables is not None:
                    tables[k] = tbl
            out = grade.apply(out, tbl)
            continue
        live = [n for n in live if not grade.neutral(n["grade"])]     # a lone neutral layer member: nothing
        if not live:
            continue
        n = live[0]
        k = grade.key(n["grade"])
        tbl = tables.get(k) if tables is not None else None
        if tbl is None:
            try:
                tbl = grade.table(n["grade"])
            except grade.CubeError:
                tbl = grade.table({**n["grade"], "lut": ""})
            if tables is not None:
                tables[k] = tbl
        done = grade.apply(grade.apply_spatial(out, n["grade"]), tbl)
        if n["window"] is not None and at is not None:
            n = dict(n, window=at_frame(n["window"], at))
        m = node_matte(out, n)
        if m is None:
            out = done
        else:
            m = m[..., None]
            out = np.clip(done * m + out * (1 - m) + 0.5, 0, 255).astype(np.uint8)
    return out


def crop_window(fl: float, fr: float, ft: float, fb: float, soft: float = 0.0, aspect: float = 1.0) -> dict:
    """Resolve's Cropping as a rectangle: what's kept of the picture, edges as fractions of it. `soft` = Softness in
    frame heights: the fade runs inward from the crop line (clear there, the whole picture `soft` inside), so the
    rectangle shrinks by half of it on each side and the mask's fade spreads `soft` / 2 either side of that."""
    sx, sy = soft / 2 / aspect, soft / 2
    return {"shape": "linear", "x": (fl + 1 - fr) / 2, "y": (ft + 1 - fb) / 2,
            "w": max(0.0, 1 - fl - fr - 2 * sx), "h": max(0.0, 1 - ft - fb - 2 * sy), "soft": soft / 2}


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
    if w["shape"] == "curve":
        return curve_points(w["points"])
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
