"""Resolve's media pool thumbnail size: View > Media Pool Thumbnail Size and Ctrl+wheel resize every tile."""
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent

from PySide6.QtWidgets import QApplication

from pr7ve import pool, settings
from test_color import win  # noqa: F401 (the window with the bands clip)


def test_tile_sizes_and_steps():
    assert pool.tile("medium") == (138, 104, 72)
    w, h, band = pool.tile("large")
    assert (w, band) == (207, 108) and h == band + pool.NAME_H
    assert pool.tile("nonsense") == pool.tile("medium")
    assert pool.step_size("medium", 1) == "large"
    assert pool.step_size("medium", -1) == "small"
    assert pool.step_size("small", -1) == "small"        # the ends stay
    assert pool.step_size("larger", 120) == "larger"


def _tile_width(win):
    win.pool.view.doItemsLayout()
    return win.pool.view.visualRect(win.pool.model.index(0, 0)).width()


def test_menu_resizes_tiles_and_is_remembered(win):
    win.pool.set_mode("thumbs")
    medium = _tile_width(win)
    win.acts["poolthumb_large"].trigger()
    assert win.pool.thumb_size == "large"
    assert _tile_width(win) > medium * 1.4
    assert win.acts["poolthumb_large"].isChecked() and not win.acts["poolthumb_medium"].isChecked()
    assert settings.get("pool_thumb_size", "") == "large"
    win.acts["poolthumb_small"].trigger()
    assert _tile_width(win) < medium


def _wheel(view, dy, mods):
    pos = QPointF(10, 10)
    e = QWheelEvent(pos, view.mapToGlobal(QPoint(10, 10)), QPoint(), QPoint(0, dy), Qt.MouseButton.NoButton, mods,
                    Qt.ScrollPhase.NoScrollPhase, False)
    QApplication.sendEvent(view.viewport(), e)


def test_ctrl_wheel_steps_the_size_and_the_menu_follows(win):
    win.pool.set_mode("thumbs")
    win.pool.set_thumb_size("medium")
    _wheel(win.pool.view, 120, Qt.KeyboardModifier.ControlModifier)
    assert win.pool.thumb_size == "large"
    assert win.acts["poolthumb_large"].isChecked()
    _wheel(win.pool.view, -120, Qt.KeyboardModifier.ControlModifier)
    _wheel(win.pool.view, -120, Qt.KeyboardModifier.ControlModifier)
    assert win.pool.thumb_size == "small"
    _wheel(win.pool.view, -120, Qt.KeyboardModifier.NoModifier)     # a plain wheel only scrolls
    assert win.pool.thumb_size == "small"


def test_scrub_band_follows_the_size(win):
    win.pool.set_mode("thumbs")
    win.pool.set_hover_scrub(True)
    win.pool.set_thumb_size("larger")
    win.pool.view.doItemsLayout()
    r = win.pool.view.visualRect(win.pool.model.index(0, 0))
    band = pool.tile("larger")[2]
    win.pool.scrub_at(QPointF(r.center().x(), r.top() + band - 4))    # low in the big picture: still scrubbing
    m = win.pool.model.index(0, 0).data(Qt.ItemDataRole.UserRole)
    assert win.pool.hover is not None and win.pool.hover[0] == m.id
    win.pool.scrub_at(QPointF(r.center().x(), r.top() + band + 12))   # on the name: not
    assert win.pool.hover is None
