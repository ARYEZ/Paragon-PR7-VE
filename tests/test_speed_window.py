"""Speed in the real window (offscreen): Change Clip Speed (R) through its dialog, the retime controls (Ctrl+R) and the
segment menu, a speed point dragged on the timeline, the inspector's SPEED section and the status line; each checked
on the frames the timeline gives (bands.mp4 changes colour every 10 frames: at 50 % a band lasts 20) and on Undo."""
import pytest
from conftest import band, close_to

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from pr7ve import settings, speed
from pr7ve.main_window import MainWindow
from pr7ve.speed_dialog import SpeedDialog, parse_timecode


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["bands"]), str(media["red"])])
    w.append_media("m1")                                 # bands: video + sound, 0..99
    w.append_media("m2")                                 # red: 100..159
    w.clip = w.project.video_tracks()[0].clips[0]
    w.tl.selected = {w.clip.id}
    w._selection_changed()
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def px(win, frame):
    return win.timeline.producer.picture(frame, 320, 180).pixel(160, 90)


def clip(win):
    return win.project.find(win.clip.id)[1]


def sound(win):
    return win.project.find(win.project.linked([win.clip.id])[-1])[1]


def red_start(win):
    return win.project.video_tracks()[0].clips[1].start


def dialog_answer(pct=50.0, reverse=False, freeze=False, ripple=True, pitch=True):
    asked = []

    def answer(info):
        asked.append(info)
        return {"pct": pct, "reverse": reverse, "freeze": freeze, "ripple": ripple, "pitch": pitch}
    return answer, asked


def test_change_clip_speed_dialog_and_undo(win):
    answer, asked = dialog_answer(50.0)
    win.answers["change_speed"] = answer
    QTest.keyClick(win.tl, Qt.Key.Key_R)
    assert asked and asked[0]["pct"] == 100 and asked[0]["source_frames"] == 100
    c = clip(win)
    assert c.frames == 199 and sound(win).frames == 199                 # linked sound alike
    assert red_start(win) == 199                                        # Ripple Sequence moved the next clip
    assert close_to(px(win, 30), band(15)) and close_to(px(win, 150), band(75))   # source 15 / 75: half speed
    win.undo()
    assert clip(win).frames == 100 and red_start(win) == 100 and not speed.retimed(clip(win))
    assert close_to(px(win, 30), band(30))


def test_change_clip_speed_without_ripple_reverse_and_freeze(win):
    win.answers["change_speed"] = dialog_answer(50.0, ripple=False)[0]
    win.change_speed()
    assert clip(win).frames == 100 and red_start(win) == 100            # only up to the next clip
    assert settings.get_bool("speed_ripple", True) is False and win.ripple_speed is False
    win.answers["change_speed"] = dialog_answer(100.0, reverse=True, ripple=True)[0]
    win.change_speed()
    assert clip(win).frames in (50, 51)                                 # the footage it showed: source 0..49.5
    assert close_to(px(win, 5), band(45)) and close_to(px(win, 45), band(4))      # backwards
    win.seek(35)
    win.answers["change_speed"] = dialog_answer(freeze=True)[0]
    win.change_speed()
    held = px(win, 35)
    assert all(close_to(px(win, n), held[:3], 6) for n in (0, 25, 49))  # one frame for the clip's length
    win.answers["change_speed"] = dialog_answer(5000.0)[0]
    win.change_speed()                                                  # out of range: refused, nothing changed
    assert win.said and "speed between" in win.said[-1][1]


def test_retime_controls_and_segment_menu(win, qapp):
    win.answers["say"] = lambda kind, text: win.said.append((kind, text))
    QTest.keyClick(win.tl, Qt.Key.Key_R, Qt.KeyboardModifier.ControlModifier)
    assert win.tl.retime_ids == set(win.project.linked([win.clip.id]))
    assert "CTRL+R RETIME CONTROLS" in win.status_right.text()
    win.seek(50)
    qapp.processEvents()
    asked = []
    win.answers["speed_menu"] = lambda info: asked.append(info) or "add_point"
    win.speed_menu(win.clip.id, 70, None)
    assert speed.points(clip(win)) == [50] and speed.points(sound(win)) == [50]
    win.answers["speed_menu"] = lambda info: asked.append(info) or ("speed", 200.0)
    win.speed_menu(win.clip.id, 70, None)                               # the second segment at 200 %
    assert speed.clip_segments(clip(win)) == [(0, 50, 100), (50, 25, 200)]
    assert clip(win).frames == 75 and red_start(win) == 75
    assert close_to(px(win, 40), band(40)) and close_to(px(win, 60), band(70))
    assert asked[-1]["point"] == 50 and asked[-1]["pct"] == 100
    assert "RETIMED · 2 SEGMENTS" in win.status_left.text()
    win.answers["speed_menu"] = "freeze"
    win.speed_menu(win.clip.id, 10, None)                               # the first segment holds frame 0
    assert close_to(px(win, 45), band(0))
    win.answers["speed_menu"] = ("speed", None)                         # OTHER…
    win.answers["speed_value"] = 50.0
    win.speed_menu(win.clip.id, 60, None)
    assert speed.speed_at(clip(win), 60) == 50 and clip(win).frames == 149   # 50 + source 50..99 at 50 %
    win.answers["speed_menu"] = "remove_point"
    win.speed_menu(win.clip.id, 60, None)                               # the 50 % part carries on frozen
    assert speed.points(clip(win)) == []
    win.answers["speed_menu"] = "pitch"
    win.speed_menu(win.clip.id, 10, None)
    assert clip(win).get("pitch") is False and sound(win).get("pitch") is False
    QTest.keyClick(win.tl, Qt.Key.Key_R, Qt.KeyboardModifier.ControlModifier)
    assert not win.tl.retime_ids


