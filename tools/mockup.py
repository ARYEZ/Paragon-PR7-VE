"""Mock-up pictures of PR7-VE, drawn offscreen in the family theme (the project and its footage are made up):
QT_SCALE_FACTOR=2 python tools/mockup.py OUT_DIR

1_edit.png      EDIT page: media pool, viewer, inspector, the timeline (V1 / V2 / A1 / A2, a dissolve, a title) (OBSIDIAN)
2_color.png     COLOR page: viewer, luma waveform, clips, LIFT / GAMMA / GAIN / OFFSET, curves and LUT (AURORA)
3_deliver.png   DELIVER page: render settings with presets, viewer, the render queue (OBSIDIAN)
"""
import math
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QPointF, QRectF, QSize, Qt  # noqa: E402
from PySide6.QtGui import (QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen,  # noqa: E402
                           QRadialGradient)
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout,  # noqa: E402
                               QLabel, QLineEdit, QPushButton, QRadioButton, QSlider, QVBoxLayout, QWidget)

from pr7ve import theme, widgets  # noqa: E402

out = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/mockup")
app = QApplication.instance() or QApplication([])
theme.load_fonts()
app.setFont(QFont("Inter", 10))

FPS = 25
ORANGE, RED, PEACH, PINK = "#FF7A1A", "#F4353A", "#F4B49A", "#F06292"


def style():
    app.setPalette(theme.palette())
    app.setStyleSheet(theme.stylesheet())


def font(px, bold=False):
    f = QFont("Inter", 1)
    f.setPixelSize(px)
    if bold:
        f.setWeight(QFont.Weight.DemiBold)
    return f


def tc(frames):
    s, f = divmod(frames, FPS)
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}:{f:02d}"


def dim(text):
    lab = QLabel(text)
    lab.setProperty("role", "dim")
    return lab


def field(text):
    lab = QLabel(text.upper())
    lab.setProperty("role", "field")
    return lab


def heading(text):
    lab = QLabel(text.upper())
    lab.setProperty("role", "heading")
    return lab


def panel(name="panel"):
    f = QFrame()
    f.setObjectName(name)
    f.setStyleSheet(f"QFrame#{name} {{ background: {theme.DOCK_TOP}; border: 1px solid {theme.PANEL_EDGE}; "
                    f"border-radius: 8px; }}")
    return f


# ----------------------------------------------------------------------------------------------- made-up footage
def scene(p: QPainter, r: QRectF, v: float = 0.0, grade: float = 0.0):
    """A sunset over hills in the family's hues: v moves the sun and the hills (each clip its own shot), grade warms
    and lifts it (the COLOR page's 'after')."""
    p.save()
    p.setClipRect(r)
    sky = QLinearGradient(r.topLeft(), r.bottomLeft())
    lift = int(18 * grade)
    sky.setColorAt(0, QColor(38 + lift, 10, 22 + lift // 2))
    sky.setColorAt(0.45, QColor(150 + lift, 34, 40))
    sky.setColorAt(0.7, QColor(236, 104 + lift, 46))
    sky.setColorAt(1, QColor(248, 178 + lift // 2, 132))
    p.fillRect(r, sky)
    sun = QPointF(r.left() + r.width() * (0.3 + 0.4 * v), r.top() + r.height() * (0.58 - 0.12 * v))
    rad = r.height() * 0.11
    glow = QRadialGradient(sun, rad * 4)
    glow.setColorAt(0, QColor(255, 226, 196, 200))
    glow.setColorAt(1, QColor(255, 160, 100, 0))
    p.fillRect(r, glow)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 236, 214))
    p.drawEllipse(sun, rad, rad)
    for layer, (tone, base, amp) in enumerate(((58, .70, .07), (34, .80, .06), (16, .90, .05))):
        path = QPainterPath(QPointF(r.left(), r.bottom()))
        for i in range(0, 41):
            x = r.left() + r.width() * i / 40
            y = r.top() + r.height() * (base - amp * math.sin(i * 0.45 + v * 5 + layer * 1.7)
                                        - amp * 0.5 * math.sin(i * 1.3 + layer))
            path.lineTo(x, y)
        path.lineTo(r.right(), r.bottom())
        path.closeSubpath()
        p.setBrush(QColor(tone + 10, tone, tone + 6))
        p.drawPath(path)
    p.restore()


CLIPS = [("A001_C003.mov", 0.05, 212), ("A001_C007.mov", 0.3, 160), ("A002_C001.mov", 0.55, 245),
         ("A002_C004.mov", 0.8, 190), ("DRONE_0012.mp4", 0.95, 310), ("B_ROLL_0031.mp4", 0.15, 130)]


class Picture(QWidget):
    """A viewer: the frame letterboxed in black, safe-area corners, an optional split before / after."""

    def __init__(self, v=0.3, grade=0.0, split=False, title=None, overlay=None):
        super().__init__()
        self.v, self.grade, self.split, self.title, self.overlay = v, grade, split, title, overlay

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#000000"))
        w = min(self.width(), self.height() * 16 / 9)
        r = QRectF((self.width() - w) / 2, (self.height() - w * 9 / 16) / 2, w, w * 9 / 16)
        if self.split:
            scene(p, r, self.v, 0.0)
            right = QRectF(r.center().x(), r.top(), r.width() / 2, r.height())
            p.save()
            p.setClipRect(right)
            scene(p, r, self.v, 1.0)
            p.restore()
            p.setPen(QPen(QColor("#FFFFFF"), 1.5))
            p.drawLine(QPointF(r.center().x(), r.top()), QPointF(r.center().x(), r.bottom()))
            p.setFont(font(11, True))
            p.drawText(r.adjusted(12, 8, 0, 0), Qt.AlignmentFlag.AlignLeft, "BEFORE")
            p.drawText(r.adjusted(0, 8, -12, 0), Qt.AlignmentFlag.AlignRight, "AFTER")
        else:
            scene(p, r, self.v, self.grade)
        if self.title:
            p.setFont(QFont("Inter Display", 1))
            f = font(int(r.height() * 0.1), True)
            p.setFont(f)
            p.setPen(QColor(0, 0, 0, 120))
            p.drawText(r.translated(2, 2), Qt.AlignmentFlag.AlignCenter, self.title)
            p.setPen(QColor("#FFFFFF"))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, self.title)
        c = QColor(255, 255, 255, 60)
        p.setPen(QPen(c, 1))
        safe = r.adjusted(r.width() * .05, r.height() * .05, -r.width() * .05, -r.height() * .05)
        for corner, dx, dy in ((safe.topLeft(), 1, 1), (safe.topRight(), -1, 1), (safe.bottomLeft(), 1, -1),
                               (safe.bottomRight(), -1, -1)):
            p.drawLine(corner, corner + QPointF(16 * dx, 0))
            p.drawLine(corner, corner + QPointF(0, 16 * dy))


class Thumb(QWidget):
    def __init__(self, name, v, frames, selected=False):
        super().__init__()
        self.name, self.v, self.frames, self.selected = name, v, frames, selected
        self.setFixedSize(138, 104)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(3, 3, self.width() - 6, 72)
        path = QPainterPath()
        path.addRoundedRect(r, 5, 5)
        p.setClipPath(path)
        scene(p, r, self.v)
        p.setClipping(False)
        if self.selected:
            pen = QPen(theme.family_gradient(r.left(), 0, r.right(), 0), 2.5)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r, 5, 5)
        p.setFont(font(10, True))
        p.setPen(QColor(255, 255, 255))
        badge = QRectF(r.right() - 58, r.bottom() - 18, 54, 15)
        p.fillRect(badge, QColor(0, 0, 0, 150))
        p.drawText(badge, Qt.AlignmentFlag.AlignCenter, tc(self.frames)[3:])
        p.setPen(QColor(theme.TEXT))
        p.setFont(font(11))
        p.drawText(QRectF(3, 80, self.width() - 6, 20), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   self.name)


