"""Keyframes (Resolve's): a clip's animated values, no Qt, no MLT.

A clip's keys live in `props["keys"]` = {param: ((frame, value, ease), ...)}, frames counted from the clip's first frame,
sorted. A key's ease shapes the move from it to the next key: "linear", "in" (starts slowly), "out" (arrives slowly),
"inout" (both): MLT's own sinusoidal easings, so `value_at` here is what MLT plays (build.py hands MLT the keys as
keyframe strings). Before the first key the value is the first key's, after the last the last's.

Volume keys are the clip's volume points (`props["points"]` = ((frame, dB), ...), the AUDIO page's): one set of keys
shown in both places, always straight lines in dB (no easing)."""
from __future__ import annotations

import math
import re

PARAMS = {"video": ("zoom", "x", "y", "rotation", "opacity"), "audio": ("volume", "pan")}
NAMES = {"zoom": "Zoom", "x": "Position X", "y": "Position Y", "rotation": "Rotation", "opacity": "Opacity",
         "volume": "Volume", "pan": "Pan"}
EASES = ("linear", "in", "out", "inout")                            # transitions and Dynamic Zoom offer these
KEY_EASES = EASES + ("hold",)                                     # a keyframe can also hold (Resolve's static key)
EASE_NAMES = {"linear": "Linear", "in": "Ease in", "out": "Ease out", "inout": "Ease in and out", "hold": "Hold"}
MLT_OP = {"linear": "", "in": "a", "out": "b", "inout": "c", "hold": "|"}   # MLT 7's sinusoids; | = discrete


def eased(t: float, ease: str) -> float:
    """0..1 -> 0..1 along the ease (MLT's mlt_keyframe_sinusoidal_*)."""
    t = min(1.0, max(0.0, t))
    if ease == "in":
        return 1 - math.cos(t * math.pi / 2)
    if ease == "out":
        return math.sin(t * math.pi / 2)
    if ease == "inout":
        return -(math.cos(math.pi * t) - 1) / 2
    if ease == "hold":                         # the key's value until the next key, then a jump
        return 0.0 if t < 1 else 1.0
    return t


def of(clip, param: str) -> tuple:
    """The param's keys as ((frame, value, ease), ...)."""
    if param == "volume":
        return tuple((int(f), float(v), "linear") for f, v in clip.props.get("points") or ())
    return tuple(clip.props.get("keys", {}).get(param, ()))


EFFECT_KEY = re.compile(r"fx(\d+)\.(\w+)")


def effect_key(param) -> tuple[int, str] | None:
    """An effect setting's key name "fx<index in the clip's effects>.<setting>" -> (index, setting), else None."""
    m = EFFECT_KEY.fullmatch(str(param))
    return (int(m.group(1)), m.group(2)) if m else None


def effect_name(index: int, setting: str) -> str:
    return f"fx{index}.{setting}"


def effect_keys(clip) -> list[str]:
    """The clip's keyed effect settings, in effect order."""
    return sorted((k for k in clip.props.get("keys") or {} if effect_key(k)), key=lambda k: effect_key(k))


def _effect_value(clip, param: str) -> float:
    from . import fx                                 # fx imports project, which imports this module
    i, setting = effect_key(param)
    effects = fx.of(clip)
    return float(effects[i][setting]) if i < len(effects) and setting in effects[i] else 0.0


def _set_effect_value(clip, param: str, value: float) -> None:
    i, setting = effect_key(param)
    effects = [dict(e) for e in clip.props.get("fx") or ()]
    if i < len(effects):
        effects[i][setting] = float(value)
        clip.props["fx"] = effects


def all_params(clip, kind: str) -> tuple:
    """Every value of the clip that can hold keys: the transform's / sound's and its keyed effect settings."""
    return tuple(PARAMS[kind]) + (tuple(effect_keys(clip)) if kind == "video" else ())


def animated(clip, param: str) -> bool:
    return bool(of(clip, param))


def any_keys(clip) -> bool:
    return bool(clip.props.get("keys")) or bool(clip.props.get("points"))


