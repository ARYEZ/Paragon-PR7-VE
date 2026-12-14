"""Animated titles (0.245.0, Resolve's animated Text+ templates): a title arrives and leaves with an In / Out
animation (titleanim.py), drawn by one keyed affine filter. Checked in the built timeline's frames."""
import numpy as np

from pr7ve import build, titleanim, titles
from pr7ve.project import TITLE, Project

W, H = 320, 180
CARD = "#DE0639"


def lit_columns(pic) -> np.ndarray:
    """Columns where the red card shows on the black base (sampled across the middle row)."""
    return np.array([pic.pixel(x, H // 2)[0] > 120 for x in range(W)])


def red(pic, x=W // 2, y=H // 2) -> int:
    return pic.pixel(x, y)[0]


def card(p, frames=40, **anim):
    c = p.add_title("solid", "v1", 0, frames)
    c.props.update(card=CARD, **anim)
    return c


def test_directions_and_lengths():
    v = {**TITLE, "anim_in": "slide_right", "anim_out": "slide_left", "anim_in_frames": 10, "anim_out_frames": 10}
    assert titleanim.at(v, 50, 0)[:2] == (-1.0, 0.0)         # slide right: enters from the left
    assert titleanim.at(v, 50, 25) == (0.0, 0.0, 1.0, 1.0)   # at rest between
    assert abs(titleanim.at(v, 50, 49)[0] + 1.0) < 1e-9      # slide left: leaves to the left
    rise = {**v, "anim_in": "rise", "anim_out": "rise"}
    assert titleanim.at(rise, 50, 0)[1] > 0 > titleanim.at(rise, 50, 49)[1]   # from below, out upwards
    assert titleanim.at(rise, 50, 0)[3] == 0.0               # and faded
    grow = {**v, "anim_in": "grow", "anim_out": "grow"}
    assert titleanim.at(grow, 50, 0)[2] < 1 < titleanim.at(grow, 50, 49)[2]
    # a short clip: the In animation first, the Out one in what's left, a resting frame kept
    assert (titleanim.frames_of(v, "in", 8), titleanim.frames_of(v, "out", 8)) == (7, 0)
    assert (titleanim.frames_of(v, "in", 15), titleanim.frames_of(v, "out", 15)) == (10, 4)
    assert titleanim.keys({**TITLE}, 50, 0, W, H) is None
    assert titleanim.alpha(v, 50, 0) is None                 # slides don't fade
    assert titleanim.keys({**TITLE, "anim_in": "fade"}, 50, 0, W, H) is None   # a fade doesn't move


def test_timing_keys_share_one_picture():
    v = {**TITLE, "text": "Same"}
    a = titles._name(v, W, H, W, H)
    assert titles._name({**v, "anim_in": "rise", "title_in": 5}, W, H, W, H) == a
    assert titles._name({**v, "text": "Other"}, W, H, W, H) != a


def test_slide_in_from_the_left_then_rest(eng, qapp):
    p = Project(W, H)
    card(p, anim_in="slide_right", anim_in_frames=10)
    tl = build.Timeline(eng, p)
    first = lit_columns(tl.producer.picture(0))
    assert not first.any()                                  # frame 0: still wholly off the left edge
    widths = [int(lit_columns(tl.producer.picture(n)).sum()) for n in (3, 6, 9)]
    assert 0 < widths[0] < widths[1] < widths[2] < W
    for n in (3, 6):
        cols = lit_columns(tl.producer.picture(n))
        assert cols[0] and not cols[-1]                     # the card's left part shows: it comes in from the left
        t = titleanim.at(dict(TITLE, anim_in="slide_right", anim_in_frames=10), 40, n)
        assert abs(cols.sum() - W * (1 + t[0])) <= 3        # where MLT puts it is where titleanim says
    assert lit_columns(tl.producer.picture(10)).all()       # at rest: the whole frame
    assert lit_columns(tl.producer.picture(30)).all()


def test_rise_fades_in_and_out(eng, qapp):
    p = Project(W, H)
    card(p, anim_in="rise", anim_out="rise", anim_in_frames=10, anim_out_frames=10)
    tl = build.Timeline(eng, p)
    levels = [red(tl.producer.picture(n)) for n in (0, 4, 8, 20, 32, 36, 39)]
    rest = levels[3]
    assert rest > 180
    assert levels[0] < 20 and levels[-1] < 20               # see-through at both ends
    assert levels[0] < levels[1] < levels[2] <= rest
    assert rest >= levels[4] > levels[5] > levels[6]
    top = tl.producer.picture(4)
    assert red(top, y=2) < 30 < red(top, y=H - 3)           # arriving from below: the top edge isn't there yet


def test_blade_keeps_one_arrival_and_one_exit():
    p = Project(W, H)
    c = card(p, anim_in="rise", anim_out="grow")
    p.blade(20)
    left, right = sorted((x for t in p.tracks for x in t.clips), key=lambda x: x.start)
    assert left.get("anim_in") == "rise" and not left.get("anim_out")
    assert right.get("anim_out") == "grow" and not right.get("anim_in")


def test_templates_and_panel(qapp):
    from pr7ve.project import TITLE_KINDS, TITLE_NAMES
    from pr7ve.title_panel import TitlePanel
    for kind in ("slide_lower", "rise_title", "pop_title"):
        assert TITLE_KINDS[kind]["anim_in"] and kind in TITLE_NAMES
    panel = TitlePanel()
    seen = []
    panel.change.connect(lambda k, v: seen.append((k, v)))
    panel.set_clip({**TITLE, "anim_in": "rise", "anim_in_frames": 20}, 100, 1920, 1080)
    assert panel.anim_boxes["in"].currentData() == "rise"
    assert panel.knobs["anim_in_frames"].value == 20
    assert panel.knobs["anim_out_frames"].isHidden()
    box = panel.anim_boxes["out"]
    box.setCurrentIndex(box.findData("drop"))
    assert ("anim_out", "drop") in seen
    assert not panel.knobs["anim_out_frames"].isHidden()
