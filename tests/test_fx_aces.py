"""ACES Transform (0.424.0): ACES code values through the effect's table on a real render. ACEScct's 18 % grey
(0.4135884) comes out near the fitted curve's mid grey, black stays black, a very bright value rolls off towards white
instead of clipping hard, ACEScc / ACEScg / ACES2065-1 read the same scene the same, and Exposure brightens it."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, effects, fx, mlt
from pr7ve.project import Project

W, H = 320, 180


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


def cct(lin):
    """Linear -> ACEScct (the encoding's own formula), to make test pictures."""
    return np.where(lin <= 0.0078125, 10.5402377416545 * lin + 0.0729055341958355,
                    (np.log2(np.maximum(lin, 1e-10)) + 9.72) / 17.52)


def render(eng, tmp_path, code, **params):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(*[int(round(c * 255)) for c in code]))
    path = tmp_path / "plate.png"
    assert img.save(str(path))
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    c.props["fx"] = [{**fx.new("aces"), **params}]
    pic = build.Timeline(eng, p).producer.picture(3, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[90, 160, :3].astype(float)


def test_grey_black_and_roll_off(eng, tmp_path):
    grey = cct(np.array([0.18] * 3))
    out = render(eng, tmp_path, grey)
    want = fx.aces_render(np.array([0.18] * 3)) * 255
    assert np.abs(out - want).max() <= 4
    assert 90 < out[1] < 140                                        # mid grey shown as a mid grey
    assert render(eng, tmp_path, cct(np.zeros(3))).max() <= 6
    hot = render(eng, tmp_path, cct(np.array([16.0] * 3)))
    assert 230 < hot.min() <= 255                                   # bright, still a little under white
    steps = [fx.aces_render(np.array([v] * 3))[0] for v in (1.0, 2.0, 4.0, 8.0)]
    assert steps == sorted(steps) and steps[0] < 0.85 and steps[3] - steps[2] < steps[1] - steps[0]   # a shoulder


def test_the_four_inputs_agree():
    lin = np.array([[0.05, 0.18, 0.6]])
    cc = np.where(lin < 2 ** -15, (np.log2(2 ** -16 + lin * 0.5) + 9.72) / 17.52, (np.log2(lin) + 9.72) / 17.52)
    ap0 = lin @ np.linalg.inv(np.array(fx.AP0_TO_AP1)).T
    for which, code in (("acescct", cct(lin)), ("acescc", cc), ("acescg", lin), ("aces2065", ap0)):
        assert np.allclose(fx.aces_decode(code, which), lin, atol=1e-6), which


def test_exposure_brightens(eng, tmp_path):
    grey = cct(np.array([0.18] * 3))
    assert render(eng, tmp_path, grey, exposure=1.0)[1] > render(eng, tmp_path, grey)[1] + 20


def test_tile(qapp):
    assert "fx.aces" in effects.FX_KINDS
