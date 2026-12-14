"""Match Move (0.246.0, Fusion's Tracker onto a clip's Position): a title placed over a moving square follows it
(matchmove.py + tracker.py), from the playhead both ways, as Position X / Y keys; checked against where the square
really is in the rendered video (test_window_tracking's `moving` fixture)."""
import pytest

from pr7ve import keys, matchmove
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError, Project
from test_window_tracking import FRAMES, MOVE, SQ, moving  # noqa: F401

VW = 320                     # the video's width: the square moves MOVE of its pixels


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


def square_x(frame: int) -> float:
    """The square's middle across the picture, as a frame fraction, at a frame."""
    return (SQ[0] + 20 + MOVE * frame / (FRAMES - 1)) / VW


def place_title(w, frame: int):
    p = w.project
    ids = []

    def add(q):
        top = q.add_track("video")
        c = q.add_title("text", top.id if hasattr(top, "id") else top, 0, FRAMES)
        c.props.update(x=(square_x(frame) - 0.5) * q.width, y=(0.5 - (SQ[1] + 20) / 180) * q.height)
        ids.append(c.id)
    w.edit(add, "Title")
    w.tl.selected = set(ids)
    w.seek(frame)
    return ids[0], p


def test_keys_from_keeps_other_keys():
    p = Project(320, 180)
    c = p.add_title("text", "v1", 10, 30)
    c.props["keys"] = {"x": ((0, 5.0, "linear"), (25, 9.0, "linear"))}
    out = matchmove.keys_from(c, {12: (0.0, 0.0), 13: (0.1, -0.1)}, 12, 320, 180)
    assert out["x"][1:3] == ((2, 5.0 + (9 - 5) * 2 / 25, "linear"), (3, round(5.0 + (9 - 5) * 2 / 25 + 32, 2), "linear"))
    assert out["x"][0][0] == 0 and out["x"][-1][0] == 25       # keys outside the tracked frames stay
    assert out["y"][-1] == (3, 18.0, "linear")                 # a spot moving up the screen: Y goes up


def test_needs_a_follower_over_video():
    p = Project(320, 180)
    with pytest.raises(EditError):
        matchmove.pick(p, [], 0)
    c = p.add_title("text", "v1", 0, 20)
    with pytest.raises(EditError):                             # nothing under it
        matchmove.pick(p, [c.id], 5)


@pytest.mark.parametrize("start", [0, 20])
def test_title_follows_the_square(win, start):
    cid, p = place_title(win, start)
    win.match_move()
    c = win.project.find(cid)[1]
    xs = dict((k[0], k[1]) for k in keys.of(c, "x"))
    assert sorted(xs) == list(range(FRAMES))                   # a key on every frame, both ways from the playhead
    for f in (0, 10, 30, FRAMES - 1):
        assert xs[f] / win.project.width + 0.5 == pytest.approx(square_x(f), abs=3 / VW)
    ys = [k[1] for k in keys.of(c, "y")]
    assert max(ys) - min(ys) < 2 / 180 * win.project.height    # the square only moves across
    win.undo()
    assert not keys.of(win.project.find(cid)[1], "x")


def test_says_why(win):
    win.tl.selected = set()
    win.match_move()
    assert win.said_list and "Choose" in win.said_list[-1]
