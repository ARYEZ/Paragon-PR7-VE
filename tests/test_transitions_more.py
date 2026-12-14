"""Resolve's other wipes (0.133.0): Center Wipe, Venetian Blind, Band Wipe, Spiral, X Wipe, Diamond Iris, Box, Star
and Heart. Half way through, MLT's frame shows the new clip exactly where the luma map says it has turned."""
import numpy as np
import pytest

from test_transitions import RED, cut, proj  # noqa: F401

from pr7ve import build, transitions

NEW = ("center", "venetian", "band", "spiral", "x", "diamond", "box", "star", "heart",
       "radial", "arrow", "cross", "eye", "hexagon", "oval", "pentagon", "square", "triangle")


def test_every_new_map_runs_from_0_to_1():
    for k in NEW:
        v = transitions.luma_map(k, 30.0, "linear", False, (160, 90))
        assert v.shape == (90, 160) and v.min() < 0.05 and v.max() > 0.95, k
        assert 0.15 < (v <= 0.5).mean() < 0.85, k                    # about half turned at half way


@pytest.mark.parametrize("kind", NEW)
def test_the_render_follows_the_map(eng, proj, kind):  # noqa: F811
    c = cut(proj)
    proj.set_transition(c.id, 20, kind=kind, angle=30.0)
    tl = build.Timeline(eng, proj)
    try:
        pic = tl.producer.picture(40)
        a = np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(int)
    finally:
        tl.close()
    red = np.abs(a - np.array(RED)).sum(axis=2) < 60                 # still the old (red) clip
    v = transitions.luma_map(kind, 30.0, "linear", False, (pic.width, pic.height))
    t = 0.5
    sure = np.abs(v - t) > 0.12                                       # away from the moving edge
    agree = (red == (v > t))[sure].mean()
    assert agree > 0.9, (kind, agree)
