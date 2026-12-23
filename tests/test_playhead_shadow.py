"""Playhead shadow (0.454.0, Resolve's View > Show Playhead Shadow): playing the timeline leaves a faint line where
playback started, on every timeline; off, nothing; the choice is remembered."""
import time

import pytest

from pr7ve import settings
from pr7ve.main_window import MainWindow


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.answers["unsaved"] = "discard"
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["bands"])])
    w.append_media("m1")
    qapp.processEvents()
    yield w
    w.player.stop()
    w.close()


def test_shadow_marks_where_play_started(win, qapp):
    win.sync = True
    win.set_playhead_shadow(True)
    win.seek(10)
    qapp.processEvents()
    win.player.play()
    time.sleep(0.2)
    qapp.processEvents()
    win.player.stop()
    qapp.processEvents()
    assert win.tl.shadow == 10 and win.audio.tl.shadow == 10
    assert settings.get("playhead_shadow") == "1"
    win.tl.grab()                                         # paints with the shadow
    win.set_playhead_shadow(False)
    assert win.tl.shadow is None and not win.acts["playheadshadow"].isChecked()
    win.seek(5)
    win.player.play()
    time.sleep(0.1)
    qapp.processEvents()
    win.player.stop()
    assert win.tl.shadow is None
