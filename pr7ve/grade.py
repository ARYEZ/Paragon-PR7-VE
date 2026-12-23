"""A clip's colour grade (the COLOR page) as one 3D LUT (no Qt, no MLT).

Every correction is a function of the pixel's own red, green and blue, so the whole grade can be sampled on a 33 x 33 x 33
grid and written as a .cube file; FFmpeg's `lut3d` filter (through MLT's avfilter module) applies it to the clip.
Viewer, scopes and renders therefore use exactly the same numbers, and the window can preview a drag by applying the
same table to the frame on screen (`apply`) without rebuilding the timeline.

The order (Resolve's primaries, then curves, then the LUT you chose, as a look in a last node), values 0..1:
  offset (all levels move) -> temperature / tint (white balance) -> contrast about the pivot ->
  lift / gain (v * gain + lift * (1 - v): lift moves the blacks, gain the whites) -> gamma (v ** (1 / gamma):
  the mids) -> saturation (about Rec. 709 luma) -> the Y curve on every channel, then the R / G / B curves ->
  the .cube file -> clamped to 0..1.
Neutral: lift / offset 0, gamma / gain 1, contrast / saturation 1, pivot 0.435 (Resolve's), temperature / tint 0,
curves empty, no LUT. Temperature runs -4000..4000 and tint -100..100 as on Resolve's sliders.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile

import numpy as np

SIZE = 33
from .project import GRADE as DEFAULT  # noqa: E402
CURVES = ("curve_y", "curve_r", "curve_g", "curve_b")
# Resolve's flat curves (the Curves palette's other modes): x = the pixel's hue / luma / saturation, y = 0.5 changes
# nothing. Hue runs R 0, YL 1/6, G 2/6, CY 3/6, B 4/6, MG 5/6 (HSV's order) and wraps round.
FLAT = ("curve_hue_hue", "curve_hue_sat", "curve_hue_lum", "curve_lum_sat", "curve_sat_sat", "curve_sat_lum")
PERIODIC = ("curve_hue_hue", "curve_hue_sat", "curve_hue_lum")
HUE_TURN = 0.5                 # Hue vs Hue at the top / bottom turns the hue this much (180 degrees) either way
LUM_STOPS = 1.0                # Hue vs Lum at the top / bottom: luma x 2 / x 0.5 (in fully saturated colours)
LUMA = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
TEMP_RANGE = 4000.0
TEMP_STRENGTH = 0.25           # the red and blue gains at full temperature: 1 +- this
TINT_STRENGTH = 0.25


def normal(values: dict) -> dict:
    """The grade's keys with their defaults filled in, triples and points as tuples (a project read from JSON has
    lists), numbers as floats: what `neutral`, the cache key and the tests compare."""
    g = {}
    for k, d in DEFAULT.items():
        v = values.get(k, d)
        if k in CURVES or k in FLAT:
            v = tuple(sorted((float(x), float(y)) for x, y in (v or ())))
        elif k == "warper":
            v = warp_points(v)
        elif isinstance(d, tuple):
            v = tuple(float(x) for x in v)
        elif isinstance(d, float):
            v = float(v)
        else:
            v = str(v or "")
        g[k] = v
    return g


def of(clip) -> dict:
    """A clip's grade (`project.Clip`), normalised."""
    return normal({k: clip.get(k) for k in DEFAULT})


def is_straight(points) -> bool:
    return all(abs(x - y) < 1e-6 for x, y in points)


def is_flat(points) -> bool:
    return all(abs(y - 0.5) < 1e-6 for _x, y in points)


def neutral(g: dict) -> bool:
    g = normal(g)
    for k, d in DEFAULT.items():
        if k in CURVES:
            if not is_straight(g[k]):
                return False
        elif k in FLAT:
            if not is_flat(g[k]):
                return False
        elif g[k] != d:
            return False
    return True


# ---------------------------------------------------------------------------------------------------------- curves
def curve_table(points, n: int = 1024) -> np.ndarray:
    """A curve through `points` ((x, y) in 0..1; the ends (0, 0) and (1, 1) unless points are given there) as n samples,
    monotone between points (Fritsch-Carlson), so a curve never overshoots and bands, as Resolve's custom curves don't."""
    pts = dict((round(x, 6), y) for x, y in points)
    pts.setdefault(0.0, 0.0)
    pts.setdefault(1.0, 1.0)
    xs = np.array(sorted(pts), dtype=np.float64)
    ys = np.array([pts[x] for x in sorted(pts)], dtype=np.float64)
    t = np.linspace(0.0, 1.0, n)
    if len(xs) == 2:
        return np.clip(np.interp(t, xs, ys), 0, 1).astype(np.float32)
    h = np.diff(xs)
    d = np.diff(ys) / h
    m = np.empty_like(ys)
    m[0], m[-1] = d[0], d[-1]
    for i in range(1, len(xs) - 1):
        if d[i - 1] * d[i] <= 0:
            m[i] = 0.0
        else:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    i = np.clip(np.searchsorted(xs, t, side="right") - 1, 0, len(xs) - 2)
    s = (t - xs[i]) / h[i]
    h00, h10 = 2 * s ** 3 - 3 * s ** 2 + 1, s ** 3 - 2 * s ** 2 + s
    h01, h11 = -2 * s ** 3 + 3 * s ** 2, s ** 3 - s ** 2
    y = h00 * ys[i] + h10 * h[i] * m[i] + h01 * ys[i + 1] + h11 * h[i] * m[i + 1]
    return np.clip(y, 0, 1).astype(np.float32)


def flat_table(points, periodic: bool = False, n: int = 1024) -> np.ndarray:
    """A flat curve (y 0.5 = no change) through `points` as n samples over x 0..1, monotone between points like the
    custom curves. A hue curve wraps round (red is at both ends); the others keep 0.5 at the ends unless points are
    given there."""
    if not points:
        return np.full(n, 0.5, np.float32)
    pts = dict((round(float(x), 6), float(y)) for x, y in points)
    t = np.linspace(0.0, 1.0, n)
    if periodic:
        base = sorted((x % 1.0, y) for x, y in pts.items())
        ext = [(x - 1.0, y) for x, y in base] + base + [(x + 1.0, y) for x, y in base]
    else:
        pts.setdefault(0.0, 0.5)
        pts.setdefault(1.0, 0.5)
        ext = sorted(pts.items())
    xs = np.array([x for x, _y in ext], np.float64)
    ys = np.array([y for _x, y in ext], np.float64)
    if len(xs) == 2:
        return np.clip(np.interp(t, xs, ys), 0, 1).astype(np.float32)
    h = np.diff(xs)
    d = np.diff(ys) / h
    m = np.empty_like(ys)
    m[0], m[-1] = d[0], d[-1]
    for i in range(1, len(xs) - 1):
        if d[i - 1] * d[i] <= 0:
            m[i] = 0.0
        else:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    i = np.clip(np.searchsorted(xs, t, side="right") - 1, 0, len(xs) - 2)
    s = (t - xs[i]) / h[i]
    h00, h10 = 2 * s ** 3 - 3 * s ** 2 + 1, s ** 3 - 2 * s ** 2 + s
    h01, h11 = -2 * s ** 3 + 3 * s ** 2, s ** 3 - s ** 2
    y = h00 * ys[i] + h10 * h[i] * m[i] + h01 * ys[i + 1] + h11 * h[i] * m[i + 1]
    return np.clip(y, 0, 1).astype(np.float32)


