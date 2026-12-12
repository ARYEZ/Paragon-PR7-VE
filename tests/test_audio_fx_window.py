"""Audio effects in the real window (offscreen): the library's AUDIO FX tab, a tile dropped on a sound clip (and refused
on a picture), double-click onto the chosen sound clips only, the inspector's AUDIO EFFECTS section (a drag is one
Undo step, ON, order, remove) and Paste Attributes carrying them."""
import pytest
from PySide6.QtCore import QMimeData, QPointF, Qt
from PySide6.QtGui import QDragMoveEvent, QDropEvent

from pr7ve import edits, effects, fx
from pr7ve.main_window import MainWindow
from pr7ve.timeline_view import FX_MIME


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
    w.import_media([str(media["bands"])])               # m1: picture + sound
    w.append_media("m1")
    w.tl.fit()
    qapp.processEvents()
    yield w
    w.player.stop()
    w.close()


def sound(win):
    return win.project.audio_tracks()[0].clips[0]


def picture(win):
    return win.project.video_tracks()[0].clips[0]


def drag(tl, pos, kind: bytes):
    md = QMimeData()
    md.setData(FX_MIME, kind)
    move = QDragMoveEvent(pos.toPoint(), Qt.DropAction.CopyAction, md, Qt.MouseButton.LeftButton,
                          Qt.KeyboardModifier.NoModifier)
    tl.dragMoveEvent(move)
    return md, move.isAccepted()


def test_library_tab_has_the_audio_effects():
    assert effects.TABS["AUDIO FX"] == ["fx." + k for k in fx.AUDIO_ORDER]
    for k in effects.TABS["AUDIO FX"]:
        assert k in effects.FX_KINDS and effects.NAMES[k] == fx.name(k[3:])
        img = effects.preview(k)
        assert not img.isNull() and img.pixelColor(img.width() // 2, img.height() // 2).isValid()


def test_drop_goes_on_sound_and_not_on_pictures(qapp, win):
    tl = win.tl
    c = sound(win)
    ai = tl.lanes().index(win.project.audio_tracks()[0])
    vi = tl.lanes().index(win.project.video_tracks()[0])
    x = tl.x_of(c.start + c.frames // 2)
    _md, ok = drag(tl, QPointF(x, tl.lane_rect(vi).center().y()), b"echo")
    assert not ok                                      # an audio effect over a picture is refused
    pos = QPointF(x, tl.lane_rect(ai).center().y())
    md, ok = drag(tl, pos, b"echo")
    assert ok
    tl.dropEvent(QDropEvent(pos, Qt.DropAction.CopyAction, md, Qt.MouseButton.LeftButton,
                            Qt.KeyboardModifier.NoModifier))
    assert [e["kind"] for e in fx.of(sound(win))] == ["echo"]
    assert fx.of(picture(win)) == []
    _md, ok = drag(tl, pos, b"blur")                   # and a video effect over sound is refused
    assert not ok


def test_double_click_takes_the_chosen_sound_clips(qapp, win):
    win.tl.selected = set()
    win.add_effect("reverb")
    assert win.said and "sound clip" in win.said[-1][1]
    win.tl.selected = {picture(win).id, sound(win).id}    # a linked pair chosen: only the sound takes it
    win._selection_changed()
    win.add_effect("reverb")
    assert [e["kind"] for e in fx.of(sound(win))] == ["reverb"]
    assert fx.of(picture(win)) == []
    assert (0, "on") in win.inspector.afx.keys and not win.inspector.fx.keys


def test_inspector_section_edits_are_undoable(qapp, win):
    c = sound(win)
    win.tl.selected = {c.id}
    win._selection_changed()
    win.add_effect("echo")
    win.add_effect("gate")
    panel = win.inspector.afx
    assert {"delay", "threshold"} <= {k for (_i, k) in panel.knobs}
    steps = len(win.history.undo_stack)
    panel.begin.emit()
    for v in (-40, -30, -20):
        panel.change.emit(1, "threshold", v)
    assert fx.of(sound(win))[1]["threshold"] == -20
    assert len(win.history.undo_stack) == steps + 1        # one drag, one Undo step
    panel.toggle.emit(0, False)
    assert fx.of(sound(win))[0]["on"] is False
    assert [s for s, _r, _p in fx.audio_filters(sound(win))] == ["avfilter.agate"]
    panel.move.emit(1, 0)
    assert [e["kind"] for e in fx.of(sound(win))] == ["gate", "echo"]
    panel.remove.emit(0)
    assert [e["kind"] for e in fx.of(sound(win))] == ["echo"]
    win.undo()
    assert [e["kind"] for e in fx.of(sound(win))] == ["gate", "echo"]


def test_paste_attributes_carries_audio_effects(qapp, win):
    win.append_media("m1")
    first, second = win.project.audio_tracks()[0].clips
    win.tl.selected = {first.id}
    win._selection_changed()
    win.add_effect("tremolo")
    copied = edits.copy_clips(win.project, {first.id})
    assert "audio_fx" in edits.AUDIO_GROUPS
    win.edit(lambda p: edits.paste_attributes(p, copied, [second.id], ["audio_fx"]), "Paste")
    second = win.project.audio_tracks()[0].clips[1]
    assert [e["kind"] for e in fx.of(second)] == ["tremolo"]
