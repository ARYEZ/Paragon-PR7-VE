"""Track Shape Mask (0.249.0, Fusion's tracker on a mask): a Shape Mask placed over a moving square follows it
through the clip (tracker.py on the clip's own picture), stored on the effect and played as a numbered map sequence;
checked on real renders of test_window_tracking's `moving` video."""
import numpy as np
import pytest

from pr7ve import build, fx, mlt
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError, Project
from test_window_tracking import FRAMES, MOVE, SQ, moving  # noqa: F401

VW, VH = 320, 180
AT = 10                                       # the frame the mask is placed at


def square_x(frame: int) -> float:
    return SQ[0] + 20 + MOVE * frame / (FRAMES - 1)          # the square's middle, in pixels


@pytest.fixture
def win(qapp, moving):  # noqa: F811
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


def masked_clip(w):
    p = w.project
    cid = next(c.id for t in p.video_tracks() for c in t.clips)
    x = (square_x(AT) - VW / 2) / (VW / 2) * 100
    y = ((VH / 2) - (SQ[1] + 20)) / (VH / 2) * 100

    def add(q):
        q.find(cid)[1].props["fx"] = [{**fx.new("shape_mask"), "x": x, "y": y, "width": 30.0, "height": 30.0,
                                       "softness": 0.0}]
    w.edit(add, "Mask")
    w.tl.selected = {cid}
    w.seek(AT)
    return cid


def picture(p, frame):
    eng = mlt.Engine(VW, VH, (25, 1))
    try:
        tl = build.Timeline(eng, p)
        pic = tl.producer.picture(frame, VW, VH)
        tl.close()
        return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float)
    finally:
        eng.close()


def test_tracking_data_is_merged_and_cleared():
    p = Project(VW, VH)
    c = p.add_title("solid", "v1", 0, 30)
    c.props["fx"] = [fx.new("blur"), fx.new("shape_mask")]
    assert fx.first_mask(c) == 1
    fx.set_mask_track(p, c.id, 1, {0: (0.0, 0.0), 5: (0.1, 0.0), 9: (0.2, 0.0)})
    fx.set_mask_track(p, c.id, 1, {5: (0.5, 0.0)}, replace=(4, 9))           # 9 dropped, 5 replaced
    assert fx.mask_track(c.props["fx"][1]) == ((0, 0.0, 0.0), (5, 0.5, 0.0))
    assert fx.mask_window(c.props["fx"][1], 16 / 9)["track"] == ((0, 0.0, 0.0), (5, 0.5, 0.0))
    with pytest.raises(EditError):
        fx.set_mask_track(p, c.id, 0, {})                                     # not a Shape Mask
    fx.clear_mask_track(p, c.id, 1)
    assert "track" not in c.props["fx"][1]
    with pytest.raises(EditError):
        fx.clear_mask_track(p, c.id, 1)


def test_the_mask_follows_the_square(win):
    cid = masked_clip(win)
    before = picture(win.project, 35)
    assert before[90, int(square_x(AT))].max() > 20          # untracked: the mask stays where it was put
    win.track_mask()
    e = fx.of(win.project.find(cid)[1])[0]
    t = {f: (dx, dy) for f, dx, dy in fx.mask_track(e)}
    assert min(t) == 0 and max(t) == FRAMES - 1
    for f in (0, 20, FRAMES - 1):
        assert abs(t[f][0] * VW - (square_x(f) - square_x(AT))) < 3, (f, t[f])
        assert abs(t[f][1] * VH) < 3
    after = picture(win.project, 35)
    assert after[90, int(square_x(35))].max() > 20           # the square is still inside the mask
    assert after[90, int(square_x(AT))].max() < 12           # and where it started is now outside (black)
    win.undo()
    assert not fx.mask_track(fx.of(win.project.find(cid)[1])[0])


def test_clear_and_refusals(win):
    win.track_mask()
    assert "Choose a clip with a Shape Mask" in win.said_list[-1]
    cid = masked_clip(win)
    win.track_mask()
    assert fx.mask_track(fx.of(win.project.find(cid)[1])[0])
    win.clear_mask_track()
    assert not fx.mask_track(fx.of(win.project.find(cid)[1])[0])
    win.clear_mask_track()
    assert "isn't tracked" in win.said_list[-1]
