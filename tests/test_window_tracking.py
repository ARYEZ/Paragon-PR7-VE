"""Resolve's window tracker: a power window's tracking data (nodes.track_*), the tracker following a moving square
(tracker.py), the render moving the window's mask frame by frame (a numbered map sequence through MLT's `shape`), and
the COLOR page's TRACK keys on a real rendered video, with Undo."""

import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, mlt, nodes, tracker
from pr7ve.project import EditError, Project
from test_color import settle  # noqa: F401
from pr7ve.main_window import MainWindow

FRAMES, MOVE = 40, 78          # the square moves MOVE project pixels right over the clip (2 a frame)
SQ = (60, 70)                  # its top-left at the start


@pytest.fixture(scope="module")
def moving(tmp_path_factory):
    """A 40-frame video: a patterned square sliding right over a grey picture with a little texture."""
    d = tmp_path_factory.mktemp("track")
    bg = QImage(320, 180, QImage.Format.Format_RGB32)
    rng = np.random.default_rng(3)
    for y in range(180):
        for x in range(320):
            g = int(90 + rng.integers(0, 12))
            bg.setPixelColor(x, y, QColor(g, g, g))
    fg = QImage(320, 180, QImage.Format.Format_ARGB32)
    fg.fill(QColor(0, 0, 0, 0))
    x0, y0 = SQ
    for y in range(40):
        for x in range(40):
            c = QColor(240, 200, 160) if (x // 8 + y // 8) % 2 else QColor(30, 20, 20)
            fg.setPixelColor(x0 + x, y0 + y, c)
    bg.save(str(d / "bg.png"))
    fg.save(str(d / "fg.png"))
    eng = mlt.Engine(320, 180, (25, 1))
    try:
        p = Project(320, 180)
        a = p.add_media(d / "bg.png", build.probe(eng, d / "bg.png"))
        b = p.add_media(d / "fg.png", build.probe(eng, d / "fg.png"))
        p.place(a.id, "v1", None, 0, 0, FRAMES)
        top = p.add_track("video")
        (sq,) = p.place(b.id, top.id if hasattr(top, "id") else top, None, 0, 0, FRAMES)
        sq.props["keys"] = {"x": ((0, 0.0, "linear"), (FRAMES - 1, float(MOVE), "linear"))}
        tl = build.Timeline(eng, p)
        tl.producer["out"] = FRAMES - 1
        path = d / "moving.mp4"
        tl.producer.render(str(path), crf=10, an=1)
        tl.close()
    finally:
        eng.close()
    return path


def test_tracking_data():
    w = nodes.window_of(dict(nodes.WINDOW, track=[(10, 0.1, 0.0), ("4", 0, "0.2"), (10, 0.3, 0.0), ("x",)]))
    assert w["track"] == ((4, 0.0, 0.2), (10, 0.3, 0.0))
    assert nodes.track_offset(w, 0) == (0.0, 0.2)                     # held before the first
    assert nodes.track_offset(w, 7) == pytest.approx((0.15, 0.1))      # a straight line between
    assert nodes.track_offset(w, 99) == (0.3, 0.0)                     # held after the last
    poly = nodes.at_frame(dict(w, shape="polygon", points=((0.1, 0.1), (0.2, 0.1), (0.2, 0.2))), 10)
    assert poly["points"][0] == pytest.approx((0.4, 0.1)) and poly["track"] == ()
    assert nodes.at_frame(w, None)["x"] == w["x"]


def test_set_and_clear_track():
    class C:
        props = {"window": dict(nodes.WINDOW, track=((0, 0, 0), (5, 0.1, 0), (9, 0.2, 0)))}

        def get(self, k):
            return self.props.get(k, nodes.GRADE.get(k))
    c = C()
    props = nodes.set_track(c, 0, {5: (0.5, 0.5), 6: (0.6, 0.6)}, (5, 9))
    assert props["window"]["track"] == ((0, 0.0, 0.0), (5, 0.5, 0.5), (6, 0.6, 0.6))   # 9 was in the stretch: gone
    c.props = props
    assert nodes.clear_track(c, 0)["window"]["track"] == ()
    c.props = {}
    with pytest.raises(EditError):
        nodes.set_track(c, 0, {1: (0, 0)})


def test_tracker_follows_a_square():
    rng = np.random.default_rng(1)
    bg = rng.uniform(40, 80, (180, 320)).astype(np.float32)

    def read(f):
        a = bg.copy()
        x, y = 100 + 2 * f, 60 + f
        a[y:y + 20, x:x + 20] = 230
        a[y + 5:y + 10, x + 5:x + 12] = 20
        return a
    w = nodes.window_of(dict(nodes.WINDOW, x=110 / 320, y=70 / 180, w=0.15, h=0.15))
    out = tracker.track(read, w, 0, 30, (0.0, 0.0))
    assert out[30][0] * 320 == pytest.approx(60, abs=0.5) and out[30][1] * 180 == pytest.approx(30, abs=0.5)
    back = tracker.track(read, w, 30, 0, out[30])                      # backwards from where it ended
    assert back[0][0] * 320 == pytest.approx(0, abs=0.7)


def dark_centre(tl, frame):
    pic = tl.producer.picture(frame, 320, 180)
    xs = [x for x in range(320) if sum(pic.pixel(x, 90)[:3]) < 40]
    return (xs[0] + xs[-1]) / 2


def test_the_render_moves_the_mask(eng, media):
    p = Project(320, 180)
    m = p.add_media(media["bands"], build.probe(eng, media["bands"]))
    v = p.place(m.id, "v1", "a1", 30, 10, 60)[0]
    w = dict(nodes.WINDOW, shape="linear", x=0.1, y=0.5, w=0.05, h=2, soft=0.0, track=((0, 0, 0), (50, 0.5, 0)))
    p.set_props([v.id], window=w, offset=(-1.0, -1.0, -1.0))           # black inside the window
    tl = build.Timeline(eng, p)
    for f in (30, 40, 55, 80, 89):
        assert dark_centre(tl, f) == pytest.approx((0.1 + min(f - 30, 50) * 0.01) * 320, abs=2.5)
    assert not tl.problems


@pytest.fixture
def win(qapp, moving):
    w = MainWindow(audio=False)
    w.sync = True
    w.analyser.sync = True
    w.said_list = []
    w.answers["say"] = lambda kind, text: w.said_list.append(text)
    w.resize(1500, 1000)
    w.show()
    w.import_media([str(moving)])
    w.append_media("m1")
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def test_track_keys_on_a_real_video(win):
    win.seek(0)
    win.acts["page_color"].trigger()
    page = win.color
    page.set_shape("circle")
    settle(win)
    x0, y0 = (SQ[0] + 20) / 320, (SQ[1] + 20) / 180
    clip = win.project.track("v1").clips[0]
    win.project.set_props([clip.id], window=dict(nodes.window_of(clip.get("window")), x=x0, y=y0, w=0.3, h=0.3))
    assert not page.track_keys["clear"].isEnabled() or not page.window()["track"]
    page.track_window(1)
    settle(win)
    w = page.window()
    assert len(w["track"]) == FRAMES
    dx, dy = nodes.track_offset(w, FRAMES - 1)
    assert dx * 320 == pytest.approx(MOVE, abs=3) and abs(dy * 180) < 2
    assert page.track_label.text() == f"TRACKED · {FRAMES} FRAMES" and page.track_keys["clear"].isEnabled()
    win.seek(20)                                                       # the outline follows the playhead
    settle(win)
    assert page.clip_frame() == 20
    win.undo()
    settle(win)
    assert page.window()["track"] == ()
    win.redo()
    settle(win)
    page.clear_track()
    settle(win)
    assert page.window()["track"] == ()


def test_track_needs_a_window(win):
    win.acts["page_color"].trigger()
    win.color.track_window(1)
    assert win.said_list and "window" in win.said_list[-1]