def hsv_parts(v: np.ndarray):
    """HSV hue (0..1, R 0, YL 1/6 ...) and saturation of RGB values (..., 3)."""
    r, gg, b = v[..., 0], v[..., 1], v[..., 2]
    mx, mn = v.max(axis=-1), v.min(axis=-1)
    c = mx - mn
    safe = np.where(c > 1e-9, c, 1.0)
    h = np.where(mx == r, ((gg - b) / safe) % 6.0, np.where(mx == gg, (b - r) / safe + 2.0, (r - gg) / safe + 4.0))
    h = np.where(c > 1e-9, h / 6.0, 0.0)
    s = np.where(mx > 1e-9, c / np.where(mx > 1e-9, mx, 1.0), 0.0)
    return h.astype(np.float32), s.astype(np.float32)


def hsv_rgb(h: np.ndarray, s: np.ndarray, v: np.ndarray) -> np.ndarray:
    """HSV (each 0..1, arrays of one shape) back to RGB (..., 3)."""
    h6 = (h % 1.0) * 6.0
    i = np.floor(h6).astype(int) % 6
    f = h6 - np.floor(h6)
    p, q, t = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f))
    r = np.choose(i, [v, q, p, p, t, v])
    g = np.choose(i, [t, v, v, q, p, p])
    b = np.choose(i, [p, p, t, v, v, q])
    return np.stack([r, g, b], axis=-1).astype(np.float32)


def rotate_hue(v: np.ndarray, turns: np.ndarray) -> np.ndarray:
    """RGB (0..1) with its HSV hue moved by `turns` (per pixel; + = R towards YL), then scaled back to its Rec. 709
    luma (scaling keeps hue and saturation), so a turned colour lands exactly on the hue asked for."""
    hue, sat = hsv_parts(v)
    out = hsv_rgb(hue + turns, sat, v.max(axis=-1))
    y0 = (v * LUMA).sum(axis=-1, keepdims=True)
    y1 = (out * LUMA).sum(axis=-1, keepdims=True)
    return out * np.where(y1 > 1e-6, y0 / np.where(y1 > 1e-6, y1, 1.0), 1.0)


def flat_curves(g: dict, v: np.ndarray) -> np.ndarray:
    """Hue vs Hue / Sat / Lum, Lum vs Sat, Sat vs Sat and Sat vs Lum on RGB values (..., 3). Greys have no hue, so the hue curves
    leave them be (Hue vs Lum is weighted by saturation; turning or scaling a grey's colour changes nothing)."""
    if all(is_flat(g[k]) for k in FLAT):
        return v
    v = np.clip(v, 0, 1)
    hue, sat = hsv_parts(v)
    if not is_flat(g["curve_hue_hue"]):
        v = rotate_hue(v, (_lookup(flat_table(g["curve_hue_hue"], True), hue) - 0.5) * 2 * HUE_TURN)
    gain = np.ones(hue.shape, np.float32)
    if not is_flat(g["curve_hue_sat"]):
        gain *= 2 * _lookup(flat_table(g["curve_hue_sat"], True), hue)
    if not is_flat(g["curve_lum_sat"]):
        gain *= 2 * _lookup(flat_table(g["curve_lum_sat"]), np.clip((v * LUMA).sum(axis=-1), 0, 1))
    if not is_flat(g["curve_sat_sat"]):
        gain *= 2 * _lookup(flat_table(g["curve_sat_sat"]), sat)
    y = (v * LUMA).sum(axis=-1, keepdims=True)
    v = y + (v - y) * gain[..., None]
    if not is_flat(g["curve_hue_lum"]):
        stops = (_lookup(flat_table(g["curve_hue_lum"], True), hue) - 0.5) * 2 * LUM_STOPS
        v = v + (y * (2.0 ** stops[..., None] - 1)) * sat[..., None]
    if not is_flat(g["curve_sat_lum"]):
        # Sat vs Lum: brighter / darker by how saturated a colour is (its hue and saturation kept: RGB scaled alike);
        # the curve's left end reaches the greys, as in Resolve
        stops = (_lookup(flat_table(g["curve_sat_lum"]), sat) - 0.5) * 2 * LUM_STOPS
        v = v * (2.0 ** stops[..., None])
    return v


def _lookup(table: np.ndarray, v: np.ndarray) -> np.ndarray:
    n = len(table) - 1
    return np.interp(np.clip(v, 0, 1) * n, np.arange(n + 1), table).astype(np.float32)


# ------------------------------------------------------------------------------------------------------ .cube files
class CubeError(ValueError):
    pass


def read_cube(path) -> tuple[str, np.ndarray, tuple]:
    """A .cube file (Adobe / Resolve): (kind, table, (domain min, domain max)); kind "3d" with table[b, g, r, 3] (red
    changes fastest in the file) or "1d" with table[n, 3]."""
    size1 = size3 = None
    lo, hi = np.zeros(3, np.float32), np.ones(3, np.float32)
    rows = []
    try:
        text = open(path, encoding="utf-8", errors="replace").read()
    except OSError as e:
        raise CubeError(f"can't read {path}: {e}") from e
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        word = line.split()[0].upper()
        try:
            if word == "LUT_3D_SIZE":
                size3 = int(line.split()[1])
            elif word == "LUT_1D_SIZE":
                size1 = int(line.split()[1])
            elif word == "DOMAIN_MIN":
                lo = np.array([float(x) for x in line.split()[1:4]], np.float32)
            elif word == "DOMAIN_MAX":
                hi = np.array([float(x) for x in line.split()[1:4]], np.float32)
            elif word in ("TITLE", "LUT_1D_INPUT_RANGE", "LUT_3D_INPUT_RANGE"):
                if word != "TITLE":
                    a, b = (float(x) for x in line.split()[1:3])
                    lo, hi = np.full(3, a, np.float32), np.full(3, b, np.float32)
            else:
                rows.append([float(x) for x in line.split()[:3]])
        except (ValueError, IndexError) as e:
            raise CubeError(f"{os.path.basename(path)}: can't read the line {line!r}") from e
    data = np.array(rows, dtype=np.float32)
    if size3:
        if data.shape != (size3 ** 3, 3):
            raise CubeError(f"{os.path.basename(path)}: {len(rows)} values for a {size3}-point 3D LUT")
        table = data.reshape(size3, size3, size3, 3)          # red changes fastest: [b][g][r]
        kind = "3d"
    elif size1:
        if data.shape != (size1, 3):
            raise CubeError(f"{os.path.basename(path)}: {len(rows)} values for a {size1}-point 1D LUT")
        table, kind = data, "1d"
    else:
        raise CubeError(f"{os.path.basename(path)}: no LUT_3D_SIZE or LUT_1D_SIZE")
    return kind, table, (lo, hi)


def sample3d(table: np.ndarray, rgb: np.ndarray) -> np.ndarray:
    """Trilinear lookup of rgb (..., 3, 0..1) in table[b, g, r, 3]."""
    n = table.shape[0] - 1
    p = np.clip(rgb, 0, 1) * n
    i = np.minimum(p.astype(np.int32), n - 1)
    f = p - i
    r0, g0, b0 = i[..., 0], i[..., 1], i[..., 2]
    fr, fg, fb = f[..., 0:1], f[..., 1:2], f[..., 2:3]
    out = 0
    for db, wb in ((0, 1 - fb), (1, fb)):
        for dg, wg in ((0, 1 - fg), (1, fg)):
            for dr, wr in ((0, 1 - fr), (1, fr)):
                out = out + table[b0 + db, g0 + dg, r0 + dr] * (wb * wg * wr)
    return out


def check_lut(path) -> None:
    """A user's LUT file can be used: a .cube that reads, or a colour-only DCTL (dctl.py). CubeError says why not."""
    from . import dctl
    if dctl.is_dctl(path):
        try:
            dctl.load(path)
        except dctl.DctlError as e:
            raise CubeError(str(e)) from None
        return
    read_cube(path)


