"""The inspector's EFFECTS section (Resolve's Effects tab in the inspector): the chosen video clip's effects, top to
bottom in the order they run. Each has its name, an ON key, ▲ / ▼ to change its place, ✕ to take it off, and a slim
slider per setting (inspector.Knob; ◀ ◆ ▶ keyframes on the settings `fx.animatable` allows). A drag is one Undo step (`begin`, then `change`), as with the
transform; a chroma key's colour is a swatch that asks for a colour (`pick_color`)."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from . import fx
from . import keys as keyframes


def fmt_for(step: float):
    if step >= 1:
        return lambda v: f"{v:.0f}"
    return lambda v: f"{v:.1f}"


class FxPanel(QWidget):
    begin = Signal()
    change = Signal(int, str, float)        # effect index, setting, value (while dragging)
    toggle = Signal(int, bool)
    remove = Signal(int)
    move = Signal(int, int)                 # from, to
    pick_color = Signal(int)
    key = Signal(int, str)                  # ◆ on a setting
    key_step = Signal(int, str, int)        # ◀ (-1) / ▶ (1)

    def __init__(self, title: str = "EFFECTS", empty: str = "Drag an effect from the Effects library onto the clip."):
        super().__init__()
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(0, 0, 0, 0)
        self.v.setSpacing(8)
        head = QLabel(title)
        head.setProperty("role", "field")
        self.v.addWidget(head)
        self.body = QWidget()
        self.rows = QVBoxLayout(self.body)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(10)
        self.v.addWidget(self.body)
        self.none = QLabel(empty)
        self.none.setProperty("role", "dim")
        self.none.setWordWrap(True)
        self.v.addWidget(self.none)
        self.knobs: dict[tuple[int, str], object] = {}
        self.keys: dict[tuple[int, str], QPushButton] = {}
        self._shown: list | None = None
        self._clip = None
        self._rel: int | None = None

    def _clear(self):
        while self.rows.count():
            w = self.rows.takeAt(0).widget()
            if w is not None:
                w.hide()                      # hidden at once; deleteLater waits for the event loop
                w.deleteLater()
        self.knobs.clear()
        self.keys.clear()

    def show_clip(self, clip):
        """The clip's effects (None: nothing chosen). Rebuilt only when the list or a setting changed elsewhere."""
        effects = fx.of(clip) if clip is not None else []
        self._clip = clip
        # rebuilt when the list, an ON state or a colour differs; slider values are only set
        shape = [(e["kind"], e["on"], tuple(v for v in e.values() if isinstance(v, str))) for e in effects]
        if self._shown == shape:
            self._values(effects)
            return
        self._shown = shape
        self._clear()
        from .inspector import Knob
        for i, e in enumerate(effects):
            box = QWidget()
            bl = QVBoxLayout(box)
            bl.setContentsMargins(0, 0, 0, 0)
            bl.setSpacing(2)
            h = QHBoxLayout()
            h.setSpacing(4)
            name = QLabel(fx.name(e["kind"]).upper())
            name.setProperty("role", "field" if e["on"] else "dim")
            h.addWidget(name)
            h.addStretch(1)
            for text, tip, key, fn in (("ON" if e["on"] else "OFF", "Switch the effect on or off", "on",
                                        lambda _=False, i=i, on=e["on"]: self.toggle.emit(i, not on)),
                                       ("▲", "Run it earlier", "up", lambda _=False, i=i: self.move.emit(i, i - 1)),
                                       ("▼", "Run it later", "down", lambda _=False, i=i: self.move.emit(i, i + 1)),
                                       ("✕", "Take the effect off", "remove", lambda _=False, i=i: self.remove.emit(i))):
                k = QPushButton(text)
                k.setObjectName("bin")
                k.setCheckable(key == "on")
                k.setChecked(key == "on" and e["on"])
                k.setToolTip(tip)
                k.setCursor(Qt.CursorShape.PointingHandCursor)
                k.setEnabled(not ((key == "up" and i == 0) or (key == "down" and i == len(effects) - 1)))
                k.clicked.connect(fn)
                h.addWidget(k)
                self.keys[(i, key)] = k
            bl.addLayout(h)
            for key, (label, lo, hi, default, step) in fx.params(e["kind"]).items():
                if isinstance(default, str):               # a colour: a swatch that asks
                    sw = QPushButton(f"{label.upper()}  {e[key]}")
                    sw.setObjectName("bin")
                    sw.setStyleSheet(f"QPushButton {{ border-left: 14px solid {e[key]}; }}")
                    sw.setCursor(Qt.CursorShape.PointingHandCursor)
                    sw.clicked.connect(lambda _=False, i=i: self.pick_color.emit(i))
                    bl.addWidget(sw)
                    self.keys[(i, key)] = sw
                    continue
                k = Knob(label, lo, hi, default, fmt_for(step), keys=fx.animatable(e["kind"], key))
                k.key.connect(lambda i=i, key=key: self.key.emit(i, key))
                k.step.connect(lambda s, i=i, key=key: self.key_step.emit(i, key, s))
                k.begin.connect(self.begin)
                k.change.connect(lambda val, i=i, key=key, step=step:
                                 self.change.emit(i, key, round(val) if step >= 1 else val))
                bl.addWidget(k)
                self.knobs[(i, key)] = k
            self.rows.addWidget(box)
        self.none.setVisible(not effects)
        self._values(effects)

    def show_at(self, clip, rel: int | None):
        """The values playing at the clip's frame `rel` and the ◀ ◆ ▶ states (the playhead moved)."""
        self._rel = rel
        if clip is self._clip and clip is not None:
            self._values(fx.of(clip))

    def _values(self, effects):
        c, rel = self._clip, self._rel
        for (i, key), k in self.knobs.items():
            if i >= len(effects):
                continue
            name = keyframes.effect_name(i, key)
            if c is None or not keyframes.animated(c, name):
                k.set_value(float(effects[i][key]))
                k.set_keys("off", False, False)
                continue
            r = 0 if rel is None else rel
            k.set_value(keyframes.value_at(c, name, r))
            if rel is None:
                k.set_keys(keyframes.state(c, name, -1), False, False)
            else:
                k.set_keys(keyframes.state(c, name, r), keyframes.neighbour(c, [name], r, -1) is not None,
                           keyframes.neighbour(c, [name], r, 1) is not None)


