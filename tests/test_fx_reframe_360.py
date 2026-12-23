"""360° Reframe (0.464.0): a flat view out of an equirectangular picture through FFmpeg's v360. A made-up 360° scene:
four 90° bands of longitude in four family colours and a pearl sky above 45° up; each view direction must show the
band (or the sky) that lies there."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, fx, mlt
from pr7ve.project import Project

W, H = 320, 180
EW, EH = 720, 360                        # the 360° picture: 2:1, 0.5° a pixel
BANDS = [(222, 6, 57), (255, 122, 26), (240, 98, 146), (60, 50, 55)]   # longitudes -180..-90, -90..0, 0..90, 90..180
SKY = (246, 238, 234)


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


@pytest.fixture(scope="module")
def pano(tmp_path_factory):
    img = QImage(EW, EH, QImage.Format.Format_RGB32)
    for x in range(EW):
        band = QColor(*BANDS[min(3, x * 4 // EW)])
        for y in range(EH):
            img.setPixelColor(x, y, QColor(*SKY) if y < EH // 4 else band)
    path = tmp_path_factory.mktemp("pano") / "pano.png"
    assert img.save(str(path))
    return path


def middle(eng, path, **params):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    c.props["fx"] = [{**fx.new("reframe_360"), **params}]
    tl = build.Timeline(eng, p)
    assert not tl.problems
    pic = tl.producer.picture(5, W, H)
    rgb = np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(int)
    return rgb[H // 2 - 3:H // 2 + 4, W // 2 - 3:W // 2 + 4].reshape(-1, 3).mean(axis=0)


def near(got, want, tol=30):
    return max(abs(a - b) for a, b in zip(got, want)) <= tol


@pytest.mark.parametrize("yaw,band", [(-135, 0), (-45, 1), (45, 2), (135, 3)])
def test_pan_turns_round(eng, pano, yaw, band):
    assert near(middle(eng, pano, yaw=yaw), BANDS[band])


def test_tilt_looks_up(eng, pano):
    assert near(middle(eng, pano, yaw=45, pitch=70), SKY)
    assert near(middle(eng, pano, yaw=45, pitch=0), BANDS[2])


def test_fov_from_the_frame_shape():
    (_, a), = fx.reframe_360({"yaw": 0, "pitch": 0, "roll": 0, "fov": 90}, 16 / 9)
    assert float(a["av.h_fov"]) == pytest.approx(90)
    assert float(a["av.v_fov"]) == pytest.approx(58.7, abs=0.2)     # tan(v/2) = tan(45°) x 9/16
    (_, b), = fx.reframe_360({"yaw": 0, "pitch": 0, "roll": 0, "fov": 90}, 9 / 16)
    assert float(b["av.v_fov"]) > 90
