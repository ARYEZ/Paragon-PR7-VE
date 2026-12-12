"""Relink and Media Management on real files: offline media found by name in a folder tree (the right copy when a name
is there twice), files copied / moved into one folder (clashing names kept apart, never half a file, a stop leaves no
.part), and only the used ones when asked."""
import os

import pytest
from pathlib import Path

from pr7ve import compound, media_manage as mm
from pr7ve.project import EditError, Project


def write(path, size=1000, byte=b"x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(byte * size)
    return path


def project(paths):
    p = Project(1920, 1080, (25, 1))
    for path in paths:
        p.add_media(str(path), {"frames": 50, "width": 1920, "height": 1080, "audio": True})
    return p


def test_offline_and_relink_by_name(tmp_path):
    a = write(tmp_path / "old" / "Day 2" / "A001.mov")
    b = write(tmp_path / "old" / "b.MP4")
    p = project([a, b])
    os.rename(tmp_path / "old", tmp_path / "gone")
    assert {m.name for m in mm.offline(p)} == {"A001.mov", "b.MP4"}
    new = tmp_path / "drive"
    write(new / "Day 1" / "A001.mov")                         # the same name in another day's folder
    right = write(new / "Day 2" / "A001.mov")
    other = write(new / "deep" / "er" / "B.mp4")             # case doesn't matter
    found = mm.find_in(new, mm.offline(p))
    assert found == {"m1": str(right), "m2": str(other)}
    assert sorted(mm.relink(p, found)) == ["A001.mov", "B.mp4"]
    assert mm.offline(p) == []


def test_relink_from_a_windows_path(tmp_path):
    p = project([tmp_path / "x.mov"])
    p.media["m1"].path = r"D:\Shoots\Day 2\x.mov"
    write(tmp_path / "Day 1" / "x.mov")
    right = write(tmp_path / "Day 2" / "x.mov")
    assert mm.find_in(tmp_path, mm.offline(p)) == {"m1": str(right)}


def test_used_only_counts_compound_insides(tmp_path):
    a, b, c = (write(tmp_path / n) for n in ("a.mov", "b.mov", "c.mov"))
    p = project([a, b, c])
    v1 = p.video_tracks()[0]
    clips = p.place("m1", v1.id, None, 0, 0, 9)
    p.place("m2", v1.id, None, 10, 0, 9)
    compound.make(p, [clips[0].id], "Inner")
    assert mm.used_ids(p) >= {"m1", "m2"} and "m3" not in mm.used_ids(p)
    names = sorted(s.source.name for s in mm.plan(p, tmp_path / "out"))
    assert names == ["a.mov", "b.mov"]
    assert sorted(s.source.name for s in mm.plan(p, tmp_path / "out", used_only=False)) == ["a.mov", "b.mov", "c.mov"]


def test_copy_keeps_clashing_names_apart_and_relinks(tmp_path):
    a = write(tmp_path / "one" / "clip.mov", 9 * 1024 * 1024, b"a")      # bigger than a piece: several pieces
    b = write(tmp_path / "two" / "clip.mov", 10, b"b")
    p = project([a, b])
    out = tmp_path / "out"
    write(out / "clip.mov", 3, b"z")                                     # already in the target: not overwritten
    steps = mm.plan(p, out, used_only=False)
    assert sorted(s.target.name for s in steps) == ["clip (2).mov", "clip (3).mov"]
    seen = []
    done = mm.run(steps, progress=lambda d, t: seen.append((d, t)))
    assert seen[-1][0] == seen[-1][1] == a.stat().st_size + b.stat().st_size
    assert len(seen) > 2
    mm.relink(p, done)
    assert {Path(m.path).read_bytes()[:1] for m in p.files()} == {b"a", b"b"}
    assert (out / "clip.mov").read_bytes() == b"zzz"
    assert a.exists() and b.exists()                                     # a copy leaves the originals
    assert not [n for n in os.listdir(out) if n.endswith(".part")]


def test_move_and_stop(tmp_path):
    a = write(tmp_path / "src" / "a.mov", 9 * 1024 * 1024)
    b = write(tmp_path / "src" / "b.mov", 100)
    p = project([a, b])
    steps = mm.plan(p, tmp_path / "out", used_only=False)
    calls = []
    done = mm.run(steps, stop=lambda: (calls.append(1), len(calls) > 1)[1])   # stops during the first file
    assert done == {}
    assert not [n for n in os.listdir(tmp_path / "out") if n.endswith(".part")]
    done = mm.run(steps, move=True)
    assert set(done) == {"m1", "m2"}
    assert not a.exists() and not b.exists()
    assert all(Path(x).exists() for x in done.values())


def test_offline_refused(tmp_path):
    p = project([tmp_path / "missing.mov"])
    p.place("m1", p.video_tracks()[0].id, None, 0, 0, 9)
    with pytest.raises(EditError):
        mm.plan(p, tmp_path / "out")

