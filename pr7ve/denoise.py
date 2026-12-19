"""Fairlight's Noise Reduction and Voice Isolation as a processing step (no Qt).

FFmpeg's spectral denoisers (afftdn, anlmdn) can't run inside MLT's FFmpeg filter here: MLT rejects their sample format.
SoX's noisered can, but it crashes the whole program on an internal check. So the cleaning is done here, in numpy, on
the clip's own sound, and written as a new WAV that the clip then plays (the original file is never changed; Undo
puts it back, and so does Clip > Decompose to Original).

How it cleans (spectral gating, the method of most noise reducers):
  1. the sound is cut into overlapping windows and turned into frequencies (STFT, Hann window, 75 % overlap);
  2. the noise's own spectrum is learned from the quietest tenth of the windows (where nobody speaks);
  3. each frequency in each window is turned down by up to Reduction where it isn't clearly above that noise
     (a soft mask, smoothed across time and frequency so it doesn't warble);
  4. Voice Isolation also turns down everything outside a voice's range (VOICE_LOW..VOICE_HIGH Hz) by up to Reduction,
     more as Amount rises;
  5. the windows are put back together (overlap-add), so what's kept is the original sound, not a copy of it."""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

RATE = 48000
N, HOP = 2048, 512                 # window and step (samples): 43 ms windows, 75 % overlap
QUIET_SHARE = 0.1                  # the quietest tenth of the windows is taken as the noise
OVER = 1.6                         # how far above the noise a frequency must be to be kept whole
VOICE_LOW, VOICE_HIGH = 90.0, 8000.0
CHUNK = 256                        # windows handled at once (memory stays small on long clips)