def _user_lut(path):
    from . import dctl
    if dctl.is_dctl(path):
        try:
            prog = dctl.load(path)
        except dctl.DctlError as e:
            raise CubeError(f"{os.path.basename(str(path))}: {e}") from None

        def run_dctl(rgb):
            try:
                return prog.run(rgb)
            except dctl.DctlError as e:
                raise CubeError(f"{os.path.basename(str(path))}: {e}") from None
        return run_dctl
    kind, table, (lo, hi) = read_cube(path)

    def run(rgb):
        x = (rgb - lo) / np.maximum(hi - lo, 1e-6)
        if kind == "3d":
            return sample3d(table, x)
        return np.stack([_lookup(table[:, c], x[..., c]) for c in range(3)], axis=-1)
    return run


# --------------------------------------------------------------------------------------------------------- the grade
MIX_KEYS = (("mix_rr", "mix_rg", "mix_rb"), ("mix_gr", "mix_gg", "mix_gb"), ("mix_br", "mix_bg", "mix_bb"))


def mix_matrix(g: dict) -> np.ndarray:
    """The RGB Mixer's 3 x 3 matrix (rows = output R, G, B; columns = input R, G, B). Monochrome uses the red output
    row for every channel, as Resolve's Monochrome does (its red sliders are then the black and white mix)."""
    m = np.array([[float(g[k]) for k in row] for row in MIX_KEYS], np.float32)
    if g["mix_mono"]:
        m = np.repeat(m[:1], 3, axis=0)
    return m


def rgb_mixer(g: dict, v: np.ndarray) -> np.ndarray:
    """Resolve's RGB Mixer: each output channel a weighted sum of the input channels. Preserve Luminance scales the
    result back to the input's Rec. 709 luma (so moving colour between channels doesn't brighten or darken)."""
    m = mix_matrix(g)
    if np.allclose(m, np.eye(3)) and not g["mix_mono"]:
        return v
    out = v @ m.T
    if g["mix_preserve"]:
        y_in = (v * LUMA).sum(axis=-1, keepdims=True)
        y_out = (out * LUMA).sum(axis=-1, keepdims=True)
        # a scale keeps the new colour's hue and saturation and can't push a channel below black; where the
        # mix left no light at all, an offset brings the input's back
        safe = np.abs(y_out) > 1e-4
        out = np.where(safe, out * (y_in / np.where(safe, y_out, 1.0)), out + (y_in - y_out))
    return out


def _lgg(lift, gamma, gain, v):
    v = v * gain + lift * (1 - v)
    return np.maximum(v, 0) ** (1 / np.maximum(gamma, 0.05))


def lgg(g: dict, v: np.ndarray) -> np.ndarray:
    """Lift, gamma and gain. Each wheel's triple is a master (its mean) plus a colour push. With LUM MIX at 0 the
    whole triple acts on R, G and B (the master brightens every channel alike); at 1, as Resolve's YRGB default,
    the colour pushes act on R, G and B but the masters move only the Rec. 709 luma (saturation isn't dragged
    along); between, the two results are mixed."""
    trip = {k: np.array(g[k], np.float32) for k in ("lift", "gamma", "gain")}
    full = _lgg(trip["lift"], trip["gamma"], trip["gain"], v)
    mix = float(g.get("lum_mix", 0.0))
    if mix <= 0:
        return full
    masters = {k: float(t.mean()) for k, t in trip.items()}
    colour = {k: t - masters[k] + WHEELS[k][0] for k, t in trip.items()}
    c = _lgg(colour["lift"], colour["gamma"], colour["gain"], v)
    y = (c * LUMA).sum(axis=-1, keepdims=True)
    y2 = _lgg(masters["lift"], masters["gamma"], masters["gain"], y)
    luma_only = c + (y2 - y)
    return full * (1 - mix) + luma_only * mix


TONE_REACH = 0.3        # Shadows / Highlights at full: how far (in luma) black / white tones are moved
TONE_SPLIT = 0.5        # the luma where Shadows stop and Highlights start acting


def adjustments(g: dict, v: np.ndarray) -> np.ndarray:
    """Resolve's primaries bar beside Saturation: Color Boost (saturation of the less saturated colours only, so
    skin and already strong colours stay), Shadows / Highlights (brightness of the dark / light tones only, the
    other end untouched) and Hue (every colour turned, luma kept)."""
    boost, shadows, highlights, turn = g["color_boost"], g["shadows"], g["highlights"], g["hue"]
    if boost:
        _h, s = hsv_parts(np.clip(v, 0, 1))
        y = (v * LUMA).sum(axis=-1, keepdims=True)
        v = y + (v - y) * np.maximum(0.0, 1 + boost * (1 - s))[..., None]
    if shadows or highlights:
        y = (v * LUMA).sum(axis=-1, keepdims=True)
        lo = 1 - _smooth(0.0, TONE_SPLIT, y)                 # 1 at black, 0 from the split up
        hi = _smooth(TONE_SPLIT, 1.0, y)                     # 0 up to the split, 1 at white
        v = v + TONE_REACH * (shadows * lo * (1 - y) + highlights * hi * y)
    if turn:
        v = rotate_hue(np.clip(v, 0, None), np.float32(turn))
    return v


# Resolve's Color Slice: seven colour ranges by their HSV hue centre (degrees). A pixel belongs to the two centres
# its hue lies between, shared by a raised cosine (the shares add up to 1, so neighbouring ranges hand over smoothly
# and a colour exactly on a centre is that range alone); greys belong to none (every change scales with saturation).
SLICES = (("red", 0.0), ("skin", 25.0), ("yellow", 58.0), ("green", 120.0), ("cyan", 180.0), ("blue", 235.0),
          ("magenta", 300.0))
SLICE_PARTS = ("hue", "sat", "den")
SLICE_KEYS = tuple(f"slice_{n}_{p}" for n, _c in SLICES for p in SLICE_PARTS)
SLICE_TURN = 30.0 / 360       # HUE at +-1: the range's colours turn 30 degrees
SLICE_DENSITY = 0.5           # DENSITY at +1: a fully saturated colour of the range keeps half its brightness


def slice_weights(hue: np.ndarray) -> np.ndarray:
    """Each range's share (..., 7) of HSV hues (0..1)."""
    deg = (hue * 360.0) % 360.0
    centres = [c for _n, c in SLICES]
    w = np.zeros(hue.shape + (len(centres),), np.float32)
    for k, c0 in enumerate(centres):
        k1 = (k + 1) % len(centres)
        c1 = centres[k1] + (360.0 if k1 == 0 else 0.0)
        d = (deg - c0) % 360.0
        inside = d < (c1 - c0)
        t = np.where(inside, d / (c1 - c0), 0.0)
        share = 0.5 + 0.5 * np.cos(np.pi * t)
        w[..., k] += np.where(inside, share, 0.0)
        w[..., k1] += np.where(inside, 1.0 - share, 0.0)
    return w


def color_slice(g: dict, v: np.ndarray) -> np.ndarray:
    """Resolve's Color Slice: per colour range HUE (turn), SAT (saturation gain 1 + x: -1 = grey) and DENSITY (+
    darkens the range's saturated colours, - lightens them, as dense film dyes do; scaled by saturation so pale tones
    stay), each weighted by `slice_weights`. A grey has no colour to turn or scale."""
    vals = np.array([[g[f"slice_{n}_{p}"] for p in SLICE_PARTS] for n, _c in SLICES], np.float32)
    if not vals.any():
        return v
    x = np.clip(v, 0, 1)
    hue, sat = hsv_parts(x)
    w = slice_weights(hue)
    turn, gain, dens = (w @ vals[:, i] for i in range(3))
    out = x
    if vals[:, 0].any():
        out = rotate_hue(out, (turn * SLICE_TURN).astype(np.float32))
    y = (out * LUMA).sum(axis=-1, keepdims=True)
    out = y + (out - y) * np.maximum(0.0, 1.0 + gain)[..., None]
    out = out * np.clip(1.0 - SLICE_DENSITY * dens * sat, 0.0, 2.0)[..., None]
    return out


