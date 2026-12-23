"""Project Settings > Output color space (0.405.0, Resolve's Color Management): the timeline works in Rec.709
Gamma 2.4 and is turned into the chosen space at the end, in the viewer and in a render. Real pictures against the
conversion in Python (`outspace.convert`); saved with the project, one Undo step."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, deliver, mlt, outspace
from pr7ve.project import Project
from test_window import win  # noqa: F401  (the window fixture)

W, H = 160, 90
CARD = (200, 120, 60)


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


def project(eng, tmp_path, space):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(*CARD))
    path = tmp_path / "card.png"
    img.save(str(path))
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    p.place(m.id, "v1", None, 0, 0, 24)
    p.output_space = space
    return p


@pytest.mark.parametrize("space", list(outspace.SPACES))
def test_viewer_matches_the_conversion(eng, tmp_path, space):
    px = build.Timeline(eng, project(eng, tmp_path, space)).producer.picture(5, W, H).pixel(80, 45)[:3]
    want = outspace.convert(space, np.array(CARD) / 255) * 255
    assert np.abs(np.array(px) - want).max() <= 4, (space, px, want)


def test_known_values():
    grey = np.array([0.5, 0.5, 0.5])
    assert np.allclose(outspace.convert("rec709", grey), grey)
    assert outspace.convert("rec709_22", grey)[0] < 0.5 < outspace.convert("p3d65", grey)[0]   # 2.4 -> 2.2 / 2.6
    assert abs(outspace.convert("srgb", grey)[0] - 0.4725) < 0.001                  # sRGB's own curve
    red = outspace.convert("rec2020", np.array([1.0, 0.0, 0.0]))
    assert red[0] < 1 and red[1] > 0                                    # Rec.709 red sits inside Rec.2020's gamut


def test_render_and_file(eng, tmp_path):
    p = project(eng, tmp_path, "srgb")
    assert Project.from_dict(p.to_dict()).output_space == "srgb"
    assert Project.from_dict({**p.to_dict(), "output_space": "bogus"}).output_space == "rec709"
    s = deliver.Settings(name="out", folder=str(tmp_path), format="png", audio="none", hardware=False,
                         range="inout")
    deliver.render(job := deliver.make_job(p, s, (0, 0)))
    assert job.state == "done", job.note
    img = QImage(str(next((tmp_path / "out").glob("*.png"))))
    c = img.pixelColor(80, 45)
    want = outspace.convert("srgb", np.array(CARD) / 255) * 255
    assert np.abs(np.array([c.red(), c.green(), c.blue()]) - want).max() <= 4


def test_the_dialog_sets_it(win):  # noqa: F811
    p = win.project
    win.answers["project_settings"] = {"width": p.width, "height": p.height, "fps": tuple(p.fps), "live_save": False,
                                       "backups": True, "minutes": 10, "keep": 20, "resize": p.resize_filter,
                                       "space": "p3d65"}
    win.project_settings()
    assert win.project.output_space == "p3d65"
    win.undo()
    assert win.project.output_space == "rec709"
