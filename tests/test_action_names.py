"""Every menu action has its own name in `MainWindow.acts`: `_act` stores each under its name, so a second action
with the same name silently replaced the first (0.430.0's Scene Cut Detect hid 0.48.0's Detect Scene Cuts, whose
test then waited on a question box). Actions made again whenever a menu opens (recent projects, layout presets) are
made after the window is built, so they don't count here."""
from collections import Counter

from pr7ve import main_window
from pr7ve.main_window import MainWindow


def test_no_action_name_is_used_twice(qapp, monkeypatch):
    names = []
    real = main_window.MainWindow._act

    def counting(self, menu, text, slot, keys=None, key=None, checkable=False):
        if key:
            names.append(key)
        return real(self, menu, text, slot, keys, key, checkable)

    monkeypatch.setattr(main_window.MainWindow, "_act", counting)
    w = MainWindow(audio=False)
    w._autosave.stop()
    try:
        twice = sorted(n for n, k in Counter(names).items() if k > 1)
        assert twice == [], f"action names used twice: {twice}"
        assert len(names) > 300
    finally:
        w.answers["unsaved"] = "discard"
        w.close()
