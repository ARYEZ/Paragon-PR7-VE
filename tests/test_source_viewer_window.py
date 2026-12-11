"""The source viewer in the real window (offscreen), as Resolve's: a double-click in the media pool shows the file on
its own (its frames, its playhead, its In / Out), Q switches between it and the timeline, and F9 / F10 / F11 / F12 /
Shift+F12 edit the source's In..Out in at the timeline's playhead while the viewer stays on the source."""
import pytest

from pr7ve import powerbins
from pr7ve.main_window import MainWindow
from pr7ve.sample import band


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
    w.import_media([str(media["bands"]), str(media["red"]), str(media["blue"])])   # m1, m2, m3
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def centre(win):
    img = win.viewer.image
    c = img.pixelColor(img.width() // 2, img.height() // 2)
    return c.red(), c.green(), c.blue()


def close_to(a, b, tol=40):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def clips(win, track="v1"):
    return [(c.media, c.start, c.src_in, c.src_out) for c in win.project.track(track).clips]


def test_double_click_shows_the_file_on_its_own(win):
    win.append_media("m2")                                               # the timeline: red, 60 frames
    win.seek(20)
    win.pool.append.emit("m1")                                           # double-click bands.mp4
    assert win.viewing == "source" and win.viewer_title.text() == "SOURCE VIEWER"
    assert win.side_keys["source"].isChecked() and not win.side_keys["timeline"].isChecked()
    assert clips(win) == [("m2", 0, 0, 59)]                              # nothing was edited in
    assert win.player.position == 0
    win.seek(35)
    assert close_to(centre(win), band(35))                               # the file's own frame 35, not the timeline's
    assert "bands.mp4" in win.viewer_info.text()

    win.mark(0)                                                          # I / O mark the source
    win.seek(54)
    win.mark(1)
    assert win.source["marks"] == [35, 54] and win.marks == [None, None]
    win.seek(99)
    win.mark(1)                                                          # the last frame of the media at most
    assert win.source["marks"] == [35, 99]

    win.acts["toggleviewer"].trigger()                                   # Q: the timeline, where it was
    assert win.viewing == "timeline" and win.viewer_title.text() == "TIMELINE VIEWER"
    assert win.player.position == 20 and close_to(centre(win), (255, 0, 0))
    win.mark(0)
    assert win.marks == [20, None] and win.source["marks"] == [35, 99]   # each side keeps its own marks
    win.clear_marks()
    win.acts["toggleviewer"].trigger()                                   # Q again: the source, where it was
    assert win.viewing == "source" and win.player.position == 99 and win.source["marks"] == [35, 99]
    win.pool.append.emit("m1")                                           # the same file again: place and marks kept
    assert win.player.position == 99 and win.source["marks"] == [35, 99]
    win.pool.append.emit("m3")                                           # another file starts afresh
    assert win.source["media"] == "m3" and win.player.position == 0 and win.source["marks"] == [None, None]
    win.acts["toggleviewer"].trigger()                                   # the timeline's playhead wasn't touched
    assert win.viewing == "timeline" and win.player.position == 20


def test_edit_keys_take_the_source_in_and_out(win):
    win.append_media("m2")                                               # red 0..59
    win.seek(10)
    win.pool.append.emit("m1")
    win.seek(30)
    win.mark(0)
    win.seek(49)
    win.mark(1)                                                          # source 30..49: 20 frames
    win.acts["overwriteclip"].trigger()                                  # F10 at the timeline's playhead (10)
    assert clips(win) == [("m2", 0, 0, 9), ("m1", 10, 30, 49), ("m2", 30, 30, 59)]
    assert win.viewing == "source" and win.player.position == 49         # the viewer stays on the source
    assert win._tl_pos == 30 and win.tl.playhead == 30                   # the timeline's playhead after the edit

    win.acts["insertclip"].trigger()                                     # F9 at 30: later clips move 20 on
    assert clips(win)[-2:] == [("m1", 30, 30, 49), ("m2", 50, 30, 59)]
    win.acts["placeontop"].trigger()                                     # F12 at 50: a new track above
    assert [c.start for c in win.project.tracks[1].clips if c.media == "m1"] == [50] \
        or any(("m1", 50, 30, 49) in clips(win, t.id) for t in win.project.video_tracks() if t.id != "v1")

    win.acts["append"].trigger()                                         # Shift+F12: the source's 20 frames at the end
    end = max(c.end for t in win.project.tracks for c in t.clips if c.media == "m1")
    assert ("m1", end - 20, 30, 49) in [x for t in win.project.video_tracks() for x in clips(win, t.id)]

    win.acts["toggleviewer"].trigger()
    win.seek(0)
    win.acts["replaceclip"].trigger()                                    # F11: the clip under the playhead, from the source's In
    assert clips(win)[0] == ("m1", 0, 30, 39)                            # the old clip's 10 frames, from frame 30


def test_a_power_bin_item_is_imported_only_when_edited_in(win, media):
    s = powerbins.Store()
    s.new("Stock")
    s.add("Stock", [win.project.files()[1]], win.project.rate)           # red.mp4
    win.new_project()
    pid = powerbins.item_id(str(media["red"]))
    win.pool.show_power("Stock")
    win.pool.append.emit(pid)                                            # double-click in the power bin
    assert win.viewing == "source" and win.project.files() == []         # seen, not imported
    assert close_to(centre(win), (255, 0, 0))
    win.acts["overwriteclip"].trigger()
    assert [m.name for m in win.project.files()] == ["red.mp4"]
    assert clips(win) == [(win.project.files()[0].id, 0, 0, 59)]


def test_back_to_the_timeline_and_what_stays_out(win, media, tmp_path):
    win.acts["toggleviewer"].trigger()                                   # Q with nothing loaded
    assert win.viewing == "timeline" and any("source viewer" in t for _k, t in win.said)
    win.append_media("m2")
    win.pool.append.emit("m1")
    win.tl.seek.emit(15)                                                 # a click on the timeline
    assert win.viewing == "timeline" and win.player.position == 15
    win.acts["toggleviewer"].trigger()
    win.show_page("COLOR")                                               # other pages work on the timeline
    assert win.viewing == "timeline"
    win.show_page("EDIT")

    win.new_project()                                                    # a new project drops the source
    assert win.source is None and win.viewing == "timeline"

    lost = tmp_path / "lost.mp4"
    lost.write_bytes(media["red"].read_bytes())
    win.import_media([str(lost)])
    lost.unlink()
    win.pool.append.emit(win.project.files()[0].id)
    assert win.source is None and any("can't find lost.mp4" in t for _k, t in win.said)


def test_match_frame_mark_clip_and_marks_keys(win):
    win.pool.append.emit("m1")
    win.seek(30)
    win.mark(0)
    win.seek(49)
    win.mark(1)
    win.acts["toggleviewer"].trigger()
    win.seek(0)
    win.acts["overwriteclip"].trigger()                                  # V1 0..19 = bands 30..49
    win.pool.append.emit("m2")                                           # another file in the source viewer
    win.acts["toggleviewer"].trigger()                                   # back to the timeline
    win.seek(12)
    win.acts["matchframe"].trigger()                                     # F: bands.mp4 at frame 42
    assert win.viewing == "source" and win.source["media"] == "m1" and win.player.position == 42
    assert close_to(centre(win), band(42))
    win.acts["markclip"].trigger()                                       # X in the source: the whole file
    assert win.source["marks"] == [0, 99]
    win.acts["clearout"].trigger()                                       # Alt+O
    assert win.source["marks"] == [0, None]
    win.acts["goin"].trigger()                                           # Shift+I
    assert win.player.position == 0
    win.acts["goout"].trigger()                                          # no Out: said
    assert win.player.position == 0 and any("no Out" in t for _k, t in win.said)
    win.seek(45)
    win.acts["matchframe"].trigger()                                     # F in the source: where the timeline shows it
    assert win.viewing == "timeline" and win.player.position == 15
    win.acts["markclip"].trigger()                                       # X on the timeline: around the clip
    assert win.marks == [0, 19]
    win.acts["clearin"].trigger()                                        # Alt+I
    assert win.marks == [None, 19]
    win.acts["goout"].trigger()
    assert win.player.position == 19
    win.seek(30)
    win.acts["matchframe"].trigger()                                     # nothing there: said, nothing changes
    assert win.viewing == "timeline" and any("no clip under the playhead" in t for _k, t in win.said)


def test_destination_controls_in_the_track_heads(win):
    from PySide6.QtCore import QPoint, QRectF, Qt
    from PySide6.QtTest import QTest
    tl = win.tl
    win.project.add_track("video")
    win._rebuild()

    def click_name(track_id):
        lanes = tl.lanes()
        i = [t.id for t in lanes].index(track_id)
        lane = tl.lane_rect(i)
        r = tl.patch_rect(QRectF(4, lane.top(), tl.HEAD - 10, lane.height()))
        QTest.mouseClick(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(int(r.center().x()), int(r.center().y())))

    v2 = win.project.video_tracks()[1].id
    click_name(v2)                                                       # V2 becomes the video destination
    assert win.project.track(v2).props["patch"] == "on"
    click_name("a1")                                                     # A1 (the default) clicked: sound unplugged
    assert win.project.track("a1").props["patch"] == "off"
    win.pool.append.emit("m1")
    win.acts["overwriteclip"].trigger()
    assert [c.media for c in win.project.track(v2).clips] == ["m1"]
    assert not win.project.track("v1").clips and not win.project.track("a1").clips
    win.acts["undo"].trigger()
    win.acts["undo"].trigger()                                           # the patch is part of Undo
    assert win.project.track("a1").props.get("patch") is None
    img = tl.grab()                                                       # the destination's name sits on the gradient
    lane = tl.lane_rect([t.id for t in tl.lanes()].index(v2))
    r = tl.patch_rect(QRectF(4, lane.top(), tl.HEAD - 10, lane.height()))
    dpr = img.devicePixelRatio()
    c = img.toImage().pixelColor(int((r.left() + 3) * dpr), int(r.center().y() * dpr))
    assert c.red() > 150 and c.green() < 120


def test_fit_to_fill_and_ripple_overwrite_keys(win):
    win.append_media("m2")                                               # red 0..59 on the timeline
    win.seek(10)
    win.mark(0)
    win.seek(29)
    win.mark(1)                                                          # timeline 10..29
    win.pool.append.emit("m1")
    win.seek(0)
    win.mark(0)
    win.seek(39)
    win.mark(1)                                                          # source 0..39
    win.acts["fittofill"].trigger()                                      # Shift+F11
    assert clips(win) == [("m2", 0, 0, 9), ("m1", 10, 0, 19), ("m2", 30, 30, 59)]
    assert win.marks == [None, None]
    win.acts["toggleviewer"].trigger()
    win.seek(15)
    assert close_to(centre(win), band(10))                               # 200 %: timeline 15 shows source 10
    win.acts["toggleviewer"].trigger()
    win.seek(0)
    win.mark(0)
    win.seek(4)
    win.mark(1)                                                          # five frames of bands
    win.acts["toggleviewer"].trigger()
    win.seek(12)
    win.acts["rippleoverwrite"].trigger()                                # Shift+F10 over the 20-frame clip
    assert clips(win) == [("m2", 0, 0, 9), ("m1", 10, 0, 4), ("m2", 15, 30, 59)]
    win.acts["fittofill"].trigger()                                      # no timeline In / Out now: said
    assert any("needs In and Out" in t for _k, t in win.said)


def _drop_source(win, part, frame, track):
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QDragMoveEvent, QDropEvent
    tl = win.tl
    i = tl.lanes().index(win.project.track(track))
    pos = QPointF(tl.x_of(frame), tl.lane_rect(i).center().y())
    md = win.source_mime(part)
    move = QDragMoveEvent(pos.toPoint(), Qt.DropAction.CopyAction, md, Qt.MouseButton.LeftButton,
                          Qt.KeyboardModifier.NoModifier)
    tl.dragMoveEvent(move)
    if move.isAccepted():
        tl.dropEvent(QDropEvent(pos, Qt.DropAction.CopyAction, md, Qt.MouseButton.LeftButton,
                                Qt.KeyboardModifier.NoModifier))
    return move.isAccepted()


def test_drags_out_of_the_source_viewer(win):
    assert win.source_mime() is None                                     # the timeline shows: nothing to drag
    win.pool.append.emit("m1")
    assert win.part_keys["video"].isVisible() and win.part_keys["audio"].isVisible()
    win.seek(20)
    win.mark(0)
    win.seek(29)
    win.mark(1)                                                          # source 20..29
    assert _drop_source(win, "all", 5, "v1")                             # the picture: picture + sound
    assert clips(win) == [("m1", 5, 20, 29)] and clips(win, "a1") == [("m1", 5, 20, 29)]
    assert win.viewing == "source"                                       # still on the source after the drop
    assert _drop_source(win, "video", 30, "v1")                          # VIDEO: the picture only
    assert clips(win)[-1] == ("m1", 30, 20, 29) and len(clips(win, "a1")) == 1
    assert not _drop_source(win, "video", 50, "a1")                      # never onto an audio track
    assert _drop_source(win, "audio", 50, "a1")                          # AUDIO: the sound only
    assert clips(win, "a1")[-1] == ("m1", 50, 20, 29) and len(clips(win)) == 2
    assert not _drop_source(win, "audio", 70, "v1")
    win.pool.append.emit("m3")                                           # blue.mp4 has no sound: no AUDIO key
    assert win.part_keys["video"].isVisible() and not win.part_keys["audio"].isVisible()
    win.acts["toggleviewer"].trigger()
    assert not win.part_keys["video"].isVisible() and win.viewer.drag_data("all") is None
