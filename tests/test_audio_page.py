"""The AUDIO page in a real window (offscreen), driven with the mouse where a person would: the mixer's faders, pan and
M / S, the EQ's pucks, the bypass key, a clip's volume line, points and fades in the timeline, the loudness panel's
RESET and NORMALIZE, the meters while playing. Every change is checked on the sound MLT plays once the timeline is
rebuilt (what renders use), not only on the project's numbers."""
import numpy as np
import pytest
from conftest import wait
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest

from pr7ve import audio
from pr7ve.main_window import MainWindow

RATE = 48000


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.said_list = []
    w.answers["say"] = lambda kind, text: w.said_list.append(text)
    w.resize(1640, 1000)
    w.show()
    w.import_media([str(media["bands"])])
    w.append_media("m1")                     # 0..99, a 440 Hz tone on A1
    w.show_page("AUDIO")
    w.audio.sync = True
    QTest.qWait(50)
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def settle(win):
    """The rebuild REBUILD_MS after the last change (run now)."""
    if win._grade_timer.isActive():
        win._grade_timer.stop()
        win._rebuild()


def level(win, first=40, last=50, channel=0):
    """The peak (dBFS) MLT plays over frames first..last, the first two left out (filters start from rest after a
    seek)."""
    out = []
    for k in range(first - 2, last + 1):
        s = win.timeline.producer.sound(k)
        out.append(np.frombuffer(s.s16, np.int16).reshape(-1, s.channels)[:, channel])
    x = np.concatenate(out)[2 * RATE // 25:] / 32768
    return audio.db(np.abs(x).max())


def drag(widget, a: QPointF, b: QPointF, steps=6, mod=Qt.KeyboardModifier.NoModifier):
    QTest.mousePress(widget, Qt.MouseButton.LeftButton, mod, a.toPoint())
    for k in range(1, steps + 1):
        QTest.mouseMove(widget, (a + (b - a) * (k / steps)).toPoint())
    QTest.mouseRelease(widget, Qt.MouseButton.LeftButton, mod, b.toPoint())


def a1(win):
    return win.project.audio_tracks()[0]


def clip(win):
    return a1(win).clips[0]


def clip_rect(win):
    tl = win.audio.tl
    return tl.clip_rect(0, clip(win))


def cap(strip):
    """Where a strip's fader cap is."""
    s = strip.parts()["slot"]
    from pr7ve.audio_page import db_y
    return QPointF(s.center().x(), db_y(float(strip.get("fader")), s.top(), s.bottom()))


# ---------------------------------------------------------------------------------------------- the page
def test_shift_7_shows_the_page_with_the_viewer_and_its_status(win):
    win.show_page("EDIT")
    QTest.keyClick(win, Qt.Key.Key_7, Qt.KeyboardModifier.ShiftModifier)
    assert win.page == "AUDIO" and win.audio.isVisible() and not win.color.isVisible()
    assert win.viewer_panel.parent() is win.audio.viewer_slot.parentWidget()
    n = len(win.project.audio_tracks())
    assert win.status_left.text().startswith(f"{n} AUDIO TRACK{'S' if n != 1 else ''} · MAIN")
    assert win.status_right.text() == "M MUTE · S SOLO · ALT+DRAG A FADE"
    assert list(win.audio.strips) == [t.id for t in win.project.audio_tracks()] + ["main"]
    assert win.audio.eq_title.text() == f"EQ · {a1(win).name}"


# ---------------------------------------------------------------------------------------------- the mixer
def test_a_fader_drag_turns_the_track_down_as_one_undo_step(win):
    before = level(win)
    strip = win.audio.strips[a1(win).id]
    a = cap(strip)
    drag(strip, a, a + QPointF(0, 40))
    fader = float(a1(win).get("fader"))
    assert fader < -3
    settle(win)
    assert level(win) == pytest.approx(before + fader, abs=0.3)
    win.undo()
    assert float(a1(win).get("fader")) == 0.0          # the whole drag was one step
    assert level(win) == pytest.approx(before, abs=0.1)


def test_double_click_puts_the_fader_back_to_0_db(win):
    win.project.set_track_props(a1(win).id, fader=-9.0)
    win._rebuild()
    strip = win.audio.strips[a1(win).id]
    QTest.mouseDClick(strip, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, cap(strip).toPoint())
    assert float(a1(win).get("fader")) == 0.0


def test_pan_drag_moves_the_sound_to_one_side(win):
    strip = win.audio.strips[a1(win).id]
    pan = strip.parts()["pan"]
    drag(strip, pan, pan + QPointF(0, 100))             # dragged down: to the left
    p = float(a1(win).get("pan"))
    assert p == pytest.approx(-1.0)
    settle(win)
    assert level(win, channel=1) < level(win, channel=0) - 20


def test_m_and_s_keys_and_buttons(win):
    before = level(win)
    QTest.keyClick(win, Qt.Key.Key_M)                    # M on the AUDIO page mutes the chosen track (not a marker)
    assert a1(win).hidden and not win.marks_label.text()
    assert level(win) < -80
    QTest.keyClick(win, Qt.Key.Key_M)
    assert not a1(win).hidden and level(win) == pytest.approx(before, abs=0.1)
    # S solos A1: the other tracks go quiet; the head's S button does the same
    QTest.keyClick(win, Qt.Key.Key_S)
    assert a1(win).get("solo")
    tl = win.audio.tl
    b = tl.head_buttons(tl.lane_rect(0))
    QTest.mouseClick(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, b["s"].center().toPoint())
    assert not a1(win).get("solo")
    QTest.mouseClick(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, b["m"].center().toPoint())
    assert a1(win).hidden
    win.undo()
    assert not a1(win).hidden


def test_main_fader_and_limiter(win):
    before = level(win)
    main = win.audio.strips["main"]
    a = cap(main)
    drag(main, a, a + QPointF(0, 30))
    fader = float(win.project.main_get("fader"))
    assert fader < -2
    settle(win)
    assert level(win) == pytest.approx(before + fader, abs=0.3)
    # MAIN's panel is DYNAMICS with the limiter key
    QTest.mouseClick(main, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     main.parts()["dyn"].center().toPoint())
    assert win.audio.chosen == "main" and win.audio.tab == "DYNAMICS"
    assert win.audio.bypass.text() == "LIMITER OFF"
    win.project.set_main(fader=12.0, ceiling=-6.0)
    win._rebuild()
    assert level(win) > -6 + 0.5                         # turned up past the ceiling
    win.audio.bypass.click()
    assert win.project.main_get("limiter") and win.audio.bypass.text() == "LIMITER ON"
    assert level(win) <= -6 + 0.2


# ---------------------------------------------------------------------------------------------- EQ / dynamics
def test_an_eq_puck_drag_changes_the_sound_as_the_curve_shows(win):
    win.project.set_props([clip(win).id], volume=-15.0)  # the tone peaks at -0.3 dBFS: room for +9 dB first
    win._rebuild()
    before = level(win)
    g = win.audio.eq_graph
    puck = dict(g.pucks())["2"]
    drag(g, puck, QPointF(g.x_of(440), g.y_of(9.0)))
    t = a1(win)
    assert float(t.get("eq2_freq")) == pytest.approx(440, rel=0.03)
    assert float(t.get("eq2_gain")) == pytest.approx(9.0, abs=0.4)
    curve = audio.eq_response(t, [440])[0]
    settle(win)
    assert level(win) - before == pytest.approx(curve, abs=0.4)
    # the bypass key: the EQ off, the tone as it was
    assert win.audio.bypass.text() == "EQ ON"
    win.audio.bypass.click()
    assert not a1(win).get("eq_on")
    assert win.audio.bypass.text() == "EQ OFF"
    assert level(win) == pytest.approx(before, abs=0.1)
    # double-click a puck: flat again
    win.audio.bypass.click()
    puck = dict(g.pucks())["2"]
    QTest.mouseDClick(g, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, puck.toPoint())
    assert float(a1(win).get("eq2_gain")) == 0.0


def test_the_high_pass_puck(win):
    before = level(win)
    g = win.audio.eq_graph
    hp = dict(g.pucks())["HP"]
    drag(g, hp, QPointF(g.x_of(880), hp.y()))
    f = float(a1(win).get("eq_hp"))
    assert f == pytest.approx(880, rel=0.03)
    settle(win)
    assert level(win) - before == pytest.approx(audio.eq_response(a1(win), [440])[0], abs=0.4)
    assert level(win) < before - 6


def test_dynamics_fields_and_the_compressor(win):
    win.audio.choose(a1(win).id, "DYNAMICS")
    assert win.audio.eq_stack.currentIndex() == 1 and win.audio.bypass.text() == "COMPRESSOR OFF"
    before = level(win)
    th = win.audio.fields["comp_threshold"]
    c = QPointF(th.rect().center())
    drag(th, c, c + QPointF(-300, 0), steps=10)          # dragged left: lower
    threshold = float(a1(win).get("comp_threshold"))
    assert threshold < before - 6
    win.audio.bypass.click()
    assert a1(win).get("comp_on")
    reduction = audio.gain_reduction(a1(win), before)
    assert reduction > 3
    assert level(win, 60, 80) == pytest.approx(before - reduction, abs=1.5)   # its knee rounds the corner


# ---------------------------------------------------------------------------------------------- the clip's sound
def test_dragging_the_volume_line_sets_the_clips_level(win):
    before = level(win)
    tl, r = win.audio.tl, clip_rect(win)
    a = QPointF(r.left() + r.width() * 0.5, tl.line_y(r, 0.0))
    drag(tl, a, a + QPointF(0, 40))                       # about -5 dB: clear of the -4 dB this checks
    v = float(clip(win).get("volume"))
    assert v < -4
    assert win.audio.clip_info.text().endswith(f"{v:.1f} dB")
    settle(win)
    assert level(win) == pytest.approx(before + v, abs=0.3)
    win.undo()
    assert float(clip(win).get("volume")) == 0.0


def test_alt_click_adds_a_point_and_dragging_it_shapes_the_level(win):
    tl, r = win.audio.tl, clip_rect(win)
    x = r.left() + 80 * tl.ppf
    QTest.mouseClick(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.AltModifier,
                     QPointF(x, tl.line_y(r, 0.0)).toPoint())
    assert clip(win).get("points") == ((80, 0.0),)
    # a second point at frame 20, dragged down to -12 dB: the level rises from -12 to 0 between them
    QTest.mouseClick(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.AltModifier,
                     QPointF(r.left() + 20 * tl.ppf, tl.line_y(r, 0.0)).toPoint())
    p = QPointF(r.left() + 20 * tl.ppf, tl.line_y(r, 0.0))
    drag(tl, p, QPointF(p.x(), tl.line_y(r, -12.0)))
    pts = clip(win).get("points")
    assert len(pts) == 2 and pts[0][0] == 20 and pts[0][1] == pytest.approx(-12, abs=0.5)
    settle(win)
    full = level(win, 85, 95)
    assert level(win, 5, 15) == pytest.approx(full + pts[0][1], abs=0.3)
    # double-click takes it away again
    QTest.mouseDClick(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                      QPointF(r.left() + 20 * tl.ppf, tl.line_y(r, pts[0][1])).toPoint())
    assert clip(win).get("points") == ((80, 0.0),)


def test_fade_handles_and_alt_drag_from_the_edge(win):
    tl, r = win.audio.tl, clip_rect(win)
    fin, fout = tl.fade_handles(clip(win), r)
    drag(tl, fin, fin + QPointF(20 * tl.ppf, 0))
    assert int(clip(win).get("fade_in")) == pytest.approx(20, abs=1)
    drag(tl, QPointF(r.right() - 2, r.center().y()), QPointF(r.right() - 2 - 10 * tl.ppf, r.center().y()),
         mod=Qt.KeyboardModifier.AltModifier)
    assert int(clip(win).get("fade_out")) == pytest.approx(10, abs=1)
    assert clip(win).frames == 100                        # an Alt drag fades, it doesn't trim
    settle(win)
    assert level(win, 2, 2) < level(win, 40, 50) - 15     # the start is quiet
    assert "FADE IN" in win.audio.clip_info.text()


def test_the_selection_is_the_edit_pages(win):
    tl, r = win.audio.tl, clip_rect(win)
    QTest.mouseClick(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     QPointF(r.center().x(), r.bottom() - 4).toPoint())
    assert clip(win).id in win.tl.selected


# ---------------------------------------------------------------------------------------------- loudness
def test_normalize_sets_main_to_reach_the_target(win):
    win.audio.target_combo.setCurrentIndex(1)
    win.audio.target_combo.activated.emit(1)            # EBU R128
    assert win.project.main_get("target") == -23.0
    assert win.audio.normalize_key.text() == "NORMALIZE TO -23"
    win.audio.normalize_key.click()
    assert win.audio.measured is not None
    assert win.project.main_get("fader") != 0.0
    got = audio.measure(win.project.to_dict())
    assert got["program"] == pytest.approx(-23.0, abs=0.5)


def test_meters_and_loudness_while_playing_then_reset(win):
    win.seek(0)
    win.player.play(1)
    assert wait(lambda: win.audio.loudness.get("momentary") is not None, 10)
    assert wait(lambda: max(win.audio.meters.get(a1(win).id)[0][0], -99) > -40, 5)
    # integrated loudness needs a gated 400 ms block first: it arrives after the momentary reading
    assert wait(lambda: win.audio.loudness.get("program") is not None, 10)
    assert wait(lambda: win.status_left.text().endswith("LUFS"), 2)
    win.player.stop()
    win.audio.reset_loudness()
    assert win.audio.loudness == {}
    assert win.audio.status().endswith("—")
