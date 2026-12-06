"""Transitions in the real window (offscreen): Ctrl+T / Alt+T / Shift+T, the Effects library's tiles (double-click and
dragged onto a cut), the timeline's boxes (click, an end dragged, the right-click menu: duration, alignment, standard,
copy / paste, delete), Delete, the inspector's TRANSITION section and the status line; each checked on the project
and on the frames the timeline gives."""
import pytest
from conftest import band, close_to

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QDragMoveEvent, QDropEvent
from PySide6.QtTest import QTest

from pr7ve import settings, transitions
from pr7ve.effects import TABS, TRANSITION_KINDS
from pr7ve.main_window import MainWindow

RED = (255, 0, 0)


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: None              # messages are kept in `said`; no boxes in tests
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["bands"]), str(media["red"])])

    def setup(p):
        p.place("m1", "v1", "a1", 0, 0, 59)          # bands 0..59: 40 spare frames after the cut at 60
        p.place("m2", "v1", "a1", 60, 20, 59)        # red 20..59 at 60..99: 20 spare frames before it
    w.edit(setup, "Setup")
    w.seek(58)
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def clips(win, kind="video"):
    t = win.project.video_tracks()[0] if kind == "video" else win.project.audio_tracks()[0]
    return t, t.clips[1]


def span(win, kind="video"):
    t, c = clips(win, kind)
    return win.project.transition_span(t, c)


def px(win, frame, x=160, y=90):
    return win.timeline.producer.picture(frame, 320, 180).pixel(x, y)[:3]


def box_point(win, kind="video", where="center"):
    tl = win.tl
    t, c = clips(win, kind)
    i = tl.lanes().index(t)
    r = tl.transition_rect(i, t, c)
    x = {"center": r.center().x(), "left": r.left(), "right": r.right()}[where]
    return QPoint(int(round(x)), int(r.center().y()))


def drop(win, kind, frame, track="v1"):
    tl = win.tl
    i = tl.lanes().index(win.project.track(track))
    pos = QPointF(tl.x_of(frame), tl.lane_rect(i).center().y())
    md = win.effects.mime(kind)
    move = QDragMoveEvent(pos.toPoint(), Qt.DropAction.CopyAction, md, Qt.MouseButton.LeftButton,
                          Qt.KeyboardModifier.NoModifier)
    tl.dragMoveEvent(move)
    tl.dropEvent(QDropEvent(pos, Qt.DropAction.CopyAction, md, Qt.MouseButton.LeftButton,
                            Qt.KeyboardModifier.NoModifier))
    return move.isAccepted()


def test_ctrl_t_puts_the_standard_transitions_on_both(win, qapp):
    QTest.keyClick(win.tl, Qt.Key.Key_T, Qt.KeyboardModifier.ControlModifier)
    assert span(win) == (12, 12) and span(win, "audio") == (12, 12)      # one second: 25 -> an even 24
    assert transitions.kind_of(clips(win)[1], False) == "dissolve"
    assert transitions.kind_of(clips(win, "audio")[1], True) == "+3"
    assert win.tl.tr_selected == clips(win)[1].id and not win.inspector.transition.isHidden()
    assert win.inspector.transition.kind.currentText() == "Cross Dissolve"
    assert "CROSS DISSOLVE 1.0 S" in win.status_left.text() and "ALT+T VIDEO ONLY" in win.status_right.text()
    mid = px(win, 60)
    assert not close_to(mid, RED) and not close_to(mid, band(60))         # half bands, half red
    win.undo()                                                           # one Undo step for both
    assert span(win) == (0, 0) and span(win, "audio") == (0, 0)
    assert win.inspector.transition.isHidden()


def test_alt_t_and_shift_t(win):
    QTest.keyClick(win.tl, Qt.Key.Key_T, Qt.KeyboardModifier.AltModifier)
    assert span(win) == (12, 12) and span(win, "audio") == (0, 0)
    win.undo()
    QTest.keyClick(win.tl, Qt.Key.Key_T, Qt.KeyboardModifier.ShiftModifier)
    assert span(win) == (0, 0) and span(win, "audio") == (12, 12)


def test_library_tiles_double_click_and_drop(win):
    win.show_left("EFFECTS")
    win.effects.show_tab("TRANSITIONS")
    assert win.effects.shown() == TABS["TRANSITIONS"] == TRANSITION_KINDS
    win.effects.activate("edge")                                         # on the cut nearest the playhead
    assert transitions.kind_of(clips(win)[1], False) == "edge" and span(win, "audio") == (0, 0)
    assert close_to(px(win, 60, 20, 90), RED) and close_to(px(win, 60, 300, 90), band(60))   # left first
    assert not drop(win, "push", 20)                                     # no cut there
    assert drop(win, "push", 61)
    assert transitions.kind_of(clips(win)[1], False) == "push" and span(win) == (12, 12)
    assert not drop(win, "push", 60, "a1")                               # a picture's transition on a sound track
    assert drop(win, "-3", 61, "a1")
    assert transitions.kind_of(clips(win, "audio")[1], True) == "-3" and win.tl.tr_selected == clips(win, "audio")[1].id
    assert win.inspector.transition.heading.text() == "AUDIO TRANSITION"
    assert win.inspector.transition.ease_row.isHidden()


