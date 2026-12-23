"""The Effects library's FAVORITES (Resolve's): tiles from any tab added in order, removed again, kept in the settings
for the next start, and a favourite drags and double-clicks like the same tile in its own tab."""
from pr7ve import effects
from test_window import win  # noqa: F401  (the window fixture)


def test_favorites_collect_tiles_from_every_tab(win):  # noqa: F811
    lib = win.effects
    lib.show_tab(effects.FAVORITES)
    assert lib.shown() == []
    for kind in ("fx.glow", "dissolve", "lower_left"):
        lib.toggle_favorite(kind)
    assert lib.shown() == ["fx.glow", "dissolve", "lower_left"]
    assert effects.favorites() == ["fx.glow", "dissolve", "lower_left"]          # kept in the settings
    assert lib.model.favorites == {"fx.glow", "dissolve", "lower_left"}
    lib.toggle_favorite("dissolve")
    assert lib.shown() == ["fx.glow", "lower_left"]
    from pr7ve.timeline_view import FX_MIME
    assert lib.mime("fx.glow").hasFormat(FX_MIME)
    seen = []
    lib.effect.connect(seen.append)
    lib.activate("fx.glow")
    assert seen == ["glow"]


def test_unknown_kinds_are_dropped(win):  # noqa: F811
    from pr7ve import settings
    settings.set("effect_favorites", ["fx.glow", "fx.gone_in_a_later_version"])
    assert effects.favorites() == ["fx.glow"]
