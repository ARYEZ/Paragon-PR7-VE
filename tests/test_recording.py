"""Fairlight-style recording (0.282.0): an armed audio track, a stand-in microphone feeding a tone while the timeline
plays, and the take placed where recording started. The take is checked as sound MLT really plays."""
import numpy as np
import pytest
from test_audio_fx import played
from test_window import win  # noqa: F401  (the window fixture)

from pr7ve import recording
from pr7ve.project import EditError


class Tone:
    """Hands over a 440 Hz tone at 48 kHz stereo in odd-sized chunks (a part frame waits for the next one)."""
    rate, channels = 48000, 2

    def __init__(self, seconds=1.0):
        n = int(self.rate * seconds)
        x = (np.sin(2 * np.pi * 440 * np.arange(n) / self.rate) * 0.5 * 32767).astype("<i2")
        self.data = np.repeat(x[:, None], 2, axis=1).tobytes()
        self.on_data = None
        self.stopped = False

    def start(self, on_data):
        self.on_data = on_data

    def feed(self):
        for i in range(0, len(self.data), 4099):
            self.on_data(self.data[i:i + 4099])

    def stop(self):
        self.stopped = True


def test_writer_and_names(tmp_path):
    w = recording.Writer(tmp_path / "A1 Take 1.wav")
    w.write(b"\x01\x00\x02")                      # less than one stereo frame waits
    assert w.frames == 0
    w.write(b"\x00" * 5)
    assert w.frames == 2
    assert w.close() == tmp_path / "A1 Take 1.wav" and not (tmp_path / "A1 Take 1.wav.part").exists()
    assert recording.take_path(tmp_path, "A1").name == "A1 Take 2.wav"
    assert recording.Writer(tmp_path / "x.wav").close() is None and not list(tmp_path.glob("x*"))
    f = np.array([0.5, -1.5], np.float32).tobytes()
    assert np.frombuffer(recording.to_int16(f, "float32"), "<i2").tolist() == [16383, -32767]
    assert recording.folder("/a/b/film.pr7ve").as_posix() == "/a/b/Recordings"


def test_a_take_lands_on_the_armed_track(win, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(recording, "folder", lambda path, chosen=None: tmp_path)
    p = win.project
    a1 = next(t for t in p.tracks if t.kind == "audio")
    with pytest.raises(EditError):
        recording.check(p, None)
    win.arm_track(a1.id)
    assert win.armed == a1.id
    mic = win.recording_input = Tone()
    assert win.start_recording()
    mic.feed()
    made = win.stop_recording()
    assert mic.stopped and made is not None and not win.player.playing
    take = next(c for c in win.project.track(a1.id).clips if c.media == made.id)
    assert take.start == 0 and (tmp_path / "A1 Take 1.wav").exists()
    assert abs(made.frames - win.project.rate) <= 1        # one second of sound
    sound = played(win.engine, win.project, 2, 8)
    spectrum = np.abs(np.fft.rfft(sound))
    peak_hz = np.argmax(spectrum) * 48000 / len(sound)
    assert abs(peak_hz - 440) < 15 and np.sqrt((sound ** 2).mean()) > 0.2
    win.seek(10)                                          # a second take from frame 10: Take 2, over the first
    mic2 = win.recording_input = Tone(0.4)
    assert win.start_recording()
    mic2.feed()
    second = win.stop_recording()
    assert second.name.startswith("A1 Take 2") or second.path.endswith("A1 Take 2.wav")
    clips = sorted(win.project.track(a1.id).clips, key=lambda c: c.start)
    assert [c.start for c in clips] == [0, 10, 20] and clips[1].media == second.id
    win.undo()                                            # one Undo step takes it off again
    assert [c.start for c in win.project.track(a1.id).clips] == [0]


def test_refusals(win):  # noqa: F811
    v1 = next(t for t in win.project.tracks if t.kind == "video")
    win.answers["say"] = lambda kind, text: None
    win.arm_track(v1.id)
    assert win.armed is None and "audio" in win.said[-1][1]
    assert not win.start_recording()                      # nothing armed
    a1 = next(t for t in win.project.tracks if t.kind == "audio")
    win.arm_track(a1.id)
    win.recording_input = Tone()
    assert win.start_recording()
    assert win.stop_recording() is None and "Nothing" in win.said[-1][1]
    assert not win.acts["record"].isChecked()
