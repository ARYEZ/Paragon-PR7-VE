"""Project Settings > Mismatched resolution files (0.447.0, Resolve's): what a clip whose Scaling is "Project
Settings" does with a picture of another shape. A 4:3 picture in a 16:9 project: Fit leaves bars (the default, as
before), Scale full frame with crop fills the frame, Stretch fills it squashed; a clip's own Scaling still wins.
Saved with the project (old files: Fit), set from the dialog as one Undo step."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, mlt, scaling
from pr7ve.project import Project
from test_window import win  # noqa: F401  (the window fixture)

W, H = 320, 180


@pytest.fixture(scope="module")
def square(tmp_path_factory, qapp):
    img = QImage(240, 180, QImage.Format.Format_RGB888)            # 4:3, pearl
    img.fill(QColor(230, 226, 222))
    path = tmp_path_factory.mktemp("mm") / "four_three.png"
    img.save(str(path))
    return path


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


def picture(eng, path, mismatch, own=""):
    p = Project(W, H)
    p.mismatch = mismatch
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    if own:
        c.props["scaling"] = own
    pic = build.Timeline(eng, p).producer.picture(3, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(int)


def test_each_choice(eng, square):
    fit = picture(eng, square, "fit")
    assert fit[90, 10].max() < 20 and fit[90, 160].min() > 200        # bars left and right
    for how in ("fill", "stretch"):
        full = picture(eng, square, how)
        assert full[90, 4].min() > 200 and full[90, 315].min() > 200, how   # the frame covered
    own = picture(eng, square, "fill", own="fit")                    # the clip's own choice wins
    assert own[90, 10].max() < 20
    p = Project(W, H)
    assert scaling.project_mode(p) == "fit"
    p.mismatch = "crop"
    assert Project.from_dict(p.to_dict()).mismatch == "crop"
    d = p.to_dict()
    d.pop("mismatch")
    assert Project.from_dict(d).mismatch == "fit"


def test_the_dialog_sets_it(win):  # noqa: F811
    p = win.project
    win.answers["project_settings"] = {"width": p.width, "height": p.height, "fps": tuple(p.fps), "live_save": False,
                                       "backups": True, "minutes": 10, "keep": 20, "mismatch": "fill"}
    win.project_settings()
    assert win.project.mismatch == "fill"
    win.undo()
    assert win.project.mismatch == "fit"
