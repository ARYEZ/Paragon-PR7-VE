"""Saved render presets (Resolve's "Save As New Preset" on the DELIVER page): kept in the settings, shared by every
project, applied exactly, and never allowed to shadow PR7-VE's own presets."""
import json

import pytest

from pr7ve import deliver, settings
from pr7ve.deliver import PRESETS, Settings


def test_values_round_trip_and_bad_entries_dropped():
    s = Settings(format="mov", width=1280, height=720, quality=12, chapters=True, individual=True, handles=12)
    vals = deliver.preset_values(s)
    raw = json.dumps({"Mine": vals, "Broken": {"format": "nope"}, "Odd": 3, "Extra": dict(vals, junk=1)})
    user = deliver.user_presets(raw)
    assert set(user) == {"Mine", "Extra"} and "junk" not in user["Extra"]
    out = deliver.apply_preset(Settings(name="Keep me", folder="/x"), "Mine", user)
    assert (out.format, out.width, out.height, out.quality, out.handles) == ("mov", 1280, 720, 12, 12)
    assert out.name == "Keep me" and out.folder == "/x"            # where and what it's called stay the user's
    assert deliver.preset_of(out, user) == "Mine"
    assert deliver.user_presets("not json") == {} and deliver.user_presets("") == {}


def test_name_problems():
    builtin = next(iter(PRESETS))
    assert deliver.preset_name_problem("  ", {})
    assert deliver.preset_name_problem(builtin.lower(), {})
    assert deliver.preset_name_problem("custom", {})
    assert deliver.preset_name_problem("mine", {"Mine": {}})
    assert deliver.preset_name_problem("Mine", {"Mine": {}}, replacing="Mine") is None
    assert deliver.preset_name_problem("Fresh", {"Mine": {}}) is None


@pytest.fixture
def win(qapp):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w._autosave.stop()
    yield w
    w.close()


def test_page_saves_updates_renames_and_deletes(win):
    page = win.deliver
    page._set(width=1280, height=720, quality=30)
    win.answers["render_preset_name"] = "Client review"
    page.save_preset()
    stored = json.loads(settings.get("render_presets", "{}"))
    assert stored["Client review"]["width"] == 1280
    key = page.preset_keys["Client review"]
    assert key.objectName() == "userpreset" and key.isChecked()    # the settings shown are that preset now
    assert list(page.preset_keys)[-1] == "CUSTOM"

    page.use_preset(next(iter(PRESETS)))
    assert not page.preset_keys["Client review"].isChecked()
    page.use_preset("Client review")
    assert (page.settings.width, page.settings.quality) == (1280, 30)

    win.answers["render_preset_name"] = next(iter(PRESETS))           # a built-in's name is refused
    page.save_preset()
    assert win.said and win.said[-1][0] == "warning"

    page._set(quality=12)
    win.answers["render_preset_menu"] = "update"
    page.preset_menu("Client review")
    assert json.loads(settings.get("render_presets"))["Client review"]["quality"] == 12

    win.answers["render_preset_menu"] = "rename"
    win.answers["render_preset_name"] = "Final"
    page.preset_menu("Client review")
    assert list(json.loads(settings.get("render_presets"))) == ["Final"]
    assert "Final" in page.preset_keys and "Client review" not in page.preset_keys

    win.answers["render_preset_menu"] = "delete"
    page.preset_menu("Final")
    assert json.loads(settings.get("render_presets")) == {}
    assert "Final" not in page.preset_keys and page.preset_keys["CUSTOM"].isChecked()
