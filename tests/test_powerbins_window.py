"""Power bins in the real window (offscreen): File > New Power Bin, Add to Power Bin (the File menu and the pool's
right-click submenu), the dashed button, a second project seeing the same bin, a double-click / F10 / a drop importing
the file once and editing it in, remove / rename / delete from the button's menu, and power bins kept out of Undo and
out of the project file."""
import pytest

from pr7ve import powerbins
from pr7ve.main_window import MainWindow


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"                     # New Project: leave this one unsaved
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["bands"]), str(media["red"]), str(media["blue"])])
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def shown(win):
    return [m.name for m in win.pool.model.items]


def power_keys(win):
    return {b.property("power_name"): b for b in win.pool.bin_keys if b.objectName() == "powerbin"}


def choose(win, *names):
    sm = win.pool.view.selectionModel()
    sm.clearSelection()
    for r, m in enumerate(win.pool.model.items):
        if m.name in names:
            sm.select(win.pool.model.index(r), sm.SelectionFlag.Select)


def files(win):
    return [m.name for m in win.project.files()]


def test_make_fill_and_use_in_another_project(win, qapp, media):
    win.answers["power_bin_name"] = lambda start: start if start == "Power Bin 1" else None
    win.acts["newpowerbin"].trigger()
    assert powerbins.Store().names() == ["Power Bin 1"]
    assert win.pool.power == "Power Bin 1" and shown(win) == []               # shown, empty
    assert power_keys(win)["Power Bin 1"].isChecked()

    win.pool.show_bin("MASTER")
    choose(win, "bands.mp4", "red.mp4", "Timeline 1")
    win.acts["addtopowerbin"].trigger()                                       # one power bin: no question
    assert [i["name"] for i in powerbins.Store().find("Power Bin 1")["items"]] == ["bands.mp4", "red.mp4"]
    assert "2 ADDED TO POWER BIN 1" in win.status_left.text()
    undo_steps = len(win.history.undo_stack)
    assert "Power Bin 1" not in str(win.project.to_dict())                    # not in the project, not in Undo

    win.answers["power_bin_name"] = "Stock"
    win.acts["newpowerbin"].trigger()
    win.pool.show_bin("MASTER")
    choose(win, "blue.mp4")
    win.answers["pool_menu"] = ("power", "Stock")                            # right-click > ADD TO POWER BIN > STOCK
    win.proxy.pool_menu(None)
    assert [m.name for m in powerbins.Store().items("Stock", 25)] == ["blue.mp4"]
    assert len(win.history.undo_stack) == undo_steps

    win.new_project()                                                        # another project: the same power bins
    qapp.processEvents()
    assert files(win) == [] and list(power_keys(win)) == ["Power Bin 1", "Stock"]
    power_keys(win)["Power Bin 1"].click()
    assert shown(win) == ["bands.mp4", "red.mp4"]
    assert win.pool.model.items[0].frames == 100
    assert win.analyser.thumbs[win.pool.model.items[0].id].isNull() is False  # its thumbnail was read

    choose(win, "red.mp4")
    win.acts["append"].trigger()                                              # red.mp4: imported, then appended
    assert files(win) == ["red.mp4"]
    clips = [c for t in win.project.tracks for c in t.clips]
    assert {win.project.media[c.media].name for c in clips} == {"red.mp4"} and clips[0].start == 0
    assert win.pool.power == "Power Bin 1"                                   # still showing the power bin
    choose(win, "red.mp4")
    win.acts["append"].trigger()                                              # again: not imported twice
    assert files(win) == ["red.mp4"]
    assert max(c.start for t in win.project.tracks for c in t.clips) == 60    # appended after the first

    choose(win, "bands.mp4")
    win.seek(0)
    win.acts["overwriteclip"].trigger()                                       # F10 with a power bin item
    assert files(win) == ["red.mp4", "bands.mp4"]
    assert win.project.tracks[0].clips[0].media == win.project.files()[1].id


def test_a_drop_from_a_power_bin(win, media):
    s = powerbins.Store()
    s.new("Stock")
    s.add("Stock", [win.project.files()[2]], win.project.rate)              # blue.mp4
    pid = powerbins.item_id(str(media["blue"]))
    win.new_project()
    assert win.tl.outside(pid).name == "blue.mp4"                           # the drop box knows its length
    assert win.tl.outside("m1") is None
    mid = win.tl.take(pid)                                                   # the drop imports it ...
    assert win.project.media[mid].name == "blue.mp4"
    assert win.tl.take(pid) == mid                                           # ... once
    assert win.tl.take("m1") == "m1"


def test_menus_remove_rename_delete(win, media):
    s = powerbins.Store()
    s.new("Stock")
    s.add("Stock", win.project.files()[:2], win.project.rate)
    win.pool.refresh()
    power_keys(win)["Stock"].click()
    choose(win, "bands.mp4")
    win.answers["power_item_menu"] = "remove"
    win.proxy.pool_menu(None)                                                # right-click on a power bin's item
    assert shown(win) == ["red.mp4"] and media["bands"].exists()

    win.answers["power_bin_menu"] = "rename"
    win.answers["power_bin_name"] = "  "
    win.pool.power_menu.emit("Stock", None)
    assert ("info", "A power bin needs a name.") in win.said and s.names() == ["Stock"]
    win.answers["power_bin_name"] = "Library"
    win.pool.power_menu.emit("Stock", None)
    assert s.names() == ["Library"] and list(power_keys(win)) == ["Library"] and win.pool.power == "Library"

    win.answers["power_bin_menu"] = "delete"
    win.answers["power_bin_delete"] = False
    win.pool.power_menu.emit("Library", None)
    assert s.names() == ["Library"]
    win.answers["power_bin_delete"] = True
    win.pool.power_menu.emit("Library", None)
    assert s.names() == [] and power_keys(win) == {} and win.pool.bin == "MASTER" and win.pool.power is None
    assert media["red"].exists() and files(win) == ["bands.mp4", "red.mp4", "blue.mp4"]


def test_a_file_gone_from_disk(win, media, tmp_path):
    lost = tmp_path / "lost.mp4"
    lost.write_bytes(media["red"].read_bytes())
    win.import_media([str(lost)])
    s = powerbins.Store()
    s.new("Stock")
    s.add("Stock", [m for m in win.project.files() if m.name == "lost.mp4"], win.project.rate)
    win.new_project()
    lost.unlink()
    win.pool.show_power("Stock")
    win.pool.view.doubleClicked.emit(win.pool.model.index(0))
    assert files(win) == [] and any("can't find lost.mp4" in t for _k, t in win.said)
    win.acts["addtopowerbin"].trigger()                                       # nothing chosen from the project
    assert ("info", "Choose media files in the media pool first.") in win.said
