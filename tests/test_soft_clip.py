"""Resolve's Soft Clip (Custom Curves): LOW / HIGH clip levels and their soft knees. The maths, the LUT MLT plays,
and the scrubs under the COLOR page's curves."""
import numpy as np
from conftest import close_to

from pr7ve import build, grade
from pr7ve.project import GRADE, Project
from test_color import mlt_px, settle, win  # noqa: F401  (the window fixture)


def run(g, *values):
    """Greys in, one channel's values out (0..255)."""
    rgb = np.array([[v / 255.0] * 3 for v in values], np.float32)
    return [round(float(c[0]) * 255) for c in grade.run(dict(GRADE, **g), rgb)]


def test_neutral_by_default():
    for k in ("soft_low", "soft_high", "soft_low_soft", "soft_high_soft"):
        assert not grade.neutral(dict(GRADE, **{k: 0.3}))
    assert run({}, 0, 40, 128, 230, 255) == [0, 40, 128, 230, 255]


def test_hard_levels_cut():
    assert run({"soft_low": 0.2, "soft_high": 0.8}, 0, 30, 128, 220, 255) == [51, 51, 128, 204, 204]


def test_soft_knees_bend_and_never_pass_the_level():
    g = {"soft_high": 0.8, "soft_high_soft": 0.2}
    vals = list(range(0, 256, 5))
    out = run(g, *vals)
    assert out[:20] == vals[:20]                                    # up to 0.6 untouched
    assert all(b >= a for a, b in zip(out, out[1:]))                # still rising: no flat cut ...
    assert out[-1] < 204 and out[-1] > out[-10]                     # ... and below HIGH
    assert run(g, 160)[0] in (159, 160, 161)                        # the knee itself joins smoothly
    low = run({"soft_low": 0.2, "soft_low_soft": 0.1}, 0, 20, 60, 120)
    assert 51 <= low[0] < low[1] < low[2] < 77 and low[3] == 120


def test_mlt_plays_it(eng, media):
    p = Project(320, 180)
    p.add_media(media["bands"], build.probe(eng, media["bands"]))
    c, _ = p.place("m1", "v1", "a1", 0, 0, 59)
    g = {"soft_low": 0.3, "soft_high": 0.7, "soft_high_soft": 0.15}
    p.set_props([c.id], **g)
    tl = build.Timeline(eng, p)
    assert not tl.problems
    plain = build.Timeline(eng, p, ungraded={c.id}).producer.picture(5)
    got = tl.producer.picture(5)
    for x in range(10, 320, 30):
        src = plain.pixel(x, 90)[:3]
        want = [round(float(v) * 255) for v in grade.run(dict(GRADE, **g), np.array([src], np.float32) / 255)[0]]
        px = got.pixel(x, 90)[:3]
        assert close_to(px, want, 6), (x, src, px, want)
        assert all(76 - 6 <= v <= 179 + 6 for v in px)


def test_the_scrubs_under_custom_curves(win):  # noqa: F811
    win.seek(130)                                                    # red.mp4
    win.acts["page_color"].trigger()
    page = win.color
    page.set_curve_mode("custom")
    for k in ("soft_low", "soft_high", "soft_low_soft", "soft_high_soft"):
        assert page.scrubs[k].isVisible(), k
    base = mlt_px(win, 130)
    assert base[0] > 150
    win._knob_begin()
    page.set_value("soft_high", 0.4)
    clip = win.project.track("v1").clips[1]
    assert clip.get("soft_high") == 0.4
    settle(win)
    got = mlt_px(win, 130)
    assert got[0] <= 104 + 4, (base, got)                            # red cut at 40 %
    win.undo()
    settle(win)
    assert win.project.track("v1").clips[1].get("soft_high") == 1.0
    assert page.scrubs["soft_high"].value == 1.0
    page.set_curve_mode(next(m for _l, m in type(page.curves).MODES if m != "custom"))
    assert not page.scrubs["soft_high"].isVisible()
