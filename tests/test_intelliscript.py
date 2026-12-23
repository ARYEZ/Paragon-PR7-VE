"""IntelliScript (0.419.0), as Resolve 20's: a script matched against transcripts (two takes of one line, a line
said once, a line nobody says) and built into a new timeline in the script's order, best take on V1 / A1, the other
take above switched off. Real window, one Undo step."""
import pytest

from pr7ve import intelliscript, timelines
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError, Project

SCRIPT = """We open on the harbour at dawn.
The boats come in. Nobody says this line at all."""


def made():
    p = Project()
    timelines.ensure(p)
    for name in ("take1.mov", "take2.mov"):
        p.add_media(f"/x/{name}", {"frames": 500, "width": 1920, "height": 1080, "video": True, "audio": True})
    # take 1 (m1): some chatter, then the first line clearly, then the second line
    p.transcripts["m1"] = {"model": "t", "language": "en", "words": [
        [0.5, 0.8, "Okay,"], [0.9, 1.2, "rolling."],
        [4.0, 4.3, "We"], [4.3, 4.6, "open"], [4.6, 4.8, "on"], [4.8, 5.0, "the"], [5.0, 5.6, "harbour"],
        [5.6, 5.8, "at"], [5.8, 6.4, "dawn."],
        [10.0, 10.2, "The"], [10.2, 10.6, "boats"], [10.6, 10.9, "come"], [10.9, 11.3, "in."]]}
    # take 2 (m2): the first line again with one word wrong
    p.transcripts["m2"] = {"model": "t", "language": "en", "words": [
        [2.0, 2.3, "We"], [2.3, 2.6, "open"], [2.6, 2.8, "at"], [2.8, 3.0, "the"], [3.0, 3.6, "harbour"],
        [3.6, 3.8, "at"], [3.8, 4.4, "dawn."]]}
    return p


def test_lines_and_matches():
    assert intelliscript.lines(SCRIPT) == ["We open on the harbour at dawn.", "The boats come in.",
                                           "Nobody says this line at all."]
    p = made()
    hits = intelliscript.find(p, "We open on the harbour at dawn.")
    assert [h[1] for h in hits] == ["m1", "m2"] and hits[0][0] == 1.0 and (hits[0][2], hits[0][3]) == (2, 8)
    assert intelliscript.find(p, "Nobody says this line at all.") == []


def test_build_puts_takes_in_script_order():
    p = made()
    tid, missing = intelliscript.build(p, SCRIPT, "Script")
    assert p.timeline == tid and missing == ["Nobody says this line at all."]
    v1 = sorted(p.track("v1").clips, key=lambda c: c.start)
    # line 1 from take 1: 4.0 - 0.15 s .. 6.4 + 0.15 s at 25 fps
    assert [(c.media, c.start, c.src_in, c.src_out) for c in v1] == [("m1", 0, 96, 163), ("m1", 68, 246, 286)]
    above = [c for t in p.video_tracks()[1:] for c in t.clips]
    assert [(c.media, c.start, c.props.get("disabled")) for c in above] == [("m2", 0, True)]
    assert all(c.link for c in v1)


def test_refusals():
    p = Project()
    with pytest.raises(EditError, match="Transcribe"):
        intelliscript.plan(p, SCRIPT)
    with pytest.raises(EditError, match="empty"):
        intelliscript.plan(made(), "  \n ... \n")


def test_the_window(qapp):
    w = MainWindow(audio=False)
    w._autosave.stop()
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    try:
        w._load_project(made())
        first = w.project.timeline
        w.answers["intelliscript"] = lambda payload: SCRIPT
        steps = len(w.history.undo_stack)
        w.script_timeline()
        assert w.project.timeline != first and len(w.history.undo_stack) == steps + 1
        assert "2 lines" in w.said[-1][1] and "Nobody says" in w.said[-1][1]
        w.undo()
        assert w.project.timeline == first
    finally:
        w.answers["unsaved"] = "discard"
        w.close()
