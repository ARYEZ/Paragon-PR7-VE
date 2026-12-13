"""Resolve's primaries bar beside Saturation: Color Boost, Shadows, Highlights and Hue. The maths, the LUT MLT plays,
and the scrubs under the COLOR page's primaries wheels."""
import numpy as np
from conftest import close_to

from pr7ve import build, grade
from pr7ve.project import GRADE, Project
from test_color import mlt_px, settle, win  # noqa: F401  (the window fixture)


def run(g, *colours):
    out = grade.run(dict(GRADE, **g), np.array(colours, np.float32) / 255.0)
    return [tuple(int(round(x * 255)) for x in c) for c in out]


DARK, MID, LIGHT = (25, 25, 25), (128, 128, 128), (230, 230, 230)
SKIN, PURE = (205, 150, 130), (230, 20, 20)


def sat(c):
    return (max(c) - min(c)) / max(max(c), 1)


def luma(c):
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def test_neutral_by_default():
    for k in ("color_boost", "shadows", "highlights", "hue"):
        assert GRADE[k] == 0.0
        assert not grade.neutral(dict(GRADE, **{k: 0.2}))
    assert run({}, DARK, MID, LIGHT, SKIN) == [DARK, MID, LIGHT, SKIN]


def test_shadows_and_highlights_move_only_their_end():
    d, m, li = run({"shadows": 0.5}, DARK, MID, LIGHT)
    assert d[0] > DARK[0] + 15 and m == MID and li == LIGHT
    d, m, li = run({"shadows": -0.5}, DARK, MID, LIGHT)
    assert d[0] < DARK[0] - 10 and m == MID and li == LIGHT
    d, m, li = run({"highlights": -0.5}, DARK, MID, LIGHT)
    assert d == DARK and m == MID and li[0] < LIGHT[0] - 20
    d, m, li = run({"highlights": 0.5}, DARK, MID, LIGHT)
    assert d == DARK and m == MID and li[0] > LIGHT[0] + 10


def test_color_boost_lifts_weak_colours_more_than_strong_ones():
    skin, pure = run({"color_boost": 0.8}, SKIN, PURE)
    assert sat(skin) > sat(SKIN) + 0.1                               # a muted colour gains a lot
    assert sat(pure) - sat(PURE) < 0.05                              # a saturated one hardly moves
    (grey,) = run({"color_boost": 0.8}, MID)
    assert grey == MID                                               # greys have nothing to boost
    (less,) = run({"color_boost": -1.0}, SKIN)
    assert sat(less) < sat(SKIN) - 0.1


def test_hue_turns_every_colour_and_keeps_luma():
    (turned,) = run({"hue": 0.5}, PURE)                              # 180 degrees: red becomes cyan
    assert turned[0] < turned[1] and turned[1] == turned[2]
    assert abs(luma(turned) - luma(PURE)) < 2
    (grey,) = run({"hue": 0.25}, MID)
    assert grey == MID


def test_mlt_plays_them(eng, media):
    p = Project(320, 180)
    p.add_media(media["bands"], build.probe(eng, media["bands"]))
    c, _ = p.place("m1", "v1", "a1", 0, 0, 59)
    g = {"color_boost": 0.5, "shadows": 0.4, "highlights": -0.4, "hue": 0.1}
    p.set_props([c.id], **g)
    tl = build.Timeline(eng, p)
    assert not tl.problems
    plain = build.Timeline(eng, p, ungraded={c.id}).producer.picture(5)
    got = tl.producer.picture(5)
    for x in range(10, 320, 30):
        src = plain.pixel(x, 90)[:3]
        (want,) = run(g, src)
        assert close_to(got.pixel(x, 90)[:3], want, 6), (x, src, got.pixel(x, 90)[:3], want)
    data = p.to_dict()
    assert Project.from_dict(data).to_dict() == data


def test_the_scrubs_under_the_primaries_wheels(win):  # noqa: F811
    win.seek(130)                                                    # red.mp4
    win.acts["page_color"].trigger()
    page = win.color
    for k in ("color_boost", "shadows", "highlights", "hue"):
        assert page.scrubs[k].isVisible(), k
    assert page.scrubs["hue"].fmt(0.0) == "50.0"                     # Resolve shows Hue 50 at neutral
    base = mlt_px(win, 130)
    win._knob_begin()
    page.set_value("hue", 0.5)
    clip = win.project.track("v1").clips[1]
    assert clip.get("hue") == 0.5
    settle(win)
    got = mlt_px(win, 130)
    assert got[0] < base[0] - 60 and got[2] > base[2] + 40, (base, got)   # red turned towards cyan
    win.undo()
    settle(win)
    assert win.project.track("v1").clips[1].get("hue") == 0.0
    assert page.scrubs["hue"].value == 0.0
    page.show_wheels("log")
    assert not page.scrubs["hue"].isVisible()
