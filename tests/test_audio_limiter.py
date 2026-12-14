"""Fairlight's Limiter as a clip / track effect (0.197.0): peaks never pass the ceiling, input gain makes a quiet
clip louder up to it, and the effect is listed in the AUDIO FX tab. Measured on what MLT really plays."""
import numpy as np
import pytest
from test_audio_fx import played, project, wav

from pr7ve import effects, fx


def peak_db(x):
    return 20 * np.log10(max(1e-9, float(np.abs(x).max())))


@pytest.fixture(scope="module")
def tone(tmp_path_factory):
    return wav(tmp_path_factory.mktemp("lim") / "t.wav", -6, 3.0, 3.0, freq=440)


def run(eng, path, **params):
    p, clip = project(eng, path)
    if params is not None:
        fx.add(p, clip.id, "limiter")
        fx.change(p, clip.id, 0, **params)
    return played(eng, p, 20, 50)


def test_peaks_stay_under_the_ceiling(eng, tone):
    p, _ = project(eng, tone)
    dry = peak_db(played(eng, p, 20, 50))
    assert -8 < dry < -4
    held = peak_db(run(eng, tone, ceiling=-12))
    assert held < -11 and held > -14                    # at the ceiling, not far under it


def test_input_gain_brings_it_up_to_the_ceiling(eng, tone):
    loud = peak_db(run(eng, tone, ceiling=-1, gain=18))
    assert -2.5 < loud < -0.5                            # 12 dB over the ceiling: held there


def test_listed_with_the_audio_effects():
    assert "limiter" in fx.AUDIO_EFFECTS and fx.is_audio("limiter")
    assert "fx.limiter" in effects.TABS["AUDIO FX"]
