"""Resolve's Text: Stroke (0.135.0): an outline of `stroke` pixels in `stroke_color` round every letter, under the
fill, scaled with the render size; switched and coloured from the inspector's TITLE tab, one Undo step each."""
import numpy as np
from PySide6.QtGui import QColor

from test_titles_window import drop, top, win  # noqa: F401 (the window fixture)

from pr7ve import titles
from pr7ve.project import TITLE

W, H = 640, 360


def arr(img):
    img = img.convertToFormat(img.Format.Format_RGBA8888)
    return np.frombuffer(img.constBits(), np.uint8).reshape(img.height(), img.width(), 4).astype(int)


def values(**kw):
    return {**TITLE, "text": "I", "size": 200.0, "shadow": 0.0, **kw}


def test_the_outline_rings_the_letter(qapp):
    plain = arr(titles.render(values(), W, H, W, H))
    stroked = arr(titles.render(values(stroke=10.0, stroke_color="#DE0639"), W, H, W, H))
    letter = plain[..., 3] > 250
    ring = (stroked[..., 3] > 250) & ~(plain[..., 3] > 5)
    assert letter.any() and ring.any()
    # the fill is unchanged on top; the ring is the stroke colour
    assert np.abs(stroked[letter][:, :3] - plain[letter][:, :3]).max() <= 4     # CI's fonts round edges by 3
    red = stroked[ring][:, :3]
    assert np.abs(red - [0xDE, 0x06, 0x39]).max(axis=1).mean() < 4
    # about `stroke` pixels wide: the row through the letter's middle
    y = int(np.nonzero(letter.any(axis=1))[0].mean())
    xs = np.nonzero(letter[y])[0]
    rs = np.nonzero(ring[y])[0]
    assert abs((xs.min() - rs.min()) - 10) <= 1.5 and abs((rs.max() - xs.max()) - 10) <= 1.5


def test_twice_the_size_twice_the_outline(qapp):
    big = arr(titles.render(values(stroke=6.0), W * 2, H * 2, W, H))
    plain = arr(titles.render(values(), W * 2, H * 2, W, H))
    y = H
    ring = np.nonzero((big[y, :, 3] > 250) & ~(plain[y, :, 3] > 5))[0]
    letter = np.nonzero(plain[y, :, 3] > 250)[0]
    assert abs((letter.min() - ring.min()) - 12) <= 1.5


def test_no_stroke_draws_what_it_drew_before(qapp):
    a = arr(titles.render(values(), W, H, W, H))
    b = arr(titles.render(values(stroke=0.0, stroke_color="#E8641E"), W, H, W, H))
    assert (a == b).all()


def test_the_title_tab_switches_and_colours_it(win):
    drop(win, "text", top(win), 0)
    c = win.project.track(top(win)).clips[0]
    panel = win.inspector.title
    depth = len(win.history.undo_stack)
    panel.stroke_switch.mousePressEvent(None)                 # STROKE on: 4 pixels
    assert c.props["stroke"] == 4.0
    panel.stroke_colour.chosen.emit("#E8641E")
    assert c.props["stroke_color"] == "#E8641E"
    assert len(win.history.undo_stack) == depth + 2
    win.undo()
    win.undo()
    assert float(win.project.track(top(win)).clips[0].props.get("stroke", 0.0)) == 0.0
