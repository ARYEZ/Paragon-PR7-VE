"""Embedded captions (0.393.0, Resolve's Subtitle Settings "Export as embedded captions"): each subtitle track with
captions in the range becomes a caption stream in the rendered file (mov_text in MP4 / MOV, SubRip in MKV, WebVTT in
WebM), named after its track, timed from the render's start; the picture is left clean; refused for other formats."""
import json
import shutil
import subprocess

import pytest
from test_subtitles import proj  # noqa: F401  (fixture)

from pr7ve import deliver, subtitles

pytestmark = pytest.mark.skipif(not shutil.which("ffprobe") or not deliver.ffmpeg_program(), reason="needs FFmpeg")


def streams(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name:stream_tags",
                          "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
    return json.loads(out)["streams"]


def caption_text(path, index):
    return subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", f"0:s:{index}", "-f", "srt", "-"],
                          capture_output=True, text=True, check=True).stdout


@pytest.mark.parametrize("fmt, video, codec", [("mp4", "h264", "mov_text"), ("mkv", "h264", "subrip")])
def test_tracks_become_caption_streams(proj, tmp_path, fmt, video, codec):  # noqa: F811
    t = subtitles.add_track(proj)
    subtitles.add(proj, t.id, 10, 20, "Hello")
    st2 = subtitles.add_track(proj)
    subtitles.add(proj, st2.id, 30, 10, "Hola")
    subtitles.add_track(proj)                                          # empty: no stream
    s = deliver.Settings(name="film", folder=str(tmp_path), hardware=False, range="inout", subtitles="embed",
                         format=fmt, video=video)
    assert deliver.problem(s, proj, (5, 49)) is None
    job = deliver.make_job(proj, s, (5, 49))
    deliver.render(job)
    assert job.state == "done", job.note
    got = streams(tmp_path / f"film.{fmt}")
    subs = [x for x in got if x["codec_type"] == "subtitle"]
    assert [x["codec_name"] for x in subs] == [codec, codec]
    tags = [x.get("tags", {}) for x in subs]
    assert [x.get("title") or x.get("handler_name") for x in tags] == [t.name, st2.name]
    assert {"video", "audio"} <= {x["codec_type"] for x in got}
    one = caption_text(tmp_path / f"film.{fmt}", 0)
    assert "00:00:00,200 --> 00:00:01,000" in one and "Hello" in one          # timed from the range's start
    assert "Hola" in caption_text(tmp_path / f"film.{fmt}", 1)
    assert sorted(x.name for x in tmp_path.iterdir()) == [f"film.{fmt}"]       # no .srt beside it, no part file


def test_nothing_to_embed_leaves_the_file_and_other_formats_are_refused(proj, tmp_path):  # noqa: F811
    s = deliver.Settings(name="plain", folder=str(tmp_path), hardware=False, subtitles="embed")
    deliver.render(job := deliver.make_job(proj, s))
    assert job.state == "done", job.note
    assert not [x for x in streams(tmp_path / "plain.mp4") if x["codec_type"] == "subtitle"]
    s = deliver.Settings(name="x", folder=str(tmp_path), format="mxf", video="dnxhr", subtitles="embed")
    assert "MP4, MOV, MKV or WebM" in deliver.problem(s, proj)