def media_pool():
    f = panel("pool")
    v = QVBoxLayout(f)
    v.setContentsMargins(12, 10, 12, 10)
    v.setSpacing(8)
    top = QHBoxLayout()
    top.addWidget(heading("Media pool"))
    top.addStretch(1)
    top.addWidget(widgets.SmallKey("open", "Import media"))
    top.addWidget(widgets.SmallKey("grid", "Thumbnails", checkable=True))
    v.addLayout(top)
    bins = QHBoxLayout()
    bins.setSpacing(6)
    for i, b in enumerate(("MASTER", "CEREMONY", "DRONE", "MUSIC")):
        lab = QLabel(b)
        lab.setStyleSheet(f"QLabel {{ background: {theme.qss_gradient() if i == 0 else theme.BUTTON}; color: "
                          f"{'#FFFFFF' if i == 0 else theme.ON_DARK}; border-radius: 4px; padding: 3px 8px; "
                          f"font-size: 10.5px; font-weight: 600; }}")
        bins.addWidget(lab)
    bins.addStretch(1)
    v.addLayout(bins)
    g = QGridLayout()
    g.setSpacing(4)
    for i, (name, vv, frames) in enumerate(CLIPS):
        g.addWidget(Thumb(name, vv, frames, selected=(i == 2)), i // 2, i % 2)
    v.addLayout(g)
    v.addStretch(1)
    return f


class Scrubber(QWidget):
    def __init__(self, at=0.42, marks=(0.2, 0.7)):
        super().__init__()
        self.at, self.marks = at, marks
        self.setFixedHeight(18)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(4, 7, self.width() - 8, 4)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.WIDGET))
        p.drawRoundedRect(r, 2, 2)
        a, b = self.marks
        p.setBrush(QColor(255, 122, 26, 70))
        p.drawRect(QRectF(r.left() + r.width() * a, r.top() - 2, r.width() * (b - a), r.height() + 4))
        done = QRectF(r.left(), r.top(), r.width() * self.at, r.height())
        p.setBrush(theme.family_gradient(done.left(), 0, done.right(), 0))
        p.drawRoundedRect(done, 2, 2)
        x = r.left() + r.width() * self.at
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(x, r.center().y()), 5.5, 5.5)


def transport(timecode, extra_left="", extra_right=""):
    row = QHBoxLayout()
    row.setSpacing(4)
    left = dim(extra_left)
    left.setMinimumWidth(150)
    row.addWidget(left)
    row.addStretch(1)
    for icon, tip in (("skipback", "Start"), ("back", "Reverse (J)"), ("stop", "Stop (K)"), ("play", "Play (L)"),
                      ("framestep", "Next frame"), ("skipnext", "End"), ("loop", "Loop")):
        k = widgets.SmallKey(icon, tip, checkable=icon == "play")
        if icon == "play":
            k.setChecked(True)
        row.addWidget(k)
    row.addStretch(1)
    t = QLabel(timecode)
    t.setStyleSheet(f"QLabel {{ color: {ORANGE}; font-size: 17px; font-weight: 600; "
                    f"font-family: 'Inter'; letter-spacing: 1px; }}")
    t.setMinimumWidth(150)
    t.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    row.addWidget(t)
    return row


def viewer(title, timecode, picture, info="", at=0.42):
    f = panel("viewer")
    v = QVBoxLayout(f)
    v.setContentsMargins(12, 10, 12, 10)
    v.setSpacing(6)
    top = QHBoxLayout()
    top.addWidget(heading(title))
    top.addStretch(1)
    top.addWidget(dim(info))
    v.addLayout(top)
    v.addWidget(picture, 1)
    v.addWidget(Scrubber(at))
    v.addLayout(transport(timecode, "IN 00:00:06:12   OUT 00:00:21:03"))
    return f


