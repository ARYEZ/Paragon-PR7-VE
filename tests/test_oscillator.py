"""Fairlight's Oscillator (Timeline > Oscillator…): the signals are what they say (frequency, RMS level, pink noise's
-3 dB per octave, the beep's on/off), and the window puts one on the armed track from In to Out as one Undo step, measured
on the timeline's real sound."""
import numpy as np
import pytest

from pr7ve import oscillator
from test_window import win  # noqa: F401  (the window fixture)

RATE = oscillator.RATE


def db(x):
    return 10 * np.log10((np.asarray(x, np.float64) ** 2).mean())


def test_tone_level_and_frequency():
    x = oscillator.signal("tone", 1.0)[:, 0]
    assert db(x) == pytest.approx(-18.0, abs=0.05)
    spec = np.abs(np.fft.rfft(x))
    assert np.fft.rfftfreq(len(x), 1 / RATE)[spec.argmax()] == pytest.approx(1000, abs=1)


def test_noise_levels_and_pink_slope():
    white = oscillator.signal("white", 4.0, level=-20)[:, 0]
    pink = oscillator.signal("pink", 4.0, level=-20)[:, 0]
    assert db(white) == pytest.approx(-20, abs=0.05) and db(pink) == pytest.approx(-20, abs=0.05)

    def band(x, lo):
        f = np.fft.rfftfreq(len(x), 1 / RATE)
        s = np.abs(np.fft.rfft(x)) ** 2
        return 10 * np.log10(s[(f >= lo) & (f < 2 * lo)].sum())
    assert band(pink, 4000) - band(pink, 500) == pytest.approx(0, abs=1.0)        # equal energy per octave
    assert band(white, 4000) - band(white, 500) == pytest.approx(9, abs=1.0)       # +3 dB per octave


def test_beep_and_limits():
    x = oscillator.signal("beep", 2.0)[:, 0]
    on = np.abs(x[: int(0.1 * RATE)]).max()
    off = np.abs(x[int(0.2 * RATE): RATE]).max()
    assert on > 0.1 and off == 0
    with pytest.raises(ValueError):
        oscillator.signal("tone", 1.0, freq=5)
    with pytest.raises(ValueError):
        oscillator.signal("tone", 1.0, level=3)


def test_the_window_puts_it_on_the_armed_track(win, tmp_path, monkeypatch):  # noqa: F811
    from pr7ve import proxies
    from test_audio import samples
    monkeypatch.setattr(proxies, "fallback_dir", lambda: tmp_path / "proxies")
    p = win.project
    a2 = [t for t in p.tracks if t.kind == "audio"]
    if len(a2) < 2:
        p.add_track("audio")
        a2 = [t for t in p.tracks if t.kind == "audio"]
    win.armed = a2[1].id
    win.marks[:] = [25, 74]                                    # 2 s at 25 fps
    win.answers["oscillator"] = {"kind": "tone", "freq": 1000.0, "level": -18.0}
    win.oscillator()
    clips = win.project.track(a2[1].id).clips
    assert [(c.start, c.end) for c in clips] == [(25, 75)]
    m = win.project.media[clips[0].media]
    assert m.name == "Oscillator 1000 Hz Tone -18 dBFS.wav" and (tmp_path / "Oscillator" / m.name).is_file()
    x = samples(win.engine, win.project)
    mid = x[int(1.5 * RATE): int(2.5 * RATE)]
    assert db(mid) == pytest.approx(-18, abs=0.5)
    win.undo()
    assert win.project.track(a2[1].id).clips == []
