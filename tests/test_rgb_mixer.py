"""Resolve's RGB Mixer (RED / GREEN / BLUE OUTPUT gains, MONOCHROME, PRESERVE LUMINANCE): the maths, the LUT MLT
plays, and the COLOR page's RGB MIXER tab. Renders are read back from MLT."""
import numpy as np
from conftest import close_to

from pr7ve import build, grade
from pr7ve.project import GRADE, Project
from test_color import mlt_px, settle, win  # noqa: F401  (the window fixture)


def run(g, *colours):
    out = grade.run(dict(GRADE, **g), np.array(colours, np.float32) / 255.0)
    return [tuple(int(round(x * 255)) for x in c) for c in out]


ORANGE_PX = (200, 100, 40)


def test_neutral_until_a_gain_moves():
    assert grade.neutral(GRADE)
    assert run({}, ORANGE_PX) == [ORANGE_PX]
    assert not grade.neutral(dict(GRADE, mix_rg=0.5))
    assert not grade.neutral(dict(GRADE, mix_mono=1.0))


def test_outputs_take_their_channels_from_the_inputs():
    (swapped,) = run({"mix_rr": 0.0, "mix_rb": 1.0, "mix_bb": 0.0, "mix_br": 1.0}, ORANGE_PX)   # red <-> blue
    assert swapped == (40, 100, 200)
    (more,) = run({"mix_gr": 0.5}, ORANGE_PX)                       # green gets half of red on top
    assert more == (200, 200, 40)


def test_monochrome_uses_the_red_outputs_mix():
    (grey,) = run({"mix_mono": 1.0, "mix_rr": 0.3, "mix_rg": 0.6, "mix_rb": 0.1}, ORANGE_PX)
    want = round(0.3 * 200 + 0.6 * 100 + 0.1 * 40)
    assert grey == (want, want, want)
    (red_only,) = run({"mix_mono": 1.0}, ORANGE_PX)                  # the default red row: the red channel
    assert red_only == (200, 200, 200)


def test_preserve_luminance_keeps_brightness():
    g = {"mix_gr": 0.5}
    luma = lambda c: 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]   # noqa: E731
    (plain,) = run(g, ORANGE_PX)
    (kept,) = run(dict(g, mix_preserve=1.0), ORANGE_PX)
    assert luma(plain) > luma(ORANGE_PX) + 30
    assert abs(luma(kept) - luma(ORANGE_PX)) < 1.5
    assert kept[1] - kept[0] > ORANGE_PX[1] - ORANGE_PX[0]           # the colour still moved toward green


def test_mlt_plays_the_mixer(eng, media):
    p = Project(320, 180)
    p.add_media(media["bands"], build.probe(eng, media["bands"]))
    c, _ = p.place("m1", "v1", "a1", 0, 0, 59)
    g = {"mix_rr": 0.0, "mix_rg": 1.0, "mix_gr": 1.0, "mix_gg": 0.0}      # red <-> green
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


def test_the_mixer_tab_on_the_color_page(win):  # noqa: F811
    win.seek(130)                                                    # red.mp4
    win.acts["page_color"].trigger()
    page = win.color
    page.show_wheels("mixer")
    assert page.wheel_pages.currentIndex() == 2 and page.wheel_tabs["mixer"].isChecked()
    assert page.scrubs["mix_rr"].isVisible() and not page.wheels["lift"].isVisible()
    base = mlt_px(win, 130)
    assert base[0] > 150 and base[2] < 80
    page.set_value("mix_rr", 0.0)                                    # red output takes nothing from red ...
    page.set_value("mix_rb", 1.0)                                    # ... but blue's; blue takes red's
    page.set_value("mix_bb", 0.0)
    page.set_value("mix_br", 1.0)
    clip = win.project.track("v1").clips[1]
    assert clip.get("mix_rb") == 1.0 and "mix_rb" not in win.project.track("v1").clips[0].props
    settle(win)
    got = mlt_px(win, 130)
    assert got[2] > 150 and got[0] < 80, got                        # red became blue
    page.mix_keys["mix_mono"].click()                                # MONOCHROME: one Undo step
    assert clip.get("mix_mono") == 1.0 and page.mix_keys["mix_mono"].isChecked()
    settle(win)
    grey = mlt_px(win, 130)
    assert max(grey) - min(grey) < 8, grey
    win.undo()
    settle(win)
    assert not win.project.track("v1").clips[1].get("mix_mono")
    assert not page.mix_keys["mix_mono"].isChecked()
    page.show_wheels("primaries")
    assert page.wheels["lift"].isVisible()
