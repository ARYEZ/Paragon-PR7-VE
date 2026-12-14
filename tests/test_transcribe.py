"""Speech to text (0.242.0, Resolve's Create Subtitles from Audio). The sound handed to Whisper is checked for real
(16 kHz mono, the tone's frequency, In to Out); the model is a stand-in here (this container can't download one),
and CI (PR7VE_LIVE_WHISPER) runs the real tiny model."""
import os
from types import SimpleNamespace

import numpy as np
import pytest

from pr7ve import build, settings, subtitles, transcribe
from pr7ve.project import Project
from pr7ve.transcribe import Segment, Word
from tests.test_color import win  # noqa: F401  (the window fixture)


def words(*items):
    """("hello", 0.0, 0.4), ... -> Words."""
    return [Word(a, b, t) for t, a, b in items]


def test_captions_follow_length_pauses_and_sentences():
    seg = Segment(0, 6, "", words(("Hello", 0.0, 0.4), ("there.", 0.45, 0.9), ("This", 1.0, 1.2),
                                  ("line", 1.25, 1.5), ("goes", 1.55, 1.8), ("on", 1.85, 2.0),
                                  ("after", 3.5, 3.8), ("pause", 3.85, 4.2)))
    cues = transcribe.captions([seg], chars=42, lines=1)
    assert [c[2] for c in cues] == ["Hello there.", "This line goes on", "after pause"]
    assert cues[0][0] == 0.0 and cues[1][0] == 1.0 and cues[2][0] == 3.5
    short = transcribe.captions([seg], chars=10, lines=1)
    assert all(len(line) <= 10 for c in short for line in c[2].split("\n"))
    two = transcribe.captions([seg], chars=10, lines=2)
    assert any("\n" in c[2] for c in two) and len(two) < len(short)
    for a, b in zip(two, two[1:]):
        assert a[1] <= b[0]                                     # never overlapping


def test_short_captions_last_a_moment_gaps_and_offset():
    segs = [Segment(0, 0.2, "", words(("Hi.", 0.0, 0.2))), Segment(0.5, 1.0, "", words(("Yes", 0.5, 1.0)))]
    cues = transcribe.captions(segs, gap=0.1, offset=10.0)
    assert cues[0] == (10.0, 10.4, "Hi.")                      # stretched, but stops GAP before the next
    assert cues[1][0] == 10.5
    no_words = transcribe.captions([Segment(2.0, 4.0, "one two three four")])
    assert no_words == [(2.0, 4.0, "one two three four")]


class StandIn:
    """faster-whisper's model shape: transcribe(samples, **options) -> (segments generator, info)."""
    def __init__(self, segs):
        self.segs, self.calls = segs, []

    def transcribe(self, samples, **options):
        self.calls.append((len(samples), options))
        return (s for s in self.segs), SimpleNamespace(language="en")


def test_transcribe_passes_the_options_and_reads_words():
    raw = [SimpleNamespace(start=0.0, end=1.0, text=" Hello world ",
                           words=[SimpleNamespace(start=0.0, end=0.5, word=" Hello"),
                                  SimpleNamespace(start=0.5, end=1.0, word=" world")])]
    m = StandIn(raw)
    got = transcribe.transcribe(np.zeros(16000, np.float32), language="auto", backend=m)
    assert got[0].text == "Hello world" and [w.text for w in got[0].words] == [" Hello", " world"]
    n, opts = m.calls[0]
    assert n == 16000 and opts["language"] is None and opts["word_timestamps"] and opts["vad_filter"]
    transcribe.transcribe(np.zeros(10, np.float32), language="fr", backend=m)
    assert m.calls[1][1]["language"] == "fr"


def tone_project(eng, media):
    p = Project(eng.width, eng.height)
    m = p.add_media(str(media["bands"]), build.probe(eng, str(media["bands"])))       # a 440 Hz tone
    p.place(m.id, "v1", "a1", 0, 0, 50)
    return p


