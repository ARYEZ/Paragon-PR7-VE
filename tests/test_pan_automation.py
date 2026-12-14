"""Pan automation (Resolve's Fairlight automation on the pan control): the keys' maths, the left / right balance MLT
plays (read on the track's meter), and the AUDIO page's TOUCH writing pan keys."""
import pytest

from pr7ve import automation, build
from pr7ve.project import Project
from test_automation import tone


class T:
    def __init__(self, pan_keys=(), pan=0.0):
        self.props = {"auto_pan": [list(k) for k in pan_keys]}
        self.pan = pan

    def get(self, key):
        return self.pan if key == "pan" else 0.0


def test_pan_keys_and_spans():
    t = T([(10, -1.0), (30, 1.0), (40, 2.5)])                       # out of range: clamped to 1
    assert automation.keys(t, "pan") == [(10, -1.0), (30, 1.0), (40, 1.0)]
    assert automation.value_at(t, 20, "pan") == pytest.approx(0.0)
    assert automation.active(t, "pan") and not automation.active(t) and automation.any_active(t)
    assert automation.pan_spans(t, 100) == [(0, 9, -1.0, -1.0), (10, 29, -1.0, 1.0), (30, 39, 1.0, 1.0),
                                            (40, 100, 1.0, 1.0)]
    assert automation.pan_spans(T(), 100) is None
    assert automation.value_at(T(pan=0.5), 3, "pan") == 0.5        # no keys: the static pan
    # a touch on pan: guards keep the old pan either side, values clamped to -1..1
    assert automation.record([], 0.0, [(10, -3.0)], param="pan") == [[9, 0.0], [10, -1.0], [11, 0.0]]


@pytest.fixture
def proj(eng, tmp_path):
    f = tone(tmp_path / "tone.wav")
    p = Project(320, 180)
    m = p.add_media(f, build.probe(eng, f))
    p.place(m.id, None, "a1", 0)
    return p


def balance(eng, p, frame):
    tl = build.Timeline(eng, p)
    tl.producer.frame(frame, picture=False, levels=True)
    lv = tl.levels()["a1"]
    tl.close()
    return lv[0], lv[1]


def test_the_track_pans_along_its_keys(eng, proj):
    left, right = balance(eng, proj, 30)                           # no keys: centred
    assert left == pytest.approx(right, abs=0.5)
    t = proj.audio_tracks()[0]
    t.props["auto_pan"] = [[20, -1.0], [60, 1.0]]
    l0, r0 = balance(eng, proj, 10)                                # before the first key: hard left
    assert l0 - r0 > 20
    l1, r1 = balance(eng, proj, 40)                                # half way: centred
    assert l1 == pytest.approx(r1, abs=1.5)
    l2, r2 = balance(eng, proj, 80)                                # after the last key: hard right
    assert r2 - l2 > 20


@pytest.fixture
def win(qapp, media):
    from PySide6.QtTest import QTest
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.said_list = []
    w.answers["say"] = lambda kind, text: w.said_list.append(text)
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


def test_touch_writes_pan_keys(win):
    page = win.audio
    tid = win.project.audio_tracks()[0].id
    page.set_auto_mode("touch")
    win.seek(10)
    assert page.fader_begin(tid, playing=True, param="pan")
    for f, v in ((10, -0.5), (11, -1.0), (20, -1.0)):
        win.seek(f)
        page.set_value(tid, "pan", v)
    page.fader_end(tid)
    t = win.project.track(tid)
    ks = automation.keys(t, "pan")
    assert ks[0] == (9, 0.0) and ks[-1] == (21, 0.0) and (20, -1.0) in ks
    assert not automation.active(t)                                # the fader's keys untouched
    win.seek(15)
    assert page.get(tid, "pan") == -1.0
    page.set_auto_mode("read")
    assert not page.fader_begin(tid, param="pan")                  # READ refuses an automated pan
    assert "pan is automated" in win.said_list[-1]
    win.track_action(tid, "clear_pan_automation")
    assert not automation.active(win.project.track(tid), "pan")
    win.undo()
    assert automation.active(win.project.track(tid), "pan")
