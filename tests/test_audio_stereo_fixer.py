"""Fairlight's Stereo Fixer (0.316.0): what each side plays (as is, swapped, left on both, right on both, mono) and either
side's polarity flipped. Measured on what MLT really plays: a 440 Hz left and a 1 kHz right channel."""
import wave

import numpy as np
import pytest
from test_audio_fx import RATE

from pr7ve import build, effects, fx
from pr7ve.project import Project


@pytest.fixture(scope="module")
def lr(tmp_path_factory):
    path = tmp_path_factory.mktemp("fixer") / "lr.wav"
    t = np.arange(RATE * 2) / RATE
    d = np.stack([np.sin(2 * np.pi * 440 * t), np.sin(2 * np.pi * 1000 * t)], 1) * 0.5
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((d * 32767).astype("<i2").tobytes())
    return str(path)


def play(eng, path, **params):
    p = Project(320, 180)
    m = p.add_media(path, build.probe(eng, path))
    p.place(m.id, None, "a1", 0)
    clip = next(c for t in p.audio_tracks() for c in t.clips)
    if params:
        fx.change(p, clip.id, fx.add(p, clip.id, "stereo_fixer"), **params)
    tl = build.Timeline(eng, p)
    x = np.concatenate([np.frombuffer(tl.producer.sound(k).s16, np.int16).reshape(-1, 2) for k in range(5, 20)])
    tl.close()
    return x / 32768


def share(x, hz):
    s = np.abs(np.fft.rfft(x))
    f = np.fft.rfftfreq(len(x), 1 / RATE)
    return float(s[np.abs(f - hz) < 10].max() / (s.max() + 1e-9))


def sides(x):
    return tuple(tuple(round(share(x[:, ch], hz)) for hz in (440, 1000)) for ch in (0, 1))


def test_channels(eng, lr):
    assert sides(play(eng, lr)) == ((1, 0), (0, 1))
    assert sides(play(eng, lr, mapping=1)) == ((0, 1), (1, 0))       # swapped
    assert sides(play(eng, lr, mapping=2)) == ((1, 0), (1, 0))       # left on both
    assert sides(play(eng, lr, mapping=3)) == ((0, 1), (0, 1))       # right on both
    mono = play(eng, lr, mapping=4)
    assert sides(mono) == ((1, 1), (1, 1)) and np.abs(mono[:, 0] - mono[:, 1]).max() < 1e-3


def test_polarity(eng, lr):
    dry = play(eng, lr)
    wet = play(eng, lr, invert_left=1)
    assert np.corrcoef(dry[:, 0], wet[:, 0])[0, 1] < -0.99           # the left side upside down
    assert np.corrcoef(dry[:, 1], wet[:, 1])[0, 1] > 0.99            # the right untouched


def test_left_out_when_it_changes_nothing():
    clip = type("C", (), {"props": {"fx": [fx.new("stereo_fixer")]}})()
    assert fx.audio_filters(clip) == []
    assert fx.stereo_fixer_exprs({**fx.new("stereo_fixer"), "mapping": 1, "invert_right": 1}) == "val(1)|-(val(0))"
    assert "stereo_fixer" in fx.AUDIO_EFFECTS and "fx.stereo_fixer" in effects.TABS["AUDIO FX"]
