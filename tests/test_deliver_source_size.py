"""Resolve's "Render at source resolution" for Individual clips (0.400.0): each clip's file is written at its own
file's frame size (even numbers), filling that frame; titles and sound keep the timeline's size; the page's box sets
it, greyed for a single clip; presets keep it. Read back from disk."""
from PySide6.QtGui import QColor, QImage

from conftest import close_to
from pr7ve import build, deliver, mlt
from pr7ve.project import Project
from tests.test_deliver import settings


def still(tmp_path, w, h, colour):
    img = QImage(w, h, QImage.Format.Format_RGB32)
    img.fill(QColor(colour))
    path = tmp_path / f"still{w}x{h}.png"
    assert img.save(str(path))
    return str(path)


def proj(eng, media, tmp_path):
    p = Project(320, 180)
    p.add_media(media["red"], build.probe(eng, media["red"]))
    four3 = still(tmp_path, 161, 121, "#E07020")
    p.add_media(four3, build.probe(eng, four3))
    p.place("m1", "v1", "a1", 0, 0, 9)
    p.place("m2", "v1", None, 10, 0, 9)
    p.add_title("card", "v1", 20, 29)
    return p


def test_each_clip_at_its_own_size(eng, media, tmp_path):
    p = proj(eng, media, tmp_path)
    s = settings(tmp_path / "out", individual=True, source_size=True)
    (tmp_path / "out").mkdir()
    jobs = deliver.clip_jobs(p, s)
    assert [(j.settings.width, j.settings.height) for j in jobs] == [(320, 180), (160, 120), (0, 0)]
    for j in jobs[:2]:
        deliver.render(j)
        assert j.state == "done", j.note
    info = build.probe(eng, str(jobs[1].settings.path))
    assert (info["width"], info["height"]) == (160, 120)
    small = mlt.Engine(160, 120, p.fps)                  # read at the file's own shape
    try:
        corner = small.media(str(jobs[1].settings.path)).picture(3).pixel(3, 3)
    finally:
        small.close()
    assert close_to(corner, (0xE0, 0x70, 0x20), 24)       # the still fills its frame: no bars
    off = deliver.clip_jobs(p, settings(tmp_path / "out", individual=True))
    assert all((j.settings.width, j.settings.height) == (0, 0) for j in off)


def test_sound_only_renders_ignore_it(eng, media, tmp_path):
    p = proj(eng, media, tmp_path)
    s = settings(tmp_path, individual=True, source_size=True, format="wav", video=None, audio="pcm")
    assert all(j.settings.width == 0 for j in deliver.clip_jobs(p, s))


def test_preset_and_page(qapp, tmp_path):
    assert deliver.preset_values(deliver.Settings(source_size=True))["source_size"] is True
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w._autosave.stop()
    try:
        page = w.deliver
        page.individual.setChecked(True)
        assert page.source_size.isEnabled()
        page.source_size.setChecked(True)
        assert page.settings.source_size is True
        page.single.setChecked(True)
        assert not page.source_size.isEnabled()
    finally:
        w.close()
