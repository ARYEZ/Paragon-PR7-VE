"""Music beat detection (no Qt, no MLT), Resolve 19's beat markers: the beats of a music clip found from its sound
and marked on the clip. Onsets = spectral flux of 16 kHz mono samples (MLT decodes them: transcribe.read_sound),
tempo = the onset curve's strongest repetition between MIN_BPM and MAX_BPM (weighted towards PREFERRED_BPM so double
and half tempos don't win), beats = Ellis's dynamic programme (onsets kept close to that spacing)."""
from __future__ import annotations

import numpy as np

from .project import EditError, Project

RATE = 16000
HOP = 256                       # 16 ms between onset values
WINDOW = 1024
MIN_BPM, MAX_BPM, PREFERRED_BPM = 60.0, 200.0, 120.0
TIGHTNESS = 100.0               # how strongly the tracker keeps to the tempo (Ellis 2007)
MIN_SECONDS = 4.0               # less than this isn't enough music to find a tempo in
COLOR = "amber"                 # the markers' colour (markers.COLORS)


def onsets(samples: np.ndarray, rate: int = RATE) -> np.ndarray:
    """Onset strength per HOP: the summed rise of log magnitude per frequency band, mean-removed and scaled to 1."""
    x = np.asarray(samples, np.float32)
    if len(x) < WINDOW:
        return np.zeros(0, np.float32)
    n = 1 + (len(x) - WINDOW) // HOP
    idx = np.arange(WINDOW)[None, :] + HOP * np.arange(n)[:, None]
    frames = x[idx] * np.hanning(WINDOW).astype(np.float32)
    mag = np.log1p(1000 * np.abs(np.fft.rfft(frames, axis=1)))
    flux = np.maximum(0, np.diff(mag, axis=0)).sum(axis=1)
    flux = np.concatenate([[0.0], flux])
    flux -= np.convolve(flux, np.ones(16) / 16, mode="same")          # local mean off: steady sound isn't a beat
    flux = np.maximum(flux, 0)
    top = flux.max()
    return (flux / top).astype(np.float32) if top > 0 else flux.astype(np.float32)


def tempo(env: np.ndarray, rate: int = RATE) -> float:
    """Beats per minute: the autocorrelation lag of the onset curve, weighted by a log-normal around PREFERRED_BPM."""
    hop_s = HOP / rate
    lo, hi = int(60 / MAX_BPM / hop_s), int(np.ceil(60 / MIN_BPM / hop_s))
    if len(env) <= hi + 1:
        raise EditError("The clip is too short to find a tempo in.")
    e = env - env.mean()
    ac = np.correlate(e, e, mode="full")[len(e) - 1:]
    lags = np.arange(lo, hi + 1)
    bpm = 60 / (lags * hop_s)
    weight = np.exp(-0.5 * (np.log2(bpm / PREFERRED_BPM) / 1.0) ** 2)
    best = lags[int(np.argmax(ac[lo:hi + 1] * weight))]
    if 1 <= best < len(ac) - 1:                      # a parabola through the peak for a finer lag
        a, b, c = ac[best - 1], ac[best], ac[best + 1]
        d = (a - c) / (2 * (a - 2 * b + c)) if (a - 2 * b + c) != 0 else 0.0
        return float(60 / ((best + d) * hop_s))
    return float(60 / (best * hop_s))


def track(env: np.ndarray, bpm: float, rate: int = RATE) -> list[float]:
    """Beat times in seconds (Ellis's dynamic programme): each onset's best score with a predecessor about one beat
    earlier, the last strong one traced back."""
    hop_s = HOP / rate
    period = 60 / bpm / hop_s
    n = len(env)
    score = env.astype(np.float64).copy()
    back = np.full(n, -1)
    lo, hi = int(round(period / 2)), int(round(period * 2))
    for i in range(n):
        a, b = max(0, i - hi), i - lo
        if b <= a:
            continue
        prev = np.arange(a, b)
        cost = -TIGHTNESS * np.log((i - prev) / period) ** 2
        k = int(np.argmax(score[prev] + cost))
        score[i] = env[i] + score[prev][k] + cost[k]
        back[i] = prev[k]
    tail = score[max(0, n - int(period)):]          # the last beat: the best score within one beat of the end
    i = max(0, n - int(period)) + int(np.argmax(tail))
    beats = []
    while i >= 0:
        beats.append(i)
        i = back[i]
    return [(b * HOP + WINDOW / 2) / rate for b in reversed(beats)]


def detect(samples: np.ndarray, rate: int = RATE) -> tuple[float, list[float]]:
    """(beats per minute, beat times in seconds from the samples' start)."""
    if len(samples) < MIN_SECONDS * rate:
        raise EditError(f"Beat detection needs at least {MIN_SECONDS:g} seconds of music.")
    env = onsets(samples, rate)
    if env.max(initial=0) <= 0:
        raise EditError("There's no beat to find: the sound is silent or steady.")
    bpm = tempo(env, rate)
    return bpm, track(env, bpm, rate)


def frames(times: list[float], fps: float, first: int, count: int) -> list[int]:
    """Beat times (seconds from frame `first`) as frames first..first + count - 1, nearest, once each."""
    out = sorted({first + int(round(t * fps)) for t in times})
    return [f for f in out if first <= f < first + count]


def music_clip(p: Project, ids) -> object:
    """The chosen clip's sound (a chosen audio clip, else the sound linked to a chosen video clip)."""
    from . import silence
    clips = silence.sound_clips(p, ids)
    if not clips:
        raise EditError("Choose a music clip first: beat detection listens to its sound.")
    c = clips[0]
    m = p.media.get(c.media)
    if m is None or m.kind not in ("file", "subclip") or not m.audio:
        raise EditError("Beat detection works on clips of sound files.")
    if c.props.get("retime"):
        raise EditError("Beat detection can't work on a clip with a speed change.")
    return c


def file_range(p: Project, c) -> tuple[str, int, int]:
    """(path, first file frame, last file frame) the clip shows (a subclip's frames are its parent file's)."""
    m = p.media[c.media]
    off = m.sub_in if m.kind == "subclip" else 0
    path = p.media[m.parent].path if m.kind == "subclip" else m.path
    return path, off + c.src_in, off + c.src_out


def mark(p: Project, clip_id: str, beat_frames: list[int]) -> int:
    """Clip markers named Beat 1, Beat 2 ... at the timeline frames (on the clip and the clips linked to it);
    earlier beat markers on them are replaced. Returns how many beats were marked."""
    from . import clipmarkers
    t, c = p.find(clip_id)
    group = [c] + ([x for tr in p.tracks for x in tr.clips if x.link == c.link and x.id != c.id] if c.link else [])
    for x in group:                                  # earlier beats off (only ours: COLOR and the Beat name)
        kept = [m for m in clipmarkers.of(x) if not (m.get("color") == COLOR and str(m.get("name", "")).startswith("Beat "))]
        clipmarkers._store(x, kept)
    n = 0
    for i, f in enumerate(beat_frames, 1):
        if clipmarkers.add(p, [x.id for x in group], f, COLOR, f"Beat {i}"):
            n += 1
    return n
