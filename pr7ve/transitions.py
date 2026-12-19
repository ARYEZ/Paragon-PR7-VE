"""Transitions (Resolve's Video and Audio Transitions), no Qt, no MLT.

A transition belongs to the clip that comes in: `Clip.dissolve` is its length in frames (the name stays from 0.1's
cross dissolve, so older projects open unchanged) and the clip's `tr_*` props say what it is (`DEFAULTS`). Its
**alignment** says where it sits on the cut (`split`): centred (half before, half after), starting on the edit (all
after: the clip going out runs on past the cut) or ending on it (all before: the clip coming in starts early). Either
way it needs that much spare source ("handles") on each clip; `Project.transition_span` shortens it to what's there.

How build.py plays each kind (all MLT, nothing drawn by us):
- wipes (`WIPES`): MLT's `luma` transition with a greyscale map (`map_file`): a pixel turns to the new shot once the
  transition's progress passes its grey. The map holds the wipe's shape; easing is built into its greys (`luma_map`:
  a pixel switches at the time the eased progress reaches its place), feather is `luma`'s softness.
- cross dissolve: `luma` with no map (linear), or an eased `affine` transition fading the new shot's opacity in.
- dip to colour: each clip fades into the colour over its half (an `affine` filter over a colour background), the two
  dissolved at the middle where both are the colour.
- push / slide: an `affine` transition moving the new shot in from the side `angle` points to (`offset`); push also
  moves the old shot out the other way (an `affine` filter on its tail).
- audio cross fades (`AUDIO_KINDS`): `mix` (sum) with each side's level following `gains` (+3 dB = equal power, no dip
  in loudness; 0 dB = linear; -3 dB = a dip in the middle).
"""
from __future__ import annotations

import hashlib
import math
import os
import tempfile

import numpy as np

from . import keys

KINDS = {"dissolve": "Cross Dissolve", "dip": "Dip to Color", "edge": "Edge Wipe", "clock": "Clock Wipe",
         "iris": "Iris", "barn": "Barn Door", "push": "Push", "slide": "Slide",
         "center": "Center Wipe", "venetian": "Venetian Blind", "band": "Band Wipe", "spiral": "Spiral Wipe",
         "x": "X Wipe", "diamond": "Diamond Iris", "box": "Box", "star": "Star", "heart": "Heart",
         "radial": "Radial Wipe", "blur": "Blur Dissolve",
         "arrow": "Arrow Iris", "cross": "Cross Iris", "eye": "Eye Iris", "hexagon": "Hexagon Iris",
         "oval": "Oval Iris", "pentagon": "Pentagon Iris", "square": "Square Iris", "triangle": "Triangle Iris",
         "additive": "Additive Dissolve", "nonadditive": "Non-Additive Dissolve", "zoom": "Zoom",
         "smooth": "Smooth Cut", "flash": "Brightness Flash", "spin": "Spin",
         "split": "Split"}
AUDIO_KINDS = {"+3": "Cross Fade +3 dB", "0": "Cross Fade 0 dB", "-3": "Cross Fade -3 dB"}
WIPES = ("edge", "clock", "iris", "barn", "center", "venetian", "band", "spiral", "x", "diamond", "box", "star",
         "heart", "radial", "arrow", "cross", "eye", "hexagon", "oval", "pentagon", "square", "triangle")
NO_ANGLE = ("spin", "smooth", "blur", "flash", "iris", "barn", "x", "diamond", "box", "star", "heart", "cross", "eye", "hexagon", "oval", "pentagon",
            "square", "triangle")
# Brightness Flash (Resolve's Fusion transition): A brightens and burns out to white by the middle, B comes out of the
# white; MLT's brightness filter at this level overexposes, a white dip under it makes the middle pure white
FLASH = 6.0
BLUR = 0.04             # Blur Dissolve: the blur's radius at its strongest, as a share of the frame's height
POLYGONS = {"triangle": 3, "pentagon": 5, "hexagon": 6}    # regular, one corner up   # shapes that open from the centre
BLINDS = 8                        # Venetian Blind's slats and Band Wipe's bands
MOVES = ("push", "slide")
# Resolve's Zoom (Motion): a dissolve while the camera seems to fly forward: A grows from full size to ZOOM_OUT about
# the middle as it fades, B grows from ZOOM_IN to full size; reversed, the camera pulls back (A shrinks, B shrinks in)
ZOOMS = ("zoom",)
# Resolve's Spin (Motion): B spins in over A from a speck in the middle to full size, turning SPIN_TURN degrees on the
# way (anticlockwise; reversed, clockwise); MLT's affine transition animates both its rect and fix_rotate_x
SPINS = ("spin",)
SPIN_START = 0.05
SPIN_TURN = 360.0


