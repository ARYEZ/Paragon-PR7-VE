"""Resolve's Halation (0.183.0): a red-orange fringe spreads from the bright parts only, whatever their colour; Hue moves
it from red towards orange, Amount 0 leaves the picture unchanged."""
import numpy as np
import pytest
from test_fx_glow import H, W, eng, lamp, render as _render  # noqa: F401

from pr7ve import build, effects, fx
from pr7ve.project import Project


def render(eng, path, **params):  # noqa: F811
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    if params:
        c.props["fx"] = [{**fx.new("halation"), **params}]
    pic = build.Timeline(eng, p).producer.picture(0)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(int)


def test_a_red_fringe_around_the_white_square_only(eng, lamp):  # noqa: F811
    plain = render(eng, lamp)
    lit = render(eng, lamp, threshold=75.0, spread=30.0, amount=100.0, hue=0.0)
    d = lit[90, 130] - plain[90, 130]                             # just outside the white square
    assert d[0] > 25 and d[1] <= 6 and d[2] <= 6, d               # red only, though the light is white
    assert abs(lit[50, 50] - plain[50, 50]).max() <= 2            # the grey square (below Threshold): as it was
    assert abs(lit[170, 300] - plain[170, 300]).max() <= 2        # a far corner: as it was
    assert lit[90, 160].min() >= 248                              # the square itself stays white


def test_hue_turns_it_orange_and_amount_zero_is_off(eng, lamp):  # noqa: F811
    plain = render(eng, lamp)
    orange = render(eng, lamp, amount=100.0, hue=30.0)[90, 130] - plain[90, 130]
    assert orange[0] > 25 and orange[0] * 0.3 < orange[1] < orange[0] * 0.75 and orange[2] <= 6, orange
    assert abs(render(eng, lamp, amount=0.0) - plain).max() <= 1
    assert fx.filters(type("C", (), {"props": {"fx": [{**fx.new("halation"), "amount": 0.0}]}})(), 1.0) == []


def test_levels_and_tile():
    lv = fx.halation_levels(75, 100, 30)
    assert lv["filter.av.rimin"] == "0.7500" and lv["filter.av.romax"] == "1.0000"
    assert lv["filter.av.gomax"] == "0.5000" and lv["filter.av.bomax"] == "0.0000"
    assert "fx.halation" in effects.FX_KINDS
