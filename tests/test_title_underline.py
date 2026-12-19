"""Resolve's Text Underline / Strikeout (0.320.0): the font's own lines under and through the text, in its colour,
switched from the inspector's TITLE tab (one Undo step each)."""
import numpy as np

from test_titles_window import drop, top, win  # noqa: F401 (the window fixture)

from pr7ve import titles
from pr7ve.project import TITLE

W, H = 640, 360


def arr(img):
    img = img.convertToFormat(img.Format.Format_RGBA8888)
    return np.frombuffer(img.constBits(), np.uint8).reshape(img.height(), img.width(), 4).astype(int)


def values(**kw):
    return {**TITLE, "text": "I I", "size": 120.0, "shadow": 0.0, **kw}


def rows(img):
    """Per row, how many pixels are drawn."""
    return (img[..., 3] > 200).sum(axis=1)


def test_underline_draws_a_line_below_the_letters(qapp):
    plain = arr(titles.render(values(), W, H, W, H))
    under = arr(titles.render(values(underline=True), W, H, W, H))
    ys = np.nonzero(rows(plain))[0]
    top, bottom = ys.min(), ys.max()
    new = (under[..., 3] > 200) & ~(plain[..., 3] > 200)
    ny = np.nonzero(new.any(axis=1))[0]
    assert len(ny) and ny.min() > bottom - 2                   # under the letters' foot
    # a line, not two letters: one row is drawn across the gap between them
    assert rows(under)[ny].max() > rows(plain)[top:bottom].max() * 3
    assert np.abs(under[new][:, :3] - 255).max() <= 2          # in the text's (white) colour


def test_strikeout_runs_through_the_middle(qapp):
    plain = arr(titles.render(values(), W, H, W, H))
    struck = arr(titles.render(values(strikeout=True), W, H, W, H))
    ys = np.nonzero(rows(plain))[0]
    top, bottom = ys.min(), ys.max()
    new = (struck[..., 3] > 200) & ~(plain[..., 3] > 200)
    ny = np.nonzero(new.any(axis=1))[0]
    assert len(ny) and top < ny.mean() < bottom


def test_the_title_tab_switches_them(win):
    drop(win, "text", top(win), 0)
    c = win.project.track(top(win)).clips[0]
    panel = win.inspector.title
    depth = len(win.history.undo_stack)
    panel.line_keys["underline"].click()
    assert c.props["underline"] is True
    panel.line_keys["strikeout"].click()
    assert c.props["strikeout"] is True
    assert len(win.history.undo_stack) == depth + 2
    win.undo()
    c = win.project.track(top(win)).clips[0]
    assert not c.get("strikeout") and c.get("underline")
    assert panel.line_keys["underline"].isChecked() and not panel.line_keys["strikeout"].isChecked()