class _Holder:
    """What FxPanel shows: anything with `props["fx"]` (a clip, or here the track's list being edited)."""
    def __init__(self, effects):
        self.props = {"fx": effects}


class TrackFxDialog:
    """Fairlight's track FX for one audio track: its effects as the inspector shows a clip's, plus an ADD list of the
    audio effects. Works on a copy; OK returns `effects` (one Undo step in the window)."""

    def __new__(cls, parent, track_name: str, effects):
        from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox

        d = QDialog(parent)
        d.setWindowTitle(f"Track FX · {track_name}")
        d.effects = [dict(e) for e in effects]
        v = QVBoxLayout(d)
        panel = FxPanel("TRACK FX", "No effects on this track yet: choose one and ADD.")
        v.addWidget(panel)
        row = QHBoxLayout()
        pick = QComboBox()
        for kind in fx.AUDIO_EFFECTS:
            pick.addItem(fx.name(kind).upper(), kind)
        add = QPushButton("ADD")
        row.addWidget(pick, 1)
        row.addWidget(add)
        v.addLayout(row)
        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        box.accepted.connect(d.accept)
        box.rejected.connect(d.reject)
        v.addWidget(box)

        def show():
            panel.show_clip(_Holder(d.effects))

        def changed(i, key, value):
            if 0 <= i < len(d.effects):
                d.effects[i][key] = value

        def toggled(i, on):
            if 0 <= i < len(d.effects):
                d.effects[i]["on"] = on
                show()

        def removed(i):
            if 0 <= i < len(d.effects):
                del d.effects[i]
                show()

        def moved(i, to):
            if 0 <= i < len(d.effects):
                e = d.effects.pop(i)
                d.effects.insert(max(0, min(len(d.effects), to)), e)
                show()

        def added():
            d.effects.append(fx.new(pick.currentData()))
            show()

        panel.change.connect(changed)
        panel.toggle.connect(toggled)
        panel.remove.connect(removed)
        panel.move.connect(moved)
        add.clicked.connect(added)
        show()
        return d
