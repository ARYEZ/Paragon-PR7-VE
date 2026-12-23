"""Titles in the real window (offscreen): the Effects library (tabs, search, tiles), a title dropped onto a video track,
the inspector's TITLE tab (text, colour, align, background, the "…" colour), the viewer's box dragged, double-click to
edit, the status line; each checked on the frames the timeline gives and on Undo."""
import pytest
from conftest import band, close_to

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QDragMoveEvent, QDropEvent
from PySide6.QtTest import QTest

from pr7ve import titles
from pr7ve.effects import TABS
from pr7ve.main_window import MainWindow

K = 6                     # the window's project is 1920 x 1080; frames are read at 320 x 180


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.answers["say"] = lambda kind, text: None
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["bands"])])
    w.append_media("m1")
    w.edit(lambda p: p.add_track("video"), "Add track")
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def px(win, frame, x, y):
    return win.timeline.producer.picture(frame, 320, 180).pixel(int(x), int(y))


def box_point(clip):
    """A point in the box's right padding (off the text), in the 320 x 180 frame."""
    b = titles.box(clip, 1920, 1080)
    return (b.right() - 8) / K, b.center().y() / K


def drop(win, kind, track_id, frame):
    tl = win.tl
    i = tl.lanes().index(win.project.track(track_id))
    pos = QPointF(tl.x_of(frame), tl.lane_rect(i).center().y())
    md = win.effects.mime(kind)
    move = QDragMoveEvent(pos.toPoint(), Qt.DropAction.CopyAction, md, Qt.MouseButton.LeftButton,
                          Qt.KeyboardModifier.NoModifier)
    tl.dragMoveEvent(move)
    tl.dropEvent(QDropEvent(pos, Qt.DropAction.CopyAction, md, Qt.MouseButton.LeftButton,
                            Qt.KeyboardModifier.NoModifier))
    return move.isAccepted()


def top(win):
    return win.project.video_tracks()[-1].id


def test_effects_library(win):
    win.show_left("EFFECTS")
    assert win.left.currentWidget() is win.effects and not win.import_key.isVisible()
    assert win.effects.shown() == TABS["TITLES"]
    assert win.effects.hint.text() == "DRAG A TITLE ONTO THE TIMELINE"
    win.effects.show_tab("GENERATORS")
    assert win.effects.shown() == ["solid", "gradient", "radial", "four_color", "fast_noise", "grey_scale", "ten_step", "countdown",
                                   "rectangle", "ellipse", "adjustment"]
    win.effects.search.setText("lower")                      # a search looks through every tab
    assert win.effects.shown() == ["lower_left", "lower_middle", "lower_right", "slide_lower"]
    win.effects.search.setText("")
    win.effects.show_tab("TITLES")
    card = win.effects.model.picture("card")                  # the tile is the title itself: its card colour
    c = card.pixelColor(4, 4)
    assert close_to((c.red(), c.green(), c.blue()), (0x1A, 0x12, 0x14), 4)
    win.show_left("MEDIA POOL")
    assert win.left.currentWidget() is win.pool


def test_drop_a_title_onto_a_video_track(win):
    assert not drop(win, "lower_left", "a1", 10)            # titles go on video tracks only
    assert drop(win, "lower_left", top(win), 10)
    t = win.project.track(top(win))
    assert len(t.clips) == 1
    c = t.clips[0]
    assert win.project.is_title(c) and c.get("kind") == "lower_left" and c.start == 10 and c.frames == 125
    assert win.tl.selected == {c.id}
    assert win.inspector.is_title and win.inspector.title_scroll.isVisibleTo(win)
    assert win.inspector.title.text.toPlainText() == "Name\nSecond line"
    assert win.insp_name.text() == "LOWER THIRD · LEFT"
    assert win.status_left.text() == "1 MEDIA · 2 CLIPS · 1 TITLE · 3 TRACKS"
    assert win.status_right.text() == "DOUBLE-CLICK A TITLE TO EDIT ITS TEXT"
    x, y = box_point(c)
    assert max(px(win, 30, x, y)[:3]) < 60                   # the box over the bands
    assert close_to(px(win, 30, 300, 20), band(30))          # the video elsewhere
    assert close_to(px(win, 5, x, y), band(5))               # before the title starts
    win.undo()
    assert not win.project.track(top(win)).clips


