"""Typing a timecode to move (no Qt), as in Resolve: on the EDIT page, the number pad's digits, + and - start an entry
in the viewer's timecode field; Enter goes there.

- **Absolute** ("1000", "01:00:10:00", "10.."): digits fill HH MM SS FF from the right, two at a time ("." is "00",
  ":" separates fields); fields not typed keep the current timecode's, so "1500" from 00:02:40:03 is 00:02:15:00.
- **Relative** ("+15", "-1.", "+1:00"): the same fields as a length, forwards or back from where the playhead is;
  with clips chosen on the timeline, Resolve moves those clips by it instead.
"""
from __future__ import annotations


def _fields(body: str) -> list[int] | None:
    """[h, m, s, f] for what was typed, None for fields not typed; None when it isn't a timecode."""
    body = body.strip()
    if not body:
        return None
    if ":" in body:
        parts = body.split(":")
        if len(parts) > 4 or not all(p.isdigit() or p == "" for p in parts):
            return None
        vals = [int(p) if p else 0 for p in parts]
    else:
        digits = body.replace(".", "00")
        if not digits.isdigit():
            return None
        if len(digits) % 2:
            digits = "0" + digits
        vals = [int(digits[i:i + 2]) for i in range(0, len(digits), 2)]
        if len(vals) > 4:
            return None
    return [None] * (4 - len(vals)) + vals


def parse(text: str, rate: float, current: int) -> tuple[str, int] | None:
    """("seek", frame) or ("move", frames) for what was typed; None when it can't be read."""
    r = max(1, round(rate))
    text = text.strip()
    if not text:
        return None
    sign = 0
    if text[0] in "+-":
        sign = 1 if text[0] == "+" else -1
        text = text[1:]
    f = _fields(text)
    if f is None:
        return None
    if sign:
        h, m, s, fr = (v or 0 for v in f)
        return "move", sign * (((h * 60 + m) * 60 + s) * r + fr)
    cs, cf = divmod(max(0, int(current)), r)
    cm, cs = divmod(cs, 60)
    ch, cm = divmod(cm, 60)
    h, m, s, fr = (c if v is None else v for v, c in zip(f, (ch, cm, cs, cf)))
    return "seek", max(0, ((h * 60 + m) * 60 + s) * r + fr)
