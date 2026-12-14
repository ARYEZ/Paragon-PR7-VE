"""Resolve's Additive and Non-Additive Dissolve (0.164.0): half way, both shots are at full and are added (additive) or
the lighter of the two is kept (non-additive); near the ends one shot leads. Read from MLT's frames against the two
sources read on their own."""
import numpy as np
import pytest

from test_transitions import cut, proj  # noqa: F401

from pr7ve import build, transitions
from pr7ve.project import Project


def frame(eng, p, n):
    tl = build.Timeline(eng, p)
    try:
        pic = tl.producer.picture(n)
        return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(int)
    finally:
        tl.close()


def source(eng, p, mid, s):
    """Media `mid`'s source frame s at the project's size."""
    q = Project(p.width, p.height)
    q.add_media(p.media[mid].path, build.probe(eng, p.media[mid].path))
    q.place("m1", "v1", "a1", 0, 0, 59)
    return frame(eng, q, s)


def test_levels():
    assert transitions.blend_levels(0.0) == (1.0, 0.0)
    assert transitions.blend_levels(0.5) == (1.0, 1.0)
    assert transitions.blend_levels(0.75) == (0.5, 1.0)
    assert set(transitions.BLENDS) <= set(transitions.KINDS)


@pytest.mark.parametrize("kind", ["additive", "nonadditive"])
def test_half_way_both_shots_are_at_full(eng, proj, kind):  # noqa: F811
    c = cut(proj)                                                   # red 0..39, then bands from source 20 at 40
    proj.set_transition(c.id, 20, kind=kind)                        # centred: frames 30..49
    tl = build.Timeline(eng, proj)
    assert not tl.problems
    tl.close()
    got = frame(eng, proj, 40)
    a = source(eng, proj, "m2", 40)                                 # red: its source runs on past the cut
    b = source(eng, proj, "m1", 20)
    want = np.minimum(a + b, 255) if kind == "additive" else np.maximum(a, b)
    assert np.abs(got - want).mean() < 6, (kind, np.abs(got - want).mean())
    plain = np.abs(got - (a + b) / 2).mean()                        # not what a cross dissolve gives
    assert plain > 20, plain
    early = frame(eng, proj, 31)                                    # B barely up yet: almost the red shot
    assert np.abs(early - a).mean() < 25
    late = frame(eng, proj, 49)                                     # A almost gone: almost the bands
    assert np.abs(late - source(eng, proj, "m1", 29)).mean() < 25
