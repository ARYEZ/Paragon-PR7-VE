"""Loop Jog (0.457.0, Resolve's): with Audio Scrubbing, a seek plays a short loop from the frame it lands on: the
sound of LOOP_FRAMES frames, faded at its ends, LOOP_REPEATS times; off, one frame's sound. Remembered."""
import numpy as np
import pytest

from pr7ve import settings
from pr7ve.main_window import MainWindow
from pr7ve.player import CHANNELS, Player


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


def scrubbed(win, frame):
    got = []
    win.player.scrubbed.connect(got.append)
    win.seek(frame)
    win.player.scrubbed.disconnect(got.append)
    return got[0] if got else b""


def test_loop_jog_plays_a_short_loop(win):
    win.set_audio_scrub(True)
    win.set_loop_jog(False)
    one = scrubbed(win, 20)
    assert one
    win.set_loop_jog(True)
    assert settings.get("loop_jog") == "1" and win.acts["loopjog"].isChecked()
    loop = np.frombuffer(scrubbed(win, 20), np.int16).reshape(-1, CHANNELS)
    frame = len(one) // 2 // CHANNELS
    turn = len(loop) // Player.LOOP_REPEATS
    assert abs(turn - Player.LOOP_FRAMES * frame) <= Player.LOOP_FRAMES * 2           # a few frames' worth a turn
    assert len(loop) == turn * Player.LOOP_REPEATS
    assert np.array_equal(loop[:turn], loop[turn:2 * turn])                           # the same turn again
    assert np.abs(loop[0]).max() == 0 and np.abs(loop[turn - 1]).max() == 0          # faded at its ends
    end = np.frombuffer(scrubbed(win, win.player.length - 1), np.int16)               # the last frame: one frame
    assert len(end) // CHANNELS // Player.LOOP_REPEATS <= frame + 2
    win.set_loop_jog(False)
    assert len(scrubbed(win, 20)) == len(one)
