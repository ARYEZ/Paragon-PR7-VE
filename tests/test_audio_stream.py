"""Clip Attributes' AUDIO STREAM (0.389.0, Resolve's Audio tab): a file with two sound streams (440 Hz, then 1 kHz)
plays the first by default and the second when chosen, measured on the timeline's mix; the probe counts the streams,
old project files read as one; a stream the file lacks is refused; the window's dialog sets it in one Undo step."""
import subprocess

import numpy as np
import pytest

from pr7ve import build, clipattrs, mlt
from pr7ve.project import EditError, Project
from test_audio import samples
from test_channel_mapping import peak_hz
from test_window import win  # noqa: F401  (the window fixture)


@pytest.fixture(scope="module")
def two_streams(tmp_path_factory):
    path = tmp_path_factory.mktemp("st") / "two.mov"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=160x90:r=25:d=2",
                    "-f", "lavfi", "-i", "sine=f=440:d=2:r=48000", "-f", "lavfi", "-i", "sine=f=1000:d=2:r=48000",
                    "-map", "0", "-map", "1", "-map", "2", "-c:v", "libx264", "-c:a", "aac", "-ac", "2", str(path)],
                   check=True)
    return path


def project(eng, path):
    p = Project()
    m = p.add_media(str(path), build.probe(eng, str(path)))
    p.place(m.id, p.video_tracks()[0].id, p.audio_tracks()[0].id, 0)
    return p, m


def test_the_chosen_stream_plays(two_streams):
    eng = mlt.Engine(64, 36, (25, 1))
    p, m = project(eng, two_streams)
    assert m.streams == 2
    assert round(peak_hz(samples(eng, p, 0, 24)), -1) == 440
    assert clipattrs.set_stream(p, [m.id], 2) == 1
    assert round(peak_hz(samples(eng, p, 0, 24)), -1) == 1000
    assert round(peak_hz(samples(eng, p, 0, 24, channel=1)), -1) == 1000
    with pytest.raises(EditError):
        clipattrs.set_stream(p, [m.id], 3)
    clipattrs.set_stream(p, [m.id], 1)
    assert m.attrs == {} and round(peak_hz(samples(eng, p, 0, 24)), -1) == 440


def test_old_files_and_saving(two_streams):
    eng = mlt.Engine(64, 36, (25, 1))
    p, m = project(eng, two_streams)
    clipattrs.set_stream(p, [m.id], 2)
    q = Project.from_dict(p.to_dict())
    assert q.media[m.id].streams == 2 and clipattrs.stream(q.media[m.id]) == 2
    d = p.to_dict()
    for x in d["media"]:
        x.pop("streams")
    assert Project.from_dict(d).media[m.id].streams == 1


def test_the_dialog_sets_it(win, two_streams):  # noqa: F811
    p = win.project
    m = p.add_media(str(two_streams), build.probe(win.engine, str(two_streams)))
    win._rebuild()
    seen = {}

    def answer(payload):
        seen.update(payload[1])
        return {"stream": 2}
    win.answers["clip_attributes"] = answer
    win.clip_attributes([m.id])
    assert seen["streams"] == 2 and seen["stream"] == 1
    assert clipattrs.stream(win.project.media[m.id]) == 2
    win.undo()
    assert clipattrs.stream(win.project.media[m.id]) == 1
