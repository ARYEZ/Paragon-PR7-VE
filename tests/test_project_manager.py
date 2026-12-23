"""Resolve's Project Manager (File > Project Manager…, Shift+1): the projects in its folder with their details; New,
Open, Rename, Duplicate and Delete (to the trash, never the open project); names checked as Windows does. The core on
real files, then the window."""
from pathlib import Path

import pytest

from pr7ve import projects, settings
from pr7ve.project import SUFFIX, EditError, Project
from test_window import win  # noqa: F401  (the window fixture)


def test_list_new_rename_duplicate_delete(tmp_path):
    folder = tmp_path / "Projects"
    a = projects.create(folder, "Alpha")
    b = projects.create(folder, "Beta", Project(1280, 720, (30, 1)))
    assert Project.load(b).width == 1280 and Project.load(b).fps == (30, 1)
    other = tmp_path / "elsewhere" / ("Gamma" + SUFFIX)
    other.parent.mkdir()
    Project().save(other)
    (folder / ("Broken" + SUFFIX)).write_text("{not json", encoding="utf-8")
    import os
    os.utime(a, (1, 1))                                               # Alpha is the oldest
    got = projects.listing(folder, [str(other), str(a)])
    assert [e.name for e in got][-1] == "Gamma" and got[-1].elsewhere
    assert [e.name for e in got if not e.elsewhere][-1] == "Alpha"
    assert next(e for e in got if e.name == "Broken").broken
    assert next(e for e in got if e.name == "Beta").timelines == 1
    with pytest.raises(EditError):
        projects.create(folder, "Alpha")                              # taken
    for bad in ("", "a/b", "CON", "x."):
        assert projects.name_problem(bad)
    assert projects.free_name(folder, "Alpha") == "Alpha 2"
    c = projects.rename(a, "Alpha Final")
    assert c.name == "Alpha Final" + SUFFIX and not a.exists()
    with pytest.raises(EditError):
        projects.rename(c, "Beta")
    d = projects.duplicate(c)
    assert d.name == "Alpha Final Copy" + SUFFIX and d.read_bytes() == c.read_bytes()
    assert projects.duplicate(c).name == "Alpha Final Copy 2" + SUFFIX
    moved = []
    projects.delete(d, lambda p: moved.append(p) or True)
    assert moved == [str(d)]
    with pytest.raises(EditError):
        projects.delete(d, lambda p: False)


def test_the_project_manager_window(win, tmp_path, monkeypatch):  # noqa: F811
    folder = tmp_path / "Projects"
    trash = tmp_path / "trash"
    monkeypatch.setenv("PR7VE_TRASH", str(trash))
    settings.set("projects_folder", str(folder))
    said = []
    win.answers["say"] = lambda kind, text: said.append(text)
    pm = win.project_manager(show=False)
    assert pm.entries == [] and not pm.keys["OPEN"].isEnabled()
    win.answers["project_name"] = "First Cut"
    pm.new_project()                                                  # made and opened
    first = folder / ("First Cut" + SUFFIX)
    assert first.exists() and win.path == first
    pm = win.project_manager(show=False)
    assert [e.name for e in pm.entries] == ["First Cut"] and "OPEN" in pm.list.item(0).text()
    pm.delete_selected()                                              # the open project is refused
    assert first.exists() and said
    pm.duplicate_selected()
    copy = folder / ("First Cut Copy" + SUFFIX)
    assert copy.exists() and pm.selected().name == "First Cut Copy"
    win.answers["project_name"] = "Second Cut"
    pm.rename_selected()
    second = folder / ("Second Cut" + SUFFIX)
    assert second.exists() and not copy.exists() and pm.selected().name == "Second Cut"
    win.answers["project_name"] = "First Cut Final"                   # renaming the open one follows it
    pm.list.setCurrentRow(next(i for i, e in enumerate(pm.entries) if e.name == "First Cut"))
    pm.rename_selected()
    assert win.path == folder / ("First Cut Final" + SUFFIX) and win.path.exists()
    pm.list.setCurrentRow(next(i for i, e in enumerate(pm.entries) if e.name == "Second Cut"))
    pm.open_selected()
    assert win.path == second
    pm = win.project_manager(show=False)
    pm.list.setCurrentRow(next(i for i, e in enumerate(pm.entries) if e.name == "First Cut Final"))
    win.answers["delete_project"] = False
    pm.delete_selected()
    assert (folder / ("First Cut Final" + SUFFIX)).exists()
    win.answers["delete_project"] = True
    pm.delete_selected()
    assert not (folder / ("First Cut Final" + SUFFIX)).exists()
    assert (trash / ("First Cut Final" + SUFFIX)).exists()           # in the trash, not gone
    assert [e.name for e in pm.entries] == ["Second Cut"]
    win.answers["projects_folder"] = str(tmp_path / "Other")
    pm.choose_folder()
    assert settings.get("projects_folder") == str(tmp_path / "Other") and pm.entries == [] or \
        all(e.elsewhere for e in pm.entries)
    assert "projectmanager" in win.acts and win.acts["projectmanager"].shortcut().toString() == "Shift+1"