def test_title_tab_changes_the_picture(win):
    drop(win, "lower_left", top(win), 0)
    c = win.project.track(top(win)).clips[0]
    panel = win.inspector.title
    depth = len(win.history.undo_stack)
    panel.text.setFocus()
    for text in ("A", "An", "Ana Lopez"):                     # one typing spell: one Undo step
        panel.text.setPlainText(text)
    assert c.props["text"] == "Ana Lopez"
    assert len(win.history.undo_stack) == depth + 1
    panel.colour.chosen.emit("#F06292")                      # a swatch
    assert c.props["color"] == "#F06292"
    win.answers["colour"] = "#ff7a1a"                       # "…": any colour, through the window's question
    panel.pick.emit("color")
    assert c.props["color"] == "#FF7A1A" and panel.colour.colour == "#FF7A1A"
    panel.align_keys["right"].click()
    assert c.props["align"] == "right"
    panel.align_keys["left"].click()
    win._knob_timer.stop()
    win._rebuild()
    x, y = box_point(c)
    assert max(px(win, 20, x, y)[:3]) < 60
    panel.bg_switch.mousePressEvent(None)                    # BACKGROUND off
    assert c.props["bg"] == 0.0
    win._knob_timer.stop()
    win._rebuild()
    assert close_to(px(win, 20, x, y), band(20))             # no box: the video shows
    win.undo()
    assert win.project.track(top(win)).clips[0].props.get("bg", 75.0) == 75.0
    assert max(px(win, 20, x, y)[:3]) < 60


def test_viewer_box_drags_the_title(win, qapp):
    drop(win, "lower_left", top(win), 0)
    c = win.project.track(top(win)).clips[0]
    win.seek(10)
    qapp.processEvents()
    assert win.viewer.box is not None
    before = win.viewer.box_on_screen()
    tx, ty = c.get("tx"), c.get("ty")
    depth = len(win.history.undo_stack)
    start = before.center().toPoint()
    QTest.mousePress(win.viewer, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
    for dx in (10, 30, 60):
        QTest.mouseMove(win.viewer, start + QPoint(dx, -dx // 2))
    QTest.mouseRelease(win.viewer, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start + QPoint(60, -30))
    k = 1920 / win.viewer.picture_rect().width()
    c = win.project.track(top(win)).clips[0]
    assert c.get("tx") == pytest.approx(tx + 60 * k, abs=2)
    assert c.get("ty") == pytest.approx(ty + 30 * k, abs=2)      # dragged up: Y goes up
    assert len(win.history.undo_stack) == depth + 1
    assert win.inspector.title.knobs["tx"].value == pytest.approx(c.get("tx"))
    after = win.viewer.box_on_screen()
    assert after.left() == pytest.approx(before.left() + 60, abs=1.5)
    win._knob_timer.stop()
    win._rebuild()
    x, y = box_point(c)
    assert max(px(win, 10, x, y)[:3]) < 60                   # the picture follows the box
    win.undo()
    assert win.project.track(top(win)).clips[0].get("tx") == tx


def test_double_click_edits_the_text(win, qapp):
    drop(win, "card", top(win), 0)
    win.tl.selected.clear()
    win.inspector.show_tab("VIDEO")
    c = win.project.track(top(win)).clips[0]
    i = win.tl.lanes().index(win.project.track(top(win)))
    r = win.tl.clip_rect(i, c)
    QTest.mouseDClick(win.tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, r.center().toPoint())
    qapp.processEvents()
    assert win.tl.selected == {c.id}
    assert win.inspector.tab == "TITLE" and win.inspector.title_scroll.isVisibleTo(win)
    assert win.inspector.title.text.textCursor().selectedText() == "Our day"
    # the clip on the timeline: the family's red at its top bar
    img = win.tl.grab().toImage()
    col = img.pixelColor(int(r.left()) + 40, int(r.top()) + 4)
    assert col.red() > 150 and col.green() < 80


def test_double_clicked_tiles(win):
    win.seek(20)
    win.effects.activate("solid")                            # at the playhead, on the top video track
    t = win.project.track(top(win))
    assert [(c.get("kind"), c.start) for c in t.clips] == [("solid", 20)]
    assert close_to(px(win, 30, 160, 90), (0x1A, 0x12, 0x14), 4)
    win.said.clear()
    win.effects.activate("dissolve")                         # the dissolve: Ctrl+T's job (no cut here)
    assert win.said and win.said[-1][0] == "warning"           # nothing before the solid to dissolve from
