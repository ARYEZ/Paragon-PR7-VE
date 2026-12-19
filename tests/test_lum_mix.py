"""Resolve's LUM MIX (0.333.0): how much the wheels' master rings move luma only rather than R, G and B alike.
0 (the default) keeps grades as they were; 1 brightens without dragging saturation along. The maths, the LUT MLT
plays, and the scrub under the COLOR page's primaries wheels."""
import numpy as np
from conftest import close_to

from pr7ve import build, grade
from pr7ve.project import GRADE, Project
from test_color import mlt_px, settle, win  # noqa: F401  (the window fixture)


def run(g, *colours):
    out = grade.run(dict(GRADE, **g), np.array(colours, np.float32) / 255.0)
    return [tuple(int(round(x * 255)) for x in c) for c in out]


RED, SKIN, MID = (180, 60, 40), (205, 150, 130), (128, 128, 128)


def luma(c):
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def spread(c):
    return max(c) - min(c)


def test_off_by_default_and_unchanged():
    assert GRADE["lum_mix"] == 0.0
    assert grade.neutral(dict(GRADE))
    assert run({"lum_mix": 1.0}, RED, SKIN, MID) == [RED, SKIN, MID]


def test_master_gain_moves_luma_only_at_full_mix():
    g = {"gain": (1.3, 1.3, 1.3)}
    (rgb,) = run(g, RED)
    (yrgb,) = run(dict(g, lum_mix=1.0), RED)
    assert spread(rgb) > spread(RED) + 30                     # every channel x 1.3: the colour gets stronger
    assert abs(spread(yrgb) - spread(RED)) <= 2               # luma only: the colour's spread is kept
    assert abs(luma(yrgb) - 1.3 * luma(RED)) <= 2             # ... and the luma rises as much
    (half,) = run(dict(g, lum_mix=0.5), RED)
    assert all(abs(h - (a + b) / 2) <= 1 for h, a, b in zip(half, rgb, yrgb))


def test_master_lift_and_gamma_too():
    for g in ({"lift": (0.1, 0.1, 0.1)}, {"gamma": (1.3, 1.3, 1.3)}):
        (yrgb,) = run(dict(g, lum_mix=1.0), SKIN)
        (rgb,) = run(g, SKIN)
        assert luma(yrgb) > luma(SKIN) + 5
        d = [y - s for y, s in zip(yrgb, SKIN)]
        assert max(d) - min(d) <= 2, (g, yrgb)                # one shift for every channel: luma only
        assert yrgb != rgb


def test_colour_pushes_act_the_same_either_way():
    g = {"gain": (1.2, 1.0, 0.8)}                             # master 1.0: a pure colour push
    assert run(g, SKIN, MID) == run(dict(g, lum_mix=1.0), SKIN, MID)


def test_mlt_plays_it(eng, media):
    p = Project(320, 180)
    p.add_media(media["bands"], build.probe(eng, media["bands"]))
    c, _ = p.place("m1", "v1", "a1", 0, 0, 59)
    g = {"gain": (1.25, 1.2, 1.15), "lift": (0.05, 0.05, 0.05), "lum_mix": 1.0}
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


def test_the_scrub_under_the_primaries_wheels(win):  # noqa: F811
    win.seek(130)                                             # red.mp4
    win.acts["page_color"].trigger()
    page = win.color
    assert page.scrubs["lum_mix"].isVisible()
    assert page.scrubs["lum_mix"].fmt(1.0) == "100.0"
    win._knob_begin()
    page.set_value("gain", (1.4, 1.4, 1.4))
    settle(win)
    brighter = mlt_px(win, 130)
    win._knob_begin()
    page.set_value("lum_mix", 1.0)
    clip = win.project.track("v1").clips[1]
    assert clip.get("lum_mix") == 1.0
    settle(win)
    yrgb = mlt_px(win, 130)
    assert spread(yrgb) < spread(brighter) - 10, (brighter, yrgb)   # the red isn't pushed as hard
    win.undo()
    settle(win)
    assert win.project.track("v1").clips[1].get("lum_mix") == 0.0
    assert page.scrubs["lum_mix"].value == 0.0
