"""Resolve's Matte Finesse on the COLOR qualifier: Clean Black / Clean White (the matte's soft values pushed to none /
all) and Blur Radius (the matte softened). The render (a geq on the alpha between select0r and the node's grade) and
the COLOR preview (numpy) agree; checked on red / pearl stripes whose red is greyed through the qualifier."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage
from test_blur_palette import PEARL, RED, row, stripes, stripes_project  # noqa: F401  (fixture)
from test_color import settle, win  # noqa: F401  (the window fixture)

from pr7ve import build, nodes

GREY = {"saturation": 0.0}


def keyed(c, **finesse):
    q = {**nodes.QUALIFIER, "key": RED, "hue": 0.05, "sat": 0.15, "lum": 0.15, "soft": 0.0, **finesse}
    return {**GREY, **nodes.set_qualifier(c, 0, q)}


def partly(px):
    """Pixels neither still red nor fully greyed: red above green by a part of what red had."""
    d = px[:, 0] - px[:, 1]
    return int(((d > 25) & (d < 140)).sum())


def test_clean_and_blur_in_numpy():
    m = np.array([[0.0, 0.1, 0.5, 0.9, 1.0]], np.float32)
    got = nodes.finesse_matte(m, {"clean_black": 0.2, "clean_white": 0.2})
    assert got[0, 0] == 0 and got[0, 1] == 0 and abs(got[0, 2] - 0.5) < 1e-6 and got[0, 3] == 1 and got[0, 4] == 1
    edge = np.zeros((40, 40), np.float32)
    edge[:, 20:] = 1
    soft = nodes.finesse_matte(edge, {"blur": 1.0})
    assert 0 < soft[20, 19] < 1 and 0 < soft[20, 20] < 1 and soft[20, 0] == 0 and soft[20, 39] == 1
    assert not nodes.finesse_on({"key": RED}) and nodes.finesse_on({"key": RED, "blur": 0.2})
    q = nodes.qualifier_of({"key": RED, "clean_black": 0.8, "clean_white": 0.8})
    assert q["clean_black"] + q["clean_white"] <= 0.95 + 1e-9                # something always stays between


def test_blur_radius_softens_the_matte_in_the_render(eng, stripes):  # noqa: F811
    p, c = stripes_project(eng, stripes)
    p.set_props([c.id], **keyed(c))
    hard = row(build.Timeline(eng, p).producer.picture(5, 320, 180))
    p.set_props([c.id], **keyed(c, blur=1.0))
    soft = row(build.Timeline(eng, p).producer.picture(5, 320, 180))
    assert abs(hard[10, 0] - hard[10, 1]) < 30                              # the red stripe greyed either way
    assert partly(soft) > partly(hard) + 20                                 # its edges now fade into the grade
    plain = build.Timeline(eng, p, ungraded={c.id}).producer.picture(5, 320, 180)
    a = np.array([[plain.pixel(x, y)[:3] for x in range(320)] for y in range(180)], np.uint8)
    want = nodes.preview(a, p.find(c.id)[1])[90].astype(np.float32)
    assert np.abs(soft - want).mean() < 8, np.abs(soft - want).mean()     # the COLOR preview agrees


@pytest.fixture
def fade(tmp_path):
    """Red on the left fading to pearl on the right: a soft qualifier gives every value of matte across it."""
    img = QImage(320, 180, QImage.Format.Format_RGB32)
    for x in range(320):
        t = x / 319
        c = QColor(*(round(a + (b - a) * t) for a, b in zip(RED, PEARL)))
        for y in range(180):
            img.setPixelColor(x, y, c)
    path = tmp_path / "fade.png"
    assert img.save(str(path))
    return str(path)


def test_clean_black_and_white_harden_a_soft_matte(eng, fade):
    p, c = stripes_project(eng, fade)
    p.set_props([c.id], **keyed(c, soft=0.6))
    soft = row(build.Timeline(eng, p).producer.picture(5, 320, 180))
    p.set_props([c.id], **keyed(c, soft=0.6, clean_black=0.4, clean_white=0.4))
    clean = row(build.Timeline(eng, p).producer.picture(5, 320, 180))
    plain = row(build.Timeline(eng, p, ungraded={c.id}).producer.picture(5, 320, 180))

    def graded(px):                                  # how much of the way to grey each pixel went
        return np.abs(px[:, 0] - px[:, 1]) / np.maximum(1, np.abs(plain[:, 0] - plain[:, 1]))
    gs, gc = graded(soft), graded(clean)
    between = lambda g: int(((g > 0.15) & (g < 0.85)).sum())     # noqa: E731
    assert between(gc) < between(gs)                 # fewer half-graded pixels: the matte is harder
    assert gc[:5].max() < 0.2                        # the key end stays fully greyed


def test_the_scrubs(win):  # noqa: F811
    win.seek(5)
    win.acts["page_color"].trigger()
    page = win.color
    clip = win.project.track("v1").clips[0]
    win.project.set_props([clip.id], **nodes.set_qualifier(clip, 0, dict(nodes.QUALIFIER)))
    page.fill()
    s = page.qual_scrubs["blur"]
    assert s.isEnabled() and s.value == 0
    win._knob_begin()
    page.set_qualifier_value("blur", 0.4)
    page.set_qualifier_value("clean_black", 0.1)
    q = nodes.chain(win.project.track("v1").clips[0])[0]["qualifier"]
    assert q["blur"] == 0.4 and q["clean_black"] == 0.1
    settle(win)
    win.undo()
    settle(win)
    assert nodes.chain(win.project.track("v1").clips[0])[0]["qualifier"]["blur"] == 0
