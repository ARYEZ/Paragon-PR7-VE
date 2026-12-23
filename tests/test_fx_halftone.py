"""Resolve FX Halftone (0.399.0): printed dots on paper, darker places getting bigger dots on a turned grid. Real
renders of flat cards against the rule in Python (`fx.halftone_cell` / `halftone_ink`)."""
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


def render(eng, tmp_path, colour, **params):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(*colour))
    path = tmp_path / f"c{'-'.join(map(str, colour))}.png"
    assert img.save(str(path))
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    c.props["fx"] = [{**fx.new("halftone"), **params}]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float)


def expected_ink(e, value):
    out = np.zeros((H, W), bool)
    for y in range(H):
        for x in range(W):
            out[y, x] = fx.halftone_ink(value, fx.halftone_cell(e, W, H, x, y)[2])
    return out


@pytest.mark.parametrize("grey, angle", [(64, 45.0), (128, 0.0), (192, 30.0)])
def test_dots_follow_the_rule(eng, tmp_path, grey, angle):
    e = {**fx.new("halftone"), "size": 5.0, "angle": angle}
    got = render(eng, tmp_path, (grey, grey, grey), size=5.0, angle=angle).mean(axis=2) < 128
    want = expected_ink(e, grey / 255)
    assert (got == want).mean() > 0.95                          # all but the dots' rims
    assert abs(got.mean() - want.mean()) < 0.03


def test_darker_means_more_ink(eng, tmp_path):
    ink = [(render(eng, tmp_path, (g, g, g)).mean(axis=2) < 128).mean() for g in (40, 120, 220)]
    assert ink[0] > ink[1] > ink[2]
    assert render(eng, tmp_path, (255, 255, 255)).min() > 240   # white paper stays bare


def test_colour_dots_per_channel(eng, tmp_path):
    out = render(eng, tmp_path, (230, 110, 30), color=1.0, size=5.0)
    red, green, blue = [(out[..., i] < 128).mean() for i in range(3)]
    assert red < green < blue                                    # the least red ink, the most blue
    mono = render(eng, tmp_path, (230, 110, 30), size=5.0)
    assert np.abs(mono[..., 0] - mono[..., 2]).max() < 20       # black ink: grey dots only


def test_mix_zero_is_left_out():
    assert fx.halftone({**fx.new("halftone"), "mix": 0.0}) == []
    assert "fx.halftone" in effects.TABS["EFFECTS"] or any("fx.halftone" in v for v in effects.TABS.values())
