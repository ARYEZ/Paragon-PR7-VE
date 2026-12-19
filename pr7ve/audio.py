"""The AUDIO page's sound, worked out without Qt: what MLT filters a clip, a track and the MAIN bus get, the EQ curve
the page draws, and loudness.

PR7-Z's rule holds here too: no audio processing of our own. Everything you hear (and render) is MLT's and its
modules':

- a clip's level, fades and volume points: MLT's `volume` filter with its `level` keyframed in dB (`clip_level`);
- a track's EQ: SoX through MLT's `sox` filter, one effect per filter (`eq_effects`): `highpass`, `bass` (band 1, a
  low shelf), `equalizer` (bands 2 and 3, bells), `treble` (band 4, a high shelf). SoX's filters are biquads from
  Robert Bristow-Johnson's Audio EQ Cookbook and act at once (no delay, so picture and sound stay together; FFmpeg's
  biquads do nothing inside MLT 7.22, its firequalizer delays the sound). `eq_response` uses the same formulas, so
  the curve on the page is the sound;
- the compressor: FFmpeg's `acompressor` (`compressor`), the MAIN limiter FFmpeg's `alimiter` (`limiter`; it looks
  5 ms ahead, so MAIN is 5 ms late, as any look-ahead limiter is);
- loudness: MLT's `loudness_meter` (libebur128: ITU-R BS.1770 / EBU R128), read live by the player and by `measure`.
"""
from __future__ import annotations

import math
import threading

from .project import SOUND

RATE = 48000
FLOOR_DB = -90.0                   # "silent" for the volume filter (a fade's first frame)
BANDS = (1, 2, 3, 4)
BAND_KIND = {1: "low shelf", 2: "bell", 3: "bell", 4: "high shelf"}
TARGETS = [("YOUTUBE", -14.0), ("EBU R128", -23.0), ("PODCAST", -16.0)]
LOUDNESS_KEYS = ("program", "shortterm", "momentary", "range", "true_peak", "max_true_peak")


def db(x: float) -> float:
    return 20 * math.log10(x) if x > 0 else -math.inf


def lin(d: float) -> float:
    return 10 ** (d / 20)


# ---------------------------------------------------------------------- a clip's level
def base_db(clip, f: float) -> float:
    """The clip's level at frame f (from its start) without the fades: its volume, or its points when it has any
    (straight lines in dB between them, the first / last held before / after)."""
    pts = clip.get("points") or ()
    if not pts:
        return float(clip.get("volume"))
    pts = sorted(pts)
    if f <= pts[0][0]:
        return float(pts[0][1])
    for (f0, v0), (f1, v1) in zip(pts, pts[1:]):
        if f <= f1:
            return v0 + (v1 - v0) * (f - f0) / max(1e-9, f1 - f0)
    return float(pts[-1][1])


FADE_BEND = 4.0                     # a fade curve of +-1 raises the straight line to the power 4 ** -+1


def fade_shape(x: float, curve: float = 0.0) -> float:
    """A fade's factor at x (0 = silent / clear end, 1 = full): a straight line bent by `curve` (-1 .. 1, Resolve's
    fade handle bend): positive rises fast and levels off, negative starts slowly. The two ends never move."""
    x = max(0.0, min(1.0, x))
    c = max(-1.0, min(1.0, float(curve or 0.0)))
    return x if abs(c) < 1e-6 else x ** (FADE_BEND ** -c)


def fade_factor(clip, f: float) -> float:
    """The fades' amplitude factor at frame f: a straight line in amplitude (Resolve's default fade) bent by the
    clip's fade curves, 0 at the clip's first frame for a fade in and at its last frame for a fade out."""
    k = 1.0
    fi, fo = int(clip.get("fade_in")), int(clip.get("fade_out"))
    if fi and f < fi:
        k *= fade_shape(f / fi, clip.get("fade_in_curve") or 0.0)
    if fo and f > clip.frames - 1 - fo:
        k *= fade_shape((clip.frames - 1 - f) / fo, clip.get("fade_out_curve") or 0.0)
    return k


def level_at(clip, f: float) -> float:
    """What the volume filter plays at frame f: the line plus the fades, in dB (FLOOR_DB for silence)."""
    k = fade_factor(clip, f)
    return max(FLOOR_DB, base_db(clip, f) + db(k)) if k > 0 else FLOOR_DB


