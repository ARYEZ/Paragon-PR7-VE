"""The media pool's bins (0.290.0): New Bin, Create Bin With Selected Clips, Move to Bin, Rename (items and smart-bin
rules follow) and Delete Bin (items back to MASTER, never deleted), each one Undo step, saved with the project; the
pool's bins row and right-click menus."""
import pytest

from pr7ve import bins, smartbins
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError, Project


@pytest.fixture
def win(qapp, media, tmp_path):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["bands"]), str(media["red"]), str(media["blue"])])   # m1 m2 m3
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def choose(win, ids):
    sm = win.pool.view.selectionModel()
    sm.clearSelection()
    for n, m in enumerate(win.pool.model.items):
        if m.id in ids:
            sm.select(win.pool.model.index(n), sm.SelectionFlag.Select)


def shown(win):
    return [m.id for m in win.pool.model.items]


def keys(win):
    return [k.property("bin_name") for k in win.pool.bin_keys if k.objectName() == "bin"]


def test_engine_rules(win):
    p = win.project
    assert bins.new_name(p) == "Bin 1"
    assert bins.add(p, "  Interviews ") == "Interviews" and bins.new_name(p) == "Bin 1"
    for bad, why in (("", "needs a name"), ("interviews", "already"), ("Master", "shows everything"),
                     ("x" * 41, "at most")):
        with pytest.raises(EditError, match=why):
            bins.add(p, bad)
    assert bins.move(p, ["m1", "m2", "nope"], "Interviews") == 2
    smartbins.add(p, {"name": "Talk", "rules": [{"field": "bin", "op": "is", "value": "Interviews"}]})
    assert bins.rename(p, "Interviews", "Talking Heads") == "Talking Heads"
    assert p.media["m1"].bin == "Talking Heads" and p.smart_bins[0]["rules"][0]["value"] == "Talking Heads"
    assert [m.id for m in smartbins.items(p, p.smart_bins[0])] == ["m1", "m2"]
    with pytest.raises(EditError, match="already"):
        bins.add(p, "talk")                                          # a smart bin's name
    for f, why in ((lambda: bins.rename(p, "MASTER", "All"), "keeps its name"),
                   (lambda: bins.remove(p, "MASTER"), "can't be deleted"),
                   (lambda: bins.remove(p, "Ghost"), "no bin"),
                   (lambda: bins.with_clips(p, ["nope"], "B"), "choose clips")):
        with pytest.raises(EditError, match=why):
            f()
    assert bins.remove(p, "Talking Heads") == 2 and p.media["m1"].bin == "MASTER" and "m1" in p.media
    q = Project.from_dict(p.to_dict())                              # saved: bins and where each item is
    bins.with_clips(q, ["m3"], "B-roll")
    r = Project.from_dict(q.to_dict())
    assert r.bins == ["MASTER", "B-roll"] and r.media["m3"].bin == "B-roll"


def test_window_new_move_rename_delete(win):
    assert win.acts["newbin"].shortcut().toString() == "Ctrl+Shift+N"
    win.answers["bin_name"] = None
    win.acts["newbin"].trigger()                                    # cancelled
    assert win.project.bins == ["MASTER"]
    steps = len(win.history.undo_stack)
    win.answers["bin_name"] = lambda default: (default == "Bin 1") and "Music"
    win.acts["newbin"].trigger()
    assert win.project.bins == ["MASTER", "Music"] and win.pool.bin == "Music" and shown(win) == []
    assert keys(win) == ["MASTER", "Music"] and len(win.history.undo_stack) == steps + 1
    win.pool.show_bin("MASTER")
    choose(win, {"m2"})
    win.answers["pool_menu"] = lambda info: info["bins"] == ["Music"] and ("bin", "Music")
    win.proxy.pool_menu(None)
    assert win.project.media["m2"].bin == "Music" and shown(win) == ["m1", "m2", "m3", "t1"]   # MASTER shows all
    win.pool.show_bin("Music")
    assert shown(win) == ["m2"]
    win.answers["bin_name"] = lambda old: (old == "Music") and "Score"
    win.answers["bin_menu"] = lambda info: (info["name"], info["master"]) == ("Music", False) and "rename"
    win.bin_menu("Music", None)
    assert win.pool.bin == "Score" and shown(win) == ["m2"] and keys(win) == ["MASTER", "Score"]
    win.undo()
    assert win.project.bins == ["MASTER", "Music"]
    win.redo()
    win.delete_bin("Score")
    assert win.project.bins == ["MASTER"] and win.pool.bin == "MASTER" and win.project.media["m2"].bin == "MASTER"
    win.delete_bin("MASTER")
    assert "MASTER can't be" in win.said[-1][1]


def test_bin_with_selected_clips(win):
    choose(win, {"m1", "m3"})
    got = {}
    win.answers["bin_name"] = lambda default: default
    win.answers["pool_menu"] = lambda info: got.update(info) or "binwith"
    win.proxy.pool_menu(None)
    p = win.project
    assert p.bins == ["MASTER", "Bin 1"] and win.pool.bin == "Bin 1" and shown(win) == ["m1", "m3"]
    assert p.media["m2"].bin == "MASTER" and got["bins"] == []
    win.answers["bin_name"] = lambda default: "bin 1"               # taken: said, nothing made
    choose(win, {"m1"})
    win.proxy.pool_menu(None)
    assert win.project.bins == ["MASTER", "Bin 1"] and "already" in win.said[-1][1]
