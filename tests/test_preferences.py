"""Preferences (0.387.0, Resolve's Ctrl+,): the window shows the settings as they are, and what it changes reaches the
same places as the menus (the menu ticks, the player, the saved settings); an unchanged or cancelled window changes
nothing; the real dialog opens with every value in place."""
from test_window import win  # noqa: F401  (fixture)

from pr7ve import settings
from pr7ve.prefs_dialog import PreferencesDialog


def test_changes_go_where_the_menus_send_them(win, tmp_path):
    now = win.preferences_now()
    assert set(now) == {"hw_decode", "proxy_handling", "proxy_folder", "record_folder", "audio_scrub", "loop_jog",
                        "ripple_markers", "record_punch", "whisper_model", "pre_roll", "post_roll"}
    want = {**now, "audio_scrub": not now["audio_scrub"], "ripple_markers": not now["ripple_markers"],
            "loop_jog": not now["loop_jog"], "pre_roll": 0.5, "post_roll": 4.0,
            "record_punch": not now["record_punch"], "proxy_handling": "off", "proxy_folder": str(tmp_path / "px"),
            "record_folder": str(tmp_path / "rec"), "whisper_model": "tiny"}
    win.answers["preferences"] = lambda payload: want
    changed = win.preferences()
    assert changed["proxy_handling"] == "off" and "hw_decode" not in changed
    assert win.player.scrub == want["audio_scrub"] and win.acts["scrub"].isChecked() == want["audio_scrub"]
    assert win.acts["ripplemarkers"].isChecked() == want["ripple_markers"]
    assert win.roll("pre") == 0.5 and win.roll("post") == 4.0
    assert win.player.loop_jog == want["loop_jog"] and win.acts["loopjog"].isChecked() == want["loop_jog"]
    assert win.acts["recordpunch"].isChecked() == want["record_punch"]
    assert win.proxy.mode == "off" and win.proxy_acts["off"].isChecked()
    assert settings.get("proxy_folder", "") == want["proxy_folder"]
    assert settings.get("record_folder", "") == want["record_folder"]
    assert settings.get("whisper_model", "") == "tiny"
    assert win.preferences_now() == want


def test_unchanged_or_cancelled_changes_nothing(win):
    now = win.preferences_now()
    win.answers["preferences"] = lambda payload: dict(payload)
    assert win.preferences() == {}
    win.answers["preferences"] = lambda payload: None
    assert win.preferences() is None
    assert win.preferences_now() == now


def test_the_dialog_shows_and_returns_the_values(win):
    now = {**win.preferences_now(), "proxy_folder": "/a/b", "whisper_model": "base", "audio_scrub": True}
    d = PreferencesDialog(win, now)
    assert d.values() == now
    d.ripple.setChecked(not now["ripple_markers"])
    assert d.values()["ripple_markers"] == (not now["ripple_markers"])
    d.deleteLater()
