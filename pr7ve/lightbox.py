"""The COLOR page's Lightbox (Resolve: View > Lightbox): every clip of the timeline as a graded picture in one grid.

Resolve shows it over the viewer so a whole scene's grades can be compared at once; a click makes that clip the
current one (the grade controls follow), a double click (or Esc, or the LIGHTBOX key) goes back to the viewer.
`layout` is plain arithmetic (no Qt) so the tests can check where each tile goes.
"""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from . import settings, theme
from .timeline_view import font

SIZES = {"small": 160, "medium": 240, "large": 360}     # tile width in pixels (Resolve's size slider, three steps)
GAP = 16
CAPTION = 40                                            # under each picture: number + timecode, name


def layout(count: int, width: float, tile: int, gap: int = GAP) -> list[tuple[float, float, float, float]]:
    """(x, y, w, h) of each 16:9 picture, left to right and then down, the rows centred in `width`."""
    h = round(tile * 9 / 16)
    per = max(1, int((width - gap) // (tile + gap)))
    used = per * (tile + gap) - gap
    left = max(gap, (width - used) / 2)
    out = []
    for i in range(count):
        row, col = divmod(i, per)
        out.append((left + col * (tile + gap), gap + row * (h + CAPTION + gap), tile, h))
    return out


def content_height(count: int, width: float, tile: int, gap: int = GAP) -> float:
    rects = layout(count, width, tile, gap)
    return (rects[-1][1] + rects[-1][3] + CAPTION + gap) if rects else 0


class Grid(QWidget):
    """The painted tiles; scrolls with the wheel. `chosen` on a click, `opened` on a double click."""

    chosen = Signal(str)
    opened = Signal(str)

    def __init__(self):
        super().__init__()
        self.items: list[tuple] = []          # (clip, timecode, name, graded, thumb QImage, version name or "")
        self.current: str | None = None
        self.tile = SIZES["medium"]
        self.top = 0.0                        # scrolled-off pixels
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def rects(self):
        return [QRectF(x, y - self.top, w, h) for x, y, w, h in layout(len(self.items), self.width(), self.tile)]

    def _clamp(self):
        self.top = max(0.0, min(self.top, content_height(len(self.items), self.width(), self.tile) - self.height()))

    def show_current(self):
        """Scroll so the current clip's tile is on screen."""
        for (clip, *_rest), r in zip(self.items, layout(len(self.items), self.width(), self.tile)):
            if clip.id == self.current:
                y, h = r[1], r[3] + CAPTION
                if y - GAP < self.top:
                    self.top = y - GAP
                elif y + h + GAP > self.top + self.height():
                    self.top = y + h + GAP - self.height()
        self._clamp()

    def at(self, pos) -> str | None:
        for (clip, *_rest), r in zip(self.items, self.rects()):
            if r.adjusted(0, 0, 0, CAPTION).contains(pos):
                return clip.id
        return None

    def wheelEvent(self, e):
        self.top -= e.angleDelta().y() / 120 * 60
        self._clamp()
        self.update()

    def resizeEvent(self, e):
        self._clamp()
        super().resizeEvent(e)

    def mousePressEvent(self, e):
        cid = self.at(e.position())
        if cid:
            self.chosen.emit(cid)

    def mouseDoubleClickEvent(self, e):
        cid = self.at(e.position())
        if cid:
            self.opened.emit(cid)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor(theme.BACKGROUND))
        if not self.items:
            p.setPen(QColor(theme.TEXT_DIM))
            p.setFont(font(12, True))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "NO VIDEO CLIPS ON THIS TIMELINE")
            return
        for n, ((clip, start, name, done, thumb, version), r) in enumerate(zip(self.items, self.rects()), 1):
            if r.bottom() + CAPTION < 0 or r.top() > self.height():
                continue
            if thumb is not None and not thumb.isNull():
                p.drawImage(r, thumb)
            else:
                p.fillRect(r, QColor("#1A171C"))
            if clip.id == self.current:
                p.setPen(QPen(theme.family_gradient(r.left(), 0, r.right(), 0), 3))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(r.adjusted(-2, -2, 2, 2), 3, 3)
            p.setPen(QColor(theme.TEXT))
            p.setFont(font(11, True))
            p.drawText(QRectF(r.left(), r.bottom() + 6, r.width(), 16), Qt.AlignmentFlag.AlignLeft, f"{n:02d}  {start}")
            p.setPen(QColor(theme.TEXT_DIM))
            p.setFont(font(10))
            label = name + (f"  ·  {version.upper()}" if version else "") + ("  ·  GRADED" if done else "")
            p.drawText(QRectF(r.left(), r.bottom() + 22, r.width(), 16), Qt.AlignmentFlag.AlignLeft,
                       p.fontMetrics().elidedText(label, Qt.TextElideMode.ElideMiddle, int(r.width())))


class Lightbox(QWidget):
    """A header (count, SMALL / MEDIUM / LARGE, CLOSE) over the grid; laid over the whole COLOR page."""

    chosen = Signal(str)
    closed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        head = QWidget()
        row = QHBoxLayout(head)
        row.setContentsMargins(12, 6, 12, 6)
        self.title = QLabel("LIGHTBOX")
        self.title.setProperty("role", "heading")
        row.addWidget(self.title)
        row.addStretch(1)
        self.size_keys: dict[str, QPushButton] = {}
        for name in SIZES:
            b = QPushButton(name.upper())
            b.setObjectName("tab")
            b.setCheckable(True)
            b.clicked.connect(lambda _c, s=name: self.set_size(s))
            self.size_keys[name] = b
            row.addWidget(b)
        self.close_key = QPushButton("CLOSE")
        self.close_key.setObjectName("tab")
        self.close_key.setToolTip("Back to the viewer (Esc)")
        self.close_key.clicked.connect(self.closed.emit)
        row.addSpacing(12)
        row.addWidget(self.close_key)
        lay.addWidget(head)
        self.grid = Grid()
        self.grid.chosen.connect(self.chosen.emit)
        self.grid.opened.connect(self._opened)
        lay.addWidget(self.grid, 1)
        size = settings.get("lightbox_size", "medium")
        self.set_size(size if size in SIZES else "medium", save=False)

    def paintEvent(self, _):
        """The header's panel colour (read at paint time: the theme's colours follow the finish)."""
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(theme.PANEL))
        p.setPen(QColor(theme.PANEL_EDGE))
        y = self.grid.geometry().top() - 1
        p.drawLine(0, y, self.width(), y)

    def _opened(self, cid):
        self.chosen.emit(cid)
        self.closed.emit()

    def set_size(self, name: str, save: bool = True):
        self.size = name
        self.grid.tile = SIZES[name]
        for k, b in self.size_keys.items():
            b.setChecked(k == name)
        if save:
            settings.set("lightbox_size", name)
        self.grid.show_current()
        self.grid.update()

    def set_items(self, items, current):
        self.grid.items, self.grid.current = items, current
        graded = sum(1 for it in items if it[3])
        self.title.setText(f"LIGHTBOX  ·  {len(items)} CLIPS  ·  {graded} GRADED")
        self.grid.show_current()
        self.grid.update()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.closed.emit()
            return
        super().keyPressEvent(e)