def clip_level(clip, head: int = 0) -> str | None:
    """The volume filter's `level` for a clip, or None when it plays as it is. `head`: frames of the clip's media
    before its start in its playlist (a dissolve's handle): keyframes are counted from the playlist's start.
    MLT draws straight lines in dB between keyframes: the volume points need no more, a fade gets one per frame."""
    fi, fo, pts = int(clip.get("fade_in")), int(clip.get("fade_out")), clip.get("points") or ()
    if not fi and not fo and not pts:
        v = float(clip.get("volume"))
        return None if v == SOUND["volume"] else f"{v:g}"
    n = clip.frames
    keys = {0, n - 1}
    keys.update(int(f) for f, _ in pts if 0 <= f < n)
    keys.update(range(0, min(fi + 1, n)))
    keys.update(range(max(0, n - 1 - fo), n))
    return ";".join(f"{f + head}={level_at(clip, f):.3f}" for f in sorted(keys))


# ---------------------------------------------------------------------- a track's EQ
def _band(obj, prefix: str, b: int, k: str) -> float:
    if prefix == "ceq" and k == "q":                  # a clip's EQ keeps the standard widths
        from .project import CLIP_EQ_Q
        return CLIP_EQ_Q[b]
    return float(obj.get(f"{prefix}{b}_{k}"))


PITCH_SEMI = 24                                      # Resolve's Pitch range: two octaves either way, cents +/- 100


def pitch_scale(clip) -> float:
    """The clip's Pitch as a frequency ratio for MLT's rbpitch: 2 ^ ((semitones + cents / 100) / 12); semitones are
    whole (as Resolve's), both clamped. 1.0 = untouched (no filter added)."""
    semi = max(-PITCH_SEMI, min(PITCH_SEMI, round(float(clip.get("pitch_semi") or 0))))
    cents = max(-100.0, min(100.0, float(clip.get("pitch_cents") or 0)))
    if not semi and abs(cents) < 0.5:
        return 1.0
    return 2 ** ((semi + cents / 100) / 12)


def eq_effects(track, prefix: str = "eq") -> list[str]:
    """SoX effects for a track's EQ (or a clip's: prefix "ceq", always on), in order (high-pass first); flat bands
    are left out."""
    if prefix == "eq" and not track.get("eq_on"):
        return []
    out = []
    hp = float(track.get(f"{prefix}_hp"))
    if hp > 0:
        out.append(f"highpass {hp:g} 0.707q")
    for b in BANDS:
        f, g, q = (_band(track, prefix, b, k) for k in ("freq", "gain", "q"))
        if abs(g) < 0.01:
            continue
        if b == 1:
            out.append(f"bass {g:g} {f:g} {q:g}q")
        elif b == 4:
            out.append(f"treble {g:g} {f:g} {q:g}q")
        else:
            out.append(f"equalizer {f:g} {q:g}q {g:g}")
    return out


def _biquad(kind: str, f0: float, gain: float, q: float, rate: int = RATE):
    """The Audio EQ Cookbook's coefficients (b0, b1, b2, a0, a1, a2), as SoX makes them."""
    w = 2 * math.pi * min(f0, rate * 0.49) / rate
    cw, sw = math.cos(w), math.sin(w)
    alpha = sw / (2 * q)
    if kind == "highpass":
        return (1 + cw) / 2, -(1 + cw), (1 + cw) / 2, 1 + alpha, -2 * cw, 1 - alpha
    a = 10 ** (gain / 40)
    if kind == "bell":
        return 1 + alpha * a, -2 * cw, 1 - alpha * a, 1 + alpha / a, -2 * cw, 1 - alpha / a
    s = 2 * math.sqrt(a) * alpha
    if kind == "low shelf":
        return (a * ((a + 1) - (a - 1) * cw + s), 2 * a * ((a - 1) - (a + 1) * cw), a * ((a + 1) - (a - 1) * cw - s),
                (a + 1) + (a - 1) * cw + s, -2 * ((a - 1) + (a + 1) * cw), (a + 1) + (a - 1) * cw - s)
    return (a * ((a + 1) + (a - 1) * cw + s), -2 * a * ((a - 1) + (a + 1) * cw), a * ((a + 1) + (a - 1) * cw - s),
            (a + 1) - (a - 1) * cw + s, 2 * ((a - 1) - (a + 1) * cw), (a + 1) - (a - 1) * cw - s)


def _magnitude_db(c, freq: float, rate: int = RATE) -> float:
    b0, b1, b2, a0, a1, a2 = c
    w = 2 * math.pi * freq / rate
    z1, z2 = complex(math.cos(w), -math.sin(w)), complex(math.cos(2 * w), -math.sin(2 * w))
    h = (b0 + b1 * z1 + b2 * z2) / (a0 + a1 * z1 + a2 * z2)
    return 20 * math.log10(max(abs(h), 1e-12))


