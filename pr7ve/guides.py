"""Resolve's View > Safe Area and Grid: guides drawn over the viewer's picture, never into a render. No Qt.

Everything is in fractions of the picture (0..1 across, 0..1 down), so the viewer can draw them at any size and zoom.
"""
from __future__ import annotations

# guide -> what the View menu calls it
KINDS = {"action": "Action Safe", "title": "Title Safe", "center": "Center", "thirds": "Grid (Thirds)"}
# Resolve's defaults: action safe 93 %, title safe 90 % of the picture (EBU R 95 / SMPTE ST 2046-1's numbers)
SAFE = {"action": 0.93, "title": 0.90}
CENTER = 0.03          # the centre cross's arms, a fraction of the picture's height


def normal(value) -> set[str]:
    """The guides switched on, from the setting's comma list (unknown names dropped)."""
    if isinstance(value, str):
        value = value.split(",")
    return {k for k in (value or ()) if k in KINDS}


def text(shown) -> str:
    """The setting's comma list, in menu order."""
    return ",".join(k for k in KINDS if k in shown)


def toggle(shown, kind: str) -> set[str]:
    if kind not in KINDS:
        raise ValueError(kind)
    return set(shown) ^ {kind}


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
    if "center" in shown:
        ax = CENTER / max(aspect, 1e-6)
        out += [(0.5 - ax, 0.5, 0.5 + ax, 0.5), (0.5, 0.5 - CENTER, 0.5, 0.5 + CENTER)]
    return out
