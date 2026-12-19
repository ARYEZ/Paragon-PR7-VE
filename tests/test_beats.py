"""Beat detection (0.284.0), Resolve 19's beat markers: a click track's beats found from the sound MLT decodes, and
marked on the clip (and its linked picture) at the right timeline frames."""
import wave

import numpy as np
import pytest
from test_window import win  # noqa: F401  (the window fixture)

from pr7ve import beats, build, clipmarkers
from pr7ve.project import EditError


def clicks(bpm, secs, start=0.25, rate=16000, seed=0):
    rng = np.random.default_rng(seed)
    x = rng.normal(0, 0.01, int(rate * secs))
    t = start
    while t < secs:
        i = int(t * rate)
        n = min(int(rate * 0.025), len(x) - i)
        x[i:i + n] += rng.normal(0, 0.5, n) * np.exp(-np.arange(n) / (rate * 0.005))
        t += 60 / bpm
    return x.astype(np.float32)


def write(path, x, rate=48000):
    up = np.interp(np.arange(int(len(x) * rate / 16000)) * 16000 / rate, np.arange(len(x)), x)
    data = np.repeat((np.clip(up, -1, 1) * 32767).astype("<i2")[:, None], 2, axis=1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(data.tobytes())
    return str(path)


@pytest.mark.parametrize("bpm", [90, 120, 140])
def test_tempo_and_beats(bpm):
    got, times = beats.detect(clicks(bpm, 10))
    want = np.arange(0.25, 10, 60 / bpm)
    assert abs(got - bpm) < 2
    assert len(times) == len(want)
    assert max(min(abs(t - w) for w in want) for t in times) < 0.03


def test_refusals():
    with pytest.raises(EditError):
        beats.detect(clicks(120, 2))                       # too short
    with pytest.raises(EditError):
        beats.detect(np.zeros(16000 * 6, np.float32))     # silence


def test_frames():
    assert beats.frames([0.0, 0.5, 0.51, 9.9], 25, 100, 50) == [100, 112, 113]


def test_beats_marked_on_the_clip(win, tmp_path):  # noqa: F811
    win.sync = True                                         # the job inline
    path = write(tmp_path / "music.wav", clicks(120, 8))
    m = win.project.add_media(path, build.probe(win.engine, path))
    win.append_media(m.id)
    win.append_media(m.id)                                  # the second copy starts later on the timeline
    a = sorted(win.project.track("a1").clips, key=lambda c: c.start)[1]
    win.edit(lambda p: p.trim(a.id, "in", 25), "trim")      # it shows the file from 1 s on
    a = sorted(win.project.track("a1").clips, key=lambda c: c.start)[1]
    win.tl.selected = {a.id}
    win.detect_beats()
    bpm, n = win.beats_found
    assert abs(bpm - 120) < 2 and n >= 12
    rate = win.project.rate
    shown = [f for f, mk in clipmarkers.shown(win.project.track("a1").clips[1]) if mk["name"].startswith("Beat")]
    file_beats = np.arange(0.25, 8, 0.5)                   # where the clicks are in the file
    for f in shown:                                         # each marker on a click (file time = timeline - start + 1 s)
        t = (f - a.start) / rate + a.src_in / rate
        assert min(abs(t - w) for w in file_beats) <= 1.0 / rate + 0.03
    win.detect_beats()                                      # again: replaced, not doubled
    again = [f for f, mk in clipmarkers.shown(win.project.track("a1").clips[1]) if mk["name"].startswith("Beat")]
    assert again == shown
    win.undo()
    win.undo()
    assert not any(mk["name"].startswith("Beat") for c in win.project.track("a1").clips
                   for _f, mk in clipmarkers.shown(c))