HDR_ZONES = (("black", 0.0), ("dark", 0.2), ("shadow", 0.4), ("light", 0.6), ("highlight", 0.8), ("specular", 1.0))
HDR_STEP = 0.2                 # the zones' spacing in luma: each fades out where its neighbour is centred
HDR_PARTS = ("exp", "sat")
HDR_KEYS = tuple(f"hdr_{z}_{p}" for z in ("global",) + tuple(n for n, _c in HDR_ZONES) for p in HDR_PARTS)
HDR_STOPS = 4.0                # EXPOSURE's range either way, in stops


def hdr_weights(y: np.ndarray) -> np.ndarray:
    """Each zone's share of a luma (..., zones): raised cosines one HDR_STEP wide either side of the centre, adding
    up to 1 everywhere in 0..1."""
    y = np.clip(y, 0.0, 1.0)[..., None]
    c = np.array([c for _n, c in HDR_ZONES], np.float32)
    d = np.abs(y - c) / HDR_STEP
    return np.where(d < 1, 0.5 * (1 + np.cos(np.pi * np.minimum(d, 1))), 0.0).astype(np.float32)


def hdr_zones(g: dict, v: np.ndarray) -> np.ndarray:
    """Resolve's HDR palette (in the LUT): EXPOSURE scales a pixel by 2 ^ stops, SAT its colourfulness by 1 + sat
    about its luma, each the GLOBAL value plus the zones' values weighted by where the pixel's luma falls."""
    if not any(abs(float(g.get(k, 0.0))) > 1e-9 for k in HDR_KEYS):
        return v
    y = (v * LUMA).sum(axis=-1)
    w = hdr_weights(y)
    exp = np.array([float(g[f"hdr_{n}_exp"]) for n, _c in HDR_ZONES], np.float32)
    sat = np.array([float(g[f"hdr_{n}_sat"]) for n, _c in HDR_ZONES], np.float32)
    stops = float(g["hdr_global_exp"]) + (w * exp).sum(axis=-1)
    out = v * (2.0 ** np.clip(stops, -HDR_STOPS * 2, HDR_STOPS * 2))[..., None]
    gain = 1.0 + float(g["hdr_global_sat"]) + (w * sat).sum(axis=-1)
    y2 = (out * LUMA).sum(axis=-1, keepdims=True)
    return np.maximum(y2 + (out - y2) * np.maximum(0.0, gain)[..., None], 0.0)


def run(g: dict, rgb: np.ndarray) -> np.ndarray:
    """The grade on float RGB values (..., 3) in 0..1."""
    g = normal(g)
    v = before_wheels(g, rgb)
    v = rgb_mixer(g, v)
    v = lgg(g, v)
    y = (v * LUMA).sum(axis=-1, keepdims=True)
    v = y + (v - y) * g["saturation"]
    v = adjustments(g, v)
    v = log_wheels(g, v)
    v = hdr_zones(g, v)
    if not is_straight(g["curve_y"]):
        v = _lookup(curve_table(g["curve_y"]), v)
    for c, key in enumerate(("curve_r", "curve_g", "curve_b")):
        if not is_straight(g[key]):
            v[..., c] = _lookup(curve_table(g[key]), v[..., c])
    v = np.clip(soft_clip(g, color_warper(g, color_slice(g, flat_curves(g, v)))), 0, 1)
    if g["lut"]:
        v = np.clip(_user_lut(g["lut"])(v), 0, 1)
    return v.astype(np.float32)


# Resolve's Color Warper (Hue - Saturation): a polar mesh over the HSV colour wheel. Points sit on WARP_HUES spokes
# (hue i / WARP_HUES, R first) and WARP_RINGS rings (saturation r / WARP_RINGS); the centre is fixed (a grey has no
# colour to move). A moved point carries (hue turn, saturation change); every colour moves by the bilinear mix of the
# four points around it, so a move fades out over the neighbouring cells.
WARP_HUES = 12
WARP_RINGS = 4
WARP_TURN = 0.5                # a point's hue may turn this far either way (half the wheel)


def warp_points(points) -> tuple:
    """The `warper` value tidied: (hue column, ring 1..WARP_RINGS, turn, saturation change) for each moved point,
    columns wrapped, values clamped, unmoved points and repeats dropped (the last one wins), sorted."""
    out = {}
    for item in points or ():
        h, r, dh, ds = item
        h, r = int(h) % WARP_HUES, int(r)
        if not 1 <= r <= WARP_RINGS:
            continue
        dh = round(max(-WARP_TURN, min(WARP_TURN, float(dh))), 5)
        ds = round(max(-1.0, min(1.0, float(ds))), 5)
        if abs(dh) < 1e-6 and abs(ds) < 1e-6:
            out.pop((h, r), None)
        else:
            out[(h, r)] = (h, r, dh, ds)
    return tuple(out[k] for k in sorted(out))


def warp_field(points) -> np.ndarray:
    """Every mesh point's (turn, saturation change): (WARP_HUES, WARP_RINGS + 1, 2), ring 0 = the fixed centre."""
    d = np.zeros((WARP_HUES, WARP_RINGS + 1, 2), np.float32)
    for h, r, dh, ds in warp_points(points):
        d[h, r] = (dh, ds)
    return d


def warp_at(points, hue: np.ndarray, sat: np.ndarray) -> np.ndarray:
    """The (turn, saturation change) the mesh gives colours of these HSV hues / saturations (..., 2)."""
    d = warp_field(points)
    fh = (hue % 1.0) * WARP_HUES
    h0 = np.floor(fh).astype(int) % WARP_HUES
    h1 = (h0 + 1) % WARP_HUES
    th = (fh - np.floor(fh))[..., None]
    fr = np.clip(sat, 0.0, 1.0) * WARP_RINGS
    r0 = np.clip(np.floor(fr).astype(int), 0, WARP_RINGS - 1)
    r1 = r0 + 1
    tr = np.clip(fr - r0, 0.0, 1.0)[..., None]
    inner = d[h0, r0] * (1 - th) + d[h1, r0] * th
    outer = d[h0, r1] * (1 - th) + d[h1, r1] * th
    return (inner * (1 - tr) + outer * tr).astype(np.float32)


def color_warper(g: dict, v: np.ndarray) -> np.ndarray:
    """Resolve's Color Warper (in the LUT): each colour's HSV hue turned and saturation changed by `warp_at`, then
    scaled back to its Rec. 709 luma (as `rotate_hue`), so moving a point shifts colour, not brightness. Colours the
    mesh doesn't move are left exactly as they were."""
    pts = g.get("warper") or ()
    if not pts:
        return v
    x = np.clip(v, 0, 1)
    hue, sat = hsv_parts(x)
    d = warp_at(pts, hue, sat)
    moved = (np.abs(d) > 1e-7).any(axis=-1)
    if not moved.any():
        return v
    out = hsv_rgb(hue + d[..., 0], np.clip(sat + d[..., 1], 0.0, 1.0), x.max(axis=-1))
    y0 = (x * LUMA).sum(axis=-1, keepdims=True)
    y1 = (out * LUMA).sum(axis=-1, keepdims=True)
    out = out * np.where(y1 > 1e-6, y0 / np.where(y1 > 1e-6, y1, 1.0), 1.0)
    return np.where(moved[..., None], out, v).astype(np.float32)


