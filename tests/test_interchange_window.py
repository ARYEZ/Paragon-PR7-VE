"""File > Export / Import Timeline in the real window (offscreen) on real media: an FCPXML written by PR7-VE comes back
as a new timeline that plays the same pictures; an EDL from elsewhere brings in files the pool doesn't have yet (probed
for real), and a missing one comes in offline; one Undo takes the whole import back."""
import shutil

import pytest

from pr7ve import timelines
from pr7ve.main_window import MainWindow


@pytest.fixture
def win(qapp):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w._autosave.stop()
    w.resize(1400, 900)
    w.show()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def centre(qapp, win, frame):
    win.seek(frame)
    qapp.processEvents()
    img = win.viewer.image
    c = img.pixelColor(img.width() // 2, img.height() // 2)
    return c.red(), c.green(), c.blue()


@pytest.mark.parametrize("ext", ["fcpxml", "otio"])
def test_out_and_back(qapp, win, media, tmp_path, ext):
    win.import_media([media["red"], media["blue"]])     # m1 red, m2 blue
    win.append_media("m1")
    win.append_media("m2")
    length = win.project.length
    out = tmp_path / f"cut.{ext}"
    win.answers["timeline_export"] = str(out)
    win.acts["exporttimeline"].trigger()
    assert out.exists() and win.said[-1][0] == "info"
    win.answers["timeline_import"] = str(out)
    win.acts["importtimeline"].trigger()
    p = win.project
    assert len(timelines.all_of(p)) == 2 and timelines.current(p).name == "Timeline 1 2"
    assert len(p.files()) == 2                           # the pool's own files, not imported twice
    assert p.length == length
    assert centre(qapp, win, 3)[0] > 200                # red first
    r, g, b = centre(qapp, win, length - 3)
    assert b > 200 and r < 60                            # then blue
    win.acts["undo"].trigger()
    assert len(timelines.all_of(win.project)) == 1


def test_edl_imports_new_files_and_missing_ones_offline(qapp, win, media, tmp_path):
    shoot = tmp_path / "shoot"
    shoot.mkdir()
    blue = shutil.copy(media["blue"], shoot / "blue.mp4")
    edl = tmp_path / "from avid.edl"
    edl.write_text("TITLE: From Avid\r\nFCM: NON-DROP FRAME\r\n\r\n"
                   "001  AX       V     C        00:00:00:05 00:00:01:05 01:00:00:00 01:00:01:00\r\n"
                   f"* FROM CLIP NAME: blue.mp4\r\n* SOURCE FILE: {blue}\r\n\r\n"
                   "002  AX       V     C        00:00:00:00 00:00:00:10 01:00:01:00 01:00:01:10\r\n"
                   "* FROM CLIP NAME: lost.mov\r\n")
    win.answers["timeline_import"] = str(edl)
    win.acts["importtimeline"].trigger()
    p = win.project
    assert timelines.current(p).name == "From Avid"
    names = {m.name: m for m in p.files()}
    assert set(names) == {"blue.mp4", "lost.mov"}
    assert names["blue.mp4"].frames > 30                 # probed: its real length
    assert win.pool.offline == {names["lost.mov"].id}
    kind, text = win.said[-1]
    assert kind == "warning" and "lost.mov" in text and "Relink" in text
    r, g, b = centre(qapp, win, 10)
    assert b > 200 and r < 60


def test_bad_file_is_said(win, tmp_path):
    bad = tmp_path / "x.edl"
    bad.write_text("nothing here")
    win.answers["timeline_import"] = str(bad)
    win.acts["importtimeline"].trigger()
    assert win.said[-1][0] == "warning" and len(timelines.all_of(win.project)) == 1


def test_export_lists_what_is_left_out(win, media, tmp_path):
    win.import_media([media["red"]])
    win.append_media("m1")
    win.edit(lambda p: p.add_title("text", p.video_tracks()[0].id, win.project.length, 25), "Title")
    out = tmp_path / "cut.edl"
    win.answers["timeline_export"] = str(out)
    win.acts["exporttimeline"].trigger()
    kind, text = win.said[-1]
    assert kind == "warning" and "title" in text and out.read_text().startswith("TITLE: Timeline 1")
