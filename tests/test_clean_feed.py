"""Workspace > Video Clean Feed (0.448.0, Resolve's): the timeline's picture full screen on a chosen display while
editing goes on in the main window; the menu lists Off and each display; Off (or Esc there) closes it."""
from PySide6.QtGui import QColor, QGuiApplication, QImage

from pr7ve.main_window import MainWindow


def test_feed_follows_the_viewer(qapp):
    w = MainWindow(audio=False)
    w._autosave.stop()
    try:
        names = [a.text() for a in w._fill_clean_feed()]
        assert names[0] == "Off" and len(names) == 1 + len(QGuiApplication.screens())
        w.set_clean_feed(0)
        feed = w.clean_feed
        assert feed is not None and feed.target is QGuiApplication.screens()[0] and feed.isVisible()
        assert not feed.actions()[1:]                                # no keys of the main window there
        img = QImage(64, 36, QImage.Format.Format_RGB32)
        img.fill(QColor("#DE0639"))
        w._shown(img, 0)
        assert feed.viewer.image is not None and QColor(feed.viewer.image.pixel(5, 5)).red() > 150
        acts = w._fill_clean_feed()
        assert not acts[0].isChecked() and acts[1].isChecked()
        w.set_clean_feed(-1)
        assert w.clean_feed is None and not feed.isVisible()
        w.set_clean_feed(5)                                          # no such display: stays off
        assert w.clean_feed is None
    finally:
        w.answers["unsaved"] = "discard"
        w.close()
