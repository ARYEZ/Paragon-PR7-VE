"""Resolve's Color Space Transform (camera log -> Rec.709 / Gamma 2.4) on a node: the published log curves, the
gamut matrices, tone mapping, MLT playing it, and the COLOR page's INPUT / TONE menus."""
import numpy as np
from conftest import close_to

from pr7ve import build, grade, nodes
from pr7ve.project import GRADE, Project
from test_color import mlt_px, settle, win  # noqa: F401  (the window fixture)

MID_GREY = {"slog3": 420 / 1023, "vlog": 0.423, "logc3": 0.391}   # each maker's code value for 18 % grey


def test_mid_grey_lands_on_display_mid_grey():
    want = 0.18 ** (1 / 2.4)
    for kind, code in MID_GREY.items():
        assert abs(float(grade.log_to_linear(kind, code)) - 0.18) < 0.003, kind
        out = grade.run(dict(GRADE, cst_in=kind), np.array([[code] * 3], np.float32))[0]
        assert np.allclose(out, want, atol=0.004), (kind, out)
        assert not grade.neutral(dict(GRADE, cst_in=kind))
    assert grade.neutral(dict(GRADE, cst_in=""))


def test_the_curves_are_continuous_and_rising():
    x = np.linspace(0, 1, 2001)
    for kind in MID_GREY:
        lin = grade.log_to_linear(kind, x)
        assert np.all(np.diff(lin) > 0), kind                      # no step at the toe / log cut
    t = grade.tone_map(np.linspace(0, 10, 2001), "simple")
    assert np.all(np.diff(t) >= 0) and t[0] == 0 and t[-1] == 1
    assert abs(float(grade.tone_map(np.array(0.18), "simple")) - 0.18) < 1e-6
    assert float(grade.tone_map(np.array(2.0), "simple")) < 1 == float(grade.tone_map(np.array(2.0), "none"))


def test_gamut_keeps_greys_grey_and_widens_colours():
    for kind, m in grade._GAMUT.items():
        assert np.allclose(m.sum(axis=1), 1, atol=1e-3), kind      # white stays white
    code = MID_GREY["slog3"]
    dull = np.array([[code + 0.06, code, code - 0.04]], np.float32)  # a warm colour in S-Log3
    out = grade.run(dict(GRADE, cst_in="slog3"), dull)[0]
    plain = grade.tone_map(grade.log_to_linear("slog3", dull[0]), "simple") ** (1 / 2.4)   # no gamut change
    assert out[0] - out[2] > (plain[0] - plain[2]) * 1.2               # the camera's wide gamut opened up


def test_mlt_plays_the_transform(eng, media):
    p = Project(320, 180)
    p.add_media(media["bands"], build.probe(eng, media["bands"]))
    c, _ = p.place("m1", "v1", "a1", 0, 0, 59)
    p.set_props([c.id], cst_in="logc3")
    tl = build.Timeline(eng, p)
    assert not tl.problems
    src = build.Timeline(eng, p, ungraded={c.id}).producer.picture(5).pixel(160, 90)[:3]
    got = tl.producer.picture(5).pixel(160, 90)[:3]
    want = tuple(int(round(v * 255)) for v in grade.run(dict(GRADE, cst_in="logc3"),
                                                       np.array([src], np.float32) / 255.0)[0])
    assert close_to(got, want, 6), (src, got, want)
    data = p.to_dict()
    assert Project.from_dict(data).to_dict() == data


def test_input_and_tone_on_the_color_page(win):  # noqa: F811
    win.seek(30)                                                  # bands.mp4
    win.acts["page_color"].trigger()
    page = win.color
    assert page.cst_combo.currentData() == "" and not page.tone_combo.isEnabled()
    base = mlt_px(win, 30)
    page.set_cst("cst_in", "vlog")
    clip = win.project.track("v1").clips[0]
    assert clip.get("cst_in") == "vlog"
    assert page.cst_combo.currentData() == "vlog" and page.tone_combo.isEnabled()
    settle(win)
    assert mlt_px(win, 30) != base
    page.set_cst("cst_tone", "none")
    assert clip.get("cst_tone") == "none" and page.tone_combo.currentData() == "none"
    page.add_node()                                               # each node has its own
    assert nodes.node_grade(win.project.track("v1").clips[0], 1)["cst_in"] == ""
    assert page.cst_combo.currentData() == ""
    for _ in range(3):
        win.undo()
    assert win.project.track("v1").clips[0].get("cst_in") == ""
