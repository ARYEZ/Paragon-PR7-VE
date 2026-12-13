"""The media pool's list view, column sorting and search (Resolve's pool header)."""
import pytest

from pr7ve import metadata, pool, settings
from pr7ve.project import Project


@pytest.fixture
def proj(media):
    p = Project()
    a = p.add_media(media["bands"], {"frames": 100, "width": 320, "height": 180, "video": True, "audio": True})
    b = p.add_media(media["red"], {"frames": 60, "width": 640, "height": 360, "video": True, "audio": True})
    a.name, b.name = "Clip 10", "Clip 2"
    metadata.set_values(p, [a.id], {"scene": "12", "keywords": "beach, sunset"})
    metadata.set_values(p, [b.id], {"scene": "4", "keywords": "city"})
    return p, a, b


def test_sort_values_and_search():
    from pr7ve.project import Media
    a = Media("m1", "/x/Clip 10.mov", "Clip 10", 100, 320, 180)
    b = Media("m2", "/x/clip 2.mov", "clip 2", 60, 640, 360, meta={"keywords": "City night", "scene": "4"})
    assert sorted([a, b], key=lambda m: pool.sort_value(m, "name")) == [b, a]       # natural order, any case
    assert sorted([a, b], key=lambda m: pool.sort_value(m, "duration")) == [b, a]
    assert sorted([a, b], key=lambda m: pool.sort_value(m, "resolution")) == [a, b]
    assert pool.search_matches(b, "night CITY") and not pool.search_matches(a, "night")
    assert pool.search_matches(a, "10.mov") and pool.column_text(b, "resolution", 25) == "640 × 360"


def test_window_list_view_sort_and_search(qapp, proj):
    from pr7ve.main_window import MainWindow
    p, a, b = proj
    w = MainWindow(audio=False)
    w.sync = True
    w.answers["unsaved"] = "discard"
    w._autosave.stop()
    try:
        w._load_project(p)
        pl = w.pool
        names = lambda: [m.name for m in pl.model.items if m.kind == "file"]
        pl.mode_keys["list"].click()
        assert pl.mode == "list" and settings.get("pool_view") == "list" and pl.header.isVisibleTo(w)
        pl.view.viewport().grab()                                   # list rows paint
        pl.header.grab()
        pl.click_column("name")
        assert names()[:2] == ["Clip 2", "Clip 10"]
        sm = pl.view.selectionModel()
        sm.select(pl.model.index(1), sm.SelectionFlag.Select)       # Clip 10 chosen ...
        pl.click_column("name")
        assert names()[:2] == ["Clip 10", "Clip 2"] and [m.id for m in pl.selected()] == [a.id]   # ... still chosen
        pl.click_column("name")
        assert pl.sort_by is None
        pl.search.setText("sunset")
        assert names() == ["Clip 10"]
        pl.search.setText("scene city")                             # every word must be somewhere
        assert names() == []
        pl.search.setText("")
        assert set(names()) >= {"Clip 10", "Clip 2"}
        w.edit(lambda q: setattr(q.media[b.id], "name", "Clip 1"), "rename")    # an edit keeps the sort
        pl.click_column("name")
        w._rebuild()
        assert names()[:2] == ["Clip 1", "Clip 10"]
        pl.mode_keys["thumbs"].click()
        assert pl.mode == "thumbs" and not pl.header.isVisibleTo(w)
    finally:
        w.close()