def soft_clip(g: dict, v: np.ndarray) -> np.ndarray:
    """Resolve's Soft Clip (Custom Curves): every channel kept between LOW and HIGH. With a soft width the values
    near a limit bend towards it instead of being cut: untouched up to HIGH - soft, then
    HIGH - soft + soft (1 - e^(-(v - knee) / soft)), which meets the straight line with the same slope and never
    passes HIGH (LOW mirrored). Neutral (0 / 1, no soft) is the clip `run` does anyway."""
    low, high = float(g["soft_low"]), max(float(g["soft_high"]), float(g["soft_low"]))
    ls, hs = max(0.0, float(g["soft_low_soft"])), max(0.0, float(g["soft_high_soft"]))
    if low <= 0 and high >= 1 and not ls and not hs:
        return v
    v = np.asarray(v, np.float32)
    if hs > 1e-6:
        knee = high - hs
        over = v > knee
        v = np.where(over, knee + hs * (1 - np.exp(-np.maximum(v - knee, 0) / hs)), v)
    else:
        v = np.minimum(v, high)
    if ls > 1e-6:
        knee = low + ls
        under = v < knee
        v = np.where(under, knee - ls * (1 - np.exp(-np.maximum(knee - v, 0) / ls)), v)
    else:
        v = np.maximum(v, low)
    return v.astype(np.float32)


