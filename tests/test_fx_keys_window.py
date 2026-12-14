"""Effect keyframes in the real window (offscreen): the inspector's EFFECTS ◆ keys a setting at the playhead, a
change at another frame makes a second key, the viewer follows, ◀ ▶ jump between them, the timeline's KEYFRAMES lane
gets a row named after the effect, and Undo takes each step back."""
import pytest

from pr7ve import fx, keys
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
    w.import_media([str(media["bands"])])
    w.append_media("m1")
    c = w.project.video_tracks()[0].clips[0]
    w.tl.selected = {c.id}
    w._selection_changed()
    w.add_effect("blur")
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def clip(win):
    return win.project.video_tracks()[0].clips[0]


def test_diamond_and_change_make_keys(qapp, win):
    panel = win.inspector.fx
    assert panel.knobs[(0, "strength")].keys            # Gaussian Blur's strength can be keyed
    win.seek(2)
    qapp.processEvents()
    panel.key.emit(0, "strength")                        # ◆ at frame 2
    assert keys.of(clip(win), "fx0.strength") == ((2, 10.0, "linear"),)
    win.seek(20)
    qapp.processEvents()
    panel.begin.emit()
    panel.change.emit(0, "strength", 80.0)               # a change elsewhere: a second key
    ks = keys.of(clip(win), "fx0.strength")
    assert [(f, v) for f, v, _e in ks] == [(2, 10.0), (20, 80.0)]
    assert fx.of(clip(win))[0]["strength"] == 10.0       # the setting itself didn't move
    win.seek(11)
    qapp.processEvents()
    assert panel.knobs[(0, "strength")].value == pytest.approx(45.0, abs=0.6)
    panel.key_step.emit(0, "strength", -1)               # ◀ goes to the key at 2
    assert win.player.position == 2
    win.undo()
    assert [(f, v) for f, v, _e in keys.of(clip(win), "fx0.strength")] == [(2, 10.0)]
    win.undo()
    assert not keys.animated(clip(win), "fx0.strength")


def test_lane_row_and_the_picture(qapp, win):
    c = clip(win)
    win.edit(lambda p: p.toggle_key(c.id, "fx0.strength", 0), "Keyframe")
    win.edit(lambda p: p.set_value([c.id], "fx0.strength", 0.0, 0), "Key")
    win.edit(lambda p: p.toggle_key(c.id, "fx0.strength", 40), "Keyframe")
    win.edit(lambda p: p.set_value([c.id], "fx0.strength", 100.0, 40), "Key")
    win.tl.keys_open = c.id
    rows = win.tl.key_rows(win.project.video_tracks()[0], clip(win))
    assert ("GAUSSIAN BLUR STRENGTH", ("fx0.strength",)) in rows
    sharp = win.timeline.producer.picture(0, 320, 180)
    soft = win.timeline.producer.picture(40, 320, 180)
    assert sharp.rgba != soft.rgba


def test_not_for_switches(win):
    win.add_effect("hsl_key")
    assert not win.inspector.fx.knobs[(1, "invert")].keys
