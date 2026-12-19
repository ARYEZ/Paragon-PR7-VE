"""Clip Enable (D), Link Clips (Ctrl+Alt+L) and Clip Color in the real window (offscreen): the keys act on the chosen
clips, the viewer shows what's under a switched-off clip, each change is one Undo step, and the timeline paints it."""
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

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


def key(win, seq):
    for a in win.acts.values():
        if a.shortcut().toString() == seq:
            a.trigger()
            return
    raise AssertionError(f"no action on {seq}")


def blue_over_bands(win):
    win.append_media("m1")                                    # bands on V1 / A1
    v2 = win.project.add_track("video")
    win.project.place("m3", v2.id, None, 0, 0, 59)
    win._rebuild()
    return v2


def test_d_switches_the_chosen_clips_off_and_on(qapp, win):
    v2 = blue_over_bands(win)
    blue = v2.clips[0]
    win.seek(5)
    qapp.processEvents()
    assert close_to(centre(win), (0, 0, 255))
    win.tl.selected = set()
    key(win, "D")                                             # nothing chosen: said, nothing changes
    assert "Choose the clips" in win.said[-1][1]
    win.tl.selected = {blue.id}
    key(win, "D")
    assert win.project.find(blue.id)[1].props["disabled"] is True
    win.seek(5)
    qapp.processEvents()
    assert close_to(centre(win), band(5))                     # the bands under it show
    win.acts["undo"].trigger()                                # one Undo step
    assert "disabled" not in win.project.find(blue.id)[1].props
    win.acts["redo"].trigger()
    # painted dim: the switched-off clip is darker than when it's on
    i = [t.id for t in win.tl.lanes()].index(v2.id)
    r = win.tl.clip_rect(i, win.project.find(blue.id)[1])
    pt = QPoint(int(r.center().x()), int(r.bottom() - 4))
    off = win.tl.grab().toImage().pixelColor(pt * win.tl.grab().devicePixelRatio()).lightness()
    key(win, "D")
    on = win.tl.grab().toImage().pixelColor(pt * win.tl.grab().devicePixelRatio()).lightness()
    assert off < on


def test_ctrl_alt_l_links_and_unlinks(win):
    win.append_media("m1")
    v, a = win.project.track("v1").clips[0], win.project.track("a1").clips[0]
    win.tl.selected = {v.id, a.id}
    key(win, "Ctrl+Alt+L")                                    # they were linked: now each goes its own way
    assert win.project.find(v.id)[1].link is None and win.project.find(a.id)[1].link is None
    win.tl.selected = {v.id}
    win.project.move([v.id], 10)
    assert win.project.find(a.id)[1].start == 0               # the sound stayed
    win.tl.selected = {v.id, a.id}
    key(win, "Ctrl+Alt+L")                                    # linked again
    v, a = win.project.find(v.id)[1], win.project.find(a.id)[1]
    assert v.link and v.link == a.link
    win.acts["undo"].trigger()
    assert win.project.find(v.id)[1].link is None


def test_clip_color_menu(win):
    win.append_media("m1")
    v = win.project.track("v1").clips[0]
    win.tl.selected = {v.id}
    i = [t.id for t in win.tl.lanes()].index("v1")
    r = win.tl.clip_rect(i, v)
    pt = QPoint(int(r.center().x()), int(r.top() + 6))                  # the name bar takes the colour
    before = win.tl.grab().toImage().pixelColor(pt * win.tl.grab().devicePixelRatio())
    win.acts["clipcolor_orange"].trigger()
    assert win.project.find(v.id)[1].props["clip_color"] == "orange"
    after = win.tl.grab().toImage().pixelColor(pt * win.tl.grab().devicePixelRatio())
    assert after.red() > after.blue() + 60 and after != before           # an orange name bar
    win.acts["clipcolor_clear"].trigger()
    assert "clip_color" not in win.project.find(v.id)[1].props


def test_swap_keys_and_delete_gaps(win):
    win.append_media("m1")                                    # bands 0..99
    win.append_media("m2")                                    # red 100..159
    bands = win.project.track("v1").clips[0]
    win.tl.selected = set(win.project.linked([bands.id]))
    key(win, "Ctrl+Shift+.")
    assert [(c.media, c.start) for c in win.project.track("v1").clips] == [("m2", 0), ("m1", 60)]
    assert [(c.media, c.start) for c in win.project.track("a1").clips] == [("m2", 0), ("m1", 60)]
    key(win, "Ctrl+Shift+,")
    assert [(c.media, c.start) for c in win.project.track("v1").clips] == [("m1", 0), ("m2", 100)]
    win.project.move(win.project.linked([win.project.track("v1").clips[1].id]), 20)   # a 20-frame gap
    win._rebuild()
    win.acts["deletegaps"].trigger()
    assert [c.start for c in win.project.track("v1").clips] == [0, 100]
    win.acts["undo"].trigger()
    assert [c.start for c in win.project.track("v1").clips] == [0, 120]


