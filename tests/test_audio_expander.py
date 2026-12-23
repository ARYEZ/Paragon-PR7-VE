"""Fairlight's Expander (0.386.0): sound under the threshold is turned down Ratio times as fast, never by
more than Range; louder sound passes; ratio 1 leaves it out. Measured (RMS) on what MLT really plays, against
`fx.expander_out`."""
import numpy as np
import pytest
from test_audio_fx import played, project, wav

from pr7ve import effects, fx


def rms_db(x):
    return 20 * np.log10(np.sqrt((x.astype(np.float64) ** 2).mean()) + 1e-12)


@pytest.fixture(scope="module")
def tones(tmp_path_factory):
    d = tmp_path_factory.mktemp("exp")
    return {lvl: wav(d / f"t{-lvl}.wav", lvl, 3.0, 3.0, freq=440) for lvl in (-20, -40, -50)}


def drop(eng, path, **params):
    p, clip = project(eng, path)
    dry = rms_db(played(eng, p, 20, 50))
    p, clip = project(eng, path)
    fx.add(p, clip.id, "expander")
    fx.change(p, clip.id, 0, **params)
    return rms_db(played(eng, p, 20, 50)) - dry


@pytest.mark.parametrize("level, params", [(-20, {}), (-40, {"ratio": 2.0}), (-40, {"ratio": 3.0, "range": 40.0}),
                                           (-50, {"ratio": 2.0, "range": 20.0}), (-50, {"ratio": 2.0, "range": 8.0})])
def test_drops_as_the_curve_says(eng, tones, level, params):
    e = {**fx.new("expander"), "threshold": -30.0, **params}
    want = fx.expander_out(e, level) - level                       # the tone's peak level is what compand reads
    got = drop(eng, tones[level], threshold=-30.0, **params)
    # compand follows the waveform's peaks and rounds the knee: steeper ratios land up to ~2.3 dB further down
    assert got == pytest.approx(want, abs=2.5), (level, params, got, want)


def test_ratio_one_is_left_out_and_listed(eng, tones):
    p, clip = project(eng, tones[-40])
    fx.add(p, clip.id, "expander")
    fx.change(p, clip.id, 0, ratio=1.0)
    assert fx.audio_filters(clip) == []
    assert "expander" in fx.AUDIO_EFFECTS and fx.is_audio("expander")
    assert "fx.expander" in effects.TABS["AUDIO FX"]
