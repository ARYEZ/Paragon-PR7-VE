"""Mock-up pictures of PR7-VE, drawn offscreen in the family theme (the project and its footage are made up):
QT_SCALE_FACTOR=2 python tools/mockup.py OUT_DIR

1_edit.png      EDIT page: media pool, viewer, inspector, the timeline (V1 / V2 / A1 / A2, a dissolve, a title) (OBSIDIAN)
2_color.png     COLOR page: viewer, luma waveform, clips, LIFT / GAMMA / GAIN / OFFSET, curves and LUT (AURORA)
3_deliver.png   DELIVER page: render settings with presets, viewer, the render queue (OBSIDIAN)
4_audio.png     AUDIO page: viewer, the chosen track's EQ, loudness, the audio timeline with volume lines, the mixer (OBSIDIAN)
5_titles.png    EDIT page with titles: the Effects library's TITLES, a lower third in the viewer and on V3, the
                Inspector's TITLE tab (OBSIDIAN)
6_keyframes.png EDIT page with keyframes: a push-in on A002_C001 (zoom, position, a fade out): the inspector's
                keyframe keys, the motion path in the viewer, the clip's keyframe lane with the easing menu (OBSIDIAN)
7_speed.png     EDIT page with speed: A002_C001's retime controls (Ctrl+R): speed points cutting it into 100 % / 50 %
                / 200 % / FREEZE / 100 % segments, a segment's ▾ menu open; the inspector's SPEED section (OBSIDIAN)
7_speed_dialog.png  Change Clip Speed (R) over the EDIT page (OBSIDIAN)
8_transitions.png   EDIT page with transitions: the Effects library's TRANSITIONS (video wipes, dissolves, push / slide;
                audio cross fades), an edge wipe in the viewer, the inspector's TRANSITION section, transitions on V1's
                cuts with cross fades on A1, the selected one's right-click menu (OBSIDIAN)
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
    p.setClipRect(r, Qt.ClipOperation.IntersectClip)      # inside any clip the caller set (a zoomed shot)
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


def viewer(title, timecode, picture, info="", at=0.42, inout=True):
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
    v.addLayout(transport(timecode, "IN 00:00:06:12   OUT 00:00:21:03" if inout else ""))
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
        if self.key is None:                     # a value that isn't keyframed (a transition's)
            return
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
    WEIGHTS: dict = {}            # a lane's height in tracks (the keyframe lane is taller)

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
        unit = (self.height() - self.RULER - 6) / sum(self.WEIGHTS.get(n, 1) for n, _k in TRACKS)
        # ruler
        p.fillRect(QRectF(self.HEAD, 0, self.width() - self.HEAD, self.RULER), QColor(theme.TAB_FRAME))
        p.setFont(font(9.5 if False else 10))
        for s in range(0, 76, 1):
            x = self.x_of(s * FPS)
            big = s % 5 == 0
            if x < self.HEAD:                    # zoomed in: off the left of the track area
                continue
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
            lane_h = unit * self.WEIGHTS.get(name, 1)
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
        p.setClipRect(QRectF(self.HEAD, 0, self.width() - self.HEAD, self.height()))   # clips stay off the heads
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
        p.setClipPath(path, Qt.ClipOperation.IntersectClip)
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
        p.setClipPath(path, Qt.ClipOperation.IntersectClip)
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


# ----------------------------------------------------------------------------------------------- 4. AUDIO
DB_MARKS = (6, 0, -6, -12, -18, -24, -36, -48)


def db_y(db, top, bottom, lo=-60.0, hi=6.0):
    """A meter / fader scale: dB to a height, stretched near 0 dB as Fairlight's are."""
    t = ((max(lo, min(hi, db)) - lo) / (hi - lo)) ** 1.6
    return bottom - (bottom - top) * t


def meter_bar(p, r, level_db, hold_db):
    """One channel's meter: onyx well, the family gradient (orange low, red at the top) up to the level."""
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#050405"))
    p.drawRoundedRect(r, 2, 2)
    y = db_y(level_db, r.top(), r.bottom())
    g = QLinearGradient(0, r.bottom(), 0, r.top())
    g.setColorAt(0.0, QColor(PEACH))
    g.setColorAt(0.55, QColor(ORANGE))
    g.setColorAt(0.85, QColor("#D42E2A"))
    g.setColorAt(1.0, QColor("#DE0639"))
    p.setBrush(g)
    p.drawRoundedRect(QRectF(r.left(), y, r.width(), r.bottom() - y), 1.5, 1.5)
    hy = db_y(hold_db, r.top(), r.bottom())
    p.fillRect(QRectF(r.left(), hy - 1, r.width(), 2), QColor("#FFFFFF"))


class Strip(QWidget):
    """A mixer channel strip: name, EQ and DYNAMICS thumbnails, pan, the fader beside the meters, M / S."""

    def __init__(self, name, fader, pan, levels, eq=True, dyn=False, mute=False, solo=False, selected=False,
                 main=False):
        super().__init__()
        self.name, self.fader, self.pan, self.levels = name, fader, pan, levels
        self.eq, self.dyn, self.mute, self.solo, self.selected, self.main = eq, dyn, mute, solo, selected, main
        self.setMinimumWidth(96)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(3, 0, -3, 0)
        p.setPen(QPen(QColor(theme.PANEL_EDGE), 1))
        p.setBrush(QColor(theme.WIDGET))
        p.drawRoundedRect(r, 6, 6)
        if self.selected:
            p.setPen(QPen(theme.family_gradient(r.left(), 0, r.right(), 0), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 6, 6)
        x0, w = r.left() + 8, r.width() - 16
        y = r.top() + 8
        # EQ and DYNAMICS thumbnails
        for label, on, kind in (("EQ", self.eq, "eq"), ("DYNAMICS", self.dyn, "dyn")):
            box = QRectF(x0, y, w, 34)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#050405"))
            p.drawRoundedRect(box, 4, 4)
            p.setPen(QColor(theme.TEXT if on else theme.TEXT_DIM))
            p.setFont(font(8.5, True))
            p.drawText(box.adjusted(5, 2, 0, 0), Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft, label)
            path = QPainterPath()
            n = 24
            for i in range(n + 1):
                t = i / n
                xx = box.left() + 4 + (box.width() - 8) * t
                if kind == "eq":
                    v = (-0.9 * math.exp(-((t - 0.05) / 0.06) ** 2) + 0.35 * math.exp(-((t - 0.45) / 0.12) ** 2)
                         + 0.25 * (t > 0.8) * (t - 0.8) / 0.2) if on else 0
                    yy = box.center().y() + 6 - v * 9
                else:
                    yy = box.bottom() - 4 - (box.height() - 16) * (t if t < 0.6 or not on else 0.6 + (t - 0.6) / 4)
                (path.moveTo if i == 0 else path.lineTo)(xx, yy)
            p.setPen(QPen(QColor(ORANGE if on else theme.TEXT_DIM), 1.4))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
            y += 40
        # pan
        c = QPointF(r.center().x(), y + 18)
        p.setPen(QPen(QColor(theme.BUTTON_HOVER), 3))
        p.drawArc(QRectF(c.x() - 15, c.y() - 15, 30, 30), -45 * 16, 270 * 16)
        if not self.main:
            span = -135 * self.pan
            p.setPen(QPen(theme.family_gradient(c.x() - 15, 0, c.x() + 15, 0), 3))
            p.drawArc(QRectF(c.x() - 15, c.y() - 15, 30, 30), 90 * 16, int(span * 16))
            a = math.radians(90 - 135 * self.pan)
            p.setPen(QPen(QColor("#FFFFFF"), 2))
            p.drawLine(c, c + QPointF(11 * math.cos(a), -11 * math.sin(a)))
        p.setPen(QColor(theme.TEXT_DIM))
        p.setFont(font(9, True))
        pan_txt = "STEREO" if self.main else ("C" if abs(self.pan) < 0.01 else
                                               f"{'L' if self.pan < 0 else 'R'}{abs(self.pan) * 100:.0f}")
        p.drawText(QRectF(r.left(), c.y() + 16, r.width(), 14), Qt.AlignmentFlag.AlignCenter, "PAN  " + pan_txt)
        y = c.y() + 36
        # fader + meters
        bottom = r.bottom() - 78
        scale_x = x0 + 2
        p.setFont(font(8))
        for db in DB_MARKS:
            yy = db_y(db, y + 6, bottom - 6)
            p.setPen(QColor(theme.TEXT_DIM))
            p.drawText(QRectF(scale_x - 4, yy - 6, 20, 12), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       f"{db:+d}" if db > 0 else str(db))
        slot = QRectF(x0 + 36, y + 6, 4, bottom - y - 12)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#050405"))
        p.drawRoundedRect(slot, 2, 2)
        fy = db_y(self.fader, slot.top(), slot.bottom())
        cap = QRectF(slot.center().x() - 11, fy - 8, 22, 16)
        g = QLinearGradient(0, cap.top(), 0, cap.bottom())
        g.setColorAt(0, QColor("#4A4A50")); g.setColorAt(1, QColor("#222226"))
        p.setBrush(g)
        p.setPen(QPen(QColor("#5A5A60"), 1))
        p.drawRoundedRect(cap, 3, 3)
        p.setPen(QPen(theme.family_gradient(cap.left(), 0, cap.right(), 0), 2))
        p.drawLine(QPointF(cap.left() + 3, fy), QPointF(cap.right() - 3, fy))
        mx = x0 + 58
        for i, (lvl, hold) in enumerate(self.levels):
            meter_bar(p, QRectF(mx + i * 9, y + 6, 7, bottom - y - 12), lvl, hold)
        p.setPen(QColor(theme.TEXT))
        p.setFont(font(11, True))
        p.drawText(QRectF(r.left(), bottom + 2, r.width(), 18), Qt.AlignmentFlag.AlignCenter,
                   f"{self.fader:+.1f}" if self.fader else "0.0")
        # M / S
        if not self.main:
            for i, (k, on) in enumerate((("M", self.mute), ("S", self.solo))):
                b = QRectF(x0 + i * (w / 2 + 2), bottom + 24, w / 2 - 2, 22)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(theme.family_gradient(b.left(), 0, b.right(), 0) if on else QColor(theme.BUTTON))
                p.drawRoundedRect(b, 4, 4)
                p.setPen(QColor("#FFFFFF" if on else theme.ON_DARK))
                p.setFont(font(10, True))
                p.drawText(b, Qt.AlignmentFlag.AlignCenter, k)
        name = QRectF(r.left() + 4, r.bottom() - 26, r.width() - 8, 22)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.family_gradient(name.left(), 0, name.right(), 0, brightness=theme.DIM) if self.main
                   else QColor(theme.BUTTON))
        p.drawRoundedRect(name, 4, 4)
        p.setPen(QColor("#FFFFFF" if self.main else theme.ON_DARK))
        p.setFont(font(10, True))
        p.drawText(name, Qt.AlignmentFlag.AlignCenter, self.name)


