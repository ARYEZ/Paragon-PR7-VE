"""Resolve's bin colours: a plain bin gets one of the family's marker colours (or none) from its right-click menu; it
follows a rename, goes with the bin, is saved with the project, is one Undo step, and the bin's button shows it."""
import pytest

from pr7ve import bins
from pr7ve.project import EditError, Project
from test_window import win  # noqa: F401  (the window fixture)


def test_colour_follows_rename_and_delete():
    p = Project()
    b = bins.add(p, "Interviews")
    assert bins.set_color(p, b, "orange") and bins.color_of(p, b) == "orange"
    assert not bins.set_color(p, b, "orange")                    # unchanged
    new = bins.rename(p, b, "Talks")
    assert bins.color_of(p, new) == "orange" and b not in p.bin_colors
    q = Project.from_dict(p.to_dict())
    assert q.bin_colors == {"Talks": "orange"}
    bins.remove(p, new)
    assert p.bin_colors == {}
    with pytest.raises(EditError):
        bins.set_color(p, bins.add(p, "B-roll"), "teal")          # not a family colour
    with pytest.raises(EditError):
        bins.set_color(p, "Nope", "red")


def test_the_menu_colours_the_button(win):  # noqa: F811
    win.edit(lambda p: bins.add(p, "Interviews"), "New bin")
    win.answers["bin_menu"] = ("color", "amber")
    win.bin_menu("Interviews", None)
    assert win.project.bin_colors == {"Interviews": "amber"}
    key = next(k for k in win.pool.bin_keys if k.property("bin_name") == "Interviews")
    assert key.property("bin_color") == "amber" and "#F2A03D" in key.styleSheet()
    win.undo()
    assert win.project.bin_colors == {}
    key = next(k for k in win.pool.bin_keys if k.property("bin_name") == "Interviews")
    assert not key.property("bin_color")
