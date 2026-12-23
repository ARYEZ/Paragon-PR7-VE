"""The inspector's TITLE tab (the approved mock-up's): the text, FONT, STYLE, COLOR swatches (the family's, plus "…"
for any colour), SIZE, TRACKING, LINE SPACING, ALIGN, POSITION, BACKGROUND, DROP SHADOW and the fades. Every change
is `change(key, value)` on the clip's props (project.TITLE); `begin` comes first, once per drag or per typing spell,
so each is one Undo step. "…" asks the window for a colour (`pick(key)`)."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontDatabase, QPainter, QPen
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout,
                               QWidget)

from . import theme, titles
from . import titleanim
from .inspector import Knob
from .project import TITLE
from .timeline_view import font

# the family's colours (no blue, green, yellow or purple): white, pearl, peach, orange, red, crimson, pink, onyx
SWATCHES = ["#FFFFFF", "#F6EEEA", "#F4B49A", "#FF7A1A", "#E8353B", "#DE0639", "#F06292", "#1A1214"]


class Swatches(QWidget):
    """A row of colour chips (the current one ringed) and "…" for any colour."""

    chosen = Signal(str)
    more = Signal()

    def __init__(self):
        super().__init__()
        self.colour = "#FFFFFF"
        self.setFixedHeight(24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def chips(self) -> list[tuple[QRectF, str | None]]:
        out = [(QRectF(i * 22 + 2, 3, 18, 18), c) for i, c in enumerate(SWATCHES)]
        out.append((QRectF(len(SWATCHES) * 22 + 2, 3, 18, 18), None))
        return out

    def set_colour(self, c: str):
        self.colour = str(c).upper()
        self.update()

    def mousePressEvent(self, e):
        for r, c in self.chips():
            if r.adjusted(-2, -2, 2, 2).contains(e.position()):
                if c is None:
                    self.more.emit()
                else:
                    self.chosen.emit(c)
                return

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for r, c in self.chips():
            if c is None:
                p.setPen(QPen(QColor(theme.TEXT_DIM), 1.2))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(r, 4, 4)
                p.setFont(font(11, True))
                p.drawText(r.adjusted(0, -3, 0, 0), Qt.AlignmentFlag.AlignCenter, "…")
                if self.colour not in SWATCHES:          # a colour of its own: shown in the "…" chip
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(self.colour))
                    p.drawRoundedRect(r.adjusted(4, 12, -4, -2), 1, 1)
                continue
            p.setPen(QPen(QColor(255, 255, 255, 40), 1))
            p.setBrush(QColor(c))
            p.drawRoundedRect(r, 4, 4)
            if c == self.colour:
                p.setPen(QPen(theme.family_gradient(r.left(), 0, r.right(), 0), 2))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(r.adjusted(-2, -2, 2, 2), 5, 5)


class Switch(QWidget):
    """The mock-up's section switch: the family gradient when on."""

    toggled = Signal(bool)

    def __init__(self):
        super().__init__()
        self.on = False
        self.setFixedSize(28, 14)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_on(self, on: bool):
        self.on = bool(on)
        self.update()

    def mousePressEvent(self, _):
        self.set_on(not self.on)
        self.toggled.emit(self.on)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.family_gradient(r.left(), 0, r.right(), 0) if self.on else QColor(theme.WIDGET))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        p.setBrush(QColor("#FFFFFF"))
        d = r.height() - 4
        p.drawEllipse(QRectF(r.right() - d - 2 if self.on else r.left() + 2, r.top() + 2, d, d))


GRADIENT_END = "#DE0639"      # the gradient's end colour when GRADIENT is switched on: the family red


def section(text: str, switch: Switch | None = None) -> QHBoxLayout:
    h = QHBoxLayout()
    lab = QLabel(text.upper())
    lab.setProperty("role", "field")
    h.addWidget(lab)
    h.addStretch(1)
    if switch is not None:
        h.addWidget(switch)
    return h


def row(label: str, widget: QWidget) -> QHBoxLayout:
    h = QHBoxLayout()
    lab = QLabel(label.upper())
    lab.setProperty("role", "field")                          # as the knobs' labels
    lab.setFixedWidth(92)
    h.addWidget(lab)
    h.addWidget(widget, 1)
    return h


