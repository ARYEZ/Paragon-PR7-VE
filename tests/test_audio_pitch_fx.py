"""Fairlight's Pitch effect (0.340.0): semitones and cents move a clip's or a whole track's pitch and keep its
length, measured on what MLT really plays."""
import numpy as np
import pytest

from pr7ve import fx
from test_audio_fx import RATE, played, project, wav


def peak_hz(x):
    s = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    return np.argmax(s) * RATE / len(x)


@pytest.fixture(scope="module")
def tone(tmp_path_factory):
    return wav(tmp_path_factory.mktemp("pfx") / "a440.wav", -12, 3.0, 3.0, 440)


def test_scale_and_left_out_when_untouched():
    assert fx.pitch_fx_scale({"semitones": 0, "cents": 0}) == 1.0
    assert fx.pitch_fx_scale({"semitones": 12, "cents": 0}) == pytest.approx(2.0)
    assert fx.pitch_fx_scale({"semitones": 99, "cents": 0}) == pytest.approx(4.0)       # two octaves at most

    class C:
        props = {"fx": [{"kind": "pitch", "on": True, "semitones": 0.0, "cents": 0.0}]}
    assert fx.audio_filters(C()) == []
    assert "pitch" in fx.AUDIO_ORDER and fx.is_audio("pitch")


@pytest.mark.parametrize("semi,cents", [(7, 0), (-12, 0), (0, 50)])
def test_clip_pitch_effect(eng, tone, semi, cents):
    p, clip = project(eng, tone)
    fx.change(p, clip.id, fx.add(p, clip.id, "pitch"), semitones=semi, cents=cents)
    x = played(eng, p, 10, 60)
    assert peak_hz(x) == pytest.approx(440 * 2 ** ((semi + cents / 100) / 12), abs=6)
    assert p.length == 75 and np.abs(x).max() > 0.1


def test_track_pitch_effect(eng, tone):
    p, clip = project(eng, tone)
    track = next(t for t in p.audio_tracks() if t.clips)
    fx.change(p, track.id, fx.add(p, track.id, "pitch"), semitones=12)
    x = played(eng, p, 10, 60)
    assert peak_hz(x) == pytest.approx(880, abs=6)
