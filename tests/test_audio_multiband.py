"""Fairlight's Multiband Compressor (0.221.0): the sound is split into low / mid / high bands at the two crossovers
and each band is compressed on its own, so a loud low tone comes down when the LOW band's threshold is low while a
loud high tone beside it isn't touched, and the other way round. Measured on what MLT really plays."""
import numpy as np
import pytest
from test_audio_fx import played, project, wav

from pr7ve import effects, fx


def peak(x):
    # the level as RMS: MLT hands the filter one frame at a time and each frame's first moments pass before the
    # attack acts, so the raw peak shows those clicks rather than the band's level
    return float(np.sqrt((x ** 2).mean()))


@pytest.fixture(scope="module")
def tones(tmp_path_factory):
    d = tmp_path_factory.mktemp("mb")
    return {"low": wav(d / "low.wav", -3, 3.0, 3.0, freq=100), "high": wav(d / "high.wav", -3, 3.0, 3.0, freq=6000)}


def run(eng, path, **params):
    p, clip = project(eng, path)
    if params:
        fx.change(p, clip.id, fx.add(p, clip.id, "multiband"), **params)
    return played(eng, p, 20, 50)


def test_each_band_on_its_own(eng, tones):
    low_squeezed = dict(low_threshold=-30.0, mid_threshold=0.0, high_threshold=0.0, ratio=8.0)
    high_squeezed = dict(low_threshold=0.0, mid_threshold=0.0, high_threshold=-30.0, ratio=8.0)
    dry_low, dry_high = peak(run(eng, tones["low"])), peak(run(eng, tones["high"]))
    assert peak(run(eng, tones["low"], **low_squeezed)) < dry_low * 0.2
    assert peak(run(eng, tones["high"], **low_squeezed)) > dry_high * 0.9
    assert peak(run(eng, tones["high"], **high_squeezed)) < dry_high * 0.2
    assert peak(run(eng, tones["low"], **high_squeezed)) > dry_low * 0.9


def test_listed_with_the_audio_effects():
    assert "multiband" in fx.AUDIO_EFFECTS and fx.is_audio("multiband")
    assert "fx.multiband" in effects.TABS["AUDIO FX"]
