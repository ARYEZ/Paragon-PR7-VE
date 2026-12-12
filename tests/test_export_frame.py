"""File > Export Current Frame as Still in the real window (offscreen) on real media: the frame under the playhead at
the project's full size (not the viewer's), graded as shown, as PNG (alpha) or JPEG; the source viewer's file when
it shows; the playhead after the last frame gives the last; an empty timeline says so."""
import pytest
from PySide6.QtGui import QImage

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
    w.resize(1200, 800)
    w.show()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def centre(img):
    c = img.pixelColor(img.width() // 2, img.height() // 2)
    return c.red(), c.green(), c.blue()


def test_timeline_frame_full_size(qapp, win, media, tmp_path):
    win.import_media([media["red"], media["blue"]])
    win.append_media("m1")
    win.append_media("m2")
    p = win.project
    first = p.video_tracks()[0].clips[1].start
    win.seek(5)
    win.answers["frame_path"] = lambda name: (win.said.append(("name", name)), str(tmp_path / "shot"))[1]
    out = win.export_frame()
    assert ("name", "Timeline 1 00_00_00_05.png") in win.said
    assert out == tmp_path / "shot.png"                       # no known ending: PNG
    img = QImage(str(out))
    assert (img.width(), img.height()) == (p.width, p.height)
    r, g, b = centre(img)
    assert r > 200 and g < 60 and b < 60
    assert not list(tmp_path.glob("*.part*"))
    win.seek(first + 3)
    out = win.export_frame(tmp_path / "blue.jpg")
    r, g, b = centre(QImage(str(out)))
    assert b > 200 and r < 60
    assert open(out, "rb").read(2) == b"\xff\xd8"             # a real JPEG
    win.seek(p.length)                                         # after the last frame: the last picture
    assert centre(QImage(str(win.export_frame(tmp_path / "end.png"))))[2] > 200


def test_graded_as_shown(qapp, win, media, tmp_path):
    win.import_media([media["red"]])
    win.append_media("m1")
    clip = win.project.video_tracks()[0].clips[0]
    win.edit(lambda p: p.set_props([clip.id], saturation=0.0), "grade")
    win.seek(3)
    r, g, b = centre(QImage(str(win.export_frame(tmp_path / "grey.png"))))
    assert abs(r - g) < 12 and abs(g - b) < 12                 # saturation 0: grey
    win.toggle_bypass()
    r, g, b = centre(QImage(str(win.export_frame(tmp_path / "red.png"))))
    assert r > 200 and g < 60


def test_source_viewer_and_empty(qapp, win, media, tmp_path):
    win.export_frame(tmp_path / "none.png")
    assert "timeline is empty" in win.said[-1][1]
    win.import_media([media["red"], media["blue"]])
    win.append_media("m1")
    win.pool_open("m2")                                        # blue in the source viewer
    assert win.viewing == "source"
    r, g, b = centre(QImage(str(win.export_frame(tmp_path / "src.png"))))
    assert b > 200 and r < 60