def test_timeline_box_click_end_drag_and_delete(win, qapp):
    win.add_transition()
    win.choose_transition(None)
    win.tl.selected = {clips(win)[1].id}
    win._selection_changed()
    QTest.mouseClick(win.tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, box_point(win))
    assert win.tl.tr_selected == clips(win)[1].id and not win.tl.selected
    start = box_point(win, where="right")
    to = QPoint(int(win.tl.x_of(70)), start.y())                         # the right end to frame 70: 10 a side
    QTest.mousePress(win.tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
    QTest.mouseMove(win.tl, to)
    QTest.mouseRelease(win.tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, to)
    assert span(win) == (10, 10)
    QTest.mouseClick(win.tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     QPoint(int(win.tl.x_of(30)), start.y()))            # a clip: the transition isn't chosen now
    assert win.tl.tr_selected is None
    QTest.mouseClick(win.tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, box_point(win))
    QTest.keyClick(win.tl, Qt.Key.Key_Backspace)
    assert span(win) == (0, 0) and span(win, "audio") == (12, 12)        # the audio one stays, and the clips
    assert len(win.project.video_tracks()[0].clips) == 2


def test_right_click_menu(win, qapp):
    win.add_transition()
    asked = []
    win.answers["transition_menu"] = lambda info: asked.append(info) or ("align", "start")
    QTest.mouseClick(win.tl, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier, box_point(win))
    assert asked[0]["align"] == "center" and asked[0]["standard"] and not asked[0]["paste"]
    assert span(win) == (0, 20)                                          # starts on the edit: all after it
    win.answers["transition_menu"] = "duration"
    win.answers["transition_duration"] = 10
    win.transition_menu(clips(win)[1].id, None)
    assert span(win) == (0, 10)
    win.set_transition(tr_kind="iris")
    win.answers["transition_menu"] = "standard"
    win.transition_menu(clips(win)[1].id, None)
    assert win.standard["video"] == "iris" and settings.get("standard_transition") == "iris"
    assert "iris" in win.effects.model.standard
    win.answers["transition_menu"] = "copy"
    win.transition_menu(clips(win)[1].id, None)
    win.edit(lambda p: p.trim(p.video_tracks()[0].clips[1].id, "out", -10), "Trim")   # red 20..49: 10 spare after
    win.edit(lambda p: p.place("m1", "v1", None, 90, 40, 79), "Another")   # a new cut at 90
    third = win.project.video_tracks()[0].clips[2]
    win.answers["transition_menu"] = lambda info: asked.append(info) or "paste"
    win.transition_menu(third.id, None)
    assert asked[-1]["paste"]
    t = win.project.video_tracks()[0]
    assert transitions.kind_of(t.clips[2], False) == "iris" and t.clips[2].get("tr_align") == "start"
    assert win.project.transition_span(t, t.clips[2]) == (0, 10)
    win.answers["transition_menu"] = "delete"
    win.transition_menu(third.id, None)
    assert win.project.dissolve_frames(t, t.clips[2]) == 0
    settings.set("standard_transition", "dissolve")


def test_inspector_section(win, qapp):
    win.add_transition("video")
    panel = win.inspector.transition
    panel.kind.setCurrentIndex(list(transitions.KINDS).index("edge"))
    assert transitions.kind_of(clips(win)[1], False) == "edge"
    assert not panel.angle.isHidden() and not panel.feather.isHidden() and panel.colour_row.isHidden()
    panel.aligns["end"].click()
    assert span(win) == (20, 0)                                          # red's 20 spare frames before the cut
    panel.duration.set_value(10)
    panel.duration.done.emit()
    assert span(win) == (10, 0)
    panel.angle.set_value(180)
    panel.angle.done.emit()                                              # from the right
    assert clips(win)[1].get("tr_angle") == 180
    assert close_to(px(win, 55, 300, 90), RED) and close_to(px(win, 55, 20, 90), band(55))
    panel.reverse.mousePressEvent(None)
    assert clips(win)[1].get("tr_reverse") is True
    panel.ease.setCurrentIndex(3)
    assert clips(win)[1].get("tr_ease") == "inout"
    panel.kind.setCurrentIndex(list(transitions.KINDS).index("dip"))
    assert not panel.colour_row.isHidden() and panel.angle.isHidden()
    panel.colour.chosen.emit("#FFFFFF")
    assert clips(win)[1].get("tr_color") == "#FFFFFF"
    assert all(v > 220 for v in px(win, 55))                             # the middle of the dip: white
    win.answers["colour"] = "#e8353b"
    panel.pick.emit()
    assert clips(win)[1].get("tr_color") == "#E8353B"
    assert "TRANSITION" in panel.heading.text() and "→" in panel.between.text()
