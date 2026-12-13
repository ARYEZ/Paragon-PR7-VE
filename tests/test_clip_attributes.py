"""Resolve's Clip Attributes (0.142.0): Data Levels and Image Orientation per media file, read by the timeline's
producers (MLT's force_full_range / rotate). Frames are rendered and checked; subclips follow their file; Undo."""
import shutil
import subprocess

import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, clipattrs, subclips
from pr7ve.project import EditError, Project

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg to write the test files")
W, H = 320, 180


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    d = tmp_path_factory.mktemp("attrs")
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(0, 0, 255))
    q = QPainter(img)
    q.fillRect(0, 0, W // 2, H, QColor(255, 0, 0))              # left half red
    q.end()
    img.save(str(d / "lr.png"))
    run = ["ffmpeg", "-v", "error", "-y", "-loop", "1", "-t", "1", "-r", "25"]
    subprocess.run(run + ["-i", str(d / "lr.png"), "-pix_fmt", "yuv420p", str(d / "lr.mp4")], check=True)
    # a dark grey (64) stored full range but not marked as such (what some cameras and screen recorders write)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=0x404040:s={W}x{H}:r=25:d=1",
                    "-vf", "scale=out_range=full,format=yuv420p,setparams=range=tv", str(d / "dark.mp4")],
                   check=True)
    return d


def project(eng, path):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    p.place(m.id, "v1", None, 0, 0, 9)
    return p, m


def frame(eng, p):
    pic = build.Timeline(eng, p).producer.picture(0)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(int)


def test_orientation_turns_the_picture(eng, files):
    p, m = project(eng, files / "lr.mp4")
    a = frame(eng, p)
    assert a[90, 60, 0] > 200 and a[90, 260, 2] > 200             # red left, blue right
    clipattrs.set_attrs(p, [m.id], rotate=180)
    a = frame(eng, p)
    assert a[90, 60, 2] > 200 and a[90, 260, 0] > 200             # turned over: blue left, red right
    clipattrs.set_attrs(p, [m.id], rotate=90)
    a = frame(eng, p)
    assert a[10, 160, 0] > 200 and a[170, 160, 2] > 200           # a quarter: red on top, blue below
    assert a[90, 10].max() < 20                                   # a portrait picture: letterboxed at the sides
    assert clipattrs.oriented(m) == (m.height, m.width)


def test_data_levels(eng, files):
    p, m = project(eng, files / "dark.mp4")
    auto = frame(eng, p)[90, 160].mean()
    clipattrs.set_attrs(p, [m.id], levels="full")
    full = frame(eng, p)[90, 160].mean()
    clipattrs.set_attrs(p, [m.id], levels="video")
    video = frame(eng, p)[90, 160].mean()
    assert abs(auto - video) <= 2                                  # unmarked: Auto reads it as Video (crushed)
    assert full > video + 4 and abs(full - 64) <= 3                # read as full range: the grey it was shot as
    assert m.attrs == {"levels": "video"}


def test_values_kept_lean_and_checked(eng, files):
    p, m = project(eng, files / "lr.mp4")
    assert clipattrs.set_attrs(p, [m.id], levels="full", rotate=270) == 1
    assert m.attrs == {"levels": "full", "rotate": 270}
    assert clipattrs.set_attrs(p, [m.id], levels="auto", rotate=0) == 1 and m.attrs == {}
    assert clipattrs.set_attrs(p, [m.id], levels="auto") == 0
    with pytest.raises(EditError):
        clipattrs.set_attrs(p, [m.id], rotate=45)
    with pytest.raises(EditError):
        clipattrs.set_attrs(p, ["nope"], rotate=90)
    back = Project.from_dict(p.to_dict())
    clipattrs.set_attrs(p, [m.id], rotate=90)
    assert Project.from_dict(p.to_dict()).media[m.id].attrs == {"rotate": 90} and back.media[m.id].attrs == {}


def test_subclips_follow_their_file(eng, files):
    p, m = project(eng, files / "lr.mp4")
    s = subclips.make(p, m.id, 2, 8, "part")
    clipattrs.set_attrs(p, [s.id], rotate=180)
    assert m.attrs == {"rotate": 180} and p.media[s.id].attrs == {"rotate": 180}


def test_the_window_changes_them_in_one_undo_step(eng, files, qapp):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w._autosave.stop()
    w.answers["unsaved"] = "discard"
    try:
        p, m = project(eng, files / "lr.mp4")
        w._load_project(p)
        w.answers["clip_attributes"] = {"levels": None, "rotate": 180}
        w.clip_attributes([m.id])
        assert w.project.media[m.id].attrs == {"rotate": 180}
        w.undo()
        assert w.project.media[m.id].attrs == {}
    finally:
        w.close()
