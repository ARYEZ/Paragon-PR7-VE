"""Markers in the real window (offscreen): M adds one in the last colour used and M on it opens its dialog, Shift+Up /
Shift+Down, the ruler's flags (click, drag to move, double-click, right-click menu), the viewer naming the marker, Delete
Marker / Delete All Markers, Export Markers (YouTube chapters, CSV) and DELIVER's chapters box."""
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from pr7ve import markers, settings
from pr7ve.main_window import MainWindow
from pr7ve.timeline_view import RULER

from conftest import wait


@pytest.fixture
def win(qapp, media):
    settings.set("marker_color", "")
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["bands"])])
    w.edit(lambda p: p.place(p.files()[0].id, "v1", "a1", 0, 0, 99), "Place")
    w.tl.fit()
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def flag(win, frame):
    return QPoint(int(round(win.tl.x_of(frame))), RULER // 2)


def test_m_adds_then_opens_the_marker(win, qapp):
    win.seek(20)
    win.acts["marker"].trigger()
    assert markers.of(win.project, 20) == {"name": "", "note": "", "color": "pink", "frames": 1}
    asked = []
    win.answers["marker"] = lambda info: asked.append(info) or {"name": "Vows", "note": "wide", "color": "orange",
                                                                "frames": 25}
    win.acts["marker"].trigger()                                       # M again on it: its dialog
    assert asked[0]["where"] == "00:00:00:20" and asked[0]["marker"]["color"] == "pink"
    assert markers.of(win.project, 20) == {"name": "Vows", "note": "wide", "color": "orange", "frames": 25}
    win.seek(60)
    win.acts["marker"].trigger()                                       # the last colour used
    assert markers.of(win.project, 60)["color"] == "orange"
    win.seek(30)
    assert wait(lambda: "MARKER · VOWS" in win.viewer_info.text())     # inside its 25 frames
    win.acts["undo"].trigger()
    win.acts["undo"].trigger()
    assert markers.of(win.project, 20)["name"] == ""


def test_jumps_and_deletes(win):
    for f in (10, 50, 80):
        win.seek(f)
        win.acts["marker"].trigger()
    win.seek(60)
    win.acts["prevmarker"].trigger()
    assert win.player.position == 50
    win.acts["prevmarker"].trigger()
    assert win.player.position == 10
    win.acts["nextmarker"].trigger()
    win.acts["nextmarker"].trigger()
    assert win.player.position == 80
    win.acts["nextmarker"].trigger()                                   # none after: stays
    assert win.player.position == 80
    win.acts["deletemarker"].trigger()
    assert sorted(win.project.markers) == [10, 50]
    win.answers["delete_markers"] = False
    win.acts["deleteallmarkers"].trigger()
    assert sorted(win.project.markers) == [10, 50]
    win.answers["delete_markers"] = True
    win.acts["deleteallmarkers"].trigger()
    assert not win.project.markers


def test_flags_on_the_ruler(win, qapp):
    win.edit(lambda p: markers.add(p, 30, name="Rings"), "Marker")
    qapp.processEvents()
    tl = win.tl
    assert tl.marker_hit(flag(win, 30)) == 30
    QTest.mousePress(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, flag(win, 30))
    QTest.mouseMove(tl, flag(win, 70))
    QTest.mouseRelease(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, flag(win, 70))
    assert list(win.project.markers) == [pytest.approx(70, abs=1)]
    at = next(iter(win.project.markers))
    assert markers.of(win.project, at)["name"] == "Rings" and win.player.position == at
    win.answers["marker"] = "delete"
    QTest.mouseDClick(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, flag(win, at))
    assert not win.project.markers
    win.edit(lambda p: markers.add(p, 40), "Marker")
    qapp.processEvents()
    menus = []
    win.answers["marker_menu"] = lambda info: menus.append(info) or ("color", "amber")
    QTest.mousePress(tl, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier, flag(win, 40))
    assert menus[0]["frame"] == 40
    assert markers.of(win.project, 40)["color"] == "amber" and settings.get("marker_color") == "amber"


def test_export_chapters_and_csv(win, tmp_path):
    win.answers["markers_path"] = str(tmp_path / "none.txt")
    win.export_markers("youtube")                                       # no markers: says so, writes nothing
    assert "no markers" in win.said[-1][1] and not (tmp_path / "none.txt").exists()
    win.edit(lambda p: markers.add(p, 50, name="Toast", color="peach"), "Marker")
    win.answers["markers_path"] = str(tmp_path / "ch.txt")
    win.acts["export_chapters"].trigger()
    assert (tmp_path / "ch.txt").read_bytes() == b"0:00 Intro\r\n0:02 Toast\r\n"
    assert win.said[-1][0] == "warning" and "at least 3" in win.said[-1][1]
    win.answers["markers_path"] = str(tmp_path / "m.csv")
    win.acts["export_markers_csv"].trigger()
    text = (tmp_path / "m.csv").read_bytes().decode("utf-8-sig")
    assert text.splitlines()[1] == "1,Toast,Peach,00:00:02:00,00:00:00:01,"


def test_deliver_chapters_box(win, qapp):
    win.show_page("DELIVER")
    d = win.deliver
    assert not d.chapters.isChecked()
    d.chapters.setChecked(True)
    assert d.settings.chapters


def test_ctrl_m_adds_and_opens_the_marker(win):
    """Ctrl+M (Add and Modify Marker): the dialog opens on the new marker; Cancel takes it away again."""
    win.seek(40)
    win.answers["marker"] = lambda info: {"name": "Toast", "note": "", "color": "red", "frames": 1}
    win.acts["markermodify"].trigger()
    assert win.acts["markermodify"].shortcut().toString() == "Ctrl+M"
    assert markers.of(win.project, 40)["name"] == "Toast"
    win.seek(70)
    win.answers["marker"] = lambda info: None                         # Cancel
    win.acts["markermodify"].trigger()
    assert markers.of(win.project, 70) is None
    assert markers.of(win.project, 40)["name"] == "Toast"
