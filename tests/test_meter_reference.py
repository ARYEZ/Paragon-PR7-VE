"""Meter Reference (0.462.0, Fairlight's meter alignment): a pink mark at the chosen dBFS on every meter."""
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import audio_page, settings
from pr7ve.audio_page import PINK, db_y, meter_bar
from pr7ve.main_window import MainWindow


def drawn(level):
    img = QImage(20, 200, QImage.Format.Format_RGB32)
    img.fill(QColor("#000000"))
    p = QPainter(img)
    meter_bar(p, QRectF(5, 0, 10, 200), level, -100)
    p.end()
    return img


def test_mark_drawn_at_reference():
    audio_page.REFERENCE = None
    plain = drawn(-80)
    audio_page.REFERENCE = -18.0
    try:
        img = drawn(-80)
    finally:
        audio_page.REFERENCE = None
    y = int(db_y(-18.0, 0, 200))
    assert QColor(img.pixel(10, y)).name().upper() == PINK.upper()
    assert QColor(plain.pixel(10, y)).name().upper() != PINK.upper()


def test_window_setting(qapp):
    w = MainWindow(audio=False)
    try:
        w.set_meter_reference(-20)
        assert audio_page.REFERENCE == -20.0 and w.acts["meterref_20"].isChecked()
        assert float(settings.get("meter_reference")) == -20.0
        w.acts["meterref_none"].trigger()
        assert audio_page.REFERENCE is None and settings.get("meter_reference") == ""
        w.set_meter_reference(-17)                     # nearest offered
        assert audio_page.REFERENCE == -18.0
    finally:
        w.set_meter_reference(None)
        w.close()