class Knob(QWidget):
    """A value row: label, a slim slider with the family gradient up to the value, the number, a keyframe diamond."""

    def __init__(self, label, value, frac, key=False):
        super().__init__()
        self.label, self.value, self.frac, self.key = label.upper(), value, frac, key
        self.setFixedHeight(24)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setFont(font(10, True))
        p.setPen(QColor(theme.TEXT_DIM))
        p.drawText(QRectF(0, 0, 92, self.height()), Qt.AlignmentFlag.AlignVCenter, self.label)
        track = QRectF(96, self.height() / 2 - 2, self.width() - 96 - 92, 4)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.WIDGET))
        p.drawRoundedRect(track, 2, 2)
        fill = QRectF(track.left(), track.top(), track.width() * self.frac, track.height())
        p.setBrush(theme.family_gradient(fill.left(), 0, fill.right(), 0))
        p.drawRoundedRect(fill, 2, 2)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(fill.right(), track.center().y()), 5, 5)
        p.setPen(QColor(theme.TEXT))
        p.setFont(font(11))
        p.drawText(QRectF(track.right() + 8, 0, 60, self.height()),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, self.value)
        d = QPointF(self.width() - 10, self.height() / 2)
        diamond = QPainterPath()
        diamond.moveTo(d + QPointF(0, -5)); diamond.lineTo(d + QPointF(5, 0))
        diamond.lineTo(d + QPointF(0, 5)); diamond.lineTo(d + QPointF(-5, 0)); diamond.closeSubpath()
        if self.key:
            p.fillPath(diamond, QColor(ORANGE))
        else:
            p.setPen(QPen(QColor(theme.TEXT_DIM), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(diamond)


def section(title, rows):
    box = QVBoxLayout()
    box.setSpacing(2)
    h = QHBoxLayout()
    lab = QLabel(title.upper())
    lab.setStyleSheet(f"QLabel {{ color: {theme.TEXT}; font-size: 11px; font-weight: 600; }}")
    h.addWidget(lab)
    h.addStretch(1)
    sw = QLabel()
    sw.setFixedSize(26, 14)
    sw.setStyleSheet(f"QLabel {{ background: {theme.qss_gradient()}; border-radius: 7px; }}")
    h.addWidget(sw)
    box.addLayout(h)
    for r in rows:
        box.addWidget(r)
    return box


def inspector():
    f = panel("insp")
    v = QVBoxLayout(f)
    v.setContentsMargins(14, 10, 14, 10)
    v.setSpacing(10)
    top = QHBoxLayout()
    top.addWidget(heading("Inspector"))
    top.addStretch(1)
    top.addWidget(dim("A002_C001.mov"))
    v.addLayout(top)
    tabs = QHBoxLayout()
    for i, t in enumerate(("VIDEO", "AUDIO", "EFFECTS", "FILE")):
        lab = QLabel(t)
        lab.setStyleSheet(f"QLabel {{ color: {theme.TEXT if i == 0 else theme.TEXT_DIM}; font-size: 10.5px; "
                          f"font-weight: 600; padding-bottom: 4px; border-bottom: 2px solid "
                          f"{ORANGE if i == 0 else 'transparent'}; }}")
        tabs.addWidget(lab)
    tabs.addStretch(1)
    v.addLayout(tabs)
    v.addLayout(section("Transform", [Knob("Zoom", "1.080", .54, key=True), Knob("Position X", "-42.0", .46),
                                      Knob("Position Y", "12.0", .52), Knob("Rotation", "0.0°", .5)]))
    v.addLayout(section("Cropping", [Knob("Left", "0", 0), Knob("Right", "0", 0)]))
    v.addLayout(section("Composite", [Knob("Opacity", "100.0", 1.0)]))
    v.addLayout(section("Speed", [Knob("Speed", "100 %", .5)]))
    v.addLayout(section("Audio", [Knob("Volume", "0.0 dB", .75), Knob("Pan", "C", .5)]))
    v.addStretch(1)
    return f


# ----------------------------------------------------------------------------------------------- the timeline
TRACKS = [("V2", "video"), ("V1", "video"), ("A1", "audio"), ("A2", "audio")]


class Timeline(QWidget):
    """Ruler, track heads and clips: V1 four shots with a dissolve, V2 a title, A1 the shots' own sound, A2 music."""

    HEAD = 118
    RULER = 26

    def __init__(self, compact=False):
        super().__init__()
        self.compact = compact
        self.start, self.end = 0, 75 * FPS
        self.playhead = int(31.4 * FPS)

    def x_of(self, frame):
        return self.HEAD + (frame - self.start) / (self.end - self.start) * (self.width() - self.HEAD - 10)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(theme.DOCK_BOTTOM))
        lane_h = (self.height() - self.RULER - 6) / len(TRACKS)
        # ruler
        p.fillRect(QRectF(self.HEAD, 0, self.width() - self.HEAD, self.RULER), QColor(theme.TAB_FRAME))
        p.setFont(font(9.5 if False else 10))
        for s in range(0, 76, 1):
            x = self.x_of(s * FPS)
            big = s % 5 == 0
            p.setPen(QPen(QColor(theme.TEXT_DIM), 1))
            p.drawLine(QPointF(x, self.RULER - (10 if big else 4)), QPointF(x, self.RULER))
            if big and s < 75:
                p.drawText(QRectF(x + 3, 2, 90, 14), Qt.AlignmentFlag.AlignLeft, tc(s * FPS))
        # marker
        mx = self.x_of(52 * FPS)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(PINK))
        p.drawPolygon([QPointF(mx - 5, 3), QPointF(mx + 5, 3), QPointF(mx + 5, 11), QPointF(mx, 16),
                       QPointF(mx - 5, 11)])
        y = self.RULER + 3
        lanes = {}
        for name, kind in TRACKS:
            lane = QRectF(0, y, self.width(), lane_h - 3)
            lanes[name] = lane
            p.fillRect(QRectF(self.HEAD, lane.top(), self.width() - self.HEAD, lane.height()),
                       QColor(theme.ALT_ROW if kind == "video" else theme.DOCK_TOP))
            head = QRectF(4, lane.top(), self.HEAD - 10, lane.height())
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.WIDGET))
            p.drawRoundedRect(head, 5, 5)
            p.setPen(QColor(theme.TEXT))
            p.setFont(font(12, True))
            p.drawText(head.adjusted(10, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, name)
            for i, ic in enumerate(("lock", "volume" if kind == "audio" else "eye")):
                cell = QRectF(head.right() - 24 - i * 24, head.center().y() - 9, 18, 18)
                if ic == "eye":
                    p.setPen(QPen(QColor(theme.TEXT_DIM), 1.4))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    eye = QPainterPath()
                    eye.moveTo(cell.left() + 1, cell.center().y())
                    eye.quadTo(cell.center().x(), cell.top() - 1, cell.right() - 1, cell.center().y())
                    eye.quadTo(cell.center().x(), cell.bottom() + 1, cell.left() + 1, cell.center().y())
                    p.drawPath(eye)
                    p.drawEllipse(cell.center(), 2.5, 2.5)
                elif ic == "lock":
                    p.setPen(QPen(QColor(theme.TEXT_DIM), 1.4))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawRoundedRect(QRectF(cell.left() + 3, cell.top() + 8, 12, 9), 1.5, 1.5)
                    p.drawArc(QRectF(cell.left() + 5, cell.top() + 2, 8, 10), 0, 180 * 16)
                else:
                    widgets.draw_icon(p, "volume", cell, QColor(theme.TEXT_DIM), 1.4)
            y += lane_h
        # V1: four shots; the dissolve between 2 and 3
        shots = [(0, 9 * FPS, 0.05, "A001_C003.mov"), (9 * FPS, 22 * FPS, 0.3, "A001_C007.mov"),
                 (21 * FPS, 41 * FPS, 0.55, "A002_C001.mov"), (41 * FPS, 58 * FPS, 0.8, "A002_C004.mov"),
                 (58 * FPS, 75 * FPS, 0.95, "DRONE_0012.mp4")]
        for i, (a, b, vv, name) in enumerate(shots):
            self.video_clip(p, lanes["V1"], a, b, vv, name, selected=(i == 2))
        dx0, dx1 = self.x_of(21 * FPS), self.x_of(22 * FPS)
        lane = lanes["V1"]
        bow = QPainterPath()
        bow.moveTo(dx0 - 8, lane.top() + 3); bow.lineTo(dx1 + 8, lane.bottom() - 3)
        bow.lineTo(dx1 + 8, lane.top() + 3); bow.lineTo(dx0 - 8, lane.bottom() - 3); bow.closeSubpath()
        p.fillPath(bow, QColor(0, 0, 0, 140))
        p.setPen(QPen(QColor("#FFFFFF"), 1.2))
        p.drawPath(bow)
        # V2: a title
        t = QRectF(self.x_of(2 * FPS), lanes["V2"].top() + 3, self.x_of(8 * FPS) - self.x_of(2 * FPS),
                   lanes["V2"].height() - 6)
        p.setPen(Qt.PenStyle.NoPen)
        g = theme.family_gradient(t.left(), 0, t.right(), 0, brightness=theme.DIM)
        p.setBrush(g)
        p.drawRoundedRect(t, 4, 4)
        p.setPen(QColor("#FFFFFF"))
        p.setFont(font(11, True))
        p.drawText(t.adjusted(8, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, "T  TITLE · OUR DAY")
        # A1: each shot's own sound, linked; A2: music with a fade in and out
        for a, b, vv, name in shots:
            self.audio_clip(p, lanes["A1"], a, b, name, seed=vv)
        self.audio_clip(p, lanes["A2"], 0, 75 * FPS, "first_dance.wav", seed=2.0, fade=(3 * FPS, 6 * FPS),
                        music=True)
        # playhead
        x = self.x_of(self.playhead)
        p.setPen(QPen(QColor(ORANGE), 1.6))
        p.drawLine(QPointF(x, self.RULER - 2), QPointF(x, self.height()))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(ORANGE))
        p.drawPolygon([QPointF(x - 7, 0), QPointF(x + 7, 0), QPointF(x + 7, 8), QPointF(x, 15), QPointF(x - 7, 8)])

    def video_clip(self, p, lane, a, b, vv, name, selected=False):
        r = QRectF(self.x_of(a) + 1, lane.top() + 3, self.x_of(b) - self.x_of(a) - 2, lane.height() - 6)
        p.save()
        path = QPainterPath()
        path.addRoundedRect(r, 4, 4)
        p.setClipPath(path)
        p.fillRect(r, QColor("#2A1A20"))
        tw = r.height() * 16 / 9
        x = r.left()
        while x < r.right():
            scene(p, QRectF(x, r.top() + 16, tw, r.height() - 16), vv)
            x += tw + 1
        p.fillRect(QRectF(r.left(), r.top(), r.width(), 16), QColor(20, 12, 16, 220))
        p.setPen(QColor("#FFFFFF"))
        p.setFont(font(10, True))
        p.drawText(QRectF(r.left() + 6, r.top(), r.width() - 8, 16), Qt.AlignmentFlag.AlignVCenter, name)
        p.restore()
        if selected:
            p.setPen(QPen(theme.family_gradient(r.left(), 0, r.right(), 0), 2.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r, 4, 4)

    def audio_clip(self, p, lane, a, b, name, seed=0.0, fade=None, music=False):
        r = QRectF(self.x_of(a) + 1, lane.top() + 3, self.x_of(b) - self.x_of(a) - 2, lane.height() - 6)
        p.save()
        path = QPainterPath()
        path.addRoundedRect(r, 4, 4)
        p.setClipPath(path)
        p.fillRect(r, QColor("#3A1E16") if music else QColor("#2E1A1C"))
        mid = r.center().y() + 6
        wave = QPainterPath()
        n = max(8, int(r.width() / 2))
        top, bottom = [], []
        for i in range(n + 1):
            x = r.left() + r.width() * i / n
            amp = (0.55 + 0.45 * math.sin(i * 0.31 + seed * 7)) * abs(math.sin(i * 1.7 + seed * 3)) ** 0.6
            if music:
                amp = 0.6 + 0.35 * math.sin(i * 0.11 + seed) * math.sin(i * 0.9)
            if fade:
                fin = self.x_of(fade[0]) - r.left()
                fout = r.right() - self.x_of(self.end - fade[1])
                amp *= min(1, (x - r.left()) / max(fin, 1), (r.right() - x) / max(fout, 1))
            h = (r.height() - 22) / 2 * max(0.05, amp)
            top.append(QPointF(x, mid - h))
            bottom.append(QPointF(x, mid + h))
        wave.moveTo(top[0])
        for pt in top[1:]:
            wave.lineTo(pt)
        for pt in reversed(bottom):
            wave.lineTo(pt)
        wave.closeSubpath()
        c = QColor(ORANGE if music else PEACH)
        c.setAlphaF(0.85)
        p.fillPath(wave, c)
        p.fillRect(QRectF(r.left(), r.top(), r.width(), 16), QColor(20, 12, 16, 220))
        p.setPen(QColor("#FFFFFF"))
        p.setFont(font(10, True))
        p.drawText(QRectF(r.left() + 6, r.top(), r.width() - 8, 16), Qt.AlignmentFlag.AlignVCenter, name)
        if fade:
            p.setPen(QPen(QColor("#FFFFFF"), 1.2))
            p.drawLine(QPointF(r.left(), r.bottom()), QPointF(self.x_of(fade[0]), r.top() + 16))
            p.drawLine(QPointF(self.x_of(self.end - fade[1]), r.top() + 16), QPointF(r.right(), r.bottom()))
        p.restore()


def timeline_bar():
    bar = QHBoxLayout()
    bar.setSpacing(4)
    for icon, tip, on in (("select", "Selection (A)", True), ("trim", "Trim edit (T)", False),
                          ("blade", "Blade (B)", False)):
        k = widgets.SmallKey(icon, tip, checkable=True)
        k.setChecked(on)
        bar.addWidget(k)
    bar.addSpacing(10)
    for icon, tip in (("snap", "Snapping (N)"), ("link", "Linked selection")):
        k = widgets.SmallKey(icon, tip, checkable=True)
        k.setChecked(True)
        bar.addWidget(k)
    bar.addWidget(widgets.SmallKey("marker", "Add marker (M)"))
    bar.addSpacing(18)
    bar.addWidget(heading("Timeline 1"))
    bar.addWidget(dim("  1920 × 1080 · 25 FPS · 00:01:15:00"))
    bar.addStretch(1)
    bar.addWidget(widgets.SmallKey("zoomout", "Zoom out (-)"))
    z = QSlider(Qt.Orientation.Horizontal)
    z.setValue(40)
    z.setFixedWidth(140)
    bar.addWidget(z)
    bar.addWidget(widgets.SmallKey("zoomin", "Zoom in (+)"))
    return bar


# ----------------------------------------------------------------------------------------------- the window
class PageKey(QWidget):
    """The page buttons along the foot (Resolve's): an icon and a name, the open page lit by the family gradient."""

    def __init__(self, icon, name, on):
        super().__init__()
        self.icon, self.name, self.on = icon, name, on
        self.setFixedSize(QSize(104, 50))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        colour = QColor(theme.TEXT if self.on else theme.TEXT_DIM)
        widgets.draw_icon(p, self.icon, QRectF(self.width() / 2 - 11, 4, 22, 22), colour, 1.6)
        p.setPen(colour)
        p.setFont(font(10.5, True))
        p.drawText(QRectF(0, 28, self.width(), 14), Qt.AlignmentFlag.AlignCenter, self.name)
        if self.on:
            bar = QRectF(self.width() / 2 - 22, self.height() - 4, 44, 3)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(theme.family_gradient(bar.left(), 0, bar.right(), 0))
            p.drawRoundedRect(bar, 1.5, 1.5)


def foot(page, left, right):
    f = QFrame()
    f.setObjectName("foot")
    f.setStyleSheet(f"QFrame#foot {{ background: {theme.TAB_FRAME}; border-top: 1px solid {theme.PANEL_EDGE}; }}")
    lay = QHBoxLayout(f)
    lay.setContentsMargins(16, 2, 16, 2)
    l, r = dim(left), dim(right)
    l.setMinimumWidth(340)
    r.setMinimumWidth(340)
    r.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    lay.addWidget(l)
    lay.addStretch(1)
    for icon, name in (("timeline", "EDIT"), ("wheels", "COLOR"), ("volume", "AUDIO"),
                       ("render", "DELIVER")):
        lay.addWidget(PageKey(icon, name, name == page))
    lay.addStretch(1)
    lay.addWidget(r)
    return f


def window(subtitle, body, page, left, right, size=(1640, 1000)):
    w = QWidget()
    w.setObjectName("win")
    w.setStyleSheet(f"QWidget#win {{ background: {theme.BACKGROUND}; }}")
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(0)
    lay.addWidget(widgets.Header(subtitle))
    wrap = QWidget()
    wl = QVBoxLayout(wrap)
    wl.setContentsMargins(10, 10, 10, 8)
    wl.addWidget(body)
    lay.addWidget(wrap, 1)
    lay.addWidget(foot(page, left, right))
    w.resize(*size)
    return w


def shoot(widget, name):
    widget.show()
    app.processEvents()
    widget.grab().save(str(out / name))
    widget.close()


# ----------------------------------------------------------------------------------------------- 1. EDIT
def edit_page():
    body = QWidget()
    v = QVBoxLayout(body)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(8)
    top = QHBoxLayout()
    top.setSpacing(8)
    pool = media_pool()
    pool.setFixedWidth(318)
    top.addWidget(pool)
    top.addWidget(viewer("Timeline viewer", tc(int(31.4 * FPS)), Picture(0.55, title=None),
                         "A002_C001.mov · FIT"), 1)
    ins = inspector()
    ins.setFixedWidth(330)
    top.addWidget(ins)
    v.addLayout(top, 11)
    tl = panel("tl")
    tv = QVBoxLayout(tl)
    tv.setContentsMargins(10, 8, 10, 8)
    tv.setSpacing(6)
    tv.addLayout(timeline_bar())
    tv.addWidget(Timeline(), 1)
    v.addWidget(tl, 9)
    return window("VIDEO EDITOR  ·  WEDDING FILM", body, "EDIT", "6 CLIPS · 2 BINS · PROXIES READY",
                  "PLAYBACK 25.0 FPS · PROXY 960 × 540")


# ----------------------------------------------------------------------------------------------- 2. COLOR
class Waveform(QWidget):
    """A luma waveform scope: each column of the picture's brightness, drawn in pearl with orange peaks."""

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(30, 8, -8, -8)
        p.fillRect(QRectF(self.rect()), QColor("#08060A"))
        p.setFont(font(9))
        for i, lv in enumerate((1023, 768, 512, 256, 0)):
            y = r.top() + r.height() * i / 4
            p.setPen(QPen(QColor(255, 255, 255, 30), 1))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            p.setPen(QColor("#8A8A92"))
            p.drawText(QRectF(0, y - 7, 26, 14), Qt.AlignmentFlag.AlignRight, str(lv))
        import random
        rnd = random.Random(4)
        for col in range(int(r.width())):
            t = col / r.width()
            hills = 0.18 + 0.05 * math.sin(t * 9)
            sky = 0.45 + 0.3 * math.exp(-((t - 0.55) ** 2) / 0.02)
            for _ in range(10):
                val = rnd.choice((hills, sky, sky * 0.8, 0.62)) + rnd.uniform(-0.04, 0.04)
                y = r.bottom() - r.height() * min(1, max(0, val))
                c = QColor(ORANGE if val > 0.7 else "#F2ECE4")
                c.setAlphaF(0.35)
                p.setPen(QPen(c, 1))
                p.drawPoint(QPointF(r.left() + col, y))


class Wheel(QWidget):
    """A grading wheel. The family keeps the colour circle out (no blue or green on screen): a grey wheel with
    the hue directions marked (R, YL, G, CY, B, MG as letters), the puck in orange, the master ring under it."""

    def __init__(self, name, puck, values, master):
        super().__init__()
        self.name, self.puck, self.values, self.master = name, puck, values, master
        self.setMinimumSize(200, 250)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QColor(theme.TEXT))
        p.setFont(font(11, True))
        p.drawText(QRectF(0, 0, self.width(), 18), Qt.AlignmentFlag.AlignCenter, self.name)
        d = min(self.width() - 20, self.height() - 92)
        c = QPointF(self.width() / 2, 24 + d / 2)
        rad = d / 2
        g = QRadialGradient(c, rad)
        g.setColorAt(0, QColor("#2A2630"))
        g.setColorAt(1, QColor("#121014"))
        p.setPen(QPen(QColor(theme.PANEL_EDGE), 1.2))
        p.setBrush(g)
        p.drawEllipse(c, rad, rad)
        p.setFont(font(9, True))
        for i, lab in enumerate(("R", "YL", "G", "CY", "B", "MG")):
            a = math.radians(-90 + 103 + i * 60)        # R at about 13 o'clock, as Resolve's vectors
            pt = QPointF(c.x() + math.cos(a) * (rad - 11), c.y() + math.sin(a) * (rad - 11))
            p.setPen(QColor("#8A8A92"))
            p.drawText(QRectF(pt.x() - 10, pt.y() - 7, 20, 14), Qt.AlignmentFlag.AlignCenter, lab)
            inner = QPointF(c.x() + math.cos(a) * (rad - 22), c.y() + math.sin(a) * (rad - 22))
            p.setPen(QPen(QColor(255, 255, 255, 40), 1))
            p.drawLine(c, inner)
        p.setPen(QPen(QColor(255, 255, 255, 60), 1))
        p.drawLine(QPointF(c.x() - 6, c.y()), QPointF(c.x() + 6, c.y()))
        p.drawLine(QPointF(c.x(), c.y() - 6), QPointF(c.x(), c.y() + 6))
        pk = QPointF(c.x() + self.puck[0] * rad * 0.7, c.y() + self.puck[1] * rad * 0.7)
        p.setPen(QPen(QColor(255, 122, 26, 160), 1.5))
        p.drawLine(c, pk)
        p.setPen(QPen(QColor("#FFFFFF"), 2))
        p.setBrush(QColor(ORANGE))
        p.drawEllipse(pk, 7, 7)
        y = 24 + d + 10
        p.setFont(font(10.5))
        p.setPen(QColor(theme.TEXT))
        p.drawText(QRectF(0, y, self.width(), 16), Qt.AlignmentFlag.AlignCenter, self.values)
        track = QRectF(20, y + 26, self.width() - 40, 4)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.WIDGET))
        p.drawRoundedRect(track, 2, 2)
        x = track.left() + track.width() * self.master
        p.setBrush(theme.family_gradient(track.left(), 0, x, 0))
        p.drawRoundedRect(QRectF(track.left(), track.top(), x - track.left(), track.height()), 2, 2)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(x, track.center().y()), 6, 6)


