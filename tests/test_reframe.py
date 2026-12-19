"""Resolve's Smart Reframe (0.296.0): a widescreen clip filled into a vertical timeline pans to follow a moving
subject. The subject video is made here: an orange square moving left to right over a dark background, rendered by
the engine; the reframed vertical timeline must keep the square in view at its start, middle and end."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, keys, mlt, reframe
from pr7ve.main_window import MainWindow
from pr7ve.project import Project

SW, SH, FRAMES = 320, 180, 50
ORANGE = (240, 120, 20)


@pytest.fixture(scope="module")
def subject(tmp_path_factory):
    """moving.mp4: 50 frames, 320x180, a 40 px orange square from x = 30 to x = 250 over dark grey."""
    d = tmp_path_factory.mktemp("reframe")
    sq = QImage(40, 40, QImage.Format.Format_RGB32)
    sq.fill(QColor(*ORANGE))
    sq.save(str(d / "square.png"))
    eng = mlt.Engine(SW, SH, (25, 1))
    try:
        p = Project(SW, SH)
        from pr7ve.sample import write
        write(d / "dark.mp4", [("#141414", FRAMES)], None)
        bg = p.add_media(str(d / "dark.mp4"), build.probe(eng, str(d / "dark.mp4")))
        fg = p.add_media(str(d / "square.png"), build.probe(eng, str(d / "square.png")))
        p.place(bg.id, "v1", None, 0, 0, FRAMES - 1)
        v2 = p.add_track("video")
        c = p.place(fg.id, v2.id, None, 0, 0, FRAMES - 1)[0]
        c.props["scaling"] = "crop"                               # the square at its own size
        keys.put(c, "x", 0, -130.0)                               # its middle at 30 + 20 = 50 px ... 270 px
        keys.put(c, "x", FRAMES - 1, 110.0)
        tl = build.Timeline(eng, p)
        tl.producer.render(str(d / "moving.mp4"), crf=14, an=1)
        tl.close()
    finally:
        eng.close()
    return d / "moving.mp4"


def square_at(pic, width, height) -> float | None:
    """The orange square's middle across a picture (fraction of its width), or None when it isn't there."""
    a = np.array([pic.pixel(x, height // 2)[:3] for x in range(width)], float)
    hit = np.where((abs(a[:, 0] - ORANGE[0]) < 40) & (abs(a[:, 1] - ORANGE[1]) < 40) & (a[:, 2] < 80))[0]
    return None if len(hit) == 0 else float(hit.mean() + 0.5) / width


def test_interest_follows_what_moves():
    g0 = np.full((90, 160), 20.0)
    g1 = g0.copy()
    g1[40:60, 120:140] = 200.0
    cx, cy = reframe.interest(g1, g0)
    assert 0.7 < cx < 0.9 and 0.4 < cy < 0.7
    assert reframe.interest(g0, g0) == (0.5, 0.5)                # nothing at all: the middle


def test_positions_stay_inside_the_picture():
    assert reframe.position(0.0, 0.5, 320, 180, 102, 180) == (109.0, 0.0)          # far left: only up to the edge
    assert reframe.position(0.5, 0.5, 320, 180, 102, 180) == (0.0, 0.0)
    assert reframe.position(0.75, 0.5, 320, 180, 102, 180) == (-80.0, 0.0)
    ks = reframe.keys_from({0: (0.2, 0.5), 6: (0.3, 0.5), 12: (0.4, 0.5)}, 320, 180, 102, 180)
    assert set(ks) == {"x"} and [k[0] for k in ks["x"]] == [0, 6, 12]                # no room up / down: no Y keys


def test_reframes_a_vertical_timeline(qapp, subject):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    try:
        w.project.width, w.project.height = 102, 180                 # a vertical timeline
        w.import_media([str(subject)])
        w.append_media("m1")
        clip = w.project.tracks[0].clips[0]
        w.acts["smartreframe"].trigger()                              # Fit: the whole picture shows, nothing to do
        assert w.said and "Fill" in w.said[-1][1] and not keys.animated(clip, "x")
        w.edit(lambda q: q.set_props([clip.id], scaling="fill"), "Fill")
        steps = len(w.history.undo_stack)
        w.tl.selected = {clip.id}
        w.acts["smartreframe"].trigger()
        clip = w.project.tracks[0].clips[0]
        assert keys.animated(clip, "x") and len(w.history.undo_stack) == steps + 1
        xs = [keys.value_at(clip, "x", f) for f in (0, 25, 49)]
        assert xs[0] > 60 and abs(xs[1]) < 40 and xs[2] < -60, xs     # it pans right to left as the square moves
        eng = mlt.Engine(102, 180, (25, 1))
        try:
            tl = build.Timeline(eng, w.project)
            for f in (2, 25, 47):
                at = square_at(tl.producer.picture(f), 102, 180)
                assert at is not None and 0.15 < at < 0.85, (f, at)   # the square stays in the vertical frame
            tl.close()
        finally:
            eng.close()
        w.undo()
        assert not keys.animated(w.project.tracks[0].clips[0], "x")
    finally:
        w.player.stop()
        w.close()
