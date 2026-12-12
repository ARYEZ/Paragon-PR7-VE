"""Resolve's Retime and Scaling > Scaling (0.58.0) on a real 180 x 320 (vertical) clip in a 320 x 180 project, read back
from the built timeline: Fit pillarboxes, Fill covers the frame without squashing (checked on a picture with a stripe
at a known place), Stretch fills it squashed, Crop shows the pixels 1:1; zoom and position still work on top, the
choice is a clip setting saved with the project, and same-shape media are left alone."""
import pytest

from pr7ve import build, sample, scaling
from pr7ve.project import Project

W, H = 320, 180


@pytest.fixture
def tall(tmp_path):
    path = tmp_path / "tall.mp4"
    sample.write(str(path), [("#00ff00", 20)], 0, (180, 320))
    return path


def clip_of(eng, path, mode, **props):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    mid = m.id if hasattr(m, "id") else m
    c = p.place(mid, "v1", None, 0, 0, 9)[0]
    if mode:
        c.props["scaling"] = mode
    c.props.update(props)
    return p, c


def extent(eng, p):
    pic = build.Timeline(eng, p).producer.picture(3)
    xs = [x for x in range(W) if pic.pixel(x, 90)[1] > 128]
    ys = [y for y in range(H) if pic.pixel(160, y)[1] > 128]
    return (xs[0], xs[-1]) if xs else None, (ys[0], ys[-1]) if ys else None


def near(a, b, tol=3):
    return a is not None and abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol


def test_the_four_modes(eng, tall):
    p, _c = clip_of(eng, tall, "")                                     # Project Settings = Fit: pillarboxed
    xs, ys = extent(eng, p)
    assert near(xs, (109, 210)) and near(ys, (0, 179))
    p, _c = clip_of(eng, tall, "stretch")
    xs, ys = extent(eng, p)
    assert near(xs, (0, 319)) and near(ys, (0, 179))
    p, _c = clip_of(eng, tall, "fill")
    xs, ys = extent(eng, p)
    assert near(xs, (0, 319)) and near(ys, (0, 179))
    p, _c = clip_of(eng, tall, "crop")                                  # 180 wide, 1:1, centred
    xs, ys = extent(eng, p)
    assert near(xs, (70, 249)) and near(ys, (0, 179))


def test_fill_keeps_proportions(eng, tmp_path):
    # a vertical picture with an orange band across rows 150..169 of 320: filled into 320 x 180 at 320 / 180 x,
    # the picture is 569 tall, centred (top at -194.4): the band lands at 150 * 1.778 - 194.4 = 72 .. 106
    from PySide6.QtGui import QColor, QImage, QPainter
    img = QImage(180, 320, QImage.Format.Format_RGB32)
    img.fill(QColor("#000000"))
    q = QPainter(img)
    q.fillRect(0, 150, 180, 20, QColor("#FF8000"))
    q.end()
    path = tmp_path / "band.png"
    assert img.save(str(path))
    p, _c = clip_of(eng, path, "fill")
    pic = build.Timeline(eng, p).producer.picture(3)
    rows = [y for y in range(H) if pic.pixel(160, y)[0] > 128]
    assert rows and abs(rows[0] - 72) <= 3 and abs(rows[-1] - 106) <= 3
    p, _c = clip_of(eng, path, "stretch")                               # squashed: rows 150..169 of 320 -> 84..95
    pic = build.Timeline(eng, p).producer.picture(3)
    rows = [y for y in range(H) if pic.pixel(160, y)[0] > 128]
    assert rows and abs(rows[0] - 84) <= 2 and abs(rows[-1] - 95) <= 2


def test_zoom_and_position_on_top(eng, tall):
    p, _c = clip_of(eng, tall, "crop", zoom=0.5, x=40.0)               # half size: 90 wide, moved 40 right
    xs, _ys = extent(eng, p)
    assert near(xs, (155, 244))


def test_left_alone_and_saved(eng, tmp_path, tall):
    same = tmp_path / "wide.mp4"
    sample.write(str(same), [("#00ff00", 20)], 0, (320, 180))
    p, c = clip_of(eng, same, "fill")
    assert scaling.active(c, p.media[c.media], p) is None              # same shape: nothing to do
    p, c = clip_of(eng, tall, "fill")
    assert Project.from_dict(p.to_dict()).find(c.id)[1].get("scaling") == "fill"
    assert c.get("scaling") == "fill" and Project(W, H).__class__ is Project


@pytest.fixture
def win(qapp, tall):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w.resize(1400, 900)
    w.show()
    w.import_media([str(tall)])
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def test_inspector_scaling_is_one_undo_step(qapp, win):
    win.append_media("m1")
    cid = win.project.video_tracks()[0].clips[0].id
    win.tl.selected = {cid}
    win._rebuild()
    qapp.processEvents()
    box = win.inspector.scale_mode
    box.setCurrentIndex(box.findData("fill"))
    assert win.project.find(cid)[1].get("scaling") == "fill"
    win.acts["undo"].trigger()
    assert win.project.find(cid)[1].get("scaling") == ""
    win.acts["redo"].trigger()
    assert box.currentData() == "fill"