class Curves(QWidget):
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(4, 4, -4, -4)
        p.fillRect(r, QColor("#121014"))
        p.setPen(QPen(QColor(255, 255, 255, 28), 1))
        for i in range(1, 4):
            p.drawLine(QPointF(r.left() + r.width() * i / 4, r.top()), QPointF(r.left() + r.width() * i / 4, r.bottom()))
            p.drawLine(QPointF(r.left(), r.top() + r.height() * i / 4), QPointF(r.right(), r.top() + r.height() * i / 4))
        p.setPen(QPen(QColor(255, 255, 255, 50), 1, Qt.PenStyle.DashLine))
        p.drawLine(r.bottomLeft(), r.topRight())
        pts = [(0, 0), (0.25, 0.2), (0.5, 0.52), (0.75, 0.8), (1, 1)]
        path = QPainterPath(QPointF(r.left(), r.bottom()))
        q = [QPointF(r.left() + r.width() * x, r.bottom() - r.height() * y) for x, y in pts]
        for i in range(1, len(q)):
            a, b = q[i - 1], q[i]
            path.cubicTo(QPointF((a.x() + b.x()) / 2, a.y()), QPointF((a.x() + b.x()) / 2, b.y()), b)
        p.setPen(QPen(QColor("#F2ECE4"), 2))
        p.drawPath(path)
        p.setBrush(QColor(ORANGE))
        p.setPen(QPen(QColor("#FFFFFF"), 1.5))
        for pt in q[1:-1]:
            p.drawEllipse(pt, 5, 5)


