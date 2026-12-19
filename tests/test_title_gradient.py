"""Text+ gradient fill (0.332.0): the letters run from their own colour to `fill_end` across the whole text block,
in the direction `fill_angle`; switched and coloured from the inspector's TITLE tab, one Undo step each."""
import numpy as np

from test_titles_window import drop, top, win  # noqa: F401 (the window fixture)

from pr7ve import titles
from pr7ve.project import TITLE

W, H = 640, 360


def arr(img):
    img = img.convertToFormat(img.Format.Format_RGBA8888)
    return np.frombuffer(img.constBits(), np.uint8).reshape(img.height(), img.width(), 4).astype(int)


def values(**kw):
    return {**TITLE, "text": "I", "size": 260.0, "shadow": 0.0, "color": "#F4B49A", **kw}


def letter_rows(a):
    solid = a[..., 3] > 250
    ys = np.nonzero(solid.any(axis=1))[0]
    return solid, ys


def test_top_to_bottom_runs_from_the_colour_to_the_end(qapp):
    a = arr(titles.render(values(fill_end="#DE0639"), W, H, W, H))
    solid, ys = letter_rows(a)
    top_row = a[ys.min() + 3][solid[ys.min() + 3]][:, :3].mean(axis=0)
    low_row = a[ys.max() - 3][solid[ys.max() - 3]][:, :3].mean(axis=0)
    # near the top the pale peach, near the foot the red; the green falls steadily between
    assert top_row[1] > 120 and low_row[1] < 60 and top_row[1] - low_row[1] > 90
    greens = [a[y][solid[y]][:, 1].mean() for y in range(ys.min() + 3, ys.max() - 3, 10)]
    assert all(b <= g + 2 for g, b in zip(greens, greens[1:]))


def test_the_angle_turns_it(qapp):
    a = arr(titles.render(values(text="IIII", fill_end="#DE0639", fill_angle=0.0), W, H, W, H))
    solid = a[..., 3] > 250
    xs = np.nonzero(solid.any(axis=0))[0]
    left = a[:, xs.min() + 2][solid[:, xs.min() + 2]][:, 1].mean()
    right = a[:, xs.max() - 2][solid[:, xs.max() - 2]][:, 1].mean()
    assert left > right + 60                            # left to right: peach on the left, red on the right
    # every row of the letter is the same colour at a given column (nothing changes top to bottom)
    col = a[:, xs.min() + 2][solid[:, xs.min() + 2]][:, :3]
    assert np.abs(col - col.mean(axis=0)).max() <= 3


def test_lines_share_one_gradient(qapp):
    a = arr(titles.render(values(text="I\nI", size=120.0, fill_end="#DE0639"), W, H, W, H))
    solid, ys = letter_rows(a)
    rows = [y for y in ys if solid[y].any()]
    first = a[rows[2]][solid[rows[2]]][:, 1].mean()
    last = a[rows[-3]][solid[rows[-3]]][:, 1].mean()
    assert first - last > 100                           # the second line ends red, the first starts peach


def test_off_draws_what_it_drew_before(qapp):
    a = arr(titles.render(values(), W, H, W, H))
    b = arr(titles.render(values(fill_end="", fill_angle=30.0), W, H, W, H))
    assert (a == b).all()


def test_the_title_tab_switches_and_colours_it(win):
    drop(win, "text", top(win), 0)
    c = win.project.track(top(win)).clips[0]
    panel = win.inspector.title
    depth = len(win.history.undo_stack)
    panel.gradient_switch.mousePressEvent(None)
    assert c.props["fill_end"] == "#DE0639"
    panel.fill_end.chosen.emit("#E8641E")
    assert c.props["fill_end"] == "#E8641E"
    assert len(win.history.undo_stack) == depth + 2
    win.undo()
    win.undo()
    assert not win.project.track(top(win)).clips[0].props.get("fill_end")
