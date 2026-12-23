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


# ------------------------------------------------------------------------------------------------ Pixel Aspect Ratio
@pytest.fixture(scope="module")
def squeezed(tmp_path_factory):
    """An anamorphic 2x recording: 160 x 180 stored pixels, red left / blue right, meant to be shown 320 x 180."""
    d = tmp_path_factory.mktemp("par")
    img = QImage(160, 180, QImage.Format.Format_RGB32)
    img.fill(QColor(0, 0, 255))
    q = QPainter(img)
    q.fillRect(0, 0, 80, 180, QColor(255, 0, 0))
    q.end()
    img.save(str(d / "sq.png"))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-t", "1", "-r", "25", "-i", str(d / "sq.png"),
                    "-pix_fmt", "yuv420p", str(d / "sq.mp4")], check=True)
    return d / "sq.mp4"


def test_pixel_aspect_ratio_widens_anamorphic_footage(eng, squeezed):
    p, m = project(eng, squeezed)
    a = frame(eng, p)
    assert a[90, 40].max() < 20 and a[90, 280].max() < 20            # square pixels: a narrow picture, bars beside
    assert a[90, 100, 0] > 200 and a[90, 220, 2] > 200
    clipattrs.set_attrs(p, [m.id], par="scope")
    assert clipattrs.oriented(m) == (320, 180) and m.attrs == {"par": "scope"}
    a = frame(eng, p)
    assert a[90, 20, 0] > 200 and a[90, 300, 2] > 200                # widened to the whole frame
    assert a[90, 150, 0] > 200 and a[90, 170, 2] > 200               # the halves meet in the middle
    p.track("v1").clips[0].props["scaling"] = "stretch"              # scaling's own aspect isn't doubled
    a = frame(eng, p)
    assert a[90, 150, 0] > 200 and a[90, 170, 2] > 200
    with pytest.raises(EditError):
        clipattrs.set_attrs(p, [m.id], par="wide")
    clipattrs.set_attrs(p, [m.id], par="square")
    assert m.attrs == {}


@pytest.fixture(scope="module")
def tiny(tmp_path_factory):
    """Footage far smaller than the timeline: 96 x 54 of FFmpeg's test pattern."""
    d = tmp_path_factory.mktemp("superscale")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=96x54:rate=25", "-t", "1",
                    "-pix_fmt", "yuv420p", str(d / "tiny.mp4")], check=True)
    return d / "tiny.mp4"


def test_super_scale_sharpens_small_footage(eng, tiny):
    """Resolve's Super Scale on a 96 x 54 clip in a 320 x 180 timeline: the same picture, with crisper edges (more
    contrast between neighbouring pixels) the higher the sharpness; off again, it's the plain enlargement."""
    p, m = project(eng, tiny)

    def detail():
        a = frame(eng, p).astype(float)
        return np.abs(np.diff(a, axis=1)).mean(), a.mean()

    plain, level = detail()
    clipattrs.set_attrs(p, [m.id], superscale="4x", sharpness="medium")
    assert m.attrs == {"superscale": "4x"}
    medium, level_medium = detail()
    clipattrs.set_attrs(p, [m.id], sharpness="high")
    high, _ = detail()
    assert plain * 1.1 < medium < high
    assert abs(level_medium - level) < 6                                 # the same picture, only sharper
    clipattrs.set_attrs(p, [m.id], superscale="off")
    assert detail()[0] == pytest.approx(plain, rel=0.01)
    with pytest.raises(EditError):
        clipattrs.set_attrs(p, [m.id], superscale="8x")
    assert clipattrs.superscale(Project.from_dict(p.to_dict()).media[m.id]) is None


@pytest.fixture(scope="module")
def slog_grey(tmp_path_factory):
    """A camera's S-Log3 picture of an 18 % grey card: code value 105 of 255 (S-Log3 puts mid grey at 41 %)."""
    d = tmp_path_factory.mktemp("log")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=0x696969:s={W}x{H}:r=25:d=1",
                    "-pix_fmt", "yuv444p", "-color_range", "pc", "-c:v", "libx264", "-qp", "0", str(d / "grey.mp4")],
                   check=True)
    return d / "grey.mp4"


def test_input_color_space_turns_log_into_rec709(eng, slog_grey):
    """Resolve Color Management's Input Color Space: the flat log grey comes out as Rec.709's mid grey (what the COLOR
    page's own transform gives), wherever the clip is used; Rec.709 again puts it back."""
    from pr7ve import grade
    p, m = project(eng, slog_grey)
    plain = frame(eng, p)[90, 160]
    assert abs(plain[1] - 105) < 6                                       # unconverted: the flat log value
    clipattrs.set_attrs(p, [m.id], input_space="slog3")
    assert m.attrs == {"input_space": "slog3"}
    want = float(grade.color_space({"cst_in": "slog3", "cst_tone": "simple"},
                                   np.array([[plain[1] / 255] * 3], np.float32))[0, 1]) * 255
    got = frame(eng, p)[90, 160]
    assert abs(got[1] - want) < 6 and got[1] > plain[1] + 10
    assert max(got) - min(got) < 6                                       # still grey: no colour cast
    clipattrs.set_attrs(p, [m.id], input_space="rec709")
    assert abs(frame(eng, p)[90, 160][1] - plain[1]) < 2
    with pytest.raises(EditError):
        clipattrs.set_attrs(p, [m.id], input_space="srgb-ish")


def test_timecode_sets_the_files_start(eng, slog_grey):
    """Clip Attributes > Timecode: the file's source start timecode, shown in the pool and used by timecode edits;
    empty = none; a wrong one is refused; one Undo step in the window."""
    p, m = project(eng, slog_grey)
    assert clipattrs.common([m])["timecode"] == m.tc
    assert clipattrs.set_attrs(p, [m.id], timecode="01:00:10:05") == 1
    assert m.tc == (3600 + 10) * 25 + 5 and m.attrs == {}
    assert clipattrs.set_attrs(p, [m.id], timecode="01:00:10:05") == 0          # unchanged
    clipattrs.set_attrs(p, [m.id], timecode="")
    assert m.tc == -1
    with pytest.raises(EditError):
        clipattrs.set_attrs(p, [m.id], timecode="ten past one")

