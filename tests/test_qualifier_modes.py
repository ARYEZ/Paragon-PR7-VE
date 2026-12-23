"""Resolve's qualifier modes (0.437.0): RGB (select0r's RGB box: each channel within its range of the key) and LUM (HSL
with hue and saturation wide open: brightness alone) beside HSL. Rendered through MLT on the hue / grey ramps, and the
COLOR preview (numpy) agrees pixel for pixel; the page's mode keys swap the scrubs and are one Undo step."""
import numpy as np
from test_color import settle, win  # noqa: F401  (the window fixture)
from test_nodes import DARK, frame_rgb, ramps  # noqa: F401  (fixture)

from pr7ve import build, nodes


def darkened(src, out):
    return out.astype(int).sum(axis=2) < src.astype(int).sum(axis=2) * 0.6


def test_rgb_and_lum_modes_render_as_the_preview(eng, ramps):  # noqa: F811
    proj = ramps
    c = proj.place("m1", "v1", None, 0, 0, 49)[0]
    src = frame_rgb(build.Timeline(eng, proj, ungraded={c.id}).producer, 25)
    key = tuple(int(x) for x in src[40, 10])
    looks = {}
    for mode, extra in {"rgb": {"red": 0.05, "green": 0.3, "blue": 0.05}, "lum": {"lum": 0.1}}.items():
        q = {"key": key, "soft": 0.0, "mode": mode, **extra}
        proj.set_props([c.id], qualifier=q, **DARK)
        out = frame_rgb(build.Timeline(eng, proj).producer, 25)
        sel = darkened(src, out)
        m = nodes.qualifier_matte(src, nodes.chain(proj.find(c.id)[1])[0]["qualifier"]) > 127
        assert (sel == m).mean() > 0.995                          # MLT keys what the numpy matte says
        looks[mode] = sel
    box = np.all(np.abs(src.astype(float) / 256 - np.array(key) / 255) <= [0.05, 0.3, 0.05], axis=2)
    assert (looks["rgb"] == box).mean() > 0.995                   # RGB: a box round the key
    assert looks["rgb"][40, 10] and not looks["rgb"][40, 200] and not looks["rgb"][140].any()
    # LUM: every hue and grey of about the key's brightness, whatever its colour
    bright = src.astype(float).sum(axis=2) / 3
    near = np.abs(bright / 256 - sum(key) / 3 / 255) < 0.08
    assert looks["lum"][near].mean() > 0.95 and not looks["lum"][np.abs(bright - sum(key) / 3) > 50].any()
    assert looks["lum"][140].any()                                # greys too, not only the hue row
    assert nodes.qualifier_of({"mode": "odd", "red": 3})["mode"] == "hsl"
    assert nodes.qualifier_of({"red": 3, "green": -1})["red"] == 1.0
    assert nodes.select0r_params({"mode": "rgb", "red": 0.2, "green": 0.3, "blue": 0.4})["6"] == 0.0


def test_mode_keys(win):  # noqa: F811
    win.seek(5)
    win.acts["page_color"].trigger()
    page = win.color
    clip = win.project.track("v1").clips[0]
    win.project.set_props([clip.id], **nodes.set_qualifier(clip, 0, dict(nodes.QUALIFIER)))
    page.fill()
    assert page.mode_keys["hsl"].isChecked() and page.qual_scrubs["hue"].isVisibleTo(page)
    assert not page.qual_scrubs["red"].isVisibleTo(page)
    page.mode_keys["rgb"].click()
    q = nodes.chain(win.project.track("v1").clips[0])[0]["qualifier"]
    assert q["mode"] == "rgb" and win.history.steps()[-1][0] == "Qualifier mode"
    assert page.mode_keys["rgb"].isChecked() and not page.mode_keys["hsl"].isChecked()
    assert page.qual_scrubs["red"].isVisibleTo(page) and not page.qual_scrubs["hue"].isVisibleTo(page)
    win._knob_begin()
    page.set_qualifier_value("green", 0.4)
    settle(win)
    assert nodes.chain(win.project.track("v1").clips[0])[0]["qualifier"]["green"] == 0.4
    page.mode_keys["lum"].click()
    assert page.qual_scrubs["lum"].isVisibleTo(page) and not page.qual_scrubs["sat"].isVisibleTo(page)
    page.mode_keys["lum"].click()                                 # the mode it's in: stays lit, no step
    assert page.mode_keys["lum"].isChecked()
    win.undo()
    settle(win)
    win.undo()
    settle(win)
    assert nodes.chain(win.project.track("v1").clips[0])[0]["qualifier"]["mode"] == "rgb"
