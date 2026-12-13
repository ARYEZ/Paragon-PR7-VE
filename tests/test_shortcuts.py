"""Keyboard Customization: the user's keys over Resolve's, one command per key, remembered, reset."""
import pytest

from pr7ve import settings, shortcuts


def test_change_moves_a_key_and_keeps_only_differences():
    defaults = {"redo": ["Ctrl+Shift+Z"], "selectback": ["Ctrl+Y"], "copy": ["Ctrl+C"]}
    custom = shortcuts.change(defaults, {}, "redo", ["Ctrl+Shift+Z", "ctrl+y"])
    assert custom == {"redo": ["Ctrl+Shift+Z", "ctrl+y"], "selectback": []}
    assert shortcuts.taken_by(shortcuts.effective(defaults, custom), "Ctrl+Y") == "redo"
    back = shortcuts.change(defaults, custom, "redo", ["Ctrl+Shift+Z"])
    assert back == {"selectback": []}                       # redo is its default again: not stored
    assert shortcuts.load(shortcuts.dump(back)) == back
    assert shortcuts.load("nonsense") == {} and shortcuts.load('{"a": 3}') == {}
    with pytest.raises(KeyError):
        shortcuts.change(defaults, {}, "nothing", ["X"])


@pytest.fixture
def win(qapp):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w.answers["unsaved"] = "discard"
    w._autosave.stop()
    yield w
    w.close()


def test_window_assigns_asks_and_resets(win, qapp):
    assert win.acts["selectbackward"].shortcut().toString() == "Ctrl+Y"
    win.answers["shortcut_taken"] = False                   # "no": nothing changes
    assert not win.set_shortcut("redo", ["Ctrl+Shift+Z", "Ctrl+Y"])
    assert win.acts["selectbackward"].shortcut().toString() == "Ctrl+Y"
    asked = []
    win.answers["shortcut_taken"] = lambda payload: asked.append(payload) or True
    assert win.set_shortcut("redo", ["Ctrl+Shift+Z", "Ctrl+Y"])
    assert asked[0][0] == "Ctrl+Y"
    assert [s.toString() for s in win.acts["redo"].shortcuts()] == ["Ctrl+Shift+Z", "Ctrl+Y"]
    assert win.acts["selectbackward"].shortcuts() == []

    from pr7ve.main_window import MainWindow                # a new window starts with the user's keys
    w2 = MainWindow(audio=False)
    w2._autosave.stop()
    try:
        assert [s.toString() for s in w2.acts["redo"].shortcuts()] == ["Ctrl+Shift+Z", "Ctrl+Y"]
        assert w2.default_keys["selectbackward"] == ["Ctrl+Y"]  # Resolve's keys stay the defaults
    finally:
        w2.close()

    seen = {}                                               # still never one key on two commands
    for k, a in win.acts.items():
        for s in a.shortcuts():
            assert s.toString() not in seen, (k, seen.get(s.toString()))
            seen[s.toString()] = k

    win.reset_shortcuts("selectbackward")                       # its default comes back, taken from redo
    assert win.acts["selectbackward"].shortcut().toString() == "Ctrl+Y"
    assert [s.toString() for s in win.acts["redo"].shortcuts()] == ["Ctrl+Shift+Z"]
    win.set_shortcut("copy", [])
    win.reset_shortcuts()
    assert settings.get("shortcuts") == "{}" and win.acts["copy"].shortcut().toString() == "Ctrl+C"


def test_dialog_lists_searches_and_assigns(win, qapp):
    from PySide6.QtGui import QKeySequence
    from pr7ve.keyboard_dialog import KeyboardDialog
    paths = {k: (path, name) for k, path, name in win.commands()}
    assert paths["copy"][0] == "Edit" and "tcnum0" not in paths   # nameless number-pad keys aren't listed
    d = KeyboardDialog(win)
    d.search.setText("Find in Media Pool")
    assert [r[0] for r in d.rows] == ["findinpool"]
    d.table.selectRow(0)
    d.key.setKeySequence(QKeySequence("Ctrl+Alt+P"))
    d.assign_key()
    assert [s.toString() for s in win.acts["findinpool"].shortcuts()] == ["Alt+F", "Ctrl+Alt+P"]
    d.table.selectRow(0)
    d.clear.click()
    assert win.acts["findinpool"].shortcuts() == []
    d.reset_all.click()
    assert win.acts["findinpool"].shortcut().toString() == "Alt+F"
    d.close()
