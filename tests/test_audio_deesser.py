"""Fairlight's De-Esser (0.280.0): only the sound above Frequency is compressed, so a loud high tone (a hiss, an s)
comes down while a loud voice-range tone beside it isn't touched. Measured on what MLT really plays."""
import pytest
from test_audio_fx import played, project, wav
from test_audio_multiband import peak

from pr7ve import effects, fx


@pytest.fixture(scope="module")
def tones(tmp_path_factory):
    d = tmp_path_factory.mktemp("ds")
    return {"voice": wav(d / "voice.wav", -3, 3.0, 3.0, freq=300), "hiss": wav(d / "hiss.wav", -3, 3.0, 3.0, freq=8000)}


def run(eng, path, **params):
    p, clip = project(eng, path)
    if params is not None:
        fx.change(p, clip.id, fx.add(p, clip.id, "deesser"), **params)
    return played(eng, p, 20, 50)


def test_only_the_high_band_comes_down(eng, tones):
    dry_voice, dry_hiss = (peak(played(eng, project(eng, tones[k])[0], 20, 50)) for k in ("voice", "hiss"))
    hard = dict(frequency=5000.0, threshold=-35.0, ratio=10.0)
    assert peak(run(eng, tones["hiss"], **hard)) < dry_hiss * 0.3
    assert peak(run(eng, tones["voice"], **hard)) > dry_voice * 0.9
    assert peak(run(eng, tones["hiss"], frequency=10000.0, threshold=-35.0, ratio=10.0)) > dry_hiss * 0.7  # split above 8 kHz: only the crossover slope


def test_neutral_settings_add_no_filter(eng, tones):
    p, clip = project(eng, tones["hiss"])
    fx.change(p, clip.id, fx.add(p, clip.id, "deesser"), ratio=1.0)
    assert fx.audio_filters(p.find(clip.id)[1]) == []
    assert "fx.deesser" in effects.TABS["AUDIO FX"] and fx.is_audio("deesser")
    assert fx.deesser_args(fx.of(p.find(clip.id)[1])[0] | {"ratio": 4.0}).count("|") == 1
