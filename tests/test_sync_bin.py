"""Resolve's Sync Bin (0.343.0) on real files with source timecode (25 fps): camera A from 01:00:10:00 (60 frames),
camera B from 01:00:11:00 (40 frames), a recorder from 01:00:09:00 (100 frames), and a clip from another hour. With A's
frame 5 at timeline 100, the playhead at 130 shows A's frame 35 = 01:00:11:10: B's frame 10 and the recorder's 60."""
import pytest
from test_source_overwrite import tagged

from pr7ve import build, syncbin
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError, Project

from conftest import FPS, H, W


@pytest.fixture(scope="module")
def shoot(tmp_path_factory):
    d = tmp_path_factory.mktemp("shoot")
    return [tagged(d / "a.mov", "#ff0000", 60, "01:00:10:00"), tagged(d / "b.mov", "#0000ff", 40, "01:00:11:00"),
            tagged(d / "c.mov", "#00ff00", 100, "01:00:09:00"), tagged(d / "d.mov", "#ffffff", 30, "02:00:00:00")]


def project(eng, shoot):
    p = Project(W, H, FPS)
    ms = [p.add_media(str(f), build.probe(eng, str(f))) for f in shoot]
    p.place(ms[0].id, "v1", None, 100, 5, 59)
    return p, ms


def test_matches_by_timecode(eng, shoot):
    p, (a, b, c, d) = project(eng, shoot)
    clip, tc = syncbin.moment(p, 130)
    assert clip.media == a.id and tc == (3600 + 11) * 25 + 10
    assert syncbin.matches(p, 130) == [(b.id, 10), (c.id, 60)]
    assert syncbin.matches(p, 101) == [(c.id, 31)]              # 01:00:10:06: B hasn't started yet
    sub = p.add_media(str(shoot[0]), build.probe(eng, str(shoot[0])))   # the same file again counts as another file
    assert (sub.id, 35) in syncbin.matches(p, 130)


def test_refusals(eng, shoot, tmp_path):
    p, (a, b, c, d) = project(eng, shoot)
    with pytest.raises(EditError, match="playhead over a clip"):
        syncbin.matches(p, 10)
    plain = tagged(tmp_path / "plain.mov", "#ff0000", 20, "")
    m = p.add_media(str(plain), build.probe(eng, str(plain)))
    p.place(m.id, "v1", None, 0)
    with pytest.raises(EditError, match="no source timecode"):
        syncbin.matches(p, 5)
    p.find(p.tracks[0].clips[-1].id)[1].props["retime"] = [[0, 50.0, 5]]
    with pytest.raises(EditError, match="speed change"):
        syncbin.matches(p, 130)


def test_window_opens_the_match_at_the_moment(qapp, shoot):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    try:
        w.import_media([str(f) for f in shoot])
        w.append_media("m1")                                 # A at 0, from its frame 0 (01:00:10:00)
        w.seek(30)                                           # 01:00:11:05
        found = w.sync_bin()
        assert found == [("m2", 5), ("m3", 55)]
        assert sorted(m.id for m in w.pool.selected()) == ["m2", "m3"]
        assert w.viewing == "source" and w.source["media"] == "m2" and w.player.position == 5
        w.show_viewer("timeline")
        w.seek(200)
        assert w.sync_bin() == [] and "playhead over a clip" in w.said[-1][1]
    finally:
        w.player.stop()
        w.close()
