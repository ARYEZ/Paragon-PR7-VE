"""Clip Attributes' Enable Deinterlacing (0.358.0): a file whose picture is two fields woven together (every other
line from a moment later) shows combs on anything that moves. Ticking the attribute marks the file interlaced
(MLT's avformat `force_progressive` 0) and every frame PR7-VE asks MLT for is asked progressive, so MLT's
deinterlacer (yadif) puts the fields back together: in the viewer, in a still and in a render."""
import shutil
import subprocess

import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, clipattrs, deliver
from pr7ve.project import EditError, Project

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg to write the test file")
W, H = 320, 180
STEP, LAG = 8, 6            # the box moves 8 px a frame; the second field is 6 px further on


def comb(rgba: bytes) -> float:
    """How much the box's middle rows zig-zag: each line against the mean of the lines above and below."""
    a = np.frombuffer(rgba, np.uint8).reshape(H, W, 4)[60:120, :, 0].astype(float)
    return float(np.abs(a[1:-1] - (a[:-2] + a[2:]) / 2).mean())


def write(d, lag, name):
    """20 frames of a white box moving STEP px a frame; the odd lines `lag` px further on (0 = progressive)."""
    for n in range(20):
        a = np.zeros((H, W, 4), np.uint8)
        a[..., 3] = 255
        x = 40 + n * STEP
        a[50:130:2, x:x + 60, :3] = 255                  # even lines: the first field
        a[51:130:2, x + lag:x + lag + 60, :3] = 255      # odd lines: the second field, a moment later
        QImage(a.data, W, H, W * 4, QImage.Format.Format_RGBA8888).copy().save(str(d / f"{name}{n:02d}.png"))
    out = d / f"{name}.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-r", "25", "-i", str(d / f"{name}%02d.png"), "-c:v", "libx264",
                    "-crf", "4", "-pix_fmt", "yuv444p", str(out)], check=True)
    return out


@pytest.fixture(scope="module")
def combed(tmp_path_factory):
    return write(tmp_path_factory.mktemp("interlaced"), LAG, "combed")


def project(eng, path):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    p.place(m.id, "v1", None, 0, 0, 19)
    return p, m


def frame(eng, p, at=10):
    return build.Timeline(eng, p).producer.picture(at, W, H).rgba


def test_the_attribute_is_stored_and_reaches_the_producer(eng, combed):
    p, m = project(eng, combed)
    assert clipattrs.of(m)["deinterlace"] is False and clipattrs.producer_props(m) == {}
    assert clipattrs.set_attrs(p, [m.id], deinterlace=True) == 1
    assert m.attrs == {"deinterlace": True}
    assert clipattrs.producer_props(m) == {"force_progressive": 0}
    assert clipattrs.key(m) != ()
    back = Project.from_dict(p.to_dict()).media[m.id]
    assert clipattrs.of(back)["deinterlace"] is True
    assert clipattrs.set_attrs(p, [m.id], deinterlace=False) == 1 and m.attrs == {}
    with pytest.raises(EditError):
        clipattrs.set_attrs(p, [m.id], deinterlace="yes")


def test_combs_are_removed_in_the_viewer(eng, combed):
    p, m = project(eng, combed)
    before = comb(frame(eng, p))
    assert before > 4                                    # the file really is combed
    clipattrs.set_attrs(p, [m.id], deinterlace=True)
    for at in (10, 3, 17, 0):                            # out of order: seeks too
        assert comb(frame(eng, p, at)) < before / 10
    clipattrs.set_attrs(p, [m.id], deinterlace=False)
    assert comb(frame(eng, p)) > 4                       # off again: the file as it is


def test_the_box_stays_where_it_is(eng, combed):
    """Deinterlacing must not move the picture: the box's middle stays between its two fields."""
    p, m = project(eng, combed)
    clipattrs.set_attrs(p, [m.id], deinterlace=True)
    a = np.frombuffer(frame(eng, p), np.uint8).reshape(H, W, 4)[60:120, :, 0].astype(float)
    cols = np.where(a.mean(axis=0) > 64)[0]
    x = 40 + 10 * STEP
    assert x - 2 <= cols[0] <= x + LAG + 2 and x + 58 <= cols[-1] <= x + LAG + 62


def test_a_render_is_deinterlaced(eng, combed, tmp_path):
    p, m = project(eng, combed)
    clipattrs.set_attrs(p, [m.id], deinterlace=True)
    s = deliver.Settings(folder=str(tmp_path), name="out", format="mp4", video="h264", audio="none",
                         hardware=False)
    job = deliver.make_job(p, s)
    deliver.render(job)
    assert job.state != "failed", job.note
    got = eng.media(tmp_path / "out.mp4").picture(10, W, H).rgba
    assert comb(got) < 1


def test_progressive_files_are_untouched(eng, tmp_path):
    """Asking every frame progressive changes nothing for a file MLT reads as progressive: a moving box without
    fields keeps its sharp edges exactly."""
    p, m = project(eng, write(tmp_path, 0, "plain"))
    a = np.frombuffer(frame(eng, p), np.uint8).reshape(H, W, 4)[:, :, 0]
    assert comb(frame(eng, p)) < 1
    assert a[90, 40 + 80 + 3] > 240 and a[90, 40 + 80 - 3] < 15     # the box's left edge stays sharp


def test_the_dialog_offers_it(qapp):
    from pr7ve.clipattrs_dialog import ClipAttributesDialog
    from PySide6.QtCore import Qt
    d = ClipAttributesDialog(None, ["a"], {"levels": "auto", "rotate": 0, "deinterlace": False})
    assert d.values()["deinterlace"] is False
    d.deinterlace.setChecked(True)
    got = d.values()
    assert {k: got[k] for k in ("levels", "rotate", "deinterlace")} == {"levels": "auto", "rotate": 0, "deinterlace": True}
    mixed = ClipAttributesDialog(None, ["a", "b"], {"levels": "auto", "rotate": 0, "deinterlace": None})
    assert mixed.deinterlace.checkState() == Qt.CheckState.PartiallyChecked
    assert mixed.values()["deinterlace"] is None          # left alone
