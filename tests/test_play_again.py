"""Resolve's Play Again (Alt+L, 0.293.0), played for real by the player thread: back to where the last playback
started and the same way again (speed, In to Out range); going faster with L isn't a new start; nothing played yet
= a plain play."""
import pytest
from conftest import wait

from pr7ve.main_window import MainWindow


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["bands"])])
    w.append_media("m1")
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def shown(win):
    seen = []
    win.player.shown.connect(lambda _img, pos: seen.append(pos))
    return seen


def test_plays_again_from_the_same_start(qapp, win):
    assert win.acts["playagain"].shortcut().toString() == "Alt+L"
    win.seek(20)
    win.player.play(1.0)
    wait(lambda: win.player.position > 30, 10)
    win.player.stop()
    stopped = win.player.position
    assert stopped > 30
    seen = shown(win)
    win.acts["playagain"].trigger()
    assert win.player.playing and win.player.speed == 1.0
    wait(lambda: len(seen) >= 3, 10)
    win.player.stop()
    assert seen[0] == 20 and min(seen) == 20                 # from the old start, not where it stopped


def test_keeps_the_start_when_going_faster(qapp, win):
    win.seek(10)
    win.jkl(1)
    wait(lambda: win.player.position > 12, 10)
    win.jkl(1)                                               # L again: twice as fast, the same playback
    assert win.player.speed == 2.0
    wait(lambda: win.player.position > 30, 10)
    win.player.stop()
    win.play_again()
    assert win.player.speed == 2.0 and win.player.started[0] == 10
    win.player.stop()
    assert win.player.position < 40


def test_again_over_the_same_range(qapp, win):
    win.marks[:] = [40, 46]
    win.acts["playinout"].trigger()
    wait(lambda: not win.player.playing, 10)
    assert win.player.position == 46
    seen = shown(win)
    win.play_again()
    wait(lambda: not win.player.playing, 10)
    assert min(seen) == 40 and max(seen) == 46               # In to Out again, stopping on the Out


def test_nothing_played_yet_plays(qapp, win):
    win.seek(5)
    win.play_again()
    assert win.player.playing and win.player.started[0] == 5
