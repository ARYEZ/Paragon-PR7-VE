"""The Effects library (Resolve's, beside the media pool): TRANSITIONS, TITLES, GENERATORS and EFFECTS as tiles. An
effect is dragged onto a video clip (FX_MIME) or double-clicked to go on the chosen clips; its tile shows the effect on a
stand-in shot. A title or a
generator is dragged onto a video track (TITLE_MIME carries its kind) or double-clicked to land at the playhead. A
transition is dragged onto a cut (TRANSITION_MIME) or double-clicked to go on the selected cut; ★ marks the standard
one (Ctrl+T). A title tile's picture is the title itself, drawn by titles.render, so what you see is what lands on the
timeline; a transition tile shows its own movement partway through (or a cross fade's two curves)."""
from __future__ import annotations

import math
import random

from PySide6.QtCore import QAbstractListModel, QMimeData, QModelIndex, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF, QRadialGradient,
                           QTransform)
from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListView, QPushButton, QStyle, QStyledItemDelegate,
                               QVBoxLayout, QWidget)

from . import fx, theme, titles, transitions
from .project import TITLE, TITLE_NAMES, Project
from .timeline_view import FX_MIME, TITLE_MIME, TRANSITION_MIME, font

TRANSITION_KINDS = list(transitions.KINDS) + list(transitions.AUDIO_KINDS)
TABS = {"TRANSITIONS": TRANSITION_KINDS,
        "TITLES": ["text", "scroll", "lower_left", "lower_middle", "lower_right", "card", "slide_lower",
                   "rise_title", "pop_title", "circle_title"],
        "GENERATORS": ["solid", "gradient", "radial", "four_color", "fast_noise", "grey_scale", "ten_step", "countdown", "rectangle", "ellipse",
                       "adjustment"],
        "EFFECTS": ["fx." + k for k in fx.ORDER],
        "AUDIO FX": ["fx." + k for k in fx.AUDIO_ORDER]}           # Resolve's Audio FX (Fairlight FX)
FX_KINDS = TABS["EFFECTS"] + TABS["AUDIO FX"]
NAMES = {**TITLE_NAMES, **transitions.KINDS, **transitions.AUDIO_KINDS,
         **{"fx." + k: fx.name(k) for k in fx.ORDER + fx.AUDIO_ORDER}}
HINTS = {"TRANSITIONS": "DRAG ONTO A CUT · ★ = CTRL+T",
         "TITLES": "DRAG A TITLE ONTO THE TIMELINE",
         "GENERATORS": "DRAG A GENERATOR ONTO THE TIMELINE",
         "EFFECTS": "DRAG AN EFFECT ONTO A CLIP · DOUBLE-CLICK = THE CHOSEN CLIPS",
         "AUDIO FX": "DRAG ONTO A SOUND CLIP · DOUBLE-CLICK = THE CHOSEN SOUND CLIPS",
         "FAVORITES": "RIGHT-CLICK A TILE IN ANY TAB · ADD TO FAVORITES"}
FAVORITES = "FAVORITES"            # Resolve's Favorites: tiles from every tab, in the order they were added


def favorites() -> list[str]:
    """The favourite tiles (setting effect_favorites), kinds that no longer exist left out."""
    from . import settings
    known = {k for ks in TABS.values() for k in ks}
    return [k for k in settings.get_list("effect_favorites") if k in known]


def set_favorite(kind: str, on: bool) -> list[str]:
    from . import settings
    now = favorites()
    if on and kind not in now:
        now.append(kind)
    elif not on and kind in now:
        now.remove(kind)
    settings.set("effect_favorites", now)
    return now
TILE = (120, 68)


def preset_values(kind: str) -> dict:
    """A kind's values as a new title has them (a 1920 x 1080 project's)."""
    return {**TITLE, **Project(1920, 1080).title_preset(kind)}


