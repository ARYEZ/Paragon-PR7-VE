"""Smart bins in the real window (offscreen): the dialog (rows follow their field, + / −, the live count, CREATE held
back on a problem), File > New / Edit / Delete Smart Bin, the pool showing what matches and following edits at once,
the outlined button with its rules as a tooltip, the button's right-click menu, and Undo putting the row back."""
import pytest
from PySide6.QtWidgets import QDialogButtonBox

from pr7ve.main_window import MainWindow
from pr7ve.smartbin_dialog import SmartBinDialog


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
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


def buttons(win):
    return {b.property("bin_name"): b for b in win.pool.bin_keys}


def test_the_dialog(win, qapp):
    d = SmartBinDialog(win, win.project)
    assert d.name.text() == "Smart Bin 1" and len(d.rows) == 1 and not d.rows[0].remove.isEnabled()
    ok = d.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok)
    assert d.found.text() == "3 ITEMS MATCH NOW" and ok.isEnabled()              # type is video: the three files
    row = d.rows[0]
    row.field.setCurrentIndex(row.field.findData("name"))
    assert [row.op.itemData(i) for i in range(row.op.count())] == ["contains", "not_contains", "is", "starts", "ends"]
    assert row.text.isVisibleTo(d) and not row.choice.isVisibleTo(d)
    assert not ok.isEnabled() and "type what" in d.problem.text()               # nothing typed yet
    row.text.setText("red")
    assert d.found.text() == "1 ITEM MATCH NOW" and ok.isEnabled()
    d.add_row({"field": "duration", "op": "less", "value": 3.0})
    assert d.rows[1].text.text() == "3" and d.rows[0].remove.isEnabled()
    d.match.setCurrentIndex(d.match.findData("any"))
    assert d.found.text() == "3 ITEMS MATCH NOW"                                  # red, blue, Timeline 1
    d.rows[1].remove.click()
    assert len(d.rows) == 1 and d.value() == {"name": "Smart Bin 1", "match": "any",
                                              "rules": [{"field": "name", "op": "contains", "value": "red"}]}
    d.name.setText("master")
    assert not ok.isEnabled() and "already" in d.problem.text()
    d.close()


def test_new_edit_and_delete(win, qapp):
    win.answers["smart_bin"] = None                                             # cancelled
    win.acts["newsmartbin"].trigger()
    assert win.project.smart_bins == []
    win.acts["editsmartbin"].trigger()
    assert "smart bin" in win.said[-1][1]
    win.answers["smart_bin"] = {"name": "Unused", "match": "all",
                                "rules": [{"field": "usage", "op": "is", "value": "unused"},
                                          {"field": "type", "op": "is", "value": "video"}]}
    win.acts["newsmartbin"].trigger()
    qapp.processEvents()
    assert win.pool.bin == "Unused" and shown(win) == ["bands.mp4", "red.mp4", "blue.mp4"]
    b = buttons(win)["Unused"]
    assert b.objectName() == "smartbin" and b.text() == "UNUSED" and b.isChecked()
    assert b.toolTip() == "SMART BIN · Usage is not used and Type is video"
    win.append_media("m2")                                                       # red goes on the timeline
    assert shown(win) == ["bands.mp4", "blue.mp4"]
    win.answers["smart_bin"] = lambda sb: sb | {"name": "Spare"}                 # Edit sees the bin it changes
    win.acts["editsmartbin"].trigger()
    assert list(buttons(win)) == ["MASTER", "Spare"] and win.pool.bin == "Spare"
    win.answers["smart_bin_menu"] = "delete"                                     # the button's right-click menu
    win.pool.smart_menu.emit("Spare", None)
    assert win.project.smart_bins == [] and win.pool.bin == "MASTER" and list(buttons(win)) == ["MASTER"]
    assert shown(win)[:3] == ["bands.mp4", "red.mp4", "blue.mp4"]               # its media never moved
    win.acts["undo"].trigger()
    assert list(buttons(win)) == ["MASTER", "Spare"]
