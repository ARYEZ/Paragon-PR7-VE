"""Resolve's MIDTONE DETAIL (0.138.0, the primaries bar): local contrast from a wide unsharp mask, up for crispness,
down to soften; no colour change, not in the LUT; the COLOR preview (numpy) matches MLT's render."""
import numpy as np

from pr7ve import build, grade, lutexport, nodes
from pr7ve.project import GRADE
from test_blur_palette import detail, row, steepest, stripes, stripes_project  # noqa: F401 (the stripes fixture)
from test_color import settle, win  # noqa: F401


def test_maths():
    assert GRADE["midtone_detail"] == 0.0 and grade.midtone_detail(GRADE) == 0
    assert grade.midtone_detail({"midtone_detail": 1.0}) == grade.MD_MAX
    assert not grade.neutral({"midtone_detail": 0.4})               # counts as a grade ...
    assert grade.lut_file({"midtone_detail": 0.4}) is None           # ... but makes no LUT
    assert grade.md_size(1080) == grade.UNSHARP_MAX and grade.md_size(180) == 5 and grade.md_size(10) == 3


def test_render_adds_and_takes_away_detail(eng, stripes):
    p, c = stripes_project(eng, stripes)
    plain = row(build.Timeline(eng, p).producer.picture(5, 320, 180))
    p.set_props([c.id], midtone_detail=1.0)
    up = row(build.Timeline(eng, p).producer.picture(5, 320, 180))
    p.set_props([c.id], midtone_detail=-1.0)
    down = row(build.Timeline(eng, p).producer.picture(5, 320, 180))
    assert detail(up) > detail(plain) * 1.1
    assert steepest(down) < steepest(plain) * 0.9                 # edges spread (a blur keeps their total)
    assert abs(up.mean() - plain.mean()) < 6 and abs(down.mean() - plain.mean()) < 6


def test_the_preview_matches_the_render(eng, stripes):
    for md in (1.0, -1.0):
        p, c = stripes_project(eng, stripes, midtone_detail=md)
        plain = build.Timeline(eng, p, ungraded={c.id}).producer.picture(5, 320, 180)
        got = row(build.Timeline(eng, p).producer.picture(5, 320, 180))
        a = np.array([[plain.pixel(x, y)[:3] for x in range(320)] for y in range(180)], np.uint8)
        want = nodes.preview(a, c)[90].astype(np.float32)
        assert np.abs(got - want).mean() < 8, (md, np.abs(got - want).mean())


def test_generate_lut_names_it(eng, stripes):
    _p, c = stripes_project(eng, stripes, midtone_detail=0.5, saturation=0.5)
    assert lutexport.left_out(c) == ["Node 01: midtone detail"]


def test_the_scrub(win):  # noqa: F811
    win.seek(5)
    win.acts["page_color"].trigger()
    page = win.color
    page.show_wheels("primaries")
    s = page.scrubs["midtone_detail"]
    assert s.isVisible() and s.fmt(s.value) == "+0.0"
    win._knob_begin()
    page.set_value("midtone_detail", 0.6)
    clip = win.project.track("v1").clips[0]
    assert clip.get("midtone_detail") == 0.6
    settle(win)
    assert len(win.timeline.spatial_filters(grade.of(clip))) == 1
    win.undo()
    settle(win)
    assert win.project.track("v1").clips[0].get("midtone_detail") == 0.0
