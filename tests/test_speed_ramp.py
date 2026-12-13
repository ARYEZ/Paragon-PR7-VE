"""Speed ramps (Resolve's ramped speed change): a segment's footage stepped from the neighbouring speed to its own (or
the other way), checked on the map and on real frames of ramp.mp4 (source frame k is grey 20 + 2k)."""
import pytest
from test_speed import clip, near, proj, ramp, src  # noqa: F401  (fixtures)

from pr7ve import build, speed
from pr7ve.project import EditError


def _two_speeds(c):
    """100 % for clip frames 0..39, then 200 % (the rest of a 100-frame clip's footage)."""
    speed.add_point(c, 40)
    speed.set_segment(c, 40, 200)


def test_ramp_in_eases_from_the_speed_before():
    c = clip()
    _two_speeds(c)
    last = speed.source_at(c, c.src_out)                       # the footage it ends on
    first = speed.source_at(c, 40)
    grew = speed.ramp(c, 40, "in")
    segs = [s for s in speed.pieces(c) if 40 <= s[0] <= c.src_out]
    assert len(segs) == speed.RAMP_STEPS
    pcts = [p for _w, p, _s in segs]
    assert pcts == sorted(pcts) and 100 < pcts[0] < 120 and 180 < pcts[-1] < 200       # eases up towards 200 %
    assert speed.source_at(c, 40) == first                       # the same footage, start and end
    assert near(speed.source_at(c, c.src_out), last, 1)
    assert grew > 0                                              # slower on the way up: a little longer
    assert speed.source_at(c, 39) == 39                         # the 100 % part is untouched
    for w in range(c.src_in, c.src_out):                         # never backwards, never a jump of more than 2 frames
        d = speed.source_at(c, w + 1) - speed.source_at(c, w)
        assert 0 < d <= 2.1, w


def test_ramp_out_and_refusals():
    c = clip()
    _two_speeds(c)
    speed.add_point(c, 10)                                       # 100 % 0..9 | 100 % 10..39 | 200 %
    speed.ramp(c, 20, "out")                                     # 10..39 eases from 100 % up to the 200 % after
    segs = [p for w, p, _s in speed.pieces(c) if 10 <= w < 40]
    assert segs == sorted(segs) and segs[0] < 110 and segs[-1] > 180
    with pytest.raises(ValueError):
        speed.ramp(c, 0, "in")                                   # nothing before the first segment
    with pytest.raises(ValueError):
        speed.ramp(c, c.frames - 1, "out")                       # nothing after the last
    f = clip()
    speed.add_point(f, 50)
    speed.freeze_segment(f, 60)
    with pytest.raises(ValueError):
        speed.ramp(f, 60, "in")                                  # a freeze has no speed to ramp


def test_project_ramp_plays_the_footage_and_undoes(eng, proj):  # noqa: F811
    v, _a = proj.place("m1", "v1", "a1", 0)
    proj.retime(v.id, "add_point", 40)
    proj.retime(v.id, "segment", 40, 200.0)
    before = proj.to_dict()
    tl = build.Timeline(eng, proj).producer
    end_src = src(tl, tl.length - 1)
    proj.retime(v.id, "ramp", 50, "in")
    c = proj.find(v.id)[1]
    a = proj.track("a1").clips[0]
    assert speed.pieces(a) == speed.pieces(c)                      # the linked sound ramps alike
    tl = build.Timeline(eng, proj).producer
    assert tl.length == c.frames
    # what MLT plays is the map's source frame; timewarp starts a step at a rounded frame of its own and floors
    # fractional source frames, so at a ramp's in-between speeds it may be up to 2 frames off the exact map
    for n in (0, 39, 40, 45, 60, tl.length - 1):
        assert near(src(tl, n), speed.source_at(c, c.src_in + n), 2), n
    assert near(src(tl, tl.length - 1), end_src, 1)
    steps = [src(tl, n + 1) - src(tl, n) for n in range(40, tl.length - 1)]
    assert sum(steps[:5]) < sum(steps[-5:])                       # slow at first, fast at the end: a ramp
    with pytest.raises(EditError):
        proj.retime(v.id, "ramp", 5, "in")
    assert proj.to_dict() != before


def test_the_speed_menu_ramp(qapp, media):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    try:
        w.import_media([str(media["bands"])])
        w.append_media("m1")
        cid = w.project.track("v1").clips[0].id
        w.seek(40)
        w.answers["speed_menu"] = "add_point"
        w.speed_menu(cid, 10, None)
        w.answers["speed_menu"] = ("speed", 200.0)
        w.speed_menu(cid, 60, None)
        plain = speed.pieces(w.project.find(cid)[1])
        seen = {}
        w.answers["speed_menu"] = lambda info: seen.update(info) or "ramp_in"
        w.speed_menu(cid, 60, None)
        assert seen["ramp_in"] and not seen["ramp_out"]
        c = w.project.find(cid)[1]
        assert len([p for p in speed.pieces(c) if 40 <= p[0] <= c.src_out]) == speed.RAMP_STEPS
        assert w.history.steps()[-1] == ("Speed ramp", True)
        w.undo()
        assert speed.pieces(w.project.find(cid)[1]) == plain
    finally:
        w.answers["unsaved"] = "discard"
        w.close()