class EQGraph(QWidget):
    """The chosen track's EQ: the response curve over a log frequency grid, a puck per band."""

    BANDS = [("HP", 80, 0, "#8A8A92"), ("1", 180, -3.0, ORANGE), ("2", 900, 0.0, ORANGE), ("3", 3200, 2.5, ORANGE),
             ("4", 10000, 1.5, ORANGE)]

    def x_of(self, r, f):
        return r.left() + r.width() * (math.log10(f) - math.log10(20)) / (math.log10(20000) - math.log10(20))

    def y_of(self, r, db):
        return r.center().y() - db / 18 * r.height() / 2

    def response(self, f):
        hp = -12 * max(0.0, math.log2(80 / f)) if f < 80 else 0
        g = 0.0
        g += -3.0 / (1 + (f / 180) ** 2)                               # low shelf
        g += 2.5 * math.exp(-(math.log2(f / 3200) / 0.9) ** 2)         # presence
        g += 1.5 / (1 + (10000 / f) ** 2)                              # air
        return max(-18, hp + g)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(26, 6, -6, -18)
        p.fillRect(r, QColor("#050405"))
        p.setFont(font(8.5))
        for f, lab in ((50, "50"), (100, "100"), (200, "200"), (500, "500"), (1000, "1K"), (2000, "2K"),
                       (5000, "5K"), (10000, "10K")):
            x = self.x_of(r, f)
            p.setPen(QPen(QColor(theme.PANEL_EDGE), 1))
            p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
            p.setPen(QColor(theme.TEXT_DIM))
            p.drawText(QRectF(x - 20, r.bottom() + 2, 40, 14), Qt.AlignmentFlag.AlignCenter, lab)
        for db in (12, 6, 0, -6, -12):
            y = self.y_of(r, db)
            p.setPen(QPen(QColor(theme.PANEL_EDGE if db else theme.BUTTON_HOVER), 1))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            p.setPen(QColor(theme.TEXT_DIM))
            p.drawText(QRectF(0, y - 6, 22, 12), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       f"{db:+d}" if db else "0")
        # the sound's spectrum, faint, under the curve
        spec = QPainterPath()
        spec.moveTo(r.left(), r.bottom())
        for i in range(121):
            t = i / 120
            v = 0.55 - 0.45 * t + 0.08 * math.sin(i * 0.9) * math.sin(i * 0.23) + 0.1 * math.exp(-((t - 0.3) / 0.1) ** 2)
            spec.lineTo(r.left() + r.width() * t, r.bottom() - r.height() * max(0.02, v))
        spec.lineTo(r.right(), r.bottom())
        spec.closeSubpath()
        p.fillPath(spec, QColor(244, 180, 154, 40))
        curve = QPainterPath()
        for i in range(201):
            f = 20 * 1000 ** (i / 200)
            (curve.moveTo if i == 0 else curve.lineTo)(self.x_of(r, f), self.y_of(r, self.response(f)))
        under = QPainterPath(curve)
        under.lineTo(r.right(), self.y_of(r, 0))
        under.lineTo(r.left(), self.y_of(r, 0))
        under.closeSubpath()
        fill = theme.family_gradient(r.left(), 0, r.right(), 0, brightness=theme.DIM)
        p.setOpacity(0.35)
        p.fillPath(under, fill)
        p.setOpacity(1)
        p.setPen(QPen(theme.family_gradient(r.left(), 0, r.right(), 0), 2.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(curve)
        for name, f, db, col in self.BANDS:
            c = QPointF(self.x_of(r, f), self.y_of(r, self.response(f) if name == "HP" else db))
            p.setPen(QPen(QColor("#FFFFFF"), 1.5))
            p.setBrush(QColor(col))
            p.drawEllipse(c, 9, 9)
            p.setPen(QColor("#FFFFFF"))
            p.setFont(font(8.5, True))
            p.drawText(QRectF(c.x() - 9, c.y() - 9, 18, 18), Qt.AlignmentFlag.AlignCenter, name)


class GainReduction(QWidget):
    """The compressor's transfer curve with the threshold, and how much it's turning down now."""

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0, 4, -26, -4)
        r.setWidth(min(r.width(), r.height()))
        p.fillRect(r, QColor("#050405"))
        p.setPen(QPen(QColor(theme.PANEL_EDGE), 1))
        for i in range(1, 4):
            p.drawLine(QPointF(r.left() + r.width() * i / 4, r.top()), QPointF(r.left() + r.width() * i / 4, r.bottom()))
            p.drawLine(QPointF(r.left(), r.top() + r.height() * i / 4), QPointF(r.right(), r.top() + r.height() * i / 4))
        th = 0.62
        path = QPainterPath()
        path.moveTo(r.bottomLeft())
        path.lineTo(r.left() + r.width() * th, r.bottom() - r.height() * th)
        path.lineTo(r.right(), r.bottom() - r.height() * (th + (1 - th) / 3))
        p.setPen(QPen(QColor(theme.TEXT_DIM), 1, Qt.PenStyle.DashLine))
        p.drawLine(r.bottomLeft(), r.topRight())
        p.setPen(QPen(theme.family_gradient(r.left(), 0, r.right(), 0), 2))
        p.drawPath(path)
        gr = QRectF(r.right() + 10, r.top(), 8, r.height())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#050405"))
        p.drawRoundedRect(gr, 2, 2)
        p.setBrush(QColor(ORANGE))
        p.drawRoundedRect(QRectF(gr.left(), gr.top(), gr.width(), gr.height() * 0.22), 2, 2)


class Loudness(QWidget):
    """The loudness meter: integrated / short-term / momentary LUFS, true peak, range, against the target."""

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        # a history of short-term loudness over the last minute, the target as a line
        h = QRectF(r.left(), r.top(), r.width(), r.height() - 110)
        p.fillRect(h, QColor("#050405"))
        tgt_y = h.top() + h.height() * 0.35
        hist = QPainterPath()
        hist.moveTo(h.left(), h.bottom())
        for i in range(121):
            t = i / 120
            v = 0.62 + 0.12 * math.sin(i * 0.21) + 0.06 * math.sin(i * 0.97) - (0.4 if t < 0.06 else 0)
            hist.lineTo(h.left() + h.width() * t, h.bottom() - h.height() * max(0, v))
        hist.lineTo(h.right(), h.bottom())
        hist.closeSubpath()
        p.setOpacity(0.55)
        p.fillPath(hist, theme.family_gradient(0, h.bottom(), 0, h.top(), brightness=theme.DIM))
        p.setOpacity(1)
        p.setPen(QPen(QColor("#FFFFFF"), 1, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(h.left(), tgt_y), QPointF(h.right(), tgt_y))
        p.setPen(QColor(theme.TEXT_DIM))
        p.setFont(font(8.5, True))
        p.drawText(QRectF(h.right() - 90, tgt_y - 15, 86, 12), Qt.AlignmentFlag.AlignRight, "TARGET -14")
        rows = [("INTEGRATED", "-14.6", "LUFS", True), ("SHORT TERM", "-13.1", "LUFS", False),
                ("MOMENTARY", "-11.8", "LUFS", False), ("TRUE PEAK", "-1.4", "dBTP", False),
                ("RANGE", "6.2", "LU", False)]
        y = h.bottom() + 14
        for i, (lab, val, unit, big) in enumerate(rows):
            col = i % 2 if i else 0
            if i == 0:
                p.setPen(QColor(theme.TEXT_DIM))
                p.setFont(font(9.5, True))
                p.drawText(QRectF(r.left(), y, 140, 14), Qt.AlignmentFlag.AlignLeft, lab)
                p.setPen(QColor(ORANGE))
                p.setFont(font(30, True))
                p.drawText(QRectF(r.left(), y + 14, 140, 38), Qt.AlignmentFlag.AlignLeft, val)
                p.setPen(QColor(theme.TEXT_DIM))
                p.setFont(font(10, True))
                p.drawText(QRectF(r.left() + 100, y + 30, 50, 16), Qt.AlignmentFlag.AlignLeft, unit)
                continue
            rr = QRectF(r.left() + 150 + (col ^ 1) * 0 + ((i - 1) % 2) * (r.width() - 150) / 2,
                        y + ((i - 1) // 2) * 28, (r.width() - 150) / 2, 26)
            p.setPen(QColor(theme.TEXT_DIM))
            p.setFont(font(8.5, True))
            p.drawText(rr, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, lab)
            p.setPen(QColor(theme.TEXT))
            p.setFont(font(13, True))
            p.drawText(rr.adjusted(0, 10, 0, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       f"{val} ")
            p.setPen(QColor(theme.TEXT_DIM))
            p.setFont(font(9))
            p.drawText(rr.adjusted(44, 10, 0, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, unit)


AUDIO_TRACKS = [("A1", "DIALOGUE", "mono"), ("A2", "MUSIC", "stereo"), ("A3", "EFFECTS", "stereo")]


class AudioTimeline(Timeline):
    """Fairlight's timeline: tall audio lanes, each clip with its waveform, its volume line and fade handles."""

    HEAD = 176

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(theme.DOCK_BOTTOM))
        lane_h = (self.height() - self.RULER - 6) / len(AUDIO_TRACKS)
        p.fillRect(QRectF(self.HEAD, 0, self.width() - self.HEAD, self.RULER), QColor(theme.TAB_FRAME))
        p.setFont(font(10))
        for s in range(0, 76):
            x = self.x_of(s * FPS)
            big = s % 5 == 0
            if x < self.HEAD:                    # zoomed in: off the left of the track area
                continue
            p.setPen(QPen(QColor(theme.TEXT_DIM), 1))
            p.drawLine(QPointF(x, self.RULER - (10 if big else 4)), QPointF(x, self.RULER))
            if s % 10 == 0 and s < 75:
                p.drawText(QRectF(x + 3, 2, 90, 14), Qt.AlignmentFlag.AlignLeft, tc(s * FPS))
        y = self.RULER + 3
        lanes = {}
        for i, (name, role, fmt) in enumerate(AUDIO_TRACKS):
            lane = QRectF(0, y, self.width(), lane_h - 3)
            lanes[name] = lane
            p.fillRect(QRectF(self.HEAD, lane.top(), self.width() - self.HEAD, lane.height()),
                       QColor(theme.DOCK_TOP))
            head = QRectF(4, lane.top(), self.HEAD - 10, lane.height())
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.WIDGET))
            p.drawRoundedRect(head, 5, 5)
            if i == 1:
                p.setPen(QPen(theme.family_gradient(head.left(), 0, head.right(), 0), 2))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(head.adjusted(1, 1, -1, -1), 5, 5)
            p.setPen(QColor(theme.TEXT))
            p.setFont(font(13, True))
            p.drawText(QRectF(head.left() + 10, head.top() + 8, 40, 18), Qt.AlignmentFlag.AlignLeft, name)
            p.setFont(font(10, True))
            p.drawText(QRectF(head.left() + 44, head.top() + 9, 100, 18), Qt.AlignmentFlag.AlignLeft, role)
            p.setPen(QColor(theme.TEXT_DIM))
            p.setFont(font(9))
            p.drawText(QRectF(head.left() + 10, head.top() + 28, 120, 14), Qt.AlignmentFlag.AlignLeft,
                       fmt.upper() + ("  ·  -2.0 dB" if i == 1 else "  ·  0.0 dB"))
            for j, (k, on) in enumerate((("M", False), ("S", False))):
                b = QRectF(head.left() + 10 + j * 30, head.bottom() - 30, 26, 20)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(theme.BUTTON))
                p.drawRoundedRect(b, 4, 4)
                p.setPen(QColor(theme.ON_DARK))
                p.setFont(font(9.5, True))
                p.drawText(b, Qt.AlignmentFlag.AlignCenter, k)
            meter_bar(p, QRectF(head.right() - 22, head.top() + 8, 6, head.height() - 16), -12 - i * 4, -8 - i * 3)
            meter_bar(p, QRectF(head.right() - 14, head.top() + 8, 6, head.height() - 16), -13 - i * 4, -9 - i * 3)
            y += lane_h
        shots = [(0, 9 * FPS, 0.05, "A001_C003.mov"), (9 * FPS, 22 * FPS, 0.3, "A001_C007.mov"),
                 (21 * FPS, 41 * FPS, 0.55, "A002_C001.mov"), (41 * FPS, 58 * FPS, 0.8, "A002_C004.mov")]
        for a, b, vv, name in shots:
            self.audio_clip(p, lanes["A1"], a, b, name, seed=vv)
            self.volume_line(p, lanes["A1"], a, b, 0.62)
        self.audio_clip(p, lanes["A2"], 0, 75 * FPS, "first_dance.wav", seed=2.0, fade=(3 * FPS, 6 * FPS),
                        music=True)
        # the music ducked under the dialogue's lines: a volume line with points
        lane = lanes["A2"]
        pts = [(0, 0.55), (8 * FPS, 0.55), (9 * FPS, 0.35), (40 * FPS, 0.35), (41 * FPS, 0.55), (75 * FPS, 0.55)]
        path = QPainterPath()
        for k, (f, v) in enumerate(pts):
            pt = QPointF(self.x_of(f), lane.top() + 18 + (lane.height() - 24) * (1 - v))
            (path.moveTo if k == 0 else path.lineTo)(pt)
        p.setPen(QPen(QColor("#FFFFFF"), 1.6))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        for f, v in pts[1:-1]:
            pt = QPointF(self.x_of(f), lane.top() + 18 + (lane.height() - 24) * (1 - v))
            p.setBrush(QColor(ORANGE))
            p.drawEllipse(pt, 4, 4)
        for a, b, name in ((14 * FPS, 17 * FPS, "door_close.wav"), (44 * FPS, 52 * FPS, "crowd_cheer.wav")):
            self.audio_clip(p, lanes["A3"], a, b, name, seed=a / 100)
            self.volume_line(p, lanes["A3"], a, b, 0.5)
        x = self.x_of(self.playhead)
        p.setPen(QPen(QColor(ORANGE), 1.6))
        p.drawLine(QPointF(x, self.RULER - 2), QPointF(x, self.height()))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(ORANGE))
        p.drawPolygon([QPointF(x - 7, 0), QPointF(x + 7, 0), QPointF(x + 7, 8), QPointF(x, 15), QPointF(x - 7, 8)])

    def volume_line(self, p, lane, a, b, v):
        y = lane.top() + 18 + (lane.height() - 24) * (1 - v)
        p.setPen(QPen(QColor(255, 255, 255, 170), 1.2))
        p.drawLine(QPointF(self.x_of(a) + 3, y), QPointF(self.x_of(b) - 3, y))


def audio_page():
    body = QWidget()
    v = QVBoxLayout(body)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(8)
    top = QHBoxLayout()
    top.setSpacing(8)
    vw = viewer("Timeline viewer", tc(int(31.4 * FPS)), Picture(0.55), "", inout=False)
    vw.setFixedWidth(610)
    top.addWidget(vw)
    eq = panel("eq")
    ev = QVBoxLayout(eq)
    ev.setContentsMargins(14, 10, 14, 10)
    ev.setSpacing(6)
    eh = QHBoxLayout()
    eh.addWidget(heading("EQ · A2 MUSIC"))
    eh.addStretch(1)
    for i, t in enumerate(("EQ", "DYNAMICS")):
        lab = QLabel(t)
        lab.setStyleSheet(f"QLabel {{ color: {theme.TEXT if i == 0 else theme.TEXT_DIM}; font-size: 10.5px; "
                          f"font-weight: 600; padding-bottom: 3px; border-bottom: 2px solid "
                          f"{ORANGE if i == 0 else 'transparent'}; }}")
        eh.addWidget(lab)
    ev.addLayout(eh)
    ev.addWidget(EQGraph(), 1)
    bands = QGridLayout()
    bands.setHorizontalSpacing(14)
    bands.setVerticalSpacing(0)
    for c, (name, typ, f, g) in enumerate((("HIGH PASS", "12 dB/OCT", "80 Hz", "ON"), ("BAND 1", "LOW SHELF", "180 Hz", "-3.0 dB"),
                                            ("BAND 2", "BELL", "900 Hz", "0.0 dB"), ("BAND 3", "BELL · Q 1.4", "3.2 kHz", "+2.5 dB"),
                                            ("BAND 4", "HIGH SHELF", "10 kHz", "+1.5 dB"))):
        for rr, (txt, role) in enumerate(((name, "field"), (typ, "dim"), (f + "  " + g, None))):
            lab = QLabel(txt)
            if role:
                lab.setProperty("role", role)
            else:
                lab.setStyleSheet(f"QLabel {{ color: {theme.TEXT}; font-size: 11.5px; font-weight: 600; }}")
            bands.addWidget(lab, rr, c)
    ev.addLayout(bands)
    top.addWidget(eq, 1)
    lp = panel("loud")
    lp.setFixedWidth(360)
    lv = QVBoxLayout(lp)
    lv.setContentsMargins(14, 10, 14, 10)
    lh = QHBoxLayout()
    lh.addWidget(heading("Loudness"))
    lh.addStretch(1)
    c = QComboBox()
    c.addItems(["YouTube · -14 LUFS", "EBU R128 · -23 LUFS", "Podcast · -16 LUFS"])
    lh.addWidget(c)
    lv.addLayout(lh)
    lv.addWidget(Loudness(), 1)
    keys = QHBoxLayout()
    for t, prim in (("RESET", False), ("NORMALIZE TO -14", True)):
        b = QPushButton(t)
        b.setFixedHeight(32)
        if prim:
            b.setStyleSheet(f"QPushButton {{ background: {theme.qss_gradient()}; color: #FFFFFF; border: none; "
                            f"border-radius: 6px; font-weight: 600; padding: 0 14px; }}")
        keys.addWidget(b, 1 if prim else 0)
    lv.addLayout(keys)
    top.addWidget(lp)
    v.addLayout(top, 9)
    low = QHBoxLayout()
    low.setSpacing(8)
    tl = panel("tl")
    tv = QVBoxLayout(tl)
    tv.setContentsMargins(10, 8, 10, 8)
    tv.setSpacing(6)
    bar = QHBoxLayout()
    for icon, tip, on in (("select", "Selection (A)", True), ("blade", "Blade (B)", False)):
        k = widgets.SmallKey(icon, tip, checkable=True)
        k.setChecked(on)
        bar.addWidget(k)
    bar.addSpacing(18)
    bar.addWidget(heading("Timeline 1"))
    bar.addWidget(dim("  48 kHz · STEREO · 00:01:15:00"))
    bar.addStretch(1)
    bar.addWidget(dim("CLIP A2 · first_dance.wav · FADE IN 00:03:00 · OUT 00:06:00"))
    tv.addLayout(bar)
    atl = AudioTimeline()
    tv.addWidget(atl, 1)
    low.addWidget(tl, 1)
    mx = panel("mixer")
    mv = QVBoxLayout(mx)
    mv.setContentsMargins(10, 8, 10, 10)
    mv.setSpacing(6)
    mh = QHBoxLayout()
    mh.addWidget(heading("Mixer"))
    mh.addStretch(1)
    mh.addWidget(dim("3 TRACKS · MAIN"))
    mv.addLayout(mh)
    strips = QHBoxLayout()
    strips.setSpacing(4)
    strips.addWidget(Strip("A1 DIALOGUE", 0.0, 0.0, [(-14, -8)], eq=True, dyn=True))
    strips.addWidget(Strip("A2 MUSIC", -2.0, -0.2, [(-18, -12), (-17, -11)], eq=True, dyn=False, selected=True))
    strips.addWidget(Strip("A3 EFFECTS", -4.5, 0.35, [(-30, -20), (-32, -21)], eq=False, dyn=False))
    strips.addSpacing(8)
    strips.addWidget(Strip("MAIN", 0.0, 0.0, [(-12, -1.4), (-12.5, -1.8)], eq=False, dyn=True, main=True))
    mv.addLayout(strips, 1)
    mx.setFixedWidth(500)
    low.addWidget(mx)
    v.addLayout(low, 11)
    return window("VIDEO EDITOR  ·  WEDDING FILM", body, "AUDIO", "3 AUDIO TRACKS · MAIN -14.6 LUFS",
                  "M MUTE · S SOLO · ALT+DRAG A FADE")


# ----------------------------------------------------------------------------------------------- 5. TITLES
TITLE_KINDS = [("TEXT", "text"), ("SCROLL", "scroll"), ("LOWER THIRD · LEFT", "lower_left"),
               ("LOWER THIRD · MIDDLE", "lower_mid"), ("LOWER THIRD · RIGHT", "lower_right"),
               ("TITLE CARD", "card")]


def lower_third(p: QPainter, r: QRectF, name: str, line2: str, align="left", scale=1.0):
    """A lower third: a translucent onyx band with a thin family-gradient rule, the name and a second line."""
    h = r.height() * 0.17
    w = r.width() * 0.42
    x = {"left": r.left() + r.width() * 0.07, "middle": r.center().x() - w / 2,
         "right": r.right() - r.width() * 0.07 - w}[align]
    band = QRectF(x, r.bottom() - r.height() * 0.1 - h, w, h)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(12, 10, 12, 190))
    p.drawRoundedRect(band, h * 0.08, h * 0.08)
    rule = QRectF(band.left(), band.top(), max(2.0, band.height() * 0.06), band.height())
    p.setBrush(theme.family_gradient(0, rule.top(), 0, rule.bottom()))
    p.drawRect(rule)
    f = font(max(6, int(h * 0.36)), True)
    p.setFont(f)
    p.setPen(QColor("#FFFFFF"))
    p.drawText(band.adjusted(h * 0.35, h * 0.1, -6, -h * 0.45), Qt.AlignmentFlag.AlignLeft |
               Qt.AlignmentFlag.AlignVCenter, name)
    p.setFont(font(max(5, int(h * 0.22))))
    p.setPen(QColor(244, 180, 154))
    p.drawText(band.adjusted(h * 0.35, h * 0.55, -6, -h * 0.05), Qt.AlignmentFlag.AlignLeft |
               Qt.AlignmentFlag.AlignVCenter, line2)