def _smooth(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / max(edge1 - edge0, 1e-6), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def log_weights(y: np.ndarray, low: float, high: float):
    """(shadow, midtone, highlight) weights of a luma: shadows below LOW RANGE, highlights above HIGH RANGE, each
    blended over LOG_SOFT either side; the midtones are the rest, so the three always add up to 1."""
    high = max(high, low)
    shadow = 1.0 - _smooth(low - LOG_SOFT, low + LOG_SOFT, y)
    highlight = _smooth(high - LOG_SOFT, high + LOG_SOFT, y) * (1.0 - shadow)
    return shadow, 1.0 - shadow - highlight, highlight


def log_wheels(g: dict, v: np.ndarray) -> np.ndarray:
    """Resolve's Log wheels: each wheel's RGB offset added only where its tonal range is, by the luma there."""
    offs = [np.array(g[k], np.float32) for k in LOG_WHEELS]
    if not any(o.any() for o in offs):
        return v
    y = (np.clip(v, 0, 1) * LUMA).sum(axis=-1, keepdims=True)
    ws = log_weights(y, g["log_low"], g["log_high"])
    for w, o in zip(ws, offs):
        v = v + w * o
    return v


# ----------------------------------------------------------------------------------------- Color Space Transform
# Resolve's Color Space Transform with a camera's log as the input and Rec.709 / Gamma 2.4 as the output: the log curve
# decoded to scene light (the makers' published formulas), the camera's gamut turned into Rec.709's (matrices worked
# out from the published primaries, D65 white), tone mapped, then encoded for a Gamma 2.4 display.
CST_INPUTS = {          # key: (name, decode, gamut matrix to Rec.709)
    "slog3": "Sony S-Log3 / S-Gamut3.Cine",
    "vlog": "Panasonic V-Log / V-Gamut",
    "logc3": "ARRI LogC3 / Wide Gamut 3",
}
CST_TONES = {"simple": "Simple", "none": "None"}
_GAMUT = {
    "slog3": np.array([[1.6269, -0.5401, -0.0868], [-0.1785, 1.4179, -0.2394], [-0.0444, -0.1959, 1.2404]]),
    "vlog": np.array([[1.8066, -0.6957, -0.1109], [-0.1701, 1.3060, -0.1359], [-0.0252, -0.1545, 1.1797]]),
    "logc3": np.array([[1.6175, -0.5373, -0.0802], [-0.0706, 1.3346, -0.2640], [-0.0211, -0.2270, 1.2481]]),
}
TONE_WHITE = 4.0         # scene light that "simple" tone mapping brings to display white (mid grey stays put)


def log_to_linear(kind: str, x: np.ndarray) -> np.ndarray:
    """A log signal (0..1) as scene light, 0.18 = mid grey."""
    x = np.asarray(x, np.float64)
    if kind == "slog3":
        cut = 171.2102946929 / 1023
        return np.where(x >= cut, 10 ** ((x * 1023 - 420) / 261.5) * 0.19 - 0.01,
                        (x * 1023 - 95) * 0.01125 / (171.2102946929 - 95))
    if kind == "vlog":
        return np.where(x < 0.181, (x - 0.125) / 5.6, 10 ** ((x - 0.598206) / 0.241514) - 0.00873)
    if kind == "logc3":                       # EI 800
        a, b, c, d, e, f, cut = 5.555556, 0.052272, 0.247190, 0.385537, 5.367655, 0.092809, 0.010591
        return np.where(x > e * cut + f, (10 ** ((x - d) / c) - b) / a, (x - f) / e)
    raise KeyError(kind)


def tone_map(lin: np.ndarray, kind: str) -> np.ndarray:
    """Scene light -> display light 0..1. "simple": an extended Reinhard curve that keeps 0.18 at 0.18 and brings
    TONE_WHITE to 1, so highlights roll off instead of clipping; "none": clipped."""
    lin = np.maximum(lin, 0.0)
    if kind == "none":
        return np.clip(lin, 0, 1)
    w2 = TONE_WHITE * TONE_WHITE

    def curve(v):
        return v * (1 + v / w2) / (1 + v)
    k = 0.18 / curve(0.18)                     # mid grey kept
    top = k * curve(TONE_WHITE)
    s = np.clip(lin, 0, TONE_WHITE)
    lifted = k * curve(s)
    # above mid grey the curve is eased so TONE_WHITE lands exactly on 1
    t = np.clip((s - 0.18) / (TONE_WHITE - 0.18), 0, 1)
    return np.clip(np.where(s <= 0.18, lifted, lifted + (1 - top) * t * t), 0, 1)


def color_space(g: dict, v: np.ndarray) -> np.ndarray:
    """The node's Color Space Transform (first in `run`): the log input decoded, its gamut turned into Rec.709, tone
    mapped and encoded for Gamma 2.4. No input chosen: unchanged."""
    kind = g.get("cst_in") or ""
    if kind not in _GAMUT:
        return v
    lin = log_to_linear(kind, v)
    lin = lin @ _GAMUT[kind].T
    disp = tone_map(lin, g.get("cst_tone") or "simple")
    return (disp ** (1 / 2.4)).astype(np.float32)


def before_wheels(g: dict, rgb: np.ndarray) -> np.ndarray:
    """The steps of `run` before lift / gain: offset, temperature / tint, contrast about the pivot."""
    v = color_space(g, rgb.astype(np.float32)) + np.array(g["offset"], np.float32)
    t = g["temperature"] / TEMP_RANGE * TEMP_STRENGTH
    k = g["tint"] / 100.0 * TINT_STRENGTH
    v = v * np.array([1 + t, 1 - k, 1 - t], np.float32)
    return (v - g["pivot"]) * g["contrast"] + g["pivot"]


AUTO_CLIP = 0.5        # percent of the pixels allowed past black / white in each channel (Auto Color)


def auto_color(g: dict, rgb: np.ndarray) -> dict:
    """Resolve's Auto Color: lift and gain per channel so each channel's darkest pixels (AUTO_CLIP %) reach black and
    its brightest reach white, which also takes a colour cast out of the blacks and whites. `rgb` is the picture the
    node gets (0..1 floats or bytes); the node's offset / temperature / contrast are kept and worked through first.
    Returns {"lift": ..., "gain": ...}; ValueError when the picture is too flat to balance."""
    g = normal(g)
    v = before_wheels(g, _floats(rgb))
    lift, gain = [], []
    for c in range(3):
        lo, hi = np.percentile(v[:, c], [AUTO_CLIP, 100 - AUTO_CLIP])
        if hi - lo < 0.05:
            raise ValueError("The picture is too flat to balance.")
        k = 1.0 / (hi - lo)                       # v * gain + lift * (1 - v) = lift + v * (gain - lift)
        lo_, hi_ = WHEELS["lift"][2], WHEELS["gain"][2]
        l = float(np.clip(-lo * k, *lo_))
        lift.append(round(l, 4))
        gain.append(round(float(np.clip(l + k, *hi_)), 4))
    return {"lift": tuple(lift), "gain": tuple(gain)}


def _floats(rgb) -> np.ndarray:
    v = np.asarray(rgb)
    v = v.astype(np.float32) / 255.0 if v.dtype == np.uint8 else v.astype(np.float32)
    return v[..., :3].reshape(-1, 3)


def shot_match(g: dict, rgb, reference) -> dict:
    """Resolve's Shot Match to This Clip: lift and gain per channel so this picture's black and white points (the
    AUTO_CLIP % percentiles, after the node's offset / temperature / contrast) land on the reference picture's.
    `reference` is what the reference clip looks like graded. ValueError when this picture is too flat."""
    g = normal(g)
    v = before_wheels(g, _floats(rgb))
    ref = _floats(reference)
    lift, gain = [], []
    for c in range(3):
        lo, hi = np.percentile(v[:, c], [AUTO_CLIP, 100 - AUTO_CLIP])
        rlo, rhi = np.percentile(ref[:, c], [AUTO_CLIP, 100 - AUTO_CLIP])
        if hi - lo < 0.05:
            raise ValueError("The picture is too flat to match.")
        k = (rhi - rlo) / (hi - lo)               # lift + v * k: lo -> rlo, hi -> rhi
        l = float(np.clip(rlo - lo * k, *WHEELS["lift"][2]))
        lift.append(round(l, 4))
        gain.append(round(float(np.clip(l + k, *WHEELS["gain"][2])), 4))
    return {"lift": tuple(lift), "gain": tuple(gain)}


def table(g: dict, size: int = SIZE) -> np.ndarray:
    """The grade sampled on the grid: [b, g, r, 3]."""
    axis = np.linspace(0.0, 1.0, size, dtype=np.float32)
    b, gg, r = np.meshgrid(axis, axis, axis, indexing="ij")
    return run(g, np.stack([r, gg, b], axis=-1))


def cube_text(g: dict, size: int = SIZE) -> str:
    rows = table(g, size).reshape(-1, 3)
    body = "\n".join(f"{r:.6f} {gg:.6f} {b:.6f}" for r, gg, b in rows.tolist())
    return f"TITLE \"PR7-VE grade\"\nLUT_3D_SIZE {size}\n{body}\n"


def lut_folder() -> str:
    return os.environ.get("PR7VE_LUTS") or os.path.join(tempfile.gettempdir(), "pr7ve-luts")


def key(g: dict) -> str:
    g = colour_only(g)                    # a blur alone never makes a new LUT
    stamp = ""
    if g["lut"]:
        try:
            st = os.stat(g["lut"])
            stamp = f"{st.st_size}:{st.st_mtime_ns}"            # a changed .cube makes a new grade file
        except OSError:
            stamp = "missing"
    return hashlib.sha1(json.dumps([g, stamp], sort_keys=True).encode()).hexdigest()[:20]


SPATIAL = ("blur_radius", "midtone_detail")   # keys that act on neighbouring pixels: filters of their own, not the LUT
MD_MAX = 1.0                      # MIDTONE DETAIL +100: a wide unsharp mask of amount 1 (-100: amount -1, softer)
MD_SIZE = 0.03                    # its matrix: 3 % of the frame height (odd, 3..UNSHARP_MAX pixels)
UNSHARP_MAX = 13                  # FFmpeg's unsharp refuses (x / 2 + y / 2) * 2 > 25, i.e. a square over 13 x 13 (and
                                  # MLT then plays the clip without it: 23 left Midtone Detail off above ~430 lines)
BLUR_MAX = 0.02                   # RADIUS 1.0: a Gaussian sigma of 2 % of the frame height
SHARPEN_MAX = 2.0                 # RADIUS 0.0: unsharp mask amount 2
SHARPEN_SIZE = 0.005              # the unsharp mask's matrix: 0.5 % of the frame height (odd, 3..23 pixels)


# Resolve's Layer Mixer modes: how a later member (lower input in Resolve's graph: it wins) is laid over the ones before
LAYER_MODES = {"normal": "Normal", "add": "Add", "subtract": "Subtract", "multiply": "Multiply", "screen": "Screen",
               "overlay": "Overlay", "lighten": "Lighten", "darken": "Darken", "difference": "Difference"}


SPLIT = "split"        # Resolve's Splitter / Combiner: member n grades channel n (R, G, B) on its own
MIXERS = {**LAYER_MODES, SPLIT: "Splitter / Combiner"}   # every group mixer but the Parallel Mixer ("")


def layer_blend(a, b, mode: str):
    """`b` (the later member's result) laid over `a` by a Layer Mixer mode; 0..1 values."""
    if mode == "add":
        out = a + b
    elif mode == "subtract":
        out = a - b
    elif mode == "multiply":
        out = a * b
    elif mode == "screen":
        out = 1 - (1 - a) * (1 - b)
    elif mode == "overlay":
        out = np.where(a < 0.5, 2 * a * b, 1 - 2 * (1 - a) * (1 - b))
    elif mode == "lighten":
        out = np.maximum(a, b)
    elif mode == "darken":
        out = np.minimum(a, b)
    elif mode == "difference":
        out = np.abs(a - b)
    else:                                            # normal: the later member wins
        out = b
    return np.clip(out, 0.0, 1.0)


def group_run(grades, rgb, layer: str = ""):
    """A parallel / layer group on `rgb` (every member gets the same input). Parallel (layer ""): the changes add up
    (in + sum(out_i - in)); a Layer Mixer: the members' results laid over each other in order by `layer`."""
    if layer == SPLIT:                               # each member sees its channel as a grey picture
        out = rgb.copy()
        for c, g in enumerate(grades[:3]):
            if g is None:
                continue
            mono = np.repeat(rgb[..., c:c + 1], 3, axis=-1)
            out[..., c] = np.clip(run(colour_only(g), mono), 0.0, 1.0)[..., c]
        return out
    outs = [np.clip(run(colour_only(g), rgb), 0.0, 1.0) for g in grades]
    if layer:
        out = outs[0]
        for o in outs[1:]:
            out = layer_blend(out, o, layer)
        return out
    out = rgb.copy()
    for o in outs:
        out += o - rgb
    return np.clip(out, 0.0, 1.0)


def mix_table(grades, size: int = SIZE, layer: str = "") -> np.ndarray:
    """Resolve's Parallel Mixer (or, with `layer`, its Layer Mixer) as a table: [b, g, r, 3]."""
    axis = np.linspace(0.0, 1.0, size, dtype=np.float32)
    b, gg, r = np.meshgrid(axis, axis, axis, indexing="ij")
    rgb = np.stack([r, gg, b], axis=-1)
    return group_run(grades, rgb, layer)


def mix_lut_file(grades, layer: str = "") -> str:
    """The .cube for a parallel or layer group (kept by the members' keys and the mode)."""
    k = hashlib.sha1(("|".join(key(g) if g is not None else "-" for g in grades) + "|layer:" + layer).encode()
                     ).hexdigest()[:20]
    folder = lut_folder()
    path = os.path.join(folder, f"mix-{k}.cube")
    if not os.path.exists(path):
        os.makedirs(folder, exist_ok=True)
        rows = mix_table(grades, layer=layer).reshape(-1, 3)
        body = "\n".join(f"{r:.6f} {gg:.6f} {b:.6f}" for r, gg, b in rows.tolist())
        part = f"{path}.{os.getpid()}.part"
        with open(part, "w", encoding="ascii", newline="\n") as fh:
            fh.write(f"TITLE \"PR7-VE parallel\"\nLUT_3D_SIZE {SIZE}\n{body}\n")
        os.replace(part, path)
    return path


def colour_only(g: dict) -> dict:
    """The grade without its spatial keys: what the LUT is made from."""
    return {**normal(g), **{k: DEFAULT[k] for k in SPATIAL}}


def spatial(g: dict) -> tuple[float, float]:
    """Resolve's Blur palette RADIUS -> (blur sigma as a fraction of the frame height, sharpen amount); one is 0."""
    r = normal(g)["blur_radius"]
    if r > 0.5:
        return (r - 0.5) / 0.5 * BLUR_MAX, 0.0
    return 0.0, (0.5 - r) / 0.5 * SHARPEN_MAX


def midtone_detail(g: dict) -> float:
    """Resolve's MIDTONE DETAIL -1..1 -> the wide unsharp mask's amount (0 = none): local contrast over areas a few
    percent of the frame wide, up for texture and crispness, down to soften (skin)."""
    return normal(g)["midtone_detail"] * MD_MAX


def md_size(height: int) -> int:
    return max(3, min(UNSHARP_MAX, int(round(height * MD_SIZE)) | 1))


def gaussian(rgb: np.ndarray, sigma: float) -> np.ndarray:
    """A separable Gaussian blur (sigma in pixels) of an (h, w, 3) float picture, edges repeated: the preview's
    stand-in for FFmpeg's gblur."""
    if sigma < 0.3:
        return rgb
    r = max(1, int(round(sigma * 3)))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2).astype(np.float32)
    k /= k.sum()
    out = rgb.astype(np.float32)
    for axis in (0, 1):
        pad = [(0, 0)] * out.ndim
        pad[axis] = (r, r)
        p = np.pad(out, pad, mode="edge")
        acc = np.zeros_like(out)
        n = out.shape[axis]
        for i, w in enumerate(k):
            acc += w * np.take(p, np.arange(i, i + n), axis=axis)
        out = acc
    return out


