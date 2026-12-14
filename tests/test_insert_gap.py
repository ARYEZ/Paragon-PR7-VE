"""Insert Gap (Resolve's Timeline > Insert Gap): empty time at the playhead on every track that ripples, the clip under
the playhead cut there, picture and sound kept in sync; checked in the built timeline; one Undo step in the window."""
import pytest
from conftest import band, close_to

from pr7ve import build, edits, settings
from pr7ve.project import EditError
from test_clip_duration import layout, proj, two_clips, win  # noqa: F401

BLACK = (0, 0, 0)


def test_a_gap_at_the_playhead_moves_everything_after_it(eng, proj):  # noqa: F811
    two_clips(proj)                                        # bands 0..29, red 30..59
    edits.insert_gap(proj, 20, 25)
    want = [("m1", 0, 0, 20), ("m1", 45, 20, 10), ("m2", 55, 0, 30)]
    assert layout(proj)[0] == want and layout(proj, "audio")[0] == want   # the bands clip cut at 20, sound alike
    pic = build.Timeline(eng, proj).producer
    assert close_to(pic.picture(30).pixel(160, 90), BLACK)                 # inside the gap
    assert close_to(pic.picture(47).pixel(160, 90), band(22))              # the rest of the bands, later
    assert close_to(pic.picture(60).pixel(160, 90), (255, 0, 0))           # red moved on by 25


def test_locked_tracks_stay_and_nothing_to_ripple_is_refused(proj):  # noqa: F811
    two_clips(proj)
    a = proj.audio_tracks()[0]
    a.locked = True
    edits.insert_gap(proj, 30, 10)
    assert layout(proj)[0][1][1] == 40 and layout(proj, "audio")[0][1][1] == 30
    for t in proj.tracks:
        t.locked = True
    with pytest.raises(EditError):
        edits.insert_gap(proj, 0, 10)
    with pytest.raises(EditError):
        edits.insert_gap(proj, 0, 0)


def test_window_asks_remembers_and_undoes(qapp, win):  # noqa: F811
    win.edit(lambda p: two_clips(p), "Setup")
    win.player.seek(30)
    asked = []
    win.answers["gap_duration"] = lambda payload: asked.append(payload) or 12
    win.acts["insertgap"].trigger()
    assert asked[0]["frames"] == round(win.project.fps[0] / win.project.fps[1])              # a second at first
    assert [c.start for c in win.project.video_tracks()[0].clips] == [0, 42]
    assert int(settings.get("gap_frames")) == 12
    win.undo()
    assert [c.start for c in win.project.video_tracks()[0].clips] == [0, 30]
    win.acts["insertgap"].trigger()
    assert asked[1]["frames"] == 12                                     # remembered
