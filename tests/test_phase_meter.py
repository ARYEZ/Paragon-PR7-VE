"""Fairlight's phase meter (0.304.0): the left / right correlation of what plays, read from real played frames."""
import wave

import numpy as np
import pytest

from pr7ve import build, mlt, phase
from pr7ve.main_window import MainWindow
from pr7ve.project import Project

RATE, SECONDS = 48000, 2


def stereo(path, right_sign=1.0, right_freq=None):
    t = np.arange(RATE * SECONDS) / RATE
    left = 0.4 * np.sin(2 * np.pi * 440 * t)
    right = right_sign * 0.4 * np.sin(2 * np.pi * (right_freq or 440) * t)
    data = (np.stack([left, right], 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(data.tobytes())
    return path


def reading(path, frame=10):
    eng = mlt.Engine(320, 180, (25, 1))
    try:
        p = Project(320, 180)
        m = p.add_media(str(path), build.probe(eng, str(path)))
        p.place(m.id, None, "a1", 0)
        tl = build.Timeline(eng, p)
        for f in range(frame - 2, frame):
            tl.producer.sound(f)
        out = phase.correlation(tl.producer.sound(frame).s16)
        tl.close()
        return out
    finally:
        eng.close()


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    d = tmp_path_factory.mktemp("phase")
    return {"same": stereo(d / "same.wav"), "inverted": stereo(d / "inverted.wav", -1.0),
            "wide": stereo(d / "wide.wav", right_freq=1000), "left": stereo(d / "left.wav", 0.0)}


def test_the_reading_of_played_sound(files):
    assert reading(files["same"]) > 0.98                # mono: safe
    assert reading(files["inverted"]) < -0.98           # one side upside down: cancels in mono
    assert abs(reading(files["wide"])) < 0.2            # unrelated sides
    assert reading(files["left"]) == 0.0                # one side silent


def test_silence_and_the_needle():
    assert phase.correlation(bytes(4 * 1920)) is None
    assert phase.correlation(b"\x00\x01", 2) is None
    n = phase.Needle()
    for _ in range(30):
        n.update(-1.0)
    assert n.value < -0.99 and n.live
    for _ in range(30):                                  # 1.2 s of silence: back to the middle
        n.update(None)
    assert n.value == 0.0 and not n.live


def test_the_player_reports_it(qapp, files):
    w = MainWindow(audio=False)
    w.answers["unsaved"] = "discard"
    got = []
    try:
        w.import_media([str(files["inverted"])])
        w.append_media("m1")
        w.player.probe = lambda producer: {}             # the window's own probe needs a loudness meter
        w.player.metered.connect(got.append)
        w.player.play(1)
        import time
        from PySide6.QtWidgets import QApplication
        end = time.monotonic() + 5
        while time.monotonic() < end and not any(m and m.get("phase") is not None for m in got):
            QApplication.processEvents()
            time.sleep(0.01)
        w.player.stop()
        values = [m["phase"] for m in got if m and m.get("phase") is not None]
        assert values and min(values) < -0.9
        w.audio.metered({"levels": {}, "phase": -1.0})
        assert w.audio.phase_view.needle.value < 0 and w.audio.phase_view.needle.live
        w.audio.metered(None)
        assert not w.audio.phase_view.needle.live
        w.audio.phase_view.grab()                         # paints
    finally:
        w.close()