def test_speed_bar_click_and_point_drag(win, qapp):
    win.edit(lambda p: p.retime(win.clip.id, "add_point", 50), "Add speed point")
    win.toggle_retime()
    qapp.processEvents()
    tl = win.tl
    lane = next(i for i, t in enumerate(tl.lanes()) if t.kind == "video")
    r = tl.clip_rect(lane, clip(win))
    bar = tl.speed_bar(r)
    asked = []
    win.answers["speed_menu"] = lambda info: asked.append(info)
    QTest.mouseClick(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     QPoint(int(tl.x_of(20)), int(bar.center().y())))
    assert asked and asked[0]["pct"] == 100 and asked[0]["point"] is None
    x = int(tl.x_of(50))
    QTest.mouseClick(tl, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier, QPoint(x, int(bar.center().y())))
    assert asked[-1]["point"] == 50                                     # a point's own menu offers to remove it
    y = int(bar.center().y())
    QTest.mousePress(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(x, y))
    QTest.mouseMove(tl, QPoint(int(tl.x_of(30)), y))
    QTest.mouseRelease(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(int(tl.x_of(30)), y))
    assert speed.points(clip(win)) == [30] and clip(win).frames == 100
    win.undo()
    assert speed.points(clip(win)) == [50]


def test_inspector_speed_section(win, qapp):
    panel = win.inspector.speed
    assert not panel.isHidden()
    assert panel.values["fps"].text() == "25" and panel.tag.text() == ""
    win.seek(20)
    qapp.processEvents()
    panel.knob.set_value(200.0)
    panel.speed.emit(200.0)                                             # what letting go of the knob sends
    assert clip(win).frames == 50 and speed.speed_at(clip(win), 0) == 200
    assert panel.values["fps"].text() == "50" and panel.tag.text() == "RETIMED"
    assert win.viewer_info.text().endswith("200 % · 50 FPS")
    panel.reverse.emit(True)
    assert speed.speed_at(clip(win), 0) == -200 and close_to(px(win, 0), band(98))
    panel.pitch.emit(False)
    assert clip(win).get("pitch") is False
    win.seek(120)                                                       # off the clip: the whole clip, still reversed
    qapp.processEvents()
    panel.speed.emit(100.0)
    assert clip(win).frames == 99 and speed.speed_at(clip(win), 0) == -100  # 200 % had reached source 98
    panel.ripple.emit(False)
    assert win.ripple_speed is False
    win.tl.selected = {win.project.video_tracks()[0].clips[1].id}       # another clip: its own (100 %)
    win._selection_changed()
    assert panel.values["fps"].text() == "25"


def test_titles_have_no_speed(win, qapp):
    t = win.project.add_title("text", win.project.video_tracks()[0].id, 300)
    win.tl.selected = {t.id}
    win._selection_changed()
    assert win.inspector.speed.isHidden()
    win.change_speed()
    assert win.said[-1][1] == "Select a video or sound clip first."


def test_speed_dialog_fields_follow_each_other(qapp):
    d = SpeedDialog(None, "bands.mp4", 100.0, 100, 25.0)
    d.fields["speed"].setText("50")
    d._edited("speed")
    assert d.fields["fps"].text() == "12.5" and d.fields["duration"].text() == "00:00:07:24"   # 199 frames
    d.fields["duration"].setText("00:00:01:24")                       # 49 frames: 99 / 48 -> 206.25 %
    d._edited("duration")
    assert d.values()["pct"] == pytest.approx(206.25) and d.fields["speed"].text() == "206.2"
    d.fields["fps"].setText("2500")
    d._edited("fps")
    assert not d.ok.isEnabled() and "SPEED BETWEEN" in d.note.text()
    d.switches["freeze"].set_on(True)
    d._check()
    assert d.ok.isEnabled() and not d.fields["speed"].isEnabled()
    assert parse_timecode("1:00", 25) == 25 and parse_timecode("x", 25) is None
    d.close()


def test_shift_r_freeze_frame_holds_the_playhead_frame(win, qapp):
    """Resolve's Freeze Frame (Shift+R): no dialog, the frame under the playhead for the clip's whole length, the
    clip's length and the clips after it unchanged, the linked sound silent; Undo puts it back."""
    win.tl.selected = set()
    win._selection_changed()
    win.seek(60)
    want = px(win, 60)[:3]
    assert win.acts["freezeframe"].shortcut().toString() == "Shift+R"
    win.acts["freezeframe"].trigger()
    assert clip(win).frames == 100 and red_start(win) == 100                     # nothing moves
    assert all(close_to(px(win, n), want, 6) for n in (0, 30, 99))
    assert speed.clip_segments(clip(win))[0][2] == 0 and speed.clip_segments(sound(win))[0][2] == 0
    win.undo()
    assert close_to(px(win, 5), band(5))
    win.seek(130)                                                                 # red.mp4: the topmost clip there
    win.acts["freezeframe"].trigger()
    assert speed.clip_segments(win.project.video_tracks()[0].clips[1])[0][2] == 0
    win.seek(500)                                                                 # past the end
    win.acts["freezeframe"].trigger()
    assert win.said and "playhead over a clip" in win.said[-1][1]
