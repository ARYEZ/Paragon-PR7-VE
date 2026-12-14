"""Stereo Width (0.159.0, Fairlight FX): FFmpeg's extrastereo on what MLT plays. A tone on the left only: 0 % folds it
into the middle (half on each side), 100 % leaves it alone (no filter), 200 % pushes it wider (the right side
plays the difference upside down)."""
import wave

import numpy as np
import pytest

from pr7ve import build, effects, fx
from pr7ve.project import Project

RATE = 48000


@pytest.fixture(scope="module")
def left_only(tmp_path_factory):
    path = tmp_path_factory.mktemp("width") / "left.wav"
    t = np.arange(RATE * 2) / RATE
    x = np.stack([np.sin(2 * np.pi * 500 * t) * 0.5, np.zeros_like(t)], 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    return str(path)


def peaks(eng, path, width=None):
    p = Project(320, 180)
    m = p.add_media(path, build.probe(eng, path))
    p.place(m.id, None, "a1", 0)
    clip = next(c for t in p.audio_tracks() for c in t.clips)
    if width is not None:
        fx.add(p, clip.id, "width")
        fx.change(p, clip.id, 0, width=width)
    tl = build.Timeline(eng, p)
    x = np.concatenate([np.frombuffer(tl.producer.sound(k).s16, np.int16).reshape(-1, 2) for k in range(10, 30)])
    tl.close()
    return np.abs(x / 32768).max(0), x


def test_width_folds_and_widens(eng, left_only):
    dry, _ = peaks(eng, left_only)
    assert dry[0] > 0.45 and dry[1] < 0.01
    mono, x = peaks(eng, left_only, 0)
    assert abs(mono[0] - 0.25) < 0.02 and abs(mono[1] - 0.25) < 0.02
    assert np.abs(x[:, 0].astype(int) - x[:, 1]).max() < 40          # both sides the same: mono
    wide, x = peaks(eng, left_only, 200)
    assert abs(wide[0] - 0.75) < 0.03 and abs(wide[1] - 0.25) < 0.03
    assert np.corrcoef(x[:, 0], x[:, 1])[0, 1] < -0.9                  # the right side upside down


def test_hundred_percent_adds_nothing():
    clip = type("C", (), {"props": {"fx": [fx.new("width")]}})()
    assert fx.audio_filters(clip) == []
    assert "width" in fx.AUDIO_ORDER and effects.audio_picture  # the AUDIO FX tab lists it