def apply_spatial(rgb8: np.ndarray, g: dict) -> np.ndarray:
    """The Blur palette on an (h, w, 3) uint8 picture, as the render's filters do (gblur, or unsharp's mask)."""
    sigma, amount = spatial(g)
    h = rgb8.shape[0]
    if sigma > 0:
        rgb8 = np.clip(gaussian(rgb8, sigma * h) + 0.5, 0, 255).astype(np.uint8)
    elif amount > 0:
        size = sharpen_size(h)
        soft = gaussian(rgb8, size / 6.0)                   # unsharp's box-ish mask, close enough for a preview
        v = rgb8.astype(np.float32)
        rgb8 = np.clip(v + amount * (v - soft) + 0.5, 0, 255).astype(np.uint8)
    md = midtone_detail(g)
    if md:
        soft = gaussian(rgb8, md_size(h) / 6.0)
        v = rgb8.astype(np.float32)
        rgb8 = np.clip(v + md * (v - soft) + 0.5, 0, 255).astype(np.uint8)
    return rgb8


def sharpen_size(height: int) -> int:
    return max(3, min(UNSHARP_MAX, int(round(height * SHARPEN_SIZE)) | 1))


def lut_file(g: dict) -> str | None:
    """The .cube file for a grade (made once, kept by its content's hash), or None for a grade that changes no
    colour (its spatial keys are filters of their own). A LUT file that can't be read raises CubeError."""
    g = colour_only(g)
    if neutral(g):
        return None
    folder = lut_folder()
    path = os.path.join(folder, f"grade-{key(g)}.cube")
    if not os.path.exists(path):
        os.makedirs(folder, exist_ok=True)
        text = cube_text(g)
        part = f"{path}.{os.getpid()}.part"
        with open(part, "w", encoding="ascii", newline="\n") as fh:
            fh.write(text)
        os.replace(part, path)
    return path


# ------------------------------------------------------------------------------------------------------- previewing
def apply(rgb8: np.ndarray, tbl: np.ndarray) -> np.ndarray:
    """A picture (h, w, 3 uint8) through a grade table: the COLOR page's live preview and its before / after."""
    out = sample3d(tbl, rgb8.astype(np.float32) / 255.0)
    return np.clip(out * 255.0 + 0.5, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------------------------------------------------- wheels
# A wheel's dot moves the three channels away from their mean (the master): the colour plane (r + g + b = 0) drawn as a
# disc, hues 60 degrees apart going round anticlockwise R, MG, B, CY, G, YL, as in the mock-up (R a little below the
# right). The plane's own angles match (R and MG vectors are 60 degrees apart), so a dot's angle is a hue.
RED_ANGLE = -15.0
WHEELS = {   # key: (neutral, chroma at the rim, master range low..high)
    "lift": (0.0, 0.25, (-0.5, 0.5)),
    "gamma": (1.0, 0.25, (0.5, 1.5)),
    "gain": (1.0, 0.25, (0.0, 2.0)),
    "offset": (0.0, 0.25, (-0.5, 0.5)),
    # the Log wheels: offsets limited to a tonal range (Resolve's Shadow / Midtone / Highlight)
    "log_shadow": (0.0, 0.25, (-0.5, 0.5)),
    "log_midtone": (0.0, 0.25, (-0.5, 0.5)),
    "log_highlight": (0.0, 0.25, (-0.5, 0.5)),
}
PRIMARY_WHEELS = ("lift", "gamma", "gain", "offset")
LOG_WHEELS = ("log_shadow", "log_midtone", "log_highlight")
LOG_SOFT = 0.1          # how far either side of LOW / HIGH RANGE the tonal ranges blend
_E_R = np.array([2.0, -1.0, -1.0]) / np.sqrt(6.0)
_E_MG = np.array([1.0, -2.0, 1.0]) / np.sqrt(6.0)
_E_PERP = (_E_MG - 0.5 * _E_R) / (np.sqrt(3.0) / 2)
HUES = {"R": 0, "MG": 60, "B": 120, "CY": 180, "G": 240, "YL": 300}       # degrees anticlockwise from R


# Resolve's Printer Lights: Ctrl + the numeric keypad move the Offset a "point" at a time, one channel or all three
# (as a film lab's printer lights do). A point is half a unit on the Offset's 25.00 scale.
PRINTER_POINT = 0.005
PRINTER_CHANNELS = {"red": (0,), "green": (1,), "blue": (2,), "master": (0, 1, 2)}


def printer_light(offset, channel: str, points: int) -> tuple[float, float, float]:
    """The Offset after `points` printer points on `channel` (red / green / blue / master), held in the wheel's
    range."""
    lo, hi = WHEELS["offset"][2]
    out = [float(v) for v in offset]
    for i in PRINTER_CHANNELS[channel]:
        out[i] = round(min(hi, max(lo, out[i] + points * PRINTER_POINT)), 4)
    return tuple(out)


def from_wheel(key: str, master: float, x: float, y: float) -> tuple[float, float, float]:
    """The triple for a dot at (x, y) (the disc's radius is 1, y up) and a master value."""
    _neutral, rim, _range = WHEELS[key]
    a = np.radians(RED_ANGLE)
    u = x * np.cos(a) + y * np.sin(a)            # the dot in the R / perpendicular frame
    v = -x * np.sin(a) + y * np.cos(a)
    c = rim * (u * _E_R + v * _E_PERP)
    return tuple(round(float(master + d), 4) for d in c)


def to_wheel(key: str, rgb) -> tuple[float, float, float]:
    """(master, x, y) for a triple: what the wheel draws."""
    _neutral, rim, _range = WHEELS[key]
    rgb = np.array(rgb, dtype=np.float64)
    master = float(rgb.mean())
    c = rgb - master
    u, v = float(c @ _E_R) / rim, float(c @ _E_PERP) / rim
    a = np.radians(RED_ANGLE)
    return master, u * np.cos(a) - v * np.sin(a), u * np.sin(a) + v * np.cos(a)


def hue_point(name: str) -> tuple[float, float]:
    a = np.radians(RED_ANGLE + HUES[name])
    return float(np.cos(a)), float(np.sin(a))


# ---------------------------------------------------------------------------------------------------------- scopes
def pixels(rgba: np.ndarray, most: int = 360) -> np.ndarray:
    """A frame (h, w, 4) thinned to at most `most` columns (and rows in proportion) as float RGB 0..1."""
    h, w = rgba.shape[:2]
    step = max(1, int(np.ceil(w / most)))
    return rgba[::step, ::step, :3].astype(np.float32) / 255.0


def waveform(rgb: np.ndarray, levels: int = 256) -> np.ndarray:
    """Counts [level, column]: each column's Rec. 709 luma spread over `levels` (row 0 = black)."""
    y = np.clip((rgb * LUMA).sum(axis=-1), 0, 1)
    h, w = y.shape
    rows = np.minimum((y * (levels - 1) + 0.5).astype(np.int64), levels - 1)
    cols = np.broadcast_to(np.arange(w), (h, w))
    out = np.zeros((levels, w), np.int64)
    np.add.at(out, (rows.ravel(), cols.ravel()), 1)
    return out


def parade(rgb: np.ndarray, levels: int = 256) -> np.ndarray:
    """Resolve's RGB Parade: counts [channel, level, column], each of R, G and B spread over `levels` per column
    (row 0 = black), drawn side by side."""
    v = np.clip(rgb, 0, 1)
    h, w = v.shape[:2]
    cols = np.broadcast_to(np.arange(w), (h, w)).ravel()
    out = np.zeros((3, levels, w), np.int64)
    for c in range(3):
        rows = np.minimum((v[..., c] * (levels - 1) + 0.5).astype(np.int64), levels - 1).ravel()
        np.add.at(out[c], (rows, cols), 1)
    return out


def histogram(rgb: np.ndarray, bins: int = 256) -> np.ndarray:
    """Counts [channel, bin] for R, G, B."""
    idx = np.minimum((np.clip(rgb, 0, 1) * (bins - 1) + 0.5).astype(np.int64), bins - 1)
    return np.stack([np.bincount(idx[..., c].ravel(), minlength=bins) for c in range(3)])


def vector_xy(rgb: np.ndarray) -> np.ndarray:
    """Each pixel's chroma as (x, y) on the wheels' disc (R towards R on the wheels; radius 1 = the rim of a
    fully saturated primary), from the same colour plane as the wheels."""
    c = rgb.reshape(-1, 3).astype(np.float64)
    c = c - c.mean(axis=1, keepdims=True)
    u, v = c @ _E_R, c @ _E_PERP
    full = float(np.array([2.0, -1.0, -1.0]) / 3 @ _E_R)        # pure red's distance
    a = np.radians(RED_ANGLE)
    return np.stack([(u * np.cos(a) - v * np.sin(a)) / full, (u * np.sin(a) + v * np.cos(a)) / full], axis=1)


def skin_direction() -> tuple[float, float]:
    """The vectorscope's skin tone line (the I axis of NTSC's YIQ, where skin of every complexion falls): the unit
    direction of a colour with I > 0 and Q = 0 on the scope's disc."""
    rgb = np.array([[[0.5 + 0.956 * 0.2, 0.5 - 0.272 * 0.2, 0.5 - 1.106 * 0.2]]])
    x, y = vector_xy(rgb)[0]
    n = float(np.hypot(x, y))
    return float(x / n), float(y / n)


# CIE 1931 xy scope (Resolve's CIE Chromaticity): Rec. 709 primaries in XYZ, the triangles drawn on it, D65
XYZ_709 = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750],
                    [0.0193339, 0.1191920, 0.9503041]])
