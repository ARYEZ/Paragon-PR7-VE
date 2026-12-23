"""Pre-roll / Post-roll (0.460.0, Resolve's User > Editing): Play Around Current Frame / Clip start the pre_roll
setting's seconds before and stop the post_roll's after; 2 s each by default; kept within 0..ROLL_LONGEST."""
import pytest

from pr7ve import settings
from pr7ve.main_window import MainWindow


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.answers["unsaved"] = "discard"
    w.import_media([str(media["bands"])])
    w.append_media("m1")
    qapp.processEvents()
    yield w
    w.close()


def test_play_around_uses_the_rolls(win, monkeypatch):
    asked = []
    monkeypatch.setattr(win.player, "play_range", lambda a, b, **kw: asked.append((a, b)))
    rate = round(win.project.rate)
    win.seek(60)
    win.play_around()
    assert asked[-1] == (60 - 2 * rate, min(win._side_length() - 1, 60 + 2 * rate))
    settings.set("pre_roll", 1.0)
    settings.set("post_roll", 0.5)
    win.play_around()
    assert asked[-1] == (60 - rate, 60 + round(0.5 * rate))
    settings.set("pre_roll", 99)
    assert win.roll("pre") == win.ROLL_LONGEST
