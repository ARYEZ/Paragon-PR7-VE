"""The EDIT page in a real window (offscreen): import, append, drop, blade, transition, inspector, undo, save / open,
playback; each checked on the frames the timeline gives and on the project file."""
import json

import pytest
from conftest import band, close_to, wait

from pr7ve.main_window import MainWindow
from pr7ve.project import SUFFIX


@pytest.fixture
def win(qapp):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.answers["say"] = lambda kind, text: None
    w.resize(1400, 900)
    w.show()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def px(win, frame, x=None, y=None):
    p = win.project
    return win.timeline.producer.picture(frame, 320, 180).pixel(x or 160, y or 90)


def test_import_append_and_the_viewer(win, media):
    added = win.import_media([str(media["bands"]), str(media["red"])])
    assert [m.name for m in added] == ["bands.mp4", "red.mp4"]
    assert win.pool.model.rowCount() == 3                              # the two and Timeline 1
    assert not win.analyser.thumbs["m1"].isNull() and len(win.analyser.peaks["m1"]) == 100
    assert max(win.analyser.peaks["m1"]) > 0.1
    win.append_media("m1")
    win.append_media("m2")
    assert win.project.length == 160
    assert [(c.media, c.start) for c in win.project.track("v1").clips] == [("m1", 0), ("m2", 100)]
    assert [(c.media, c.start) for c in win.project.track("a1").clips] == [("m1", 0), ("m2", 100)]
    assert close_to(px(win, 35), band(35)) and close_to(px(win, 130), (255, 0, 0))
    win.seek(130)
    assert win.player.position == 130 and win.tc.text() == "00:00:05:05"
    img = win.viewer.image
    assert not img.isNull()
    c = img.pixelColor(img.width() // 2, img.height() // 2)
    assert close_to((c.red(), c.green(), c.blue()), (255, 0, 0))


def test_drop_blade_transition_undo(win, media):
    win.import_media([str(media["bands"]), str(media["red"])])
    win.tl.place("m1", "v1", 0)                         # as if dropped on V1 at 0: its sound goes to A1
    win.tl.place("m2", "v1", 40)                        # overwrites 40..99 of the first clip
    assert [(c.media, c.start, c.src_in, c.src_out) for c in win.project.track("v1").clips] == \
        [("m1", 0, 0, 39), ("m2", 40, 0, 59)]
    assert len(win.project.track("a1").clips) == 2
    win.tl.selected.clear()
    win.seek(40)
    win.add_transition()                                 # Ctrl+T at the cut under the playhead
    red = win.project.track("v1").clips[1]
    assert red.dissolve == 0                             # the red clip starts at its first frame: no handle
    assert win.said and "handles" in win.said[-1][1]
    win.seek(70)
    win.split()                                          # Ctrl+B with nothing selected: every track
    assert [c.start for c in win.project.track("v1").clips] == [0, 40, 70]
    assert [c.start for c in win.project.track("a1").clips] == [0, 40, 70]
    third = win.project.track("v1").clips[2]
    win.tl.selected = {third.id}
    win.add_transition()                                 # red into red: 25 frames, 12 each side
    assert win.project.track("v1").clips[2].dissolve == 24
    assert win.project.length == 100
    win.undo()
    assert win.project.track("v1").clips[2].dissolve == 0
    win.undo()
    assert [c.start for c in win.project.track("v1").clips] == [0, 40]
    win.redo()
    assert [c.start for c in win.project.track("v1").clips] == [0, 40, 70]


def test_inspector_moves_the_picture(win, media):
    win.import_media([str(media["red"])])
    win.append_media("m1")
    v = win.project.track("v1").clips[0]
    win.tl.selected = set(win.project.linked([v.id]))      # a click selects the linked sound too
    win._selection_changed()
    assert win.inspector.groups["video"].isVisibleTo(win) and win.inspector.groups["audio"].isVisibleTo(win)
    depth = len(win.history.undo_stack)
    win._knob_begin()
    for z in (0.9, 0.7, 0.5):                            # a drag: one Undo step
        win._knob_change("video", "zoom", z)
    win._knob_timer.stop()
    win._rebuild()
    assert len(win.history.undo_stack) == depth + 1
    assert close_to(px(win, 10, 5, 5), (0, 0, 0)) and close_to(px(win, 10), (255, 0, 0))
    win.undo()
    assert close_to(px(win, 10, 5, 5), (255, 0, 0))


def test_delete_ripple_and_locked(win, media):
    win.import_media([str(media["bands"]), str(media["red"])])
    win.append_media("m2")
    win.append_media("m1")
    first = win.project.track("v1").clips[0]
    win.tl.selected = set(win.project.linked([first.id]))
    win.delete(ripple=False)
    assert [c.start for c in win.project.track("v1").clips] == [60]
    win.undo()
    win.tl.selected = set(win.project.linked([first.id]))
    win.delete(ripple=True)
    assert [c.start for c in win.project.track("v1").clips] == [0]
    assert close_to(px(win, 5), band(5))
    win.edit(lambda p: setattr(p.track("a1"), "locked", True))
    win.tl.selected = {win.project.track("v1").clips[0].id}
    said = len(win.said)
    win.delete(ripple=False)                              # the linked sound is on a locked track
    assert len(win.said) == said + 1 and "locked" in win.said[-1][1]
    assert len(win.project.track("v1").clips) == 1


def test_save_and_open(win, media, tmp_path):
    win.import_media([str(media["bands"])])
    win.append_media("m1")
    assert win.modified
    win.answers["save_path"] = str(tmp_path / "wedding")
    assert win.save()
    saved = tmp_path / ("wedding" + SUFFIX)
    assert json.loads(saved.read_text())["media"][1]["path"] == str(media["bands"])
    assert not win.modified and win.windowTitle().startswith("wedding ")
    win.new_project()
    assert win.project.length == 0
    win.open_project(str(saved))
    assert win.project.length == 100 and close_to(px(win, 55), band(55))
    win.edit(lambda p: p.blade(50))
    win.answers["unsaved"] = "cancel"
    win.new_project()
    assert win.project.length == 100                     # cancelled: still there


def test_playback_advances_and_stops(win, media):
    win.import_media([str(media["bands"])])
    win.append_media("m1")
    win.seek(0)
    win.player.play()
    assert wait(lambda: win.player.position >= 10, timeout=5)
    assert win.transport["play"].isChecked()
    win.stop()
    at = win.player.position
    assert not win.player.playing and not win.transport["play"].isChecked()
    assert wait(lambda: True, timeout=0.2) and win.player.position == at
    img = win.viewer.image
    c = img.pixelColor(img.width() // 2, img.height() // 2)
    assert close_to((c.red(), c.green(), c.blue()), band(at))
    win.seek(95)
    win.player.play()                                    # runs to the end, then stops by itself
    assert wait(lambda: not win.player.playing, timeout=5)
    assert win.player.position == 99


# ---------------------------------------------------------------------------------------------- DELIVER
def test_deliver_page_renders_the_in_out_range(win, media, tmp_path, eng):
    from pr7ve.deliver_page import DeliverPage
    win.import_media([str(media["bands"])])
    win.append_media("m1")
    win.acts["page_deliver"].trigger()                   # Shift+8
    assert win.page == "DELIVER" and win.pages.currentIndex() == 1
    assert win.deliver.isAncestorOf(win.viewer_panel)    # the one viewer moved to this page
    d = win.deliver
    d.preset_keys["PRORES MASTER"].click()
    assert d.combos["format"].currentData() == "mov" and d.combos["video"].currentData() == "prores"
    assert d.combos["audio"].currentData() == "pcm"
    d.preset_keys["YOUTUBE 1080P"].click()
    d.combos["video"].setCurrentIndex(d.combos["video"].findData("prores"))      # ProRes in MP4: refused
    assert d.preset_keys["CUSTOM"].isChecked()
    d._set(folder=str(tmp_path), name="cut")
    said = []
    win.answers["say"] = lambda kind, text: said.append(text)
    assert d.add_job() is False and "ProRes" in said[-1]
    d.combos["format"].setCurrentIndex(d.combos["format"].findData("mov"))
    d.combos["size"].setCurrentIndex(d.combos["size"].findData("854x480"))
    d.combos["audio"].setCurrentIndex(d.combos["audio"].findData("pcm"))
    win.seek(20)
    win.mark(0)
    win.seek(49)
    win.mark(1)
    d.range_inout.setChecked(True)
    d.open_after.setChecked(True)
    opened = []
    win.answers["launch"] = opened.append
    assert d.add_job() is True
    assert d.count.text() == "1 JOB" and len(d.rows) == 1 and d.rows[0].state_text() == "WAITING"
    d.queue.sync = True
    d.render_key.click()
    wait(lambda: d.queue.jobs[0].state == "done", 60)
    out = tmp_path / "cut.mov"
    back = eng.media(out)
    assert back.length == 30 and (int(back["width"]), int(back["height"])) == (854, 480)
    seen = {k: back.picture(k, 320, 180).pixel(160, 90)[:3] for k in (0, 1, 9, 10, 29)}
    for k in seen:
        assert close_to(seen[k], band(20 + k)), (k, seen, {k: band(20 + k) for k in seen})
    wait(lambda: opened)
    assert opened == [("PR7-M", str(out))]               # Open in PR7-M when done
    assert d.rows[0].state_text() == "DONE · OPEN"

    # the same name again: replacing asks first
    win.answers["replace_render"] = "cancel"
    assert d.add_job() is False and len(d.queue.jobs) == 1
    win.answers["replace_render"] = "replace"
    assert d.add_job() is True

    # the settings are remembered (not the name: it follows the project)
    again = DeliverPage(win)
    assert (again.settings.folder, again.settings.format, again.settings.width) == (str(tmp_path), "mov", 854)
    win.acts["page_edit"].trigger()
    assert win.page == "EDIT" and not win.deliver.isAncestorOf(win.viewer_panel)


def test_tool_keys_range_and_glue(win, media):
    """PR7-S's number keys pick the tools (1 SELECT, 2 RANGE, 3 BLADE, 4 GLUE; A and B still work), a RANGE drag
    marks time over the tracks it crosses, Backspace / Delete empty it or take it out, GLUE puts a cut back."""
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    win.import_media([str(media["bands"])])
    win.tl.place("m1", "v1", 0)
    win.activateWindow()
    QTest.qWait(50)                                     # the window active, so its shortcuts take the keys
    for key, tool in ((Qt.Key.Key_2, "range"), (Qt.Key.Key_3, "blade"), (Qt.Key.Key_4, "glue"),
                      (Qt.Key.Key_1, "select"), (Qt.Key.Key_B, "blade"), (Qt.Key.Key_A, "select"),
                      (Qt.Key.Key_2, "range")):
        QTest.keyClick(win, key)
        assert win.tl.tool == tool and win.audio.tl.tool == tool and win.tool_keys[tool].isChecked()
    tl = win.tl
    tl.snapping = False
    y = int(tl.lane_rect(0).center().y())               # V1 ...
    y2 = int(tl.lane_rect(1).center().y())              # ... down to A1
    QTest.mousePress(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(int(tl.x_of(20)), y))
    QTest.mouseMove(tl, QPoint(int(tl.x_of(30)), y2))
    QTest.mouseRelease(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(int(tl.x_of(30)), y2))
    assert tl.range == (20, 30, frozenset({"v1", "a1"}))
    win.delete(ripple=True)                             # Delete: the ten frames come out of both tracks
    assert tl.range is None and win.project.length == 90
    assert [(c.start, c.src_in) for c in win.project.track("v1").clips] == [(0, 0), (20, 30)]
    QTest.keyClick(win, Qt.Key.Key_4)
    QTest.mouseClick(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(int(tl.x_of(5)), y))
    assert win.said and "glued" in win.said[-1][1]      # 0..19 and 30.. don't carry straight on
    win.undo()
    assert win.project.length == 100
    win.seek(50)
    win.split()
    assert len(win.project.track("v1").clips) == 2
    QTest.mouseClick(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(int(tl.x_of(30)), y))
    assert [(c.start, c.src_out) for t in win.project.tracks for c in t.clips] == [(0, 99), (0, 99)]
    QTest.keyClick(win, Qt.Key.Key_2)
    tl.range = (10, 20, frozenset({"v1"}))
    QTest.keyClick(win, Qt.Key.Key_Escape)               # Esc clears the range
    assert tl.range is None
