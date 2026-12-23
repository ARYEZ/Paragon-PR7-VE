"""Clip Attributes > Video Frame Rate (0.413.0), as in Resolve: a 50 fps file read as 25 fps plays every recorded
frame in a 25 fps timeline (half speed) and gets twice as long. Frames are rendered and checked, the window's Undo too."""
import shutil
import subprocess

import numpy as np
import pytest

from pr7ve import build, clipattrs
from pr7ve.project import EditError, Project

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg to write the test file")
W, H = 160, 90


@pytest.fixture(scope="module")
def fifty(tmp_path_factory):
    """50 frames at 50 fps; frame n is a grey of 4 n + 20, with a 440 Hz tone."""
    d = tmp_path_factory.mktemp("fps")
    path = d / "fifty.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=black:s={W}x{H}:r=50:d=1",
                    "-f", "lavfi", "-i", "sine=f=440:d=1", "-vf", "geq=lum='4*N+20':cb=128:cr=128",
                    "-c:v", "libx264", "-crf", "0", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(path)],
                   check=True)
    return path



def source_frame(eng, p, at):
    pic = build.Timeline(eng, p).producer.picture(at)
    y = np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., 1].astype(float).mean()
    return round(((y * 219 / 255 + 16) - 20) / 4)        # MLT shows limited range as full: undo it


def test_the_file_plays_every_frame_at_its_new_rate(eng, fifty):
    p = Project(W, H)
    m = p.add_media(str(fifty), build.probe(eng, str(fifty)))
    assert m.frames == 25 and m.audio
    native = build.native_rate(eng, str(fifty))
    assert abs(native - 50) < 0.01
    assert clipattrs.set_fps(p, [m.id], "25", {m.id: native}) == 1
    assert m.frames == 50 and not m.audio                   # twice as long; its sound left out
    p.place(m.id, "v1", None, 0, 0, 49)
    got = [source_frame(eng, p, n) for n in (0, 1, 7, 30, 49)]
    assert got == [0, 1, 7, 30, 49]                          # every recorded frame, in order
    assert clipattrs.producer_props(m)["force_fps"].startswith("25.0")


def test_as_recorded_puts_it_back_and_used_files_are_refused(eng, fifty):
    p = Project(W, H)
    m = p.add_media(str(fifty), build.probe(eng, str(fifty)))
    clipattrs.set_fps(p, [m.id], "25", {m.id: 50.0})
    clipattrs.set_fps(p, [m.id], "", {})
    assert m.frames == 25 and m.audio and m.attrs == {}
    p.place(m.id, "v1", None, 0, 0, 9)
    assert [source_frame(eng, p, n) for n in (0, 4)] == [0, 8]   # every other recorded frame again
    with pytest.raises(EditError, match="already on a timeline"):
        clipattrs.set_fps(p, [m.id], "25", {m.id: 50.0})
    q = Project(W, H)
    n = q.add_media(str(fifty), build.probe(eng, str(fifty)))
    with pytest.raises(EditError, match="can't tell"):
        clipattrs.set_fps(q, [n.id], "25", {})


def test_the_window_sets_it_in_one_undo_step(eng, fifty, qapp):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w._autosave.stop()
    w.answers["unsaved"] = "discard"
    try:
        p = Project(W, H)
        m = p.add_media(str(fifty), build.probe(w.engine, str(fifty)))
        w._load_project(p)
        w.answers["clip_attributes"] = {"levels": None, "fps": "25"}
        w.clip_attributes([m.id])
        got = w.project.media[m.id]
        assert got.frames == 50 and got.attrs["fps"] == "25" and abs(got.attrs["native"] - 50) < 0.01
        w.undo()
        assert w.project.media[m.id].frames == 25 and w.project.media[m.id].attrs == {}
    finally:
        w.close()
