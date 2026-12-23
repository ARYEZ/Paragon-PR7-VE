"""Resolve's Output Sizing and Input Sizing (the COLOR page's Sizing palette, no Qt, no MLT).

Input Sizing is the same set of values per clip (`props["input_sizing"]`, project pixels, Y up), applied to the clip's
own picture before its effects and the EDIT page's transform: `input_filters` gives fx.py the flips and Resolve FX
Transform's geq (see-through outside, so the track below shows as with a moved clip).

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


INPUT = "input_sizing"


def input_values(clip) -> dict:
    return {**DEFAULTS, **normal((getattr(clip, "props", {}) or {}).get(INPUT))}


def input_active(clip) -> bool:
    return bool(normal((getattr(clip, "props", {}) or {}).get(INPUT)))


def set_input(p: Project, ids, **new) -> int:
    """Input Sizing for the chosen video clips (titles and captions too: any picture); returns how many changed.
    Unknown names refused; values clamped as Output Sizing's."""
    bad = [k for k in new if k not in DEFAULTS]
    if bad:
        raise EditError(f"there's no input sizing setting called {bad[0]}")
    done = 0
    for cid in ids:
        t, c = p.find(cid)
        if t.kind != "video":
            continue
        p._writable(t)
        v = normal({**input_values(c), **new})
        if v:
            c.props[INPUT] = v
        else:
            c.props.pop(INPUT, None)
        done += 1
    if not done:
        raise EditError("Input Sizing works on video clips: choose one on the timeline.")
    return done


def reset_input(p: Project, ids) -> int:
    done = 0
    for cid in ids:
        t, c = p.find(cid)
        if INPUT in c.props:
            p._writable(t)
            c.props.pop(INPUT)
            done += 1
    return done


def input_filters(clip, width: int, height: int) -> list[tuple[str, dict]]:
    """(MLT service, properties) for the clip's Input Sizing at a project of width x height: hflip / vflip, then one
    geq (fx.transform_fx with see-through edges: zoom %, position as % of the frame, Y up, rotation anticlockwise)."""
    from . import fx
    if not input_active(clip):
        return []
    v = input_values(clip)
    out = []
    if v["flip_h"]:
        out.append(("avfilter.hflip", {}))
    if v["flip_v"]:
        out.append(("avfilter.vflip", {}))
    e = {"zoom": v["zoom"] * 100, "x": v["x"] / max(1, width) * 100, "y": v["y"] / max(1, height) * 100,
         "angle": v["rotation"], "edges": 0}
    out.extend(fx.transform_fx(e))
    return out