def params_with_keys(clip, kind: str) -> list[str]:
    return [p for p in PARAMS[kind] if animated(clip, p)]


def value_at(clip, param: str, frame: float) -> float:
    ks = of(clip, param)
    if not ks:
        return _effect_value(clip, param) if effect_key(param) else float(clip.get(param))
    return _interp(ks, frame)


def _interp(ks, frame: float) -> float:
    if frame <= ks[0][0]:
        return float(ks[0][1])
    for (f0, v0, e), (f1, v1, _e) in zip(ks, ks[1:]):
        if frame <= f1:
            return v0 + (v1 - v0) * eased((frame - f0) / max(1, f1 - f0), e)
    return float(ks[-1][1])


def key_at(clip, param: str, frame: int):
    return next((k for k in of(clip, param) if k[0] == frame), None)


def state(clip, param: str, frame: int) -> str:
    """The inspector's diamond: "on" (a key here), "animated" (keys elsewhere), "off"."""
    if not animated(clip, param):
        return "off"
    return "on" if key_at(clip, param, frame) else "animated"


def neighbour(clip, params, frame: int, step: int) -> int | None:
    """The nearest key frame before (step -1) or after (step 1) `frame` among `params`."""
    frames = sorted({k[0] for p in params for k in of(clip, p)})
    if step < 0:
        before = [f for f in frames if f < frame]
        return before[-1] if before else None
    after = [f for f in frames if f > frame]
    return after[0] if after else None


def frames(clip, params) -> list[int]:
    return sorted({k[0] for p in params for k in of(clip, p)})


def _store(clip, param: str, ks) -> None:
    ks = tuple(sorted(ks, key=lambda k: k[0]))
    if param == "volume":
        if ks:
            clip.props["points"] = tuple((f, v) for f, v, _e in ks)
        else:
            clip.props.pop("points", None)
        return
    keys = dict(clip.props.get("keys", {}))
    if ks:
        keys[param] = ks
    else:
        keys.pop(param, None)
    if keys:
        clip.props["keys"] = keys
    else:
        clip.props.pop("keys", None)


def put(clip, param: str, frame: int, value: float | None = None, ease: str | None = None) -> None:
    """A key at `frame` (the clip's own frame), with `value` (else the value playing there). A key already there
    keeps its ease unless one is given."""
    frame = max(0, min(clip.frames - 1, int(frame)))
    ks = of(clip, param)
    if value is None:
        value = value_at(clip, param, frame)
    old = key_at(clip, param, frame)
    e = ease or (old[2] if old else "linear")
    _store(clip, param, [k for k in ks if k[0] != frame] + [(frame, float(value), e)])


def remove(clip, param: str, frame: int) -> None:
    """Take a key away; the last one going leaves its value as the clip's (Resolve's)."""
    ks = of(clip, param)
    k = key_at(clip, param, frame)
    if k is None:
        return
    rest = [x for x in ks if x[0] != frame]
    if not rest and effect_key(param):
        _set_effect_value(clip, param, k[1])
    elif not rest and param != "volume":
        clip.props[param] = k[1]
    elif not rest:
        clip.props["volume"] = k[1]
    _store(clip, param, rest)


def set_ease(clip, param: str, frame: int, ease: str) -> None:
    if ease not in KEY_EASES:
        raise ValueError(ease)
    _store(clip, param, [(f, v, ease if f == frame else e) for f, v, e in of(clip, param)])


def move(clip, param: str, frame: int, to: int) -> int:
    """Move a key to another frame of the clip (a key already there is replaced). Returns where it went."""
    to = max(0, min(clip.frames - 1, int(to)))
    k = key_at(clip, param, frame)
    if k is None or to == frame:
        return frame
    _store(clip, param, [x for x in of(clip, param) if x[0] not in (frame, to)] + [(to, k[1], k[2])])
    return to


