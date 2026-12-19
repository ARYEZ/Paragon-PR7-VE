"""Fairlight's De-Hummer (0.302.0): 60 Hz mains hum and its harmonics are notched out; a voice's own tones beside them
stay. Measured on numpy sound, then through the window on a WAV read back through the engine."""
import numpy as np
import pytest

from pr7ve import denoise, hum
from pr7ve.main_window import MainWindow

RATE = hum.RATE


def level_db(x, f):
    """The level at frequency f (dB, a Hann-windowed spectrum of the middle second)."""
    mid = x[len(x) // 2 - RATE // 2:len(x) // 2 + RATE // 2]
    spec = np.abs(np.fft.rfft(mid * np.hanning(len(mid))))
    k = int(round(f * len(mid) / RATE))
    return 20 * np.log10(spec[k - 2:k + 3].max() + 1e-12)


def humming(base=60.0, seconds=4.0):
    t = np.arange(int(RATE * seconds)) / RATE
    voice = sum(0.12 * np.sin(2 * np.pi * f * t) for f in (220.0, 330.0, 470.0))
    buzz = sum(0.08 / k * np.sin(2 * np.pi * base * k * t + k) for k in range(1, 7))
    return (voice + buzz).astype(np.float32)


def test_detects_the_mains_frequency():
    assert hum.detect(humming(60.0)) == 60.0
    assert hum.detect(humming(50.0)) == 50.0


def test_hum_goes_and_the_voice_stays():
    x = humming(60.0)
    y = hum.remove(x, 60.0, 6, 30.0)
    assert len(y) == len(x)
    for k in range(1, 7):
        assert level_db(x, 60 * k) - level_db(y, 60 * k) > 20, k
    for f in (220.0, 330.0, 470.0):
        assert abs(level_db(x, f) - level_db(y, f)) < 1.0, f
    assert (hum.remove(x, 60.0, 6, 0.0) == x).all()


def test_harmonics_above_the_count_are_left():
    x = humming(60.0)
    y = hum.remove(x, 60.0, 3, 30.0)
    assert level_db(x, 180) - level_db(y, 180) > 20 and abs(level_db(x, 300) - level_db(y, 300)) < 1


@pytest.fixture
def win(qapp, tmp_path):
    x = humming(50.0, 6.0)
    denoise.write_wav(tmp_path / "talk.wav", np.stack([x, x], 1))
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w.resize(1400, 900)
    w.show()
    w.import_media([str(tmp_path / "talk.wav")])
    w.append_media("m1")
    qapp.processEvents()
    yield w
    w.player.stop()
    w.close()


def test_window_takes_the_hum_out(win):
    clip = win.project.audio_tracks()[0].clips[0]
    win.tl.selected = {clip.id}
    asked = []
    win.answers["dehum"] = lambda a: asked.append(a) or {**a, "base": "auto"}
    win.acts["dehummer"].trigger()
    assert asked and asked[0]["harmonics"] >= 1
    c = win.project.audio_tracks()[0].clips[0]
    m = win.project.media[c.media]
    assert c.props.get("cleaned_from") and m.path.endswith("talk (hum removed).wav")
    assert "50 Hz" in win.said[-1][1]
    import wave
    with wave.open(m.path) as f:
        y = np.frombuffer(f.readframes(f.getnframes()), "<i2").reshape(-1, 2)[:, 0].astype(np.float32) / 32768
    x = humming(50.0, 6.0)
    assert level_db(x, 50) - level_db(y, 50) > 15 and abs(level_db(x, 220) - level_db(y, 220)) < 1.5
    win.acts["restoresound"].trigger()
    assert "cleaned_from" not in win.project.audio_tracks()[0].clips[0].props
