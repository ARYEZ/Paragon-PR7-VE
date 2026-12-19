"""Resolve's other Play Around / To commands (0.327.0), played for real by the player thread: Play to Out runs from
the playhead and stops on the Out; Play Around Current Clip and Play Around Current Selection play the clip / the
chosen clips with the pre- and post-roll, then put the playhead back."""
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
    w.append_media("m1")
    w.PRE_ROLL = w.POST_ROLL = 0.2                           # five frames each side at 25 fps
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def shown(win):
    seen = []
    win.player.shown.connect(lambda _img, pos: seen.append(pos))
    return seen


def video(win):
    return sorted(win.project.track("v1").clips, key=lambda c: c.start)


def test_play_to_out(qapp, win):
    win.seek(20)
    win.acts["playtoout"].trigger()
    assert "Mark an Out" in win.said[-1][1]
    win.marks[:] = [None, 30]
    seen = shown(win)
    win.acts["playtoout"].trigger()
    wait(lambda: not win.player.playing, 10)
    assert seen and min(seen) >= 20 and max(seen) == 30
    assert win.player.position == 30
    win.seek(40)                                             # past the Out: nothing to play
    win.acts["playtoout"].trigger()
    assert not win.player.playing and "after the playhead" in win.said[-1][1]


def test_play_around_current_clip(qapp, win):
    second = video(win)[1]
    here = second.start + 10
    win.seek(here)
    seen = shown(win)
    win.acts["playaroundclip"].trigger()
    wait(lambda: not win.player.playing, 20)
    played = seen[:-1]
    assert min(played) == second.start - 5
    assert max(played) == min(second.end - 1 + 5, win.project.length - 1)
    assert win.player.position == here and seen[-1] == here


def test_play_around_current_selection(qapp, win):
    first = video(win)[0]
    win.seek(first.end + 20)
    win.tl.selected = set()
    win.acts["playaroundselection"].trigger()
    assert "Choose" in win.said[-1][1]
    win.tl.selected = {first.id}
    seen = shown(win)
    win.acts["playaroundselection"].trigger()
    wait(lambda: not win.player.playing, 20)
    played = seen[:-1]
    assert min(played) == 0 and max(played) == first.end - 1 + 5
    assert win.player.position == first.end + 20