class TitlePanel(QWidget):
    begin = Signal()
    change = Signal(str, object)            # a TITLE key, its new value
    pick = Signal(str)                      # "…": choose any colour for this key
    said = Signal(str)                      # a warning for the window to show

    def __init__(self):
        super().__init__()
        self.values = dict(TITLE)
        self.dims = (125, 1920, 1080)       # the clip's frames, the project's width and height
        self._loading = False
        self._typing = False                # this typing spell already began an Undo step
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        self.text = QPlainTextEdit()
        self.text.setObjectName("titletext")                  # Inter, as the title (the theme's editors are monospaced)
        self.text.setFixedHeight(64)
        self.text.setTabChangesFocus(True)
        self.text.textChanged.connect(self._typed)
        self.text.focusOutEvent = self._focus_out
        v.addWidget(self.text)

        self.setObjectName("rows")                            # see-through inside the inspector's scroll area
        self.font_box = QComboBox()
        # sized by a few letters, not by the system's longest font name (which widened the whole panel)
        self.font_box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.font_box.setMinimumContentsLength(8)
        families = QFontDatabase.families()
        self.font_box.addItems(["Inter"] + [f for f in families if f != "Inter"])
        self.font_box.currentTextChanged.connect(lambda t: self._set("font", t))
        v.addLayout(row("Font", self.font_box))
        self.style_box = QComboBox()
        self.style_box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.style_box.setMinimumContentsLength(8)
        self.style_box.addItems(titles.STYLES)
        self.style_box.currentTextChanged.connect(lambda t: self._set("style", t))
        v.addLayout(row("Style", self.style_box))
        self.colour = Swatches()
        self.colour.chosen.connect(lambda c: self._set("color", c))
        self.colour.more.connect(lambda: self.pick.emit("color"))
        v.addLayout(row("Color", self.colour))

        self.knobs: dict[str, Knob] = {}

        def knob(key, label, low, high, fmt):
            k = Knob(label, low, high, float(TITLE[key]), fmt)
            k.begin.connect(self.begin)
            k.change.connect(lambda val, key=key: self._knob(key, val))
            self.knobs[key] = k
            v.addWidget(k)

        knob("size", "Size", 6.0, 400.0, lambda x: f"{x:.0f}")
        knob("tracking", "Tracking", -20.0, 100.0, lambda x: f"{x:.1f}")
        knob("circle", "Circle", 0.0, 2000.0, lambda x: "OFF" if x < 0.5 else f"{x:.0f}")    # Text+ Circle layout
        knob("circle_angle", "Circle angle", -180.0, 360.0, lambda x: f"{x:.0f}°")
        knob("line_spacing", "Line spacing", 0.6, 3.0, lambda x: f"{x:.2f}")
        self.align_keys = {}
        h = QHBoxLayout()
        lab = QLabel("ALIGN")
        lab.setProperty("role", "field")
        lab.setFixedWidth(92)
        h.addWidget(lab)
        for a, text in (("left", "LEFT"), ("center", "CENTRE"), ("right", "RIGHT")):
            k = QPushButton(text)
            k.setObjectName("bin")
            k.setCheckable(True)
            k.setCursor(Qt.CursorShape.PointingHandCursor)
            k.clicked.connect(lambda _=False, a=a: self._set("align", a))
            h.addWidget(k, 1)
            self.align_keys[a] = k
        v.addLayout(h)
        self.line_keys = {}
        h = QHBoxLayout()
        lab = QLabel("LINES")
        lab.setProperty("role", "field")
        lab.setFixedWidth(92)
        h.addWidget(lab)
        for key, text in (("underline", "UNDERLINE"), ("strikeout", "STRIKEOUT")):
            k = QPushButton(text)
            k.setObjectName("bin")
            k.setCheckable(True)
            k.setCursor(Qt.CursorShape.PointingHandCursor)
            k.clicked.connect(lambda on=False, key=key: self._set(key, bool(on)))
            h.addWidget(k, 1)
            self.line_keys[key] = k
        v.addLayout(h)
        # Text+ character level styling: select letters in the text above, then pick their colour
        self.span_colour = Swatches()
        self.span_colour.chosen.connect(self.style_letters)
        self.span_colour.more.connect(lambda: self.pick.emit("span"))
        self.span_colour.setToolTip("Select letters in the text, then choose their colour")
        v.addLayout(row("Letters", self.span_colour))
        self.span_clear = QPushButton("CLEAR LETTER COLOURS")
        self.span_clear.setObjectName("bin")
        self.span_clear.setCursor(Qt.CursorShape.PointingHandCursor)
        self.span_clear.clicked.connect(lambda: self._set("spans", ()))
        v.addWidget(self.span_clear)

        self.scroll_switch = Switch()
        self.scroll_switch.toggled.connect(lambda on: self._set("scroll", on))
        v.addLayout(section("Position", None))
        knob("tx", "Position X", -1920.0, 1920.0, lambda x: f"{x:.0f}")
        knob("ty", "Position Y", -1080.0, 1080.0, lambda x: f"{x:.0f}")
        v.addLayout(row("Roll", self.scroll_switch))

        self.bg_switch = Switch()
        self.bg_switch.toggled.connect(lambda on: self._switch("bg", on, 75.0))
        v.addLayout(section("Background", self.bg_switch))
        knob("bg", "Opacity", 0.0, 100.0, lambda x: f"{x:.0f} %")
        knob("corner", "Corner", 0.0, 60.0, lambda x: f"{x:.0f}")
        self.card = Swatches()
        self.card.chosen.connect(lambda c: self._set("card", c))
        self.card.more.connect(lambda: self.pick.emit("card"))
        self.card_row = QWidget()
        cl = QVBoxLayout(self.card_row)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.addLayout(row("Card", self.card))
        self.card_label = cl.itemAt(0).layout().itemAt(0).widget()
        # a Gradient generator: its second colour and its direction
        self.card_end = Swatches()
        self.card_end.chosen.connect(lambda c: self._set("card_end", c))
        self.card_end.more.connect(lambda: self.pick.emit("card_end"))
        self.gradient_row = QWidget()
        gl = QVBoxLayout(self.gradient_row)
        gl.setContentsMargins(0, 0, 0, 0)
        gl.addLayout(row("End color", self.card_end))
        self.end_label = gl.itemAt(0).layout().itemAt(0).widget()
        angle = Knob("Angle", -180.0, 180.0, float(TITLE["angle"]), lambda x: f"{x:.0f}°")
        angle.begin.connect(self.begin)
        angle.change.connect(lambda val: self._knob("angle", val))
        self.knobs["angle"] = angle
        gl.addWidget(angle)
        # Fast Noise: how big its clouds are, and which pattern
        detail = Knob("Detail", 8.0, 800.0, float(TITLE["noise_detail"]), lambda x: f"{x:.0f} px")
        detail.begin.connect(self.begin)
        detail.change.connect(lambda val: self._knob("noise_detail", val))
        self.knobs["noise_detail"] = detail
        gl.addWidget(detail)
        seed = Knob("Seed", 0.0, 999.0, float(TITLE["noise_seed"]), lambda x: f"{x:.0f}")
        seed.begin.connect(self.begin)
        seed.change.connect(lambda val: self._knob("noise_seed", int(round(val))))
        self.knobs["noise_seed"] = seed
        gl.addWidget(seed)
        cl.addWidget(self.gradient_row)
        # a Four Color Gradient: the two bottom corners (the card row is top left, END COLOR top right)
        self.card_bl = Swatches()
        self.card_bl.chosen.connect(lambda c: self._set("card_bl", c))
        self.card_bl.more.connect(lambda: self.pick.emit("card_bl"))
        self.card_br = Swatches()
        self.card_br.chosen.connect(lambda c: self._set("card_br", c))
        self.card_br.more.connect(lambda: self.pick.emit("card_br"))
        self.corners_row = QWidget()
        kl = QVBoxLayout(self.corners_row)
        kl.setContentsMargins(0, 0, 0, 0)
        kl.addLayout(row("Bottom left", self.card_bl))
        kl.addLayout(row("Bottom right", self.card_br))
        cl.addWidget(self.corners_row)
        v.addWidget(self.card_row)

        self.stroke_switch = Switch()
        self.stroke_switch.toggled.connect(lambda on: self._switch("stroke", on, 4.0))
        v.addLayout(section("Stroke", self.stroke_switch))
        knob("stroke", "Size", 0.0, 40.0, lambda x: f"{x:.0f}")
        self.stroke_colour = Swatches()
        self.stroke_colour.chosen.connect(lambda c: self._set("stroke_color", c))
        self.stroke_colour.more.connect(lambda: self.pick.emit("stroke_color"))
        v.addLayout(row("Color", self.stroke_colour))

        self.gradient_switch = Switch()
        self.gradient_switch.toggled.connect(lambda on: self._set("fill_end", GRADIENT_END if on else ""))
        v.addLayout(section("Gradient", self.gradient_switch))
        self.fill_end = Swatches()
        self.fill_end.chosen.connect(lambda c: self._set("fill_end", c))
        self.fill_end.more.connect(lambda: self.pick.emit("fill_end"))
        v.addLayout(row("End color", self.fill_end))
        knob("fill_angle", "Angle", -180.0, 180.0, lambda x: f"{x:.0f}°")

        self.shadow_switch = Switch()
        self.shadow_switch.toggled.connect(lambda on: self._switch("shadow", on, 4.0))
        v.addLayout(section("Drop shadow", self.shadow_switch))
        knob("shadow", "Distance", 0.0, 40.0, lambda x: f"{x:.0f}")
        knob("softness", "Softness", 0.0, 40.0, lambda x: f"{x:.0f}")
        knob("shadow_angle", "Angle", -180.0, 180.0, lambda x: f"{x:.0f}°")
        knob("shadow_opacity", "Opacity", 0.0, 100.0, lambda x: f"{x:.0f} %")
        self.shadow_colour = Swatches()
        self.shadow_colour.chosen.connect(lambda c: self._set("shadow_color", c))
        self.shadow_colour.more.connect(lambda: self.pick.emit("shadow_color"))
        v.addLayout(row("Color", self.shadow_colour))

        self.glow_switch = Switch()                     # Text+'s glow (titles.glow_pass)
        self.glow_switch.toggled.connect(lambda on: self._switch("glow", on, 12.0))
        v.addLayout(section("Glow", self.glow_switch))
        knob("glow", "Radius", 0.0, 80.0, lambda x: f"{x:.0f}")
        knob("glow_strength", "Strength", 0.0, 100.0, lambda x: f"{x:.0f} %")
        self.glow_colour = Swatches()
        self.glow_colour.chosen.connect(lambda c: self._set("glow_color", c))
        self.glow_colour.more.connect(lambda: self.pick.emit("glow_color"))
        v.addLayout(row("Color", self.glow_colour))

        v.addLayout(section("Fades", None))
        knob("title_in", "Fade in", 0.0, 125.0, lambda x: f"{x:.0f} F")
        knob("title_out", "Fade out", 0.0, 125.0, lambda x: f"{x:.0f} F")
        knob("write_on", "Write on", 0.0, 250.0, lambda x: "OFF" if x < 0.5 else f"{x:.0f} F")   # Resolve's Write On

        # Fusion's Rectangle / Ellipse (titles.shape): shown only for a shape
        self.shape_label = QLabel("SHAPE")
        self.shape_label.setProperty("role", "field")
        v.addWidget(self.shape_label)
        knob("shape_w", "Width", 4.0, 4000.0, lambda x: f"{x:.0f}")
        knob("shape_h", "Height", 4.0, 4000.0, lambda x: f"{x:.0f}")

        # Resolve's animated templates (titleanim.py): how it arrives and leaves
        v.addLayout(section("Animation", None))
        self.anim_boxes = {}
        for side, label in (("in", "In"), ("out", "Out")):
            box = QComboBox()
            for k in titleanim.KINDS:
                box.addItem(titleanim.NAMES[k], k)
            box.currentIndexChanged.connect(lambda _=0, s=side, b=box: self._set(f"anim_{s}", b.currentData()))
            self.anim_boxes[side] = box
            v.addLayout(row(label, box))
            knob(f"anim_{side}_frames", f"{label} length", 1.0, 125.0, lambda x: f"{x:.0f} F")
        # Fusion's Follower (titles.follow_*): the letters one by one
        self.follow_box = QComboBox()
        for k in titles.FOLLOW_KINDS:
            self.follow_box.addItem(titles.FOLLOW_NAMES[k], k)
        self.follow_box.currentIndexChanged.connect(lambda _=0: self._set("follow", self.follow_box.currentData()))
        v.addLayout(row("Letters", self.follow_box))
        knob("follow_frames", "Letter length", 1.0, 60.0, lambda x: f"{x:.0f} F")
        knob("follow_delay", "Letter delay", 0.0, 30.0, lambda x: f"{x:.0f} F")
        v.addStretch(1)

    # ------------------------------------------------------------------ showing a clip
    def set_clip(self, values: dict, frames: int, width: int, height: int):
        """Show a title clip's values (`frames`: its length, the fades' limit; width / height: the project's)."""
        self._loading = True
        try:
            self.values = dict(values)
            self.dims = (frames, width, height)
            if self.text.toPlainText() != str(values["text"]):
                self.text.setPlainText(str(values["text"]))
            if self.font_box.findText(str(values["font"])) < 0:
                self.font_box.addItem(str(values["font"]))
            self.font_box.setCurrentText(str(values["font"]))
            self.style_box.setCurrentText(str(values["style"]))
            self.colour.set_colour(str(values["color"]))
            self.knobs["tx"].low, self.knobs["tx"].high = -float(width), float(width)
            self.knobs["ty"].low, self.knobs["ty"].high = -float(height), float(height)
            shaped = bool(values.get("shape"))
            for w in (self.shape_label, self.knobs["shape_w"], self.knobs["shape_h"]):
                w.setVisible(shaped)
            for side, box in self.anim_boxes.items():
                kind = str(values.get(f"anim_{side}") or "")
                box.setCurrentIndex(max(0, box.findData(kind)))
                self.knobs[f"anim_{side}_frames"].setVisible(bool(kind))
            self.knobs["circle_angle"].setVisible(float(values.get("circle") or 0) > 0)
            follow = str(values.get("follow") or "")
            self.follow_box.setCurrentIndex(max(0, self.follow_box.findData(follow)))
            for key in ("follow_frames", "follow_delay"):
                self.knobs[key].setVisible(bool(follow))
            for key in ("title_in", "title_out", "write_on", "anim_in_frames", "anim_out_frames"):
                self.knobs[key].high = float(max(1, frames))
            for key, k in self.knobs.items():
                k.set_value(float(values.get(key, TITLE[key])))
            for a, k in self.align_keys.items():
                k.setChecked(values["align"] == a)
            self.scroll_switch.set_on(bool(values["scroll"]))
            for key, k in self.line_keys.items():
                k.setChecked(bool(values.get(key)))
            self.bg_switch.set_on(float(values["bg"]) > 0)
            self.shadow_switch.set_on(float(values["shadow"]) > 0)
            self.stroke_switch.set_on(float(values.get("stroke") or 0) > 0)
            self.stroke_colour.set_colour(str(values.get("stroke_color") or TITLE["stroke_color"]))
            self.gradient_switch.set_on(bool(values.get("fill_end")))
            self.fill_end.set_colour(str(values.get("fill_end") or GRADIENT_END))
            self.shadow_colour.set_colour(str(values.get("shadow_color") or TITLE["shadow_color"]))
            self.glow_switch.set_on(float(values.get("glow") or 0) > 0)
            self.glow_colour.set_colour(str(values.get("glow_color") or TITLE["glow_color"]))
            pattern = values.get("pattern") or ""
            self.card_row.setVisible(bool(values["card"]) and pattern in ("", "gradient", "radial", "four_color",
                                                                          "noise"))
            self.gradient_row.setVisible(pattern in ("gradient", "radial", "four_color", "noise"))
            self.knobs["angle"].setVisible(pattern == "gradient")
            for key in ("noise_detail", "noise_seed"):
                self.knobs[key].setVisible(pattern == "noise")
            self.corners_row.setVisible(pattern == "four_color")
            four = pattern == "four_color"           # the same two rows name the top corners there
            noise = pattern == "noise"
            self.card_label.setText("TOP LEFT" if four else "MIDDLE" if pattern == "radial"
                                    else "DARK" if noise else "CARD")
            self.end_label.setText("TOP RIGHT" if four else "LIGHT" if noise else "END COLOR")
            if values["card"]:
                self.card.set_colour(str(values["card"]))
            if pattern in ("gradient", "radial", "four_color", "noise"):
                self.card_end.set_colour(str(values.get("card_end") or "#DE0639"))
            if pattern == "four_color":
                self.card_bl.set_colour(str(values.get("card_bl") or TITLE["card_bl"]))
                self.card_br.set_colour(str(values.get("card_br") or TITLE["card_br"]))
        finally:
            self._loading = False

    def focus_text(self):
        """Double-click on a title: the text, all of it selected, ready to type over."""
        self.text.setFocus()
        self.text.selectAll()

    # ------------------------------------------------------------------ changes
    def _set(self, key: str, value):
        if self._loading or self.values.get(key) == value:
            return
        self.begin.emit()
        self.values[key] = value
        self.change.emit(key, value)
        self.set_clip(self.values, *self.dims)

    def _knob(self, key: str, value: float):
        if self._loading:
            return
        self.values[key] = value
        self.change.emit(key, value)
        if key in ("bg", "shadow", "stroke"):
            {"bg": self.bg_switch, "shadow": self.shadow_switch, "stroke": self.stroke_switch}[key].set_on(value > 0)

    def _switch(self, key: str, on: bool, default: float):
        self._set(key, default if on else 0.0)

    def style_letters(self, colour: str):
        """The letters selected in the text box take `colour` (titles.add_span); nothing selected says so."""
        c = self.text.textCursor()
        try:
            spans = titles.add_span(self.values, c.selectionStart(), c.selectionEnd(), colour)
        except ValueError as e:
            self.said.emit(str(e))
            return
        self._set("spans", spans)

    def _typed(self):
        if self._loading:
            return
        if not self._typing:
            self.begin.emit()
            self._typing = True
        self.values["text"] = self.text.toPlainText()
        self.change.emit("text", self.values["text"])

    def _focus_out(self, e):
        self._typing = False
        QPlainTextEdit.focusOutEvent(self.text, e)
