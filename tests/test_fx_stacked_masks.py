"""Stacked mask effects (0.226.0's fix): MLT's mask_apply handed its picture back without the frame's format, so a
Screen-blended effect (Glow, Halation, Light Rays, Lens Reflections) placed after any other mask pair on a clip laid
the plain picture over itself: the whole dark background turned lighter and the effect's own light was missing.
`mlt.Producer.attach` names the format from a producer's second mask_apply on. Read from real renders."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, fx, mlt
from pr7ve.project import Project

W, H = 320, 180
GLOW = ("glow", dict(threshold=70.0, spread=30.0, gain=150.0))
HALATION = ("halation", dict(threshold=70.0, spread=30.0, amount=150.0))
TILT = ("tilt_shift", {})
EDGES = ("sharpen_edges", {})
REFLECTIONS = ("lens_reflections", dict(threshold=70.0, brightness=150.0, softness=20.0))
RAYS = ("light_rays", dict(threshold=70.0, length=80.0, brightness=150.0))
BG = 20


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


@pytest.fixture
def light(qapp, tmp_path):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(BG, BG, BG))
    q = QPainter(img)
    q.setBrush(QColor(235, 235, 235))
    q.setPen(QColor(235, 235, 235))
    q.drawEllipse(52, 32, 16, 16)
    q.end()
    path = tmp_path / "light.png"
    assert img.save(str(path))
    return path


def render(eng, path, effects):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    c.props["fx"] = [{**fx.new(k), **v} for k, v in effects]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float)


@pytest.mark.parametrize("first", [TILT, EDGES, GLOW, HALATION], ids=lambda e: e[0])
def test_a_glow_after_another_mask_effect_keeps_the_dark_dark(eng, light, first):
    a = render(eng, light, [first, GLOW])
    assert abs(a[150, 40] - BG).max() <= 2                     # was 38: the plain picture screened over itself
    assert abs(a[5, 300] - BG).max() <= 2


def test_halation_after_glow_still_adds_its_red_fringe(eng, light):
    glow = render(eng, light, [GLOW])
    both = render(eng, light, [GLOW, HALATION])
    near = both[40, 72]
    assert near[0] > glow[40, 72][0] + 10                      # more light than the glow alone
    assert near[0] > near[2] + 10                              # and red, not grey
    assert abs(both[150, 40] - BG).max() <= 2


def test_light_rays_after_glow_still_draws_its_rays(eng, light):
    alone = render(eng, light, [RAYS])
    both = render(eng, light, [GLOW, RAYS])
    glow = render(eng, light, [GLOW])
    gain = alone.mean(axis=2) - glow.mean(axis=2)                # where the rays light more than the glow does
    y, x = np.unravel_index(np.argmax(gain), gain.shape)
    assert gain[y, x] > 10
    assert both[y, x].mean() > glow[y, x].mean() + 0.5 * gain[y, x]   # was only the plain picture screened over itself
    assert abs(both[150, 300] - BG).max() <= 2


def test_lens_reflections_after_glow_draws_its_ghosts(eng, light):
    alone = render(eng, light, [REFLECTIONS])
    both = render(eng, light, [GLOW, REFLECTIONS])
    ghost = np.unravel_index(np.argmax(alone[90:, 160:].mean(axis=2)), alone[90:, 160:, 0].shape)
    y, x = ghost[0] + 90, ghost[1] + 160
    assert alone[y, x].mean() > BG + 40
    assert both[y, x].mean() > BG + 40
    assert abs(both[150, 40] - BG).max() <= 2


def test_one_mask_effect_is_left_exactly_as_it_was(eng, light, monkeypatch):
    plain = render(eng, light, [HALATION])
    monkeypatch.setattr(mlt, "STACKED_MASK_FORMAT", "yuv422")
    seen = []
    real = mlt.Producer.attach

    def spy(self, f):
        real(self, f)
        if f["mlt_service"] == "mask_apply":
            seen.append(f["mlt_image_format"])
    monkeypatch.setattr(mlt.Producer, "attach", spy)
    again = render(eng, light, [HALATION])
    assert seen == ["rgba"]                                    # the only pair keeps MLT's default
    assert np.array_equal(plain, again)
    seen.clear()
    render(eng, light, [GLOW, HALATION])
    assert seen == ["rgba", "yuv422"]
