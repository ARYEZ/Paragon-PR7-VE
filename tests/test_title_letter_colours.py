"""Text+ character level styling (0.408.0): letters chosen in the TITLE tab's text take their own colour, drawn on
top of the title's fill, across lines; saved with the clip, one Undo step; nothing selected is refused."""
import numpy as np
import pytest

from test_titles_window import drop, top, win  # noqa: F401 (the window fixture)

from pr7ve import titles
from pr7ve.project import TITLE

W, H = 640, 360
ORANGE = (0xFF, 0x7A, 0x1A)


def arr(img):
    img = img.convertToFormat(img.Format.Format_RGBA8888)
    return np.frombuffer(img.constBits(), np.uint8).reshape(img.height(), img.width(), 4).astype(int)


def values(**kw):
    return {**TITLE, "text": "II II\nII", "size": 100.0, "shadow": 0.0, **kw}


def coloured(img, rgb, cols=None) -> int:
    solid = img[..., 3] > 250
    near = (np.abs(img[..., :3] - np.array(rgb)).max(axis=2) <= 6) & solid
    return int(near[:, cols].sum() if cols is not None else near.sum())


def test_the_chosen_letters_take_their_colour(qapp):
    plain = arr(titles.render(values(), W, H, W, H))
    styled = arr(titles.render(values(spans=((3, 5, "#FF7A1A"),)), W, H, W, H))
    assert coloured(plain, ORANGE) == 0
    assert coloured(styled, ORANGE, slice(W // 2, W)) > 200          # the second "II" of the first line
    assert coloured(styled, ORANGE, slice(0, W // 2 - 30)) == 0       # the first stays white
    # the same letters, only recoloured (a refilled anti-aliased edge can turn solid)
    assert ((styled[..., 3] > 250) != (plain[..., 3] > 250)).sum() < (plain[..., 3] > 250).sum() * 0.05
    lines = arr(titles.render(values(spans=((6, 8, "#FF7A1A"),)), W, H, W, H))
    ys = np.nonzero((np.abs(lines[..., :3] - np.array(ORANGE)).max(axis=2) <= 6).any(axis=1))[0]
    ys_all = np.nonzero((plain[..., 3] > 250).any(axis=1))[0]
    assert ys.min() > (ys_all.min() + ys_all.max()) / 2             # the second line only


def test_spans_are_checked():
    v = values()
    assert titles.add_span(v, 5, 3, "#ff7a1a") == ((3, 5, "#FF7A1A"),)
    with pytest.raises(ValueError):
        titles.add_span(v, 2, 3, "#FF7A1A")                          # a space only
    with pytest.raises(ValueError):
        titles.add_span(v, 0, 2, "orange")
    assert titles.spans_of({"spans": [[0, 2, "#F4353A"], [4, 4, "#F4353A"], ["x"], [0, 1, "red"]]}) == \
        [(0, 2, "#F4353A")]


def test_the_title_tab_colours_the_selection(win):
    drop(win, "text", top(win), 0)
    panel = win.inspector.title
    panel.text.setPlainText("HELLO WORLD")
    c = panel.text.textCursor()
    c.setPosition(6)
    c.setPosition(11, c.MoveMode.KeepAnchor)
    panel.text.setTextCursor(c)
    depth = len(win.history.undo_stack)
    panel.style_letters("#FF7A1A")
    clip = win.project.track(top(win)).clips[0]
    assert [tuple(s) for s in clip.props["spans"]] == [(6, 11, "#FF7A1A")]
    assert len(win.history.undo_stack) == depth + 1
    said = []
    win.answers["say"] = lambda kind, text: said.append(text)
    c.clearSelection()
    panel.text.setTextCursor(c)
    panel.style_letters("#F4353A")
    assert said and len(win.history.undo_stack) == depth + 1
    panel.span_clear.click()
    assert not win.project.track(top(win)).clips[0].get("spans")
    win.undo()
    assert win.project.track(top(win)).clips[0].get("spans")
