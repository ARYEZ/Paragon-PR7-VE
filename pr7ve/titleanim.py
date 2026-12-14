"""Animated titles (Resolve's animated Text+ templates, the Fusion-lite start), no Qt, no MLT.

A title clip has an In animation over its first `anim_in_frames` and an Out animation over its last
`anim_out_frames` (TITLE keys `anim_in` / `anim_out`, "" = none). Each kind names a direction of travel, and the Out
animation carries on the same way the In one arrived: "rise" comes up from below and leaves upwards, "slide_left"
enters from the right and leaves to the left, "grow" starts small and leaves bigger, "shrink" the other way.

The whole title picture moves (it is frame-sized and see-through round the text): one MLT `affine` filter whose
rect is keyed on the clip's frames (`keys`), and the fades as `brightness` alpha keys on the same frames (`alpha`):
the affine filter's own opacity field does nothing to a see-through picture (0.245.0's first try jumped from
invisible to solid). In animations slow down as they arrive (MLT's ease out), Out ones speed up as they leave (ease
in), the way Resolve's templates move.
"""
from __future__ import annotations

KINDS = ("", "fade", "slide_left", "slide_right", "rise", "drop", "grow", "shrink")
NAMES = {"": "None", "fade": "Fade", "slide_left": "Slide left", "slide_right": "Slide right", "rise": "Rise",
         "drop": "Drop", "grow": "Grow", "shrink": "Shrink"}
DEFAULT_FRAMES = 15
TRAVEL = 0.12          # rise / drop move this share of the frame's height (with a fade); slides cross the whole width
SCALE = 0.6            # grow starts at this size (and shrink leaves at it); shrink starts at 1 / SCALE
IN_OP, OUT_OP = "b", "a"                                # MLT's sinusoidal ease out / ease in (keys.MLT_OP)


def kind_of(v: dict, side: str) -> str:
    k = str(v.get(f"anim_{side}") or "")
    return k if k in KINDS else ""


def frames_of(v: dict, side: str, length: int) -> int:
    """How long the animation runs, kept inside the clip: the In one first, then the Out one in what's left (the
    title rests for at least the frame between them)."""
    def wanted(sd):
        return max(1, int(v.get(f"anim_{sd}_frames") or DEFAULT_FRAMES)) if kind_of(v, sd) else 0
    n_in = min(wanted("in"), max(0, length - 1))
    if side == "in":
        return n_in
    return max(0, min(wanted("out"), length - 1 - n_in))


def active(v: dict) -> bool:
    return bool(kind_of(v, "in") or kind_of(v, "out"))


def offset(kind: str, side: str) -> tuple[float, float, float, float]:
    """Where the picture is away from rest, at the far end of an animation: (dx, dy as shares of the frame, scale,
    opacity). dy is down the screen. For "in" that is where it starts, for "out" where it ends."""
    table = {   # kind: (where an In animation starts, where an Out one ends)
        "fade": ((0.0, 0.0, 1.0, 0.0), (0.0, 0.0, 1.0, 0.0)),
        "slide_left": ((1.0, 0.0, 1.0, 1.0), (-1.0, 0.0, 1.0, 1.0)),       # enters from the right, leaves left
        "slide_right": ((-1.0, 0.0, 1.0, 1.0), (1.0, 0.0, 1.0, 1.0)),      # enters from the left, leaves right
        "rise": ((0.0, TRAVEL, 1.0, 0.0), (0.0, -TRAVEL, 1.0, 0.0)),       # comes up from below, leaves upwards
        "drop": ((0.0, -TRAVEL, 1.0, 0.0), (0.0, TRAVEL, 1.0, 0.0)),       # comes down from above, leaves downwards
        "grow": ((0.0, 0.0, SCALE, 0.0), (0.0, 0.0, 1.0 / SCALE, 0.0)),
        "shrink": ((0.0, 0.0, 1.0 / SCALE, 0.0), (0.0, 0.0, SCALE, 0.0)),
    }
    if kind not in table:
        return 0.0, 0.0, 1.0, 1.0
    return table[kind][0 if side == "in" else 1]


def rect(width: int, height: int, dx: float = 0.0, dy: float = 0.0, scale: float = 1.0,
         opacity: float = 1.0) -> str:
    """The frame scaled about its middle and moved, as MLT's "x y w h opacity"."""
    w, h = width * scale, height * scale
    x = (width - w) / 2 + dx * width
    y = (height - h) / 2 + dy * height
    return f"{x:g} {y:g} {w:g} {h:g} {opacity:g}"


def _steps(v: dict, length: int, head: int, value) -> list[tuple[int, str, object]]:
    """(frame, MLT ease op, value(offset)) keys: rest = value of no offset."""
    none = (0.0, 0.0, 1.0, 1.0)
    rest = value(none)
    out: list[tuple[int, str, object]] = []
    n_in, n_out = frames_of(v, "in", length), frames_of(v, "out", length)
    k_in, k_out = kind_of(v, "in"), kind_of(v, "out")
    if k_in and n_in:
        out.append((head, IN_OP, value(offset(k_in, "in"))))
        out.append((head + n_in, "", rest))
    else:
        out.append((head, "", rest))
    if k_out and n_out:
        start = head + length - 1 - n_out
        if start > out[-1][0]:
            out.append((start, OUT_OP, rest))
        else:
            out[-1] = (out[-1][0], OUT_OP, out[-1][2])
        out.append((head + length - 1, "", value(offset(k_out, "out"))))
    return out


def alpha(v: dict, length: int, head: int) -> str | None:
    """The fades as `brightness` alpha keys (multiplying the title's own), or None when nothing fades."""
    if not active(v) or length < 2:
        return None
    steps = _steps(v, length, head, lambda o: o[3])
    if all(x == 1.0 for _, _, x in steps):
        return None
    return ";".join(f"{f}{op}={x:g}" for f, op, x in steps)


def keys(v: dict, length: int, head: int, width: int, height: int) -> str | None:
    """The affine filter's keyed rect for a title of `length` frames whose own first frame is `head` in its playlist
    (a transition's handle before it), or None when nothing moves (a plain fade is `alpha` alone)."""
    if not active(v) or length < 2:
        return None
    steps = _steps(v, length, head, lambda o: rect(width, height, o[0], o[1], o[2]))
    rest = rect(width, height)
    if all(r == rest for _, _, r in steps):
        return None
    return ";".join(f"{f}{op}={r}" for f, op, r in steps)


def at(v: dict, length: int, frame: int) -> tuple[float, float, float, float]:
    """(dx, dy, scale, opacity) at a frame of the clip (0 = its first), the same line MLT draws: for tests and the
    inspector. Eases as MLT's sinusoidal in / out."""
    import math
    n_in, n_out = frames_of(v, "in", length), frames_of(v, "out", length)
    k_in, k_out = kind_of(v, "in"), kind_of(v, "out")
    start_out = length - 1 - n_out

    if k_in and n_in and frame < n_in:
        t = frame / n_in
        t = math.sin(t * math.pi / 2)                       # ease out
        a = offset(k_in, "in")
        return (a[0] * (1 - t), a[1] * (1 - t), a[2] + (1 - a[2]) * t, a[3] + (1 - a[3]) * t)
    if k_out and n_out and frame > start_out:
        t = (frame - start_out) / n_out
        t = 1 - math.cos(t * math.pi / 2)                   # ease in
        b = offset(k_out, "out")
        return (b[0] * t, b[1] * t, 1 + (b[2] - 1) * t, 1 + (b[3] - 1) * t)
    return 0.0, 0.0, 1.0, 1.0
