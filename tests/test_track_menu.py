"""The track head's menu, as Resolve's: Move Track Up / Down (the picture really changes: the top video track plays
over the other), Add Track above / below, Change Track Name, Change Track Color (clips without their own colour take
it); all one Undo step in the window."""
import pytest

from pr7ve import edits
from pr7ve.edits import EditError
from pr7ve.main_window import MainWindow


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
    w.import_media([str(media["red"]), str(media["blue"])])      # m1 red, m2 blue
    qapp.processEvents()
    yield w
    w.player.stop()
    w.close()


def centre(win):
    img = win.viewer.image
    c = img.pixelColor(img.width() // 2, img.height() // 2)
    return c.red(), c.green(), c.blue()


def names(p, kind):
    return [t.name for t in p.tracks if t.kind == kind]


def test_moving_a_video_track_down_puts_the_other_picture_on_top(qapp, win):
    p = win.project
    v1 = p.video_tracks()[0]
    v2 = p.add_track("video")
    p.place("m1", v1.id, None, 0, 0, 59)                          # red on V1
    p.place("m2", v2.id, None, 0, 0, 59)                          # blue on V2 (on top)
    win._rebuild()
    win.seek(10)
    qapp.processEvents()
    assert centre(win)[2] > 200                                   # blue over red
    win.track_action(v2.id, "down")
    win.seek(10)
    qapp.processEvents()
    assert centre(win)[0] > 200 and centre(win)[2] < 80           # red now plays over blue
    assert [t.id for t in win.project.video_tracks()] == [v2.id, v1.id]
    assert names(win.project, "video") == ["V1", "V2"]            # numbered again in order
    assert win.project.track(v1.id).clips[0].media == "m1"        # the clips went with their track
    win.acts["undo"].trigger()
    assert [t.id for t in win.project.video_tracks()] == [v1.id, v2.id]


def test_refusals_and_audio_order(qapp, win):
    p = win.project
    a1 = p.audio_tracks()[0]
    a2 = p.add_track("audio")
    with pytest.raises(EditError, match="already the top audio"):
        edits.move_track_order(p, a1.id, up=True)
    edits.move_track_order(p, a2.id, up=True)                      # audio: up the screen = earlier
    assert [t.id for t in p.audio_tracks()] == [a2.id, a1.id] and names(p, "audio") == ["A1", "A2"]
    with pytest.raises(EditError):
        edits.rename_track(p, a1.id, "   ")
    with pytest.raises(EditError):
        edits.set_track_color(p, a1.id, "green")


def test_add_rename_and_colour(qapp, win):
    p = win.project
    v1 = p.video_tracks()[0]
    p.place("m1", v1.id, None, 0, 0, 59)
    win._rebuild()
    win.track_action(v1.id, "add_above")
    assert names(win.project, "video") == ["V1", "V2"] and win.project.video_tracks()[0].id == v1.id
    win.track_action(v1.id, "add_below")
    vs = win.project.video_tracks()
    assert vs[1].id == v1.id and names(win.project, "video") == ["V1", "V2", "V3"]
    assert not vs[0].clips                                        # the new one under it is empty
    win.answers["track_name"] = "Graphics"
    win.track_action(v1.id, "rename")
    assert win.project.track(v1.id).name == "Graphics"
    win.track_action(v1.id, "color_amber")
    assert win.project.track(v1.id).get("track_color") == "amber"
    win.tl.grab()                                                 # paints with the track colour
    win.track_action(v1.id, "color_none")
    assert win.project.track(v1.id).get("track_color") is None
    win.acts["undo"].trigger()
    assert win.project.track(v1.id).get("track_color") == "amber"
