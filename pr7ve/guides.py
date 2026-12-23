"""Resolve's View > Safe Area and Grid: guides drawn over the viewer's picture, never into a render. No Qt.

Everything is in fractions of the picture (0..1 across, 0..1 down), so the viewer can draw them at any size and zoom.
"""
from __future__ import annotations

# guide -> what the View menu calls it
KINDS = {"action": "Action Safe", "title": "Title Safe", "center": "Center", "thirds": "Grid (Thirds)"}
# Resolve's defaults: action safe 93 %, title safe 90 % of the picture (EBU R 95 / SMPTE ST 2046-1's numbers)
SAFE = {"action": 0.93, "title": 0.90}
CENTER = 0.03          # the centre cross's arms, a fraction of the picture's height
# Resolve's View > Guides: the frame of another shape (width / height) centred in the picture, the rest dimmed
ASPECTS = {"a133": ("4:3", 4 / 3), "a166": ("1.66:1", 1.66), "a185": ("1.85:1", 1.85), "a235": ("2.35:1", 2.35),
           "a239": ("2.39:1", 2.39), "a11": ("1:1", 1.0), "a45": ("4:5", 4 / 5), "a916": ("9:16", 9 / 16)}
DIM = 0.5              # how dark the outside of an aspect guide is drawn


def normal(value) -> set[str]:
    """The guides switched on, from the setting's comma list (unknown names dropped)."""
    if isinstance(value, str):
        value = value.split(",")
    return {k for k in (value or ()) if k in KINDS or k in ASPECTS}


def text(shown) -> str:
    """The setting's comma list, in menu order."""
    return ",".join(k for k in (*KINDS, *ASPECTS) if k in shown)


def toggle(shown, kind: str) -> set[str]:
    """One guide on or off; aspect guides are one at a time (another shape replaces the one shown)."""
    if kind not in KINDS and kind not in ASPECTS:
        raise ValueError(kind)
    shown = set(shown)
    if kind in ASPECTS and kind not in shown:
        shown -= set(ASPECTS)
    return shown ^ {kind}


def aspect_box(kind: str, aspect: float = 16 / 9) -> tuple[float, float, float, float]:
    """(left, top, right, bottom) of an aspect guide in a picture `aspect` wide: as large as fits, centred."""
    want = ASPECTS[kind][1]
    if want >= aspect:                                   # wider: bars top and bottom
        h = aspect / want
        return 0.0, (1 - h) / 2, 1.0, (1 + h) / 2
    w = want / aspect                                    # narrower: bars left and right
    return (1 - w) / 2, 0.0, (1 + w) / 2, 1.0


def mattes(shown, aspect: float = 16 / 9) -> list[tuple[float, float, float, float]]:
    """The dimmed parts outside the aspect guide shown, as (left, top, right, bottom) boxes; [] when none."""
    kind = next((k for k in ASPECTS if k in shown), None)
    if kind is None:
        return []
    l, t, r, b = aspect_box(kind, aspect)
    out = [(0.0, 0.0, 1.0, t), (0.0, b, 1.0, 1.0), (0.0, t, l, b), (r, t, 1.0, b)]
    return [m for m in out if m[2] - m[0] > 1e-9 and m[3] - m[1] > 1e-9]


def safe_box(kind: str) -> tuple[float, float, float, float]:
    """(left, top, right, bottom) of a safe area: the middle SAFE share of the width and the height."""
    m = (1 - SAFE[kind]) / 2
    return m, m, 1 - m, 1 - m


def lines(shown, aspect: float = 16 / 9) -> list[tuple[float, float, float, float]]:
    """Every guide as straight lines (x1, y1, x2, y2) in picture fractions; `aspect` = width / height (the centre
    cross keeps equal arms on screen)."""
    out = []
    for kind in ("action", "title"):
        if kind in shown:
            l, t, r, b = safe_box(kind)
            out += [(l, t, r, t), (r, t, r, b), (r, b, l, b), (l, b, l, t)]
    if "thirds" in shown:
        for f in (1 / 3, 2 / 3):
            out += [(f, 0.0, f, 1.0), (0.0, f, 1.0, f)]
    for kind in ASPECTS:
        if kind in shown:
            l, t, r, b = aspect_box(kind, aspect)
            out += [(l, t, r, t), (r, t, r, b), (r, b, l, b), (l, b, l, t)]
    if "center" in shown:
        ax = CENTER / max(aspect, 1e-6)
        out += [(0.5 - ax, 0.5, 0.5 + ax, 0.5), (0.5, 0.5 - CENTER, 0.5, 0.5 + CENTER)]
    return out
