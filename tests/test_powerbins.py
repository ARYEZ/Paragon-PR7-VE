"""Power bins on real media: kept in <data>/powerbins.json (not the project), so a second project sees them; names
checked; files only, never twice; lengths shown at each project's rate; remove / rename / delete keep the files; a
damaged file means no power bins, not an error."""
import json

import pytest

from pr7ve import build, powerbins
from pr7ve.project import EditError, Project


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    for key in ("bands", "red", "blue"):
        p.add_media(media[key], build.probe(eng, media[key]))   # m1 bands (100 frames at 25), m2 red, m3 blue
    return p


def test_bins_live_outside_the_project(proj, own_data):
    s = powerbins.Store()
    assert s.names() == [] and s.new_name() == "Power Bin 1"
    assert s.new("  Stock  ") == "Stock"                        # tidied
    assert s.add("Stock", [proj.media["m1"], proj.media["m2"]], proj.rate) == 2
    assert s.add("Stock", [proj.media["m1"]], proj.rate) == 0     # a file is in a power bin once
    on_disk = json.loads((own_data / "powerbins.json").read_text(encoding="utf-8"))
    assert [i["name"] for i in on_disk["bins"][0]["items"]] == ["bands.mp4", "red.mp4"]
    assert "Stock" not in json.dumps(proj.to_dict())              # never in the .pr7ve file

    other = Project(320, 180, (30, 1))                            # another project, another frame rate
    shown = powerbins.Store().items("Stock", other.rate)
    assert [m.name for m in shown] == ["bands.mp4", "red.mp4"]
    assert shown[0].frames == 120                                 # 4 s at 30 fps
    assert all(powerbins.is_power(m.id) for m in shown)
    assert shown[0].id == powerbins.item_id(str(proj.media["m1"].path))   # the same id every time
    assert powerbins.Store().item(shown[1].id)["path"] == proj.media["m2"].path
    assert powerbins.in_project(other, shown[0].path) is None
    assert powerbins.in_project(proj, shown[0].path) is proj.media["m1"]


def test_names_and_what_goes_in(proj):
    s = powerbins.Store()
    s.new("Stock")
    for bad, said in (("", "needs a name"), ("stock", "called stock already")):
        with pytest.raises(EditError, match=said):
            s.new(bad)
    tl = next(m for m in proj.pool_items() if m.kind == "timeline")
    with pytest.raises(EditError, match="Only media files"):
        s.add("Stock", [tl], proj.rate)
    with pytest.raises(EditError, match="no power bin called Nope"):
        s.add("Nope", [proj.media["m1"]], proj.rate)
    assert s.add("Stock", [tl, proj.media["m3"]], proj.rate) == 1  # the timeline is left out, the file goes in
    assert s.new_name() == "Power Bin 1"
    s.new("Power Bin 1")
    assert s.new_name() == "Power Bin 2"


def test_remove_rename_delete_keep_the_files(proj, media):
    s = powerbins.Store()
    s.new("Stock")
    s.add("Stock", [proj.media["m1"], proj.media["m2"]], proj.rate)
    s.remove("Stock", [powerbins.item_id(proj.media["m1"].path)])
    assert [m.name for m in s.items("Stock", 25)] == ["red.mp4"]
    assert s.rename("Stock", "Library") == "Library"
    with pytest.raises(EditError, match="called library already"):
        s.new("library")
    assert s.rename("Library", "LIBRARY") == "LIBRARY"            # its own name in another case is fine
    s.delete("LIBRARY")
    assert s.names() == []
    assert media["red"].exists() and media["bands"].exists()       # the files stay
    with pytest.raises(EditError):
        s.delete("LIBRARY")


def test_a_damaged_file_is_no_power_bins(own_data):
    (own_data / "powerbins.json").write_text("{ not json", encoding="utf-8")
    assert powerbins.Store().names() == []
    (own_data / "powerbins.json").write_text('{"bins": [{"name": ""}, {"name": "Ok", "items": [{"x": 1}]}]}',
                                             encoding="utf-8")
    s = powerbins.Store()
    assert s.names() == ["Ok"] and s.items("Ok", 25) == []
    s.new("Next")                                                 # and writing works again
    assert s.names() == ["Ok", "Next"]
    assert not (own_data / "powerbins.json.part").exists()