def test_trim_to_playhead_and_select_forward_keys(qapp, win):
    win.append_media("m1")                                    # bands 0..99
    win.append_media("m2")                                    # red 100..159
    win.tl.selected = set()
    win.seek(20)
    key(win, "Ctrl+Shift+[")                                  # ripple trim start
    assert [(c.media, c.start, c.src_in) for c in win.project.track("v1").clips] == [("m1", 0, 20), ("m2", 80, 0)]
    win.seek(90)
    key(win, "Shift+]")                                       # trim red's end, a gap after
    assert [(c.start, c.end) for c in win.project.track("v1").clips] == [(0, 80), (80, 90)]
    win.seek(85)
    key(win, "Y")                                             # forward from the playhead: red and its sound
    red = win.project.track("v1").clips[1]
    assert win.tl.selected == set(win.project.linked([red.id]))
    key(win, "Ctrl+Y")                                        # backward: everything (red is under the playhead)
    assert len(win.tl.selected) == 4
    win.tl.selected = {red.id}
    key(win, "Alt+Y")                                         # forward on red's track only
    assert win.tl.selected == {red.id}
    win.acts["undo"].trigger()
    win.acts["undo"].trigger()
    assert [(c.start, c.end) for c in win.project.track("v1").clips] == [(0, 100), (100, 160)]
    assert win.acts["redo"].shortcut().toString() == "Ctrl+Shift+Z"


def test_select_clips_with_clip_color(qapp, win):
    """Timeline > Select Clips with Clip Color chooses exactly the clips wearing that colour, not on locked tracks."""
    v2 = blue_over_bands(win)
    blue = v2.clips[0]
    bands_v = win.project.video_tracks()[0].clips[0]
    win.tl.selected = {blue.id}
    win.acts["clipcolor_orange"].trigger()
    win.tl.selected = set()
    win.acts["selectcolor_orange"].trigger()
    assert win.tl.selected == {blue.id}
    win.acts["selectcolor_none"].trigger()                   # the bands (picture + sound) have no colour
    assert blue.id not in win.tl.selected and bands_v.id in win.tl.selected
    win.acts["selectcolor_pink"].trigger()                   # none: said, the choice stays
    assert "No clip" in win.said[-1][1]
    v2.locked = True
    win.acts["selectcolor_orange"].trigger()                 # a locked track's clip can't be chosen
    assert "No clip" in win.said[-1][1]


def test_flags_in_the_window(qapp, win):
    """G flags the chosen clips (picture and sound) in the last flag colour, again takes it off; the Mark menu picks a
    colour, selects flagged clips and clears them; each is one Undo step."""
    from pr7ve import flags, settings
    v2 = blue_over_bands(win)
    blue = v2.clips[0]
    bands_v = win.project.video_tracks()[0].clips[0]
    win.tl.selected = {bands_v.id}
    win.acts["flag_orange"].trigger()                        # picks orange and remembers it
    assert settings.get("flag_color") == "orange"
    group = [c for t in win.project.tracks for c in t.clips if c.link == bands_v.link]
    assert len(group) == 2 and all(flags.of(c) == ["orange"] for c in group)
    win.tl.selected = {blue.id}
    key(win, "G")                                            # G: the remembered colour
    assert flags.of(win.project.find(blue.id)[1]) == ["orange"]
    win.tl.selected = set()
    win.acts["selectflag_orange"].trigger()
    assert win.tl.selected == {c.id for c in group} | {blue.id}
    win.acts["clearflags"].trigger()
    assert flags.flagged(win.project) == []
    win.acts["undo"].trigger()                               # one Undo step brings them back
    assert len(flags.flagged(win.project)) == 3
    win.tl.selected = {blue.id}
    key(win, "G")                                            # all had it: off again
    assert flags.of(win.project.find(blue.id)[1]) == []
    win.tl.selected = set()
    win.seek(5)
    key(win, "G")                                            # nothing chosen: the clip under the playhead
    assert flags.of(win.project.find(blue.id)[1]) == ["orange"]
    win.tl.repaint()                                         # painting the flags doesn't fail


