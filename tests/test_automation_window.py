"""The AUDIO page's AUTOMATION key: READ refuses a drag on an automated fader, TOUCH writes keys (one Undo step),
and the track menu clears them."""
import pytest

from pr7ve import automation


@pytest.fixture
def win(qapp, media):
    from PySide6.QtTest import QTest
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.said_list = []
    w.answers["say"] = lambda kind, text: w.said_list.append(text)
    w.answers["unsaved"] = "discard"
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


def test_touch_writes_and_undo_takes_it_back(win):
    page, tid = win.audio, a1(win).id
    assert page.auto_key.text() == "AUTO · READ"
    page.set_auto_mode("touch")
    assert page.auto_key.text() == "AUTO · TOUCH"
    win.seek(20)
    assert page.fader_begin(tid, playing=True)
    for f, v in ((20, -3.0), (21, -6.0), (22, -6.0), (30, -6.0)):
        win.seek(f)
        page.set_value(tid, "fader", v)
    page.fader_end(tid)
    keys = automation.keys(a1(win))
    assert keys[0] == (19, 0.0) and keys[-1] == (31, 0.0)
    assert (21, -6.0) in keys and (30, -6.0) in keys
    win.seek(25)
    assert page.get(tid, "fader") == -6.0                          # the strip shows the level at the playhead
    win.undo()
    assert not automation.active(a1(win))                          # the whole touch was one step


def test_read_refuses_and_stopped_touch_moves_one_key(win):
    page, tid = win.audio, a1(win).id
    win.edit(lambda p: p.track(tid).props.update(auto_fader=[[0, 0.0], [50, -10.0]]), "keys")
    assert not page.fader_begin(tid)                               # READ: refused, said why
    assert win.said_list and "automated" in win.said_list[-1]
    page.set_auto_mode("touch")
    win.seek(50)
    assert page.fader_begin(tid, playing=False)
    page.set_value(tid, "fader", -4.0)
    page.fader_end(tid)
    assert automation.keys(a1(win)) == [(0, 0.0), (50, -4.0)]


def test_plain_fader_without_keys(win):
    page, tid = win.audio, a1(win).id
    page.set_auto_mode("touch")
    assert page.fader_begin(tid, playing=False)                    # stopped, nothing written: the static fader
    page.set_value(tid, "fader", -5.0)
    page.fader_end(tid)
    assert a1(win).get("fader") == -5.0 and not automation.active(a1(win))


def test_track_menu_clears(win):
    tid = a1(win).id
    win.edit(lambda p: p.track(tid).props.update(auto_fader=[[0, 0.0], [50, -10.0]]), "keys")
    win.track_action(tid, "clear_automation")
    assert not automation.active(a1(win))
    win.undo()
    assert automation.active(a1(win))