def eq_filters(track, prefix: str = "eq") -> list:
    """(kind, frequency, gain, q) of every EQ section the track (or clip, prefix "ceq") plays (as `eq_effects`)."""
    if prefix == "eq" and not track.get("eq_on"):
        return []
    out = []
    hp = float(track.get(f"{prefix}_hp"))
    if hp > 0:
        out.append(("highpass", hp, 0.0, 0.707))
    for b in BANDS:
        f, g, q = (_band(track, prefix, b, k) for k in ("freq", "gain", "q"))
        if abs(g) >= 0.01:
            out.append((BAND_KIND[b], f, g, q))
    return out


def eq_response(track, freqs, prefix: str = "eq") -> list[float]:
    """The EQ's gain in dB at each frequency: the sum of its sections' responses (they run one after another)."""
    secs = [_biquad(k, f, g, q) for k, f, g, q in eq_filters(track, prefix)]
    return [sum(_magnitude_db(c, fr) for c in secs) for fr in freqs]


def band_response(track, band: int, freqs) -> list[float]:
    """One band on its own (the page shades it under the puck being dragged)."""
    f, g, q = (float(track.get(f"eq{band}_{k}")) for k in ("freq", "gain", "q"))
    c = _biquad(BAND_KIND[band], f, g, q)
    return [_magnitude_db(c, fr) for fr in freqs]


# ---------------------------------------------------------------------- dynamics
def compressor(track) -> dict | None:
    """acompressor's options for a track (None when off). Its knee stays FFmpeg's 2.8 dB."""
    if not track.get("comp_on"):
        return None
    return {"av.threshold": f"{max(lin(float(track.get('comp_threshold'))), 0.000976563):.6g}",
            "av.ratio": f"{min(20.0, max(1.0, float(track.get('comp_ratio')))):g}",
            "av.attack": f"{min(2000.0, max(0.01, float(track.get('comp_attack')))):g}",
            "av.release": f"{min(9000.0, max(0.01, float(track.get('comp_release')))):g}",
            "av.makeup": f"{min(64.0, max(1.0, lin(float(track.get('comp_makeup'))))):.6g}"}


def gain_reduction(track, level_db: float) -> float:
    """How many dB the compressor takes off a steady level (the static curve, for the page's meter and graph)."""
    if not track.get("comp_on") or level_db == -math.inf:
        return 0.0
    over = level_db - float(track.get("comp_threshold"))
    return over - over / float(track.get("comp_ratio")) if over > 0 else 0.0


def limiter(main_get) -> dict | None:
    """alimiter's options for MAIN (None when off). `level` 0: FFmpeg's limiter would otherwise turn the result up
    to the ceiling."""
    if not main_get("limiter"):
        return None
    return {"av.limit": f"{max(0.0625, min(1.0, lin(float(main_get('ceiling'))))):.6g}", "av.level": 0,
            "av.attack": 5, "av.release": 50}


# ---------------------------------------------------------------------- loudness
def read_loudness(meter) -> dict:
    """What MLT's loudness_meter has measured since its last reset (LUFS / LU / dBTP; None until it knows)."""
    out = {}
    for k in LOUDNESS_KEYS:
        v = meter[k]
        try:
            x = float(v)
            out[k] = None if math.isinf(x) or math.isnan(x) or x < -150 else x
        except (TypeError, ValueError):
            out[k] = None
    return out


def measure(project_dict: dict, progress=None, stop: threading.Event | None = None,
            first: int = 0, last: int | None = None) -> dict | None:
    """The timeline's loudness as it plays (MAIN after its fader and limiter), frames first..last (default: all),
    with an engine of its own: run it on a thread. None when stopped."""
    from . import build, mlt
    from .project import Project
    p = Project.from_dict(project_dict)
    eng = mlt.Engine(64, 36, tuple(p.fps))
    tl = build.Timeline(eng, p, meter=True)
    try:
        end = p.length - 1 if last is None else min(last, p.length - 1)
        n = max(0, end - first + 1)
        for i, k in enumerate(range(first, end + 1)):
            if stop is not None and stop.is_set():
                return None
            tl.producer.frame(k, picture=False, frequency=RATE, channels=2)
            if progress and i % 25 == 0:
                progress(i, n)
        return read_loudness(tl.loudness)
    finally:
        tl.close()
        for s in tl.sources.values():
            s.close()
        eng.close()


