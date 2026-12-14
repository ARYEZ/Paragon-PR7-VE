"""Fairlight's Soft Clipper as a clip / track effect (0.218.0): a loud tone is rounded off under the threshold (its
peaks come down and odd harmonics appear, unlike the Limiter's clean gain change), a quiet tone below the threshold
passes nearly unchanged, and Output gain raises the result. Measured on what MLT really plays."""
import numpy as np
import pytest
from test_audio_fx import played, project, wav

from pr7ve import effects, fx


def peak(x):
    return float(np.abs(x).max())


def harmonic(x, f0=440):
    """The 3rd harmonic's strength against the tone's own."""
    x = x[:, 0] if x.ndim > 1 else x
    s = np.abs(np.fft.rfft(x))
    f = np.fft.rfftfreq(len(x), 1 / 48000)
    return float(s[(f > 3 * f0 - 20) & (f < 3 * f0 + 20)].max() / s[(f > f0 - 10) & (f < f0 + 10)].max())


@pytest.fixture(scope="module")
def tones(tmp_path_factory):
    d = tmp_path_factory.mktemp("clip")
    return {"loud": wav(d / "loud.wav", -1, 3.0, 3.0, freq=440), "quiet": wav(d / "quiet.wav", -24, 3.0, 3.0, freq=440)}


def run(eng, path, **params):
    p, clip = project(eng, path)
    if params:
        fx.change(p, clip.id, fx.add(p, clip.id, "soft_clip"), **params)
    return played(eng, p, 20, 50)


def test_loud_peaks_are_rounded_off(eng, tones):
    dry = run(eng, tones["loud"])
    wet = run(eng, tones["loud"], threshold=-12.0, output=0.0)
    assert peak(dry) > 0.8
    assert peak(wet) < 10 ** (-12 / 20) * 1.15                  # at or under the threshold
    assert harmonic(dry) < 0.01 and harmonic(wet) > 0.05        # rounded: odd harmonics, a limiter makes none


def test_quiet_tone_passes(eng, tones):
    dry = run(eng, tones["quiet"])
    wet = run(eng, tones["quiet"], threshold=-6.0, output=0.0)
    assert abs(peak(wet) / peak(dry) - 1) < 0.08
    assert harmonic(wet) < 0.02


def test_output_gain(eng, tones):
    base = peak(run(eng, tones["loud"], threshold=-12.0, output=0.0))
    up = peak(run(eng, tones["loud"], threshold=-12.0, output=6.0))
    assert 1.8 < up / base < 2.2


def test_listed_with_the_audio_effects():
    assert "soft_clip" in fx.AUDIO_EFFECTS and fx.is_audio("soft_clip")
    assert "fx.soft_clip" in effects.TABS["AUDIO FX"]