def test_alt_drag_leaves_the_clip_and_drops_a_copy(qapp, win):
    """Resolve's Alt+drag on the timeline: picture and sound stay, a linked copy lands where the drag ends; a plain
    drag still moves. One Undo step each."""
    v, a = win.project.video_tracks()[0], win.project.audio_tracks()[0]
    win.project.place("m2", v.id, a.id, 0, 0, 29)
    win._rebuild()
    tl = win.tl
    tl.snapping = False
    tl.tool = "select"
    y = int(tl.lane_rect(0).center().y())
    QTest.mousePress(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(int(tl.x_of(10)), y))
    QTest.mouseMove(tl, QPoint(int(tl.x_of(50)), y))
    QTest.mouseRelease(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.AltModifier, QPoint(int(tl.x_of(50)), y))
    assert [(c.start, c.end) for c in v.clips] == [(0, 30), (40, 70)]
    assert [(c.start, c.end) for c in a.clips] == [(0, 30), (40, 70)]
    assert v.clips[1].link == a.clips[1].link != v.clips[0].link
    win.acts["undo"].trigger()
    v, a = win.project.video_tracks()[0], win.project.audio_tracks()[0]
    assert [(c.start, c.end) for c in v.clips] == [(0, 30)]
    QTest.mousePress(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(int(tl.x_of(10)), y))
    QTest.mouseMove(tl, QPoint(int(tl.x_of(50)), y))
    QTest.mouseRelease(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(int(tl.x_of(50)), y))
    assert [(c.start, c.end) for c in win.project.video_tracks()[0].clips] == [(40, 70)]


def test_ctrl_shift_drag_shuffles_a_clip(qapp, win):
    """Resolve's shuffle insert: Ctrl+Shift+drag moves a clip (and its sound) to the nearest edit, the others close
    up and make room; the moved clips stay chosen; one Undo step."""
    v, a = win.project.video_tracks()[0], win.project.audio_tracks()[0]
    win.project.place("m2", v.id, a.id, 0, 0, 29)            # red 0-30
    win.project.place("m1", v.id, a.id, 30, 0, 29)           # bands 30-60
    win._rebuild()
    tl = win.tl
    tl.snapping = False
    tl.tool = "select"
    both = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier
    y = int(tl.lane_rect(0).center().y())
    QTest.mousePress(tl, Qt.MouseButton.LeftButton, both, QPoint(int(tl.x_of(10)), y))
    QTest.mouseMove(tl, QPoint(int(tl.x_of(38)), y))
    QTest.mouseRelease(tl, Qt.MouseButton.LeftButton, both, QPoint(int(tl.x_of(38)), y))
    v, a = win.project.video_tracks()[0], win.project.audio_tracks()[0]
    assert [(c.media, c.start, c.end) for c in v.clips] == [("m1", 0, 30), ("m2", 30, 60)]
    assert [(c.media, c.start) for c in a.clips] == [("m1", 0), ("m2", 30)]
    assert tl.selected == {v.clips[1].id, a.clips[1].id}
    win.acts["undo"].trigger()
    assert [c.media for c in win.project.video_tracks()[0].clips] == ["m2", "m1"]


def test_selection_follows_playhead(qapp, win):
    """Timeline > Selection Follows Playhead: moving the playhead chooses the clip under it (picture + sound), the
    top video track first; it's remembered; off, the choice stays put."""
    from pr7ve import settings
    v2 = blue_over_bands(win)                                # bands 0-100 on V1 / A1, blue 0-60 on V2
    blue = v2.clips[0]
    bands_v = win.project.video_tracks()[0].clips[0]
    win.acts["followsel"].trigger()
    assert win.follow_playhead and settings.get("follow_playhead") == "1"
    win.seek(5)
    qapp.processEvents()
    assert win.tl.selected == {blue.id}                      # the top video track's clip (blue has no sound)
    win.seek(80)
    qapp.processEvents()
    assert win.tl.selected == {bands_v.id, win.project.audio_tracks()[0].clips[0].id}
    win.acts["followsel"].trigger()
    win.seek(5)
    qapp.processEvents()
    assert bands_v.id in win.tl.selected                     # off: nothing changes


