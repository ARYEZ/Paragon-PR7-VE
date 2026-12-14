"""Resolve's Film Look Creator (0.262.0): one effect for a film print's look. Fade lifts the blacks, Halation /
Bloom / Grain / Vignette / Gate Weave run as the effects they are; every setting at 0 leaves the picture alone."""
import numpy as np
import pytest
from test_fx_glow import H, W, eng, lamp  # noqa: F401

from pr7ve import build, effects, fx
from pr7ve.project import Project

OFF = dict(fade=0.0, halation=0.0, bloom=0.0, grain=0.0, vignette=0.0, weave=0.0)


def render(eng, path, frame=0, **params):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    if params:
        c.props["fx"] = [{**fx.new("film_look"), **params}]
    pic = build.Timeline(eng, p).producer.picture(frame)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(int)


def clip_with(**params):
    return type("C", (), {"id": "c1", "props": {"fx": [{**fx.new("film_look"), **params}]}})()


def test_all_off_is_no_filter_and_no_change(eng, lamp):  # noqa: F811
    assert fx.filters(clip_with(**OFF), 1.0) == []
    assert abs(render(eng, lamp, **OFF) - render(eng, lamp)).max() <= 1


def test_fade_lifts_the_blacks_and_keeps_white(eng, lamp):  # noqa: F811
    plain = render(eng, lamp)
    faded = render(eng, lamp, **{**OFF, "fade": 100.0})
    assert faded[170, 300].mean() - plain[170, 300].mean() > 15       # the onyx background, milky
    assert faded[90, 160].min() >= 248                                # the white square stays white


def test_halation_and_bloom_light_round_the_lamp_only(eng, lamp):  # noqa: F811
    plain = render(eng, lamp)
    lit = render(eng, lamp, **{**OFF, "halation": 60.0, "bloom": 50.0})
    d = lit[90, 130] - plain[90, 130]                                 # just outside the white square
    assert d[0] > 20 and d[0] > d[2] + 10, d                          # warm: red leads
    assert abs(lit[170, 300] - plain[170, 300]).max() <= 3            # far away: as it was


def test_grain_vignette_and_weave(eng, lamp):  # noqa: F811
    flat = render(eng, lamp, **{**OFF, "grain": 100.0})[130:170, 220:300]
    assert flat.std() > 3                                             # grain on the flat background
    plain = render(eng, lamp)
    dark = render(eng, lamp, **{**OFF, "fade": 100.0, "vignette": 100.0})
    lifted = render(eng, lamp, **{**OFF, "fade": 100.0})
    corner = lifted[2, 2].mean() - dark[2, 2].mean()
    middle = lifted[90, 120].mean() - dark[90, 120].mean()
    assert corner > 5 and corner > middle + 5                         # the corners darken most
    services = [s for s, _ in fx.filters(clip_with(**{**OFF, "weave": 50.0}), 1.0)]
    assert services == [fx.SHAKE]                                     # gate weave = Camera Shake's drift
    assert plain.shape == dark.shape


def test_parts_and_tile():
    parts = fx.film_look_parts({**fx.new("film_look"), **OFF, "halation": 50.0, "weave": 100.0})
    assert [p["kind"] for p in parts] == ["halation", "shake"]
    assert parts[0]["amount"] == 100.0 and parts[1]["rotation"] == 0.0
    assert "fx.film_look" in effects.FX_KINDS
