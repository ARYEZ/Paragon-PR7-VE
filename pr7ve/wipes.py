"""Resolve's reference wipe styles (COLOR page, the gallery's wipe), no Qt, no MLT.

The chosen still (the reference) and the live frame are put together in one of Resolve's ways:

- horizontal: the reference on the left of the wipe line, the live frame on the right (the first one, and the
  default);
- vertical: the reference above the line;
- mix: the two laid over each other, the position being how much of the live frame shows;
- box: the reference in a box in the middle, as big as the position;
- venetian: horizontal blinds, the reference in the top part of each slat;
- difference: what differs between the two, brightened DIFF_GAIN times on black (a perfect match is black).

Invert Wipe swaps which side is which. Pictures are H x W x C byte arrays of the same size."""
import numpy as np

STYLES = {"horizontal": "Horizontal", "vertical": "Vertical", "mix": "Mix", "box": "Box",
          "venetian": "Venetian Blind", "difference": "Difference"}
SLATS = 12              # Venetian Blind: slats down the frame
DIFF_GAIN = 4           # as the COLOR page's Highlight Difference
STEP = 0.05             # Move Wipe: how far one press moves the line


def normal(style) -> str:
    return style if style in STYLES else "horizontal"


def compose(ref: np.ndarray, live: np.ndarray, style: str = "horizontal", pos: float = 0.5,
            invert: bool = False) -> np.ndarray:
    """The viewer's picture: `ref` and `live` put together in `style` with the wipe at `pos` (0..1)."""
    if invert:
        ref, live = live, ref
    style, pos = normal(style), max(0.0, min(1.0, float(pos)))
    h, w = live.shape[:2]
    out = live.copy()
    if style == "horizontal":
        x = int(round(w * pos))
        out[:, :x] = ref[:, :x]
    elif style == "vertical":
        y = int(round(h * pos))
        out[:y] = ref[:y]
    elif style == "mix":
        mixed = ref[..., :3].astype(np.float32) * (1 - pos) + live[..., :3].astype(np.float32) * pos
        out[..., :3] = np.clip(np.round(mixed), 0, 255).astype(out.dtype)
    elif style == "box":
        bw, bh = int(round(w * pos)), int(round(h * pos))
        x0, y0 = (w - bw) // 2, (h - bh) // 2
        out[y0:y0 + bh, x0:x0 + bw] = ref[y0:y0 + bh, x0:x0 + bw]
    elif style == "venetian":
        slat = h / SLATS
        rows = (np.arange(h) % slat) < slat * pos
        out[rows] = ref[rows]
    else:                                   # difference
        d = np.abs(ref[..., :3].astype(np.int16) - live[..., :3].astype(np.int16)) * DIFF_GAIN
        out[..., :3] = np.clip(d, 0, 255).astype(out.dtype)
    return out


def line(style: str, pos: float) -> float | None:
    """Where the viewer draws its upright wipe line (None: the style has none)."""
    return max(0.0, min(1.0, pos)) if normal(style) == "horizontal" else None
