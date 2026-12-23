"""Hold keyframes (0.450.0, Resolve's static keys): the value stays until the next key, then jumps, both in our
numbers and in what MLT plays (a red box held at the left, then at the right); the menu offers Hold, transitions don't."""
from conftest import band, close_to
from test_keys import RED, proj, px  # noqa: F401  (the fixture)

from pr7ve import keys, transitions


def test_hold_numbers():
    assert keys.eased(0.0, "hold") == 0.0 and keys.eased(0.99, "hold") == 0.0 and keys.eased(1.0, "hold") == 1.0
    assert "hold" in keys.KEY_EASES and "hold" not in transitions.EASES and "hold" not in keys.EASES


def test_hold_key_plays_still_then_jumps(eng, proj):  # noqa: F811
    c = proj.red
    proj.set_props([c.id], zoom=0.25)                          # an 80 x 45 red box
    proj.toggle_key(c.id, "x", 0)
    proj.set_value([c.id], "x", -100.0, 0)
    proj.set_value([c.id], "x", 100.0, 40)
    proj.set_key_ease(c.id, "x", 0, "hold")
    assert keys.value_at(c, "x", 39) == -100.0 and keys.value_at(c, "x", 40) == 100.0
    for n in (0, 20, 39):                                      # held at the left the whole way
        assert close_to(px(eng, proj, n, 60), RED) and close_to(px(eng, proj, n, 160), band(n))
    assert close_to(px(eng, proj, 40, 260), RED) and not close_to(px(eng, proj, 40, 60), RED)

