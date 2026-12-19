"""Resolve's Spin transition (transitions.SPINS, build.py mix_transition), checked on MLT's frames: B turns in over A
from a speck in the middle to full size; reversed, it turns the other way."""
import pytest
from conftest import close_to

from pr7ve import build, effects, transitions
from pr7ve.project import Project

RED, BLUE = (255, 0, 0), (0, 0, 255)


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    for k in ("bands", "red", "blue"):
        p.add_media(media[k], build.probe(eng, media[k]))
    p.place("m3", "v1", "a1", 0, 0, 39)            # blue A 0..39
    p.place("m2", "v1", "a1", 40, 20, 59)          # red B 40..79: a box right of the middle (x 120..280, y 45..135)
    b = p.track("v1").clips[1]
    p.set_props([b.id], zoom=0.5, x=80)
    p.set_transition(b.id, 20, kind="spin")        # frames 30..49 around the cut at 40
    return p


def frame(eng, p, n):
    tl = build.Timeline(eng, p)
    try:
        return tl.producer.picture(n)
    finally:
        tl.close()


def test_listed():
    assert transitions.KINDS["spin"] == "Spin" and "spin" in effects.TRANSITION_KINDS
    assert "spin" in transitions.NO_ANGLE
    assert transitions.spin_turn(False) == -transitions.SPIN_TURN and transitions.spin_turn(True) == transitions.SPIN_TURN


def test_b_grows_in_from_the_middle(eng, proj):
    early = frame(eng, proj, 31)
    assert close_to(early.pixel(160, 90)[:3], RED, 40)              # a speck of B in the middle
    assert close_to(early.pixel(250, 90)[:3], BLUE, 40)             # A everywhere else
    late = frame(eng, proj, 49)
    assert close_to(late.pixel(250, 90)[:3], RED, 40)               # B (nearly) where it ends
    assert close_to(frame(eng, proj, 29).pixel(250, 90)[:3], BLUE, 40)   # before: A alone
    assert close_to(frame(eng, proj, 52).pixel(250, 90)[:3], RED, 40)    # after: B alone


def _red_side(img):
    """Which way B's box has been turned half way: rows above (-1) or below (+1) the middle hold the red."""
    up = sum(close_to(img.pixel(160, y)[:3], RED, 60) for y in range(5, 85, 4))
    down = sum(close_to(img.pixel(160, y)[:3], RED, 60) for y in range(95, 175, 4))
    return (up > down) - (down > up)


def test_turns_and_reverse_turns_the_other_way(eng, proj):
    at = 44                                                         # about a quarter turn left to go
    one = _red_side(frame(eng, proj, at))
    proj.set_transition(proj.track("v1").clips[1].id, kind="spin", reverse=True)
    other = _red_side(frame(eng, proj, at))
    assert one != 0 and other == -one, (one, other)
    assert not close_to(frame(eng, proj, at).pixel(250, 90)[:3], RED, 60)   # not yet where it ends
