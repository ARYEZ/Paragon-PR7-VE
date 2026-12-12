"""Multicam in the real window (offscreen): the pool's menu makes a multicam clip synced by sound (one Undo step);
placed on the timeline it shows angle 1; the MULTICAM grid beside the viewer shows both angles; clicking angle 2 (or
Ctrl+2) cuts to it at the playhead and the viewer shows it; Alt cuts the picture only; Flatten puts the cameras' own
clips back."""
import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtCore import QEvent

from pr7ve import multicam, sample
from pr7ve.main_window import MainWindow


@pytest.fixture(scope="module")
def cams(tmp_path_factory):
    d = tmp_path_factory.mktemp("cams")
    a, b = d / "cam_a.mp4", d / "cam_b.mp4"
    sample.write(a, [("#ff0000", 80)], 880, beeps=[(30, 4)])
    sample.write(b, [("#0000ff", 80)], 880, beeps=[(10, 4)])
    return a, b


@pytest.fixture
def win(qapp, cams):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w._autosave.stop()
    w.resize(1400, 900)
    w.show()
    w.import_media([str(c) for c in cams])              # m1 camera A, m2 camera B
    qapp.processEvents()
    yield w
    w.player.stop()
    w.close()


def centre(qapp, win, frame):
    win.seek(frame)
    qapp.processEvents()
    img = win.viewer.image
    c = img.pixelColor(img.width() // 2, img.height() // 2)
    return "red" if c.red() > 200 and c.blue() < 60 else "blue" if c.blue() > 200 and c.red() < 60 else c.getRgb()


def click(grid, i, mods=Qt.KeyboardModifier.NoModifier):
    pos = grid.tile(i).center()
    e = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(pos), QPointF(pos), Qt.MouseButton.LeftButton,
                    Qt.MouseButton.LeftButton, mods)
    grid.mousePressEvent(e)


def test_make_place_switch_flatten(qapp, win):
    seen = []
    win.answers["pool_menu"] = "multicam"
    win.answers["multicam"] = lambda names: (seen.append(names), {"name": "Interview", "sync": "sound"})[1]
    win.new_multicam(["m1", "m2"])
    assert seen == [["cam_a.mp4", "cam_b.mp4"]]
    m = next(x for x in win.project.media.values() if x.kind == "multicam")
    assert m.name == "Interview" and m.frames == 100
    assert any(x.id == m.id for x in win.project.pool_items())
    win.append_media(m.id)
    assert centre(qapp, win, 40) == "red"
    win.show_multicam(True)
    qapp.processEvents()
    grid = win.angle_grid
    assert grid.isVisible() and grid.names == ["cam_a.mp4", "cam_b.mp4"]
    assert grid.video == 0 and grid.audio == 0
    assert not grid.images[1].isNull()
    win.seek(50)
    click(grid, 1)                                      # cut to camera B at 50, picture and sound
    vt, at = win.project.video_tracks()[0], win.project.audio_tracks()[0]
    assert [(c.start, multicam.angle_of(c)) for c in vt.clips] == [(0, 0), (50, 1)]
    assert [(c.start, multicam.angle_of(c)) for c in at.clips] == [(0, 0), (50, 1)]
    assert centre(qapp, win, 45) == "red" and win.angle_grid.video == 0
    assert centre(qapp, win, 55) == "blue" and win.angle_grid.video == 1
    win.seek(70)
    click(grid, 0, Qt.KeyboardModifier.AltModifier)      # picture only back to camera A
    assert [multicam.angle_of(c) for c in vt.clips] == [0, 1, 0]
    assert [multicam.angle_of(c) for c in at.clips] == [0, 1]
    win.seek(20)
    win.acts["angle2"].trigger()                        # Ctrl+2
    assert [multicam.angle_of(c) for c in vt.clips][:2] == [0, 1]
    win.undo()
    win.undo()
    win.undo()
    vt = win.project.video_tracks()[0]                  # Undo rebuilds the project: read the track again
    assert [multicam.angle_of(c) for c in vt.clips] == [0]
    win.seek(50)
    click(grid, 1)
    win.tl.selected = {c.id for c in vt.clips}
    win.acts["flattenmulticam"].trigger()
    assert [c.media for c in win.project.video_tracks()[0].clips] == ["m1", "m2"]
    assert centre(qapp, win, 55) == "blue"
    win.show_multicam(False)
    assert not win.angle_grid.isVisible()
