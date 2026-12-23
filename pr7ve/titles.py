"""Titles, drawn: a title clip's text and its box as a transparent picture that MLT puts over the video.

MLT's own text services live in its `qt` module, which loads a second Qt beside PySide6's (on Windows two different
Qt6Core.dll in one process). So the title is drawn here with PySide6's QPainter (QtGui only: no widgets, so the render
queue's thread can draw too) into a PNG the size of the engine's frame, and build.py reads it like any picture, through
FFmpeg. The picture is cached by what it shows (`image_file`), like the COLOR page's LUTs.

A title's values are the clip's props (project.TITLE). Sizes are in the project's pixels; `tx` / `ty` place the text
block's anchor (its left, centre or right edge by `align`, its vertical middle) from the frame's centre, Y going up as
in Resolve. A drawing at another size (the viewer, a 4K render) scales everything by the height.

A scroll title (`scroll`) is one tall picture the frame's width; build.py slides it from below the frame to above it
over the clip's length.
"""
from __future__ import annotations

import hashlib
import math
import re
import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPen, QRadialGradient, QFont, QFontMetricsF, QGuiApplication, QImage, QPainter, QPainterPath

from .project import TITLE

WEIGHTS = {"Light": QFont.Weight.Light, "Regular": QFont.Weight.Normal, "Medium": QFont.Weight.Medium,
           "SemiBold": QFont.Weight.DemiBold, "Bold": QFont.Weight.Bold, "Black": QFont.Weight.Black}
STYLES = list(WEIGHTS) + [w + " Italic" for w in WEIGHTS]
FAMILY_GRADIENT = ("#DE0639", "#CD6619")       # the family's accent (theme.family_gradient's stops)
CACHE_VERSION = 12


def _app():
    """QPainter needs a QGuiApplication for fonts: the window has one; a command-line render may not."""
    if QGuiApplication.instance() is None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        _app.keep = QGuiApplication([])
        from . import theme
        theme.load_fonts()


def values(clip) -> dict:
    """Every TITLE value of a clip (its own, else the default)."""
    return {k: clip.get(k) for k in TITLE}


def qfont(v: dict, size: float) -> QFont:
    style = str(v["style"])
    f = QFont(str(v["font"]))
    f.setPixelSize(max(1, int(round(size))))
    f.setWeight(WEIGHTS.get(style.replace(" Italic", ""), QFont.Weight.Normal))
    f.setItalic(style.endswith("Italic"))
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, float(v["tracking"]) * size / 100)
    f.setUnderline(bool(v.get("underline")))
    f.setStrikeOut(bool(v.get("strikeout")))
    return f


@dataclass
class Line:
    text: str
    font: QFont
    colour: str
    width: float
    ascent: float
    height: float


@dataclass
class Layout:
    lines: list[Line]
    block: QRectF            # the text block, in the drawing's pixels (frame-sized; a scroll: its own tall picture)
    box: QRectF              # the background box (the block plus padding), the same pixels
    scale: float


def layout(v: dict, width: int, height: int, project_w: int, project_h: int) -> Layout:
    """Where everything goes at this drawing size."""
    _app()
    k = height / max(1, project_h)                  # project pixels -> drawing pixels
    kx = width / max(1, project_w)
    size = float(v["size"]) * k
    lines = []
    for i, text in enumerate(str(v["text"]).split("\n")):
        sub = bool(v["two_tone"]) and i > 0
        s = size * (float(v["sub_size"]) if sub else 1.0)
        f = qfont(v, s)
        fm = QFontMetricsF(f)
        lines.append(Line(text, f, str(v["sub_color"] if sub else v["color"]),
                          fm.horizontalAdvance(text) if text else 0.0, fm.ascent(), fm.height()))
    spacing = float(v["line_spacing"])
    heights = [ln.height * (spacing if i < len(lines) - 1 else 1.0) for i, ln in enumerate(lines)]
    bw = max((ln.width for ln in lines), default=0.0)
    bh = sum(heights)
    pad_x, pad_y = 0.45 * size, 0.22 * size
    align = str(v["align"])
    if v["scroll"]:
        left = (width - bw) / 2 if align == "center" else pad_x if align == "left" else width - pad_x - bw
        block = QRectF(left, height, bw, bh)       # starts below the frame; its own picture is `scroll_size` tall
    else:
        ax = width / 2 + float(v["tx"]) * kx
        ay = height / 2 - float(v["ty"]) * k
        left = ax if align == "left" else ax - bw if align == "right" else ax - bw / 2
        if align == "left" and v["rule"]:
            left += 0.06 * (bh + 2 * pad_y) + pad_x       # the rule and the padding sit inside the anchor
        elif align == "right" and v["rule"]:
            left -= 0.06 * (bh + 2 * pad_y) + pad_x
        block = QRectF(left, ay - bh / 2, bw, bh)
        if circled(v):                              # Text+ Circle: the square round the circle and its letters
            reach = float(v["circle"]) * k + size
            block = QRectF(ax - reach, ay - reach, 2 * reach, 2 * reach)
    box = block.adjusted(-pad_x, -pad_y, pad_x, pad_y)
    if v["rule"] and align != "center":
        rule = 0.06 * box.height()
        box = box.adjusted(-rule, 0, 0, 0) if align == "left" else box.adjusted(0, 0, rule, 0)
    return Layout(lines, block, box, k)