# Resolve's Split (Motion): A is cut in two through the middle and the halves slide apart, B shows in the opening.
# Angle 0 = the halves part left and right (90: up and down); geq draws both sides (build.py split_filters): inside a
# playlist mix, FFmpeg's T counts from 0 at the transition's first frame on both clips
SPLITS = ("split",)
EASE_EXPR = {"linear": "{t}", "in": "(1-cos({t}*PI/2))", "out": "sin({t}*PI/2)", "inout": "((1-cos(PI*{t}))/2)"}


def split_dir(angle: float) -> tuple[float, float]:
    """The way the second half moves (x right, y down, unit length) for Split at `angle` (anticlockwise)."""
    a = math.radians(angle)
    return math.cos(a), -math.sin(a)


def split_reach(angle: float, w: float, h: float) -> float:
    """How far each half must move (px) to leave the frame: half the frame's extent along the direction."""
    dx, dy = split_dir(angle)
    return (w * abs(dx) + h * abs(dy)) / 2


def split_progress(ease: str, fps: float, n: int) -> str:
    """geq's 0..1 progress through an n-frame transition from T (seconds since its first frame), eased like keys."""
    t = f"clip(T*{fps:.6f}/{max(1, n - 1)},0,1)"
    return EASE_EXPR.get(ease, "{t}").format(t=t)


def split_moved(x: float, y: float, w: float, h: float, angle: float, s: float):
    """Python's Split (for tests and the tile): where A's pixel at (x, y) comes from at progress s (eased), or None
    where B shows."""
    dx, dy = split_dir(angle)
    d = (x - w / 2) * dx + (y - h / 2) * dy
    m = s * split_reach(angle, w, h)
    if abs(d) < m:
        return None
    k = m if d >= 0 else -m
    return x - k * dx, y - k * dy


def spin_turn(reverse: bool) -> float:
    """B's rotation (MLT degrees, positive = clockwise on screen) at the transition's first frame; 0 at its last."""
    return SPIN_TURN if reverse else -SPIN_TURN
ZOOM_OUT = 1.6
ZOOM_IN = 0.6


def zoom_scales(reverse: bool) -> tuple[tuple[float, float], tuple[float, float]]:
    """((A's first, last scale), (B's first, last scale)) for the Zoom transition."""
    if reverse:
        return (1.0, ZOOM_IN), (ZOOM_OUT, 1.0)
    return (1.0, ZOOM_OUT), (ZOOM_IN, 1.0)
# Resolve's Additive / Non-Additive Dissolve: A stays full for the first half then fades to black, B rises from black
# over the first half then stays full (`blend_levels`); the two are mixed by cairoblend in this mode: added (the
# middle is both at full, brighter), or the lighter of the two per pixel (the bright parts of each show first)
BLENDS = {"additive": "add", "nonadditive": "lighten"}


def blend_levels(t: float) -> tuple[float, float]:
    """(A's level, B's level) t of the way through an additive / non-additive dissolve."""
    return min(1.0, 2 * (1 - t)), min(1.0, 2 * t)
ALIGNS = ("start", "center", "end")
ALIGN_NAMES = {"start": "Start on edit", "center": "Center on edit", "end": "End on edit"}
EASES = keys.EASES
DEFAULTS = {"tr_kind": "dissolve", "tr_align": "center", "tr_ease": "linear", "tr_angle": 0.0, "tr_feather": 0.0,
            "tr_color": "#000000", "tr_reverse": False}
AUDIO_DEFAULT = "+3"
MAP_SIZE = (640, 360)            # luma scales a map to the frame
MAP_VERSION = 1                  # bump when the maps change (cached by content)
SILENT_DB = -90.0


def kind_of(clip, audio: bool) -> str:
    """The transition's kind for a clip on a video (`audio` False) or audio track; unknown kinds fall back."""
    k = str(clip.props.get("tr_kind") or "")
    if audio:
        return k if k in AUDIO_KINDS else AUDIO_DEFAULT
    return k if k in KINDS else "dissolve"


def name(kind: str) -> str:
    return KINDS.get(kind) or AUDIO_KINDS.get(kind) or kind


def split(align: str, frames: int) -> tuple[int, int]:
    """(frames before the cut, frames after it) for a transition `frames` long."""
    if align == "start":
        return 0, frames
    if align == "end":
        return frames, 0
    return frames // 2, frames // 2


def ease(t: float, how: str) -> float:
    return keys.eased(max(0.0, min(1.0, t)), how if how in EASES else "linear")


