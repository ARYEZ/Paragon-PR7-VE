"""Fairlight's Dialogue Processor (0.398.0): one effect made of the De-rumble filter, the De-Esser, the Expander and
the Compressor, each built exactly as that effect is and left out at 0. Measured (RMS) on what MLT really plays."""
import numpy as np
import pytest
from test_audio_fx import played, project, wav

from pr7ve import effects, fx


def rms_db(x):
    return 20 * np.log10(np.sqrt((x.astype(np.float64) ** 2).mean()) + 1e-12)


@pytest.fixture(scope="module")
def tones(tmp_path_factory):
    d = tmp_path_factory.mktemp("dlg")
    return {"rumble": wav(d / "r.wav", -20, 3.0, 3.0, freq=40), "voice": wav(d / "v.wav", -20, 3.0, 3.0, freq=440),
            "loud": wav(d / "l.wav", -6, 3.0, 3.0, freq=440), "quiet": wav(d / "q.wav", -60, 3.0, 3.0, freq=440)}


def change(eng, path, **params):
    p, clip = project(eng, path)
    dry = rms_db(played(eng, p, 20, 50))
    p, clip = project(eng, path)
    fx.add(p, clip.id, "dialogue")
    fx.change(p, clip.id, 0, **params)
    return rms_db(played(eng, p, 20, 50)) - dry


OFF = {"rumble": 20.0, "deess": 0.0, "expand": 0.0, "compress": 0.0, "makeup": 0.0}


def test_built_from_its_parts(eng, tones):
    p, clip = project(eng, tones["voice"])
    fx.add(p, clip.id, "dialogue")
    e = fx.of(clip)[0]
    parts = fx.dialogue_parts(e)
    assert [x["kind"] for x in parts] == ["filter", "deesser", "expander", "compressor"]
    want = [f for part in parts for f in fx.audio_filters(fx._One(clip, part))]
    assert fx.audio_filters(clip) == want and len(want) == 4
    fx.change(p, clip.id, 0, **OFF)
    assert fx.audio_filters(clip) == []
    assert "fx.dialogue" in effects.TABS["AUDIO FX"]


def test_rumble_goes_and_the_voice_stays(eng, tones):
    only = {**OFF, "rumble": 120.0}
    assert change(eng, tones["rumble"], **only) < -8
    assert abs(change(eng, tones["voice"], **only)) < 1.0


def test_quiet_room_noise_goes_down(eng, tones):
    got = change(eng, tones["quiet"], **{**OFF, "expand": 100.0})
    assert -14 < got < -6, got                  # the whole Range (12 dB), give or take compand's knee
    assert abs(change(eng, tones["voice"], **{**OFF, "expand": 100.0})) < 1.0


def test_loud_and_soft_come_closer(eng, tones):
    params = {**OFF, "compress": 100.0}
    loud, voice = change(eng, tones["loud"], **params), change(eng, tones["voice"], **params)
    assert loud < voice - 4                     # the louder line is turned down further
    lifted = change(eng, tones["voice"], **{**params, "makeup": 6.0})
    assert lifted == pytest.approx(voice + 6, abs=1.0)
