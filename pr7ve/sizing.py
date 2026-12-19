"""Resolve's Output Sizing (the COLOR page's Sizing palette, no Qt, no MLT).

One zoom, position, rotation and flip for the whole timeline's picture, after every clip and the timeline grade and
before Output Blanking (so bars stay on the frame's edges), as Resolve's Output Sizing. Stored per timeline as
`project.output_sizing` (only the values that differ from the defaults); `clip(p)` gives build.py a stand-in Clip
whose props are those values, so the clip transform's own `rect` places it."""
from __future__ import annotations

from .project import Clip, EditError, Project

DEFAULTS = {"zoom": 1.0, "x": 0.0, "y": 0.0, "rotation": 0.0, "flip_h": False, "flip_v": False}
RANGES = {"zoom": (0.1, 10.0), "x": (-10000.0, 10000.0), "y": (-10000.0, 10000.0), "rotation": (-360.0, 360.0)}
ID = "output-sizing"


def normal(d) -> dict:
    """Only known keys, clamped, without default values."""
    out = {}
    for k, v in dict(d or {}).items():
        if k not in DEFAULTS:
            continue
        if k in RANGES:
            lo, hi = RANGES[k]
            v = max(lo, min(hi, float(v)))
        else:
            v = bool(v)
        if v != DEFAULTS[k]:
            out[k] = v
    return out


def values(p: Project) -> dict:
    return {**DEFAULTS, **normal(getattr(p, "output_sizing", {}))}


def active(p: Project) -> bool:
    return bool(normal(getattr(p, "output_sizing", {})))


def change(p: Project, **new) -> dict:
    """Set some values (unknown names refused); returns the stored dict."""
    bad = [k for k in new if k not in DEFAULTS]
    if bad:
        raise EditError(f"there's no output sizing setting called {bad[0]}")
    p.output_sizing = normal({**values(p), **new})
    return p.output_sizing


def reset(p: Project) -> None:
    p.output_sizing = {}


def clip(p: Project) -> Clip:
    """A stand-in clip with the sizing as its transform (zoom / x / y / rotation)."""
    v = values(p)
    return Clip(ID, "", 0, 0, 0, props={k: v[k] for k in ("zoom", "x", "y", "rotation")})
