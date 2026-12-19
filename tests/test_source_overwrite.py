"""Source timecode and Resolve's Source Overwrite on real files: camera A starts at 01:00:10:00, camera B at
01:00:11:00 (25 fps). With A on the timeline from its frame 5 at frame 100, B lands on the track above at frame 120,
where its first frame's timecode meets A's, and the timeline plays B there."""
import pytest

from pr7ve import build, edits, mlt, pool
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError, Project

from conftest import FPS, H, W


def tagged(path, colour, frames, tc):
    eng = mlt.Engine(W, H, FPS)
    try:
        eng.colour(colour, frames).render(str(path), an=1, **{"meta.attr.timecode.markup": tc})
    finally:
        eng.close()
    return path


@pytest.fixture(scope="module")
def cams(tmp_path_factory):
    d = tmp_path_factory.mktemp("cams")
    return tagged(d / "a.mov", "#ff0000", 60, "01:00:10:00"), tagged(d / "b.mov", "#0000ff", 40, "01:00:11:00")


def test_timecode_is_read(eng, cams):
    assert build.tc_frames("01:00:10:00", 25) == (3600 + 10) * 25
    assert build.tc_frames("00:00:01;12", 30) == 42 and build.tc_frames("nonsense", 25) == -1
    assert build.tc_frames("00:00:00:25", 25) == -1
    info = build.probe(eng, str(cams[0]))
    assert info["tc"] == (3600 + 10) * 25
    p = Project(W, H, FPS)
    m = p.add_media(str(cams[0]), info)
    assert m.tc == info["tc"] and Project.from_dict(p.to_dict()).media[m.id].tc == m.tc
    assert pool.column_text(m, "start_tc", 25) == "01:00:10:00"


def test_source_overwrite_lines_up_by_timecode(eng, cams):
    p = Project(W, H, FPS)
    a = p.add_media(str(cams[0]), build.probe(eng, str(cams[0])))
    b = p.add_media(str(cams[1]), build.probe(eng, str(cams[1])))
    p.place(a.id, "v1", None, 100, 5, 59)                   # A's frame 5 (01:00:10:05) at timeline 100
    made = edits.source_overwrite(p, b.id, 110)
    t, c = p.find(made[0])
    assert t.id != "v1" and t.kind == "video"
    assert (c.start, c.src_in, c.src_out) == (120, 0, 39)  # 01:00:11:00 = A's frame 25 = timeline 120
    tl = build.Timeline(eng, p)
    assert tl.producer.picture(110, 64, 36).pixel(32, 18)[:3][0] > 200          # A below
    assert tl.producer.picture(125, 64, 36).pixel(32, 18)[:3][2] > 200          # B on top
    tl.close()
    made = edits.source_overwrite(p, b.id, 110, source=(10, 19))   # B's In / Out: still by timecode
    c = p.find(made[0])[1]
    assert (c.start, c.src_in, c.src_out) == (130, 10, 19)


def test_refusals(eng, cams, tmp_path):
    p = Project(W, H, FPS)
    a = p.add_media(str(cams[0]), build.probe(eng, str(cams[0])))
    b = p.add_media(str(cams[1]), build.probe(eng, str(cams[1])))
    with pytest.raises(EditError, match="playhead over a clip"):
        edits.source_overwrite(p, b.id, 0)
    p.place(a.id, "v1", None, 0)
    plain = tagged(tmp_path / "plain.mov", "#ff0000", 20, "")
    c = p.add_media(str(plain), build.probe(eng, str(plain)))
    assert c.tc == -1
    with pytest.raises(EditError, match="no source timecode"):
        edits.source_overwrite(p, c.id, 5)
    early = p.add_media(str(cams[0]), dict(build.probe(eng, str(cams[0])), tc=0))
    with pytest.raises(EditError, match="ends before"):
        edits.source_overwrite(p, early.id, 5)


def test_from_the_cut_page(qapp, cams):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    try:
        w.import_media([str(cams[0]), str(cams[1])])
        w.append_media("m1")                                 # A at 0
        w.seek(10)
        w.pool.append.emit("m2")                             # B in the source viewer
        w.cut_edit("source")
        c = [c for t in w.project.video_tracks() if t.id != "v1" for c in t.clips]
        assert [(x.media, x.start) for x in c] == [("m2", 25)]
    finally:
        w.player.stop()
        w.close()
