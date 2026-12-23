"""Workspace > Layout Presets (0.426.0), as Resolve's: the panels' sizes saved under a name, loaded back (and kept as
the current layout), replaced by a later save of the same name, deleted; bad saved entries are ignored."""
import json

from pr7ve import settings, uilayout
from pr7ve.main_window import MainWindow


def test_presets_rules():
    text = uilayout.save_preset("", "Grading", [300, 900, 300], [500, 400])
    text = uilayout.save_preset(text, "editing", [250, 1000, 250], [600, 300])
    text = uilayout.save_preset(text, "GRADING", [400, 800, 300], [450, 450])     # same name, other case: replaced
    found = uilayout.presets(text)
    assert list(found) == ["editing", "GRADING"] and found["GRADING"]["top"] == [400, 800, 300]
    assert list(uilayout.presets(uilayout.delete_preset(text, "editing"))) == ["GRADING"]
    broken = json.dumps({"x": {"top": [1, 2]}, "": {"top": [1, 2, 3], "main": [1, 2]}, "ok": json.loads(
        uilayout.dump([1, 2, 3], [4, 5]))})
    assert list(uilayout.presets(broken)) == ["ok"] and uilayout.presets("nonsense") == {}
    assert uilayout.name_problem("  ") and uilayout.name_problem("x" * 41) and uilayout.name_problem("Mine") is None


def test_save_load_delete_in_the_window(qapp):
    w = MainWindow(audio=False)
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append(text)
    w.resize(1600, 1000)
    w.show()
    qapp.processEvents()
    w.edit_top.setSizes([400, 700, 400])
    qapp.processEvents()
    saved = w.edit_top.sizes()
    w.answers["layout_name"] = "Wide pool"
    w.save_layout_preset()
    w.reset_layout()
    qapp.processEvents()
    assert w.edit_top.sizes() != saved
    loads = w._fill_layouts()
    assert [a.text() for a in loads] == ["Wide pool"]
    loads[0].trigger()
    qapp.processEvents()
    assert w.edit_top.sizes() == saved
    assert uilayout.normal(settings.get("edit_layout", ""))["top"] == saved      # the current layout now
    w.save_layout_preset("")
    assert w.said and "name" in w.said[-1]
    w.delete_layout_preset("Wide pool")
    assert w._fill_layouts() == []
    w.answers["unsaved"] = "discard"
    w.close()
