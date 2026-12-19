"""Resolve's Fade In to Playhead / Fade Out from Playhead (0.348.0): the clips under the playhead fade from their start
to it, or from it to their end; the other fade shortens when they'd overlap; the picture really fades (a render)."""
import pytest
from conftest import band, close_to

from pr7ve import build, edits
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError, Project


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    for key in ("bands", "red"):
        p.add_media(media[key], build.probe(eng, media[key]))
    a = p.place("m1", "v1", "a1", 0, 20, 49)            # bands at 0-29, sound linked
    r = p.place("m2", "v1", "a1", 30, 10, 39)           # red at 30-59
    p.ids = {"a": a[0].id, "a_snd": a[1].id, "r": r[0].id, "r_snd": r[1].id}
    return p


def clip(p, key):
    return p.find(p.ids[key])[1]


def test_fade_in_to_the_playhead_on_picture_and_sound(eng, proj):
    assert edits.fade_to_playhead(proj, 12, "in") == 2
    assert clip(proj, "a").props["fade_in"] == 12 and clip(proj, "a_snd").props["fade_in"] == 12
    assert "fade_in" not in clip(proj, "r").props
    tl = build.Timeline(eng, proj)
    assert max(tl.producer.picture(0).pixel(160, 90)[:3]) < 30          # black at the clip's start
    assert close_to(tl.producer.picture(20).pixel(160, 90), band(40))   # full after the playhead


def test_fade_out_shortens_an_overlapping_fade_in(proj):
    edits.fade_to_playhead(proj, 40, "in", [proj.ids["r"]])
    assert clip(proj, "r").props["fade_in"] == 10 and "fade_in" not in clip(proj, "r_snd").props  # chosen only
    edits.fade_to_playhead(proj, 35, "out", [proj.ids["r"]])
    c = clip(proj, "r")
    assert c.props["fade_out"] == 25 and c.props["fade_in"] == 5         # 30 frames: 5 + 25


def test_nothing_under_the_playhead(proj):
    with pytest.raises(EditError):
        edits.fade_to_playhead(proj, 30, "in")                          # on red's first frame
    with pytest.raises(EditError):
        edits.fade_to_playhead(proj, 80, "out")


def test_menu_and_undo(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.answers["unsaved"] = "discard"
    try:
        w.import_media([str(media["bands"])])
        w.append_media("m1")
        w.seek(10)
        w.acts["fadeoutplayhead"].trigger()
        c = w.project.video_tracks()[0].clips[0]
        assert c.props["fade_out"] == c.end - 10
        w.undo()
        assert "fade_out" not in w.project.video_tracks()[0].clips[0].props
    finally:
        w.player.stop()
        w.close()
