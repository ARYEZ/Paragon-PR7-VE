"""Playback > Record Countdown (Fairlight's pre-roll count): Record waits 3, 5 or 10 seconds, counting down in the
status line; Record again during the count cancels it; the take then lands as an ordinary recording."""
import pytest

from pr7ve import recording, settings
from test_recording import Tone
from test_window import win  # noqa: F401  (the window fixture)


@pytest.fixture
def armed(win, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(recording, "folder", lambda path, chosen=None: tmp_path)
    a1 = next(t for t in win.project.tracks if t.kind == "audio")
    win.arm_track(a1.id)
    win.recording_input = Tone()
    return a1


def test_the_count_then_the_take(win, armed):  # noqa: F811
    win.acts["countdown3"].trigger()
    assert win.record_countdown == 3 and settings.get("record_countdown") == "3"
    assert win.acts["countdown3"].isChecked() and not win.acts["countdown0"].isChecked()
    win.acts["record"].trigger()
    assert win._counting == 3 and win._rec is None and "RECORDING IN 3" in win.status_left.text()
    assert win.acts["record"].isChecked()
    win._countdown_tick()
    assert "RECORDING IN 2" in win.status_left.text() and win._rec is None
    win._countdown_tick()
    win._countdown_tick()                                   # 0: the take starts
    assert win._counting is None and win._rec is not None and not win._count_timer.isActive()
    win.recording_input.feed()
    made = win.stop_recording()
    assert made is not None and any(c.media == made.id for c in win.project.track(armed.id).clips)


def test_record_again_cancels_the_count(win, armed):  # noqa: F811
    win.set_record_countdown(5)
    win.toggle_record()
    win._countdown_tick()
    win.toggle_record()                                     # pressed again: nothing is recorded
    assert win._counting is None and win._rec is None and not win._count_timer.isActive()
    assert not win.acts["record"].isChecked() and "CANCELLED" in win.status_left.text()
    win._countdown_tick()                                   # a late tick does nothing
    assert win._rec is None


def test_off_records_at_once_and_a_missing_track_says_why_before_counting(win, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(recording, "folder", lambda path, chosen=None: tmp_path)
    win.set_record_countdown(3)
    said = []
    win.answers["say"] = lambda kind, text: said.append(text)
    win.toggle_record()                                     # nothing armed: refused now, no count
    assert win._counting is None and said
    a1 = next(t for t in win.project.tracks if t.kind == "audio")
    win.arm_track(a1.id)
    win.recording_input = Tone()
    win.set_record_countdown(0)
    win.toggle_record()
    assert win._rec is not None and win._counting is None
    win.recording_input.feed()
    win.toggle_record()
    assert win._rec is None
