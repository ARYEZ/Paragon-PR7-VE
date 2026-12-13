"""Embedded timecode (0.158.0): DELIVER writes the timeline's timecode of the render's first frame into MOV, MP4 and
MXF files (Resolve does), read back with FFprobe; In / Out moves it with the range, a Starting Timecode shifts it,
MKV / audio only / picture sequences carry none."""
import json
import shutil
import subprocess

import pytest

from pr7ve import deliver, starttc
from tests.test_deliver import proj, settings  # noqa: F401  (proj is a fixture)

pytestmark = pytest.mark.skipif(not shutil.which("ffprobe"), reason="needs ffprobe")


def timecode(path):
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                                      "format_tags=timecode:stream_tags=timecode", "-of", "json", str(path)],
                                     capture_output=True, text=True, check=True).stdout)
    tags = [s.get("tags", {}).get("timecode") for s in info.get("streams", [])]
    tags.append(info.get("format", {}).get("tags", {}).get("timecode"))
    return next((t for t in tags if t), None)


@pytest.mark.parametrize("fmt,video,audio", [("mov", "h264", "aac"), ("mp4", "h264", "aac"),
                                             ("mxf", "dnxhr_lb", "pcm")])
def test_the_first_frames_timecode_goes_in(eng, proj, tmp_path, fmt, video, audio):
    starttc.set_start(proj, "01:00:00:00")
    s = settings(tmp_path, format=fmt, video=video, audio=audio, range="inout")
    deliver.render(job := deliver.make_job(proj, s, (30, 40)))
    assert job.state == "done", job.note
    assert timecode(s.path) == starttc.text(proj.start_tc + 30, proj.rate) == "01:00:01:05"


def test_no_timecode_where_there_is_no_field(proj, tmp_path):
    assert deliver.timecode_props(settings(tmp_path, format="mkv"), proj, 0) == {}
    assert deliver.timecode_props(settings(tmp_path, format="mov", video=None), proj, 0) == {}
    assert deliver.timecode_props(settings(tmp_path, format="png"), proj, 0) == {}
    starttc.set_start(proj, "10:00:00:00")
    assert deliver.timecode_props(settings(tmp_path, format="mp4"), proj, 25) == {
        "meta.attr.timecode.markup": "10:00:01:00"}
