"""Fairlight's Ring Modulator (0.222.0): the sound times a sine at FREQUENCY, so a 1 kHz tone becomes the sum and
difference (700 Hz and 1.3 kHz at 300 Hz) with the tone itself gone; MIX keeps part of the dry sound. Measured on what
MLT really plays."""
import numpy as np
import pytest
from test_audio_fx import played, project, wav

from pr7ve import effects, fx


@pytest.fixture(scope="module")
def tone(tmp_path_factory):
    return wav(tmp_path_factory.mktemp("ring") / "t.wav", -6, 3.0, 3.0, freq=1000)


def share(x, hz):
    s = np.abs(np.fft.rfft(x))
    f = np.fft.rfftfreq(len(x), 1 / 48000)
    return float(s[np.abs(f - hz) < 15].max() / s.max())


def run(eng, path, **params):
    p, clip = project(eng, path)
    fx.change(p, clip.id, fx.add(p, clip.id, "ring"), **params)
    return played(eng, p, 20, 50)


def test_sum_and_difference_replace_the_tone(eng, tone):
    x = run(eng, tone, frequency=300.0, mix=100.0)
    assert share(x, 700) > 0.9 and share(x, 1300) > 0.9
    assert share(x, 1000) < 0.05


def test_mix_keeps_the_dry_tone(eng, tone):
    x = run(eng, tone, frequency=300.0, mix=50.0)
    assert share(x, 1000) > 0.9                    # the dry half: twice each sideband's height
    assert 0.3 < share(x, 700) < 0.7


def test_left_out_at_no_mix():
    clip = type("C", (), {"props": {"fx": [dict(fx.new("ring"), mix=0.0)]}})()
    assert fx.audio_filters(clip) == []


def test_listed_with_the_audio_effects():
    assert "ring" in fx.AUDIO_EFFECTS and "fx.ring" in effects.TABS["AUDIO FX"]
