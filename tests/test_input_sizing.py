"""Resolve's Input Sizing (0.401.0): per clip, the clip's own picture zoomed, moved, turned and flipped before its
effects and the EDIT page's transform; outside it the track below shows. Real renders of a quartered card."""
import numpy as np
import pytest
from conftest import close_to
from test_fx_mirrors import BL, BR, TL, TR, H, W, card

from pr7ve import build, mlt, sizing
from pr7ve.project import EditError, Project


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


def render(eng, tmp_path, edit=None, **values):
    path = card(tmp_path)
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    if values:
        sizing.set_input(p, [c.id], **values)
    if edit:
        c.props.update(edit)
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float)


def at(img, x, y):
    return tuple(img[y, x])


def test_flip_and_zoom(eng, tmp_path):
    flipped = render(eng, tmp_path, flip_h=True)
    assert close_to(at(flipped, 40, 20), TR) and close_to(at(flipped, 280, 20), TL)
    zoomed = render(eng, tmp_path, zoom=2.0)                   # the middle quarter fills the frame
    assert close_to(at(zoomed, 20, 20), TL) and close_to(at(zoomed, 300, 160), BR)
    assert close_to(at(zoomed, 150, 80), TL) and close_to(at(zoomed, 170, 100), BR)


def test_position_leaves_the_track_below(eng, tmp_path):
    moved = render(eng, tmp_path, x=80.0, y=45.0)              # right and up, Y up
    assert at(moved, 40, 160) == pytest.approx((0, 0, 0), abs=12)      # uncovered: black underneath
    assert close_to(at(moved, 100, 20), TL) and close_to(at(moved, 260, 100), BR)


def test_before_the_edit_transform(eng, tmp_path):
    both = render(eng, tmp_path, edit={"zoom": 0.5}, flip_h=True)  # flipped first, then made half size
    assert close_to(at(both, 100, 60), TR) and close_to(at(both, 220, 60), TL)
    assert at(both, 20, 20) == pytest.approx((0, 0, 0), abs=12)


def test_values_and_window(qapp, tmp_path):
    p = Project(W, H)
    c = p.add_title("solid", "v1", 0, 10)
    sizing.set_input(p, [c.id], zoom=20.0, rotation=0.0)
    assert c.props["input_sizing"] == {"zoom": 10.0}           # clamped, defaults left out
    sizing.reset_input(p, [c.id])
    assert "input_sizing" not in c.props
    with pytest.raises(EditError):
        sizing.set_input(p, [c.id], wobble=1.0)
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w._autosave.stop()
    try:
        cid = w.project.add_title("solid", "v1", 0, 10).id
        w.tl.selected = {cid}
        w.input_sizing({"zoom": 1.5, "flip_v": True})
        assert sizing.input_values(w.project.find(cid)[1])["flip_v"] is True
        w.undo()
        assert not sizing.input_active(w.project.find(cid)[1])
        assert "inputsizing" in w.acts and "resetinputsizing" in w.acts
    finally:
        w.close()
