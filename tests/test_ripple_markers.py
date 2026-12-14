"""Timeline > Ripple Timeline Markers: markers after a ripple edit move with the clips (Resolve's option)."""
from pr7ve import edits, markers, trims
from test_color import win  # noqa: F401


def frames(win):
    return sorted(win.project.markers)


def test_off_by_default_markers_stay(win):
    markers.add(win.project, 120, name="Red")
    assert not win.ripple_markers
    win.edit(lambda p: p.delete_range(20, 30, [t.id for t in p.tracks]), "Ripple Delete")
    assert frames(win) == [120]


def test_ripple_delete_insert_and_trim_move_them(win):
    markers.add(win.project, 10, name="Early")
    markers.add(win.project, 120, name="Red")
    markers.add(win.project, 25, name="Inside")
    win.acts["ripplemarkers"].trigger()
    assert win.ripple_markers
    win.edit(lambda p: p.delete_range(20, 30, [t.id for t in p.tracks]), "Ripple Delete")
    assert frames(win) == [10, 20, 110]                   # inside the removed time: to the point; later ones back 10
    assert win.project.markers[110]["name"] == "Red"
    win.edit(lambda p: edits.make_room(p, 50, 15), "Insert")
    assert frames(win) == [10, 20, 125]
    red = next(c for t in win.project.tracks for c in t.clips if c.media == "m2")
    first = next(c for t in win.project.tracks for c in t.clips if c.media == "m1" and c.start == 0)
    win.edit(lambda p: trims.ripple_trim(p, first.id, "out", -5), "Ripple Trim")
    assert frames(win) == [10, 15, 120]                   # the first piece ends at 20: 20 and on move back 5
    win.undo()
    assert frames(win) == [10, 20, 125]                   # Undo puts them back with the clips
    assert red.media == "m2"


def test_a_marker_never_lands_on_another(win):
    markers.add(win.project, 100, name="A")
    markers.add(win.project, 110, name="B")
    win.set_ripple_markers(True)
    win.edit(lambda p: p.delete_range(100, 110, [t.id for t in p.tracks]), "Ripple Delete")
    assert win.project.markers[100]["name"] == "A" and win.project.markers[110]["name"] == "B"
    assert markers.ripple(win.project, [(0, 0, 0)]) == 0
