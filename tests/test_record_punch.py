"""Fairlight's punch-in (0.344.0): with In and Out set, Record starts at In, the take covers In..Out only, and passing
Out stops recording by itself. Without both marks (or with the option off) it records from the playhead as before."""
import pytest
from PySide6.QtGui import QImage
from test_recording import Tone
from test_window import win  # noqa: F401  (the window fixture)

from pr7ve import recording
from pr7ve.project import EditError


def test_punch_marks():
    assert recording.punch([5, 14]) == (5, 14)
    assert recording.punch([None, 14]) is None and recording.punch([5, None]) is None
    assert recording.punch([14, 5]) is None and recording.punch(()) is None


@pytest.fixture
def armed(win, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(recording, "folder", lambda path, chosen=None: tmp_path)
    a1 = next(t for t in win.project.tracks if t.kind == "audio")
    win.arm_track(a1.id)
    win.set_record_punch(False)                     # a first 2 s take from 0 gives the timeline something to play
    bed = win.recording_input = Tone(2.0)
    assert win.start_recording()
    bed.feed()
    assert win.stop_recording() is not None and win.project.length >= 49
    return win, a1


def test_take_covers_in_to_out(armed):
    win, a1 = armed
    win.set_record_punch(True)
    win.seek(40)
    win.marks = [5, 14]
    mic = win.recording_input = Tone(1.0)
    assert win.start_recording()
    assert win._rec["frame"] == 5 and win._rec["out"] == 14
    mic.feed()
    made = win.stop_recording()
    take = next(c for c in win.project.track(a1.id).clips if c.media == made.id)
    assert (take.start, take.src_in, take.src_out) == (5, 0, 9)   # a second recorded, In..Out kept
    with pytest.raises(EditError, match="before"):
        recording.place(win.project, a1.id, 20, made.id, 10)


def test_passing_out_stops_it(armed, qapp):
    win, a1 = armed
    win.set_record_punch(True)
    win.marks = [5, 14]
    mic = win.recording_input = Tone(0.6)
    assert win.start_recording()
    mic.feed()
    win.player.stop()
    win._shown(QImage(16, 9, QImage.Format.Format_RGB32), 15)    # the playhead passes Out
    qapp.processEvents()
    assert win._rec is None and mic.stopped
    assert any(c.start == 5 and c.src_out <= 9 for c in win.project.track(a1.id).clips)


def test_option_off_records_from_the_playhead(armed):
    win, a1 = armed
    win.set_record_punch(False)
    assert not win.acts["recordpunch"].isChecked()
    win.marks = [5, 14]
    win.seek(20)
    mic = win.recording_input = Tone(0.4)
    assert win.start_recording()
    assert win._rec["frame"] == 20 and win._rec["out"] is None
    mic.feed()
    made = win.stop_recording()
    take = next(c for c in win.project.track(a1.id).clips if c.media == made.id)
    assert take.start == 20 and take.src_out == made.frames - 1
    win.set_record_punch(True)
