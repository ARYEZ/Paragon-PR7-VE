"""Resolve's gallery albums: the project's stills sorted into named albums (albums.py), each shown on its own in the
COLOR page's gallery; new stills land in the album on show; deleting an album takes its stills (one Undo step)."""
import pytest
from test_color import settle, win  # noqa: F401  (the COLOR page's window fixture)

from pr7ve import albums, gallery
from pr7ve.project import EditError, Project


def _still(p, sid, album=None):
    s = {"id": sid, "label": sid, "grade": {}, "image": "", "clip": "", "frame": 0, "timeline": ""}
    if album:
        s["album"] = album
    p.stills.append(s)
    return s


def test_albums_in_the_project():
    p = Project(320, 180, (25, 1))
    assert albums.listing(p) == [{"id": "a1", "name": "Stills 1"}] and p.albums == []
    _still(p, "g1")                                             # an old still with no album: the first album's
    a2 = albums.add(p)
    assert [a["name"] for a in albums.listing(p)] == ["Stills 1", "Stills 2"]
    with pytest.raises(EditError):
        albums.add(p, "Stills 2")                               # names are unique
    assert albums.put(p, ["g1"], a2) == 1 and albums.put(p, ["g1"], a2) == 0
    assert [s["id"] for s in albums.stills_in(p, a2)] == ["g1"] and albums.stills_in(p, "a1") == []
    albums.rename(p, a2, "  Day   exteriors ")
    assert albums.name_of(p, a2) == "Day exteriors"
    with pytest.raises(EditError):
        albums.rename(p, a2, " ")
    q = Project.from_dict(p.to_dict())                          # saved with the project
    assert albums.listing(q) == albums.listing(p) and albums.of(q, q.stills[0]) == a2
    assert albums.delete(p, a2) == 1 and p.stills == [] and len(albums.listing(p)) == 1
    with pytest.raises(EditError):
        albums.delete(p, "a1")                                  # the last album stays
    s = _still(p, "g2", album="a9")                             # an album that's gone: shown in the first
    assert albums.of(p, s) == "a1"


def _grab(win):  # noqa: F811
    win.player.show_current()
    n = len(win.project.stills)
    win.acts["grabstill"].trigger()
    assert len(win.project.stills) == n + 1
    return win.project.stills[-1]["id"]


def test_albums_in_the_gallery(win):  # noqa: F811
    win.seek(130)
    win.acts["page_color"].trigger()
    settle(win)
    g1 = _grab(win)
    page = win.color
    assert page.album_box.isVisibleTo(page) and page.album_box.count() == 1
    win.acts["newalbum"].trigger()                              # Color > Gallery Albums > New Album: shown, empty
    a2 = page.still_album
    assert a2 != "a1" and page.album_stills() == [] and page.still is None
    assert page.album_box.count() == 2 and page.album_box.currentData() == a2
    g2 = _grab(win)                                             # a still grabbed now lands in the album on show
    assert [s["id"] for s in page.album_stills()] == [g2]
    assert gallery.find(win.project, g2)["album"] == a2
    page.set_still_album("a1")
    assert [s["id"] for s in page.album_stills()] == [g1]

    win.answers["still_menu"] = "move"
    win.answers["album_choice"] = a2
    page.still_menu(g1)                                         # MOVE TO ALBUM…
    assert page.album_stills() == []
    page.set_still_album(a2)
    assert {s["id"] for s in page.album_stills()} == {g1, g2}
    win.undo()                                                  # one Undo step
    page.fill_gallery()
    assert [s["id"] for s in page.album_stills()] == [g2]

    win.answers["album_name"] = "Night"
    win.acts["renamealbum"].trigger()
    assert albums.name_of(win.project, a2) == "Night" and page.album_box.currentText() == "NIGHT"

    win.answers["delete_album"] = False                         # asked first when it holds stills
    win.acts["deletealbum"].trigger()
    assert albums.exists(win.project, a2)
    win.answers["delete_album"] = True
    win.acts["deletealbum"].trigger()
    assert not albums.exists(win.project, a2) and [s["id"] for s in win.project.stills] == [g1]
    assert page.still_album == "a1" and [s["id"] for s in page.album_stills()] == [g1]
    win.undo()
    assert albums.exists(win.project, a2) and len(win.project.stills) == 2
    win.color.show_strip("powergrade")
    assert not page.album_box.isVisibleTo(page)                 # PowerGrades have no albums here


def test_the_last_album_stays(win):  # noqa: F811
    win.acts["page_color"].trigger()
    assert win.color.delete_album() is False and len(albums.listing(win.project)) == 1
