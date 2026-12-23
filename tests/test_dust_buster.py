"""Resolve's Dust Buster: a box round a speck on one frame is covered with the frame before's or after's patch
(whichever matches round it), only on that frame, in every clip of the file; Auto finds a one-frame speck itself;
Clear and Undo bring it back. Checked on frames read back through the engine (test_dirt's moving picture)."""
import numpy as np
import pytest

from test_dirt import SPECKS, STAIN, SW, SH, dusty, frame_of, picture, white  # noqa: F401  (fixture)

from pr7ve import dustbuster
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError, Project


def test_the_better_side_and_the_patch():
    sx, sy = SPECKS[5]
    box = ((sx - 2) / SW, (sy - 2) / SH, 12 / SW, 12 / SH)
    cur, prev, nxt = picture(5), picture(4), picture(6)
    assert dustbuster.best_source(prev, cur, nxt, box) in (-1, 1)
    far = picture(15)                                        # the square has walked far: the ring differs
    far[..., :3] = 255 - far[..., :3]
    assert dustbuster.best_source(far, cur, nxt, box) == 1
    out = dustbuster.patch(prev, box)
    assert out[sy + 4, sx + 4, 3] == 255 and out[0, 0, 3] == 0
    assert (out[sy + 4, sx + 4, :3] == prev[sy + 4, sx + 4, :3]).all()
    with pytest.raises(EditError):
        dustbuster.best_source(None, cur, None, box)


@pytest.fixture
def win(qapp, dusty):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w.resize(1400, 900)
    w.show()
    w.import_media([str(dusty)])
    w.edit(lambda q: q.place("m1", "v1", None, 0, 2, 13), "Place")     # source frames 2..13 (specks at 3 and 7)
    qapp.processEvents()
    yield w
    w.player.stop()
    w.close()


def test_a_drawn_box_repairs_one_frame(win):
    sx, sy = SPECKS[5]
    assert white(frame_of(win.project, 3), sx, sy)
    win.player.seek(3)
    win.dust_buster()                                       # asks for a drag
    assert win._dust_drawing and win.viewer.annotating
    win.add_annotation([[(sx - 3) / SW, (sy - 3) / SH], [(sx + 11) / SW, (sy + 11) / SH]])
    assert not win._dust_drawing
    m = win.project.media["m1"]
    assert [d["frame"] for d in m.dust] == [5]
    a = frame_of(win.project, 3)
    assert not white(a, sx, sy) and white(a, *STAIN)
    assert white(frame_of(win.project, 7), *SPECKS[9])        # other frames untouched
    win.undo()
    assert white(frame_of(win.project, 3), sx, sy)


def test_auto_and_clear(win):
    sx, sy = SPECKS[9]
    win.player.seek(7)
    assert win.dust_buster(auto=True)
    assert not white(frame_of(win.project, 7), sx, sy)
    assert white(frame_of(win.project, 7), *STAIN)
    win.player.seek(6)
    win.dust_buster(auto=True)
    assert "No dust" in win.said[-1][1]
    win.player.seek(7)
    assert win.clear_dust()
    assert white(frame_of(win.project, 7), sx, sy)
    d = Project.from_dict(win.project.to_dict())
    assert d.media["m1"].dust == []
    with pytest.raises(EditError):
        dustbuster.check(Project(SW, SH), "nope")
