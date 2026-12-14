"""Resolve's False Color as a viewer aid (no Qt): the picture's brightness (Rec. 709 luma) painted in bands, so crushed
blacks, middle grey, a stop over (skin), bright highlights and clipping stand out, and everything else shows as grey.
Resolve's bands are blue / green / purple; here they're the family's colours (pink, peach, orange, red, onyx)."""
from __future__ import annotations

import numpy as np

# (from, to) luma shares 0..1, the name, and the colour (None = the luma as grey, a little dimmed so the bands stand out)
BANDS = (
    (0.0, 0.025, "Crushed", (110, 11, 74)),           # deep pink, below 2.5 %
    (0.025, 0.10, "Shadows", (42, 36, 40)),          # onyx
    (0.10, 0.41, "", None),
    (0.41, 0.48, "Middle grey", (240, 56, 140)),     # pink: 18 % grey lands here
    (0.48, 0.60, "", None),
    (0.60, 0.70, "One stop over", (255, 180, 140)),  # peach: light skin
    (0.70, 0.92, "", None),
    (0.92, 0.975, "Highlights", (255, 122, 26)),     # orange
    (0.975, 1.01, "Clipping", (244, 53, 58)),        # the family red
)
GREY_DIM = 0.75


def luma(rgb: np.ndarray) -> np.ndarray:
    """Rec. 709 luma 0..1 of (h, w, 3) bytes."""
    f = rgb[..., :3].astype(np.float32) / 255
    return f[..., 0] * 0.2126 + f[..., 1] * 0.7152 + f[..., 2] * 0.0722


def band_of(y: float) -> str:
    for lo, hi, name, _c in BANDS:
        if lo <= y < hi:
            return name
    return ""


def apply(rgba: np.ndarray) -> np.ndarray:
    """(h, w, 3 or 4) bytes -> the same shape in false colour (alpha kept)."""
    y = luma(rgba)
    grey = np.clip(y * 255 * GREY_DIM, 0, 255).astype(np.uint8)
    out = rgba.copy()
    out[..., 0] = out[..., 1] = out[..., 2] = grey
    for lo, hi, _name, colour in BANDS:
        if colour is not None:
            out[(y >= lo) & (y < hi), :3] = colour
    return out
