"""Recent projects (0.346.0): File > Open Recent Project lists the projects opened or saved, newest first, each once;
a moved one is greyed; choosing one opens it; Clear empties the list."""
import os

from test_window import win  # noqa: F401  (the window fixture)

from pr7ve import recent, settings
from pr7ve.project import Project


def test_list_rules(tmp_path):
    a, b = str(tmp_path / "a.pr7ve"), str(tmp_path / "b.pr7ve")
    got = recent.add(recent.add([], a), b)
    assert got == [b, a]
    assert recent.add(got, a) == [a, b]                          # moved to the top, kept once
    assert len(recent.add([str(tmp_path / f"{i}.pr7ve") for i in range(20)], a)) == recent.LIMIT
    assert recent.remove([a, b], a) == [b]
    open(a, "w").close()
    assert recent.shown([a, b, 7, ""]) == [(a, "a", str(tmp_path), True), (b, "b", str(tmp_path), False)]


def test_menu_lists_and_opens(win, tmp_path):  # noqa: F811
    win.answers["unsaved"] = "discard"
    settings.set("recent_projects", [])
    paths = []
    for name in ("first", "second"):
        p = Project(320, 180)
        p.name = name
        path = tmp_path / f"{name}.pr7ve"
        p.save(path)
        paths.append(path)
        win.open_project(str(path))
    assert settings.get_list("recent_projects") == [str(paths[1]), str(paths[0])]
    acts = win._fill_recent()
    assert [a.text() for a in acts] == ["second", "first"] and all(a.isEnabled() for a in acts)
    acts[1].trigger()                                           # opens "first", which goes to the top
    assert win.path == paths[0]
    assert settings.get_list("recent_projects")[0] == str(paths[0])
    os.remove(paths[1])
    acts = win._fill_recent()
    assert [a.isEnabled() for a in acts] == [True, False]
    win.path = tmp_path / "saved.pr7ve"
    assert win.save()                                           # a save counts too
    assert settings.get_list("recent_projects")[0] == str(tmp_path / "saved.pr7ve")
    win.clear_recent()
    assert win._fill_recent() == [] and settings.get_list("recent_projects") == []
