"""Resolve's Split transition (transitions.SPLITS, build.py split_filters), checked on MLT's frames: the outgoing
shot is cut through the middle and its halves slide apart, the incoming one shows in the opening."""
import pytest
from conftest import close_to

from pr7ve import build, effects, transitions
from pr7ve.project import Project

RED, BLUE, BLACK = (255, 0, 0), (0, 0, 255), (0, 0, 0)


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    for k in ("bands", "red", "blue"):
        p.add_media(media[k], build.probe(eng, media[k]))
    p.place("m2", "v1", "a1", 0, 0, 39)            # red A 0..39: a box in the middle (x 80..240, y 45..135)
    p.place("m3", "v1", "a1", 40, 20, 59)          # blue B 40..79
    p.set_props([p.track("v1").clips[0].id], zoom=0.5)
    p.set_transition(p.track("v1").clips[1].id, 20, kind="split")    # frames 30..49
    return p


def px(eng, p, n, x, y=90):
    tl = build.Timeline(eng, p)
    try:
        return tl.producer.picture(n).pixel(x, y)[:3]
    finally:
        tl.close()


def test_rules():
    assert transitions.KINDS["split"] == "Split" and "split" in effects.TRANSITION_KINDS
    assert transitions.split_reach(0, 320, 180) == 160 and transitions.split_reach(90, 320, 180) == pytest.approx(90)
    assert transitions.split_moved(250, 90, 320, 180, 0, 0.5) == (170, 90)      # the right half came 80 px right
    assert transitions.split_moved(200, 90, 320, 180, 0, 0.5) is None           # 40 px from the cut: the opening
    assert transitions.split_moved(10, 90, 320, 180, 0, 0.5) == (90, 90)        # the left half came 80 px left
    assert transitions.split_moved(160, 90, 320, 180, 0, 0.5) is None           # B in the opening
    assert "clip(T*25" in transitions.split_progress("linear", 25, 20)


def test_halves_part_and_b_shows_between(eng, proj):
    assert close_to(px(eng, proj, 29, 160), RED)                 # before: A's box whole
    assert close_to(px(eng, proj, 31, 160), BLUE, 40)            # just started: a thin opening in the middle
    assert close_to(px(eng, proj, 31, 140), RED, 40) and close_to(px(eng, proj, 31, 180), RED, 40)
    assert close_to(px(eng, proj, 40, 40), RED, 40)              # half way: the box's left half moved ~84 px left
    assert close_to(px(eng, proj, 40, 280), RED, 40)             # and its right half right
    assert close_to(px(eng, proj, 40, 160), BLUE, 40) and close_to(px(eng, proj, 40, 120), BLUE, 40)
    assert close_to(px(eng, proj, 52, 40), BLUE, 40)             # after: B alone
    assert close_to(px(eng, proj, 20, 40), BLACK)                # A's own frames before it untouched


def test_angle_ninety_parts_up_and_down(eng, proj):
    proj.set_transition(proj.track("v1").clips[1].id, kind="split", angle=90)
    assert close_to(px(eng, proj, 40, 160, 10), RED, 40)         # the top half moved ~47 px up
    assert close_to(px(eng, proj, 40, 160, 170), RED, 40)        # the bottom half down
    assert close_to(px(eng, proj, 40, 160, 90), BLUE, 40)
    assert close_to(px(eng, proj, 40, 40, 90), BLUE, 40)         # nothing moved sideways: B there