def test_the_sound_is_16k_mono_and_the_tone(eng, media):
    p = tone_project(eng, media)
    tl = build.Timeline(eng, p, subtitles=False)
    x = transcribe.read_sound(tl.producer, 10, 34)
    tl.close()
    assert x.dtype == np.float32 and abs(len(x) - 25 * 16000 / 25) <= 2
    spec = np.abs(np.fft.rfft(x))
    peak = np.argmax(spec) * transcribe.RATE / len(x)
    assert abs(peak - 440) < 5, peak
    assert 0.05 < np.sqrt(np.mean(x ** 2)) < 1.0
    p.audio_tracks()[0].hidden = True                                    # muted: silence
    tl = build.Timeline(eng, p, subtitles=False)
    quiet = transcribe.read_sound(tl.producer, 10, 20)
    tl.close()
    assert np.max(np.abs(quiet)) < 0.01


def test_create_subtitles_in_the_window(win):
    win.sync = True
    fps = win.project.fps[0] / win.project.fps[1]
    seen = []

    class Model(StandIn):
        def transcribe(self, samples, **options):
            seen.append(len(samples) / transcribe.RATE)
            return super().transcribe(samples, **options)
    win.transcriber = Model([SimpleNamespace(start=1.0, end=2.0, text="First line.", words=None),
                             SimpleNamespace(start=3.0, end=4.0, text="Second one.", words=None)])
    win.answers["create_subtitles"] = {"language": "en", "model": "tiny", "chars": 42, "lines": 1, "gap": 0}
    before = len(subtitles.tracks(win.project))
    win.acts["subtitlesfromaudio"].trigger()
    tracks = subtitles.tracks(win.project)
    assert len(tracks) == before + 1
    caps = sorted(tracks[-1].clips, key=lambda c: c.start)
    assert [subtitles.text(c) for c in caps] == ["First line.", "Second one."]
    assert caps[0].start == round(1.0 * fps) and caps[1].start == round(3.0 * fps)
    assert abs(seen[0] - win.project.length / fps) < 0.1           # the whole timeline
    assert settings.get("whisper_model") == "tiny" and settings.get("transcribe_language") == "en"
    win.undo()
    assert len(subtitles.tracks(win.project)) == before
    win.marks = [50, 99]                                             # In to Out only
    win.acts["subtitlesfromaudio"].trigger()
    caps = sorted(subtitles.tracks(win.project)[-1].clips, key=lambda c: c.start)
    assert caps[0].start == 50 + round(1.0 * fps)
    assert abs(seen[1] - 50 / fps) < 0.1
    win.transcriber = StandIn([])
    win.acts["subtitlesfromaudio"].trigger()
    assert win.said_list[-1] == "No speech was found."


def test_the_dialog_gives_its_values(qapp):
    from pr7ve.transcribe_dialog import SubtitlesDialog
    d = SubtitlesDialog(None, {"language": "de", "model": "base", "chars": 30, "lines": 2, "gap": 3,
                               "downloaded": {"base": True}})
    assert d.values() == {"language": "de", "model": "base", "chars": 30, "lines": 2, "gap": 3}
    assert "downloads" in d.model.itemText(d.model.findData("small")) and "downloads" not in d.model.currentText()


@pytest.mark.skipif(not os.environ.get("PR7VE_LIVE_WHISPER"), reason="the real model downloads only in CI")
def test_the_real_tiny_model_runs(tmp_path, monkeypatch):
    monkeypatch.setenv("PR7VE_WHISPER", str(tmp_path / "models"))
    t = np.arange(3 * transcribe.RATE) / transcribe.RATE
    tone = (0.2 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    got = transcribe.transcribe(tone, "tiny", "en")
    assert isinstance(got, list)                                     # a tone has no words; it must just run
    assert transcribe.downloaded("tiny")
    assert transcribe.device_of(transcribe.load("tiny")) in ("cuda", "cpu")
