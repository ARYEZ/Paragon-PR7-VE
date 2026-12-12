"""WebVTT captions (Resolve imports and exports .vtt as well as .srt): a real-world file with its header, a NOTE, cue
ids, cue settings, short mm:ss.ttt times and voice tags is read right; writing and reading back gives the same cues;
the window imports a .vtt onto a new track and exports by the file's ending; DELIVER writes a .vtt beside a render."""
import pytest

from pr7ve import deliver, subtitles
from pr7ve.main_window import MainWindow

VTT = """﻿WEBVTT - a film

NOTE written by hand,
over two lines

intro
00:01.000 --> 00:03.500 align:start position:10%
<v Ana>Hello there</v>

STYLE
::cue { color: white }

00:01:02.250 --> 00:01:04.000
Two lines
<i>of words</i>
"""


def test_parse_a_real_world_file():
    assert subtitles.parse_vtt(VTT) == [(1.0, 3.5, "Hello there"), (62.25, 64.0, "Two lines\nof words")]
    assert subtitles.is_vtt(VTT) and subtitles.is_vtt("", "a.VTT") and not subtitles.is_vtt("1\n00:00:01,000 -->")


def test_write_and_read_back():
    cues = [(0.2, 1.0, "Hello"), (3661.5, 3662.0, "Late\nline")]
    text = subtitles.to_vtt(cues)
    assert text.startswith("WEBVTT\n\n00:00:00.200 --> 00:00:01.000\nHello\n\n")
    assert subtitles.parse_vtt(text) == cues


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w.show()
    yield w
    w.player.stop()
    w.close()


def test_window_imports_and_exports_vtt(qapp, win, tmp_path):
    src = tmp_path / "in.vtt"
    src.write_text(VTT, encoding="utf-8")
    tid = win.import_subtitle(str(src))
    t = win.project.track(tid)
    rate = win.project.rate
    assert [subtitles.text(c) for c in t.clips] == ["Hello there", "Two lines\nof words"]
    assert t.clips[0].start == round(1.0 * rate) and t.clips[1].start == round(62.25 * rate)
    out = tmp_path / "out.vtt"
    win.answers["subtitle_save_path"] = str(out)
    win.export_subtitle()
    back = subtitles.parse_vtt(out.read_text(encoding="utf-8"))
    assert [x[2] for x in back] == ["Hello there", "Two lines\nof words"] and abs(back[0][0] - 1.0) < 0.05
    srt = tmp_path / "out.srt"
    win.answers["subtitle_save_path"] = str(srt)
    win.export_subtitle()
    assert srt.read_bytes().startswith(b"1\r\n00:00:01,000 --> ")


def test_deliver_writes_a_vtt_beside_the_render(qapp, win, media, tmp_path):
    win.import_media([str(media["red"])])
    win.append_media("m1")
    t = subtitles.add_track(win.project)
    subtitles.add(win.project, t.id, 10, 20, "Hello")
    s = deliver.Settings(name="film", folder=str(tmp_path), hardware=False, subtitles="vtt")
    job = deliver.make_job(win.project, s)
    deliver.render(job)
    assert job.state == "done", job.note
    rate = win.project.rate
    assert (tmp_path / "film.vtt").read_text(encoding="utf-8") == (
        f"WEBVTT\n\n{subtitles.vtt_time(10 / rate)} --> {subtitles.vtt_time(30 / rate)}\nHello\n\n")
    assert not (tmp_path / "film.srt").exists()