# ------------------------------------------------------------------------------------------------- wipes (luma maps)
def _shape(kind: str, angle: float, w: int, h: int) -> np.ndarray:
    """Where each pixel lies along the wipe, 0 (turns first) .. 1 (last)."""
    y, x = np.mgrid[0:h, 0:w].astype(np.float64)
    x = (x + 0.5) / w - 0.5                       # centred, in picture units (the map is stretched to the frame)
    y = (y + 0.5) / h - 0.5
    if kind == "edge":                            # a straight edge travelling towards `angle` (0 = to the right)
        a = math.radians(angle)
        d = x * math.cos(a) - y * math.sin(a)     # screen y points down: an angle goes counter-clockwise
        reach = (abs(math.cos(a)) + abs(math.sin(a))) / 2
        v = (d + reach) / (2 * reach)
    elif kind == "clock":                         # a hand sweeping clockwise from `angle` (0 = twelve o'clock)
        v = ((np.degrees(np.arctan2(x, -y)) - angle) % 360) / 360
    elif kind == "iris":                          # a circle opening from the centre
        r = np.hypot(x * 16 / 9, y)
        v = r / r.max()
    elif kind == "radial":                        # a hand sweeping from the top-left corner, top edge to left edge
        sweep = np.degrees(np.arctan2(y + 0.5, (x + 0.5) * 16 / 9))
        v = sweep / 90.0
        if angle % 180 >= 90:                     # 90 / 270: from the left edge round to the top instead
            v = 1.0 - v
    elif kind == "barn":                          # two doors opening from the middle
        v = np.abs(x) / 0.5
    elif kind in ("center", "venetian", "band"):
        a = math.radians(angle)
        d = x * math.cos(a) - y * math.sin(a)     # along the wipe
        reach = (abs(math.cos(a)) + abs(math.sin(a))) / 2
        u = (d + reach) / (2 * reach)
        if kind == "center":                      # a band opening from the centre line both ways
            v = np.abs(d) / reach
        elif kind == "venetian":                  # slats all turning at once
            v = (u * BLINDS) % 1.0
        else:                                     # bands sliding in from both sides in turn
            across = (x * math.sin(a) + y * math.cos(a) + reach) / (2 * reach)
            k = np.floor(np.clip(across, 0, 0.9999) * BLINDS)
            v = np.where(k % 2 == 0, u, 1.0 - u)
    elif kind == "spiral":                        # a hand sweeping round and outwards at once
        turns = 3.0
        r = np.hypot(x * 16 / 9, y)
        r = r / r.max()
        theta = ((np.degrees(np.arctan2(x, -y)) - angle) % 360) / 360
        v = np.floor(r * turns - theta) + theta + 1
        v = (v - v.min()) / (v.max() - v.min())
    elif kind in ("oval", "square"):              # the frame's own shape opening from the centre
        v = np.hypot(x, y) if kind == "oval" else np.maximum(np.abs(x), np.abs(y))
        v = v / v.max()
    elif kind in POLYGONS or kind in ("cross", "eye", "arrow"):
        ax, ay = x * 16 / 9, -y                   # square units, y up
        if kind in POLYGONS:                      # the scale whose polygon reaches a pixel: r cos(off) / apothem
            n = POLYGONS[kind]
            sector = 2 * np.pi / n
            phi = np.arctan2(ax, ay) % sector     # from a corner (straight up), clockwise
            v = np.hypot(ax, ay) * np.cos(phi - sector / 2) / math.cos(math.pi / n)
        elif kind == "cross":                     # a plus: two bars ARM thick, the nearer one decides
            arm = 0.3
            v = np.minimum(np.maximum(np.abs(ax), np.abs(ay) / arm), np.maximum(np.abs(ax) / arm, np.abs(ay)))
        else:
            if kind == "arrow":                   # pointing towards `angle` (0 = to the right)
                a = math.radians(angle)
                ax, ay = ax * math.cos(a) + ay * math.sin(a), -ax * math.sin(a) + ay * math.cos(a)
            v = _grow(kind, ax, ay)
        v = v / v.max()
    elif kind in ("x", "diamond", "box", "star", "heart"):
        ax, ay = x * 16 / 9, -y                   # square units, y up
        if kind == "x":                           # out from the two diagonals
            v = np.minimum(np.abs(x - y), np.abs(x + y))
        elif kind == "diamond":
            v = np.abs(ax) + np.abs(ay)
        elif kind == "box":
            v = np.maximum(np.abs(ax), np.abs(ay))
        else:
            v = _grow(kind, ax, ay)
        v = v / v.max()
    else:
        raise ValueError(kind)
    return np.clip(v, 0.0, 1.0)


