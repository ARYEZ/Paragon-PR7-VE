"""Resolve FX Video Collage (0.237.0): each clip shrinks into one cell of a grid (columns x rows, a gap between),
so clips on several tracks make a collage over the tracks below. Real renders."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, effects, fx, mlt
from pr7ve.project import Project

W, H = 320, 180
RED, ORANGE, GREY = (222, 6, 57), (230, 110, 30), (70, 60, 64)


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


def card(tmp_path, name, colour):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(*colour))
    path = tmp_path / name
    assert img.save(str(path))
    return path


def frame(eng, p):
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float)


def place(eng, p, path, track, **params):
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, track, None, 0, 0, 24)[0]
    if params:
        c.props["fx"] = [{**fx.new("collage"), **params}]
    return c


def near(px, colour, tol=14):
    return np.abs(px - np.array(colour)).max() <= tol


def test_a_clip_goes_into_its_cell(eng, tmp_path):
    p = Project(W, H)
    place(eng, p, card(tmp_path, "red.png", RED), "v1", columns=2.0, rows=2.0, column=2.0, row=1.0, gap=0.0)
    img = frame(eng, p)
    assert near(img[40, 240], RED)                  # top right
    for y, x in ((40, 80), (140, 80), (140, 240)):
        assert img[y, x].max() < 20, (y, x, img[y, x])


def test_a_gap_shrinks_the_cell(eng, tmp_path):
    p = Project(W, H)
    place(eng, p, card(tmp_path, "red.png", RED), "v1", columns=2.0, rows=2.0, column=1.0, row=1.0, gap=10.0)
    img = frame(eng, p)
    assert near(img[45, 80], RED)                   # the cell's middle
    assert img[3, 3].max() < 20                     # the outer gap
    assert img[45, 158].max() < 20                  # the gap between the columns
    assert img[88, 80].max() < 20                   # and between the rows


def test_clips_on_tracks_make_a_collage(eng, tmp_path):
    p = Project(W, H)
    v2, v3 = p.add_track("video").id, p.add_track("video").id
    place(eng, p, card(tmp_path, "grey.png", GREY), "v1")
    place(eng, p, card(tmp_path, "red.png", RED), v2, columns=3.0, rows=1.0, column=1.0, row=1.0, gap=0.0)
    place(eng, p, card(tmp_path, "orange.png", ORANGE), v3, columns=3.0, rows=1.0, column=3.0, row=1.0, gap=0.0)
    img = frame(eng, p)
    assert near(img[90, 50], RED) and near(img[90, 160], GREY) and near(img[90, 270], ORANGE)


def test_one_cell_is_no_change(eng, tmp_path):
    assert fx.collage({**fx.new("collage"), "columns": 1.0, "rows": 1.0, "gap": 0.0}) == []
    assert fx.collage({**fx.new("collage"), "columns": 3.0, "rows": 2.0, "column": 9.0, "row": 9.0})  # clamped
    assert effects.preview("fx.collage") is not None
