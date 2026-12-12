"""Play In to Out (Alt+/) and Play Around Current Frame (/), as in Resolve, played for real by the player thread:
the frames shown stay inside the range, In to Out stops on the Out (or loops with Loop on), Play Around goes back to
where the playhead was."""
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


def test_play_in_to_out_stops_on_the_out(qapp, win):
    win.acts["playinout"].trigger()
    assert "Mark an In and an Out" in win.said[-1][1]
    assert win.acts["playinout"].shortcut().toString() == "Alt+/"
    win.marks[:] = [10, 18]
    seen = shown(win)
    win.acts["playinout"].trigger()
    assert win.player.playing
    wait(lambda: not win.player.playing, 10)
    assert seen and min(seen) >= 10 and max(seen) == 18
    assert win.player.position == 18


def test_play_in_to_out_loops_with_loop_on(qapp, win):
    win.marks[:] = [30, 34]
    win.acts["loop"].trigger()
    seen = shown(win)
    win.acts["playinout"].trigger()
    wait(lambda: seen.count(30) >= 2, 10)                    # came round to the In again
    win.player.stop()
    assert min(seen) >= 30 and max(seen) <= 34


def test_play_around_goes_back(qapp, win):
    win.PRE_ROLL = win.POST_ROLL = 0.2                       # five frames each side at 25 fps
    win.seek(50)
    seen = shown(win)
    assert win.acts["playaround"].shortcut().toString() == "/"
    win.acts["playaround"].trigger()
    wait(lambda: not win.player.playing, 10)
    played = seen[:-1]                                       # the last one shown is the playhead put back
    rate = win.project.rate
    assert min(played) == 50 - round(0.2 * rate) and max(played) == 50 + round(0.2 * rate)
    assert win.player.position == 50 and seen[-1] == 50       # back where it was
    win.player.play(1.0)                                     # a plain play afterwards runs past the old range
    wait(lambda: win.player.position > 70, 10)
    win.player.stop()


def test_a_slow_machine_still_ends_on_the_out(qapp, win):
    """Frames slower than their time (a busy machine: the player drops frames, never slows) still end a range on its
    Out frame, not on whatever frame came last before the clock passed it."""
    import time
    real = win.player.producer.frame

    def slow(*a, **k):
        time.sleep(0.1)                                      # 2.5 frames' time at 25 fps
        return real(*a, **k)
    win.player.producer.frame = slow
    win.player.loop = False
    win.marks[:] = [10, 19]
    seen = shown(win)
    win.acts["playinout"].trigger()
    wait(lambda: not win.player.playing, 10)
    assert seen and max(seen) == 19 and len(seen) < 10       # frames were dropped, the Out was shown
    assert win.player.position == 19