class ClipStrip(QWidget):
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        x = 4
        for i, (name, vv, frames) in enumerate(CLIPS[:5]):
            r = QRectF(x, 4, 150, 84)
            path = QPainterPath()
            path.addRoundedRect(r, 5, 5)
            p.save()
            p.setClipPath(path)
            scene(p, r, vv, 1.0 if i < 2 else 0.0)
            p.restore()
            if i == 2:
                p.setPen(QPen(theme.family_gradient(r.left(), 0, r.right(), 0), 2.5))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(r, 5, 5)
            p.setPen(QColor(theme.TEXT))
            p.setFont(font(10, True))
            p.drawText(QRectF(x, 92, 150, 14), Qt.AlignmentFlag.AlignLeft, f"{i + 1:02d}   {tc([0, 225, 525, 1025, 1450][i])}")
            p.setPen(QColor(theme.TEXT_DIM))
            p.setFont(font(10))
            p.drawText(QRectF(x, 106, 150, 14), Qt.AlignmentFlag.AlignLeft, name + ("  · GRADED" if i < 2 else ""))
            x += 162


def color_page():
    body = QWidget()
    v = QVBoxLayout(body)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(8)
    top = QHBoxLayout()
    top.setSpacing(8)
    top.addWidget(viewer("Viewer", tc(int(31.4 * FPS)), Picture(0.55, split=True), "SPLIT · BEFORE / AFTER"), 1)
    scopes = panel("scopes")
    scopes.setFixedWidth(470)
    sv = QVBoxLayout(scopes)
    sv.setContentsMargins(12, 10, 12, 10)
    h = QHBoxLayout()
    h.addWidget(heading("Scopes"))
    h.addStretch(1)
    for i, t in enumerate(("WAVEFORM", "HISTOGRAM", "VECTOR")):
        lab = QLabel(t)
        lab.setStyleSheet(f"QLabel {{ color: {theme.TEXT if i == 0 else theme.TEXT_DIM}; font-size: 10.5px; "
                          f"font-weight: 600; padding-bottom: 3px; border-bottom: 2px solid "
                          f"{ORANGE if i == 0 else 'transparent'}; }}")
        h.addWidget(lab)
    sv.addLayout(h)
    sv.addWidget(Waveform(), 1)
    top.addWidget(scopes)
    v.addLayout(top, 10)
    strip = panel("strip")
    sl = QVBoxLayout(strip)
    sl.setContentsMargins(10, 6, 10, 6)
    cs = ClipStrip()
    cs.setFixedHeight(124)
    sl.addWidget(cs)
    v.addWidget(strip)
    bottom = QHBoxLayout()
    bottom.setSpacing(8)
    prim = panel("prim")
    pv = QVBoxLayout(prim)
    pv.setContentsMargins(14, 10, 14, 10)
    ph = QHBoxLayout()
    ph.addWidget(heading("Primaries · wheels"))
    ph.addStretch(1)
    for lab, val in (("TEMP", "+320"), ("TINT", "+4"), ("CONTRAST", "1.080"), ("SAT", "56.0")):
        ph.addWidget(field(lab))
        x = QLabel(val)
        x.setStyleSheet(f"QLabel {{ color: {ORANGE}; font-weight: 600; padding-right: 12px; }}")
        ph.addWidget(x)
    ph.addWidget(widgets.SmallKey("refresh", "Reset"))
    pv.addLayout(ph)
    wl = QHBoxLayout()
    for name, puck, values, master in (("LIFT", (-0.25, 0.2), "R -0.02  G 0.00  B 0.03", 0.48),
                                       ("GAMMA", (0.15, -0.1), "R 0.01  G 0.00  B -0.01", 0.52),
                                       ("GAIN", (0.3, -0.25), "R 1.06  G 1.01  B 0.95", 0.58),
                                       ("OFFSET", (0.0, 0.0), "R 25.0  G 25.0  B 25.0", 0.5)):
        wl.addWidget(Wheel(name, puck, values, master))
    pv.addLayout(wl, 1)
    bottom.addWidget(prim, 1)
    cur = panel("cur")
    cur.setFixedWidth(360)
    cv = QVBoxLayout(cur)
    cv.setContentsMargins(14, 10, 14, 10)
    ch = QHBoxLayout()
    ch.addWidget(heading("Curves"))
    ch.addStretch(1)
    ch.addWidget(dim("LUMA"))
    cv.addLayout(ch)
    cv.addWidget(Curves(), 1)
    lut = QHBoxLayout()
    lut.addWidget(field("LUT"))
    combo = QComboBox()
    combo.addItems(["Film look (warm).cube"])
    lut.addWidget(combo, 1)
    cv.addLayout(lut)
    bottom.addWidget(cur)
    v.addLayout(bottom, 9)
    return window("VIDEO EDITOR  ·  WEDDING FILM", body, "COLOR", "CLIP 03 OF 05 · 2 GRADED",
                  "COPY GRADE · CTRL+C  /  CTRL+V")


