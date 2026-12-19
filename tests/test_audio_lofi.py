"""Fairlight's Lo-Fi (0.321.0): BIT DEPTH rounds every sample to a few levels, SAMPLE RATE holds each sample for
several, so a pure tone gains steps and mirror images. Measured on what MLT really plays."""
import numpy as np
import pytest
from test_audio_fx import played, project, wav

from pr7ve import fx


@pytest.fixture(scope="module")
def tone(tmp_path_factory):
    return wav(tmp_path_factory.mktemp("lofi") / "t.wav", -6, 3.0, 3.0, freq=1000)


def run(eng, path, **params):
    p, clip = project(eng, path)
    fx.change(p, clip.id, fx.add(p, clip.id, "lofi"), **params)
    return played(eng, p, 20, 40)


def levels(x):
    return len(np.unique(np.round(x * 32768)))


def runs(x):
    """The typical length of a stretch of equal samples."""
    change = np.nonzero(np.diff(np.round(x * 32768)) != 0)[0]
    return float(np.median(np.diff(change)))


def share(x, hz):
    s = np.abs(np.fft.rfft(x))
    f = np.fft.rfftfreq(len(x), 1 / 48000)
    return float(s[np.abs(f - hz) < 20].max() / s.max())


def test_bit_depth_rounds_to_few_levels(eng, tone):
    plain = run(eng, tone, bits=16.0, rate=48000.0)
    crushed = run(eng, tone, bits=3.0, rate=48000.0)
    assert levels(plain) > 20
    assert levels(crushed) <= 5                    # 3 bits: -1, -0.75 ... at most 2^2 + 1 levels round a -6 dB tone
    q = np.round(crushed * 32768) / 32768 * 4
    assert np.abs(q - np.round(q)).max() < 0.01    # every sample on a quarter step


def test_sample_rate_holds_samples(eng, tone):
    held = run(eng, tone, bits=16.0, rate=6000.0)  # 48 kHz / 6 kHz = each sample held 8 times
    assert runs(held) == 8
    assert share(held, 5000) > 0.1                 # the image of 1 kHz round 6 kHz
    assert share(run(eng, tone, bits=16.0, rate=48000.0), 5000) < 0.01


def test_left_out_when_neutral():
    e = fx.new("lofi") if hasattr(fx, "new") else None
    assert fx.lofi_filters({"bits": 16.0, "rate": 48000.0}) == []
    assert [s for s, _, _ in fx.lofi_filters({"bits": 8.0, "rate": 48000.0})] == ["avfilter.aeval"]
    assert [s for s, _, _ in fx.lofi_filters({"bits": 16.0, "rate": 12000.0})] == ["avfilter.acrusher"]
    assert e is None or e["kind"] == "lofi"
