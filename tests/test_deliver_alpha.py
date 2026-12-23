"""Resolve's Export Alpha (0.179.0): ProRes 4444 in MOV / MKV and PNG / TIFF sequences can carry a see-through
background. What no clip covers comes out with alpha 0, a clip's picture opaque, a title's letters opaque over clear
space. Every render is read back (FFmpeg's RGBA for the movie, Qt for the pictures)."""
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, deliver
from pr7ve.deliver import Settings
from pr7ve.project import Project


@pytest.fixture
def proj(eng, media, qapp):          # qapp first: a title render would otherwise start a bare QGuiApplication
    p = Project(320, 180)
    p.add_media(media["bands"], build.probe(eng, media["bands"]))
    p.place("m1", "v1", "a1", 0)                       # bands 0..99, nothing after
    t = p.add_title("text", "v1", 110, 20)            # a title alone at 110..129
    p.set_props([t.id], text="ALPHA", size=120)
    return p


def settings(tmp_path, **kw):
    return Settings(**{"name": "out", "folder": str(tmp_path), "hardware": False, "audio": "none", **kw})


def rgba(path, frame, w=320, h=180):
    """Frame `frame` of a movie as RGBA bytes (FFmpeg decodes ProRes 4444's alpha plane). Read with the engine's own
    FFmpeg (the build that wrote it): the Windows runner's FFmpeg crashed on 12-bit CineForm with alpha."""
    # one decoding thread: the engine's FFmpeg on the Windows runner still crashed reading 12-bit CineForm with alpha
    # with its default frame threads (0.448.0's CI); the picture is written to a file, not a pipe
    out = Path(tempfile.mkdtemp()) / "frame.rgba"
    subprocess.run([deliver.ffmpeg_program() or "ffmpeg", "-v", "error", "-threads", "1", "-i", str(path), "-vf",
                    f"select=eq(n\\,{frame}),format=rgba", "-vsync", "0", "-frames:v", "1", "-f", "rawvideo", "-y",
                    str(out)], capture_output=True, check=True)
    raw = out.read_bytes()
    shutil.rmtree(out.parent, ignore_errors=True)
    assert len(raw) == w * h * 4
    return lambda x, y: tuple(raw[(y * w + x) * 4:(y * w + x) * 4 + 4])


def test_which_settings_carry_alpha(tmp_path):
    assert deliver.can_alpha(settings(tmp_path, format="mov", video="prores_4444"))
    assert deliver.can_alpha(settings(tmp_path, format="mkv", video="prores_4444"))
    assert deliver.can_alpha(settings(tmp_path, format="png")) and deliver.can_alpha(settings(tmp_path, format="tiff"))
    for kw in ({"format": "mov", "video": "prores"}, {"format": "mp4", "video": "h264"}, {"format": "dpx"},
               {"format": "mxf", "video": "dnxhr_444"}):
        assert not deliver.can_alpha(settings(tmp_path, **kw)), kw
    # asked for where it can't go: nothing changes
    off = deliver.consumer_props(settings(tmp_path, format="mov", video="prores", alpha=True), "prores_ks")
    assert "mlt_image_format" not in off and off["pix_fmt"] == "yuv422p10le"
    on = deliver.consumer_props(settings(tmp_path, format="mov", video="prores_4444", alpha=True), "prores_ks")
    assert on["pix_fmt"] == "yuva444p10le" and on["mlt_image_format"] == "rgba"
    assert "alpha" in deliver.PRESET_FIELDS


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
@pytest.mark.parametrize("alpha", [True, False])
def test_prores_4444_keeps_the_background_clear(proj, tmp_path, alpha):
    s = settings(tmp_path, format="mov", video="prores_4444", alpha=alpha)
    assert deliver.problem(s, proj) is None
    deliver.render(job := deliver.make_job(proj, s))
    assert job.state == "done", job.note
    out = tmp_path / "out.mov"
    clip = rgba(out, 50)(160, 90)
    assert clip[3] == 255 and max(clip[:3]) > 40          # the bands: opaque
    gap = rgba(out, 105)(160, 90)
    assert gap == ((0, 0, 0, 0) if alpha else (0, 0, 0, 255)), gap
    title = rgba(out, 120)
    corner = title(5, 5)
    assert corner[3] == (0 if alpha else 255), corner
    letters = [title(x, 90) for x in range(0, 320, 2)]
    assert any(px[3] == 255 and min(px[:3]) > 200 for px in letters)      # white letters, opaque


@pytest.mark.parametrize("fmt, ext", [("png", ".png"), ("tiff", ".tif")])
def test_sequences_keep_the_background_clear(proj, tmp_path, fmt, ext):
    s = settings(tmp_path, format=fmt, alpha=True, range="inout")
    deliver.render(job := deliver.make_job(proj, s, (98, 101)))
    assert job.state == "done", job.note
    pics = [QImage(str(tmp_path / "out" / f"out_{n:05d}{ext}")) for n in range(4)]
    assert all(p.hasAlphaChannel() for p in pics)
    assert QColor.fromRgba(pics[0].pixel(160, 90)).alpha() == 255         # frame 98: the bands
    assert QColor.fromRgba(pics[3].pixel(160, 90)).alpha() == 0           # frame 101: nothing there


def test_the_page_offers_it_only_where_it_works(proj, tmp_path, qapp):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w._autosave.stop()
    w.answers["unsaved"] = "discard"
    try:
        w._load_project(proj)
        page = w.deliver
        page._set(name="x", folder=str(tmp_path), format="mov", video="prores_4444", audio="none", alpha=False)
        assert page.alpha.isEnabled() and not page.alpha.isChecked()
        page.alpha.setChecked(True)
        assert page.settings.alpha
        page._set(format="mp4", video="h264")
        assert not page.alpha.isEnabled()
        page._set(format="png")
        assert page.alpha.isEnabled() and page.alpha.isChecked()
    finally:
        w.close()
