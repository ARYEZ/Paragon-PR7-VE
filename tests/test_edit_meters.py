"""The EDIT page's audio meters (0.446.0, Resolve's Meters beside the timeline): hidden at first, View > Audio Meters
shows them (remembered); a pair per audible audio track and MAIN, read from the AUDIO page's meters; a muted track
drops out; a played frame's levels reach the painted bars."""
from PySide6.QtGui import QColor, QImage

from pr7ve import edit_meters, settings
from pr7ve.main_window import MainWindow


def test_channels_and_menu(qapp):
    w = MainWindow(audio=False)
    w._autosave.stop()
    try:
        assert not w.edit_meters.isVisibleTo(w) and not w.acts["editmeters"].isChecked()
        p = w.project
        names = [t.id for t in p.audio_tracks()]
        assert [k for k, _ in edit_meters.channels(p)] == names + ["main"]
        a2 = p.add_track("audio")
        a2.hidden = True                                       # muted: no meter
        assert [k for k, _ in edit_meters.channels(p)] == names + ["main"]
        w.acts["editmeters"].trigger()
        assert w.edit_meters.isVisibleTo(w) and settings.get("edit_meters") == "1"
        assert w.edit_meters.width() == w.edit_meters.wanted_width()
        w.set_edit_meters(False)
        assert not w.acts["editmeters"].isChecked() and settings.get("edit_meters") == "0"
    finally:
        w.answers["unsaved"] = "discard"
        w.close()


def test_levels_are_painted(qapp):
    w = MainWindow(audio=False)
    w._autosave.stop()
    try:
        w.set_edit_meters(True)
        m = w.edit_meters
        a1 = w.project.audio_tracks()[0].id
        w.player.metered.emit({"levels": {a1: (-3.0, -40.0), "main": (-70.0, -70.0)}})
        m.setFixedHeight(200)
        img = QImage(m.size(), QImage.Format.Format_RGB32)
        m.render(img)
        bars = dict((k, (l, r)) for k, l, r in m.bars())
        left, right = bars[a1]

        def lit(rect):                                         # the warm fill near the bar's foot
            c = QColor(img.pixel(int(rect.center().x()), int(rect.bottom() - 3)))
            return c.red() > 150
        assert lit(left) and lit(right)                       # -3 and -40 dB both show at the foot
        high = QColor(img.pixel(int(left.center().x()), int(left.top() + left.height() * 0.4)))
        low = QColor(img.pixel(int(right.center().x()), int(right.top() + right.height() * 0.4)))
        assert high.red() > 150 and low.red() < 80            # -3 dB reaches high up, -40 dB doesn't
        assert not lit(bars["main"][0])                       # under the scale: an empty well
    finally:
        w.set_edit_meters(False)
        w.answers["unsaved"] = "discard"
        w.close()
