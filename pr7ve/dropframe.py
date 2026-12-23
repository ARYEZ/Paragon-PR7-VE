"""Drop-frame timecode (Resolve's Project Settings "Use drop frame timecode"), no Qt, no MLT.

At 29.97 and 59.94 fps a timecode that counts 30 / 60 frames a second drifts 3.6 s an hour behind the clock; drop-frame
skips the labels ;00 and ;01 (;00 to ;03 at 59.94) at the start of every minute but each tenth, so the timecode stays
with the clock. Only labels change: no frame is dropped. `project.drop_frame` holds the choice; the window calls `use`
after every change, so every timecode shown (`timeline_view.timecode`, `starttc.text` / `frames_of`) follows it."""
from __future__ import annotations

ON = False                           # the open project's choice where it applies (`use`)


def applies(rate: float) -> bool:
    """29.97 or 59.94 (NTSC rates): the only ones drop-frame exists for."""
    return any(abs(rate - n * 1000 / 1001) < 0.005 for n in (30, 60))


def active(rate: float) -> bool:
    return ON and applies(rate)


def use(project) -> None:
    global ON
    ON = bool(getattr(project, "drop_frame", False)) and applies(project.rate)


def _drop(rate: float) -> int:
    return 2 * round(rate / 30)


def text(frames: int, rate: float) -> str:
    """HH:MM:SS;FF, the frame count's drop-frame label (SMPTE 12M)."""
    r = round(rate)
    d = _drop(rate)
    per_10 = r * 600 - d * 9                   # frames in ten minutes
    per_min = r * 60 - d                       # frames in a minute that drops
    n = max(0, int(frames))
    tens, rest = divmod(n, per_10)
    if rest >= d:
        n += d * 9 * tens + d * ((rest - d) // per_min)
    else:
        n += d * 9 * tens
    f = n % r
    s = n // r % 60
    m = n // (r * 60) % 60
    h = n // (r * 3600)
    return f"{h:02d}:{m:02d}:{s:02d};{f:02d}"


def frames_of(h: int, m: int, s: int, f: int, rate: float) -> int:
    """The frame count of a drop-frame label; ValueError for a label that's dropped (e.g. 00:01:00;00)."""
    r = round(rate)
    d = _drop(rate)
    if s == 0 and f < d and m % 10:
        raise ValueError(f"{h:02d}:{m:02d}:{s:02d};{f:02d} is skipped in drop-frame timecode.")
    minutes = h * 60 + m
    return ((h * 3600 + m * 60 + s) * r + f) - d * (minutes - minutes // 10)
