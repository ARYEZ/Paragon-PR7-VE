"""The CUT page's Source Tape (Resolve's): every file in the media pool's bin end to end in the source viewer. Marks
and the playhead are tape frames; an edit takes the one file under the In mark (else the playhead) with its own In /
Out. Unit tests on the layout, then the real window on real files (bands 100, red 60, blue 60 frames)."""
from types import SimpleNamespace as NS

import pytest

from pr7ve import sourcetape
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError


def fake(mid, frames, kind="file", still=False):
    return NS(id=mid, frames=frames, kind=kind, still=still, video=True, audio=False)


def test_layout_pick_and_frames():
    media = [fake("a", 100), fake("t1", 500, kind="timeline"), fake("b", 60), fake("c", 1, still=True)]
    lay = sourcetape.layout(media, 25)
    assert lay == [("a", 0, 100), ("b", 100, 60), ("c", 160, 125)]       # a still: STILL_SECONDS at 25 fps
    assert sourcetape.at(lay, 0) == ("a", 0, 0) and sourcetape.at(lay, 130) == ("b", 30, 1)
    assert sourcetape.at(lay, 285) is None                               # past the end
    assert sourcetape.pick(lay, [None, None], 120) == ("b", (None, None))        # the playhead's file, whole
    assert sourcetape.pick(lay, [110, 129], 0) == ("b", (10, 29))               # the In mark's file, its frames
    assert sourcetape.pick(lay, [90, 120], 0) == ("a", (90, None))              # Out on the next file: dropped
    assert sourcetape.pick(lay, [None, 50], 150) == ("a", (None, 50))           # an Out alone picks by itself
    assert sourcetape.tape_frame(lay, "b", 5) == 105 and sourcetape.tape_frame(lay, "x", 0) is None
    with pytest.raises(EditError):
        sourcetape.project(NS(width=320, height=180, fps=(25, 1), rate=25), [fake("t1", 5, kind="timeline")])


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["bands"]), str(media["red"]), str(media["blue"])])   # m1, m2, m3
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def clips(win, track="v1"):
    return [(c.media, c.start, c.src_in, c.src_out) for c in win.project.track(track).clips]


def test_the_tape_holds_every_file_and_edits_take_one(win):
    win.show_page("CUT")
    assert "tape" in win.cut_page.keys
    win.cut_page.keys["tape"].click()
    assert win.viewing == "source" and win.viewer_title.text() == "SOURCE TAPE"
    assert [e[0] for e in win.source["tape"]] == ["m1", "m2", "m3"] and win.source["length"] == 220
    win.seek(110)
    win.mark(0)
    win.seek(129)
    win.mark(1)                                                          # red's frames 10..29 on the tape
    win.acts["append"].trigger()
    assert clips(win) == [("m2", 0, 10, 29)]
    assert win.viewing == "source" and win.source.get("tape")            # the tape stays in the viewer
    win.clear_marks()
    win.seek(170)                                                        # blue under the playhead, no marks: all of it
    win.acts["append"].trigger()
    assert clips(win)[-1] == ("m3", 20, 0, 59)
    win.seek(125)
    win.acts["matchframe"].trigger()                                     # F: red's frame 25 is at 15 on the timeline
    assert win.viewing == "timeline" and win.player.position == 15


def test_a_drag_carries_the_file_under_the_tape(win):
    import json
    from pr7ve.timeline_view import MEDIA_MIME, SOURCE_MIME
    win.show_page("CUT")
    win.cut_edit("tape")
    win.seek(160)
    win.mark(0)
    md = win.source_mime()
    assert bytes(md.data(MEDIA_MIME)).decode() == "m3"
    assert json.loads(bytes(md.data(SOURCE_MIME)))["in"] == 0


def test_removing_a_file_drops_the_tape_and_an_empty_bin_says_so(win):
    win.cut_edit("tape")
    assert win.source is not None
    win._remove(["m2"], "Remove")
    assert win.source is None and win.viewing == "timeline"
    win._remove(["m1", "m3"], "Remove")
    win.said.clear()
    assert not win.load_tape()
    assert win.said and "no clips" in win.said[-1][1]
