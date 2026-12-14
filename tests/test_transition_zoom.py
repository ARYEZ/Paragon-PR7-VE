"""Resolve's Zoom transition (transitions.ZOOMS, build.py out_filters / in_filters), checked on MLT's frames: A grows
about the middle as it fades, B settles in from smaller; reversed, A shrinks and B comes in larger."""
import pytest
from conftest import close_to

from pr7ve import build, effects, transitions
from pr7ve.project import Project

RED = (255, 0, 0)


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    for k in ("bands", "red", "blue"):
        p.add_media(media[k], build.probe(eng, media[k]))
    p.place("m2", "v1", "a1", 0, 0, 39)            # red 0..39, a box in the middle (zoom 0.5: x 80..240)
    p.place("m3", "v1", "a1", 40, 20, 59)          # blue 40..79
    p.set_props([p.track("v1").clips[0].id], zoom=0.5)
    return p


def px(eng, p, n, x, y=90):
    tl = build.Timeline(eng, p)
    try:
        return tl.producer.picture(n).pixel(x, y)[:3]
    finally:
        tl.close()


def test_scales():
    assert transitions.zoom_scales(False) == ((1.0, transitions.ZOOM_OUT), (transitions.ZOOM_IN, 1.0))
    assert transitions.zoom_scales(True) == ((1.0, transitions.ZOOM_IN), (transitions.ZOOM_OUT, 1.0))
    assert transitions.KINDS["zoom"] == "Zoom" and "zoom" in effects.TRANSITION_KINDS


def test_zoom_grows_the_outgoing_shot(eng, proj):
    c = proj.track("v1").clips[1]
    proj.set_transition(c.id, 20, kind="dissolve")           # frames 30..49 around the cut at 40
    plain = px(eng, proj, 38, 60)                            # outside red's box: black from A, blue fading in
    proj.set_transition(c.id, kind="zoom")
    zoomed = px(eng, proj, 38, 60)                           # A at ~1.27x: its box now reaches x 58
    assert plain[0] < 60 and zoomed[0] > plain[0] + 60, (plain, zoomed)
    assert close_to(px(eng, proj, 29, 60), (0, 0, 0)) and close_to(px(eng, proj, 29, 160), RED)  # before: as it was
    assert close_to(px(eng, proj, 50, 10), (0, 0, 255), 40)  # after: blue fills the frame


def test_zoom_brings_the_incoming_shot_in_from_smaller(eng, proj):
    c = proj.track("v1").clips[1]
    proj.set_transition(c.id, 20, kind="dissolve")
    plain = px(eng, proj, 42, 5, 5)                          # a corner: blue there in a plain dissolve
    proj.set_transition(c.id, kind="zoom")
    zoomed = px(eng, proj, 42, 5, 5)                         # B is ~0.8x: its corner is still black
    assert plain[2] > 80 and zoomed[2] < plain[2] - 60, (plain, zoomed)


def test_reversed_pulls_back(eng, proj):
    c = proj.track("v1").clips[1]
    proj.set_transition(c.id, 20, kind="zoom", reverse=True)
    assert px(eng, proj, 42, 5, 5)[2] > 80                  # B comes in larger than the frame: the corner is blue
    assert px(eng, proj, 38, 60)[0] < 40                     # A shrinks: its box stays clear of x 60
