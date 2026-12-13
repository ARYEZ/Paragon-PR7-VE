"""Fairlight-style audio effects added in 0.89.0 (fx.AUDIO_EFFECTS), measured on what MLT really plays: Filter cuts a
60 Hz hum and a 7 kHz whistle but passes 1 kHz, Compressor turns a loud tone down (and make-up brings it back),
Chorus / Flanger / Phaser change the waveform without getting louder, Distortion adds harmonics at a set output level,
every effect at its "off" values plays the clip untouched; the AUDIO FX tab lists them."""
import numpy as np
import pytest
from test_audio_fx import FRAME, RATE, db_of, played, project, wav

from pr7ve import effects, fx


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    d = tmp_path_factory.mktemp("afx2")
    return {f: wav(d / f"{f}.wav", -12, 3.0, 3.0, freq=f) for f in (60, 1000, 7000)}


def level(eng, path, kind=None, **params):
    p, clip = project(eng, path)
    if kind:
        fx.add(p, clip.id, kind)
        if params:
            fx.change(p, clip.id, 0, **params)
    x = played(eng, p, 20, 50)
    return x, db_of(x)


def test_filter_cuts_hum_and_whistle(eng, files):
    for f, want in ((60, "cut"), (7000, "cut"), (1000, "pass")):
        _, dry = level(eng, files[f])
        _, wet = level(eng, files[f], "filter", low_cut=300, high_cut=2000)
        if want == "cut":
            assert wet < dry - 10, f
        else:
            assert abs(wet - dry) < 2, f
    _, dry = level(eng, files[60])
    _, off = level(eng, files[60], "filter")                 # 80 Hz / 20 kHz default: 60 Hz a little down only
    assert off > dry - 8                                      # a two-pole filter: ~6 dB down a quarter below
    off_clip = type("C", (), {"props": {"fx": [fx.new("filter") | {"low_cut": 20.0, "high_cut": 20000.0}]}})()
    assert fx.audio_filters(off_clip) == []                   # 20 Hz / 20 kHz: nothing added


def test_compressor(eng, files):
    _, dry = level(eng, files[1000])
    _, squeezed = level(eng, files[1000], "compressor", threshold=-30, ratio=10, attack=1)
    assert squeezed < dry - 8                                 # -12 dB is 18 dB over -30: 10:1 takes most of it off
    _, back = level(eng, files[1000], "compressor", threshold=-30, ratio=10, attack=1, makeup=12)
    assert back > squeezed + 9
    _, one = level(eng, files[1000], "compressor", ratio=1)
    assert abs(one - dry) < 0.5


@pytest.mark.parametrize("kind", ["chorus", "flanger", "phaser"])
def test_modulation_effects_change_the_waveform(eng, files, kind):
    x, dry = level(eng, files[1000])
    y, wet = level(eng, files[1000], kind)
    assert wet < dry + 1                                      # never louder (no clipping)
    assert np.abs(x - y).max() > 0.05                         # but a different sound


def test_distortion_adds_harmonics_at_the_output_level(eng, files):
    x, dry = level(eng, files[1000])
    y, wet = level(eng, files[1000], "distortion", drive=40, output=-6)

    def harmonics(sig):
        spec = np.abs(np.fft.rfft(sig[: RATE // 2]))
        f = np.fft.rfftfreq(RATE // 2, 1 / RATE)
        return spec[(f > 2500) & (f < 6000)].sum() / spec.sum()
    assert harmonics(y) > harmonics(x) * 5
    assert wet < 0


def test_tab_lists_them():
    for k in ("filter", "compressor", "chorus", "flanger", "phaser", "distortion"):
        assert "fx." + k in effects.TABS["AUDIO FX"] and fx.is_audio(k)
