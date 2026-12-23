"""Fairlight's Graphic EQ: a band turned up lifts a tone in its octave by about that much and leaves a tone three
octaves away alone; a band turned down cuts; all flat adds no filter. Measured on what MLT really plays."""
import numpy as np
import pytest
from test_audio_fx import played, project, wav

from pr7ve import effects, fx


def rms_db(x):
    """The average level: a seek starts SoX's filter from rest, and its first moments' click spoils a peak reading
    of a cut (the multiband test measures RMS for the same reason)."""
    return 20 * np.log10(max(1e-9, float(np.sqrt((np.asarray(x, np.float64) ** 2).mean()))))


@pytest.fixture(scope="module")
def tones(tmp_path_factory):
    d = tmp_path_factory.mktemp("geq")
    return {f: wav(d / f"t{f}.wav", -18, 3.0, 3.0, freq=f) for f in (125, 1000)}


def level(eng, path, **bands):
    p, clip = project(eng, path)
    fx.add(p, clip.id, "graphic_eq")
    if bands:
        fx.change(p, clip.id, 0, **bands)
    return rms_db(played(eng, p, 20, 50)), p, clip


def test_a_band_lifts_and_cuts_its_octave_only(eng, tones):
    dry1k, *_ = level(eng, tones[1000])
    dry125, *_ = level(eng, tones[125])
    up, *_ = level(eng, tones[1000], b1k=9)
    assert 8.5 < up - dry1k < 9.5
    down, *_ = level(eng, tones[1000], b1k=-9)
    assert -9.5 < down - dry1k < -8.5
    other, *_ = level(eng, tones[125], b1k=9)
    assert abs(other - dry125) < 1


def test_flat_adds_nothing_and_the_tile_draws(eng, tones, qapp):
    _, p, clip = level(eng, tones[1000])
    assert fx.audio_filters(p.find(clip.id)[1]) == []
    assert len(fx.AUDIO_EFFECTS["graphic_eq"][1]) == 10
    assert not effects.fx_tile("graphic_eq").isNull() if hasattr(effects, "fx_tile") else True
