"""The media pool's USAGE column (0.313.0, Resolve's list view): how many timeline clips use each media, counted in
the open timeline, other timelines and compound clips; it follows edits and Undo; it sorts by number."""
import pytest

from pr7ve import pool, poolclean, timelines
from pr7ve.project import Media, Project


@pytest.fixture
def proj():
    p = Project(320, 180)
    for i in (1, 2, 3):
        p.media[f"m{i}"] = Media(f"m{i}", f"/x/clip {i}.mov", f"clip {i}", 100, 320, 180)
    p.place("m1", "v1", "a1", 0, 0, 9)
    p.place("m1", "v1", "a1", 20, 0, 9)
    p.place("m2", "v1", None, 40, 0, 9)
    return p


def test_counts_every_clip(proj):
    u = poolclean.usage(proj)
    assert u["m1"] == 4 and u["m2"] == 1 and "m3" not in u          # picture + sound count as two uses
    other = timelines.new(proj, "Timeline 2")
    timelines.switch(proj, other)
    proj.place("m3", "v1", None, 0, 0, 9)
    u = poolclean.usage(proj)
    assert u["m3"] == 1 and u["m1"] == 4                              # the stored timeline still counts


def test_column_text_and_sorting(proj):
    u = poolclean.usage(proj)
    assert pool.column_text(proj.media["m1"], "usage", 25, u) == "4"
    assert pool.column_text(proj.media["m3"], "usage", 25, u) == "0"
    items = sorted(proj.files(), key=lambda m: pool.sort_value(m, "usage", u), reverse=True)
    assert [m.id for m in items] == ["m1", "m2", "m3"]
    assert "usage" in [c for c, _h, _w in pool.COLUMNS]


def test_the_pool_follows_edits(qapp, proj):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w._autosave.stop()
    w.answers["unsaved"] = "discard"
    try:
        w._load_project(proj)
        assert w.pool.usage["m2"] == 1
        w.edit(lambda p: p.place("m2", "v1", None, 60, 0, 9), "Place")
        assert w.pool.usage["m2"] == 2
        w.undo()
        assert w.pool.usage["m2"] == 1
    finally:
        w.close()
