"""Resolve's Key palette, Key Output (0.281.0): KEY GAIN scales a node's qualifier matte and KEY OFFSET adds to it,
after Matte Finesse. Rendered on red / pearl stripes whose red is greyed through the qualifier, and the COLOR preview
(numpy) agrees with the render."""
import numpy as np
from test_blur_palette import RED, row, stripes, stripes_project  # noqa: F401  (fixture)
from test_color import settle, win  # noqa: F401  (the window fixture)
from test_matte_finesse import keyed

from pr7ve import build, nodes


def greyed(px):
    """How far the red stripe went to grey: 1 = fully, 0 = still red."""
    d = px[10, 0] - px[10, 1]
    return 1 - d / (RED[0] - RED[1])


def test_gain_and_offset_in_numpy():
    m = np.array([[0.0, 0.25, 0.5, 1.0]], np.float32)
    assert np.allclose(nodes.finesse_matte(m, {"key_gain": 0.5}), [[0, 0.125, 0.25, 0.5]])
    assert np.allclose(nodes.finesse_matte(m, {"key_offset": 0.25}), [[0.25, 0.5, 0.75, 1.0]])
    assert np.allclose(nodes.finesse_matte(m, {"key_gain": 2.0, "key_offset": -0.5}), [[0, 0, 0.5, 1.0]])
    assert nodes.finesse_on({"key": RED, "key_gain": 0.9}) and not nodes.finesse_on({"key": RED})
    q = nodes.qualifier_of({"key": RED, "key_gain": 9, "key_offset": -9})
    assert (q["key_gain"], q["key_offset"]) == (2.0, -1.0)


def test_the_render_follows_the_key_output(eng, stripes):  # noqa: F811
    p, c = stripes_project(eng, stripes)
    looks = {}
    for name, extra in {"plain": {}, "off": {"key_offset": -1.0}, "half": {"key_gain": 0.5}}.items():
        p.set_props([c.id], **keyed(c, **extra))
        looks[name] = row(build.Timeline(eng, p).producer.picture(5, 320, 180))
    assert greyed(looks["plain"]) > 0.9                  # the key greys the red stripe
    assert greyed(looks["off"]) < 0.05                   # an offset of -1 empties the matte: still red
    assert 0.35 < greyed(looks["half"]) < 0.65           # half the matte: half way
    plain = build.Timeline(eng, p, ungraded={c.id}).producer.picture(5, 320, 180)
    a = np.array([[plain.pixel(x, y)[:3] for x in range(320)] for y in range(180)], np.uint8)
    want = nodes.preview(a, p.find(c.id)[1])[90].astype(np.float32)
    assert np.abs(looks["half"] - want).mean() < 8      # the COLOR preview agrees


def test_the_scrubs(win):  # noqa: F811
    win.seek(5)
    win.acts["page_color"].trigger()
    page = win.color
    clip = win.project.track("v1").clips[0]
    win.project.set_props([clip.id], **nodes.set_qualifier(clip, 0, dict(nodes.QUALIFIER)))
    page.fill()
    assert page.qual_scrubs["key_gain"].value == 1 and page.qual_scrubs["key_offset"].value == 0
    win._knob_begin()
    page.set_qualifier_value("key_gain", 0.3)
    assert nodes.chain(win.project.track("v1").clips[0])[0]["qualifier"]["key_gain"] == 0.3
    settle(win)
    win.undo()
    settle(win)
    assert nodes.chain(win.project.track("v1").clips[0])[0]["qualifier"]["key_gain"] == 1