def _inside(kind: str, x, y):
    if kind == "eye":                             # two circles' overlap: an almond, 2 wide, 2 (sqrt 2 - 1) tall
        return (x * x + (y - 1) ** 2 <= 2) & (x * x + (y + 1) ** 2 <= 2)
    if kind == "arrow":                           # a shaft (x -1 .. 0.2, |y| <= 0.35) and a head to x 1
        shaft = (x >= -1) & (x <= 0.2) & (np.abs(y) <= 0.35)
        head = (x >= 0.2) & (x <= 1) & (np.abs(y) <= 0.8 * (1 - x) / 0.8)
        return shaft | head
    if kind == "heart":                           # (x^2 + y^2 - 1)^3 - x^2 y^3 <= 0, a little above centre
        yy = y + 0.25
        return (x * x + yy * yy - 1) ** 3 - x * x * yy ** 3 <= 0
    r = np.hypot(x, y)                            # a five-pointed star, one point up
    t = (np.arctan2(x, y) % (2 * np.pi / 5)) / (2 * np.pi / 5)     # 0 .. 1 between two points
    edge = 1.0 - 0.55 * (1 - np.abs(2 * t - 1))
    return r <= edge


def _grow(kind: str, x, y):
    """How big the shape must be (its scale) to reach each pixel: found by halving, the shape being star-shaped from
    the centre."""
    lo, hi = np.zeros_like(x), np.full_like(x, 4.0)
    for _ in range(28):
        mid = (lo + hi) / 2
        inside = _inside(kind, x / np.maximum(mid, 1e-9), y / np.maximum(mid, 1e-9))
        hi = np.where(inside, mid, hi)
        lo = np.where(inside, lo, mid)
    return hi


def luma_map(kind: str, angle: float = 0.0, how: str = "linear", reverse: bool = False,
             size: tuple[int, int] = MAP_SIZE) -> np.ndarray:
    """The map's greys (0..1). A pixel at place v along the wipe should turn when the eased progress reaches v, i.e.
    at time t with ease(t) = v: its grey is that t (found on a fine table, the eases being monotone). Reverse runs the
    wipe from the other end."""
    v = _shape(kind, angle, *size)
    if reverse:
        v = 1.0 - v
    if how and how != "linear":
        ts = np.linspace(0.0, 1.0, 4097)
        es = np.array([ease(t, how) for t in ts])
        v = np.interp(v, es, ts)
    return v


def _cache_dir() -> str:
    d = os.environ.get("PR7VE_LUMAS") or os.path.join(tempfile.gettempdir(), "pr7ve-lumas")
    os.makedirs(d, exist_ok=True)
    return d


def map_file(kind: str, angle: float = 0.0, how: str = "linear", reverse: bool = False) -> str:
    """The map as a 16-bit PGM (luma reads those natively, 65536 greys: smooth edges), cached by what it holds."""
    key = f"{MAP_VERSION}|{kind}|{angle:g}|{how}|{bool(reverse)}|{MAP_SIZE}"
    path = os.path.join(_cache_dir(), hashlib.sha1(key.encode()).hexdigest()[:16] + ".pgm")
    if not os.path.exists(path):
        v = luma_map(kind, angle, how, reverse)
        data = np.round(v * 65535).astype(">u2")
        w, h = MAP_SIZE
        tmp = path + f".{os.getpid()}.part"
        with open(tmp, "wb") as f:
            f.write(f"P5\n{w} {h}\n65535\n".encode("ascii"))
            f.write(data.tobytes())
        os.replace(tmp, path)
    return path


# ------------------------------------------------------------------------------------------------- moves and fades
def offset(angle: float) -> tuple[float, float]:
    """Where the new shot comes from for push / slide, in frames (x right, y down): `angle` 0 = it comes in from the
    right and travels left, 90 = from the bottom, 180 = from the left, 270 = from the top."""
    a = math.radians(angle)
    dx, dy = math.cos(a), math.sin(a)
    m = max(abs(dx), abs(dy))                     # a diagonal comes in from a corner, not past it
    return dx / m, dy / m


def opacity_keys(frames: int, how: str, start: float, end: float, first: int = 0) -> list[tuple[int, float]]:
    """(frame, value) every frame from `first` over `frames`, eased from `start` to `end`."""
    n = max(1, frames - 1)
    return [(first + i, start + (end - start) * ease(i / n, how)) for i in range(frames)]


def gains(kind: str, t: float) -> tuple[float, float]:
    """(old clip, new clip) amplitude at `t` through an audio cross fade."""
    t = max(0.0, min(1.0, t))
    if kind == "0":
        return 1 - t, t
    if kind == "-3":
        return (1 - t) ** 2, t ** 2
    return math.cos(t * math.pi / 2), math.sin(t * math.pi / 2)


def db(g: float) -> float:
    return SILENT_DB if g <= 1e-5 else max(SILENT_DB, 20 * math.log10(g))