CIE_709 = ((0.640, 0.330), (0.300, 0.600), (0.150, 0.060))
CIE_2020 = ((0.708, 0.292), (0.170, 0.797), (0.131, 0.046))
CIE_D65 = (0.3127, 0.3290)
CIE_RANGE = (0.8, 0.9)                 # the plot's x and y reach (the spectral locus fits inside)
CIE_DARK = 0.002                       # pixels with less light (Y) than this have no meaningful colour: left out


def cie_xy(rgb: np.ndarray) -> np.ndarray:
    """Each pixel's CIE 1931 (x, y), reading the picture as Rec. 709 (BT.1886's 2.4 gamma undone); near-black pixels
    left out."""
    c = np.clip(rgb.reshape(-1, 3).astype(np.float64), 0, 1) ** 2.4
    xyz = c @ XYZ_709.T
    total = xyz.sum(axis=1)
    keep = xyz[:, 1] > CIE_DARK
    return np.stack([xyz[keep, 0] / total[keep], xyz[keep, 1] / total[keep]], axis=1)


def neutral_gamma(g: dict, rgb) -> dict:
    """Resolve's neutral picker on Gamma: the colour clicked (`rgb`, a few pixels of what the node gets, 0..1 floats
    or bytes) should be grey, so each channel's gamma is set to bring it to the same level, the mid-tones' colour cast
    going with it. Gamma leaves 0 and 1 where they are, so blacks and whites keep their colour. The level kept is the
    picked colour's Rec. 709 luma after the node's current wheels. Returns {"gamma": (r, g, b)}; ValueError when the
    colour is too dark or too bright to balance, or needs more than the Gamma wheel can give."""
    g = normal(g)
    v = rgb_mixer(g, before_wheels(g, _floats(rgb))).mean(axis=0)
    lift, gain = np.array(g["lift"], np.float64), np.array(g["gain"], np.float64)
    u = lift + v * (gain - lift)                       # after lift / gain, before gamma
    if (u <= NEUTRAL_EDGE).any() or (u >= 1 - NEUTRAL_EDGE).any():
        raise ValueError("Pick something between black and white: there's no mid-tone there to balance.")
    now = u ** (1 / np.maximum(np.array(g["gamma"], np.float64), 0.05))
    target = float((now * LUMA).sum())
    gamma = np.log(u) / np.log(target)                 # u ** (1 / gamma) = target
    lo, hi = WHEELS["gamma"][2]
    if (gamma < lo).any() or (gamma > hi).any():
        raise ValueError("That colour is too far from grey for the Gamma wheel to balance.")
    return {"gamma": tuple(round(float(x), 4) for x in gamma)}


NEUTRAL_EDGE = 0.02          # the neutral picker refuses colours this close to black or white


def neutral_wheel(g: dict, rgb, wheel: str) -> dict:
    """Resolve's neutral pickers on Lift (shadows) and Gain (highlights): the colour clicked should be grey, so that
    wheel is set per channel to bring each channel to the colour's Rec. 709 luma (after lift / gain), the other end
    staying where it is (Lift keeps white, Gain keeps black). "gamma" is `neutral_gamma`. Returns {wheel: (r, g, b)};
    ValueError for a colour Lift / Gain can't reach or a change past the wheel's range."""
    if wheel == "gamma":
        return neutral_gamma(g, rgb)
    if wheel not in ("lift", "gain"):
        raise ValueError(f"There's no neutral picker on {wheel}.")
    g = normal(g)
    v = rgb_mixer(g, before_wheels(g, _floats(rgb))).mean(axis=0)
    lift, gain = np.array(g["lift"], np.float64), np.array(g["gain"], np.float64)
    u = lift + v * (gain - lift)
    target = float((u * LUMA).sum())
    if wheel == "lift":
        if (v >= 1 - NEUTRAL_EDGE).any():
            raise ValueError("Pick something darker: Lift can't balance white.")
        out = (target - v * gain) / (1 - v)              # lift + v (gain - lift) = target
    else:
        if (v <= NEUTRAL_EDGE).any():
            raise ValueError("Pick something brighter: Gain can't balance black.")
        out = (target - lift * (1 - v)) / v
    lo, hi = WHEELS[wheel][2]
    if (out < lo).any() or (out > hi).any():
        raise ValueError(f"That colour is too far from grey for the {wheel.title()} wheel to balance.")
    return {wheel: tuple(round(float(x), 4) for x in out)}
