"""The Inspector's Pitch (Resolve's Audio > Pitch): semitones and cents move the sound's pitch and keep its length,
measured on what MLT really plays."""
import numpy as np
import pytest

from pr7ve import audio, edits
from test_audio_fx import RATE, played, project, wav


def peak_hz(x):
    s = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    return np.argmax(s) * RATE / len(x)


@pytest.fixture(scope="module")
def tone(tmp_path_factory):
    return wav(tmp_path_factory.mktemp("pitch") / "a440.wav", -12, 3.0, 3.0, 440)


def test_scale():
    class C(dict):
        def get(self, k, d=None):
            return dict.get(self, k, d)
    assert audio.pitch_scale(C()) == 1.0
    assert audio.pitch_scale(C(pitch_semi=12)) == pytest.approx(2.0)
    assert audio.pitch_scale(C(pitch_semi=99)) == pytest.approx(4.0)          # clamped at two octaves
    assert audio.pitch_scale(C(pitch_semi=0, pitch_cents=100)) == pytest.approx(2 ** (1 / 12))


@pytest.mark.parametrize("semi,cents", [(0, 0), (12, 0), (-12, 0), (1, 0), (0, 50)])
def test_played_pitch(eng, tone, semi, cents):
    p, clip = project(eng, tone, pitch_semi=semi, pitch_cents=cents)
    x = played(eng, p, 10, 60)
    want = 440 * 2 ** ((semi + cents / 100) / 12)
    assert peak_hz(x) == pytest.approx(want, abs=6)
    assert p.length == 75                                          # the clip keeps its length
    assert np.abs(x).max() > 0.1                                  # still sounding


def test_paste_attributes_carries_pitch(eng, tone):
    p, clip = project(eng, tone, pitch_semi=5, pitch_cents=-20)
    assert "pitch_shift" in edits.GROUPS
    assert edits.GROUPS["pitch_shift"][2] == ("pitch_semi", "pitch_cents")


from test_color import win  # noqa: E402,F401  (fixture)


def test_inspector_knob(qapp, win):
    win.append_media("m1")
    a = next(cl for t in win.project.audio_tracks() for cl in t.clips)
    win.tl.selected = {a.id}
    win._rebuild()
    knob = win.inspector.knobs[("audio", "pitch_semi")]
    knob.begin.emit()
    knob.change.emit(7.0)
    a = win.project.find(a.id)[1]
    assert a.get("pitch_semi") == 7.0 and "keys" not in a.props
    win.undo()
    assert win.project.find(a.id)[1].get("pitch_semi") == 0.0