# ----------------------------------------------------------------------------------------------- 3. DELIVER
class Progress(QWidget):
    def __init__(self, frac):
        super().__init__()
        self.frac = frac
        self.setFixedHeight(8)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.WIDGET))
        p.drawRoundedRect(r, 4, 4)
        d = QRectF(r.left(), r.top(), r.width() * self.frac, r.height())
        p.setBrush(theme.family_gradient(d.left(), 0, d.right(), 0))
        p.drawRoundedRect(d, 4, 4)


def job(title, detail, frac=None, state=""):
    f = QFrame()
    f.setObjectName("job")
    f.setStyleSheet(f"QFrame#job {{ background: {theme.WIDGET}; border-radius: 6px; }}")
    v = QVBoxLayout(f)
    v.setContentsMargins(12, 10, 12, 10)
    v.setSpacing(5)
    h = QHBoxLayout()
    t = QLabel(title)
    t.setStyleSheet(f"QLabel {{ color: {theme.TEXT}; font-weight: 600; }}")
    h.addWidget(t)
    h.addStretch(1)
    s = QLabel(state)
    s.setStyleSheet(f"QLabel {{ color: {ORANGE}; font-weight: 600; font-size: 10.5px; }}")
    h.addWidget(s)
    v.addLayout(h)
    v.addWidget(dim(detail))
    if frac is not None:
        v.addWidget(Progress(frac))
    return f