class TitlePicture(Picture):
    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = min(self.width(), self.height() * 16 / 9)
        r = QRectF((self.width() - w) / 2, (self.height() - w * 9 / 16) / 2, w, w * 9 / 16)
        lower_third(p, r, "EMMA & DANIEL", "June 14 · Lake Como")
        # the chosen title's box on the viewer (drag it to move, like Resolve's on-screen controls)
        band = QRectF(r.left() + r.width() * 0.07, r.bottom() - r.height() * 0.27, r.width() * 0.42, r.height() * 0.17)
        p.setPen(QPen(QColor(ORANGE), 1, Qt.PenStyle.DashLine))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(band.adjusted(-4, -4, 4, 4))
        p.setBrush(QColor(ORANGE))
        p.setPen(Qt.PenStyle.NoPen)
        for c in (band.adjusted(-4, -4, 4, 4).topLeft(), band.adjusted(-4, -4, 4, 4).topRight(),
                  band.adjusted(-4, -4, 4, 4).bottomLeft(), band.adjusted(-4, -4, 4, 4).bottomRight()):
            p.drawRect(QRectF(c.x() - 3, c.y() - 3, 6, 6))


class TitleTile(QWidget):
    """An entry in the Effects library: a little preview on onyx and its name (drag it onto the timeline)."""

    def __init__(self, name, kind, selected=False):
        super().__init__()
        self.name, self.kind, self.selected = name, kind, selected
        self.setFixedSize(138, 98)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(3, 3, self.width() - 6, 68)
        path = QPainterPath()
        path.addRoundedRect(r, 5, 5)
        p.setClipPath(path)
        if self.kind == "card":
            p.fillRect(r, QColor("#1A1214"))
        else:
            p.fillRect(r, QColor("#121014"))
            g = QLinearGradient(r.topLeft(), r.bottomLeft())
            g.setColorAt(0, QColor(60, 24, 32))
            g.setColorAt(1, QColor(28, 18, 22))
            p.fillRect(r, g)
        if self.kind.startswith("lower"):
            lower_third(p, r, "NAME", "Second line", {"lower_left": "left", "lower_mid": "middle",
                                                       "lower_right": "right"}[self.kind])
        else:
            p.setPen(QColor("#FFFFFF"))
            p.setFont(font(15 if self.kind == "card" else 13, True))
            if self.kind == "scroll":
                for i, line in enumerate(("DIRECTED BY", "A. FILMMAKER", "MUSIC", "THE BAND")):
                    p.setFont(font(7 if i % 2 == 0 else 8, i % 2 == 1))
                    p.setPen(QColor(244, 180, 154) if i % 2 == 0 else QColor("#FFFFFF"))
                    p.drawText(QRectF(r.left(), r.top() + 6 + i * 14, r.width(), 14), Qt.AlignmentFlag.AlignCenter,
                               line)
            else:
                p.drawText(r, Qt.AlignmentFlag.AlignCenter, "Aa" if self.kind == "text" else "OUR DAY")
                if self.kind == "card":
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(theme.family_gradient(r.center().x() - 20, 0, r.center().x() + 20, 0))
                    p.drawRect(QRectF(r.center().x() - 20, r.center().y() + 13, 40, 2))
        p.setClipping(False)
        if self.selected:
            p.setPen(QPen(theme.family_gradient(r.left(), 0, r.right(), 0), 2.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r, 5, 5)
        p.setPen(QColor(theme.TEXT))
        p.setFont(font(10, True))
        p.drawText(QRectF(3, 74, self.width() - 6, 20), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   self.name)


def tab_row(names, on):
    row = QHBoxLayout()
    row.setSpacing(14)
    for t in names:
        lab = QLabel(t)
        lab.setStyleSheet(f"QLabel {{ color: {theme.TEXT if t == on else theme.TEXT_DIM}; font-size: 11px; "
                          f"font-weight: 600; padding-bottom: 4px; border-bottom: 2px solid "
                          f"{ORANGE if t == on else 'transparent'}; }}")
        row.addWidget(lab)
    row.addStretch(1)
    return row


def effects_library():
    f = panel("fx")
    v = QVBoxLayout(f)
    v.setContentsMargins(12, 10, 12, 10)
    v.setSpacing(8)
    top = QHBoxLayout()
    top.addLayout(tab_row(("MEDIA POOL", "EFFECTS"), "EFFECTS"), 1)
    v.addLayout(top)
    search = QLineEdit()
    search.setPlaceholderText("Search effects")
    v.addWidget(search)
    cats = QHBoxLayout()
    cats.setSpacing(6)
    for b in ("TRANSITIONS", "TITLES", "GENERATORS"):
        lab = QLabel(b)
        on = b == "TITLES"
        lab.setStyleSheet(f"QLabel {{ background: {theme.qss_gradient() if on else theme.BUTTON}; color: "
                          f"{'#FFFFFF' if on else theme.ON_DARK}; border-radius: 4px; padding: 3px 8px; "
                          f"font-size: 10.5px; font-weight: 600; }}")
        cats.addWidget(lab)
    cats.addStretch(1)
    v.addLayout(cats)
    g = QGridLayout()
    g.setSpacing(4)
    for i, (name, kind) in enumerate(TITLE_KINDS):
        g.addWidget(TitleTile(name, kind, selected=kind == "lower_left"), i // 2, i % 2)
    v.addLayout(g)
    v.addWidget(dim("DRAG A TITLE ONTO THE TIMELINE"))
    v.addStretch(1)
    return f


class Swatches(QWidget):
    """Text colour: the chosen one large, then a row of quick picks; the last opens the colour picker."""

    def __init__(self, chosen="#FFFFFF"):
        super().__init__()
        self.chosen = chosen
        self.setFixedHeight(24)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setFont(font(10, True))
        p.setPen(QColor(theme.TEXT_DIM))
        p.drawText(QRectF(0, 0, 92, self.height()), Qt.AlignmentFlag.AlignVCenter, "COLOR")
        x = 96
        for i, c in enumerate(("#FFFFFF", "#F4E9E2", "#F4B49A", "#FF7A1A", "#F4353A", "#DE0639", "#F06292",
                               "#1A1416")):
            r = QRectF(x + i * 22, 4, 16, 16)
            p.setPen(QPen(QColor(theme.PANEL_EDGE), 1))
            p.setBrush(QColor(c))
            p.drawRoundedRect(r, 3, 3)
            if c == self.chosen:
                p.setPen(QPen(QColor(ORANGE), 2))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(r.adjusted(-2, -2, 2, 2), 4, 4)
        r = QRectF(x + 8 * 22, 4, 16, 16)
        p.setPen(QPen(QColor(theme.TEXT_DIM), 1.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, 3, 3)
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, "…")


def combo_row(label, items, value):
    row = QHBoxLayout()
    row.setSpacing(4)
    lab = QLabel(label)
    lab.setFixedWidth(92)
    lab.setStyleSheet(f"QLabel {{ color: {theme.TEXT_DIM}; font-size: 10px; font-weight: 600; }}")
    row.addWidget(lab)
    c = QComboBox()
    c.addItems(items)
    c.setCurrentText(value)
    row.addWidget(c, 1)
    return row


def align_row():
    row = QHBoxLayout()
    row.setSpacing(4)
    lab = QLabel("ALIGN")
    lab.setFixedWidth(92)
    lab.setStyleSheet(f"QLabel {{ color: {theme.TEXT_DIM}; font-size: 10px; font-weight: 600; }}")
    row.addWidget(lab)
    for i, t in enumerate(("LEFT", "CENTRE", "RIGHT")):
        b = QPushButton(t)
        b.setCheckable(True)
        b.setChecked(i == 0)
        b.setObjectName("split")
        row.addWidget(b)
    row.addStretch(1)
    return row


def title_inspector():
    f = panel("insp")
    v = QVBoxLayout(f)
    v.setContentsMargins(14, 10, 14, 10)
    v.setSpacing(8)
    top = QHBoxLayout()
    top.addWidget(heading("Inspector"))
    top.addStretch(1)
    top.addWidget(dim("LOWER THIRD · LEFT"))
    v.addLayout(top)
    v.addLayout(tab_row(("TITLE", "VIDEO", "FILE"), "TITLE"))
    text = QLabel("EMMA & DANIEL\nJune 14 · Lake Como")
    text.setStyleSheet(f"QLabel {{ background: {theme.WIDGET}; color: {theme.TEXT}; border: 1px solid "
                       f"{ORANGE}; border-radius: 5px; padding: 6px 8px; font-size: 12px; }}")
    v.addWidget(text)
    box = QVBoxLayout()
    box.setSpacing(4)
    box.addLayout(combo_row("FONT", ["Inter", "Bebas Neue", "Georgia"], "Inter"))
    box.addLayout(combo_row("STYLE", ["Regular", "SemiBold", "Bold", "Italic"], "SemiBold"))
    v.addLayout(box)
    v.addWidget(Swatches())
    v.addWidget(Knob("Size", "64", .4))
    v.addWidget(Knob("Tracking", "0.0", .5))
    v.addWidget(Knob("Line spacing", "1.10", .45))
    v.addLayout(align_row())
    v.addLayout(section("Position", [Knob("Position X", "-610", .2, key=True), Knob("Position Y", "-300", .3)]))
    v.addLayout(section("Background", [Knob("Opacity", "75 %", .75), Knob("Corner", "4", .1)]))
    v.addLayout(section("Drop shadow", [Knob("Distance", "4", .2), Knob("Softness", "8", .3)]))
    v.addStretch(1)
    return f


class TitleTimeline(Timeline):
    """The EDIT timeline with a V3 track: the lower third over the ceremony shot."""

    def paintEvent(self, e):
        global TRACKS
        old = TRACKS
        TRACKS = [("V3", "video")] + old
        try:
            super().paintEvent(e)
        finally:
            TRACKS = old
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        lane_h = (self.height() - self.RULER - 6) / 5
        lane = QRectF(0, self.RULER + 3, self.width(), lane_h - 3)
        t = QRectF(self.x_of(28 * FPS), lane.top() + 3, self.x_of(36 * FPS) - self.x_of(28 * FPS), lane.height() - 6)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.family_gradient(t.left(), 0, t.right(), 0, brightness=theme.DIM))
        p.drawRoundedRect(t, 4, 4)
        p.setPen(QPen(theme.family_gradient(t.left(), 0, t.right(), 0), 2.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(t, 4, 4)
        p.setPen(QColor("#FFFFFF"))
        p.setFont(font(11, True))
        p.drawText(t.adjusted(8, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, "T  EMMA & DANIEL")
        # fade handles of the title (its opacity fades in / out over 12 frames)
        for x in (t.left() + 12 * self.x_scale(), t.right() - 12 * self.x_scale()):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#FFFFFF"))
            p.drawRect(QRectF(x - 3, t.top() + 2, 6, 6))
        x = self.x_of(self.playhead)
        p.setPen(QPen(QColor(ORANGE), 1.6))
        p.drawLine(QPointF(x, self.RULER - 2), QPointF(x, self.height()))

    def x_scale(self):
        return (self.width() - self.HEAD - 10) / (self.end - self.start)


def titles_page():
    body = QWidget()
    v = QVBoxLayout(body)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(8)
    top = QHBoxLayout()
    top.setSpacing(8)
    lib = effects_library()
    lib.setFixedWidth(318)
    top.addWidget(lib)
    top.addWidget(viewer("Timeline viewer", tc(int(31.4 * FPS)), TitlePicture(0.55, title=None),
                         "LOWER THIRD · LEFT · FIT"), 1)
    ins = title_inspector()
    ins.setFixedWidth(350)
    top.addWidget(ins)
    v.addLayout(top, 12)
    tl = panel("tl")
    tv = QVBoxLayout(tl)
    tv.setContentsMargins(10, 8, 10, 8)
    tv.setSpacing(6)
    tv.addLayout(timeline_bar())
    tv.addWidget(TitleTimeline(), 1)
    v.addWidget(tl, 9)
    return window("VIDEO EDITOR  ·  WEDDING FILM", body, "EDIT", "7 CLIPS · 1 TITLE · 5 TRACKS",
                  "DOUBLE-CLICK A TITLE TO EDIT ITS TEXT")


# ----------------------------------------------------------------------------------------------- 6. KEYFRAMES
def diamond(p, c: QPointF, r: float, state: str):
    """A keyframe diamond: "on" filled orange (a key here), "animated" outlined orange, "off" grey outline,
    "selected" filled white with an orange ring."""
    d = QPainterPath()
    d.moveTo(c + QPointF(0, -r)); d.lineTo(c + QPointF(r, 0)); d.lineTo(c + QPointF(0, r)); d.lineTo(c + QPointF(-r, 0))
    d.closeSubpath()
    if state == "on":
        p.fillPath(d, QColor(ORANGE))
    elif state == "selected":
        p.fillPath(d, QColor("#FFFFFF"))
        p.setPen(QPen(QColor(ORANGE), 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(d)
    else:
        p.setPen(QPen(QColor(ORANGE if state == "animated" else theme.TEXT_DIM), 1.3))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(d)


class KeyKnob(QWidget):
    """An inspector row with Resolve's keyframe keys: ◀ (previous key) ◆ (add / remove a key here) ▶ (next key)."""

    def __init__(self, label, value, frac, state="off", prev=False, next=False):
        super().__init__()
        self.label, self.value, self.frac, self.state, self.prev, self.next = label.upper(), value, frac, state, prev, next
        self.setFixedHeight(24)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setFont(font(10, True))
        p.setPen(QColor(theme.TEXT_DIM))
        p.drawText(QRectF(0, 0, 92, self.height()), Qt.AlignmentFlag.AlignVCenter, self.label)
        track = QRectF(96, self.height() / 2 - 2, self.width() - 96 - 128, 4)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.WIDGET))
        p.drawRoundedRect(track, 2, 2)
        fill = QRectF(track.left(), track.top(), track.width() * self.frac, track.height())
        p.setBrush(theme.family_gradient(fill.left(), 0, fill.right(), 0))
        p.drawRoundedRect(fill, 2, 2)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(fill.right(), track.center().y()), 5, 5)
        animated = self.state != "off"
        p.setPen(QColor(ORANGE if animated else theme.TEXT))
        p.setFont(font(11))
        p.drawText(QRectF(track.right() + 6, 0, 56, self.height()),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, self.value)
        y = self.height() / 2
        for x, on, sign in ((self.width() - 50, self.prev, -1), (self.width() - 8, self.next, 1)):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.TEXT if on else theme.WIDGET))
            p.drawPolygon([QPointF(x + 4 * sign, y), QPointF(x - 3 * sign, y - 5), QPointF(x - 3 * sign, y + 5)])
        diamond(p, QPointF(self.width() - 29, y), 6, self.state)


def key_section(title, rows, animated=False):
    box = QVBoxLayout()
    box.setSpacing(2)
    h = QHBoxLayout()
    lab = QLabel(title.upper())
    lab.setStyleSheet(f"QLabel {{ color: {theme.TEXT}; font-size: 11px; font-weight: 600; }}")
    h.addWidget(lab)
    h.addStretch(1)
    if animated:
        tag = QLabel("ANIMATED")
        tag.setStyleSheet(f"QLabel {{ color: {ORANGE}; font-size: 9.5px; font-weight: 600; }}")
        h.addWidget(tag)
    box.addLayout(h)
    for r in rows:
        box.addWidget(r)
    return box


def key_inspector():
    f = panel("insp")
    v = QVBoxLayout(f)
    v.setContentsMargins(14, 10, 14, 10)
    v.setSpacing(10)
    top = QHBoxLayout()
    top.addWidget(heading("Inspector"))
    top.addStretch(1)
    top.addWidget(dim("A002_C001.mov"))
    v.addLayout(top)
    v.addLayout(tab_row(("VIDEO", "AUDIO", "FILE"), "VIDEO"))
    v.addLayout(key_section("Transform", [
        KeyKnob("Zoom", "1.168", .27, "animated", prev=True, next=True),
        KeyKnob("Position X", "-12.0", .5, "on", prev=True, next=True),
        KeyKnob("Position Y", "18.0", .51, "on", prev=True, next=True),
        KeyKnob("Rotation", "0.0°", .5)], animated=True))
    v.addLayout(key_section("Composite", [KeyKnob("Opacity", "100.0", 1.0, "animated", next=True)], animated=True))
    v.addLayout(key_section("Audio", [KeyKnob("Volume", "0.0 dB", .75), KeyKnob("Pan", "C", .5)]))
    hint = QLabel("◆ ADDS OR REMOVES A KEYFRAME AT THE PLAYHEAD. CHANGE A VALUE BETWEEN KEYS AND A NEW KEY IS "
                  "MADE THERE. RIGHT-CLICK ◆ FOR EASING.")
    hint.setWordWrap(True)
    hint.setStyleSheet(f"QLabel {{ color: {theme.TEXT_DIM}; font-size: 10px; }}")
    v.addWidget(hint)
    v.addStretch(1)
    return f


# the push-in: keys in seconds of the timeline (the clip runs 21 s to 41 s)
ZOOM_KEYS = [(24.0, 1.0), (36.0, 1.25)]
POS_KEYS = [(24.0, (-60.0, 30.0)), (31.4, (-12.0, 18.0)), (36.0, (40.0, 0.0))]
OPACITY_KEYS = [(38.0, 100.0), (41.0, 0.0)]


class KeyPicture(Picture):
    """The viewer at 31.4 s: the shot zoomed in (1.168), the motion path of its position keys, the frame's edge."""

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#000000"))
        w = min(self.width(), self.height() * 16 / 9)
        r = QRectF((self.width() - w) / 2, (self.height() - w * 9 / 16) / 2, w, w * 9 / 16)
        k = r.width() / 1920
        z = 1.168
        p.save()
        p.setClipRect(r)
        zr = QRectF(0, 0, r.width() * z, r.height() * z)
        zr.moveCenter(r.center() + QPointF(-12 * k, -18 * k))
        scene(p, zr, 0.55)
        p.restore()
        # the motion path: each position key as a point (project pixels, Y up), joined by the eased path
        pts = [r.center() + QPointF(x * k * 3, -y * k * 3) for _t, (x, y) in POS_KEYS]
        path = QPainterPath()
        path.moveTo(pts[0])
        path.cubicTo(pts[0] + QPointF(30, -6), pts[1] - QPointF(30, -4), pts[1])
        path.cubicTo(pts[1] + QPointF(30, 4), pts[2] - QPointF(30, 8), pts[2])
        p.setPen(QPen(QColor(ORANGE), 1.4, Qt.PenStyle.DashLine))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        for i, pt in enumerate(pts):
            p.setPen(QPen(QColor("#000000"), 1))
            p.setBrush(QColor(ORANGE) if i == 1 else QColor("#FFFFFF"))
            p.drawEllipse(pt, 6 if i == 1 else 4, 6 if i == 1 else 4)
        p.setFont(font(10, True))
        tag = QRectF(pts[1].x() + 10, pts[1].y() - 26, 78, 18)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 170))
        p.drawRoundedRect(tag, 4, 4)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(tag, Qt.AlignmentFlag.AlignCenter, "KEY 2 OF 3")
        # the zoomed frame's edge (the clip's own frame, bigger than the screen) and its handles
        p.setPen(QPen(QColor(ORANGE), 1, Qt.PenStyle.DashLine))
        p.setBrush(Qt.BrushStyle.NoBrush)
        edge = zr.intersected(r.adjusted(2, 2, -2, -2))
        p.drawRect(edge)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(ORANGE))
        for c in (edge.topLeft(), edge.topRight(), edge.bottomLeft(), edge.bottomRight()):
            p.drawRect(QRectF(c.x() - 3, c.y() - 3, 6, 6))
        c = QColor(255, 255, 255, 60)
        p.setPen(QPen(c, 1))
        safe = r.adjusted(r.width() * .05, r.height() * .05, -r.width() * .05, -r.height() * .05)
        for corner, dx, dy in ((safe.topLeft(), 1, 1), (safe.topRight(), -1, 1), (safe.bottomLeft(), 1, -1),
                               (safe.bottomRight(), -1, -1)):
            p.drawLine(corner, corner + QPointF(16 * dx, 0))
            p.drawLine(corner, corner + QPointF(0, 16 * dy))