def fit(clip, shift: int = 0) -> None:
    """After a trim or split: the clip now shows what was its frames [shift, shift + frames). Keys keep their place in
    the picture; keys left outside are replaced by one at the new edge holding the value that played there, so what
    stays on the timeline moves exactly as it did."""
    keys = clip.props.get("keys")
    if not keys:
        return
    n = clip.frames
    new = {}
    for param, ks in keys.items():
        # an eased stretch cut through keeps its exact course: a key a frame along the cut part of it
        cut = []
        for (f0, v0, e), (f1, _v1, _e) in zip(ks, ks[1:]):
            if e != "linear":
                for edge in (shift, shift + n - 1):
                    if f0 < edge < f1:
                        cut += [(g, _interp(ks, g), "linear") for g in range(max(f0, shift), min(f1, shift + n))]
        old = dict((f, (f, v, e)) for f, v, e in ks)
        for g, v, e in cut:
            old.setdefault(g, (g, v, e))
        full = sorted(old.values())
        inside = [(f - shift, v, e if f not in {g for g, _v, _e in cut} else "linear") for f, v, e in full
                  if 0 <= f - shift < n]
        if any(f - shift < 0 for f, _v, _e in ks) and not any(f == 0 for f, _v, _e in inside):
            seg = [e for f, _v, e in ks if f - shift < 0][-1]
            inside.insert(0, (0, _interp(ks, shift), seg))
        if any(f - shift >= n for f, _v, _e in ks) and not any(f == n - 1 for f, _v, _e in inside):
            inside.append((n - 1, _interp(ks, shift + n - 1), "linear"))
        new[param] = tuple(sorted(inside))
    clip.props["keys"] = {p: ks for p, ks in new.items() if ks}


def join(first, second) -> None:
    """GLUE: `second`'s keys follow `first`'s (shifted by its length)."""
    a, b = first.props.get("keys", {}), second.props.get("keys", {})
    if not a and not b:
        return
    out = {}
    for p in set(a) | set(b):
        out[p] = tuple(a.get(p, ())) + tuple((f + first.frames, v, e) for f, v, e in b.get(p, ()))
    first.props["keys"] = out


def mlt(ks, head: int = 0, scale=lambda v: v) -> str:
    """Keys as an MLT keyframe string (frames from the clip's playlist start, `head` = a dissolve's handle)."""
    return ";".join(f"{f + head}{MLT_OP[e]}={scale(v):g}" for f, v, e in ks)


def zoom_xy(clip, frame: int) -> tuple[float, float]:
    """(Zoom X, Zoom Y) at a frame in the clip: both `zoom` while linked (Resolve's chain), else `zoom_y` for Y."""
    zx = value_at(clip, "zoom", frame)
    return zx, (value_at(clip, "zoom_y", frame) if clip.get("zoom_unlinked") else zx)


def zoom_key(clip, key: str) -> str:
    """The prop a Zoom Y control really changes: `zoom` while the two are linked."""
    return "zoom" if key == "zoom_y" and not clip.get("zoom_unlinked") else key


# ================================================================ the curve editor (Resolve's Keyframe Curve Editor)
# Each value a curve row can drag: its limits (the inspector's) and how far 1 px moves it (1/200 of that range).
CURVE_LIMITS = {"zoom": (0.1, 4.0), "rotation": (-180.0, 180.0), "opacity": (0.0, 100.0), "volume": (-40.0, 12.0),
                "pan": (-1.0, 1.0)}
CURVE_STEPS = 200


def dragged_value(param: str, start: float, dy: float, fine: bool = False) -> float:
    """A key's value after dragging it `dy` px down the curve row (up = more; Shift = ten times finer), held within
    the value's limits and rounded to what the inspector shows."""
    lo, hi = CURVE_LIMITS[param]
    step = (hi - lo) / CURVE_STEPS / (10 if fine else 1)
    v = max(lo, min(hi, start - dy * step))
    return round(v, 4)


def set_key_value(clip, param: str, frame: int, value: float) -> None:
    """The key at the clip's `frame` takes `value` (its ease kept). ValueError when there's no key there."""
    if key_at(clip, param, frame) is None:
        raise ValueError(f"No key at frame {frame}")
    lo, hi = CURVE_LIMITS.get(param, (-math.inf, math.inf))
    put(clip, param, frame, max(lo, min(hi, float(value))))