def normalize_gain(measured: float | None, target: float, fader: float) -> float | None:
    """MAIN's new fader for NORMALIZE: moved by the distance to the target, kept in the fader's range."""
    if measured is None:
        return None
    return max(-60.0, min(12.0, fader + (target - measured)))



# ---------------------------------------------------------------------- Normalize Audio Levels (clips)
NORMALIZE_TARGET = -9.0             # dBFS: Resolve's default sample peak target
NORMALIZE_MODES = {"independent": "Independent", "relative": "Relative"}
# Resolve's Normalization Mode: key -> (name, the target it starts at, its unit); "peak" measures the loudest sample,
# the others the integrated loudness (libebur128 through MLT's loudness_meter: ITU-R BS.1770, gated)
NORMALIZE_STANDARDS = {"peak": ("Sample Peak Program", NORMALIZE_TARGET, "dBFS"),
                       "bs1770": ("ITU-R BS.1770-4", -23.0, "LUFS"),
                       "ebu": ("EBU R128", -23.0, "LUFS"),
                       "atsc": ("ATSC A/85", -24.0, "LKFS")}
CLIP_DB = (-60.0, 12.0)             # the clip volume's range (the AUDIO page's drag, the inspector)
MEASURE_HEADROOM = 24.0             # dB: decoders give floats past full scale (AAC: +3 dB and more), and 16-bit
#                                     samples would clip them at 0 dBFS, so the sound is read this much quieter


def peak_db(engine, path: str, first: int, last: int, progress=None, stop=None):
    """(the loudest sample of a file's sound in frames first..last in dBFS (-inf when silent), the frame it's in,
    counted from `first`); None when stopped."""
    import array
    src = engine.media(path)
    try:
        src["video_index"] = -1
        src.attach(engine.filter("volume", level=f"{-MEASURE_HEADROOM:g}"))
        top, at = 0, 0
        for n in range(first, last + 1):
            if stop is not None and stop.is_set():
                return None
            data = array.array("h", src.sound(n, frequency=48000, channels=2).s16)
            here = max((abs(x) for x in data), default=0)
            if here > top:
                top, at = here, n - first
            if progress is not None:
                progress(n - first + 1, last - first + 1)
        return (db(top / 32768) + MEASURE_HEADROOM if top else -math.inf), at
    finally:
        src.close()


def loudness_db(engine, path: str, first: int, last: int, progress=None, stop=None):
    """(a file's integrated loudness in frames first..last in LUFS (-inf when silent or too short to gate), 0);
    shaped like `peak_db`'s answer so Normalize can use either. None when stopped."""
    src = engine.media(path)
    try:
        src["video_index"] = -1
        meter = engine.filter("loudness_meter", calc_range=0, calc_true_peak=0)
        src.attach(meter)
        for n in range(first, last + 1):
            if stop is not None and stop.is_set():
                return None
            src.sound(n, frequency=48000, channels=2)
            if progress is not None:
                progress(n - first + 1, last - first + 1)
        got = read_loudness(meter).get("program")
        return (-math.inf if got is None else got), 0
    finally:
        src.close()


def normalize_gains(peaks: dict, target: float = NORMALIZE_TARGET, mode: str = "independent") -> dict:
    """{clip id: peak dBFS} -> {clip id: clip volume in dB} so the peaks reach `target`: each clip its own
    ("independent") or one gain for all, the loudest reaching it ("relative"). Silent clips are left out; volumes are
    held to CLIP_DB."""
    heard = {i: p for i, p in peaks.items() if p is not None and p > -math.inf}
    if not heard:
        return {}
    if mode == "relative":
        gain = target - max(heard.values())
        wanted = {i: gain for i in heard}
    else:
        wanted = {i: target - p for i, p in heard.items()}
    return {i: round(max(CLIP_DB[0], min(CLIP_DB[1], g)), 2) for i, g in wanted.items()}


def normalized(clip, gain: float, at: int = 0) -> dict:
    """A clip's props with `gain` as its level. Its volume points (which replace the volume) move together so the
    line's level at frame `at` (where the peak is) becomes `gain`, keeping its shape."""
    out = {"volume": gain}
    pts = clip.get("points") or ()
    if pts:
        delta = gain - base_db(clip, at)
        out["points"] = tuple((f, round(max(CLIP_DB[0], min(CLIP_DB[1], v + delta)), 2)) for f, v in pts)
    return out
