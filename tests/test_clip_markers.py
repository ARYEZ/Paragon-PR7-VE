"""Resolve's clip markers (0.63.0): M with clips chosen under the playhead marks the clips at a frame of their source,
so a move carries the marker, a trim past it hides it (Undo brings it back), a blade keeps it on the half that shows
it and copies carry it; M on one opens the marker dialog (rename, colour, delete); with nothing chosen M still marks
the timeline; Shift+Down stops at clip markers; the timeline draws them."""
import pytest
from PySide6.QtGui import QImage

from pr7ve import clipmarkers, markers
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["bands"])])
    w.append_media("m1")
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def video(win):
    return win.project.video_tracks()[0].clips[0]


def test_m_marks_the_chosen_clip_not_the_timeline(win, qapp):
    c = video(win)
    win.tl.selected = {c.id}
    win.seek(30)
    qapp.processEvents()
    win.add_marker()
    assert not win.project.markers
    assert [f for f, _m in clipmarkers.shown(video(win))] == [30]
    audio = win.project.audio_tracks()[0].clips[0]                 # linked selection: its sound is marked too
    assert [f for f, _m in clipmarkers.shown(audio)] == [30]


def test_the_marker_travels_with_the_clip(win):
    c = video(win)
    win.edit(lambda p: clipmarkers.add(p, [c.id], 30, color="orange"), "Mark")
    win.edit(lambda p: p.move([c.id], 50), "Move")
    assert [f for f, _m in clipmarkers.shown(video(win))] == [80]
    assert clipmarkers.shown(video(win))[0][1]["color"] == "orange"


def test_trim_hides_it_and_undo_brings_it_back(win):
    c = video(win)
    win.edit(lambda p: clipmarkers.add(p, [c.id], 30), "Mark")
    win.edit(lambda p: p.trim(c.id, "in", 40), "Trim")
    assert clipmarkers.shown(video(win)) == [] and clipmarkers.of(video(win))   # kept, just not shown
    win.undo()
    assert [f for f, _m in clipmarkers.shown(video(win))] == [30]


def test_blade_keeps_it_on_the_half_that_shows_it(win):
    c = video(win)
    win.edit(lambda p: clipmarkers.add(p, [c.id], 70), "Mark")
    win.edit(lambda p: p.blade(50, ["v1"]), "Blade")
    left, right = win.project.video_tracks()[0].clips
    assert clipmarkers.shown(left) == [] and [f for f, _m in clipmarkers.shown(right)] == [70]


def test_m_on_a_clip_marker_opens_it(win, qapp):
    c = video(win)
    win.tl.selected = {c.id}
    win.edit(lambda p: clipmarkers.add(p, [c.id], 20), "Mark")
    win.seek(20)
    qapp.processEvents()
    asked = []
    win.answers["marker"] = lambda payload: asked.append(payload) or {"name": "Slate", "note": "take 2",
                                                                       "color": "amber", "frames": 1}
    win.add_marker()
    assert asked and asked[0]["clip"] is True
    m = clipmarkers.at(video(win), 20)
    assert (m["name"], m["note"], m["color"]) == ("Slate", "take 2", "amber")
    win.answers["marker"] = lambda payload: "delete"
    win.add_marker()
    assert clipmarkers.at(video(win), 20) is None and "markers" not in video(win).props


def test_nothing_chosen_marks_the_timeline(win, qapp):
    win.tl.selected = set()
    win.seek(15)
    qapp.processEvents()
    win.add_marker()
    assert 15 in win.project.markers and not clipmarkers.of(video(win))


def test_shift_down_stops_at_clip_markers(win, qapp):
    c = video(win)
    win.edit(lambda p: markers.add(p, 60), "Timeline marker")
    win.edit(lambda p: clipmarkers.add(p, [c.id], 25), "Clip marker")
    win.seek(0)
    qapp.processEvents()
    win.jump_marker(1)
    assert win.player.position == 25
    win.jump_marker(1)
    assert win.player.position == 60
    win.jump_marker(-1)
    assert win.player.position == 25


def test_not_under_the_playhead_is_refused(win):
    c = video(win)
    with pytest.raises(EditError):
        clipmarkers.add(win.project, [c.id], c.end + 5)


def test_the_timeline_draws_the_flag(win, qapp):
    c = video(win)
    win.edit(lambda p: clipmarkers.add(p, [c.id], 40, color="orange"), "Mark")
    qapp.processEvents()
    img = QImage(win.tl.size(), QImage.Format.Format_ARGB32)
    win.tl.render(img)
    x = round(win.tl.x_of(40))
    top = round(win.tl.lane_top(0) if hasattr(win.tl, "lane_top") else 0)
    found = False
    for y in range(top, top + 20):
        col = img.pixelColor(x, y)
        if col.red() > 200 and 90 < col.green() < 150 and col.blue() < 60:    # orange
            found = True
            break
    assert found
