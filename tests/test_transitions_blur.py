"""Resolve's Blur Dissolve and Radial Wipe (0.168.0). Blur Dissolve: a cross dissolve while the clip going out blurs
and the one coming in sharpens, so half way the frame's hard edges are soft where a Cross Dissolve keeps them hard, and
before / after the transition the clips are sharp. (Radial Wipe's render is checked with the other wipes.)"""
import numpy as np
from PySide6.QtGui import QColor, QImage

from pr7ve import build, transitions
from pr7ve.project import Project


def stripes(path, upright):
    img = QImage(320, 180, QImage.Format.Format_RGB32)
    for x in range(320):
        for y in range(180):
            on = ((x if upright else y) // 20) % 2
            img.setPixelColor(x, y, QColor(235, 230, 225) if on else QColor(200, 20, 40))
    assert img.save(str(path))
    return str(path)


def project(eng, tmp_path, kind):
    stripes(tmp_path / "a.png", True)
    stripes(tmp_path / "b.png", False)
    p = Project(320, 180)
    a = p.add_media(str(tmp_path / "a.png"), build.probe(eng, str(tmp_path / "a.png")))
    b = p.add_media(str(tmp_path / "b.png"), build.probe(eng, str(tmp_path / "b.png")))
    p.place(a.id, "v1", None, 0, 0, 39)
    c = p.place(b.id, "v1", None, 40, 0, 39)[0]
    p.set_transition(c.id, 20, kind=kind)                    # centred: frames 30..49
    return p


def steepest(eng, p, n):
    tl = build.Timeline(eng, p)
    try:
        pic = tl.producer.picture(n, 320, 180)
        a = np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(int)
    finally:
        tl.close()
    row = a[95, 5:-5].sum(axis=1)                             # across the upright stripes (row 95: inside a band)
    return int(np.abs(np.diff(row)).max())


def test_listed_and_drawn():
    assert transitions.KINDS["blur"] == "Blur Dissolve" and transitions.KINDS["radial"] == "Radial Wipe"
    assert "blur" not in transitions.WIPES and "radial" in transitions.WIPES
    v = transitions.luma_map("radial", 0.0, "linear", False, (160, 90))
    assert v[0, -1] < 0.05 and v[-1, 0] > 0.95                # from the top edge round to the left edge


def test_blur_dissolve_softens_the_middle_only(eng, tmp_path):
    plain = project(eng, tmp_path, "dissolve")
    blur = project(eng, tmp_path, "blur")
    assert steepest(eng, blur, 20) == steepest(eng, plain, 20)       # before the transition: sharp
    hard, soft = steepest(eng, plain, 40), steepest(eng, blur, 40)
    assert soft < hard * 0.5, (hard, soft)
    assert steepest(eng, blur, 60) == steepest(eng, plain, 60)       # after it
