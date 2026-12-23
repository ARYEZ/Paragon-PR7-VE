"""Resolve's Despill (0.402.0): a screen's colour cast taken off what a key leaves. Real renders of flat cards
against the rule in Python (`fx.despill_rgb`). Colours here are test data, never shown in the UI."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, effects, fx, mlt
from pr7ve.project import Project

W, H = 160, 90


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
    if params is not None:
        c.props["fx"] = [{**fx.new("despill"), **params}]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[45, 80, :3].astype(float)


def plain(eng, tmp_path, colour):
    return render(eng, tmp_path, colour, amount=0)


@pytest.mark.parametrize("params", [{}, {"method": 1}, {"method": 2}, {"keep": 0}, {"amount": 50},
                                    {"screen": 1}])
def test_matches_the_rule(eng, tmp_path, params):
    spill = (150, 200, 120)                  # a pale figure with a screen's cast
    before = plain(eng, tmp_path, spill)
    got = render(eng, tmp_path, spill, **params)
    want = fx.despill_rgb(before, {**fx.new("despill"), **params})
    assert np.abs(got - want).max() <= 4, (got, want)


def test_cast_goes_and_clean_colours_stay(eng, tmp_path):
    got = render(eng, tmp_path, (150, 200, 120))
    assert got[1] <= (got[0] + got[2]) / 2 + 4         # green no longer above the other two
    skin = (210, 150, 120)
    assert np.abs(render(eng, tmp_path, skin) - plain(eng, tmp_path, skin)).max() <= 3


def test_left_out_and_tile():
    assert fx.despill({**fx.new("despill"), "amount": 0}) == []
    assert "fx.despill" in effects.FX_KINDS