def _windows(x: np.ndarray) -> int:
    return max(1, 1 + (len(x) - N + HOP - 1) // HOP) if len(x) > N else 1


def _spectra(x: np.ndarray, first: int, count: int) -> np.ndarray:
    """Windows first..first+count of x (padded with silence) as complex spectra (count, N // 2 + 1)."""
    win = np.hanning(N).astype(np.float32)
    starts = (first + np.arange(count)) * HOP
    idx = starts[:, None] + np.arange(N)[None, :]
    xp = np.concatenate([x, np.zeros(N, np.float32)])
    return np.fft.rfft(xp[np.minimum(idx, len(xp) - 1)] * win, axis=1)


def noise_profile(x: np.ndarray) -> np.ndarray:
    """The noise's magnitude per frequency: the median over the quietest QUIET_SHARE of the windows."""
    total = _windows(x)
    step = max(1, total // 2000)                     # a long clip: every so many windows is enough
    picks = np.arange(0, total, step)
    mags = np.concatenate([np.abs(_spectra(x, int(f), 1)) for f in picks])
    energy = (mags ** 2).sum(1)
    quiet = mags[np.argsort(energy)[:max(1, int(len(mags) * QUIET_SHARE))]]
    return np.median(quiet, axis=0)


def _smooth(g: np.ndarray) -> np.ndarray:
    """A 3 x 5 average over (time, frequency): no musical noise from single cells flickering."""
    p = np.pad(g, ((1, 1), (2, 2)), mode="edge")
    out = np.zeros_like(g)
    for dt in range(3):
        for df in range(5):
            out += p[dt:dt + g.shape[0], df:df + g.shape[1]]
    return out / 15


def band_gain(isolate: float, floor: float) -> np.ndarray:
    """Voice Isolation's gain per frequency: 1 inside a voice's range, down to floor ** isolate outside, with a
    half-octave slope at each end."""
    f = np.fft.rfftfreq(N, 1 / RATE)
    lo = np.clip(np.log2(np.maximum(f, 1) / VOICE_LOW) * 2 + 1, 0, 1)
    hi = np.clip(1 - np.log2(np.maximum(f, 1) / VOICE_HIGH) * 2, 0, 1)
    inside = np.minimum(lo, hi)
    out = floor ** isolate
    return (out + (1 - out) * inside).astype(np.float32)


def clean(x: np.ndarray, reduction_db: float, isolate: float = 0.0, profile: np.ndarray | None = None,
          progress=None, stop=None) -> np.ndarray | None:
    """One channel cleaned (float32, the same length); None when stopped. `isolate` 0..1 = Voice Isolation's share."""
    x = np.asarray(x, np.float32)
    if reduction_db <= 0 or len(x) == 0:
        return x.copy()
    floor = 10 ** (-reduction_db / 20)
    noise = noise_profile(x) if profile is None else profile
    band = band_gain(isolate, floor) if isolate > 0 else None
    win = np.hanning(N).astype(np.float32)
    total = _windows(x)
    out = np.zeros(len(x) + N, np.float32)
    norm = np.zeros(len(x) + N, np.float32)
    for first in range(0, total, CHUNK):
        if stop is not None and stop.is_set():
            return None
        count = min(CHUNK, total - first)
        spec = _spectra(x, first, count)
        mag = np.abs(spec)
        gain = np.clip(1 - OVER * noise[None, :] / np.maximum(mag, 1e-12), 0, 1)
        gain = floor + (1 - floor) * _smooth(gain)
        if band is not None:
            gain = gain * band[None, :]
        frames = np.fft.irfft(spec * gain, n=N, axis=1).astype(np.float32) * win
        for k in range(count):
            s = (first + k) * HOP
            out[s:s + N] += frames[k]
            norm[s:s + N] += win * win
        if progress is not None:
            progress(first + count, total)
    return (out / np.maximum(norm, 1e-3))[:len(x)]


def clean_stereo(x: np.ndarray, reduction_db: float, isolate: float = 0.0, progress=None, stop=None):
    """(samples, 2) cleaned channel by channel with one noise profile (from both channels: the same noise)."""
    profile = noise_profile(x.mean(axis=1).astype(np.float32))
    chans = []
    for c in range(x.shape[1]):
        step = (lambda d, t, c=c: progress(c * t + d, t * x.shape[1])) if progress else None
        got = clean(x[:, c], reduction_db, isolate, profile, step, stop)
        if got is None:
            return None
        chans.append(got)
    return np.stack(chans, axis=1)


def read(engine, path: str, first: int, last: int, progress=None, stop=None) -> np.ndarray | None:
    """A file's sound in frames first..last as float32 (samples, 2) at RATE; None when stopped."""
    src = engine.media(path)
    try:
        src["video_index"] = -1
        parts = []
        for n in range(first, last + 1):
            if stop is not None and stop.is_set():
                return None
            parts.append(np.frombuffer(src.sound(n, frequency=RATE, channels=2).s16, np.int16).reshape(-1, 2))
            if progress is not None:
                progress(n - first + 1, last - first + 1)
        return (np.concatenate(parts) if parts else np.zeros((0, 2), np.int16)).astype(np.float32) / 32768
    finally:
        src.close()


def write_wav(path, x: np.ndarray) -> Path:
    """(samples, 2) float -> a 16-bit stereo WAV at RATE."""
    path = Path(path)
    data = (np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(data.tobytes())
    return path


def out_path(folder, name: str, isolate: bool) -> Path:
    """'<name> (noise reduced).wav' / '<name> (voice).wav' in folder, never over an existing file."""
    base = Path(folder) / f"{Path(name).stem} ({'voice' if isolate else 'noise reduced'})"
    path, n = base.with_suffix(".wav"), 2
    while path.exists():
        path = Path(f"{base} {n}.wav")
        n += 1
    return path


def swap(p, clip_id: str, media_id: str, frames: int) -> None:
    """Point an audio clip at its cleaned sound (written for exactly src_in..src_out); everything else it has stays
    (volume, EQ, effects, speed). What it played before goes in props["cleaned_from"]."""
    from .project import EditError
    t, c = p.find(clip_id)
    p._writable(t)
    if frames < c.src_out - c.src_in + 1:
        raise EditError("The cleaned sound is shorter than the clip: it wasn't swapped in.")
    before = {"media": c.media, "src_in": c.src_in, "src_out": c.src_out}
    shift = c.src_in
    c.media, c.src_in, c.src_out = media_id, 0, c.src_out - shift
    c.props = {**c.props, "cleaned_from": before}


def restore(p, clip_id: str) -> None:
    """Back to the sound the clip played before cleaning (trims made since are kept frame for frame)."""
    from .project import EditError
    t, c = p.find(clip_id)
    p._writable(t)
    was = c.props.get("cleaned_from")
    if not was:
        raise EditError("That clip's sound wasn't cleaned.")
    if was["media"] not in p.media:
        raise EditError("The original media isn't in the project any more.")
    shift = was["src_in"]
    c.media, c.src_in, c.src_out = was["media"], c.src_in + shift, c.src_out + shift
    c.props = {k: v for k, v in c.props.items() if k != "cleaned_from"}
