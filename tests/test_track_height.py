"""Timeline View Options' track heights (Resolve's video / audio sliders as Small / Medium / Large): each kind of track
takes its own height on the EDIT timeline, the tracks below move down with it, clicks land on the right track,
everything shrinks together when it wouldn't fit, and the choice is remembered."""
import pytest
from PySide6.QtCore import QPointF

from pr7ve import settings
from pr7ve.main_window import MainWindow
from pr7ve.timeline_view import LANE_MIN, TRACK_HEIGHTS


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.answers["unsaved"] = "discard"
    w.resize(1400, 1000)
    w.show()
    w.import_media([str(media["bands"])])
    w.append_media("m1")                                   # V1 + A1
    qapp.processEvents()
    yield w
    w.player.stop()
    w.close()


def test_video_and_audio_tracks_take_their_own_heights(qapp, win):
    tl = win.tl
    tl.resize(tl.width(), 600)
    win.acts["tlheight_video_large"].trigger()
    win.acts["tlheight_audio_small"].trigger()
    assert win.acts["tlheight_video_large"].isChecked() and not win.acts["tlheight_video_medium"].isChecked()
    lanes = tl.lanes()
    v, a = lanes.index(win.project.video_tracks()[0]), lanes.index(win.project.audio_tracks()[0])
    assert tl.lane_rect(v).height() == TRACK_HEIGHTS["large"] - 3
    assert tl.lane_rect(a).height() == TRACK_HEIGHTS["small"] - 3
    assert tl.lane_rect(a).top() >= tl.lane_rect(v).bottom()          # the audio lane starts under the taller one
    for i in (v, a):                                                   # a click in each lane finds its track
        assert tl.lane_at(tl.lane_rect(i).center().y()) is lanes[i]
    c = win.project.audio_tracks()[0].clips[0]
    r = tl.clip_rect(a, c)
    t, hit, _part = tl.hit(QPointF(r.center().x(), r.top() + 2))
    assert hit is c
    assert settings.get("track_height_video") == "large" and settings.get("track_height_audio") == "small"


def test_everything_shrinks_together_when_it_wont_fit(qapp, win):
    for _ in range(6):
        win.project.add_track("video")
    win._rebuild()
    win.acts["tlheight_video_large"].trigger()
    win.acts["tlheight_audio_large"].trigger()
    tl = win.tl
    tl.resize(tl.width(), 400)
    hs = tl.lane_hs()
    assert all(h >= LANE_MIN for h in hs)
    assert sum(hs) <= 400 or all(h == LANE_MIN for h in hs)
    tl.grab()


def test_the_choice_comes_back_in_a_new_window(qapp, media, win):
    win.acts["tlheight_audio_large"].trigger()
    w2 = MainWindow(audio=False)
    try:
        assert w2.tl.track_heights["audio"] == "large" and w2.acts["tlheight_audio_large"].isChecked()
    finally:
        w2.answers["unsaved"] = "discard"
        w2.close()
