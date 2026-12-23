"""The media pool's Duplicate Clip (0.440.0): a second pool item for the same file, "<name> Copy", in the same bin,
with its colour and transcript; titles / timelines aren't copied; one Undo step; chosen afterwards."""
import pytest

from pr7ve import build, edits
from pr7ve.project import EditError, Project


def test_engine(eng, media):
    p = Project(320, 180)
    m = p.add_media(media["red"], build.probe(eng, media["red"]), bin="MASTER")
    m.color = "Orange"
    p.transcripts[m.id] = {"model": "tiny", "language": "en", "words": [[0, 1, "hi"]]}
    (a,) = edits.duplicate_media(p, [m.id])
    twin = p.media[a]
    assert a != m.id and twin.path == m.path and twin.name == m.name + " Copy" and twin.bin == m.bin
    assert twin.color == "Orange" and twin.frames == m.frames and p.transcripts[a]["words"] == [[0, 1, "hi"]]
    (b,) = edits.duplicate_media(p, [m.id])
    assert p.media[b].name == m.name + " Copy 2"
    twin.color = "Pink"
    assert m.color == "Orange"                                       # a real copy
    assert Project.from_dict(p.to_dict()).media[a].path == m.path
    with pytest.raises(EditError):
        edits.duplicate_media(p, ["t1"])                             # the timeline isn't a file


def test_window(qapp, media):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w._autosave.stop()
    w.import_media([str(media["red"])])
    n = len(w.project.media)
    made = w.duplicate_media(["m1"])
    assert len(made) == 1 and len(w.project.media) == n + 1
    assert w.history.steps()[-1][0] == "Duplicate clip"
    assert [x.id for x in w.pool.selected()] == made
    assert w.project.track("v1").clips == []                         # nothing on the timeline
    w.undo()
    assert len(w.project.media) == n
    w.answers["unsaved"] = "discard"
    w.close()
