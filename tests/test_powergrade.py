"""Resolve's PowerGrade album: gallery stills kept outside the project (<data>/powergrades.json), so a grade made in one
project goes on clips in another. Renames and deletes there are not project edits (no Undo), as with Power Bins."""
import pytest
from test_color import settle, win  # noqa: F401  (the COLOR page's window fixture: bands 0..99, red 100..159)
from test_gallery import grey, px

from pr7ve import powergrades
from pr7ve.project import EditError


def test_the_album_file(tmp_path):
    store = powergrades.Store(tmp_path / "pg.json")
    assert store.load() == []
    sid = store.add({"id": "g1", "label": "1.1.1", "grade": {"saturation": 0.0}, "image": "", "clip": "red"})
    assert powergrades.is_power(sid) and not powergrades.is_power("g1")
    assert store.find(sid)["grade"] == {"saturation": 0.0}
    store.rename(sid, "  Bleach   look ")
    assert powergrades.Store(tmp_path / "pg.json").load()[0]["label"] == "Bleach look"    # read again from the file
    with pytest.raises(EditError):
        store.rename(sid, " ")
    store.delete(sid)
    assert store.load() == [] and not list(tmp_path.glob("*.part"))
    (tmp_path / "pg.json").write_text("not json")
    assert store.load() == []                                   # a broken file is an empty album, never an error


def test_a_powergrade_travels_to_another_project(win):  # noqa: F811
    win.seek(130)
    win.acts["page_color"].trigger()
    win.color.set_value("saturation", 0.0)
    settle(win)
    win.player.show_current()
    win.acts["grabstill"].trigger()
    sid = win.project.stills[0]["id"]
    win.answers["still_menu"] = "powergrade"
    win.color.still_menu(sid)                                   # COPY TO POWERGRADE
    album = powergrades.Store().load()
    assert len(album) == 1 and album[0]["grade"]["saturation"] == 0.0

    win.answers["unsaved"] = "discard"
    win.new_project()                                           # a different project: no stills of its own
    assert getattr(win.project, "stills", []) == []
    win.color.show_strip("powergrade")
    assert [s["id"] for s in win.color.album_stills()] == [album[0]["id"]]
    assert win.color.still == album[0]["id"] and win.color.still_image(album[0]["id"]) is not None


def test_apply_rename_delete_from_the_album(win):  # noqa: F811
    store = powergrades.Store()
    pg = store.add({"label": "Grey", "grade": {"saturation": 0.0}, "image": ""})
    win.seek(50)
    win.acts["page_color"].trigger()
    win.player.show_current()
    win.color.show_strip("powergrade")
    assert not grey(px(win, 50))
    win.color.apply_still(pg)
    settle(win)
    assert win.project.track("v1").clips[0].get("saturation") == 0.0 and grey(px(win, 50))
    win.undo()                                                  # applying is a project edit: one Undo step
    settle(win)
    assert not grey(px(win, 50))
    win.answers["still_label"] = "Silver"
    win.color.rename_still(pg)
    assert store.find(pg)["label"] == "Silver"
    win.color.delete_still(pg)
    assert store.load() == [] and win.color.still is None
