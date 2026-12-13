"""Gallery Export / Import (Resolve's stills with their .drx): the picture and a .pr7grade beside it; importing the grade
file brings the still back, into the project's gallery (one Undo step) or the PowerGrade album."""
import json

import pytest
from PySide6.QtGui import QImage
from test_color import settle, win  # noqa: F401
from test_gallery import grey, px

from pr7ve import gallery, powergrades
from pr7ve.project import EditError


def grab(win):
    win.seek(130)
    win.acts["page_color"].trigger()
    win.color.set_value("saturation", 0.0)
    settle(win)
    win.player.show_current()
    win.acts["grabstill"].trigger()
    return win.project.stills[-1]["id"]


@pytest.mark.parametrize("ext", [".jpg", ".png", ".tif"])
def test_export_writes_the_picture_and_its_grade(win, tmp_path, ext):  # noqa: F811
    sid = grab(win)
    path = str(tmp_path / f"look{ext}")
    assert win.color.export_still(sid, path)
    img = QImage(path)
    assert not img.isNull() and grey(img.pixelColor(img.width() // 2, img.height() // 2).getRgb()[:3])
    d = json.loads((tmp_path / "look.pr7grade").read_text())
    assert d["format"] == "pr7ve-grade" and d["grade"]["saturation"] == 0.0 and d["label"] == "1.1.1"
    assert not list(tmp_path.glob("*.part*"))


def test_import_brings_it_back_and_applies(win, tmp_path):  # noqa: F811
    sid = grab(win)
    win.color.export_still(sid, str(tmp_path / "look.png"))
    win.undo()                                                # the project's gallery empty again
    win.undo()                                                # and the red clip ungraded
    settle(win)
    assert win.project.stills == []
    assert win.color.import_stills([str(tmp_path / "look.png")]) == 1     # the picture chosen: its grade beside it
    s = win.project.stills[0]
    assert s["label"] == "1.1.1" and s["grade"]["saturation"] == 0.0
    assert not win.color.still_image(s["id"]).isNull()
    win.undo()
    assert win.project.stills == []                          # importing was one Undo step
    win.redo()
    win.seek(50)
    win.player.show_current()
    win.color.apply_still(win.project.stills[0]["id"])
    settle(win)
    assert grey(px(win, 50))


def test_import_into_the_powergrade_album_and_bad_files(win, tmp_path):  # noqa: F811
    gallery.write_grade({"label": "Night", "grade": {"gain": (0.5, 0.5, 0.7)}}, str(tmp_path / "night.pr7grade"))
    (tmp_path / "junk.pr7grade").write_text('{"hello": 1}')
    win.acts["page_color"].trigger()
    win.color.show_strip("powergrade")
    assert win.color.import_stills([str(tmp_path / "night.pr7grade"), str(tmp_path / "junk.pr7grade")]) == 1
    album = powergrades.Store().load()
    assert [s["label"] for s in album] == ["Night"] and getattr(win.project, "stills", []) == []
    assert any("isn't a PR7-VE grade file" in t for t in win.said_list)
    with pytest.raises(EditError):
        gallery.read_grade(str(tmp_path / "missing.pr7grade"))
