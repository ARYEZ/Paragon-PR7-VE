"""Fairlight's Modulation as Vibrato (0.219.0): the pitch wavers, so a steady 440 Hz tone's energy spreads out of the
narrow band round 440 Hz (more with more Depth) while its loudness stays; Depth 0 adds no filter. Measured on what MLT
really plays."""
import numpy as np
import pytest
from test_audio_fx import played, project, wav

from pr7ve import effects, fx


def narrow(x):
    """The share of the sound's energy within 4 Hz of 440 Hz."""
    x = x[:, 0] if x.ndim > 1 else x
    s = np.abs(np.fft.rfft(x)) ** 2
    f = np.fft.rfftfreq(len(x), 1 / 48000)
    return float(s[(f > 436) & (f < 444)].sum() / s.sum())


def rms(x):
    return float(np.sqrt((x ** 2).mean()))


@pytest.fixture(scope="module")
def tone(tmp_path_factory):
    return wav(tmp_path_factory.mktemp("vib") / "t.wav", -6, 3.0, 3.0, freq=440)


def run(eng, path, **params):
    p, clip = project(eng, path)
    if params:
        fx.change(p, clip.id, fx.add(p, clip.id, "vibrato"), **params)
    return played(eng, p, 20, 50)


def test_pitch_wavers(eng, tone):
    dry = run(eng, tone)
    light = run(eng, tone, rate=6.0, depth=20.0)
    assert narrow(dry) > 0.9
    assert narrow(light) < 0.5
    assert abs(rms(light) / rms(dry) - 1) < 0.15            # the pitch moves, the loudness doesn't


def test_depth_zero_adds_nothing():
    clip = type("Clip", (), {"props": {"fx": [dict(fx.new("vibrato"), depth=0.0)]}, "kind": "audio"})()
    assert not [f for f in fx.audio_filters(clip) if "vibrato" in f[0]]


def test_listed_with_the_audio_effects():
    assert "vibrato" in fx.AUDIO_EFFECTS and fx.is_audio("vibrato")
    assert "fx.vibrato" in effects.TABS["AUDIO FX"]
