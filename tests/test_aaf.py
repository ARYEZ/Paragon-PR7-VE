"""AAF (0.465.0, Resolve's File > Export / Import > Timeline .aaf, Avid's interchange): every cut back on the same
frames of the same file, picture and sound linked again, a dissolve back as a dissolve, other tracks kept; the file is
real AAF that pyaaf2 reads as a CompositionMob of picture / sound slots whose clips reach their files' URLs."""
import pytest
from test_interchange import cut, layout, project

from pr7ve import aafio, interchange as ix, timelines
from pr7ve.project import EditError, Project

aaf2 = pytest.importorskip("aaf2")


def back(p, path):
    parsed = ix.parse(path, p.rate)
    by_path = {m.path: m.id for m in p.media.values() if m.kind == "file"}
    q = Project.from_dict(p.to_dict())
    tid, offline = ix.build(q, parsed, lambda name, path: by_path.get(path))
    assert offline == [] and q.timeline == tid
    return q


def test_round_trip(tmp_path):
    p = project()
    v1, a1, b = cut(p)
    p.set_transition(b[0].id, 10)
    v2 = p.add_track("video").id
    a2 = p.add_track("audio").id
    p.place("m2", v2, None, 30, 0, 24)
    p.place("m3", None, a2, 5, 100, 299)
    want = layout(p)
    path = tmp_path / "Cut 1.aaf"
    assert ix.export(p, path, "Cut 1") == []
    assert not (tmp_path / "Cut 1.aaf.part").exists()
    q = back(p, path)
    assert layout(q) == want
    assert timelines.current(q).name == "Cut 1"


def test_the_file_is_aaf(tmp_path):
    p = project()
    v1, a1, b = cut(p)
    path = tmp_path / "x.aaf"
    ix.export(p, path, "X")
    with aaf2.open(str(path), "r") as f:
        comp = list(f.content.toplevel())[0]
        kinds = [str(s.media_kind) for s in comp.slots]
        assert kinds.count("Picture") == len(p.video_tracks()) and kinds.count("Sound") == len(p.audio_tracks())
        clips = [c for s in comp.slots for c in s.segment.components if type(c).__name__ == "SourceClip"]
        assert clips and all(aafio._path_of(c) for c in clips)
        paths = {aafio._path_of(c) for c in clips}
        assert paths <= {m.path for m in p.media.values()}
        assert comp.slots[0].edit_rate == p.fps[0] / p.fps[1]


def test_left_out_and_bad_files(tmp_path):
    p = project()
    v1, a1, b = cut(p)
    p.add_title("text", v1, 120, 25)
    left = ix.export(p, tmp_path / "y.aaf", "Y")
    assert any("title" in x for x in left)
    bad = tmp_path / "bad.aaf"
    bad.write_bytes(b"not an aaf file at all")
    with pytest.raises(EditError):
        ix.parse(bad, p.rate)