def ease(t: float) -> float:
    return t * t * (3 - 2 * t)


class KeyTimeline(Timeline):
    """The EDIT timeline with A002_C001's keyframe lane open under V1 (Resolve's keyframe button on the clip):
    ZOOM as its eased curve, POSITION and OPACITY as diamonds; the right-click menu on the selected zoom key."""

    WEIGHTS = {"KEYS": 2}

    def paintEvent(self, e):
        global TRACKS
        old = TRACKS
        TRACKS = [("V2", "video"), ("V1", "video"), ("KEYS", "keys"), ("A1", "audio"), ("A2", "audio")]
        try:
            super().paintEvent(e)
        finally:
            TRACKS = old
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        unit = (self.height() - self.RULER - 6) / 6
        v1 = QRectF(0, self.RULER + 3 + unit, self.width(), unit - 3)
        lane = QRectF(0, self.RULER + 3 + 2 * unit, self.width(), 2 * unit - 3)
        # the clip's keyframe button, lit
        clip = QRectF(self.x_of(21 * FPS) + 1, v1.top() + 3, self.x_of(41 * FPS) - self.x_of(21 * FPS) - 2,
                      v1.height() - 6)
        b = QRectF(clip.right() - 20, clip.top() + 1, 14, 14)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(ORANGE))
        p.drawRoundedRect(b, 3, 3)
        diamond(p, b.center(), 4, "selected")
        # the lane: its head, then the clip's span
        p.fillRect(lane, QColor(theme.DOCK_BOTTOM))
        head = QRectF(4, lane.top(), self.HEAD - 10, lane.height())
        p.setBrush(QColor(theme.WIDGET))
        p.drawRoundedRect(head, 5, 5)
        p.setPen(QColor(ORANGE))
        p.setFont(font(10, True))
        p.drawText(head.adjusted(10, 4, 0, 0), Qt.AlignmentFlag.AlignTop, "KEYFRAMES")
        span = QRectF(clip.left(), lane.top() + 2, clip.width(), lane.height() - 4)
        p.setPen(QPen(QColor(theme.PANEL_EDGE), 1))
        p.setBrush(QColor(theme.ALT_ROW))
        p.drawRoundedRect(span, 4, 4)
        rows = ["ZOOM", "POSITION", "OPACITY"]
        rh = span.height() / 4
        tops = [span.top(), span.top() + 2 * rh, span.top() + 3 * rh]
        for i, name in enumerate(rows):
            y = tops[i]
            if i:
                p.setPen(QPen(QColor(theme.PANEL_EDGE), 1))
                p.drawLine(QPointF(span.left(), y), QPointF(span.right(), y))
            p.setPen(QColor(theme.TEXT_DIM))          # the parameter's name in the lane's head, at its row
            p.setFont(font(9, True))
            p.drawText(QRectF(head.left() + 10, y, head.width() - 14, (2 if i == 0 else 1) * rh),
                       Qt.AlignmentFlag.AlignVCenter, name)
        # ZOOM: its curve (eased in and out) between its two keys
        z0, z1 = ZOOM_KEYS
        top, bot = span.top() + 8, span.top() + 2 * rh - 8
        curve = QPainterPath()
        for n in range(0, 61):
            t = n / 60
            x = self.x_of((z0[0] + t * (z1[0] - z0[0])) * FPS)
            yv = bot - ease(t) * (bot - top)
            curve.moveTo(x, yv) if n == 0 else curve.lineTo(x, yv)
        curve.lineTo(self.x_of(41 * FPS) - 2, top)
        start = QPainterPath()
        start.moveTo(span.left() + 2, bot)
        start.lineTo(self.x_of(z0[0] * FPS), bot)
        p.setPen(QPen(QColor(ORANGE), 1.6))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(start)
        p.drawPath(curve)
        diamond(p, QPointF(self.x_of(z1[0] * FPS), top), 5, "on")
        sel = QPointF(self.x_of(z0[0] * FPS), bot)
        diamond(p, sel, 6, "selected")
        # POSITION and OPACITY: diamonds joined by a thin line
        for i, keys in ((1, POS_KEYS), (2, OPACITY_KEYS)):
            y = tops[i] + rh / 2 + 4
            xs = [self.x_of(t * FPS) for t, _v in keys]
            p.setPen(QPen(QColor(ORANGE), 1))
            p.drawLine(QPointF(span.left() + 2 if i == 1 else xs[0], y), QPointF(xs[-1], y))
            for (t, _v), x in zip(keys, xs):
                diamond(p, QPointF(x, y), 5, "on")
        # the right-click menu on the selected key
        items = ["LINEAR", "EASE IN", "EASE OUT", "EASE IN AND OUT", "", "DELETE KEYFRAME"]
        m = QRectF(span.left() - 182, sel.y() - 60, 170, 6 + 22 * 5 + 9)     # opens left: hides no key
        p.setPen(QPen(QColor(theme.PANEL_EDGE), 1))
        p.setBrush(QColor(theme.TAB_FRAME))
        p.drawRoundedRect(m, 6, 6)
        y = m.top() + 4
        for it in items:
            if not it:
                p.setPen(QPen(QColor(theme.PANEL_EDGE), 1))
                p.drawLine(QPointF(m.left() + 8, y + 4), QPointF(m.right() - 8, y + 4))
                y += 9
                continue
            row = QRectF(m.left() + 4, y, m.width() - 8, 22)
            if it == "EASE IN AND OUT":
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(theme.family_gradient(row.left(), 0, row.right(), 0))
                p.drawRoundedRect(row, 4, 4)
            p.setPen(QColor("#FFFFFF" if it == "EASE IN AND OUT" else theme.ON_DARK))
            p.setFont(font(10, True))
            p.drawText(row.adjusted(22, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, it)
            if it == "EASE IN AND OUT":
                p.drawText(row.adjusted(6, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, "✓")
            y += 22
        x = self.x_of(self.playhead)
        p.setPen(QPen(QColor(ORANGE), 1.6))
        p.drawLine(QPointF(x, lane.top()), QPointF(x, lane.bottom()))


def keyframes_page():
    body = QWidget()
    v = QVBoxLayout(body)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(8)
    top = QHBoxLayout()
    top.setSpacing(8)
    pool = media_pool()
    pool.setFixedWidth(318)
    top.addWidget(pool)
    top.addWidget(viewer("Timeline viewer", tc(int(31.4 * FPS)), KeyPicture(0.55),
                         "A002_C001.mov · ZOOM 1.168 · FIT"), 1)
    ins = key_inspector()
    ins.setFixedWidth(350)
    top.addWidget(ins)
    v.addLayout(top, 11)
    tl = panel("tl")
    tv = QVBoxLayout(tl)
    tv.setContentsMargins(10, 8, 10, 8)
    tv.setSpacing(6)
    tv.addLayout(timeline_bar())
    tv.addWidget(KeyTimeline(), 1)
    v.addWidget(tl, 11)
    return window("VIDEO EDITOR  ·  WEDDING FILM", body, "EDIT", "6 CLIPS · 7 KEYFRAMES ON A002_C001.mov",
                  "[ / ] PREVIOUS / NEXT KEYFRAME", size=(1640, 1060))


# ----------------------------------------------------------------------------------------------- 7. SPEED
# A002_C001 (21 s to 41 s on the timeline) retimed: (start s, end s, speed %), 0 = a freeze frame
SEGMENTS = [(21.0, 24.0, 100), (24.0, 31.0, 50), (31.0, 35.0, 200), (35.0, 38.0, 0), (38.0, 41.0, 100)]


def toggle_row(label, on):
    """A label and the family's switch (on = the gradient)."""
    row = QHBoxLayout()
    row.setSpacing(4)
    lab = QLabel(label)
    lab.setStyleSheet(f"QLabel {{ color: {theme.TEXT_DIM}; font-size: 10px; font-weight: 600; }}")
    row.addWidget(lab)
    row.addStretch(1)
    sw = QLabel()
    sw.setFixedSize(30, 16)
    sw.setStyleSheet(f"QLabel {{ background: {theme.qss_gradient() if on else theme.PANEL_EDGE}; border-radius: 8px; }}")
    row.addWidget(sw)
    return row


def value_row(label, value):
    row = QHBoxLayout()
    lab = QLabel(label)
    lab.setStyleSheet(f"QLabel {{ color: {theme.TEXT_DIM}; font-size: 10px; font-weight: 600; }}")
    row.addWidget(lab)
    row.addStretch(1)
    v = QLabel(value)
    v.setStyleSheet(f"QLabel {{ color: {theme.TEXT}; font-size: 11px; }}")
    row.addWidget(v)
    return row


def speed_inspector():
    f = panel("insp")
    v = QVBoxLayout(f)
    v.setContentsMargins(14, 10, 14, 10)
    v.setSpacing(10)
    top = QHBoxLayout()
    top.addWidget(heading("Inspector"))
    top.addStretch(1)
    top.addWidget(dim("A002_C001.mov"))
    v.addLayout(top)
    v.addLayout(tab_row(("VIDEO", "AUDIO", "FILE"), "VIDEO"))
    v.addLayout(key_section("Transform", [KeyKnob("Zoom", "1.000", .23), KeyKnob("Position X", "0.0", .5),
                                          KeyKnob("Position Y", "0.0", .5), KeyKnob("Rotation", "0.0°", .5)]))
    box = QVBoxLayout()
    box.setSpacing(6)
    h = QHBoxLayout()
    lab = QLabel("SPEED")
    lab.setStyleSheet(f"QLabel {{ color: {theme.TEXT}; font-size: 11px; font-weight: 600; }}")
    h.addWidget(lab)
    h.addStretch(1)
    tag = QLabel("RETIMED · 5 SEGMENTS")
    tag.setStyleSheet(f"QLabel {{ color: {ORANGE}; font-size: 9.5px; font-weight: 600; }}")
    h.addWidget(tag)
    box.addLayout(h)
    box.addWidget(Knob("Speed", "50.0 %", .25, False))         # the segment under the playhead
    box.addLayout(value_row("FRAMES PER SECOND", "12.5"))
    box.addLayout(value_row("CLIP DURATION", "00:00:20:00"))
    box.addLayout(toggle_row("REVERSE", False))
    box.addLayout(toggle_row("PITCH CORRECTION", True))
    box.addLayout(toggle_row("RIPPLE SEQUENCE", True))
    v.addLayout(box)
    v.addLayout(key_section("Audio", [KeyKnob("Volume", "0.0 dB", .75), KeyKnob("Pan", "C", .5)]))
    hint = QLabel("SPEED CHANGES THE SEGMENT UNDER THE PLAYHEAD. CTRL+R SHOWS THE RETIME CONTROLS ON THE CLIP: "
                  "ADD SPEED POINTS TO SPLIT IT, DRAG A POINT TO MOVE IT, ▾ FOR A SEGMENT'S SPEED.")
    hint.setWordWrap(True)
    hint.setStyleSheet(f"QLabel {{ color: {theme.TEXT_DIM}; font-size: 10px; }}")
    v.addWidget(hint)
    v.addStretch(1)
    return f


class SpeedTimeline(Timeline):
    """The EDIT timeline with A002_C001's retime controls shown: the speed bar on the clip (speed points as handles,
    each segment's speed and ▾), chevrons over the picture (denser = faster, a pause bar for a freeze), the sound
    under it retimed with it; the ▾ menu of the 50 % segment open unless `menus` is off."""
    menus = True

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        unit = (self.height() - self.RULER - 6) / len(TRACKS)
        v1 = QRectF(0, self.RULER + 3 + unit, self.width(), unit - 3)
        a1 = QRectF(0, self.RULER + 3 + 2 * unit, self.width(), unit - 3)
        r = QRectF(self.x_of(21 * FPS) + 1, v1.top() + 3, self.x_of(41 * FPS) - self.x_of(21 * FPS) - 2,
                   v1.height() - 6)
        # the clip redrawn: name bar, the speed bar, then the picture with chevrons
        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(r, 4, 4)
        p.setClipPath(clip)
        p.fillRect(r, QColor("#2A1A20"))
        bar = QRectF(r.left(), r.top() + 16, r.width(), 18)
        body = QRectF(r.left(), bar.bottom(), r.width(), r.bottom() - bar.bottom())
        tw = body.height() * 16 / 9
        x = body.left()
        while x < body.right():
            scene(p, QRectF(x, body.top(), tw, body.height()), 0.55)
            x += tw + 1
        p.fillRect(QRectF(r.left(), r.top(), r.width(), 16), QColor(20, 12, 16, 220))
        p.setPen(QColor("#FFFFFF"))
        p.setFont(font(10, True))
        p.drawText(QRectF(r.left() + 6, r.top(), r.width() - 8, 16), Qt.AlignmentFlag.AlignVCenter,
                   "A002_C001.mov  ·  RETIMED")
        p.fillRect(bar, QColor(theme.TAB_FRAME))
        for a, b, speed in SEGMENTS:
            seg = QRectF(self.x_of(a * FPS), bar.top(), self.x_of(b * FPS) - self.x_of(a * FPS), bar.height())
            chosen = speed == 50
            if chosen:
                p.fillRect(seg, theme.family_gradient(seg.left(), 0, seg.right(), 0, brightness=theme.DIM))
            p.setPen(QColor(PINK if speed == 0 else (ORANGE if speed != 100 else theme.TEXT)))
            p.setFont(font(10, True))
            p.drawText(seg.adjusted(6, 0, -16, 0), Qt.AlignmentFlag.AlignVCenter,
                       "FREEZE" if speed == 0 else f"{speed} %")
            p.setPen(QColor(theme.TEXT_DIM if not chosen else "#FFFFFF"))
            p.drawText(seg.adjusted(0, 0, -5, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, "▾")
            # over the picture: chevrons, closer together the faster it plays; a freeze is two bars
            band = QRectF(seg.left(), body.bottom() - 16, seg.width(), 12)
            p.fillRect(band, QColor(20, 12, 16, 150))
            p.setPen(QPen(QColor(PINK if speed == 0 else ORANGE), 1.4))
            if speed == 0:
                cx = band.center().x()
                for dx in (-3, 3):
                    p.drawLine(QPointF(cx + dx, band.top() + 2), QPointF(cx + dx, band.bottom() - 2))
            else:
                step = 28 * 100 / speed
                cx = band.left() + step / 2
                while cx < band.right() - 4:
                    p.drawPolyline([QPointF(cx - 2.5, band.top() + 2.5), QPointF(cx + 2.5, band.center().y()),
                                    QPointF(cx - 2.5, band.bottom() - 2.5)])
                    cx += step
        p.restore()
        # speed points: a handle on the bar's top at each cut
        for a, _b, _s in SEGMENTS[1:]:
            x = self.x_of(a * FPS)
            p.setPen(QPen(QColor("#FFFFFF"), 1.2))
            p.drawLine(QPointF(x, bar.top()), QPointF(x, r.bottom()))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#FFFFFF"))
            p.drawPolygon([QPointF(x - 5, bar.top()), QPointF(x + 5, bar.top()), QPointF(x, bar.top() + 6)])
        p.setPen(QPen(theme.family_gradient(r.left(), 0, r.right(), 0), 2.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, 4, 4)
        # the sound under it follows each segment (pitch corrected): the segments' cuts marked on it
        ar = QRectF(r.left(), a1.top() + 3, r.width(), a1.height() - 6)
        for a, _b, _s in SEGMENTS[1:]:
            x = self.x_of(a * FPS)
            p.setPen(QPen(QColor(255, 255, 255, 140), 1, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(x, ar.top() + 16), QPointF(x, ar.bottom()))
        # the 50 % segment's ▾ menu
        if not self.menus:
            return
        seg = QRectF(self.x_of(24 * FPS), bar.top(), self.x_of(31 * FPS) - self.x_of(24 * FPS), bar.height())
        items = ["CHANGE SPEED  ›", "REVERSE SEGMENT", "FREEZE FRAME", "RESET TO 100 %", "",
                 "ADD SPEED POINT", "REMOVE SPEED POINT", "", "✓  RIPPLE SEQUENCE", "✓  PITCH CORRECTION"]
        m = QRectF(seg.right() - 200, bar.bottom() + 2, 200, 8 + sum(9 if not it else 22 for it in items))
        self.menu(p, m, items, "CHANGE SPEED  ›")
        speeds = ["10 %", "25 %", "50 %", "75 %", "100 %", "150 %", "200 %", "400 %", "", "OTHER…  R"]
        sm = QRectF(m.right() + 2, m.top(), 150, 8 + sum(9 if not it else 22 for it in speeds))
        self.menu(p, sm, speeds, "50 %", check="50 %")
        x = self.x_of(self.playhead)
        p.setPen(QPen(QColor(ORANGE), 1.6))
        p.drawLine(QPointF(x, v1.top()), QPointF(x, v1.bottom()))

    def menu(self, p, m, items, lit, check=None):
        p.setPen(QPen(QColor(theme.PANEL_EDGE), 1))
        p.setBrush(QColor(theme.TAB_FRAME))
        p.drawRoundedRect(m, 6, 6)
        y = m.top() + 4
        for it in items:
            if not it:
                p.setPen(QPen(QColor(theme.PANEL_EDGE), 1))
                p.drawLine(QPointF(m.left() + 8, y + 4), QPointF(m.right() - 8, y + 4))
                y += 9
                continue
            row = QRectF(m.left() + 4, y, m.width() - 8, 22)
            if it == lit:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(theme.family_gradient(row.left(), 0, row.right(), 0))
                p.drawRoundedRect(row, 4, 4)
            p.setPen(QColor("#FFFFFF" if it == lit else theme.ON_DARK))
            p.setFont(font(10, True))
            p.drawText(row.adjusted(22, 0, -8, 0), Qt.AlignmentFlag.AlignVCenter, it.replace("✓  ", ""))
            if it.startswith("✓") or it == check:
                p.drawText(row.adjusted(6, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, "✓")
            y += 22


class SpeedPicture(Picture):
    """The viewer at 27 s: the shot in slow motion (50 %), the speed in the corner."""

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = min(self.width(), self.height() * 16 / 9)
        r = QRectF((self.width() - w) / 2, (self.height() - w * 9 / 16) / 2, w, w * 9 / 16)
        tag = QRectF(r.right() - 84, r.top() + 12, 70, 22)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 170))
        p.drawRoundedRect(tag, 4, 4)
        p.setPen(QColor(ORANGE))
        p.setFont(font(11, True))
        p.drawText(tag, Qt.AlignmentFlag.AlignCenter, "50 %")


def speed_body(playhead_s=27.0, menus=True):
    body = QWidget()
    v = QVBoxLayout(body)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(8)
    top = QHBoxLayout()
    top.setSpacing(8)
    pool = media_pool()
    pool.setFixedWidth(318)
    top.addWidget(pool)
    top.addWidget(viewer("Timeline viewer", tc(int(playhead_s * FPS)), SpeedPicture(0.55),
                         "A002_C001.mov · 50 % · 12.5 FPS"), 1)
    ins = speed_inspector()
    ins.setFixedWidth(350)
    top.addWidget(ins)
    v.addLayout(top, 11)
    tl = panel("tl")
    tv = QVBoxLayout(tl)
    tv.setContentsMargins(10, 8, 10, 8)
    tv.setSpacing(6)
    tv.addLayout(timeline_bar())
    t = SpeedTimeline()
    t.menus = menus
    t.playhead = int(playhead_s * FPS)
    tv.addWidget(t, 1)
    v.addWidget(tl, 11)
    return body


def speed_page():
    return window("VIDEO EDITOR  ·  WEDDING FILM", speed_body(), "EDIT", "6 CLIPS · A002_C001.mov RETIMED · 5 SEGMENTS",
                  "R CHANGE CLIP SPEED · CTRL+R RETIME CONTROLS", size=(1640, 1060))


def speed_dialog():
    """Resolve's Change Clip Speed (R), in the family's dialog look."""
    d = QFrame()
    d.setObjectName("dlg")
    d.setStyleSheet(f"QFrame#dlg {{ background: {theme.DOCK_TOP}; border: 1px solid {theme.PANEL_EDGE}; "
                    f"border-radius: 10px; }}")
    v = QVBoxLayout(d)
    v.setContentsMargins(20, 16, 20, 16)
    v.setSpacing(10)
    v.addWidget(heading("Change clip speed"))
    sub = dim("A002_C001.mov · the whole clip: its 5 segments become one")
    sub.setWordWrap(True)
    v.addWidget(sub)
    grid = QGridLayout()
    grid.setHorizontalSpacing(12)
    grid.setVerticalSpacing(8)
    for i, (label, value) in enumerate((("SPEED", "50.0 %"), ("FRAMES PER SECOND", "12.5"),
                                        ("DURATION", "00:00:40:00"))):
        grid.addWidget(field(label), i, 0)
        e = QLineEdit(value)
        e.setFixedWidth(150)
        if i == 0:
            e.setStyleSheet(f"QLineEdit {{ border: 1px solid {ORANGE}; }}")
        grid.addWidget(e, i, 1)
    v.addLayout(grid)
    for label, on in (("REVERSE SPEED", False), ("FREEZE FRAME", False), ("RIPPLE SEQUENCE", True),
                      ("PITCH CORRECTION", True)):
        v.addLayout(toggle_row(label, on))
    note = QLabel("RIPPLE SEQUENCE MOVES THE CLIPS AFTER IT: AT 50 % THE CLIP TAKES 20 S MORE.")
    note.setWordWrap(True)
    note.setStyleSheet(f"QLabel {{ color: {theme.TEXT_DIM}; font-size: 10px; }}")
    v.addWidget(note)
    keys = QHBoxLayout()
    keys.addStretch(1)
    cancel = QPushButton("CANCEL")
    change = QPushButton("CHANGE")
    change.setProperty("kind", "primary")
    change.setStyleSheet(f"QPushButton {{ background: {theme.qss_gradient()}; color: #FFFFFF; border: none; "
                         f"border-radius: 5px; padding: 6px 16px; font-weight: 600; }}")
    keys.addWidget(cancel)
    keys.addWidget(change)
    v.addLayout(keys)
    d.setFixedWidth(380)
    return d


def speed_dialog_page():
    """The EDIT page dimmed, the dialog in the middle (as Qt shows a modal dialog over the window)."""
    w = window("VIDEO EDITOR  ·  WEDDING FILM", speed_body(menus=False), "EDIT", "6 CLIPS · A002_C001.mov RETIMED · 5 SEGMENTS",
               "R CHANGE CLIP SPEED · CTRL+R RETIME CONTROLS", size=(1640, 1060))
    shade = QWidget(w)
    shade.setStyleSheet("background: rgba(0, 0, 0, 120);")
    shade.setGeometry(0, 0, 1640, 1060)
    dlg = speed_dialog()
    dlg.setParent(w)
    dlg.adjustSize()
    dlg.move((1640 - dlg.width()) // 2, (1060 - dlg.height()) // 2 - 80)
    return w


# ----------------------------------------------------------------------------------------------- 8. TRANSITIONS
VIDEO_TRANSITIONS = [("CROSS DISSOLVE", "dissolve"), ("DIP TO COLOR", "dip"), ("EDGE WIPE", "edge"),
                     ("CLOCK WIPE", "clock"), ("IRIS", "iris"), ("BARN DOOR", "barn"), ("PUSH", "push"),
                     ("SLIDE", "slide")]
AUDIO_TRANSITIONS = [("CROSS FADE +3 dB", 3), ("CROSS FADE 0 dB", 0), ("CROSS FADE -3 dB", -3)]


def wipe(p: QPainter, r: QRectF, kind: str, t: float, a=0.3, b=0.55, angle=30.0, border=0.0, feather=0.0):
    """Shot A (`a`) going to shot B (`b`) by `kind`, `t` of the way through: what the viewer and the tiles show."""
    p.save()
    p.setClipRect(r)
    if kind == "dissolve":
        scene(p, r, a)
        p.setOpacity(t)
        scene(p, r, b)
    elif kind == "dip":                          # A to the colour by the middle, then the colour to B
        scene(p, r, a if t < 0.5 else b)
        p.fillRect(r, QColor(0, 0, 0, int(255 * (1 - abs(t - 0.5) * 2))))
    elif kind == "push":                         # B pushes A out to the left
        scene(p, r.translated(-r.width() * t, 0), a)
        scene(p, r.translated(r.width() * (1 - t), 0), b)
    elif kind == "slide":                        # B slides in over A
        scene(p, r, a)
        scene(p, r.translated(r.width() * (1 - t), 0), b)
    else:
        scene(p, r, a)
        shape = QPainterPath()
        c = r.center()
        if kind == "edge":                       # a straight edge at `angle`, sweeping across
            d = math.hypot(r.width(), r.height())
            rad = math.radians(angle)
            nx, ny = math.cos(rad), -math.sin(rad)
            off = -d / 2 + d * t
            ex, ey = c.x() + nx * off, c.y() + ny * off
            tx, ty = -ny * d, nx * d
            shape.moveTo(ex + tx, ey + ty)
            shape.lineTo(ex - tx, ey - ty)
            shape.lineTo(ex - tx - nx * d * 2, ey - ty - ny * d * 2)
            shape.lineTo(ex + tx - nx * d * 2, ey + ty - ny * d * 2)
            shape.closeSubpath()
        elif kind == "clock":
            rr = math.hypot(r.width(), r.height())
            shape.moveTo(c)
            shape.arcTo(QRectF(c.x() - rr, c.y() - rr, 2 * rr, 2 * rr), 90, -360 * t)
            shape.closeSubpath()
        elif kind == "iris":
            rr = math.hypot(r.width(), r.height()) / 2 * t
            shape.addEllipse(c, rr, rr)
        elif kind == "barn":
            w = r.width() * t
            shape.addRect(QRectF(c.x() - w / 2, r.top(), w, r.height()))
        p.save()
        p.setClipPath(shape, Qt.ClipOperation.IntersectClip)
        scene(p, r, b)
        p.restore()
        if feather:
            pen = QPen(QColor(0, 0, 0, 60), feather)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(shape)
        if border:
            p.setPen(QPen(QColor(ORANGE), border))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(shape)
    p.restore()


class TransitionTile(QWidget):
    """An entry in the Effects library's TRANSITIONS: its own movement between two shots, or a cross-fade's curves."""

    def __init__(self, name, kind, selected=False, standard=False, audio=None):
        super().__init__()
        self.name, self.kind, self.selected, self.standard, self.audio = name, kind, selected, standard, audio
        self.setFixedSize(138, 88 if audio is None else 62)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        h = 58 if self.audio is None else 32
        r = QRectF(3, 3, self.width() - 6, h)
        path = QPainterPath()
        path.addRoundedRect(r, 5, 5)
        p.save()
        p.setClipPath(path)
        if self.audio is None:
            wipe(p, r, self.kind, 0.3 if self.kind == "dip" else 0.45, border=1.2 if self.kind in ("edge", "clock", "iris", "barn") else 0)
        else:                                    # two curves crossing: how loud A and B are through the fade
            p.fillRect(r, QColor("#1A1214"))
            for which, col in ((0, PEACH), (1, ORANGE)):
                pts = []
                for i in range(41):
                    x = i / 40
                    g = x if which else 1 - x
                    if self.audio == 3:
                        g = math.sin(g * math.pi / 2)        # equal power: no dip in the middle
                    elif self.audio == -3:
                        g = g * g
                    pts.append(QPointF(r.left() + 6 + x * (r.width() - 12), r.bottom() - 5 - g * (r.height() - 10)))
                p.setPen(QPen(QColor(col), 1.6))
                p.drawPolyline(pts)
        p.restore()
        if self.selected:
            p.setPen(QPen(theme.family_gradient(r.left(), 0, r.right(), 0), 2.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r, 5, 5)
        p.setPen(QColor(theme.TEXT))
        p.setFont(font(9.5, True))
        p.drawText(QRectF(4, h + 5, self.width() - 8, 20), Qt.AlignmentFlag.AlignVCenter, self.name)
        if self.standard:                        # the standard transition (Ctrl+T)
            p.setPen(QColor(ORANGE))
            p.drawText(QRectF(4, h + 5, self.width() - 8, 20),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, "★")


def transitions_library():
    f = panel("fx")
    v = QVBoxLayout(f)
    v.setContentsMargins(12, 10, 12, 10)
    v.setSpacing(6)
    v.addLayout(tab_row(("MEDIA POOL", "EFFECTS"), "EFFECTS"))
    search = QLineEdit()
    search.setPlaceholderText("Search effects")
    v.addWidget(search)
    cats = QHBoxLayout()
    cats.setSpacing(6)
    for b in ("TRANSITIONS", "TITLES", "GENERATORS"):
        lab = QLabel(b)
        on = b == "TRANSITIONS"
        lab.setStyleSheet(f"QLabel {{ background: {theme.qss_gradient() if on else theme.BUTTON}; color: "
                          f"{'#FFFFFF' if on else theme.ON_DARK}; border-radius: 4px; padding: 3px 8px; "
                          f"font-size: 10.5px; font-weight: 600; }}")
        cats.addWidget(lab)
    cats.addStretch(1)
    v.addLayout(cats)
    v.addWidget(field("VIDEO TRANSITIONS"))
    g = QGridLayout()
    g.setSpacing(2)
    for i, (name, kind) in enumerate(VIDEO_TRANSITIONS):
        g.addWidget(TransitionTile(name, kind, selected=kind == "edge", standard=kind == "dissolve"), i // 2, i % 2)
    v.addLayout(g)
    v.addWidget(field("AUDIO TRANSITIONS"))
    g = QGridLayout()
    g.setSpacing(2)
    for i, (name, db) in enumerate(AUDIO_TRANSITIONS):
        g.addWidget(TransitionTile(name, "", standard=db == 3, audio=db), i // 2, i % 2)
    v.addLayout(g)
    v.addWidget(dim("DRAG ONTO A CUT · ★ = CTRL+T"))
    v.addStretch(1)
    return f


def segmented_row(label, items, on):
    row = QHBoxLayout()
    row.setSpacing(4)
    lab = QLabel(label)
    lab.setFixedWidth(92)
    lab.setStyleSheet(f"QLabel {{ color: {theme.TEXT_DIM}; font-size: 10px; font-weight: 600; }}")
    row.addWidget(lab)
    for t in items:
        b = QLabel(t)
        b.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sel = t == on
        b.setStyleSheet(f"QLabel {{ background: {theme.qss_gradient() if sel else theme.BUTTON}; color: "
                        f"{'#FFFFFF' if sel else theme.ON_DARK}; border-radius: 4px; padding: 4px 6px; "
                        f"font-size: 10px; font-weight: 600; }}")
        row.addWidget(b, 1)
    return row


def transition_inspector():
    f = panel("insp")
    v = QVBoxLayout(f)
    v.setContentsMargins(14, 10, 14, 10)
    v.setSpacing(9)
    top = QHBoxLayout()
    top.addWidget(heading("Inspector"))
    top.addStretch(1)
    top.addWidget(dim("A001_C007 → A002_C001"))
    v.addLayout(top)
    v.addLayout(tab_row(("TRANSITION",), "TRANSITION"))
    h = QHBoxLayout()
    lab = QLabel("VIDEO TRANSITION")
    lab.setStyleSheet(f"QLabel {{ color: {theme.TEXT}; font-size: 11px; font-weight: 600; }}")
    h.addWidget(lab)
    h.addStretch(1)
    v.addLayout(h)
    v.addLayout(combo_row("TYPE", [n.title() for n, _k in VIDEO_TRANSITIONS], "Edge Wipe"))
    v.addLayout(value_row("DURATION", "1.0 S  ·  25 FRAMES"))
    v.addLayout(segmented_row("ALIGNMENT", ("START", "CENTER", "END"), "CENTER"))
    v.addLayout(combo_row("EASE", ["None", "In", "Out", "In and out"], "In and out"))
    v.addWidget(Knob("Angle", "30.0°", 30 / 360, None))
    v.addWidget(Knob("Feather", "12.0", 0.12, None))
    v.addWidget(Knob("Border", "4.0", 0.2, None))
    sw = Swatches(ORANGE)
    v.addWidget(sw)
    v.addLayout(toggle_row("REVERSE", False))
    h = QHBoxLayout()
    lab = QLabel("AUDIO TRANSITION")
    lab.setStyleSheet(f"QLabel {{ color: {theme.TEXT}; font-size: 11px; font-weight: 600; }}")
    h.addWidget(lab)
    h.addStretch(1)
    v.addLayout(h)
    v.addLayout(combo_row("TYPE", [n for n, _d in AUDIO_TRANSITIONS], "CROSS FADE +3 dB"))
    hint = QLabel("DRAG A TRANSITION'S END TO CHANGE ITS LENGTH; IT NEEDS SPARE FRAMES (HANDLES) PAST THE CUT ON "
                  "BOTH CLIPS. RIGHT-CLICK IT FOR ITS MENU.")
    hint.setWordWrap(True)
    hint.setStyleSheet(f"QLabel {{ color: {theme.TEXT_DIM}; font-size: 10px; }}")
    v.addWidget(hint)
    v.addStretch(1)
    return f


# the cuts on V1 with a transition: (cut s, length s, name, kind); the first one is selected
CUTS = [(21.5, 1.0, "EDGE WIPE", "edge"), (9.0, 0.6, "CROSS DISSOLVE", "dissolve"),
        (41.0, 1.6, "DIP TO COLOR", "dip"), (58.0, 1.0, "PUSH", "push")]


class TransitionTimeline(Timeline):
    """The EDIT timeline with transitions on V1's cuts (a box across the cut: its name, a diagonal, its ends to drag),
    the edge wipe selected and its right-click menu open, the matching cross fades on A1."""
    menus = True

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        unit = (self.height() - self.RULER - 6) / len(TRACKS)
        v1 = QRectF(0, self.RULER + 3 + unit, self.width(), unit - 3)
        a1 = QRectF(0, self.RULER + 3 + 2 * unit, self.width(), unit - 3)
        for i, (cut, n, name, kind) in enumerate(CUTS):
            x0, x1 = self.x_of((cut - n / 2) * FPS), self.x_of((cut + n / 2) * FPS)
            box = QRectF(x0, v1.top() + 19, max(x1 - x0, 20), v1.height() - 22)
            chosen = i == 0
            if chosen:                               # the old base drawing's dissolve bow covered over
                box = box.adjusted(-9, 0, 9, 0)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(20, 12, 16, 235))
            p.drawRoundedRect(box, 4, 4)
            p.setPen(QPen(QColor(255, 255, 255, 120), 1))
            p.drawLine(box.bottomLeft() + QPointF(3, -3), box.topRight() + QPointF(-3, 3))
            p.setPen(QPen(theme.family_gradient(box.left(), 0, box.right(), 0), 2.2) if chosen
                     else QPen(QColor(theme.TEXT_DIM), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(box, 4, 4)
            p.save()
            p.translate(box.center())
            p.rotate(-90)
            p.setPen(QColor("#FFFFFF" if chosen else theme.ON_DARK))
            p.setFont(font(8.5, True))
            p.drawText(QRectF(-box.height() / 2, -box.width() / 2, box.height(), box.width()),
                       Qt.AlignmentFlag.AlignCenter, name if box.width() > 14 else "")
            p.restore()
            if chosen:                               # its ends: drag to change the length
                for x in (box.left(), box.right()):
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(ORANGE))
                    p.drawRoundedRect(QRectF(x - 2, box.center().y() - 9, 4, 18), 2, 2)
            # A1: the cross fade under it (two curves crossing)
            ab = QRectF(x0, a1.top() + 19, max(x1 - x0, 20), a1.height() - 22)
            if chosen:
                ab = ab.adjusted(-9, 0, 9, 0)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(20, 12, 16, 220))
            p.drawRoundedRect(ab, 4, 4)
            for which in (0, 1):
                pts = []
                for k in range(21):
                    x = k / 20
                    g = math.sin((x if which else 1 - x) * math.pi / 2)
                    pts.append(QPointF(ab.left() + 3 + x * (ab.width() - 6), ab.bottom() - 3 - g * (ab.height() - 6)))
                p.setPen(QPen(QColor(ORANGE if which else PEACH), 1.3))
                p.drawPolyline(pts)
        x = self.x_of(self.playhead)
        p.setPen(QPen(QColor(ORANGE), 1.6))
        p.drawLine(QPointF(x, v1.top()), QPointF(x, a1.bottom()))
        if not self.menus:
            return
        cut, n = CUTS[0][0], CUTS[0][1]
        anchor = QPointF(self.x_of((cut + n / 2) * FPS) + 14, v1.top() + 24)
        items = ["CHANGE DURATION…", "ALIGNMENT  ›", "SET AS STANDARD TRANSITION", "", "COPY", "PASTE", "",
                 "DELETE"]
        hm = 8 + sum(9 if not it else 22 for it in items)
        m = QRectF(anchor.x(), min(anchor.y(), self.height() - hm - 4), 230, hm)
        SpeedTimeline.menu(self, p, m, items, "ALIGNMENT  ›")
        sub = ["START ON EDIT", "CENTER ON EDIT", "END ON EDIT"]
        sm = QRectF(m.right() + 2, m.top() + 26, 170, 8 + 22 * len(sub))
        SpeedTimeline.menu(self, p, sm, sub, "CENTER ON EDIT", check="CENTER ON EDIT")


class TransitionPicture(Picture):
    """The viewer halfway through the edge wipe: A001_C007 giving way to A002_C001 behind a 30° edge."""

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#000000"))
        w = min(self.width(), self.height() * 16 / 9)
        r = QRectF((self.width() - w) / 2, (self.height() - w * 9 / 16) / 2, w, w * 9 / 16)
        wipe(p, r, "edge", 0.55, 0.3, 0.8, angle=30, border=3, feather=10)
        tag = QRectF(r.right() - 150, r.top() + 12, 136, 22)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 170))
        p.drawRoundedRect(tag, 4, 4)
        p.setPen(QColor(ORANGE))
        p.setFont(font(11, True))
        p.drawText(tag, Qt.AlignmentFlag.AlignCenter, "EDGE WIPE · 55 %")


def transitions_page():
    body = QWidget()
    v = QVBoxLayout(body)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(8)
    top = QHBoxLayout()
    top.setSpacing(8)
    lib = transitions_library()
    lib.setFixedWidth(318)
    top.addWidget(lib)
    top.addWidget(viewer("Timeline viewer", tc(int(21.55 * FPS)), TransitionPicture(0.3),
                         "EDGE WIPE · 1.0 S · CENTER ON EDIT"), 1)
    ins = transition_inspector()
    ins.setFixedWidth(350)
    top.addWidget(ins)
    v.addLayout(top, 13)
    tl = panel("tl")
    tv = QVBoxLayout(tl)
    tv.setContentsMargins(10, 8, 10, 8)
    tv.setSpacing(6)
    tv.addLayout(timeline_bar())
    t = TransitionTimeline()
    t.start, t.end = 4 * FPS, 46 * FPS                  # zoomed in on the first three cuts
    t.playhead = int(21.55 * FPS)
    tv.addWidget(t, 1)
    v.addWidget(tl, 13)
    return window("VIDEO EDITOR  ·  WEDDING FILM", body, "EDIT", "6 CLIPS · 4 TRANSITIONS · EDGE WIPE 1.0 S",
                  "CTRL+T STANDARD TRANSITION · ALT+T VIDEO ONLY · SHIFT+T AUDIO ONLY", size=(1640, 1240))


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
    shoot(audio_page(), "4_audio.png")
    shoot(titles_page(), "5_titles.png")
    shoot(keyframes_page(), "6_keyframes.png")
    shoot(speed_page(), "7_speed.png")
    shoot(speed_dialog_page(), "7_speed_dialog.png")
    shoot(transitions_page(), "8_transitions.png")
    print("mock-up written to", out)
