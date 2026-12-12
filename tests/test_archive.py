"""Export / Restore Project Archive on real files: every used file (a used subclip's file too) and every LUT a grade
uses (node 01, other nodes, stills) copied into "<name> Archive", the archived project pointed at the copies, the open
project untouched; a moved archive relinks itself; offline files and an existing folder refused; a stop keeps nothing."""
import os
import shutil

import pytest

from pr7ve import archive, compound, nodes, subclips
from pr7ve.project import EditError, Project

CUBE = "LUT_3D_SIZE 2\n" + "".join(f"{r} {g} {b}\n" for b in (0, 1) for g in (0, 1) for r in (0, 1))


def write(path, data=b"x" * 1000):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data) if isinstance(data, bytes) else path.write_text(data)
    return path


def shoot(tmp_path):
    a = write(tmp_path / "shoot" / "a.mov")
    b = write(tmp_path / "shoot" / "other" / "a.mov", b"y" * 500)   # the same name: kept apart
    c = write(tmp_path / "shoot" / "unused.mov")
    lut1 = write(tmp_path / "luts" / "look.cube", CUBE)
    lut2 = write(tmp_path / "luts" / "node.cube", CUBE)
    p = Project(1920, 1080, (25, 1))
    for path in (a, b, c):
        p.add_media(str(path), {"frames": 50, "width": 1920, "height": 1080, "audio": False})
    v1 = p.video_tracks()[0]
    c1 = p.place("m1", v1.id, None, 0, 0, 9)[0]
    p.place("m2", v1.id, None, 10, 0, 9)
    c1.props["lut"] = str(lut1)
    c1.props.update(nodes.add_node(c1, 0)[0])
    c1.props["nodes"][0]["grade"]["lut"] = str(lut2)
    return p, c1, (a, b, c, lut1, lut2)


def test_archive_copies_used_files_and_luts(tmp_path):
    p, c1, (a, b, c, lut1, lut2) = shoot(tmp_path)
    before = p.to_dict()
    pl = archive.plan(p, tmp_path / "out", "Trip")
    assert pl.folder == tmp_path / "out" / "Trip Archive"
    assert sorted(s.target.name for s in pl.media) == ["a (2).mov", "a.mov"]
    assert sorted(s.target.name for s in pl.luts) == ["look.cube", "node.cube"]
    out = archive.run(p, pl)
    assert out == pl.folder / "Trip.pr7ve" and out.exists()
    assert p.to_dict() == before                              # the open project is untouched
    q = Project.load(out)
    for mid, src in (("m1", a), ("m2", b)):
        path = q.media[mid].path
        assert path.startswith(str(pl.folder / "Media")) and open(path, "rb").read() == src.read_bytes()
    assert q.media["m3"].path == str(c)                        # not used: not copied, left where it was
    clip = q.video_tracks()[0].clips[0]
    assert clip.props["lut"] == str(pl.folder / "LUTs" / "look.cube")
    assert clip.props["nodes"][0]["grade"]["lut"] == str(pl.folder / "LUTs" / "node.cube")
    assert not list(pl.folder.rglob("*.part"))


def test_moved_archive_relinks_itself(tmp_path):
    p, _, _ = shoot(tmp_path)
    out = archive.run(p, archive.plan(p, tmp_path / "out", "Trip"))
    shutil.move(str(out.parent), str(tmp_path / "elsewhere"))
    shutil.rmtree(tmp_path / "shoot")
    shutil.rmtree(tmp_path / "luts")
    q = Project.load(tmp_path / "elsewhere" / "Trip.pr7ve")
    found, luts = archive.relink_beside(q, tmp_path / "elsewhere" / "Trip.pr7ve")
    assert found == {"m1": str(tmp_path / "elsewhere" / "Media" / "a.mov"),
                     "m2": str(tmp_path / "elsewhere" / "Media" / "a (2).mov")}
    assert luts == 2
    clip = q.video_tracks()[0].clips[0]
    assert clip.props["lut"] == str(tmp_path / "elsewhere" / "LUTs" / "look.cube")


def test_windows_paths_relink_beside(tmp_path):
    p = Project(1920, 1080, (25, 1))
    p.add_media(r"D:\Shoot\x.mov", {"frames": 50, "width": 1920, "height": 1080, "audio": False})
    write(tmp_path / "Media" / "x.mov")
    found, _ = archive.relink_beside(p, tmp_path / "p.pr7ve")
    assert found == {"m1": str(tmp_path / "Media" / "x.mov")}


def test_compound_insides_subclips_and_stills(tmp_path):
    p, c1, (a, b, c, lut1, lut2) = shoot(tmp_path)
    compound.make(p, [c1.id], "Inner")                        # m1 now only inside the compound
    sub = subclips.make(p, "m3", 5, 20, "Part")               # a subclip of the unused file, then used
    p.place(sub.id, p.video_tracks()[0].id, None, 30, 0, 5)
    lut3 = write(tmp_path / "luts" / "still.cube", CUBE)
    p.stills.append({"id": "g1", "label": "1.1.1", "grade": {"lut": str(lut3)}, "image": ""})
    pl = archive.plan(p, tmp_path / "out", "Trip")
    assert sorted(s.source.name for s in pl.media) == ["a.mov", "a.mov", "unused.mov"]
    assert sorted(s.target.name for s in pl.luts) == ["look.cube", "node.cube", "still.cube"]
    q = Project.load(archive.run(p, pl))
    assert q.media[sub.id].path == q.media["m3"].path
    assert q.media["m3"].path.startswith(str(pl.folder))
    assert q.stills[0]["grade"]["lut"] == str(pl.folder / "LUTs" / "still.cube")


def test_refusals_and_stop(tmp_path):
    p, _, (a, *_) = shoot(tmp_path)
    (tmp_path / "out" / "Trip Archive").mkdir(parents=True)
    with pytest.raises(EditError, match="already"):
        archive.plan(p, tmp_path / "out", "Trip")
    pl = archive.plan(p, tmp_path / "out2", "Trip")
    assert archive.run(p, pl, stop=lambda: True) is None
    assert not pl.folder.exists()                              # a stopped archive keeps nothing
    os.remove(a)
    with pytest.raises(EditError, match="a.mov"):
        archive.plan(p, tmp_path / "out3", "Trip")
