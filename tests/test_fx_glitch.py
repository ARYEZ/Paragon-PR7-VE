"""Resolve FX Digital Glitch (0.301.0): bands of the picture torn sideways with their colours split, the same on every
play of a frame, new ones each step. A left-to-right ramp is rendered through the engine and read back row by row."""
import numpy as np

from pr7ve import build, fx, mlt
from pr7ve.project import Project

SW, SH = 320, 180


def ramp_project(tmp_path, params):
    from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter
    img = QImage(SW, SH, QImage.Format.Format_RGB32)
    p = QPainter(img)
    g = QLinearGradient(0, 0, SW, 0)
    g.setColorAt(0, QColor(0, 0, 0))
    g.setColorAt(1, QColor(255, 255, 255))
    p.fillRect(0, 0, SW, SH, g)
    p.end()
    img.save(str(tmp_path / "ramp.png"))
    eng = mlt.Engine(SW, SH, (25, 1))
    pr = Project(SW, SH)
    m = pr.add_media(str(tmp_path / "ramp.png"), build.probe(eng, str(tmp_path / "ramp.png")))
    eng.close()
    c = pr.place(m.id, "v1", None, 0, 0, 49)[0]
    if params is not None:
        c.props["fx"] = [{**fx.new("glitch"), **params}]
    return pr


def frame(pr, f):
    eng = mlt.Engine(SW, SH, (25, 1))
    try:
        tl = build.Timeline(eng, pr)
        pic = tl.producer.picture(f, SW, SH)
        a = np.frombuffer(pic.rgba, np.uint8).reshape(SH, SW, 4)[..., :3].astype(int).copy()
        tl.close()
        return a
    finally:
        eng.close()


def torn_rows(a, plain):
    """Rows whose green differs from the plain ramp's (a band moved sideways)."""
    return np.where(np.abs(a[:, SW // 4:3 * SW // 4, 1] - plain[:, SW // 4:3 * SW // 4, 1]).mean(1) > 6)[0]


def test_bands_tear_and_repeat_on_a_seek(tmp_path):
    plain = frame(ramp_project(tmp_path, None), 3)
    pr = ramp_project(tmp_path, {"amount": 60.0, "strength": 60.0, "size": 10.0, "speed": 5.0, "split": 0.0})
    a = frame(pr, 3)
    rows = torn_rows(a, plain)
    assert 0 < len(rows) < SH                                 # some bands torn, not all
    assert len(rows) % round(SH * 0.10) in (0, 1, round(SH * 0.10) - 1)   # whole bands of 10 % of the height
    assert (frame(pr, 3) == a).all()                          # the same frame tears the same way again
    later = frame(pr, 3 + 25 // 5 * 2)                        # two steps on: other bands
    assert set(torn_rows(later, plain)) != set(rows)


def test_colour_split_and_nothing_at_zero(tmp_path):
    pr = ramp_project(tmp_path, {"amount": 100.0, "strength": 0.0, "size": 10.0, "speed": 5.0, "split": 4.0})
    a = frame(pr, 2)
    mid = a[SH // 2, SW // 4:3 * SW // 4]
    assert (mid[:, 0] - mid[:, 2]).mean() > 8                 # red read further right on a rising ramp than blue
    assert fx.glitch({**fx.new("glitch"), "amount": 0.0}) == []
    assert fx.glitch({**fx.new("glitch"), "strength": 0.0, "split": 0.0}) == []
