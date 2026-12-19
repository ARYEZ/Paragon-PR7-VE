"""Resolve's Color Match (COLOR page), no Qt, no MLT: a shot with a ColorChecker chart in it is corrected so the
chart's 24 patches come out as their published colours.

You click the middle of the chart's first patch (dark skin, top left as the chart is read) and of its last (black,
bottom right); the other 22 centres follow on the 6 x 4 grid between them, so a chart the right way up, upside
down or mirrored all work, as long as it isn't turned at an angle. Each patch is averaged over the middle of its
cell. The correction is the best straight-line fit from the 24 measured colours to the reference ones: a 3 x 3
colour mix (the node's RGB Mixer) plus a black offset per channel (its Lift, with Gain = 1 + Lift so the mix keeps
the scale). Gamma and Saturation are set back to neutral, as they come after the mix; the node's Offset, Temperature,
Tint and Contrast are worked through first, as Auto Color does.

The reference is X-Rite's ColorChecker Classic in sRGB (8-bit, D65, the values X-Rite publishes since 2014)."""
import numpy as np

from . import grade

COLS, ROWS = 6, 4
REFERENCE = np.array([
    (115, 82, 68), (194, 150, 130), (98, 122, 157), (87, 108, 67), (133, 128, 177), (103, 189, 170),
    (214, 126, 44), (80, 91, 166), (193, 90, 99), (94, 60, 108), (157, 188, 64), (224, 163, 46),
    (56, 61, 150), (70, 148, 73), (175, 54, 60), (231, 199, 31), (187, 86, 149), (8, 133, 161),
    (243, 243, 242), (200, 200, 200), (160, 160, 160), (122, 122, 121), (85, 85, 85), (52, 52, 52),
], np.float32) / 255.0
NAMES = ("dark skin", "light skin", "blue sky", "foliage", "blue flower", "bluish green", "orange", "purplish blue",
         "moderate red", "purple", "yellow green", "orange yellow", "blue", "green", "red", "yellow", "magenta",
         "cyan", "white", "neutral 8", "neutral 6.5", "neutral 5", "neutral 3.5", "black")
CELL = 0.25             # each patch is averaged over a square this share of the patch spacing either side of its middle
MAX_ERROR = 0.12        # mean distance (0..1 RGB) left after the fit above which the pick wasn't on a chart
MIX = (-2.0, 2.0)       # the RGB Mixer's range


def centres(first, last) -> list[tuple[float, float]]:
    """The 24 patch middles (frame fractions) from the first and last patch's, row by row as the chart reads."""
    (x0, y0), (x1, y1) = first, last
    return [(x0 + (x1 - x0) * c / (COLS - 1), y0 + (y1 - y0) * r / (ROWS - 1))
            for r in range(ROWS) for c in range(COLS)]


def sample(rgb, first, last) -> np.ndarray:
    """The 24 patches' average colours (0..1) from a picture (H x W x 3 bytes or floats)."""
    img = np.asarray(rgb)
    img = img.astype(np.float32) / 255.0 if img.dtype == np.uint8 else img.astype(np.float32)
    h, w = img.shape[:2]
    pts = centres(first, last)
    step = min(abs(last[0] - first[0]) * w / (COLS - 1), abs(last[1] - first[1]) * h / (ROWS - 1))
    if step < 4:
        raise ValueError("The two patches are too close together: click the middle of the chart's first and "
                         "last patches.")
    half = max(1, int(step * CELL))
    out = []
    for fx, fy in pts:
        x, y = int(round(fx * w)), int(round(fy * h))
        if not (0 <= x < w and 0 <= y < h):
            raise ValueError("Part of the chart is outside the picture.")
        cell = img[max(0, y - half):y + half + 1, max(0, x - half):x + half + 1, :3]
        out.append(cell.reshape(-1, 3).mean(axis=0))
    return np.array(out, np.float32)


def fit(measured: np.ndarray, reference: np.ndarray = REFERENCE) -> tuple[np.ndarray, np.ndarray, float]:
    """The straight-line fit reference ~ A @ measured + b: (A 3 x 3, b, the mean distance left)."""
    x = np.hstack([measured.astype(np.float64), np.ones((len(measured), 1))])
    sol, *_ = np.linalg.lstsq(x, reference.astype(np.float64), rcond=None)
    a, b = sol[:3].T, sol[3]
    err = float(np.linalg.norm(x @ sol - reference, axis=1).mean())
    return a, b, err


def match(g: dict, rgb, first, last) -> dict:
    """The node changes (lift, gain, gamma, saturation, the RGB Mixer) that bring the chart to its reference.
    ValueError when the picks don't find a chart or the correction is out of the controls' reach."""
    g = grade.normal(g)
    measured = sample(rgb, first, last)
    measured = grade.before_wheels(g, measured)
    grey = measured[18:24].mean(axis=1)
    if grey.max() - grey.min() < 0.1:
        raise ValueError("The chart's grey patches are too alike: check the clicks are on the first and last "
                         "patches, and the chart is lit.")
    a, b, err = fit(measured)
    if err > MAX_ERROR:
        raise ValueError("That doesn't look like a ColorChecker chart: click the middle of its dark skin patch, "
                         "then its black patch.")
    if a.min() < MIX[0] or a.max() > MIX[1]:
        raise ValueError("The chart is too far off for the RGB Mixer to correct.")
    lo, hi = grade.WHEELS["lift"][2]
    lift = tuple(round(float(np.clip(v, lo, hi)), 4) for v in b)
    out = {"lift": lift, "gain": tuple(round(1.0 + v, 4) for v in lift), "gamma": (1.0, 1.0, 1.0),
           "saturation": 1.0, "mix_mono": 0.0, "mix_preserve": 0.0}
    for r, row in enumerate(grade.MIX_KEYS):
        for c, key in enumerate(row):
            out[key] = round(float(a[r, c]), 4)
    return out


def error(g: dict, rgb, first, last) -> float:
    """How far (mean distance, 0..1) the chart is from its reference through grade `g` (for tests and the status)."""
    got = grade.run(g, sample(rgb, first, last))
    return float(np.linalg.norm(got - REFERENCE, axis=1).mean())
