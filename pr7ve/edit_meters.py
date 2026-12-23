"""The EDIT page's audio meters (Resolve's Meters beside the timeline): a pair of bars per audible audio track and
MAIN, read from the AUDIO page's `Meters` (the player's levels go there whatever page shows), painted with
`audio_page.meter_bar`. Hidden by default; View > Audio Meters."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QWidget

from . import theme
from .audio_page import db_y, meter_bar

BAR_W, PAIR_GAP, GROUP_GAP, LABEL_H, SCALE_W = 5, 2, 8, 16, 22
MARKS = (0, -6, -12, -24, -40, -60)


def channels(project) -> list[tuple[str, str]]:
    """(key, label) per meter: the open timeline's audible audio tracks, then MAIN."""
    out = [(t.id, (t.name or t.id).upper()) for t in project.audio_tracks() if project.audible(t)]
    return out + [("main", "MAIN")]


class EditMeters(QWidget):

    def __init__(self, meters_of, project_of):
        super().__init__()
        self.meters_of, self.project_of = meters_of, project_of
        self.setMinimumWidth(SCALE_W + 2 * (2 * BAR_W + PAIR_GAP) + GROUP_GAP)
        self.setToolTip("Audio meters: each audio track and MAIN")

    def wanted_width(self) -> int:
        n = len(channels(self.project_of()))
        return SCALE_W + n * (2 * BAR_W + PAIR_GAP + GROUP_GAP) + 4

    def refresh(self):
        w = self.wanted_width()
        if self.width() != w:
            self.setFixedWidth(w)
        self.update()

    def bars(self) -> list[tuple[str, QRectF, QRectF]]:
        """Each meter's two bars (left, right) in the widget."""
        top, bottom = 6.0, self.height() - LABEL_H
        x = float(SCALE_W)
        out = []
        for key, _label in channels(self.project_of()):
            left = QRectF(x, top, BAR_W, bottom - top)
            right = QRectF(x + BAR_W + PAIR_GAP, top, BAR_W, bottom - top)
            out.append((key, left, right))
            x += 2 * BAR_W + PAIR_GAP + GROUP_GAP
        return out

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#0B090C"))
        top, bottom = 6.0, self.height() - LABEL_H
        f = QFont("Inter")
        f.setPixelSize(8)
        p.setFont(f)
        p.setPen(QColor(theme.TEXT_DIM))
        for db in MARKS:
            y = db_y(db, top, bottom)
            p.drawText(QRectF(0, y - 6, SCALE_W - 3, 12), int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                       str(db))
        labels = dict(channels(self.project_of()))
        for key, left, right in self.bars():
            (lv, lh), (rv, rh) = self.meters_of().get(key)
            meter_bar(p, left, lv, lh)
            meter_bar(p, right, rv, rh)
            p.setPen(QColor(theme.TEXT_DIM))
            p.drawText(QRectF(left.left() - 4, bottom + 2, right.right() - left.left() + 8, LABEL_H - 2),
                       int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop), labels[key][:4])
        p.end()
