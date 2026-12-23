"""Control Room DIM / MUTE (0.427.0), as Fairlight's: only what is heard changes (the sink's volume, DIM_DB down or
silent); the mix itself, and so the meters and renders, are untouched; the menu ticks and the AUDIO status follow."""
import pytest

from pr7ve import player
from pr7ve.main_window import MainWindow


def test_monitor_volume_rules(qapp):
    pl = player.Player(25.0, audio=False)
    assert pl.monitor_volume() == 1.0
    pl.set_monitor(dim=True)
    assert pl.monitor_volume() == pytest.approx(10 ** (player.DIM_DB / 20))
    pl.set_monitor(mute=True)
    assert pl.monitor_volume() == 0.0                            # mute wins over dim
    pl.set_monitor(mute=False, dim_db=-200)
    assert pl.dim_db == player.DIM_LOWEST
    pl.set_monitor(dim=False)
    assert pl.monitor_volume() == 1.0


class Sink:
    def __init__(self):
        self.volume = None

    def setVolume(self, v):
        self.volume = v


def test_window_menu_and_the_mix_untouched(qapp):
    w = MainWindow(audio=False)
    w.player.sink = Sink()                                       # stands in for the sound card's output
    before = w.project.to_dict()
    w.acts["dimmonitor"].trigger()
    assert w.player.dim and w.player.sink.volume == pytest.approx(0.1)
    w.show_page("AUDIO")
    assert "MONITOR DIM -20 dB" in w.status_right.text()
    w.acts["mutemonitor"].trigger()
    assert w.player.sink.volume == 0.0 and "MONITOR MUTED" in w.status_right.text()
    w.set_monitor(dim=False, mute=False)
    assert w.player.sink.volume == 1.0 and not w.acts["dimmonitor"].isChecked()
    assert "MONITOR" not in w.status_right.text()
    assert w.project.to_dict() == before and not w.history.undo_stack
    w.answers["unsaved"] = "discard"
    w.close()
