"""Fairlight's Dialogue Leveler (0.204.0): a clip that is quiet, then loud, comes out at nearly one level; silence
isn't pulled up; Max boost / Max cut limit it; a track refuses it. Measured on what MLT really plays."""
import numpy as np
import pytest
import wave
from test_audio_fx import RATE, played, project

from pr7ve import effects, fx, leveler
from pr7ve.project import EditError


def peak_db(x):
    return 20 * np.log10(max(1e-9, float(np.abs(x).max())))


@pytest.fixture(scope="module")
def speech(tmp_path_factory):
    """3 s of a 440 Hz tone at -30 dBFS, 3 s at -6 dBFS, 2 s of silence."""
    path = tmp_path_factory.mktemp("lev") / "s.wav"
    t = np.arange(int(RATE * 3)) / RATE
    tone = np.sin(2 * np.pi * 440 * t)
    x = np.concatenate([tone * 10 ** (-30 / 20), tone * 10 ** (-6 / 20), np.zeros(RATE * 2)])
    data = np.repeat((x * 32767).astype("<i2")[:, None], 2, axis=1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(data.tobytes())
    return path


def levels(eng, path, **params):
    p, clip = project(eng, path)
    if params is not None:
        fx.add(p, clip.id, "leveler")
        if params:
            fx.change(p, clip.id, 0, **params)
    fps = p.rate
    q = lambda a, b: peak_db(played(eng, p, int(a * fps), int(b * fps)))
    return q(1.5, 2.5), q(4.5, 5.5), q(6.8, 7.6)


def test_quiet_and_loud_come_out_near_the_target(eng, speech):
    p, _ = project(eng, speech)
    dry = (peak_db(played(eng, p, 37, 62)), peak_db(played(eng, p, 112, 137)))
    assert -32 < dry[0] < -28 and -8 < dry[1] < -4
    quiet, loud, silence = levels(eng, speech, target=-18, boost=24, cut=24)
    assert -20 < quiet < -16 and -20 < loud < -16       # both at -18 (the peak reading: -18 dBFS peak tone)
    assert silence < -80                                # the silence stays silent


def test_boost_and_cut_limit_it(eng, speech):
    quiet, loud, _ = levels(eng, speech, target=-18, boost=6, cut=3)
    assert -25.5 < quiet < -22.5                        # -30 + 6
    assert -10.5 < loud < -7.5                          # -6 - 3


def test_the_gain_curve():
    e = fx.new("leveler")
    g = leveler.gains([-30.0] * 50 + [-6.0] * 50 + [leveler.FLOOR_DB] * 50, 25, dict(e, smooth=0))
    assert abs(g[20] - 12) < 1e-6 and abs(g[75] + 12) < 1e-6 and g[140] == 0
    assert leveler.level([0.0] * 10) is None
    assert leveler.level([1.0, 1.0, 2.0], head=5).startswith("5=1.000")


def test_tracks_refuse_it_and_it_is_listed(eng, speech):
    p, _ = project(eng, speech)
    with pytest.raises(EditError):
        fx.add(p, p.audio_tracks()[0].id, "leveler")
    assert fx.is_audio("leveler") and "fx.leveler" in effects.TABS["AUDIO FX"]