def box(clip_or_values, project_w: int, project_h: int) -> QRectF:
    """The title's box in the project's pixels (top-left origin): the viewer's on-screen outline."""
    v = clip_or_values if isinstance(clip_or_values, dict) else values(clip_or_values)
    lay = layout(v, project_w, project_h, project_w, project_h)
    return lay.box if (float(v["bg"]) > 0 or v["rule"]) else lay.block


def scroll_height(v: dict, width: int, height: int, project_w: int, project_h: int) -> int:
    """A scroll title's text height at this drawing size (at least one pixel)."""
    lay = layout(v, width, height, project_w, project_h)
    return max(1, int(round(lay.block.height())) + 2)


def _blurred(img: QImage, radius: float) -> QImage:
    """A soft copy: drawn small, then scaled back up smoothly (enough for a drop shadow)."""
    if radius < 1:
        return img
    f = max(1.0, radius / 2)
    small = img.scaled(max(1, int(img.width() / f)), max(1, int(img.height() / f)),
                       Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    return small.scaled(img.width(), img.height(), Qt.AspectRatioMode.IgnoreAspectRatio,
                        Qt.TransformationMode.SmoothTransformation)


def fill_ends(rect: QRectF, angle: float) -> tuple[QPointF, QPointF]:
    """Where a gradient at `angle` (degrees anticlockwise from pointing right) starts and ends so that it just
    covers `rect`: the corners furthest back and forward along that direction."""
    a = math.radians(angle)
    dx, dy = math.cos(a), -math.sin(a)                  # screen Y runs down
    half = (abs(rect.width() * dx) + abs(rect.height() * dy)) / 2
    c = rect.center()
    return QPointF(c.x() - dx * half, c.y() - dy * half), QPointF(c.x() + dx * half, c.y() + dy * half)


def fill_brush(lay: "Layout", v: dict, start: str, dy: float = 0.0) -> QBrush:
    """The letters' fill: their colour, or (Text+'s gradient) a run from it to `fill_end` over the whole block, so
    every line shares one gradient."""
    end = str(v.get("fill_end") or "")
    if not end:
        return QBrush(QColor(start))
    a, b = fill_ends(lay.block.translated(0, dy), float(v.get("fill_angle", -90.0)))
    g = QLinearGradient(a, b)
    g.setColorAt(0.0, QColor(start))
    g.setColorAt(1.0, QColor(end))
    return QBrush(g)


def _text(p: QPainter, lay: Layout, v: dict, dy: float = 0.0, colour: QColor | None = None):
    """Every line's letters. A stroke (Resolve's Text: Stroke) is drawn first, twice its width with round joins, so
    the fill on top leaves exactly `stroke` pixels of outline outside each letter."""
    stroke = float(v.get("stroke") or 0.0) * lay.scale
    pen = None
    if stroke > 0:
        pen = QPen(colour or QColor(str(v.get("stroke_color") or "#1A1214")), 2 * stroke)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    y = lay.block.top() + dy
    spacing = float(v["line_spacing"])
    left = v.get("chars")                         # Write On: only the first `chars` letters (None = all)
    at = v.get("follow_at")                       # the Follower: this frame of the letters' arrival (None = all in)
    if circled(v):
        _circle(p, lay, v, dy, spacing, pen, colour)
        return
    if at is not None and follow_kind(v):
        _follow(p, lay, v, y, spacing, pen, colour, float(at))
        return
    lit = v.get("word")                           # animated captions: this word (counted over every line) in its colour
    spans = word_spans([ln.text for ln in lay.lines]) if lit is not None else []
    styled = line_styles(v) if colour is None else {}
    for li, ln in enumerate(lay.lines):
        text = ln.text
        if left is not None:
            text, left = text[:max(0, left)], max(0, left - len(text))
        if text:
            x = lay.block.left() if v["align"] == "left" else lay.block.right() - ln.width \
                if v["align"] == "right" else lay.block.center().x() - ln.width / 2
            path = QPainterPath()
            path.addText(QPointF(x, y + ln.ascent), ln.font, text)
            if pen is not None:
                p.strokePath(path, pen)
            p.fillPath(path, colour or fill_brush(lay, v, ln.colour, dy))
            over = list(styled.get(li, ()))
            if colour is None and lit is not None and 0 <= int(lit) < len(spans) and spans[int(lit)][0] == li:
                over.append((spans[int(lit)][1], spans[int(lit)][2], str(v.get("word_color") or "#FF7A1A")))
            fm = QFontMetricsF(ln.font)
            for a, b, c in over:                  # styled letters / the lit word, refilled on top in their colour
                b = min(b, len(text))
                if a < b:
                    part = QPainterPath()
                    part.addText(QPointF(x + fm.horizontalAdvance(text[:a]), y + ln.ascent), ln.font, text[a:b])
                    p.fillPath(part, QBrush(QColor(c)))
        y += ln.height * spacing


_HEX = re.compile(r"#[0-9A-Fa-f]{6}")


def spans_of(v: dict) -> list[tuple[int, int, str]]:
    """Text+ character level styling: (first character, end, colour) over the whole text ("\n" counts as one), later
    ones on top; bad entries dropped."""
    out = []
    for s in v.get("spans") or ():
        try:
            a, b, c = int(s[0]), int(s[1]), str(s[2])
        except (TypeError, ValueError, IndexError):
            continue
        if 0 <= a < b and _HEX.fullmatch(c):
            out.append((a, b, c.upper()))
    return out


def add_span(v: dict, first: int, end: int, colour: str) -> tuple:
    """The spans with `colour` on characters first..end (end exclusive, clamped to the text); ValueError when that
    holds no letter or the colour isn't #RRGGBB."""
    text = str(v.get("text") or "")
    a, b = max(0, min(first, end)), min(len(text), max(first, end))
    if not _HEX.fullmatch(str(colour)):
        raise ValueError(f"{colour} isn't a colour.")
    if not text[a:b].strip():
        raise ValueError("Select some letters in the title's text first.")
    return tuple(tuple(s) for s in spans_of(v)) + ((a, b, str(colour).upper()),)


def line_styles(v: dict) -> dict[int, list[tuple[int, int, str]]]:
    """The spans cut per line: {line: [(first, end, colour) within that line]}."""
    out: dict[int, list] = {}
    spans = spans_of(v)
    if not spans:
        return out
    start = 0
    for li, line in enumerate(str(v.get("text") or "").split("\n")):
        end = start + len(line)
        for a, b, c in spans:
            lo, hi = max(a, start), min(b, end)
            if lo < hi:
                out.setdefault(li, []).append((lo - start, hi - start, c))
        start = end + 1
    return out


def word_spans(lines: list[str]) -> list[tuple[int, int, int]]:
    """Every word as (line, first character, end), in reading order (animated captions)."""
    out = []
    for li, text in enumerate(lines):
        for m in re.finditer(r"\S+", text):
            out.append((li, m.start(), m.end()))
    return out


def word_steps(text: str, frames: int, at=(), src_in: int = 0) -> list[tuple[int, int]]:
    """Animated captions: (word index, frames) runs over a caption `frames` long (shown from source frame `src_in`).
    With `at` (each word's first source frame, from the speech) a word stays lit until the next one starts (the first
    from the start); else each word gets a share of the time by its letters (+1 for the pause round it); -1 = none."""
    words = re.findall(r"\S+", text)
    if not words or frames < 1:
        return [(-1, max(1, frames))]
    at = [int(x) for x in at or ()]
    if len(at) == len(words) and at == sorted(at):
        out, start = [], 0
        for i in range(len(words)):
            end = frames if i + 1 == len(words) else max(0, min(frames, at[i + 1] - src_in))
            if end > start:
                out.append((i, end - start))
                start = end
        return out or [(len(words) - 1, frames)]
    weights = [len(w) + 1 for w in words]
    total, out, start, acc = sum(weights), [], 0, 0
    for i, w in enumerate(weights):
        acc += w
        end = round(frames * acc / total)
        if end > start:
            out.append((i, end - start))
            start = end
    return out


FOLLOW_KINDS = ("", "fade", "rise", "drop", "grow")
FOLLOW_NAMES = {"": "None", "fade": "Fade in", "rise": "Rise", "drop": "Drop", "grow": "Grow"}
FOLLOW_TRAVEL = 0.6       # Rise / Drop: a letter starts this share of its line's height away


def follow_kind(v: dict) -> str:
    k = str(v.get("follow") or "")
    return k if k in FOLLOW_KINDS else ""


def follow_span(v: dict) -> int:
    """Frames from the first letter starting to the last one in place."""
    n = letters(v)
    if not follow_kind(v) or n <= 0 or v.get("scroll"):
        return 0
    return max(1, int(v.get("follow_frames") or 1)) + max(0, int(v.get("follow_delay") or 0)) * (n - 1)


def follow_progress(v: dict, index: int, at: float) -> float:
    """How far letter `index` has arrived at frame `at` of the title, 0 .. 1, eased out (it slows as it lands)."""
    length = max(1, int(v.get("follow_frames") or 1))
    t = (at + 1 - index * max(0, int(v.get("follow_delay") or 0))) / length
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def follow_steps(v: dict, frames: int) -> list[tuple[int | None, int]]:
    """The Follower as (frame of the arrival or None = every letter in, frames) runs over a title `frames` long: a
    picture per frame while letters arrive, then the whole title (a title cut short shows it all on its last frame)."""
    span = min(follow_span(v), frames)
    if span <= 1:
        return [(None, frames)]
    return [(t, 1) for t in range(span - 1)] + [(None, frames - span + 1)]


def _follow(p: QPainter, lay, v: dict, y: float, spacing: float, pen, colour, at: float):
    """The lines letter by letter, each at its own stage of arriving: placed where it sits in the whole line (so it
    lands exactly there), faded in, and moved up / down or grown about its middle by what's left of its way."""
    kind = follow_kind(v)
    dy = y - lay.block.top()                      # the shadow pass's offset: the fill's gradient moves with it
    index = 0
    for ln in lay.lines:
        x0 = lay.block.left() if v["align"] == "left" else lay.block.right() - ln.width \
            if v["align"] == "right" else lay.block.center().x() - ln.width / 2
        fm = QFontMetricsF(ln.font)
        for i, ch in enumerate(ln.text):
            e = follow_progress(v, index, at)
            index += 1
            if e <= 0 or ch.isspace():
                continue
            x = x0 + fm.horizontalAdvance(ln.text[:i])
            path = QPainterPath()
            path.addText(QPointF(x, y + ln.ascent), ln.font, ch)
            p.save()
            p.setOpacity(e)
            if kind in ("rise", "drop"):
                p.translate(0, (1 - e) * FOLLOW_TRAVEL * ln.height * (1 if kind == "rise" else -1))
            elif kind == "grow":
                c = path.boundingRect().center()
                p.translate(c)
                p.scale(max(0.01, e), max(0.01, e))
                p.translate(-c)
            if pen is not None:
                p.strokePath(path, pen)
            p.fillPath(path, colour or fill_brush(lay, v, ln.colour, dy))
            p.restore()
        y += ln.height * spacing


def circled(v: dict) -> bool:
    """Fusion's Text+ Circle layout is on (never for a scroll)."""
    return float(v.get("circle") or 0.0) > 0 and not v.get("scroll")


def circle_place(radius: float, angle_deg: float, offset: float) -> tuple[float, float, float]:
    """Where a letter whose middle is `offset` drawing px along the line from the line's middle goes on a circle of
    `radius` (centre 0, 0; y down): (x, y, the turn in degrees, clockwise, that keeps it upright on the circle).
    Reading left to right runs clockwise round the top."""
    th = math.radians(angle_deg) - offset / max(radius, 1e-6)
    return radius * math.cos(th), -radius * math.sin(th), 90.0 - math.degrees(th)


def _circle(p: QPainter, lay, v: dict, dy: float, spacing: float, pen, colour):
    """Text+ Circle: each letter turned to stand on the circle, its baseline on it, the line centred on
    `circle_angle`; later lines on circles a line's height further in. Write On and the Follower still work."""
    centre = lay.block.center()
    radius = float(v["circle"]) * lay.scale
    chars = v.get("chars")
    at = v.get("follow_at")
    kind = follow_kind(v) if at is not None else ""
    index = 0
    for ln in lay.lines:
        fm = QFontMetricsF(ln.font)
        for i, ch in enumerate(ln.text):
            n = index
            index += 1
            e = follow_progress(v, n, float(at)) if kind else 1.0
            if ch.isspace() or e <= 0 or (chars is not None and n >= chars) or radius <= 1:
                continue
            w = fm.horizontalAdvance(ch)
            x, y, turn = circle_place(radius, float(v.get("circle_angle", 90.0)),
                                      fm.horizontalAdvance(ln.text[:i]) + w / 2 - ln.width / 2)
            path = QPainterPath()
            path.addText(QPointF(-w / 2, 0), ln.font, ch)
            p.save()
            p.translate(centre.x() + x, centre.y() + y + dy)
            p.rotate(turn)
            if kind:
                p.setOpacity(e)
                if kind in ("rise", "drop"):
                    p.translate(0, (1 - e) * FOLLOW_TRAVEL * ln.height * (1 if kind == "rise" else -1))
                elif kind == "grow":
                    c = path.boundingRect().center()
                    p.translate(c)
                    p.scale(max(0.01, e), max(0.01, e))
                    p.translate(-c)
            if pen is not None:
                p.strokePath(path, pen)
            p.fillPath(path, colour or fill_brush(lay, v, ln.colour, dy))
            p.restore()
        radius -= ln.height * spacing


STEPS = 10                # Resolve's 10 Step generator: ten bars, black to white


COUNT_STEPS = 24          # the Countdown's sweep moves in 24 steps a second (pictures shared between frames)
COUNT_DARK, COUNT_RING, COUNT_SWEEP = "#141012", "#E8E2E4", "#FF7A1A"


def countdown_steps(frames: int, fps: float) -> list[tuple[tuple[int, int], int]]:
    """Countdown as ((number, sweep step), frames) runs over a clip `frames` long: the number is the whole seconds
    left (rounded up, so the last second shows 1), the sweep the share of the current second gone, in COUNT_STEPS."""
    runs: list[list] = []
    for t in range(frames):
        left = (frames - t) / fps
        number = max(1, math.ceil(left - 1e-9))
        gone = number - left                       # 0 at a second's start .. nearly 1 at its end
        look = (number, min(COUNT_STEPS - 1, int(gone * COUNT_STEPS + 1e-9)))
        if runs and runs[-1][0] == look:
            runs[-1][1] += 1
        else:
            runs.append([look, 1])
    return [(a, b) for a, b in runs]


def countdown(p: QPainter, v: dict, w: int, h: int):
    """A film leader: dark ground, the swept share of the second in orange from 12 o'clock clockwise, two rings, the
    cross lines and the number in the middle (`v["countdown"]` = (number, step))."""
    number, step = v.get("countdown") or (8, 0)
    p.fillRect(QRectF(0, 0, w, h), QColor(COUNT_DARK))
    cx, cy, r = w / 2, h / 2, 0.42 * h
    if step:
        sweep = QColor(COUNT_SWEEP)
        sweep.setAlphaF(0.55)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(sweep)
        reach = math.hypot(w, h)
        p.drawPie(QRectF(cx - reach, cy - reach, 2 * reach, 2 * reach), 90 * 16, -round(step / COUNT_STEPS * 360 * 16))
    pen = QPen(QColor(COUNT_RING), max(1.0, h / 180))
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    for k in (1.0, 0.82):
        p.drawEllipse(QPointF(cx, cy), r * k, r * k)
    p.drawLine(QPointF(0, cy), QPointF(w, cy))
    p.drawLine(QPointF(cx, 0), QPointF(cx, h))
    p.setFont(qfont(dict(v, style="Bold", tracking=0, underline=False, strikeout=False), 0.5 * h))
    p.setPen(QColor(COUNT_RING))
    p.drawText(QRectF(0, 0, w, h), int(Qt.AlignmentFlag.AlignCenter), str(number))


def pattern(p: QPainter, v: dict, w: int, h: int, scale: float = 1.0):
    """A GENERATORS pattern over the whole frame: grey_scale (a smooth ramp, black at the left), steps (STEPS flat
    greys) or gradient (card -> card_end along `angle` degrees, 0 = left to right, 90 = bottom to top)."""
    kind = v.get("pattern")
    if kind == "countdown":
        countdown(p, v, w, h)
        return
    if kind == "four_color":
        p.drawImage(QRectF(0, 0, w, h), four_color(v, w, h))
        return
    if kind == "noise":
        p.drawImage(QRectF(0, 0, w, h), fast_noise(v, w, h, scale))
        return
    if kind == "steps":
        for i in range(STEPS):
            g = round(255 * i / (STEPS - 1))
            x0, x1 = round(w * i / STEPS), round(w * (i + 1) / STEPS)
            p.fillRect(QRectF(x0, 0, x1 - x0, h), QColor(g, g, g))
        return
    if kind == "radial":
        p.fillRect(QRectF(0, 0, w, h), radial_brush(v, w, h))
        return
    if kind == "grey_scale":
        a, b, angle = QColor(0, 0, 0), QColor(255, 255, 255), 0.0
    else:
        a, b, angle = QColor(str(v["card"] or "#000000")), QColor(str(v.get("card_end") or "#FFFFFF")), \
            float(v.get("angle") or 0.0)
    dx, dy = math.cos(math.radians(angle)), -math.sin(math.radians(angle))
    half = (abs(dx) * w + abs(dy) * h) / 2                  # the frame's corners land on the gradient's ends
    cx, cy = w / 2, h / 2
    grad = QLinearGradient(cx - dx * half, cy - dy * half, cx + dx * half, cy + dy * half)
    grad.setColorAt(0, a)
    grad.setColorAt(1, b)
    p.fillRect(QRectF(0, 0, w, h), grad)


def radial_brush(v: dict, w: int, h: int) -> QRadialGradient:
    """Fusion's Background radial gradient: `card` in the middle of the frame, `card_end` at its corners (the
    radius is half the diagonal, so the end colour just reaches them), round whatever the frame's shape."""
    g = QRadialGradient(QPointF(w / 2, h / 2), math.hypot(w, h) / 2)
    g.setColorAt(0, QColor(str(v["card"] or "#000000")))
    g.setColorAt(1, QColor(str(v.get("card_end") or "#FFFFFF")))
    return g


NOISE_OCTAVES = 4         # Fast Noise's layers: each half the size and half the strength of the one before


def noise_field(w: int, h: int, cell: float, seed: int):
    """Smooth value noise in 0 .. 1: random values on a grid `cell` px apart (the seed picks them), blended between
    grid points with smoothstep, NOISE_OCTAVES layers added. The same seed and cell give the same picture at any
    frame size (the grid is laid from the top-left corner), so the viewer and a render agree."""
    import numpy as np
    rng = np.random.default_rng(int(seed))
    total = np.zeros((h, w), np.float32)
    weight = 0.0
    amp = 1.0
    for _ in range(NOISE_OCTAVES):
        cell = max(cell, 2.0)
        gw, gh = int(w / cell) + 2, int(h / cell) + 2
        grid = rng.random((gh, gw), dtype=np.float32)
        x = np.arange(w, dtype=np.float32) / cell
        y = np.arange(h, dtype=np.float32) / cell
        x0, y0 = x.astype(np.int32), y.astype(np.int32)
        fx, fy = x - x0, y - y0
        fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
        a = grid[y0[:, None], x0[None, :]]
        b = grid[y0[:, None], x0[None, :] + 1]
        c = grid[y0[:, None] + 1, x0[None, :]]
        d = grid[y0[:, None] + 1, x0[None, :] + 1]
        top = a + (b - a) * fx[None, :]
        bottom = c + (d - c) * fx[None, :]
        total += amp * (top + (bottom - top) * fy[:, None])
        weight += amp
        amp /= 2
        cell /= 2
    total /= weight
    lo, hi = float(total.min()), float(total.max())       # stretched so the two colours are both reached
    return (total - lo) / (hi - lo) if hi > lo else total * 0


def fast_noise(v: dict, w: int, h: int, scale: float = 1.0) -> QImage:
    """Fusion's Fast Noise: soft clouds between `card` (the noise's dark) and `card_end` (its light). `noise_detail`
    is in project px, so `scale` (picture px per project px) keeps the pattern's look at any render size."""
    import numpy as np
    dark = np.array(QColor(str(v.get("card") or "#000000")).getRgb()[:3], np.float32)
    light = np.array(QColor(str(v.get("card_end") or "#FFFFFF")).getRgb()[:3], np.float32)
    cell = max(2.0, float(v.get("noise_detail") or TITLE["noise_detail"]) * scale)
    n = noise_field(w, h, cell, int(v.get("noise_seed") or 0))[..., None]
    rgba = np.empty((h, w, 4), np.uint8)
    rgba[..., :3] = np.clip(np.rint(dark + (light - dark) * n), 0, 255).astype(np.uint8)
    rgba[..., 3] = 255
    img = QImage(rgba.data, w, h, w * 4, QImage.Format.Format_RGBA8888)
    return img.copy()


def four_corners(v: dict) -> list:
    """A Four Color Gradient's corners as RGB: top left, top right, bottom left, bottom right."""
    keys = ("card", "card_end", "card_bl", "card_br")
    return [QColor(str(v.get(k) or TITLE[k] or "#000000")).getRgb()[:3] for k in keys]


def four_color(v: dict, w: int, h: int) -> QImage:
    """Resolve's Four Color Gradient: each pixel a bilinear mix of the four corner colours (the corner pixels are
    the corner colours, the middle their average). Worked out per pixel with numpy, not by scaling a 2 x 2 picture up:
    a smooth scale pins the colours to that picture's pixel centres, a quarter of the frame in from each edge."""
    import numpy as np
    tl, tr, bl, br = (np.array(c, dtype=np.float32) for c in four_corners(v))
    u = (np.linspace(0.0, 1.0, w, dtype=np.float32) if w > 1 else np.zeros(1, np.float32))[None, :, None]
    t = (np.linspace(0.0, 1.0, h, dtype=np.float32) if h > 1 else np.zeros(1, np.float32))[:, None, None]
    top = tl + (tr - tl) * u
    bottom = bl + (br - bl) * u
    rgb = np.clip(np.rint(top + (bottom - top) * t), 0, 255).astype(np.uint8)
    rgba = np.empty((h, w, 4), np.uint8)
    rgba[..., :3] = rgb
    rgba[..., 3] = 255
    img = QImage(rgba.data, w, h, w * 4, QImage.Format.Format_RGBA8888)
    return img.copy()                     # its own pixels: `rgba` goes away when this returns


def render(v: dict, width: int, height: int, project_w: int, project_h: int) -> QImage:
    """The title as a transparent picture: frame-sized, or for a scroll the frame's width and the text's height."""
    lay = layout(v, width, height, project_w, project_h)
    if v["scroll"]:
        w, h = width, scroll_height(v, width, height, project_w, project_h)
        dy = 1 - lay.block.top()
        lay.block.translate(0, dy)
        lay.box.translate(0, dy)
    else:
        w, h = width, height
    img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    if v.get("pattern") and not v["scroll"]:
        pattern(p, v, w, h, lay.scale)
    elif v["card"] and not v["scroll"]:
        p.fillRect(QRectF(0, 0, w, h), QColor(str(v["card"])))
    k = lay.scale
    if v.get("shape") and not v["scroll"]:
        shape(p, v, width, height, project_w, project_h)
    if float(v["bg"]) > 0:
        c = QColor(str(v["bg_color"]))
        c.setAlphaF(max(0.0, min(1.0, float(v["bg"]) / 100)))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(lay.box, float(v["corner"]) * k, float(v["corner"]) * k)
    if v["rule"]:
        g = QColor(FAMILY_GRADIENT[0]), QColor(FAMILY_GRADIENT[1])
        if v["align"] == "center":
            bar = QRectF(lay.block.center().x() - lay.block.width() * 0.2, lay.block.bottom() + 0.12 * float(v["size"]) * k,
                         lay.block.width() * 0.4, max(1.0, 0.035 * float(v["size"]) * k))
            grad = QLinearGradient(bar.left(), 0, bar.right(), 0)
        else:
            rw = 0.06 * lay.box.height()
            bar = QRectF(lay.box.left(), lay.box.top(), rw, lay.box.height()) if v["align"] == "left" else \
                QRectF(lay.box.right() - rw, lay.box.top(), rw, lay.box.height())
            grad = QLinearGradient(0, bar.top(), 0, bar.bottom())
        grad.setColorAt(0, g[0])
        grad.setColorAt(1, g[1])
        p.fillRect(bar, grad)
    shadow = float(v["shadow"])
    if shadow > 0:
        layer = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        layer.fill(Qt.GlobalColor.transparent)
        q = QPainter(layer)
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        _text(q, lay, v, colour=shadow_colour(v))
        q.end()
        dx, dy = shadow_offset(v)
        p.drawImage(QPointF(dx * k, dy * k), _blurred(layer, float(v["softness"]) * k))
    glow_pass(p, lay, v, w, h, k)
    _text(p, lay, v)
    p.end()
    return img


GLOW_PASSES = 2          # the soft copy laid this many times at full strength: one pass alone reads as a faint haze


def glow_pass(p: QPainter, lay: "Layout", v: dict, w: int, h: int, k: float):
    """Text+'s glow: the letters in the glow colour, blurred by the radius (project px x k), laid under the text
    GLOW_PASSES times x Strength (the halo shows round the letters; the letters drawn next cover its middle)."""
    radius = float(v.get("glow") or 0.0)
    strength = float(v.get("glow_strength", 100.0)) / 100
    if radius <= 0 or strength <= 0:
        return
    layer = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    layer.fill(Qt.GlobalColor.transparent)
    q = QPainter(layer)
    q.setRenderHint(QPainter.RenderHint.Antialiasing)
    _text(q, lay, v, colour=QColor(str(v.get("glow_color") or TITLE["glow_color"])))
    q.end()
    soft = _blurred(layer, radius * k)
    p.save()
    for i in range(GLOW_PASSES):
        p.setOpacity(min(1.0, max(0.0, strength * GLOW_PASSES - i)))
        p.drawImage(0, 0, soft)
    p.restore()


SHAPES = ("rect", "ellipse")


def shape_rect(v: dict, width: int, height: int, project_w: int, project_h: int) -> QRectF:
    """Where a shape sits in a picture `width` x `height`: its size and Position (tx / ty, Y up) are the project's
    pixels, scaled as the text's are."""
    kx, k = width / float(project_w or width), height / float(project_h or height)
    w, h = max(1.0, float(v.get("shape_w") or 0)) * kx, max(1.0, float(v.get("shape_h") or 0)) * k
    cx = width / 2 + float(v["tx"]) * kx
    cy = height / 2 - float(v["ty"]) * k
    return QRectF(cx - w / 2, cy - h / 2, w, h)


def shape(p: QPainter, v: dict, width: int, height: int, project_w: int, project_h: int):
    """Fusion's Rectangle / Ellipse: filled with the title's colour, outlined by its stroke (centred on the edge,
    as Fusion's border), a rectangle's corners rounded by `corner`."""
    kind = v.get("shape")
    if kind not in SHAPES:
        return
    r = shape_rect(v, width, height, project_w, project_h)
    k = height / float(project_h or height)
    stroke = max(0.0, float(v.get("stroke") or 0)) * k
    p.save()
    p.setBrush(QColor(str(v["color"])))
    if stroke > 0:
        pen = QPen(QColor(str(v.get("stroke_color") or "#1A1214")), stroke)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
    else:
        p.setPen(Qt.PenStyle.NoPen)
    if kind == "ellipse":
        p.drawEllipse(r)
    else:
        c = max(0.0, float(v.get("corner") or 0)) * k
        p.drawRoundedRect(r, c, c)
    p.restore()


def letters(v: dict) -> int:
    """How many letters Write On reveals (every character of the laid-out lines; line breaks don't count)."""
    return sum(len(line) for line in str(v["text"]).split("\n"))


def write_on_steps(v: dict, frames: int) -> list[tuple[int, int]]:
    """Write On as (letters shown, frames) runs over a title `frames` long: the letters arrive evenly over
    `write_on` frames (the last one on its final frame), then the whole title stays."""
    total, span = letters(v), min(int(v.get("write_on") or 0), frames)
    if span <= 0 or total <= 0 or v.get("scroll"):
        return [(total, frames)]
    runs: list[list[int]] = []
    for t in range(frames):
        shown = total if t >= span - 1 else (t + 1) * total // span
        if runs and runs[-1][0] == shown:
            runs[-1][1] += 1
        else:
            runs.append([shown, 1])
    return [(a, b) for a, b in runs]


def folder() -> Path:
    d = Path(os.environ.get("PR7VE_TITLES") or Path(tempfile.gettempdir()) / "pr7ve-titles")
    d.mkdir(parents=True, exist_ok=True)
    return d


def _save(img: QImage, path: Path):
    part = path.with_name(path.name + f".{os.getpid()}.part.png")
    if not img.save(str(part), "PNG"):
        raise OSError(f"couldn't write {part}")
    os.replace(part, path)


TIMING = ("title_in", "title_out", "anim_in", "anim_out", "anim_in_frames", "anim_out_frames", "word_at")


def _name(v: dict, width: int, height: int, project_w: int, project_h: int) -> str:
    # fades and animations move the picture in build.py: they don't change it, so the same file serves every timing
    look = {k: x for k, x in v.items() if k not in TIMING}
    key = json.dumps([CACHE_VERSION, look, width, height, project_w, project_h], sort_keys=True, default=str)
    return f"title-{hashlib.sha1(key.encode()).hexdigest()[:20]}"


def image_file(v: dict, width: int, height: int, project_w: int, project_h: int) -> str:
    """The title's picture as a frame-sized PNG (made once per look and size)."""
    path = folder() / f"{_name(v, width, height, project_w, project_h)}.png"
    if not path.exists():
        _save(render(v, width, height, project_w, project_h), path)
    return str(path)


def scroll_files(v: dict, width: int, height: int, project_w: int, project_h: int) -> tuple[list[str], int]:
    """A scroll title as frame-sized pages, top to bottom, and the text's height. MLT fits every picture into the
    frame (a taller one comes back squashed, and its affine filter garbles one bigger than the frame), so build.py
    slides frame-sized pages, each on screen only while it's in view."""
    name = _name(v, width, height, project_w, project_h)
    text_h = scroll_height(v, width, height, project_w, project_h)
    count = -(-text_h // height)
    paths = [folder() / f"{name}-{i}.png" for i in range(count)]
    if not all(p.exists() for p in paths):
        tall = render(v, width, height, project_w, project_h)
        for i, p in enumerate(paths):
            page = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
            page.fill(Qt.GlobalColor.transparent)
            q = QPainter(page)
            q.drawImage(0, -i * height, tall)
            q.end()
            _save(page, p)
    return [str(p) for p in paths], text_h


def shadow_colour(v) -> QColor:
    """The drop shadow's colour at its opacity (0.319.0; the old shadow was black at alpha 170 = 66.7 %)."""
    c = QColor(str(v.get("shadow_color") or "#000000"))
    if not c.isValid():
        c = QColor(0, 0, 0)
    op = max(0.0, min(100.0, float(v.get("shadow_opacity", 66.7))))
    c.setAlpha(round(op * 255 / 100))
    return c


def shadow_offset(v) -> tuple:
    """(dx, dy) in project pixels, Y down: `shadow` is the step along each axis of the old diagonal, so at the
    default -45 degrees the shadow sits exactly where it always did; other angles keep that length."""
    d = float(v.get("shadow") or 0.0) * math.sqrt(2.0)
    a = math.radians(float(v.get("shadow_angle", -45.0)))
    return d * math.cos(a), -d * math.sin(a)
