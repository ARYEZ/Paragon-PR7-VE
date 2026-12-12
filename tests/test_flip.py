"""Resolve's Transform > Flip Horizontal / Vertical (0.60.0), read back from the built timeline on a picture whose
left and right (and top and bottom) differ; Crop Left still cuts the left of what's shown; the inspector keys are one
Undo step each."""
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, edits
from pr7ve.project import Project

W, H = 320, 180
RED, ORANGE, PEARL = (220, 20, 40), (240, 120, 20), (235, 230, 225)


@pytest.fixture
def quarters(tmp_path):
    """Top-left red, top-right orange, the bottom half pearl."""
    img = QImage(W, H, QImage.Format.Format_RGB32)
    for x in range(W):
        for y in range(H):
            c = PEARL if y >= H // 2 else (RED if x < W // 2 else ORANGE)
            img.setPixelColor(x, y, QColor(*c))
    path = tmp_path / "quarters.png"
    assert img.save(str(path))
    return path


def picture(eng, path, **props):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 9)[0]
    c.props.update(props)
    return build.Timeline(eng, p).producer.picture(3)


def near(rgb, want, tol=30):
    return all(abs(a - b) <= tol for a, b in zip(rgb[:3], want))


@pytest.fixture(scope="module")
def eng():
    from pr7ve import mlt
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


def test_not_flipped(eng, quarters):
    pic = picture(eng, quarters)
    assert near(pic.pixel(40, 40), RED) and near(pic.pixel(280, 40), ORANGE) and near(pic.pixel(160, 150), PEARL)


def test_horizontal_swaps_left_and_right(eng, quarters):
    pic = picture(eng, quarters, flip_h=True)
    assert near(pic.pixel(40, 40), ORANGE) and near(pic.pixel(280, 40), RED) and near(pic.pixel(160, 150), PEARL)


def test_vertical_turns_it_upside_down(eng, quarters):
    pic = picture(eng, quarters, flip_v=True)
    assert near(pic.pixel(40, 150), RED) and near(pic.pixel(280, 150), ORANGE) and near(pic.pixel(160, 30), PEARL)


def test_both_and_crop_left_cuts_what_is_shown(eng, quarters):
    pic = picture(eng, quarters, flip_h=True, flip_v=True)
    assert near(pic.pixel(40, 150), ORANGE) and near(pic.pixel(280, 150), RED)
    pic = picture(eng, quarters, flip_h=True, crop_l=100.0)
    assert max(pic.pixel(40, 40)[:3]) < 20                 # cut: black
    assert near(pic.pixel(130, 40), ORANGE) and near(pic.pixel(280, 40), RED)


def test_saved_and_pasted():
    p = Project(W, H)
    assert "flip" in edits.GROUPS and edits.GROUPS["flip"][2] == ("flip_h", "flip_v")
    q = Project.from_dict(p.to_dict())
    assert q is not None


@pytest.fixture
def win(qapp, quarters):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.import_media([str(quarters)])
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def test_inspector_keys_are_one_undo_step_each(qapp, win):
    win.append_media("m1")
    cid = win.project.video_tracks()[0].clips[0].id
    win.tl.selected = {cid}
    win._rebuild()
    qapp.processEvents()
    win.inspector.flip_keys["flip_h"].click()
    assert win.project.find(cid)[1].get("flip_h") is True
    win.inspector.flip_keys["flip_v"].click()
    assert win.project.find(cid)[1].get("flip_v") is True
    win.acts["undo"].trigger()
    assert win.project.find(cid)[1].get("flip_v") is False and win.project.find(cid)[1].get("flip_h") is True
    win.acts["undo"].trigger()
    assert not win.project.find(cid)[1].get("flip_h")
    assert not win.inspector.flip_keys["flip_h"].isChecked()
    win.acts["redo"].trigger()
    assert win.inspector.flip_keys["flip_h"].isChecked()
    assert not win.said
