"""Video effects in the real window (offscreen): a tile dropped on a clip or double-clicked onto the chosen clips puts
the effect on, the viewer shows it, the inspector's EFFECTS section changes it (a drag is one Undo step), and ON / ▲ ▼ /
✕ / Paste Attributes work."""
import pytest
from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt
from PySide6.QtGui import QDropEvent

from pr7ve import edits, fx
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
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["bands"]), str(media["red"])])   # m1, m2
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def centre(win):
    img = win.viewer.image
    c = img.pixelColor(img.width() // 2, img.height() // 2)
    return c.red(), c.green(), c.blue()


def video_clip(win):
    return win.project.video_tracks()[0].clips[0]


def test_double_click_puts_the_effect_on_the_chosen_clip_and_the_viewer_shows_it(qapp, win):
    win.append_media("m2")                                    # red
    win.seek(5)
    qapp.processEvents()
    before = centre(win)
    assert before[0] > 200 and before[1] < 60
    c = video_clip(win)
    win.tl.selected = {c.id}
    win._selection_changed()
    win.add_effect("invert")
    qapp.processEvents()
    assert [e["kind"] for e in fx.of(video_clip(win))] == ["invert"]
    after = centre(win)
    assert after[0] < 60 and after[1] > 200 and after[2] > 200     # red inverted = cyan
    assert (0, "on") in win.inspector.fx.keys                 # the inspector shows the effect
    win.undo()
    qapp.processEvents()
    assert not fx.of(video_clip(win))
    assert close(centre(win), before)


def close(a, b, tol=40):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def test_nothing_chosen_says_so(win):
    win.append_media("m2")
    win.tl.selected = set()
    win.add_effect("blur")
    assert win.said and win.said[-1][0] == "info"
    assert not fx.of(video_clip(win))


def test_drop_on_a_clip(qapp, win):
    from PySide6.QtGui import QDragMoveEvent
    win.append_media("m2")
    win.tl.fit()
    qapp.processEvents()
    c = video_clip(win)
    tl = win.tl
    i = tl.lanes().index(win.project.video_tracks()[0])
    pos = QPointF(tl.x_of(c.start + c.frames // 2), tl.lane_rect(i).center().y())
    md = QMimeData()
    md.setData(FX_MIME, b"mirror")
    move = QDragMoveEvent(pos.toPoint(), Qt.DropAction.CopyAction, md, Qt.MouseButton.LeftButton,
                          Qt.KeyboardModifier.NoModifier)
    tl.dragMoveEvent(move)
    assert move.isAccepted()
    tl.dropEvent(QDropEvent(pos, Qt.DropAction.CopyAction, md, Qt.MouseButton.LeftButton,
                            Qt.KeyboardModifier.NoModifier))
    assert [e["kind"] for e in fx.of(video_clip(win))] == ["mirror"]
    assert win.tl.selected == {c.id}
    # an audio lane refuses it
    ai = tl.lanes().index(win.project.audio_tracks()[0])
    move = QDragMoveEvent(QPointF(pos.x(), tl.lane_rect(ai).center().y()).toPoint(), Qt.DropAction.CopyAction, md,
                          Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    tl.dragMoveEvent(move)
    assert not move.isAccepted()


def test_inspector_drag_toggle_move_remove(qapp, win):
    win.append_media("m1")
    c = video_clip(win)
    win.tl.selected = {c.id}
    win._selection_changed()
    win.add_effect("blur")
    win.add_effect("grain")
    panel = win.inspector.fx
    assert set(k for (i, k) in panel.knobs) >= {"strength", "amount"}
    steps = len(win.history.undo_stack)
    panel.begin.emit()
    for v in (10, 20, 30):
        panel.change.emit(0, "strength", v)
    assert fx.of(video_clip(win))[0]["strength"] == 30
    assert len(win.history.undo_stack) == steps + 1
    panel.toggle.emit(0, False)
    assert fx.of(video_clip(win))[0]["on"] is False
    panel.move.emit(1, 0)
    assert [e["kind"] for e in fx.of(video_clip(win))] == ["grain", "blur"]
    panel.remove.emit(0)
    assert [e["kind"] for e in fx.of(video_clip(win))] == ["blur"]
    win.undo()
    assert [e["kind"] for e in fx.of(video_clip(win))] == ["grain", "blur"]


def test_key_colour_asks(win):
    win.append_media("m1")
    c = video_clip(win)
    win.tl.selected = {c.id}
    win._selection_changed()
    win.add_effect("chroma_key")
    win.answers["colour"] = "#ff0000"
    win.inspector.fx.pick_color.emit(0)
    assert fx.of(video_clip(win))[0]["color"] == "#FF0000"


def test_paste_attributes_carries_effects(win):
    win.append_media("m1")
    win.append_media("m2")
    a, b = win.project.video_tracks()[0].clips[:2]
    win.edit(lambda p: fx.add(p, a.id, "vignette"), "fx")
    copied = edits.copy_clips(win.project, [a.id])
    win.edit(lambda p: edits.paste_attributes(p, copied, [b.id], ["fx"]), "paste")
    assert [e["kind"] for e in fx.of(win.project.video_tracks()[0].clips[1])] == ["vignette"]