def deliver_page():
    body = QWidget()
    v = QHBoxLayout(body)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(8)
    st = panel("settings")
    st.setFixedWidth(430)
    sv = QVBoxLayout(st)
    sv.setContentsMargins(16, 12, 16, 12)
    sv.setSpacing(10)
    sv.addWidget(heading("Render settings"))
    presets = QGridLayout()
    presets.setSpacing(6)
    for i, (name, on) in enumerate((("YOUTUBE 1080P", True), ("YOUTUBE 4K", False), ("PRORES MASTER", False),
                                    ("H.265 SMALL", False), ("AUDIO ONLY", False), ("CUSTOM", False))):
        lab = QLabel(name)
        lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lab.setFixedHeight(34)
        lab.setStyleSheet(f"QLabel {{ background: {theme.qss_gradient() if on else theme.BUTTON}; color: "
                          f"{'#FFFFFF' if on else theme.ON_DARK}; border-radius: 6px; font-size: 10.5px; "
                          f"font-weight: 600; }}")
        presets.addWidget(lab, i // 3, i % 3)
    sv.addLayout(presets)
    g = QGridLayout()
    g.setHorizontalSpacing(12)
    g.setVerticalSpacing(8)
    rows = [("File name", QLineEdit("Wedding film – final")), ("Location", QLineEdit(r"D:\Videos\Exports"))]
    for label, items in (("Format", ["MP4", "QuickTime (MOV)", "Matroska (MKV)"]),
                         ("Video codec", ["H.264", "H.265 (HEVC)", "ProRes 422 HQ", "AV1"]),
                         ("Resolution", ["1920 × 1080 HD", "3840 × 2160 UHD", "1280 × 720"]),
                         ("Frame rate", ["25 (timeline)"]), ("Encoder", ["Hardware (NVENC) when there", "Software"]),
                         ("Audio", ["AAC · 320 kb/s · stereo", "PCM · 24-bit"])):
        c = QComboBox()
        c.addItems(items)
        rows.append((label, c))
    for i, (label, w) in enumerate(rows):
        g.addWidget(field(label), i, 0)
        g.addWidget(w, i, 1)
    sv.addLayout(g)
    q = QHBoxLayout()
    q.addWidget(field("Quality"))
    q.addWidget(Knob("", "CRF 18", 0.72), 1)
    sv.addLayout(q)
    rr = QHBoxLayout()
    rr.addWidget(field("Range"))
    a = QRadioButton("Entire timeline")
    a.setChecked(True)
    rr.addWidget(a)
    rr.addWidget(QRadioButton("In / out range"))
    rr.addStretch(1)
    sv.addLayout(rr)
    sv.addWidget(QCheckBox("Open in PR7-M when done"))
    sv.addStretch(1)
    add = QPushButton("ADD TO RENDER QUEUE")
    add.setProperty("kind", "primary")
    add.setFixedHeight(40)
    add.setStyleSheet(f"QPushButton {{ background: {theme.qss_gradient()}; color: #FFFFFF; border: none; "
                      f"border-radius: 6px; font-weight: 600; }}")
    sv.addWidget(add)
    v.addWidget(st)
    mid = QVBoxLayout()
    mid.addWidget(viewer("Timeline 1", tc(int(46.2 * FPS)), Picture(0.8), "RENDERING · 1920 × 1080", at=0.62), 1)
    v.addLayout(mid, 1)
    qp = panel("queue")
    qp.setFixedWidth(380)
    qv = QVBoxLayout(qp)
    qv.setContentsMargins(14, 12, 14, 12)
    qv.setSpacing(8)
    qh = QHBoxLayout()
    qh.addWidget(heading("Render queue"))
    qh.addStretch(1)
    qh.addWidget(dim("3 JOBS"))
    qv.addLayout(qh)
    qv.addWidget(job("Wedding film – final.mp4", "YouTube 1080p · H.264 · 00:01:15:00", 0.62,
                     "62 % · 01:14 LEFT"))
    qv.addWidget(job("Wedding film – master.mov", "ProRes 422 HQ · 1920 × 1080", None, "WAITING"))
    qv.addWidget(job("Teaser – 30 s.mp4", "H.265 · 1280 × 720 · done in 00:42", 1.0, "DONE · OPEN"))
    qv.addStretch(1)
    ra = QPushButton("RENDER ALL")
    ra.setFixedHeight(40)
    ra.setStyleSheet(f"QPushButton {{ background: {theme.qss_gradient()}; color: #FFFFFF; border: none; "
                     f"border-radius: 6px; font-weight: 600; }}")
    qv.addWidget(ra)
    v.addWidget(qp)
    return window("VIDEO EDITOR  ·  WEDDING FILM", body, "DELIVER", "RENDERING 1 OF 2 · 92 FPS",
                  r"D:\Videos\Exports")


theme.set_finish("obsidian")
style()
if __name__ == "__main__":        # tools/screenshots.py imports this file for `scene`
    out.mkdir(parents=True, exist_ok=True)
    shoot(edit_page(), "1_edit.png")
    theme.set_finish("aurora")
    style()
    shoot(color_page(), "2_color.png")
    theme.set_finish("obsidian")
    style()
    shoot(deliver_page(), "3_deliver.png")
    print("mock-up written to", out)
