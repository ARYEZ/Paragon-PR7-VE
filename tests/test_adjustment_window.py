"""An adjustment clip in the real window (offscreen): GENERATORS' tile places it on the top video track at the playhead
(one Undo step); an effect added to it inverts the picture of the tracks below in the viewer; it has no TITLE tab and a
double-click doesn't open one; the timeline names it ADJUSTMENT CLIP."""
import pytest

from pr7ve import effects
from pr7ve.main_window import MainWindow


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w._autosave.stop()
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["red"])])                 # m1 red
    w.append_media("m1")
    qapp.processEvents()
    yield w
    w.player.stop()
    w.close()


def centre(qapp, win, frame):
    win.seek(frame)
    qapp.processEvents()
    img = win.viewer.image
    c = img.pixelColor(img.width() // 2, img.height() // 2)
    return c.red(), c.green(), c.blue()


def test_place_invert_and_undo(qapp, win):
    assert "adjustment" in effects.TABS["GENERATORS"]
    assert not effects.preview("adjustment").isNull()
    v2 = win.project.add_track("video")
    win._rebuild()
    win.seek(0)
    win.place_title("adjustment")
    clips = [c for c in win.project.track(v2.id).clips]
    assert len(clips) == 1 and win.project.is_adjustment(clips[0])
    assert win.tl.selected == {clips[0].id}
    assert win.history.undo_stack and win.clip_name(clips[0]) == "ADJUSTMENT CLIP"
    win._selection_changed()
    assert win.selected_title() is None and not win.inspector.tab_row.isVisible()
    r, g, b = centre(qapp, win, 5)
    assert r > 200 and g < 60 and b < 60                 # no picture of its own: red shows
    win.add_effect("invert")
    r, g, b = centre(qapp, win, 5)
    assert r < 60 and g > 190 and b > 190                # red's negative: the track below changed
    win.undo()
    r, g, b = centre(qapp, win, 5)
    assert r > 200 and g < 60
    win.undo()
    assert win.project.track(v2.id).clips == []