def test_timeline_view_options(qapp, win):
    """Timeline View Options: Filmstrip / Thumbnail / Name Only for video and audio waveforms on or off, on both
    timelines, remembered; the painted clip shows the difference."""
    from pr7ve import settings
    win.append_media("m1")
    win.tl.fit()
    qapp.processEvents()
    tl = win.tl

    def middle_band():
        img = tl.grab().toImage()
        lane = tl.lane_rect(0)
        y = int(lane.center().y()) + 8
        xs = range(int(tl.x_of(30)), int(tl.x_of(70)), 7)
        return {img.pixelColor(x, y).name() for x in xs}
    import time
    clip = win.project.track("v1").clips[0]
    deadline = time.monotonic() + 10
    while tl.thumbs(clip.media) is None and time.monotonic() < deadline:   # the picture loads on a worker thread
        qapp.processEvents()
        time.sleep(0.05)
    assert tl.thumbs(clip.media) is not None
    tl.repaint()
    strip = middle_band()
    win.acts["tlview_none"].trigger()
    assert win.tl.video_view == win.audio.tl.video_view == "none" and settings.get("timeline_video") == "none"
    assert win.acts["tlview_none"].isChecked() and not win.acts["tlview_filmstrip"].isChecked()
    plain = middle_band()
    # the picture's colours are gone from along the clip (how many of the gaps between the repeated pictures the
    # samples hit depends on the picture's width, so only "some colour left, none of the plain body's" is checked)
    assert strip - plain and len(strip & plain) <= 1
    win.acts["tlview_thumbnail"].trigger()
    assert middle_band() == plain                              # the middle is plain: pictures at the ends only
    win.acts["tlwaves"].trigger()
    assert not win.tl.show_waves and settings.get("timeline_waves") == "0"
    win.tl.repaint()
    win.acts["tlwaves"].trigger()
    win.acts["tlview_filmstrip"].trigger()
    assert win.tl.show_waves and win.tl.video_view == "filmstrip"


def test_alt_up_and_down_move_the_chosen_clip_a_track(qapp, win):
    """Alt+Down takes the blue clip from V2 to V1 (over the bands there), Alt+Up puts it back; one Undo step each."""
    v2 = blue_over_bands(win)
    blue = v2.clips[0]
    win.tl.selected = {blue.id}
    key(win, "Alt+Down")
    t, c = win.project.find(blue.id)
    assert t.name == "V1" and c.start == 0
    assert win.tl.selected == {blue.id}
    key(win, "Alt+Up")
    assert win.project.find(blue.id)[0].id == v2.id
    win.acts["undo"].trigger()
    assert win.project.find(blue.id)[0].name == "V1"
    key(win, "Alt+Up")
    key(win, "Alt+Up")                                        # no V3: said, nothing changes
    assert win.project.find(blue.id)[0].id == v2.id
    assert any("above" in text for _k, text in win.said)


def test_dragging_a_fade_handle_fades_the_clip(qapp, win):
    """Resolve's fade handles: drag the one under a clip's top-left corner in and the clip fades in over that many
    frames (one Undo step); the top-right one fades it out; a plain body drag still moves the clip."""
    v = win.project.video_tracks()[0]
    win.project.place("m2", v.id, None, 0, 0, 59)
    win._rebuild()
    tl = win.tl
    tl.snapping = False
    tl.tool = "select"
    i = tl.lanes().index(v)
    c = v.clips[0]
    h = tl.fade_handle(i, c, "in")
    assert h is not None and tl.fade_hit(h.center()) == (c, "in")
    start = h.center().toPoint()
    to = QPoint(start.x() + int(round(12 * tl.ppf)), start.y())
    QTest.mousePress(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
    QTest.mouseMove(tl, to)
    QTest.mouseRelease(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, to)
    c = win.project.video_tracks()[0].clips[0]
    assert abs(int(c.get("fade_in")) - 12) <= 1 and c.start == 0          # faded, not moved
    h = tl.fade_handle(i, c, "out")
    start = h.center().toPoint()
    to = QPoint(start.x() - int(round(20 * tl.ppf)), start.y())
    QTest.mousePress(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
    QTest.mouseMove(tl, to)
    QTest.mouseRelease(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, to)
    assert abs(int(win.project.video_tracks()[0].clips[0].get("fade_out")) - 20) <= 1
    win.acts["undo"].trigger()
    c = win.project.video_tracks()[0].clips[0]
    assert not c.get("fade_out") and int(c.get("fade_in")) > 0
    tl.grab()                                                              # paints with fades and handles
