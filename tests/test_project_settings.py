"""Project Settings (resolution, frame rate) and Project Backups, without the window: positions keep their place on the
picture at a new size, the frame rate is locked once a timeline holds clips, and backups are written, listed, pruned
and opened."""
import os
import time

import pytest

from pr7ve import backups, compound, keys, project_settings as ps
from pr7ve.project import EditError, Project


def project(fps=(25, 1)):
    p = Project(1920, 1080, fps)
    p.add_media("/x/a.mp4", {"frames": 250, "width": 1920, "height": 1080, "audio": True})              # m1
    p.add_media("/x/still.png", {"frames": 1, "width": 1920, "height": 1080, "still": True})          # m2
    return p


def test_resolution_scales_positions_keys_and_titles():
    p = project()
    v1 = p.video_tracks()[0]
    c = p.place("m1", v1.id, None, 0, 0, 99)[0]
    c.props["x"], c.props["y"] = 100.0, -54.0
    c.props["keys"] = {"x": ((0, 0.0, ""), (50, 192.0, "a"))}
    t = p.add_title("text", v1.id, 100)
    t.props["tx"], t.props["ty"] = 960.0, 540.0
    size = t.props["size"]
    q = ps.changed(p, 3840, 2160, (25, 1))
    assert (q.width, q.height) == (3840, 2160)
    qc = q.find(c.id)[1]
    assert qc.props["x"] == 200.0 and qc.props["y"] == -108.0
    assert [tuple(k)[:2] for k in qc.props["keys"]["x"]] == [(0, 0.0), (50, 384.0)]
    assert keys.value_at(qc, "x", 50) == pytest.approx(384.0)
    qt = q.find(t.id)[1]
    assert qt.props["tx"] == pytest.approx(1920.0)
    assert qt.props["ty"] == pytest.approx(1080.0)
    assert qt.props["size"] == pytest.approx(size * 2)
    assert (p.width, p.find(c.id)[1].props["x"]) == (1920, 100.0)        # the old project is left alone


def test_resolution_reaches_compound_insides():
    p = project()
    v1 = p.video_tracks()[0]
    c = p.place("m1", v1.id, None, 0, 0, 49)[0]
    c.props["x"] = 40.0
    p.place("m1", v1.id, None, 50, 50, 99)
    mid = compound.make(p, [c.id], "Inside")[0].media
    q = ps.changed(p, 1280, 720, (25, 1))
    inner = q.compounds[mid]["tracks"]
    xs = [cl["props"].get("x") for t in inner for cl in t["clips"] if cl["props"].get("x") is not None]
    assert xs == [pytest.approx(40.0 * 1280 / 1920)]


def test_frame_rate_locked_once_clips_are_placed():
    p = project()
    assert ps.problem(p, 1920, 1080, (30, 1)) is None
    p.place("m1", p.video_tracks()[0].id, None, 0, 0, 9)
    why = ps.problem(p, 1920, 1080, (30, 1))
    assert why and "frame rate" in why
    with pytest.raises(EditError):
        ps.changed(p, 1920, 1080, (30, 1))
    assert ps.problem(p, 3840, 2160, (25, 1)) is None                  # the size still can


def test_frame_rate_rescales_media_and_markers_when_empty():
    p = project()
    p.markers[50] = {"name": "Half", "note": "", "color": "Red", "frames": 25}
    q = ps.changed(p, 1920, 1080, (50, 1))
    assert q.fps == (50, 1)
    assert q.media["m1"].frames == 500
    assert q.media["m2"].frames == 1                                  # a still has any length
    assert 100 in q.markers and q.markers[100]["frames"] == 50


@pytest.mark.parametrize("w,h,fps", [(1921, 1080, (25, 1)), (8, 8, (25, 1)), (1920, 1080, (0, 1)),
                                     (1920, 1080, (1000, 1)), ("x", 1080, (25, 1))])
def test_bad_settings(w, h, fps):
    assert ps.problem(project(), w, h, fps)


def test_rate_names():
    assert ps.rate_name((30000, 1001)) == "29.97"
    assert ps.rate_name((25, 1)) == "25"


def test_backups_written_listed_pruned_and_opened(tmp_path):
    p = project()
    key = backups.key_for(tmp_path / "My Film.pr7ve", "abc")
    assert key.startswith("My Film-")
    assert backups.key_for(None, "abc") == "Untitled-abc"
    assert backups.key_for(tmp_path / "a" / "x.pr7ve", "") != backups.key_for(tmp_path / "b" / "x.pr7ve", "")
    t0 = time.time()
    made = [backups.write(p, key, now=t0 + i * 60, keep=3) for i in range(5)]
    got = backups.listing(key)
    assert [b.path for b in got] == list(reversed(made))[:3]
    assert len(got) == 3 and got[0].when > got[1].when > got[2].when
    assert not made[0].exists() and not made[1].exists()
    assert not [n for n in os.listdir(got[0].path.parent) if n.endswith(".part")]
    q = Project.load(got[0].path)
    assert q.media["m1"].frames == 250
    same = backups.write(p, key, now=t0 + 4 * 60, keep=10)         # the same second: a counter, never overwritten
    assert same != made[4] and same.exists() and made[4].exists()


def test_due():
    assert backups.due(None, 100.0, 10)
    assert not backups.due(100.0, 100.0 + 9 * 60, 10)
    assert backups.due(100.0, 100.0 + 10 * 60, 10)
