"""Audio Scrubbing (Shift+S) in the real window (offscreen): with it on, a seek plays the sound of the frame it lands
on (one frame's worth, read from the real timeline), with it off moving the playhead is silent; redraws after an edit
never scrub, and the choice is remembered."""
import array

import pytest

from pr7ve import settings
from pr7ve.main_window import MainWindow
from pr7ve.player import CHANNELS, RATE


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w.show()
    w.import_media([str(media["bands"]), str(media["blue"])])   # m1 (440 Hz tone), m2 (no sound track)
    qapp.processEvents()
    heard = []
    w.player.scrubbed.connect(heard.append)
    w.heard = heard
    yield w
    w.player.stop()
    w.close()


def peak(pcm: bytes) -> int:
    return max((abs(v) for v in array.array("h", pcm)), default=0)


def key(win, seq):
    for a in win.acts.values():
        if a.shortcut().toString() == seq:
            a.trigger()
            return
    raise AssertionError(f"no action on {seq}")


def test_on_by_default_and_a_seek_plays_that_frames_sound(qapp, win):
    assert win.player.scrub and win.acts["scrub"].isChecked()       # Resolve starts with it on
    win.append_media("m1")
    win.heard.clear()
    win.seek(40)
    qapp.processEvents()
    assert len(win.heard) == 1
    pcm = win.heard[0]
    assert len(pcm) == RATE // 25 * CHANNELS * 2                     # one frame at 25 fps, S16 stereo
    assert peak(pcm) > 3000                                          # the tone, not silence


def test_off_is_silent_and_remembered(qapp, win):
    win.append_media("m1")
    key(win, "Shift+S")
    assert not win.player.scrub and not win.acts["scrub"].isChecked()
    assert settings.get_bool("audio_scrub", True) is False
    win.heard.clear()
    win.seek(40)
    win.seek(41)
    qapp.processEvents()
    assert win.heard == []
    key(win, "Shift+S")
    assert win.player.scrub and settings.get_bool("audio_scrub", False) is True


def test_a_clip_without_sound_scrubs_silence_and_edits_dont_scrub(qapp, win):
    win.append_media("m2")                                           # 60 frames, no sound track
    win.heard.clear()
    win.seek(10)
    qapp.processEvents()
    assert len(win.heard) == 1 and peak(win.heard[0]) == 0
    win.heard.clear()
    win.append_media("m1")                                           # an edit redraws the frame: no sound
    win.seek(win.project.length)                                     # the end, after the last frame: nothing to hear
    qapp.processEvents()
    assert win.heard == []
