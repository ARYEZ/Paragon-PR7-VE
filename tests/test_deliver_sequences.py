"""Image sequences on DELIVER (Resolve's TIFF / PNG / DPX): a folder "<name>" of "<name>_00000.<ext>" pictures, one
per frame of the range, each the frame it should be; no sound, no chapters; a stopped render leaves nothing."""
import threading

import pytest
from PySide6.QtGui import QColor, QImage
from conftest import band, close_to

from pr7ve import build, deliver
from pr7ve.main_window import MainWindow
from pr7ve.deliver import Settings
from pr7ve.project import Project


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    p.add_media(media["bands"], build.probe(eng, media["bands"]))
    p.place("m1", "v1", "a1", 0)
    return p


def settings(tmp_path, **kw):
    return Settings(**{"name": "shot", "folder": str(tmp_path), "hardware": False, **kw})


@pytest.fixture
def win(qapp):
    w = MainWindow(audio=False)
    w._autosave.stop()
    w.answers["unsaved"] = "discard"
    yield w
    w.close()


@pytest.mark.parametrize("fmt, ext", [("tiff", ".tif"), ("png", ".png"), ("dpx", ".dpx")])
def test_each_frame_is_one_numbered_picture(eng, proj, tmp_path, fmt, ext, qapp):
    s = settings(tmp_path, format=fmt, range="inout", chapters=True)
    assert deliver.problem(s, proj, (20, 31)) is None
    job = deliver.make_job(proj, s, (20, 31))
    deliver.render(job)
    assert job.state == "done", job.note
    folder = tmp_path / "shot"
    names = sorted(f.name for f in folder.iterdir())
    assert names == [f"shot_{n:05d}{ext}" for n in range(12)]
    assert not list(tmp_path.glob("*.part*")) and not list(tmp_path.glob("*.txt"))
    for n in (0, 5, 11):
        if fmt == "dpx":                          # Qt can't read DPX: ask MLT
            pic = eng.media(folder / names[n]).picture(0)
            px = pic.pixel(160, 90)
        else:                                     # Qt's own readers (CI's Linux has no Pillow)
            img = QImage(str(folder / names[n]))
            assert (img.width(), img.height()) == (320, 180)
            c = QColor(img.pixel(160, 90))
            px = (c.red(), c.green(), c.blue())
        assert close_to(px, band(20 + n)), (n, px)


def test_a_second_render_replaces_only_its_own_pictures(eng, proj, tmp_path):
    folder = tmp_path / "shot"
    folder.mkdir()
    (folder / "notes.txt").write_text("keep me")
    (folder / "shot_00000.png").write_bytes(b"old")
    job = deliver.make_job(proj, settings(tmp_path, format="png", range="inout"), (0, 4))
    deliver.render(job)
    assert job.state == "done", job.note
    assert (folder / "notes.txt").read_text() == "keep me"
    assert (folder / "shot_00000.png").stat().st_size > 100
    assert len(list(folder.glob("shot_*.png"))) == 5


def test_a_stopped_render_leaves_no_pictures(proj, tmp_path):
    stop = threading.Event()
    stop.set()
    job = deliver.make_job(proj, settings(tmp_path, format="tiff"), None)
    deliver.render(job, stop=stop)
    assert job.state == "stopped"
    assert list(tmp_path.iterdir()) == []


def test_sequences_take_no_sound_and_need_pictures(proj, tmp_path):
    s = settings(tmp_path, format="png", audio="aac", video="h264")
    props = deliver.consumer_props(s, "libx264")
    assert props["f"] == "image2" and props["vcodec"] == "png" and props["an"] == 1
    assert s.path == tmp_path / "shot" and s.frame_name(7) == "shot_00007.png"
    assert deliver.problem(settings(tmp_path, format="png", video=None), proj) is not None


def test_the_page_greys_out_what_a_sequence_ignores(win):
    page = win.deliver
    page._set(format="tiff")
    c = page.combos
    assert not c["video"].isEnabled() and not c["audio"].isEnabled() and not page.chapters.isEnabled()
    page._set(format="mp4")
    assert c["video"].isEnabled() and c["audio"].isEnabled()


def test_a_stalled_render_is_an_error_not_a_wait(monkeypatch, tmp_path):
    """A render whose position stops moving raises after Producer.STALL_S instead of hanging (0.355.0's CI)."""
    from pr7ve import mlt
    eng = mlt.Engine(64, 36, (25, 1))
    try:
        prod = eng.colour("#FF0000", 2000)
        monkeypatch.setattr(mlt.Producer, "STALL_S", 0.3)
        monkeypatch.setattr(mlt._lib, "mlt_producer_position", lambda handle: 0)
        # never "finished" either: a fast machine (Windows CI, 0.362.0) wrote all 2000 frames inside STALL_S
        monkeypatch.setattr(mlt._lib, "mlt_consumer_is_stopped", lambda handle: 0)
        with pytest.raises(OSError, match="stopped moving"):
            prod.render(str(tmp_path / "out.mp4"))
    finally:
        eng.close()