def shot(p: QPainter, r: QRectF, which: int):
    """A tile's stand-in shots: A dark with a pearl sun, B the family gradient with an onyx hill."""
    if which == 0:
        p.fillRect(r, QColor("#1A1214"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#F6EEEA"))
        p.drawEllipse(QPointF(r.left() + r.width() * 0.3, r.top() + r.height() * 0.42), r.height() * 0.18,
                      r.height() * 0.18)
    else:
        p.fillRect(r, theme.family_gradient(r.left(), r.top(), r.right(), r.bottom()))
        hill = QPainterPath()
        hill.moveTo(r.left(), r.bottom())
        hill.quadTo(r.center().x(), r.top() + r.height() * 0.35, r.right(), r.bottom())
        p.fillPath(hill, QColor("#1A1214"))


def transition_picture(p: QPainter, r: QRectF, kind: str, t: float):
    """Shot A giving way to shot B by `kind`, `t` of the way through (the mock-up's drawing)."""
    p.save()
    p.setClipRect(r)
    if kind in transitions.AUDIO_KINDS:          # two curves crossing: how loud each side is through the fade
        p.fillRect(r, QColor("#1A1214"))
        for side, colour in ((0, "#F4B49A"), (1, "#FF7A1A")):
            pts = [QPointF(r.left() + 10 + x / 40 * (r.width() - 20),
                           r.bottom() - 10 - transitions.gains(kind, x / 40)[side] * (r.height() - 20))
                   for x in range(41)]
            p.setPen(QPen(QColor(colour), 3))
            p.drawPolyline(pts)
    elif kind in ("dissolve", "smooth"):
        shot(p, r, 0)
        p.setOpacity(t)
        shot(p, r, 1)
    elif kind == "blur":                         # a dissolve through a blur: shrunk and grown back smoothly
        w, h = max(1, int(r.width())), max(1, int(r.height()))
        layer = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        q = QPainter(layer)
        shot(q, QRectF(0, 0, w, h), 0)
        q.setOpacity(t)
        shot(q, QRectF(0, 0, w, h), 1)
        q.end()
        k = max(1, int(1 + 11 * (1 - abs(2 * t - 1))))
        small = layer.scaled(max(1, w // k), max(1, h // k), Qt.AspectRatioMode.IgnoreAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
        p.drawImage(r, small.scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio,
                                    Qt.TransformationMode.SmoothTransformation))
    elif kind in transitions.BLENDS:             # both shots, each at its level, added / the lighter kept
        a, b = transitions.blend_levels(t)
        shot(p, r, 0)
        p.fillRect(r, QColor(0, 0, 0, int(255 * (1 - a))))
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus if transitions.BLENDS[kind] == "add"
                             else QPainter.CompositionMode.CompositionMode_Lighten)
        layer = QImage(max(1, int(r.width())), max(1, int(r.height())), QImage.Format.Format_ARGB32_Premultiplied)
        layer.fill(QColor(0, 0, 0))
        q = QPainter(layer)
        shot(q, QRectF(0, 0, layer.width(), layer.height()), 1)
        q.fillRect(QRectF(0, 0, layer.width(), layer.height()), QColor(0, 0, 0, int(255 * (1 - b))))
        q.end()
        p.drawImage(r.topLeft(), layer)
    elif kind == "flash":                        # burnt out to white at the middle, then B out of the white
        shot(p, r, 0 if t < 0.5 else 1)
        p.fillRect(r, QColor(255, 255, 255, int(255 * (1 - abs(t - 0.5) * 2))))
    elif kind == "dip":
        shot(p, r, 0 if t < 0.5 else 1)
        p.fillRect(r, QColor(0, 0, 0, int(255 * (1 - abs(t - 0.5) * 2))))
    elif kind == "push":
        shot(p, r.translated(-r.width() * t, 0), 0)
        shot(p, r.translated(r.width() * (1 - t), 0), 1)
    elif kind in transitions.ZOOMS:              # A flies past as B settles in from the distance
        (a0, a1), (b0, b1) = transitions.zoom_scales(False)

        def scaled(s):
            w, h = r.width() * s, r.height() * s
            return QRectF(r.center().x() - w / 2, r.center().y() - h / 2, w, h)
        p.fillRect(r, QColor(0, 0, 0))
        shot(p, scaled(a0 + (a1 - a0) * t), 0)
        p.setOpacity(t)
        p.fillRect(r, QColor(0, 0, 0))
        shot(p, scaled(b0 + (b1 - b0) * t), 1)
    elif kind in transitions.SPLITS:             # A's halves part left and right over B
        shot(p, r, 1)
        m = r.width() / 2 * t
        left, right = QRectF(r.left(), r.top(), r.width() / 2, r.height()), \
            QRectF(r.center().x(), r.top(), r.width() / 2, r.height())
        for half, move in ((left, -m), (right, m)):
            p.save()
            p.setClipRect(half.translated(move, 0).intersected(r))
            shot(p, r.translated(move, 0), 0)
            p.restore()
    elif kind in transitions.SPINS:              # B turns in from a speck in the middle over A
        shot(p, r, 0)
        s = transitions.SPIN_START + (1 - transitions.SPIN_START) * t
        p.save()
        p.translate(r.center())
        p.rotate(transitions.spin_turn(False) * (1 - t))
        p.scale(s, s)
        shot(p, QRectF(-r.width() / 2, -r.height() / 2, r.width(), r.height()), 1)
        p.restore()
    elif kind == "slide":
        shot(p, r, 0)
        shot(p, r.translated(r.width() * (1 - t), 0), 1)
    else:
        shot(p, r, 0)
        shape = QPainterPath()
        c = r.center()
        if kind == "edge":
            shape.addRect(QRectF(r.left(), r.top(), r.width() * t, r.height()))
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
        else:                                    # the newer wipes: drawn from their own luma map
            shape = None
        if shape is None:
            w, h = max(1, int(r.width())), max(1, int(r.height()))
            v = transitions.luma_map(kind, 0.0, "linear", False, (w, h))
            b = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
            b.fill(QColor(0, 0, 0, 0))
            q = QPainter(b)
            shot(q, QRectF(0, 0, w, h), 1)
            q.end()
            alpha = ((v <= t) * 255).astype("uint8")
            mask = QImage(alpha.tobytes(), w, h, w, QImage.Format.Format_Alpha8).copy()
            q = QPainter(b)
            q.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
            q.drawImage(0, 0, mask)
            q.end()
            p.drawImage(r.topLeft(), b)
        else:
            p.setClipPath(shape, Qt.ClipOperation.IntersectClip)
            shot(p, r, 1)
    p.restore()


def audio_picture(p: QPainter, r: QRectF, kind: str):
    """An audio effect's tile: a waveform (the family's orange, its repeats / room in peach) shaped by the effect."""
    p.fillRect(r, QColor("#1A1416"))
    mid, w, h = r.center().y(), r.width(), r.height()
    steps = int(w)

    def wave(env, colour, x0=0.0, width=1.0):
        path = QPainterPath()
        for i in range(steps + 1):
            x = r.left() + i
            u = i / steps
            a = env(u) * math.sin(u * 90) * h * 0.36
            (path.moveTo if i == 0 else path.lineTo)(QPointF(x, mid - a))
        p.setPen(QPen(QColor(colour), width * 2.2))
        p.drawPath(path)

    burst = lambda u, at=0.08, n=0.22, g=1.0: g * (1.0 if at <= u < at + n else 0.0)
    if kind == "echo":
        for k, g in enumerate((0.38, 0.6)[::-1]):
            wave(lambda u, k=k, g=g: burst(u, 0.08 + 0.3 * (2 - k), g=g * 0.8), "#F5A07A")
        wave(lambda u: burst(u), "#FF7A1A")
    elif kind == "reverb":
        wave(lambda u: (1.0 if 0.08 <= u < 0.3 else math.exp(-(u - 0.3) * 5) * 0.7 if u >= 0.3 else 0), "#F5A07A")
        wave(lambda u: burst(u), "#FF7A1A")
    elif kind == "tremolo":
        wave(lambda u: 0.15 + 0.85 * abs(math.sin(u * math.pi * 4)), "#FF7A1A")
    elif kind == "filter":
        wave(lambda u: 0.25 + 0.7 * math.exp(-((u - 0.5) / 0.22) ** 2), "#FF7A1A")
    elif kind == "compressor":
        wave(lambda u: 0.95 if 0.15 <= u < 0.45 else 0.35 if u >= 0.45 else 0.0, "#F5A07A")
        wave(lambda u: 0.55 if 0.15 <= u < 0.45 else 0.35 if u >= 0.45 else 0.0, "#FF7A1A")
    elif kind == "graphic_eq":                      # ten sliders, a smile curve
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(10):
            x = r.left() + r.width() * (i + 0.5) / 10
            v = ((i - 4.5) / 4.5) ** 2 * 0.7 + 0.15
            p.setBrush(QColor("#F5A07A") if i in (0, 9) else QColor("#FF7A1A"))
            p.drawRoundedRect(QRectF(x - w * 0.025, mid - h * 0.4 * v, w * 0.05, h * 0.8 * v), 2, 2)
    elif kind == "vocal":                           # rumble gone, the voice lifted and evened
        wave(lambda u: 0.3 + 0.6 * abs(math.sin(u * math.pi * 5)), "#F5A07A", width=0.7)
        wave(lambda u: 0.55 + 0.2 * abs(math.sin(u * math.pi * 5)), "#FF7A1A")
    elif kind == "leveler":                         # quiet then loud before (peach), one level after (orange)
        wave(lambda u: 0.25 if u < 0.5 else 0.95, "#F5A07A", width=0.7)
        wave(lambda u: 0.6, "#FF7A1A")
    elif kind == "multiband":                         # three bands, each held under its own line
        loud = lambda u: (0.95, 0.55, 0.75)[min(2, int(u * 3))] * abs(math.sin(u * math.pi * 6))
        wave(loud, "#F5A07A", width=0.7)
        wave(lambda u: min((0.45, 0.4, 0.35)[min(2, int(u * 3))], loud(u)), "#FF7A1A")
        p.setPen(QPen(QColor(255, 255, 255, 120), 1, Qt.PenStyle.DashLine))
        for u in (0.33, 0.66):
            p.drawLine(QPointF(r.left() + r.width() * u, r.top()), QPointF(r.left() + r.width() * u, r.bottom()))
    elif kind == "dialogue":                          # noise between words and harsh peaks before, one even voice after
        rough = lambda u: 0.15 if int(u * 6) % 2 else (0.95 if int(u * 24) % 4 == 1 else 0.55)  # noqa: E731
        wave(rough, "#F5A07A", width=0.7)
        wave(lambda u: 0.0 if int(u * 6) % 2 else 0.6, "#FF7A1A")
    elif kind == "deesser":                           # sharp peaks (the s sounds) held down, the rest untouched
        hiss = lambda u: 0.95 if int(u * 8) % 3 == 1 else 0.4  # noqa: E731
        wave(hiss, "#F5A07A")
        wave(lambda u: min(0.5, hiss(u)), "#FF7A1A")
    elif kind == "stereo_fixer":                      # two channels crossing over: left (peach) and right (orange) swap
        wave(lambda u: 0.8 * (1 - 2 * u) * math.sin(u * math.pi * 9), "#F5A07A")
        wave(lambda u: 0.8 * (2 * u - 1) * math.sin(u * math.pi * 9 + 1), "#FF7A1A")
    elif kind == "lofi":                              # the smooth wave (peach) and its stair-stepped copy (orange)
        wave(lambda u: 0.8, "#F5A07A", width=0.6)
        path = QPainterPath()
        for i in range(steps + 1):
            u = (i // 8 * 8) / steps
            a = round(0.8 * math.sin(u * 90) * 3) / 3 * h * 0.36
            (path.moveTo if i == 0 else path.lineTo)(QPointF(r.left() + i, mid - a))
        p.setPen(QPen(QColor("#FF7A1A"), 2.2))
        p.drawPath(path)
    elif kind == "autopan":                           # left (peach) and right (orange) levels swinging in turn
        wave(lambda u: 0.8 * math.cos(u * math.pi * 3), "#F5A07A", width=1.4)
        wave(lambda u: 0.8 * math.sin(u * math.pi * 3), "#FF7A1A")
    elif kind == "ring":                              # the tone (peach) beating into a ring-modulated one (orange)
        wave(lambda u: 0.8, "#F5A07A", width=0.6)
        wave(lambda u: 0.9 * math.sin(u * math.pi * 7), "#FF7A1A")
    elif kind == "pitch":                             # the same wave (peach) and one an octave up (orange)
        for cycles, colour, width in ((12, "#F5A07A", 1.4), (24, "#FF7A1A", 2.2)):
            path = QPainterPath()
            for i in range(steps + 1):
                u = i / steps
                a = 0.75 * math.sin(u * math.pi * cycles) * h * 0.36
                (path.moveTo if i == 0 else path.lineTo)(QPointF(r.left() + i, mid - a))
            p.setPen(QPen(QColor(colour), width))
            p.drawPath(path)
    elif kind == "vibrato":                           # a steady tone whose waves bunch up and spread out
        path = QPainterPath()
        for i in range(steps + 1):
            u = i / steps
            a = 0.8 * math.sin(u * 70 + 4 * math.sin(u * math.pi * 3)) * h * 0.36
            (path.moveTo if i == 0 else path.lineTo)(QPointF(r.left() + i, mid - a))
        p.setPen(QPen(QColor("#FF7A1A"), 2.2))
        p.drawPath(path)
    elif kind == "soft_clip":                         # the loud swell rounded towards the threshold, not cut flat
        wave(lambda u: 0.95 * abs(math.sin(u * math.pi * 3)) + 0.05, "#F5A07A")
        wave(lambda u: 0.55 * math.tanh(1.8 * abs(math.sin(u * math.pi * 3))) + 0.05, "#FF7A1A")
    elif kind == "limiter":
        wave(lambda u: 0.95 * abs(math.sin(u * math.pi * 3)) + 0.05, "#F5A07A")
        wave(lambda u: min(0.55, 0.95 * abs(math.sin(u * math.pi * 3)) + 0.05), "#FF7A1A")
        p.setPen(QPen(QColor("#DE0639"), 1.5, Qt.PenStyle.DashLine))
        for y in (mid - h * 0.5 * 0.55, mid + h * 0.5 * 0.55):
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
    elif kind in ("chorus", "flanger", "phaser"):
        wave(lambda u: 0.8, "#F5A07A", width=0.7)
        n = {"chorus": 2, "flanger": 5, "phaser": 3}[kind]
        wave(lambda u, n=n: 0.45 + 0.4 * math.sin(u * math.pi * n), "#FF7A1A")
    elif kind == "distortion":
        wave(lambda u: 0.9 if 0.1 <= u < 0.9 else 0.0, "#FF7A1A", width=1.4)
        p.setPen(QPen(QColor("#F5A07A"), 2))
        for y in (mid - h * 0.27, mid + h * 0.27):
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
    elif kind == "width":
        wave(lambda u: 0.45, "#F5A07A", width=0.7)
        wave(lambda u: 0.45 + 0.45 * u, "#FF7A1A")
    elif kind == "expander":                          # loud middle kept, the quiet ends turned down (not cut)
        wave(lambda u: 0.95 if 0.3 <= u < 0.7 else 0.12, "#FF7A1A")
        p.setPen(QPen(QColor("#F5A07A"), 2, Qt.PenStyle.DashLine))
        y = mid - h * 0.36 * 0.3
        p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
    elif kind == "gate":
        wave(lambda u: 0.95 if 0.3 <= u < 0.7 else 0.0, "#FF7A1A")
        p.setPen(QPen(QColor("#F5A07A"), 2, Qt.PenStyle.DashLine))
        y = mid - h * 0.36 * 0.3
        p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))


def fx_picture(p: QPainter, r: QRectF, kind: str):
    """Shot B with the effect's look, drawn with Qt (the real effect is FFmpeg's; this only names it in pictures)."""
    w, h = int(r.width()), int(r.height())
    img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    q = QPainter(img)
    q.setRenderHint(QPainter.RenderHint.Antialiasing)
    rr = QRectF(0, 0, w, h)
    if kind == "corner_pin":
        # the shot pinned onto a tilted screen over dark: its corners pulled in unevenly
        q.fillRect(rr, QColor("#241C20"))
        quad = QPolygonF([QPointF(w * 0.18, h * 0.12), QPointF(w * 0.86, h * 0.24), QPointF(w * 0.80, h * 0.82),
                          QPointF(w * 0.10, h * 0.90)])
        t = QTransform()
        if QTransform.quadToQuad(QPolygonF([QPointF(0, 0), QPointF(w, 0), QPointF(w, h), QPointF(0, h)]), quad, t):
            q.setTransform(t)
            shot(q, rr, 1)
            q.resetTransform()
        q.setPen(QColor("#F6EEEA"))
        q.setBrush(QColor("#F6EEEA"))
        for c in quad:
            q.drawEllipse(c, h * 0.035, h * 0.035)
    elif kind == "shape_mask":
        # the shot inside a soft ellipse over the dark of the track below
        q.fillRect(rr, QColor("#241C20"))
        path = QPainterPath()
        path.addEllipse(QPointF(w / 2, h / 2), h * 0.42, h * 0.42)
        q.setClipPath(path)
        shot(q, rr, 1)
        q.setClipping(False)
        q.setPen(QPen(QColor("#F6EEEA"), max(1.0, h / 60), Qt.PenStyle.DashLine))
        q.setBrush(Qt.BrushStyle.NoBrush)
        q.drawEllipse(QPointF(w / 2, h / 2), h * 0.42, h * 0.42)
    elif kind == "luma_key":
        # the shot's dark half keyed out: see-through, so a chequerboard; the light half stays
        shot(q, rr, 1)
        cell = max(4.0, h / 8)
        for iy in range(int(h / cell) + 1):
            for ix in range(int(w / 2 / cell) + 1):
                q.fillRect(QRectF(ix * cell, iy * cell, cell, cell).intersected(QRectF(0, h / 2, w, h / 2)),
                           QColor("#3A3034" if (ix + iy) % 2 else "#241C20"))
    elif kind == "chroma_key":
        # the screen (family orange) on the right; the left half keyed out: see-through, so a chequerboard
        q.fillRect(rr, QColor("#E8641E"))
        cell = max(4.0, h / 8)
        for iy in range(int(h / cell) + 1):
            for ix in range(int(w / 2 / cell) + 1):
                q.fillRect(QRectF(ix * cell, iy * cell, cell, cell).intersected(QRectF(0, 0, w / 2, h)),
                           QColor("#3A3034" if (ix + iy) % 2 else "#241C20"))
        q.setPen(Qt.PenStyle.NoPen)
        q.setBrush(QColor("#F6EEEA"))
        q.drawEllipse(QPointF(w / 2, h * 0.55), h * 0.22, h * 0.3)
    else:
        shot(q, rr, 1)
        q.setPen(Qt.PenStyle.NoPen)
        q.setBrush(QColor("#F6EEEA"))
        q.drawEllipse(QPointF(w * 0.32, h * 0.32), h * 0.13, h * 0.13)
    q.end()
    if kind == "blur":
        img = img.scaled(max(1, w // 12), max(1, h // 12), Qt.AspectRatioMode.IgnoreAspectRatio,
                         Qt.TransformationMode.SmoothTransformation).scaled(
            w, h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    elif kind == "mosaic":
        img = img.scaled(max(1, w // 14), max(1, h // 14)).scaled(w, h)
    elif kind == "scanlines":
        q = QPainter(img)
        for y in range(0, h, max(2, h // 18)):
            q.fillRect(QRectF(0, y, w, max(1.0, h / 60)), QColor(0, 0, 0, 150))
        q.end()
    elif kind == "box_blur":
        # a box blur: the picture shrunk and stretched back without smoothing, then softened once
        img = img.scaled(max(1, w // 6), max(1, h // 6), Qt.AspectRatioMode.IgnoreAspectRatio,
                         Qt.TransformationMode.SmoothTransformation).scaled(
            w, h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    elif kind == "mirror":
        img = img.mirrored(True, False)
    elif kind == "directional":
        # sideways smears: copies of the picture slid along a line, faded in turn
        out = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        out.fill(QColor(0, 0, 0, 0))
        q = QPainter(out)
        for i in range(9):
            q.setOpacity(1 / (i + 1))
            q.drawImage(QPointF((i - 4) * w / 60, 0), img)
        q.end()
        img = out
    elif kind == "aberration":
        # drawn rather than computed so it stays in family colours (an RGB split of white shows cyan fringes)
        q = QPainter(img)
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        shot(q, QRectF(0, 0, w, h), 1)
        q.setPen(Qt.PenStyle.NoPen)
        for dx, colour in ((-h * 0.04, "#DE0639"), (h * 0.04, "#E8641E"), (0, "#F6EEEA")):
            q.setBrush(QColor(colour))
            q.drawEllipse(QPointF(w * 0.32 + dx, h * 0.32), h * 0.13, h * 0.13)
        q.end()
    elif kind == "shake":
        # the picture tilted and drawn again a little off, fainter: a hand-held wobble
        out = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        out.fill(QColor(0, 0, 0, 0))
        q = QPainter(out)
        q.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        for i, (dx, dy, deg, alpha) in enumerate(((0, 0, -4, 1.0), (-w * 0.05, h * 0.04, 2, 0.3),
                                                  (w * 0.05, -h * 0.03, -9, 0.3))):
            q.save()
            q.setOpacity(alpha)
            q.translate(w / 2 + dx, h / 2 + dy)
            q.rotate(deg)
            q.scale(1.2, 1.2)
            q.drawImage(QPointF(-w / 2, -h / 2), img)
            q.restore()
        q.end()
        img = out
    elif kind == "tilt_shift":
        # shot B with its top and bottom thirds softened: the middle band stays crisp
        soft = img.scaled(max(1, w // 10), max(1, h // 10), Qt.AspectRatioMode.IgnoreAspectRatio,
                          Qt.TransformationMode.SmoothTransformation).scaled(
            w, h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        q = QPainter(img)
        q.drawImage(QRectF(0, 0, w, h * 0.33), soft, QRectF(0, 0, w, h * 0.33))
        q.drawImage(QRectF(0, h * 0.67, w, h * 0.33), soft, QRectF(0, h * 0.67, w, h * 0.33))
        q.end()
    elif kind in ("zoom_blur", "radial_blur"):
        # shot B streaked towards (zoom) or around (spin) the middle: the mean of a few turned / scaled copies
        src = img.copy()
        img = QImage(src.size(), src.format())
        n = 6
        for y in range(h):
            for x in range(w):
                u, v = x - w / 2, y - h / 2
                acc = [0, 0, 0]
                for k in range(n):
                    if kind == "zoom_blur":
                        f = 1 - 0.25 * k / (n - 1)
                        sx, sy = w / 2 + u * f, h / 2 + v * f
                    else:
                        a = math.radians(12) * (2 * k / (n - 1) - 1)
                        sx = w / 2 + u * math.cos(a) - v * math.sin(a)
                        sy = h / 2 + u * math.sin(a) + v * math.cos(a)
                    c = QColor(src.pixel(min(w - 1, max(0, int(sx))), min(h - 1, max(0, int(sy)))))
                    acc[0] += c.red()
                    acc[1] += c.green()
                    acc[2] += c.blue()
                img.setPixel(x, y, QColor(acc[0] // n, acc[1] // n, acc[2] // n).rgb())
    elif kind == "matte":
        # a keyed-out round subject over the panel colour, with its edge drawn pulled in and pushed out
        shot_img = img
        img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(QColor("#241C20"))
        q = QPainter(img)
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        centre, rad = QPointF(w / 2, h / 2), h * 0.30
        clip_path = QPainterPath()
        clip_path.addEllipse(centre, rad, rad)
        q.setClipPath(clip_path)
        q.drawImage(0, 0, shot_img)
        q.setClipping(False)
        q.setBrush(Qt.BrushStyle.NoBrush)
        for grow, colour in ((-0.07, "#F6EEEA"), (0.07, "#F4B49A")):
            pen = QPen(QColor(colour), max(1.0, h * 0.012), Qt.PenStyle.DashLine)
            q.setPen(pen)
            q.drawEllipse(centre, rad + h * grow, rad + h * grow)
        q.end()
    elif kind == "lens_blur":
        # shot B out of focus, with a few round highlights (bokeh discs) in pearl and peach
        soft = img.scaled(max(1, w // 14), max(1, h // 14), Qt.AspectRatioMode.IgnoreAspectRatio,
                          Qt.TransformationMode.SmoothTransformation).scaled(
            w, h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        img = soft
        q = QPainter(img)
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        q.setPen(Qt.PenStyle.NoPen)
        for fx_, fy, size, colour in ((0.22, 0.30, 0.16, "#F6EEEA"), (0.40, 0.18, 0.11, "#F4B49A"),
                                      (0.70, 0.34, 0.14, "#F6EEEA"), (0.82, 0.16, 0.09, "#F4B49A"),
                                      (0.56, 0.42, 0.08, "#F6EEEA")):
            c = QColor(colour)
            c.setAlpha(120)
            q.setBrush(c)
            q.drawEllipse(QPointF(w * fx_, h * fy), h * size, h * size)
        q.end()
    elif kind == "drop_shadow":
        # the shot at two thirds size, a soft dark shadow down and to the right of it, over the panel colour
        small = img.scaled(max(1, w * 2 // 3), max(1, h * 2 // 3), Qt.AspectRatioMode.IgnoreAspectRatio,
                           Qt.TransformationMode.SmoothTransformation)
        img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(QColor("#3A2E33"))
        q = QPainter(img)
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        x0, y0 = (w - small.width()) / 2, (h - small.height()) / 2
        q.setPen(Qt.PenStyle.NoPen)
        for k in range(6, 0, -1):                     # a soft edge: wider, fainter rectangles
            q.setBrush(QColor(0, 0, 0, 40))
            q.drawRoundedRect(QRectF(x0 + h * 0.06 - k, y0 + h * 0.06 - k, small.width() + 2 * k,
                                     small.height() + 2 * k), k, k)
        q.drawImage(QPointF(x0, y0), small)
        q.end()
    elif kind == "blanking_fill":
        # a tall shot in the middle, the bars beside it filled with its own picture blown up, blurred and dimmed
        tall = img.scaled(max(1, w * 2 // 5), h, Qt.AspectRatioMode.IgnoreAspectRatio,
                          Qt.TransformationMode.SmoothTransformation)
        soft = img.scaled(max(1, w // 12), max(1, h // 12), Qt.AspectRatioMode.IgnoreAspectRatio,
                          Qt.TransformationMode.SmoothTransformation).scaled(
            w, h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        q = QPainter(img)
        q.drawImage(0, 0, soft)
        q.fillRect(QRectF(0, 0, w, h), QColor(0, 0, 0, 90))
        q.drawImage(QPointF((w - tall.width()) / 2, 0), tall)
        q.end()
    elif kind == "kaleidoscope":
        # shot B in mirrored slices about the middle, as the effect reads it
        from . import fx as _fx
        src = img.copy()
        img = QImage(src.size(), src.format())
        for y in range(h):
            for x in range(w):
                u, v = x - w / 2, y - h / 2
                a = _fx.kaleidoscope_angle(math.atan2(v, u), 6, 0.0)
                dist = math.hypot(u, v)              # not `r`: that's the tile's rectangle, drawn below
                sx, sy = w / 2 + dist * math.cos(a), h / 2 + dist * math.sin(a)
                img.setPixel(x, y, src.pixel(min(w - 1, max(0, int(sx))), min(h - 1, max(0, int(sy)))))
    elif kind in ("waviness", "ripples", "vortex", "dent"):
        # shot B bent as the effect bends it: rows shifted in a wave, rings, a twist or a bulge in the middle
        src = img.copy()
        img = QImage(src.size(), src.format())
        for y in range(h):
            for x in range(w):
                u, v = x - w / 2, y - h / 2
                dist, big = math.hypot(u, v), h * 0.45   # not `r`: the tile's rectangle
                if kind == "waviness":
                    sx, sy = x + w * 0.06 * math.sin(2 * math.pi * y / (h * 0.3)), y
                elif kind == "vortex":
                    a = math.pi * max(0.0, 1 - dist / big) ** 2
                    sx, sy = w / 2 + u * math.cos(a) - v * math.sin(a), h / 2 + u * math.sin(a) + v * math.cos(a)
                elif kind == "dent":
                    k = (dist / big) ** 0.6 if 0 < dist < big else 1.0
                    sx, sy = w / 2 + u * k, h / 2 + v * k
                else:
                    u, v = x - w / 2, y - h / 2
                    dist = math.hypot(u, v) + 1e-6
                    d = h * 0.03 * math.sin(2 * math.pi * dist / (h * 0.14))
                    sx, sy = x + d * u / dist, y + d * v / dist
                img.setPixel(x, y, src.pixel(min(w - 1, max(0, int(sx))), min(h - 1, max(0, int(sy)))))
    elif kind == "halation":
        # a lamp with film's red-orange fringe around it (family red to orange)
        img.fill(QColor("#1A1214"))
        q = QPainter(img)
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        q.setPen(Qt.PenStyle.NoPen)
        c = QPointF(w * 0.5, h * 0.45)
        for i in range(12, 0, -1):
            q.setBrush(QColor(255, 60 + i * 4, 30, int(170 / i)))
            q.drawEllipse(c, h * 0.08 + i * h * 0.03, h * 0.08 + i * h * 0.03)
        q.setBrush(QColor("#F6EEEA"))
        q.drawEllipse(c, h * 0.08, h * 0.08)
        q.end()
    elif kind == "light_rays":
        # a lamp with peach rays fanning out from it over onyx
        img.fill(QColor("#1A1214"))
        q = QPainter(img)
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        q.setPen(Qt.PenStyle.NoPen)
        c = QPointF(w * 0.5, h * 0.4)
        for i in range(16):
            a = math.radians(i * 22.5 + 6)
            far = QPointF(c.x() + math.cos(a) * w, c.y() + math.sin(a) * w)
            side = QPointF(c.x() + math.cos(a + 0.09) * w, c.y() + math.sin(a + 0.09) * w)
            g = QLinearGradient(c, far)
            g.setColorAt(0, QColor(255, 196, 160, 170))
            g.setColorAt(0.6, QColor(255, 196, 160, 0))
            q.setBrush(g)
            q.drawPolygon(QPolygonF([c, far, side]))
        q.setBrush(QColor("#F6EEEA"))
        q.drawEllipse(c, h * 0.07, h * 0.07)
        q.end()
    elif kind == "aperture":
        # a lamp with six thin peach spikes, fading outwards, over onyx
        img.fill(QColor("#1A1214"))
        q = QPainter(img)
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QPointF(w * 0.5, h * 0.45)
        for i in range(6):
            a = math.radians(i * 60 + 15)
            far = QPointF(c.x() + math.cos(a) * h * 0.55, c.y() - math.sin(a) * h * 0.55)
            g = QLinearGradient(c, far)
            g.setColorAt(0, QColor(255, 196, 160, 220))
            g.setColorAt(1, QColor(255, 196, 160, 0))
            q.setPen(QPen(QBrush(g), max(1.5, h * 0.025)))
            q.drawLine(c, far)
        q.setPen(Qt.PenStyle.NoPen)
        q.setBrush(QColor(255, 196, 160, 90))
        q.drawEllipse(c, h * 0.1, h * 0.1)
        q.setBrush(QColor("#F6EEEA"))
        q.drawEllipse(c, h * 0.05, h * 0.05)
        q.end()
    elif kind == "lens_reflections":
        # a lamp at the top left and its ghosts mirrored through the middle, growing towards the bottom right
        img.fill(QColor("#1A1214"))
        q = QPainter(img)
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        q.setPen(Qt.PenStyle.NoPen)
        lamp = QPointF(w * 0.22, h * 0.25)
        for t, size, alpha in ((-0.35, 0.07, 120), (-0.7, 0.11, 90), (-1.25, 0.17, 70)):
            g = QPointF(w / 2 + (lamp.x() - w / 2) * t, h / 2 + (lamp.y() - h / 2) * t)
            q.setBrush(QColor(255, 196, 160, alpha))
            q.drawEllipse(g, h * size, h * size)
        q.setBrush(QColor(255, 196, 160, 90))
        q.drawEllipse(lamp, h * 0.12, h * 0.12)
        q.setBrush(QColor("#F6EEEA"))
        q.drawEllipse(lamp, h * 0.06, h * 0.06)
        q.end()
    elif kind == "glow":
        # a night shot: a lamp and its soft halo (rings of the family's peach fading into onyx)
        img.fill(QColor("#1A1214"))
        q = QPainter(img)
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        q.setPen(Qt.PenStyle.NoPen)
        c = QPointF(w * 0.5, h * 0.45)
        for i in range(12, 0, -1):
            q.setBrush(QColor(255, 196, 160, int(150 / i)))
            q.drawEllipse(c, h * 0.08 + i * h * 0.035, h * 0.08 + i * h * 0.035)
        q.setBrush(QColor("#F6EEEA"))
        q.drawEllipse(c, h * 0.08, h * 0.08)
        q.end()
    elif kind == "emboss":
        # grey relief: the shot's shapes as light and dark edges on mid grey
        img.fill(QColor(128, 128, 128))
        q = QPainter(img)
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        q.setBrush(Qt.BrushStyle.NoBrush)
        for dx, colour in ((1.5, QColor(220, 220, 220)), (-1.5, QColor(40, 40, 40))):
            q.setPen(QPen(colour, 2))
            q.drawEllipse(QPointF(w * 0.32 + dx, h * 0.32 + dx), h * 0.13, h * 0.13)
            path = QPainterPath(QPointF(0, h * 0.75 + dx))
            path.quadTo(QPointF(w / 2, h * 0.45 + dx), QPointF(w, h * 0.7 + dx))
            q.drawPath(path)
        q.end()
    elif kind == "invert":
        # a true negative of the family's red is cyan, which the family forbids: dark and light swap instead (an
        # onyx sky, a pearl hill, the sun gone dark) in the family's own colours
        img.fill(QColor("#1A1214"))
        q = QPainter(img)
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        q.setPen(Qt.PenStyle.NoPen)
        q.setBrush(QColor("#F6EEEA"))
        q.drawEllipse(QPointF(img.width() / 2, img.height() * 1.25), img.width() * 0.75, img.height() * 0.62)
        q.setBrush(QColor("#E8264A"))
        q.drawEllipse(QPointF(img.width() * 0.6, img.height() * 0.38), img.height() * 0.15, img.height() * 0.15)
        q.end()
    p.drawImage(r, img)
    if kind == "reframe_360":                          # a pearl globe's grid with the view's frame on it
        p.setPen(QPen(QColor(246, 238, 234, 150), 1.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        c, rad = r.center(), min(r.width(), r.height()) * 0.42
        p.drawEllipse(c, rad, rad)
        for k in (0.35, 0.7):
            p.drawEllipse(c, rad * k, rad)
            p.drawEllipse(c, rad, rad * k)
        p.setPen(QPen(QColor("#FF7A1A"), 2))
        p.drawRect(QRectF(c.x() - rad * 0.45, c.y() - rad * 0.3, rad * 0.9, rad * 0.6))
    elif kind == "lens_correction":                    # pearl lines bowed out by a barrel lens
        p.setPen(QPen(QColor(246, 238, 234, 170), 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        bow = r.width() * 0.07
        for i in range(1, 5):
            x = r.left() + r.width() * i / 5
            path = QPainterPath(QPointF(x, r.top()))
            path.quadTo(QPointF(x + (x - r.center().x()) / (r.width() / 2) * bow, r.center().y()),
                        QPointF(x, r.bottom()))
            p.drawPath(path)
        for i in range(1, 4):
            y = r.top() + r.height() * i / 4
            path = QPainterPath(QPointF(r.left(), y))
            path.quadTo(QPointF(r.center().x(), y + (y - r.center().y()) / (r.height() / 2) * bow),
                        QPointF(r.right(), y))
            p.drawPath(path)
    elif kind == "prism_blur":                          # pink and orange ghosts either side of a soft middle
        for dx, colour in ((-7, QColor(240, 56, 140, 90)), (7, QColor(255, 122, 26, 90))):
            p.fillRect(r.translated(dx, 0), colour)
        p.fillRect(r, QColor(246, 238, 234, 40))
    elif kind == "lens_flare":                          # the real flare, drawn by overlays.py, laid over the shot
        from . import overlays
        a = overlays.lens_flare(fx.new("lens_flare"), w, h)
        tile = QImage(a.tobytes(), a.shape[1], a.shape[0], a.shape[1] * 4, QImage.Format.Format_RGBA8888)
        p.drawImage(r, tile.copy())
    elif kind == "grid":                                # pearl lines in square cells over the shot
        p.setPen(QPen(QColor(246, 238, 234, 170), 1.5))
        cell = r.width() / 6
        x = r.left() + cell
        while x < r.right() - 1:
            p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
            x += cell
        y = r.top() + cell
        while y < r.bottom() - 1:
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            y += cell
    elif kind == "pencil":                              # dark strokes on white paper
        img.fill(QColor(246, 242, 240))
        q = QPainter(img)
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        q.setBrush(Qt.BrushStyle.NoBrush)
        q.setPen(QPen(QColor(40, 34, 36), 1.6))
        q.drawEllipse(QPointF(w * 0.32, h * 0.32), h * 0.13, h * 0.13)
        path = QPainterPath(QPointF(0, h * 0.75))
        path.quadTo(QPointF(w / 2, h * 0.45), QPointF(w, h * 0.7))
        q.drawPath(path)
        q.setPen(QPen(QColor(120, 110, 112), 0.8))
        for i in range(8):
            q.drawLine(QPointF(w * (0.1 + i * 0.05), h * 0.95), QPointF(w * (0.18 + i * 0.05), h * 0.8))
        q.end()
        p.drawImage(r, img)
    elif kind == "abstraction":                         # the shot in a few flat colours: each light band's mean
        import numpy as np
        flat = QImage(w, h, QImage.Format.Format_RGB32)
        fq = QPainter(flat)
        shot(fq, QRectF(0, 0, w, h), 1)
        fq.end()
        a = np.frombuffer(flat.constBits(), np.uint8).reshape(h, flat.bytesPerLine() // 4, 4)[:, :w, :3].copy()
        band = (a.astype(int) @ [0.0722, 0.7152, 0.2126] // 52).astype(int)          # BGRA: 5 light bands
        out = a.copy()
        for b in np.unique(band):
            out[band == b] = a[band == b].mean(axis=0)
        bgra = np.dstack([out, np.full((h, w), 255, np.uint8)]).astype(np.uint8)
        tile = QImage(bgra.tobytes(), w, h, w * 4, QImage.Format.Format_ARGB32)
        p.drawImage(r, tile.copy())
    elif kind == "chromatic":                         # a warm tungsten cast on the left, neutral pearl on the right
        p.fillRect(QRectF(r.left(), r.top(), r.width() / 2, r.height()), QColor(255, 140, 40, 120))
        p.fillRect(QRectF(r.center().x(), r.top(), r.width() / 2, r.height()), QColor(246, 238, 234, 70))
        p.setPen(QPen(QColor(255, 255, 255, 160), 2, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(r.center().x(), r.top()), QPointF(r.center().x(), r.bottom()))
    elif kind == "gamut_map":                          # loud colours on the left, the same tamed on the right
        for i, c in enumerate(("#FF0030", "#FF6A00")):
            y = r.top() + r.height() * (0.15 + 0.4 * i)
            p.fillRect(QRectF(r.left() + r.width() * 0.08, y, r.width() * 0.38, r.height() * 0.3), QColor(c))
        for i, c in enumerate(("#D84A5E", "#D88A50")):
            y = r.top() + r.height() * (0.15 + 0.4 * i)
            p.fillRect(QRectF(r.left() + r.width() * 0.54, y, r.width() * 0.38, r.height() * 0.3), QColor(c))
    elif kind == "color_compressor":                    # scattered pinks, reds and oranges drawn into one band
        for i, (c, x) in enumerate((("#E8264A", 0.12), ("#F04A5A", 0.3), ("#FF7A1A", 0.5), ("#F5A07A", 0.7))):
            p.fillRect(QRectF(r.left() + r.width() * x, r.top() + r.height() * 0.2, r.width() * 0.14, r.height() * 0.25),
                       QColor(c))
            p.fillRect(QRectF(r.left() + r.width() * x, r.top() + r.height() * 0.55, r.width() * 0.14, r.height() * 0.25),
                       QColor("#F04A3A"))
    elif kind == "sharpen_edges":                     # soft speckles left alone, one ridge drawn crisp and haloed
        rnd = random.Random(11)
        for _ in range(int(r.width() * r.height() / 40)):
            c = rnd.randint(90, 170)
            p.fillRect(QRectF(r.left() + rnd.random() * r.width(), r.top() + rnd.random() * r.height(), 2, 2),
                       QColor(c, c, c, 45))
        ridge = QPainterPath(QPointF(r.left(), r.top() + r.height() * 0.70))
        for fx_, fy in ((0.22, 0.42), (0.40, 0.58), (0.62, 0.30), (0.80, 0.50), (1.0, 0.38)):
            ridge.lineTo(QPointF(r.left() + r.width() * fx_, r.top() + r.height() * fy))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(0, 0, 0, 150), 6))
        p.drawPath(ridge.translated(0, 3))
        p.setPen(QPen(QColor("#FFFFFF"), 2.5))
        p.drawPath(ridge)
    elif kind == "beauty":                            # speckled texture on the left, smoothed on the right
        rnd = random.Random(4)
        for _ in range(int(r.width() * r.height() / 30)):
            x = r.left() + rnd.random() * r.width() / 2
            c = rnd.randint(90, 200)
            p.fillRect(QRectF(x, r.top() + rnd.random() * r.height(), 2, 2), QColor(c, c, c, 70))
        p.fillRect(QRectF(r.center().x(), r.top(), r.width() / 2, r.height()), QColor(246, 238, 234, 50))
        p.setPen(QPen(QColor(255, 255, 255, 160), 2, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(r.center().x(), r.top()), QPointF(r.center().x(), r.bottom()))
    elif kind == "motion_blur":                       # a bright disc smeared evenly along its path
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(9):
            col = QColor("#F6EEEA")
            col.setAlpha(60)
            p.setBrush(col)
            p.drawEllipse(QPointF(r.left() + r.width() * (0.32 + 0.045 * i), r.center().y()), r.height() * 0.18,
                          r.height() * 0.18)
    elif kind == "motion_trails":                     # a bright disc with fading copies behind it
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(6):
            col = QColor("#F6EEEA")
            col.setAlpha(40 + 30 * i if i < 5 else 255)
            p.setBrush(col)
            p.drawEllipse(QPointF(r.left() + r.width() * (0.18 + 0.12 * i), r.center().y()), r.height() * 0.16,
                          r.height() * 0.16)
    elif kind == "transform_fx":                      # a card turned and shrunk inside the frame
        p.setPen(Qt.PenStyle.NoPen)
        p.save()
        p.translate(r.center())
        p.rotate(-20)
        p.setBrush(QColor("#E86A1E"))
        p.drawRect(QRectF(-r.width() * 0.22, -r.height() * 0.22, r.width() * 0.44, r.height() * 0.44))
        p.restore()
        p.setPen(QPen(QColor("#F6EEEA"), 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(r.adjusted(r.width() * 0.12, r.height() * 0.15, -r.width() * 0.12, -r.height() * 0.15))
    elif kind == "warper":                            # a grid pulled out of shape round one pin
        p.setPen(QPen(QColor("#C9A89A"), 1.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        mid = r.center()

        def pulled(x, y):
            k = math.exp(-((x - mid.x()) ** 2 + (y - mid.y()) ** 2) / (r.height() * 0.3) ** 2)
            return QPointF(x + k * r.width() * 0.12, y - k * r.height() * 0.12)
        for j in range(5):
            y = r.top() + r.height() * (j + 0.5) / 5
            p.drawPolyline([pulled(r.left() + r.width() * t / 16, y) for t in range(17)])
        for i in range(9):
            x = r.left() + r.width() * (i + 0.5) / 9
            p.drawPolyline([pulled(x, r.top() + r.height() * t / 10) for t in range(11)])
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#E86A1E"))
        p.drawEllipse(pulled(mid.x(), mid.y()), 3, 3)
    elif kind == "despill":                           # a pearl figure whose fringe fades out
        p.setPen(Qt.PenStyle.NoPen)
        c = r.center()
        for k, colour in ((0.34, "#8A6A5E"), (0.28, "#C9A89A"), (0.22, "#F6EEEA")):
            p.setBrush(QColor(colour))
            p.drawEllipse(QPointF(c.x(), c.y()), r.height() * k, r.height() * k)
    elif kind == "halftone":                          # dots growing from light to dark on a turned grid
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#1A1214"))
        cols, rows = 9, 5
        for i in range(cols):
            for j in range(rows):
                x = r.left() + r.width() * (i + 0.5) / cols
                y = r.top() + r.height() * (j + 0.5) / rows
                rad = r.width() / cols * 0.5 * (0.15 + 0.85 * i / (cols - 1))
                p.drawEllipse(QPointF(x, y), rad, rad)
    elif kind == "mirrors":                           # a disc reflected across a slanted line
        p.setPen(Qt.PenStyle.NoPen)
        rad = r.height() * 0.16
        c = r.center()
        p.setBrush(QColor("#F6EEEA"))
        p.drawEllipse(QPointF(c.x() + r.width() * 0.18, c.y() - rad * 0.4), rad, rad)
        p.drawEllipse(QPointF(c.x() - r.width() * 0.18, c.y() - rad * 0.4), rad, rad)
        p.setPen(QPen(QColor("#1A1214"), 3))
        p.drawLine(QPointF(c.x(), r.top() + 4), QPointF(c.x(), r.bottom() - 4))
    elif kind == "cst":                               # a flat log grey on the left, the same with contrast on the right
        p.setPen(Qt.PenStyle.NoPen)
        for i, c in enumerate(("#6E6466", "#8A8082", "#A69C9E")):
            p.fillRect(QRectF(r.left() + r.width() * 0.08, r.top() + r.height() * (0.15 + 0.24 * i),
                              r.width() * 0.38, r.height() * 0.22), QColor(c))
        for i, c in enumerate(("#1A1214", "#8A8082", "#F6EEEA")):
            p.fillRect(QRectF(r.left() + r.width() * 0.54, r.top() + r.height() * (0.15 + 0.24 * i),
                              r.width() * 0.38, r.height() * 0.22), QColor(c))
    elif kind == "aces":                              # a dark-to-light curve bending over at the top
        pen = QPen(QColor("#CD6619"), max(1.0, r.height() * 0.06))
        p.setPen(pen)
        path = QPainterPath()
        for i in range(21):
            x = i / 20
            y = (x * (x + 0.0246) - 0.00009) / (x * (0.98 * x + 0.43) + 0.24) / 0.8
            pt = QPointF(r.left() + r.width() * (0.12 + 0.76 * x), r.bottom() - r.height() * (0.15 + 0.7 * min(1, y)))
            path.moveTo(pt) if i == 0 else path.lineTo(pt)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
    elif kind == "delta_key":                         # a figure in front of a screen, the screen gone
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#CD6619"))
        p.drawRect(QRectF(r.left() + r.width() * 0.12, r.top() + r.height() * 0.15, r.width() * 0.38, r.height() * 0.7))
        p.setBrush(QColor("#F6EEEA"))
        d = r.height() * 0.22
        p.drawEllipse(QRectF(r.center().x() - d / 2, r.top() + r.height() * 0.22, d, d))
        p.drawRoundedRect(QRectF(r.center().x() - d * 0.8, r.top() + r.height() * 0.46, d * 1.6, r.height() * 0.39),
                          d * 0.3, d * 0.3)
    elif kind == "keyer_3d":                          # a sphere cut out of a red card
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#DE0639"))
        p.drawRect(QRectF(r.left() + r.width() * 0.15, r.top() + r.height() * 0.2, r.width() * 0.7, r.height() * 0.6))
        p.setBrush(QColor("#1A1214"))
        d = r.height() * 0.42
        p.drawEllipse(QRectF(r.center().x() - d / 2, r.center().y() - d / 2, d, d))
        p.setBrush(QColor("#F6EEEA"))
        p.drawEllipse(QRectF(r.center().x() - d / 4, r.center().y() - d / 3, d / 5, d / 5))
    elif kind == "hsl_key":                           # a hue wheel's slice cut out of a pearl card
        p.setPen(Qt.PenStyle.NoPen)
        box = QRectF(r.center().x() - r.height() * 0.32, r.center().y() - r.height() * 0.32, r.height() * 0.64,
                     r.height() * 0.64)
        p.setBrush(QColor("#F6EEEA"))
        p.drawEllipse(box)
        p.setBrush(QColor("#1A1214"))
        p.drawPie(box, 60 * 16, 60 * 16)
    elif kind == "color_stab":                        # swatches drifting above, steady below
        p.setPen(Qt.PenStyle.NoPen)
        sw, sh = r.width() * 0.14, r.height() * 0.22
        x0 = r.left() + r.width() * 0.12
        drift = ("#DE0639", "#F6EEEA", "#E86A1E", "#8C7F84", "#F4B49A")
        p.setBrush(QColor("#1A1214"))
        p.drawRoundedRect(QRectF(x0 - 8, r.top() + r.height() * 0.12, sw * 5.4 + 16, r.height() * 0.73), 6, 6)
        for i, c in enumerate(drift):
            p.setBrush(QColor(c))
            p.drawRect(QRectF(x0 + i * sw * 1.1, r.top() + r.height() * 0.2, sw, sh))
            p.setBrush(QColor("#E86A1E"))
            p.drawRect(QRectF(x0 + i * sw * 1.1, r.top() + r.height() * 0.55, sw, sh))
    elif kind == "collage":                           # a 3 x 2 grid, every other cell filled
        p.setPen(Qt.PenStyle.NoPen)
        cw, ch, g = r.width() * 0.26, r.height() * 0.36, r.width() * 0.04
        x0 = r.center().x() - (3 * cw + 2 * g) / 2
        y0 = r.center().y() - (2 * ch + g) / 2
        for i in range(6):
            col, row = i % 3, i // 3
            p.setBrush(QColor("#F6EEEA" if (col + row) % 2 == 0 else "#1A1214"))
            p.drawRect(QRectF(x0 + col * (cw + g), y0 + row * (ch + g), cw, ch))
    elif kind == "glitch":                            # torn bands, colours split
        p.setPen(Qt.PenStyle.NoPen)
        bands = 7
        h = r.height() / bands
        for i in range(bands):
            dx = (0, 10, -6, 0, 14, -10, 0)[i] * r.width() / 120
            y = r.top() + i * h
            for colour, off in (("#E02848", -3), ("#FF7A1A", 3), ("#F4ECE6", 0)):
                p.setBrush(QColor(colour))
                p.setOpacity(0.55 if off else 1.0)
                p.drawRect(QRectF(r.left() + r.width() * 0.2 + dx + (off if dx else 0), y, r.width() * 0.6, h))
        p.setOpacity(1.0)
    elif kind == "ca_removal":                        # a white bar: fringed above, clean below
        p.setPen(Qt.PenStyle.NoPen)
        top, low = r.top() + r.height() * 0.2, r.top() + r.height() * 0.58
        bh, bw = r.height() * 0.2, r.width() * 0.6
        x0 = r.left() + r.width() * 0.2
        p.setBrush(QColor("#1A1214"))
        p.drawRoundedRect(QRectF(x0 - 14, top - 10, bw + 28, low + bh + 10 - top + 10), 6, 6)
        p.setBrush(QColor("#DE0639"))
        p.drawRect(QRectF(x0 - 4, top, bw, bh))
        p.setBrush(QColor("#F4B49A"))
        p.drawRect(QRectF(x0 + 4, top, bw, bh))
        p.setBrush(QColor("#F6EEEA"))
        p.drawRect(QRectF(x0, top, bw, bh))
        p.drawRect(QRectF(x0, low, bw, bh))
    elif kind == "false_color":                       # the false-colour bands, dark to bright
        from . import falsecolor
        bands = [c for _lo, _hi, _n, c in falsecolor.BANDS if c is not None]
        w = r.width() / len(bands)
        for i, c in enumerate(bands):
            p.fillRect(QRectF(r.left() + i * w, r.top(), w + 1, r.height()), QColor(*c))
    elif kind == "color_palette":                     # a dusk picture with its swatches along the foot
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        g.setColorAt(0, QColor("#3A0F24"))
        g.setColorAt(1, QColor("#F09A4A"))
        p.fillRect(r, g)
        sw = ("#1E1418", "#6B1430", "#DE0639", "#F09A4A", "#F6EEEA")
        w = r.width() / len(sw)
        for i, c in enumerate(sw):
            p.fillRect(QRectF(r.left() + i * w + 2, r.bottom() - r.height() * 0.24, w - 4, r.height() * 0.2),
                       QColor(c))
    elif kind == "magic_mask":                        # a figure kept in colour, the rest chequered (see-through)
        for i in range(8):
            for j in range(5):
                p.fillRect(QRectF(r.left() + i * r.width() / 8, r.top() + j * r.height() / 5, r.width() / 8 + 1,
                                  r.height() / 5 + 1), QColor(70, 60, 64) if (i + j) % 2 else QColor(46, 38, 42))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(222, 6, 57))
        p.drawEllipse(QPointF(r.center().x(), r.top() + r.height() * 0.32), r.height() * 0.13, r.height() * 0.13)
        p.drawRoundedRect(QRectF(r.center().x() - r.height() * 0.2, r.top() + r.height() * 0.5, r.height() * 0.4,
                                 r.height() * 0.5), 6, 6)
    elif kind == "relight":                           # a warm light glowing on a dark ground, up and to the left
        p.fillRect(r, QColor(46, 34, 38))
        g = QRadialGradient(QPointF(r.left() + r.width() * 0.32, r.top() + r.height() * 0.32), r.width() * 0.55)
        g.setColorAt(0, QColor(255, 228, 204, 235))
        g.setColorAt(1, QColor(255, 228, 204, 0))
        p.fillRect(r, g)
    elif kind == "sky_replace":                       # a sunset gradient over the top, dark ground below
        g = QLinearGradient(r.topLeft(), QPointF(r.left(), r.top() + r.height() * 0.6))
        g.setColorAt(0, QColor("#3A0F24"))
        g.setColorAt(1, QColor("#F09A4A"))
        p.fillRect(QRectF(r.left(), r.top(), r.width(), r.height() * 0.6), g)
        p.fillRect(QRectF(r.left(), r.top() + r.height() * 0.6, r.width(), r.height() * 0.4), QColor(40, 30, 35))
    elif kind == "dehaze":                            # a pale haze over the left half, clear on the right
        p.fillRect(QRectF(r.left(), r.top(), r.width() / 2, r.height()), QColor(246, 238, 234, 150))
        p.setPen(QPen(QColor(255, 255, 255, 160), 2, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(r.center().x(), r.top()), QPointF(r.center().x(), r.bottom()))
    elif kind == "stylize":                           # flat colour bands with dark outlines
        for i, c in enumerate(("#DE0639", "#E5532A", "#F09A4A")):
            p.fillRect(QRectF(r.left() + r.width() * i / 3, r.top(), r.width() / 3 + 1, r.height()), QColor(c))
        p.setPen(QPen(QColor("#0B0809"), 2.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(r.center().x(), r.center().y()), r.height() * 0.28, r.height() * 0.28)
        for i in (1, 2):
            x = r.left() + r.width() * i / 3
            p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
    elif kind == "edge_detect":                       # the stand-in shots' outlines, light on black
        p.fillRect(r, QColor("#0B0809"))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor("#F6EEEA"), 1.6))
        p.drawEllipse(QPointF(r.left() + r.width() * 0.3, r.top() + r.height() * 0.42), r.height() * 0.18,
                      r.height() * 0.18)
        hill = QPainterPath(QPointF(r.left(), r.bottom() - r.height() * 0.2))
        hill.quadTo(QPointF(r.center().x(), r.top() + r.height() * 0.35), QPointF(r.right(), r.bottom() - r.height() * 0.15))
        p.drawPath(hill)
    elif kind == "jpeg_damage":                       # a smooth shot on the right, blocky and banded on the left
        n = max(4.0, r.height() / 8)
        y = r.top()
        while y < r.bottom():
            x = r.left()
            while x < r.center().x():
                t = (x - r.left()) / r.width() * 0.6 + (y - r.top()) / r.height() * 0.4
                p.fillRect(QRectF(x, y, n, n), QColor(int(40 + 180 * t) // 24 * 24, int(20 + 90 * t) // 24 * 24,
                                                      int(30 + 30 * t) // 24 * 24, 200))
                x += n
            y += n
        p.setPen(QPen(QColor(255, 255, 255, 160), 2, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(r.center().x(), r.top()), QPointF(r.center().x(), r.bottom()))
    elif kind == "watercolor":                        # soft washes running into each other on grained paper
        p.fillRect(r, QColor("#F6EEEA"))
        p.setPen(Qt.PenStyle.NoPen)
        for cx, cy, rad, c in ((0.30, 0.45, 0.32, "#DE0639"), (0.58, 0.55, 0.30, "#CD6619"),
                               (0.75, 0.35, 0.22, "#F4B49A")):
            g = QRadialGradient(QPointF(r.left() + r.width() * cx, r.top() + r.height() * cy), r.height() * rad * 1.3)
            col = QColor(c)
            col.setAlpha(150)
            g.setColorAt(0.0, col)
            col.setAlpha(0)
            g.setColorAt(1.0, col)
            p.setBrush(g)
            p.drawEllipse(QPointF(r.left() + r.width() * cx, r.top() + r.height() * cy), r.height() * rad * 1.3,
                          r.height() * rad * 1.3)
        rnd = random.Random(5)
        for _ in range(int(r.width() * r.height() / 25)):
            p.fillRect(QRectF(r.left() + rnd.random() * r.width(), r.top() + rnd.random() * r.height(), 1.5, 1.5),
                       QColor(26, 18, 20, 18))
    elif kind == "dead_pixel":                        # stuck white and dead black pixels on the left, clean right
        rnd = random.Random(7)
        dot = max(2.0, r.height() / 40)
        for i in range(14):
            x = r.left() + rnd.random() * (r.width() / 2 - dot)
            y = r.top() + rnd.random() * (r.height() - dot)
            p.fillRect(QRectF(x, y, dot, dot), QColor("#FFFFFF") if i % 3 else QColor("#0B0809"))
        p.setPen(QPen(QColor(255, 255, 255, 160), 2, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(r.center().x(), r.top()), QPointF(r.center().x(), r.bottom()))
    elif kind == "soften_sharpen":                    # soft on the left, crisp ridges on the right
        p.fillRect(QRectF(r.left(), r.top(), r.width() / 2, r.height()), QColor(128, 128, 128, 90))
        p.setPen(QPen(QColor("#FFFFFF"), 1.6))
        for i in range(5):
            x = r.left() + r.width() * (0.58 + 0.08 * i)
            p.drawLine(QPointF(x, r.top() + r.height() * 0.2), QPointF(x - r.width() * 0.04, r.bottom() - r.height() * 0.2))
        p.setPen(QPen(QColor(255, 255, 255, 160), 2, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(r.center().x(), r.top()), QPointF(r.center().x(), r.bottom()))
    elif kind == "texture_pop":                         # a faint weave on the left, the same weave crisp on the right
        for i, x in enumerate(range(int(r.left()), int(r.right()), 4)):
            a = 40 if x < r.center().x() else 150
            p.fillRect(QRectF(x, r.top(), 2, r.height()), QColor(255, 255, 255, a))
    elif kind == "contrast_pop":                        # flat and grey on the left, crisp on the right
        p.fillRect(QRectF(r.left(), r.top(), r.width() / 2, r.height()), QColor(128, 128, 128, 110))
        p.setPen(QPen(QColor(255, 255, 255, 160), 2, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(r.center().x(), r.top()), QPointF(r.center().x(), r.bottom()))
    elif kind == "vignette":
        g = QRadialGradient(r.center(), max(r.width(), r.height()) * 0.62)
        g.setColorAt(0.45, QColor(0, 0, 0, 0))
        g.setColorAt(1.0, QColor(0, 0, 0, 235))
        p.fillRect(r, g)
    elif kind == "object_removal":                    # a dashed box with the figure inside it fading out
        box = QRectF(r.left() + r.width() * 0.3, r.top() + r.height() * 0.22, r.width() * 0.4, r.height() * 0.56)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 60))
        p.drawEllipse(QRectF(box.center().x() - box.width() * 0.12, box.top() + box.height() * 0.1,
                             box.width() * 0.24, box.width() * 0.24))
        p.drawRoundedRect(QRectF(box.center().x() - box.width() * 0.2, box.top() + box.height() * 0.45,
                                 box.width() * 0.4, box.height() * 0.5), 4, 4)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 200), 2, Qt.PenStyle.DashLine))
        p.drawRect(box)
    elif kind == "deflicker":                         # wavering bands on the left, evened out on the right
        for i, a in enumerate((70, 0, 150, 30, 110)):
            band = QRectF(r.left() + r.width() * i / 10, r.top(), r.width() / 10 + 1, r.height())
            p.fillRect(band, QColor(0, 0, 0, a) if i % 2 == 0 else QColor(255, 255, 255, 40 + a))
        p.fillRect(QRectF(r.center().x(), r.top(), r.width() / 2, r.height()), QColor(0, 0, 0, 60))
        p.setPen(QPen(QColor(255, 255, 255, 160), 2, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(r.center().x(), r.top()), QPointF(r.center().x(), r.bottom()))
    elif kind == "flicker":                           # bands of the picture brighter and darker, like flicker frames
        for i, a in enumerate((70, 0, 150, 30, 110)):
            band = QRectF(r.left() + r.width() * i / 5, r.top(), r.width() / 5 + 1, r.height())
            p.fillRect(band, QColor(0, 0, 0, a) if i % 2 == 0 else QColor(255, 255, 255, 40 + a))
    elif kind == "patch":                             # a dashed source circle, an arrow, the covered target
        rad = r.height() * 0.16
        src = QPointF(r.left() + r.width() * 0.30, r.top() + r.height() * 0.55)
        dst = QPointF(r.left() + r.width() * 0.70, r.top() + r.height() * 0.45)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 90))
        p.drawEllipse(dst, rad * 1.05, rad * 1.05)
        p.setBrush(QColor(255, 255, 255, 70))
        p.drawEllipse(dst, rad, rad)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 200), 1.6, Qt.PenStyle.DashLine))
        p.drawEllipse(src, rad, rad)
        p.setPen(QPen(QColor("#FFFFFF"), 1.8))
        p.drawEllipse(dst, rad, rad)
        a = QPointF(src.x() + rad * 1.1, src.y() - rad * 0.25)
        b = QPointF(dst.x() - rad * 1.1, dst.y() + rad * 0.25)
        p.drawLine(a, b)
        p.drawLine(b, QPointF(b.x() - 6, b.y() - 1))
        p.drawLine(b, QPointF(b.x() - 3, b.y() + 5))
    elif kind == "film_damage":                       # a warm faded print with scratches and dust
        p.fillRect(r, QColor(140, 90, 50, 90))
        rnd = random.Random(5)
        for fx_ in (0.18, 0.57, 0.83):
            x = r.left() + r.width() * fx_
            p.setPen(QPen(QColor(255, 255, 255, 190), 1.5))
            p.drawLine(QPointF(x, r.top()), QPointF(x + rnd.uniform(-3, 3), r.bottom()))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 200))
        for _ in range(26):
            d = rnd.uniform(1.5, 3.5)
            p.drawEllipse(QPointF(r.left() + rnd.random() * r.width(), r.top() + rnd.random() * r.height()), d, d)
    elif kind == "film_look":                         # a warm print: milky blacks, grain, darker corners
        p.fillRect(r, QColor(120, 70, 40, 70))
        rnd = random.Random(11)
        for _ in range(int(r.width() * r.height() / 30)):
            c = rnd.randint(0, 255)
            p.fillRect(QRectF(r.left() + rnd.random() * r.width(), r.top() + rnd.random() * r.height(), 1.5, 1.5),
                       QColor(c, c, c, 70))
        g = QRadialGradient(r.center(), max(r.width(), r.height()) * 0.7)
        g.setColorAt(0.55, QColor(0, 0, 0, 0))
        g.setColorAt(1.0, QColor(0, 0, 0, 170))
        p.fillRect(r, QBrush(g))
    elif kind == "grain":
        rnd = random.Random(7)
        for _ in range(int(r.width() * r.height() / 18)):
            c = rnd.randint(0, 255)
            p.fillRect(QRectF(r.left() + rnd.random() * r.width(), r.top() + rnd.random() * r.height(), 2, 2),
                       QColor(c, c, c, 90))
    elif kind == "denoise":                           # speckles on the left, smooth on the right
        rnd = random.Random(3)
        for _ in range(int(r.width() * r.height() / 36)):
            x = rnd.random() * r.width() / 2
            c = rnd.randint(0, 255)
            p.fillRect(QRectF(r.left() + x, r.top() + rnd.random() * r.height(), 2, 2), QColor(c, c, c, 110))
        p.setPen(QPen(QColor(255, 255, 255, 160), 2, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(r.center().x(), r.top()), QPointF(r.center().x(), r.bottom()))
    elif kind == "lens":                              # a grid bowed like a wide lens
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 170), 2))
        for i in range(1, 4):
            y = r.top() + r.height() * i / 4
            bow = (i - 2) * r.height() * 0.06
            path = QPainterPath(QPointF(r.left(), y))
            path.quadTo(QPointF(r.center().x(), y + bow), QPointF(r.right(), y))
            p.drawPath(path)
            x = r.left() + r.width() * i / 4
            bow = (i - 2) * r.width() * 0.04
            path = QPainterPath(QPointF(x, r.top()))
            path.quadTo(QPointF(x + bow, r.center().y()), QPointF(x, r.bottom()))
            p.drawPath(path)
    elif kind == "analog":                            # an orange shape with a pink ghost to its right and dark lines
        p.fillRect(r, QColor(42, 36, 40))
        box = QRectF(r.left() + r.width() * 0.25, r.top() + r.height() * 0.25, r.width() * 0.4, r.height() * 0.5)
        p.fillRect(box.translated(r.width() * 0.06, 0), QColor(240, 56, 140, 150))
        p.fillRect(box, QColor(255, 122, 26, 220))
        p.setPen(QPen(QColor(0, 0, 0, 110), 1))
        y = r.top()
        while y < r.bottom():
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            y += 3
    elif kind == "gamut_limit":                       # a bright sweep with its top held flat under a dashed limit
        g = QLinearGradient(r.left(), 0, r.right(), 0)
        g.setColorAt(0, QColor(42, 36, 40))
        g.setColorAt(1, QColor(255, 122, 26))
        top = r.top() + r.height() * 0.3
        p.fillRect(QRectF(r.left(), top, r.width(), r.bottom() - top), g)
        p.setPen(QPen(QColor("#F6EEEA"), 1.5, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(r.left(), top), QPointF(r.right(), top))
    elif kind == "deband":                            # steps above, a smooth sweep below
        steps = 6
        for i in range(steps):
            shade = QColor(232, 100 - i * 10, 30 + i * 4, 200)
            p.fillRect(QRectF(r.left() + r.width() * i / steps, r.top(), r.width() / steps + 1, r.height() / 2), shade)
        g = QLinearGradient(r.left(), 0, r.right(), 0)
        g.setColorAt(0, QColor(232, 100, 30, 200))
        g.setColorAt(1, QColor(232, 50, 50, 200))
        p.fillRect(QRectF(r.left(), r.center().y(), r.width(), r.height() / 2), g)
    elif kind == "sharpen":
        p.setPen(QPen(QColor("#FFFFFF"), 3))
        p.drawLine(QPointF(r.left(), r.bottom() - r.height() * 0.08), QPointF(r.right(), r.bottom() - r.height() * 0.08))
    elif kind == "stabilize":                         # a shaky frame settling into place
        p.setBrush(Qt.BrushStyle.NoBrush)
        for i, (dx, dy) in enumerate(((-10, 6), (8, -5), (0, 0))):
            p.setPen(QPen(QColor(255, 255, 255, 90 + 80 * i), 3))
            p.drawRect(r.adjusted(18 + dx, 14 + dy, -18 + dx, -14 + dy))


def preview(kind: str, size=TILE) -> QImage:
    """The tile's picture: the title over the family's dim gradient, or the transition partway through."""
    w, h = size
    img = QImage(w * 2, h * 2, QImage.Format.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    try:
        _draw_preview(p, kind, w, h)
    except Exception:                                # a tile's drawing went wrong: a plain tile, never a crash (an
        import traceback                             # open painter on a dying image segfaulted PR7-VE before 0.210.0)
        traceback.print_exc()
        p.end()
        img.fill(QColor(theme.PANEL))
        return img
    p.end()
    return img


def _draw_preview(p: QPainter, kind: str, w: int, h: int):
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r = QRectF(0, 0, w * 2, h * 2)
    p.fillRect(r, theme.family_gradient(0, 0, r.right(), r.bottom(), brightness=theme.DIM))
    if kind in TRANSITION_KINDS:
        transition_picture(p, r, kind, 0.3 if kind == "dip" else 0.45)
    elif kind in FX_KINDS and fx.is_audio(kind[3:]):
        audio_picture(p, r, kind[3:])
    elif kind in FX_KINDS:
        fx_picture(p, r, kind[3:])
    elif kind == "adjustment":                       # a see-through frame over the picture it changes
        shot(p, r, 1)
        box = r.adjusted(r.width() * 0.12, r.height() * 0.16, -r.width() * 0.12, -r.height() * 0.16)
        p.fillRect(box, QColor(246, 238, 234, 70))
        p.setPen(QPen(QColor("#F6EEEA"), 3, Qt.PenStyle.DashLine))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(box)
    else:
        v = preset_values(kind)
        if kind == "scroll":
            v = dict(v, scroll=False)                # a still of the credits, centred
        p.drawImage(r, titles.render(v, w * 2, h * 2, 1920, 1080))


class EffectsModel(QAbstractListModel):
    def __init__(self):
        super().__init__()
        self.kinds: list[str] = []
        self.pictures: dict[str, QImage] = {}
        self.standard = {"dissolve", transitions.AUDIO_DEFAULT}    # ★: what Ctrl+T puts on
        self.favorites = set(favorites())                         # a dot in the tile's corner

    def set_kinds(self, kinds):
        self.beginResetModel()
        self.kinds = list(kinds)
        self.endResetModel()

    def picture(self, kind: str) -> QImage:
        if kind not in self.pictures:
            self.pictures[kind] = preview(kind)
        return self.pictures[kind]

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.kinds)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        kind = self.kinds[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return NAMES[kind]
        if role == Qt.ItemDataRole.UserRole:
            return kind
        return None

    def flags(self, index):
        f = super().flags(index)
        if index.isValid():
            f |= Qt.ItemFlag.ItemIsDragEnabled
        return f

    def mimeTypes(self):
        return [TITLE_MIME, TRANSITION_MIME, FX_MIME]

    def mimeData(self, indexes):
        md = QMimeData()
        if indexes:
            kind = self.kinds[indexes[0].row()]
            if kind in FX_KINDS:
                md.setData(FX_MIME, kind[3:].encode())
            else:
                md.setData(TRANSITION_MIME if kind in TRANSITION_KINDS else TITLE_MIME, kind.encode())
        return md

    def supportedDragActions(self):
        return Qt.DropAction.CopyAction


class TileDelegate(QStyledItemDelegate):
    def __init__(self, model: EffectsModel):
        super().__init__()
        self.model = model

    def sizeHint(self, option, index):
        return QSize(TILE[0] + 10, TILE[1] + 28)

    def paint(self, p, option, index):
        kind = index.data(Qt.ItemDataRole.UserRole)
        o = option.rect
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(o.left() + 4, o.top() + 4, TILE[0], TILE[1])
        path = QPainterPath()
        path.addRoundedRect(r, 5, 5)
        p.setClipPath(path)
        p.drawImage(r, self.model.picture(kind))
        p.setClipping(False)
        if kind in self.model.favorites:
            p.setPen(QPen(QColor(theme.ON_DARK), 1.2))
            p.setBrush(QColor("#FF7A1A"))
            p.drawEllipse(QPointF(r.right() - 9, r.top() + 9), 4.5, 4.5)
        if option.state & QStyle.StateFlag.State_Selected:
            p.setPen(QPen(theme.family_gradient(r.left(), 0, r.right(), 0), 2.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r, 5, 5)
        p.setPen(QColor(theme.TEXT))
        p.setFont(font(10, True))
        star = kind in self.model.standard and kind in TRANSITION_KINDS
        room = int(r.width()) - (14 if star else 0)
        name = p.fontMetrics().elidedText(NAMES[kind].upper(), Qt.TextElideMode.ElideRight, room)
        p.drawText(QRectF(r.left(), r.bottom() + 4, r.width(), 18),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name)
        if star:                                     # the standard transition (Ctrl+T)
            p.setPen(QColor("#FF7A1A"))
            p.drawText(QRectF(r.left(), r.bottom() + 4, r.width(), 18),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, "★")
        p.restore()


class EffectsLibrary(QWidget):
    place = Signal(str)            # double-clicked title / generator: at the playhead
    transition = Signal(str)       # double-clicked transition: on the selected cut
    effect = Signal(str)           # double-clicked effect: on the chosen video clips (fx kind)

    def __init__(self):
        super().__init__()
        self.tab = "TITLES"
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search effects")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _t: self.refresh())
        v.addWidget(self.search)
        row = QGridLayout()                   # two rows of two: four names don't fit across the panel
        row.setSpacing(6)
        self.tab_keys = {}
        names = list(TABS) + [FAVORITES]
        for n, name in enumerate(names):
            k = QPushButton(name)
            k.setObjectName("bin")
            k.setCheckable(True)
            k.setCursor(Qt.CursorShape.PointingHandCursor)
            k.clicked.connect(lambda _=False, n=name: self.show_tab(n))
            last_alone = n == len(names) - 1 and n % 2 == 0
            row.addWidget(k, n // 2, n % 2, 1, 2 if last_alone else 1)
            self.tab_keys[name] = k
        v.addLayout(row)
        self.model = EffectsModel()
        self.view = QListView()
        self.view.setViewMode(QListView.ViewMode.IconMode)
        self.view.setResizeMode(QListView.ResizeMode.Adjust)
        self.view.setMovement(QListView.Movement.Static)
        self.view.setUniformItemSizes(True)
        self.view.setDragEnabled(True)
        self.view.setDragDropMode(QListView.DragDropMode.DragOnly)
        self.view.setModel(self.model)
        self.view.setItemDelegate(TileDelegate(self.model))
        self.view.doubleClicked.connect(lambda i: self.activate(i.data(Qt.ItemDataRole.UserRole)))
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self._tile_menu)
        v.addWidget(self.view, 1)
        self.hint = QLabel("")
        self.hint.setProperty("role", "dim")
        self.hint.setWordWrap(True)
        v.addWidget(self.hint)
        self.show_tab("TITLES")

    def show_tab(self, name: str):
        self.tab = name
        for n, k in self.tab_keys.items():
            k.setChecked(n == name)
        self.refresh()

    def refresh(self):
        words = self.search.text().casefold().split()
        if words:        # a search looks through every tab (Resolve's)
            kinds = [k for ks in TABS.values() for k in ks if all(w in NAMES[k].casefold() for w in words)]
        else:
            kinds = favorites() if self.tab == FAVORITES else TABS[self.tab]
        self.model.set_kinds(kinds)
        self.hint.setText(HINTS[self.tab] if not words else f"{len(kinds)} FOUND")

    def toggle_favorite(self, kind: str):
        set_favorite(kind, kind not in favorites())
        self.model.favorites = set(favorites())
        self.refresh()

    def _tile_menu(self, pos):
        i = self.view.indexAt(pos)
        if not i.isValid():
            return
        from PySide6.QtWidgets import QMenu
        kind = i.data(Qt.ItemDataRole.UserRole)
        menu = QMenu(self)
        a = menu.addAction("Remove from Favorites" if kind in favorites() else "Add to Favorites")
        if menu.exec(self.view.viewport().mapToGlobal(pos)) is a:
            self.toggle_favorite(kind)

    def shown(self) -> list[str]:
        return list(self.model.kinds)

    def set_standard(self, video: str, audio: str):
        self.model.standard = {video, audio}
        self.view.viewport().update()

    def activate(self, kind: str):
        if kind in TRANSITION_KINDS:
            self.transition.emit(kind)
        elif kind in FX_KINDS:
            self.effect.emit(kind[3:])
        else:
            self.place.emit(kind)

    def mime(self, kind: str) -> QMimeData:
        """What dragging the tile carries (tests drop it themselves)."""
        return self.model.mimeData([self.model.index(self.model.kinds.index(kind))])


