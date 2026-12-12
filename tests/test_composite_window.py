"""Composite Mode and Cropping in the real window (offscreen): the inspector's list sets the chosen clip's mode (one
Undo step) and the viewer shows the blend; the Cropping knobs uncover the track below; the list follows the clip chosen."""
import pytest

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
    w.import_media([str(media["red"]), str(media["blue"])])    # m1 red, m2 blue
    w.append_media("m1")                                        # red on V1
    top = []
    w.edit(lambda p: top.extend(p.place("m2", p.add_track("video").id, None, 0, 0, 24)), "Blue on V2")
    w.tl.selected = {top[0].id}
    w._selection_changed()
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def pixel(qapp, win, fx=0.5, fy=0.5, frame=5):
    win.seek(frame)
    qapp.processEvents()
    img = win.viewer.image
    c = img.pixelColor(int(img.width() * fx), int(img.height() * fy))
    return c.red(), c.green(), c.blue()


def top_clip(win):
    return win.project.video_tracks()[1].clips[0]


def test_mode_from_the_inspector(qapp, win):
    r, g, b = pixel(qapp, win)
    assert b > 200 and r < 60                                  # blue covers the red
    steps = len(win.history.undo_stack)
    box = win.inspector.mode
    box.setCurrentIndex(box.findData("lighten"))               # max of red and blue: magenta
    assert top_clip(win).get("composite") == "lighten"
    assert len(win.history.undo_stack) == steps + 1
    r, g, b = pixel(qapp, win)
    assert r > 200 and b > 200 and g < 60
    win.undo()
    assert top_clip(win).get("composite") == "normal"
    assert box.currentData() == "normal"                       # the list follows the clip
    r, g, b = pixel(qapp, win)
    assert b > 200 and r < 60


def test_crop_uncovers_the_track_below(qapp, win):
    w = win.project.width
    knob = win.inspector.knobs[("video", "crop_l")]
    assert knob.high == w and not knob.keys                    # pixels of the project's width; no keyframes
    steps = len(win.history.undo_stack)
    win.inspector.begin.emit()
    for v in (100, w / 4, w / 2):
        win.inspector.change.emit("video", "crop_l", v)
    assert top_clip(win).get("crop_l") == w / 2
    assert len(win.history.undo_stack) == steps + 1
    win._rebuild()
    r, g, b = pixel(qapp, win, 0.25)
    assert r > 200 and b < 60                 # the left half: the red underneath
    r, g, b = pixel(qapp, win, 0.75)
    assert b > 200 and r < 60
