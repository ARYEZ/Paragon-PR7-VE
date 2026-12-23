"""Project Settings > Image Scaling > Resize Filter: the project's choice reaches MLT's scaler (each track's affine)
in the viewer and in a render. A 1 px white line scaled up 5x: Sharper (bicubic) has steeper edges than Bilinear (the
default, unchanged from earlier versions). Saved with the project, one Undo step."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, mlt, project_settings
from pr7ve.project import Project
from test_window import win  # noqa: F401  (the window fixture)


@pytest.fixture(scope="module")
def line(tmp_path_factory, qapp):
    img = QImage(64, 36, QImage.Format.Format_RGB888)
    img.fill(QColor("black"))
    p = QPainter(img)
    p.fillRect(30, 0, 1, 36, QColor("white"))
    p.end()
    path = tmp_path_factory.mktemp("rs") / "line.png"
    img.save(str(path))
    return path


def row(eng, p, path):
    t = build.Timeline(eng, p)
    pic = t.producer.picture(0)
    a = np.frombuffer(bytes(pic.rgba), np.uint8).reshape(pic.height, pic.width, 4)
    return a[pic.height // 2, :, 0].astype(int)


def project_with(path, eng, how):
    p = Project()
    p.width, p.height = 320, 180
    p.resize_filter = how
    m = p.add_media(str(path), build.probe(eng, str(path)))
    p.place(m.id, p.video_tracks()[0].id, None, 0)
    return p


def test_sharper_is_steeper(line):
    got = {}
    for how in project_settings.RESIZE_FILTERS:
        eng = mlt.Engine(320, 180, (25, 1))
        got[how] = row(eng, project_with(line, eng, how), line)
        assert eng.rescale == project_settings.RESIZE_FILTERS[how][1]
    s, b = got["sharper"], got["bilinear"]
    assert not np.array_equal(s, b)
    assert np.abs(np.diff(s)).max() > np.abs(np.diff(b)).max()        # bicubic's edges are steeper
    assert abs(int(s.sum()) - int(b.sum())) < 0.1 * b.sum()            # the same light, shaped differently


def test_saved_and_old_projects_keep_bilinear(line):
    p = Project()
    assert p.resize_filter == "bilinear"
    p.resize_filter = "sharper"
    assert Project.from_dict(p.to_dict()).resize_filter == "sharper"
    d = p.to_dict()
    d.pop("resize_filter")
    assert Project.from_dict(d).resize_filter == "bilinear"


def test_the_dialog_sets_it(win):  # noqa: F811
    p = win.project
    win.answers["project_settings"] = {"width": p.width, "height": p.height, "fps": tuple(p.fps), "live_save": False,
                                       "backups": True, "minutes": 10, "keep": 20, "resize": "sharper"}
    win.project_settings()
    assert win.project.resize_filter == "sharper" and win.engine.rescale == "bicubic"
    win.undo()
    assert win.project.resize_filter == "bilinear" and win.engine.rescale == "bilinear"
