"""Fairlight's input Ø (Invert Polarity): a track's wave turned over, measured on what MLT plays. Two tracks of the same
tone cancel at MAIN when one is inverted; inverted alone, it sounds just as loud. The strip's Ø key and the track
menu switch it (one Undo step each)."""
import wave

import numpy as np
import pytest

from pr7ve import build
from pr7ve.project import Project

RATE = 48000


@pytest.fixture(scope="module")
def tone(tmp_path_factory):
    path = tmp_path_factory.mktemp("pol") / "tone.wav"
    t = np.arange(RATE * 2) / RATE
    x = (0.25 * np.sin(2 * np.pi * 500 * t) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(np.repeat(x, 2).tobytes())
    return path


def played(eng, p, frames=range(5, 20)):
    tl = build.Timeline(eng, p)
    x = np.concatenate([np.frombuffer(tl.producer.sound(k).s16, np.int16).reshape(-1, 2)[:, 0] for k in frames])
    tl.close()
    return x / 32768


def two_tracks(eng, path):
    p = Project(320, 180)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    p.place(m.id, None, "a1", 0)
    t2 = p.add_track("audio")
    p.place(m.id, None, t2.id, 0)
    return p, t2.id


def test_inverted_track_cancels_its_twin(eng, tone):
    p, a2 = two_tracks(eng, tone)
    both = played(eng, p)
    assert np.abs(both).max() > 0.3                     # two copies in step: louder than one
    p.set_track_props(a2, invert=True)
    assert np.abs(played(eng, p)).max() < 0.002         # turned over: they cancel


def test_inverted_alone_is_the_same_wave_upside_down(eng, tone):
    p = Project(320, 180)
    m = p.add_media(str(tone), build.probe(eng, str(tone)))
    p.place(m.id, None, "a1", 0)
    plain = played(eng, p)
    p.set_track_props("a1", invert=True)
    flipped = played(eng, p)
    assert np.corrcoef(plain, flipped)[0, 1] < -0.999
    assert abs(np.abs(flipped).max() - np.abs(plain).max()) < 0.002
    assert Project.from_dict(p.to_dict()).track("a1").get("invert") is True


@pytest.fixture
def win(qapp, media):
    from PySide6.QtTest import QTest
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w._autosave.stop()
    w.resize(1640, 1000)
    w.show()
    w.import_media([str(media["bands"])])
    w.append_media("m1")
    w.show_page("AUDIO")
    w.audio.sync = True
    QTest.qWait(50)
    yield w
    w.close()


def test_strip_key_and_track_menu(win):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    tid = win.project.audio_tracks()[0].id
    strip = win.audio.strips[tid]
    key = strip.parts()["inv"]
    QTest.mouseClick(strip, Qt.MouseButton.LeftButton, pos=QPoint(int(key.center().x()), int(key.center().y())))
    assert win.project.track(tid).get("invert") is True
    win.undo()
    assert not win.project.track(tid).get("invert")
    win.track_action(tid, "invert")
    assert win.project.track(tid).get("invert") is True
    win.track_action(tid, "invert")
    assert not win.project.track(tid).get("invert")
