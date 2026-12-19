"""Resolve's Output Sizing (0.294.0): one zoom / position / rotation / flip for the whole timeline, read back from the
built timeline on a picture whose quarters differ; it comes after the clips and before Output Blanking; per timeline;
saved; the Color menu's dialog, reset and Undo."""
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, sizing, timelines
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError, Project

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


@pytest.fixture(scope="module")
def eng():
    from pr7ve import mlt
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


def project(eng, path):
    p = Project(W, H)
    timelines.ensure(p)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    p.place(m.id, "v1", None, 0, 0, 9)
    return p


def picture(eng, p):
    return build.Timeline(eng, p).producer.picture(3)


def near(rgb, want, tol=30):
    return all(abs(a - b) <= tol for a, b in zip(rgb[:3], want))


def test_values_are_tidied():
    p = Project(W, H)
    assert sizing.values(p) == sizing.DEFAULTS and not sizing.active(p)
    sizing.change(p, zoom=50, flip_h=1, x=0)
    assert p.output_sizing == {"zoom": 10.0, "flip_h": True}            # clamped, defaults left out
    with pytest.raises(EditError):
        sizing.change(p, skew=3)
    sizing.reset(p)
    assert p.output_sizing == {}


def test_plain_and_flipped(eng, quarters):
    p = project(eng, quarters)
    pic = picture(eng, p)
    assert near(pic.pixel(40, 40), RED) and near(pic.pixel(280, 40), ORANGE)
    sizing.change(p, flip_h=True)
    pic = picture(eng, p)
    assert near(pic.pixel(40, 40), ORANGE) and near(pic.pixel(280, 40), RED) and near(pic.pixel(160, 150), PEARL)
    sizing.change(p, flip_h=False, flip_v=True)
    pic = picture(eng, p)
    assert near(pic.pixel(40, 150), RED) and near(pic.pixel(160, 30), PEARL)


def test_zoom_and_position_move_the_whole_picture(eng, quarters):
    p = project(eng, quarters)
    sizing.change(p, zoom=2.0)                    # the middle doubled: the top-left quarter fills the top-left
    pic = picture(eng, p)
    assert near(pic.pixel(100, 30), RED) and near(pic.pixel(220, 30), ORANGE) and near(pic.pixel(160, 170), PEARL)
    assert near(pic.pixel(5, 5), RED)             # the corner now shows red from nearer the middle
    sizing.change(p, zoom=1.0, x=W // 2)          # half a frame to the right: black comes in on the left
    pic = picture(eng, p)
    assert near(pic.pixel(40, 40), (0, 0, 0), 12) and near(pic.pixel(200, 40), RED)


def test_comes_before_blanking(eng, quarters):
    from pr7ve import blanking
    p = project(eng, quarters)
    p.blanking = blanking.normal(2.39)
    sizing.change(p, zoom=0.5)                    # the picture shrinks, the bars stay on the frame's edges
    pic = picture(eng, p)
    assert near(pic.pixel(160, 2), (0, 0, 0), 12) and near(pic.pixel(160, 177), (0, 0, 0), 12)
    assert near(pic.pixel(5, 90), (0, 0, 0), 12) and not near(pic.pixel(120, 70), (0, 0, 0), 12)


def test_per_timeline_and_saved(eng, quarters):
    p = project(eng, quarters)
    sizing.change(p, zoom=1.5)
    first = p.timeline
    other = timelines.new(p)
    assert p.output_sizing == {}
    sizing.change(p, rotation=10)
    copy = timelines.duplicate(p, other)
    timelines.switch(p, first)
    assert p.output_sizing == {"zoom": 1.5}
    timelines.switch(p, copy)
    assert p.output_sizing == {"rotation": 10.0}
    again = Project.from_dict(p.to_dict())
    assert again.output_sizing == {"rotation": 10.0}


@pytest.fixture
def win(qapp, quarters):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.resize(1400, 900)
    w.show()
    w.import_media([str(quarters)])
    w.append_media("m1")
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def test_window_dialog_reset_and_undo(win):
    asked = []
    win.answers["output_sizing"] = lambda values: asked.append(values) or {**values, "zoom": 2.0, "flip_h": True}
    steps = len(win.history.undo_stack)
    win.acts["outputsizing"].trigger()
    assert asked[0] == sizing.DEFAULTS
    assert win.project.output_sizing == {"zoom": 2.0, "flip_h": True}
    assert len(win.history.undo_stack) == steps + 1
    win.answers["output_sizing"] = lambda values: None                   # cancelled: nothing changes
    win.acts["outputsizing"].trigger()
    assert len(win.history.undo_stack) == steps + 1
    win.acts["resetoutputsizing"].trigger()
    assert win.project.output_sizing == {}
    win.undo()
    assert win.project.output_sizing == {"zoom": 2.0, "flip_h": True}
