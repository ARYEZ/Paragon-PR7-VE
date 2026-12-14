"""LATCH automation (Fairlight's Latch): a control let go keeps writing its last value while playing, until playback
stops; the AUTO key cycles READ -> TOUCH -> LATCH."""
import pytest

from pr7ve import automation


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


def a1(w):
    return w.project.audio_tracks()[0]


def test_the_key_cycles(win):
    page = win.audio
    assert page.auto_key.text() == "AUTO · READ" and not page.auto_key.isChecked()
    page.auto_key.click()
    assert page.auto_key.text() == "AUTO · TOUCH" and page.auto_key.isChecked()
    page.auto_key.click()
    assert page.auto_key.text() == "AUTO · LATCH" and page.auto_key.isChecked()
    page.auto_key.click()
    assert page.auto_key.text() == "AUTO · READ"


def test_latch_holds_until_playback_stops(win):
    page, tid = win.audio, a1(win).id
    page.set_auto_mode("latch")
    win.seek(20)
    assert page.fader_begin(tid, playing=True)
    page.set_value(tid, "fader", -6.0)
    win.seek(22)
    page.set_value(tid, "fader", -8.0)
    page.fader_end(tid)                                            # let go: still writing -8
    page.latch_follow(30, True)
    page.latch_follow(40, True)
    page.latch_follow(41, False)                                   # playback stopped: the write ends
    assert not page._touch
    keys = automation.keys(a1(win))
    assert keys[0] == (19, 0.0) and (20, -6.0) in keys and (22, -8.0) in keys
    assert (40, -8.0) in keys and keys[-1] == (41, 0.0)            # the old level after the stop
    win.undo()
    assert not automation.active(a1(win))                          # the whole latch was one Undo step


def test_taking_a_latched_fader_again_carries_on(win):
    page, tid = win.audio, a1(win).id
    page.set_auto_mode("latch")
    win.seek(10)
    page.fader_begin(tid, playing=True)
    page.set_value(tid, "fader", -3.0)
    page.fader_end(tid)
    page.latch_follow(15, True)
    assert page.fader_begin(tid, playing=True)                     # grabbed again while latched
    win.seek(20)
    page.set_value(tid, "fader", -9.0)
    page.fader_end(tid)
    page.set_auto_mode("read")                                     # leaving LATCH ends the write too
    assert not page._touch
    keys = automation.keys(a1(win))
    assert (10, -3.0) in keys and (15, -3.0) in keys and (20, -9.0) in keys and keys[-1] == (21, 0.0)
    win.undo()
    assert not automation.active(a1(win))


def test_latch_while_stopped_is_like_touch(win):
    page, tid = win.audio, a1(win).id
    win.edit(lambda p: p.track(tid).props.update(auto_fader=[[0, 0.0], [50, -10.0]]), "keys")
    page.set_auto_mode("latch")
    win.seek(50)
    assert page.fader_begin(tid, playing=False)
    page.set_value(tid, "fader", -4.0)
    page.fader_end(tid)
    assert not page._touch
    assert automation.keys(a1(win)) == [(0, 0.0), (50, -4.0)]
