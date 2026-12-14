"""Fairlight's Vocal Channel (0.205.0): Low cut takes rumble away, Presence lifts 4 kHz, Warmth 200 Hz, Compression
holds loud sound down. Measured on what MLT really plays."""
import numpy as np
import pytest
from test_audio_fx import played, project, wav

from pr7ve import effects, fx


def peak_db(x):
    return 20 * np.log10(max(1e-9, float(np.abs(x).max())))


@pytest.fixture(scope="module")
def tones(tmp_path_factory):
    d = tmp_path_factory.mktemp("voc")
    return {f: wav(d / f"t{f}.wav", -12, 3.0, 3.0, freq=f) for f in (40, 200, 1000, 4000)}


def level(eng, path, **params):
    p, clip = project(eng, path)
    fx.add(p, clip.id, "vocal")
    fx.change(p, clip.id, 0, **params)
    return peak_db(played(eng, p, 20, 50))


def dry(eng, path):
    p, _ = project(eng, path)
    return peak_db(played(eng, p, 20, 50))


FLAT = dict(low_cut=20, warmth=0, presence=0, compress=0)


def test_low_cut_takes_rumble_away(eng, tones):
    assert level(eng, tones[40], **dict(FLAT, low_cut=150)) < dry(eng, tones[40]) - 9
    assert abs(level(eng, tones[1000], **dict(FLAT, low_cut=150)) - dry(eng, tones[1000])) < 1


def test_presence_and_warmth_lift_their_bands(eng, tones):
    assert 4 < level(eng, tones[4000], **dict(FLAT, presence=6)) - dry(eng, tones[4000]) < 7
    assert 4 < level(eng, tones[200], **dict(FLAT, warmth=6)) - dry(eng, tones[200]) < 7
    assert abs(level(eng, tones[1000], **dict(FLAT, presence=6)) - dry(eng, tones[1000])) < 2


def test_compression_holds_loud_sound_down(eng, tones):
    assert level(eng, tones[1000], **dict(FLAT, compress=100)) < dry(eng, tones[1000]) - 4


def test_listed():
    assert fx.is_audio("vocal") and "fx.vocal" in effects.TABS["AUDIO FX"]
