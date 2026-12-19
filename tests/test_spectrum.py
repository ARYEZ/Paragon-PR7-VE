"""Fairlight's EQ analyser (0.307.0): the level of the played sound in third-octave bands, from real played frames."""
import time
import wave

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from pr7ve import build, mlt, spectrum
from pr7ve.main_window import MainWindow
from pr7ve.project import Project

RATE = 48000


def tone(path, freq, amp=0.5, seconds=2):
    t = np.arange(RATE * seconds) / RATE
    x = (amp * np.sin(2 * np.pi * freq * t) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(np.stack([x, x], 1).tobytes())
    return path


def band_of(freq):
    return int(np.argmin([abs(np.log2(c / freq)) for c in spectrum.CENTRES]))


def test_bands_of_tones():
    assert len(spectrum.CENTRES) == 31 and spectrum.CENTRES[0] == pytest.approx(19.7, abs=0.5)
    t = np.arange(1920) / RATE
    for freq, amp in ((1000, 1.0), (4000, 0.5), (16000, 0.25)):
        x = (amp * np.sin(2 * np.pi * freq * t) * 32767).astype(np.int16)
        b = spectrum.bands(np.stack([x, x], 1).ravel().tobytes())
        top = int(np.argmax(b))
        assert top == band_of(freq) and b[top] == pytest.approx(20 * np.log10(amp), abs=0.5)
        assert sorted(b)[-2] < b[top] - 6
    assert spectrum.bands(bytes(7680)) is None


def test_bars_fall():
    bars = spectrum.Bars()
    bars.update([-10.0] * 31)
    bars.update([-40.0] * 31)
    assert bars.levels[0] == -10.0 - spectrum.FALL_DB
    for _ in range(40):
        bars.update(None)
    assert bars.levels is None


def test_played_sound(tmp_path):
    path = tone(tmp_path / "2k.wav", 2000)
    eng = mlt.Engine(320, 180, (25, 1))
    try:
        p = Project(320, 180)
        m = p.add_media(str(path), build.probe(eng, str(path)))
        p.place(m.id, None, "a1", 0)
        tl = build.Timeline(eng, p)
        for f in range(8):
            snd = tl.producer.sound(f)
        b = spectrum.bands(snd.s16)
        tl.close()
    finally:
        eng.close()
    assert int(np.argmax(b)) == band_of(2000)


def test_the_eq_graph_shows_it(qapp, tmp_path):
    w = MainWindow(audio=False)
    w.answers["unsaved"] = "discard"
    got = []
    try:
        w.import_media([str(tone(tmp_path / "500.wav", 500))])
        w.append_media("m1")
        w.acts["page_audio"].trigger()
        w.player.probe = lambda producer: {}
        w.player.metered.connect(got.append)
        w.player.play(1)
        end = time.monotonic() + 5
        while time.monotonic() < end and not any(m and m.get("spectrum") for m in got):
            QApplication.processEvents()
            time.sleep(0.01)
        w.player.stop()
        reading = next(m["spectrum"] for m in got if m and m.get("spectrum"))
        assert int(np.argmax(reading)) == band_of(500)
        w.audio.metered({"levels": {}, "spectrum": reading})
        assert w.audio.eq_graph.bars.levels == reading
        w.audio.eq_graph.grab()
        w.audio.metered(None)
        assert w.audio.eq_graph.bars.levels is None
    finally:
        w.close()
