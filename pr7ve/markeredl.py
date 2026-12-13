"""Timeline markers as an EDL (Resolve's File > Export > Timeline Markers to EDL, and Import > Timeline Markers from
EDL), no Qt, no MLT.

Resolve writes one event per marker: a one-frame (or the marker's duration) event on V whose comment line carries
the colour, the name and the duration:

    001  001      V     C        01:00:05:00 01:00:05:01 01:00:05:00 01:00:05:01
     |C:ResolveColorBlue |M:Opening shot |D:1

Record times count from the timeline's Starting Timecode. Resolve's sixteen marker colours aren't the family's, so
they're mapped both ways (`TO_RESOLVE`, `FROM_RESOLVE`): our eight go to their nearest Resolve name, and Resolve's
blues, greens and purples (colours the family doesn't use) come in as pearl (pearl goes out as Lavender, the palest of them). A note goes on its own `* ` comment line
(Resolve's EDLs have none; ours keep it)."""
from __future__ import annotations

import re

from . import markers, starttc
from .project import EditError, Project

TO_RESOLVE = {"pink": "Pink", "rose": "Rose", "red": "Red", "orange": "Sand", "amber": "Yellow", "peach": "Cream",
              "pearl": "Lavender", "onyx": "Cocoa"}
FROM_RESOLVE = {"Pink": "pink", "Fuchsia": "pink", "Rose": "rose", "Red": "red", "Sand": "orange", "Yellow": "amber",
                "Lemon": "amber", "Cream": "peach", "Cocoa": "onyx"}      # anything else: pearl
EVENT = re.compile(r"^\s*(\d+)\s+\S+\s+\S+\s+\S+\s+([\d:;.]{11})\s+([\d:;.]{11})\s+([\d:;.]{11})\s+([\d:;.]{11})")
COMMENT = re.compile(r"\|C:(?:ResolveColor)?(\w*)\s*\|M:(.*?)\s*\|D:(\d+)\s*$")


def export(p: Project, title: str) -> str:
    """The EDL text (CRLF is the caller's choice); EditError when there are no markers."""
    if not p.markers:
        raise EditError("There are no markers on the timeline (M adds one).")
    rate = p.rate
    lines = [f"TITLE: {title}", "FCM: NON-DROP FRAME", ""]
    for n, frame in enumerate(sorted(p.markers), 1):
        m = markers.normal(p.markers[frame])
        a, b = starttc.at(p, frame), starttc.at(p, frame + m["frames"])
        lines.append(f"{n:03d}  001      V     C        {a} {b} {a} {b}  ")
        name = m["name"].replace("|", "/").replace("\n", " ")
        lines.append(f" |C:ResolveColor{TO_RESOLVE[m['color']]} |M:{name} |D:{m['frames']}")
        if m["note"]:
            lines.append("* " + m["note"].replace("\n", " "))
        lines.append("")
    return "\n".join(lines)


def parse(text: str, p: Project) -> dict[int, dict]:
    """{timeline frame: marker} from an EDL's events and their |C: |M: |D: comments. Record times are read against
    the timeline's Starting Timecode when every event is at or after it, else from the first event's hour (an EDL
    from a timeline starting at 01:00:00:00 onto one starting at 0)."""
    rate = p.rate
    events = []                                       # [record frame, marker dict]
    for line in text.splitlines():
        e = EVENT.match(line)
        if e:
            events.append([starttc.frames_of(e.group(4), rate), {"frames": max(1, starttc.frames_of(e.group(5), rate)
                                                                              - starttc.frames_of(e.group(4), rate))}])
            continue
        if not events:
            continue
        c = COMMENT.search(line)
        if c:
            events[-1][1].update(color=FROM_RESOLVE.get(c.group(1), "pearl"), name=c.group(2),
                                 frames=max(1, int(c.group(3))))
        elif line.startswith("* ") and "|M:" not in line and not line.startswith("* FROM CLIP"):
            note = line[2:].strip()
            if note and not note.upper().startswith(("SOURCE FILE", "TO CLIP")):
                events[-1][1]["note"] = note
    if not events:
        raise EditError("That EDL has no events to read markers from.")
    first = min(f for f, _ in events)
    hour = max(1, round(rate)) * 3600
    base = p.start_tc if first >= p.start_tc and p.start_tc else first // hour * hour
    out = {}
    for f, m in events:
        if f - base >= 0:
            out[f - base] = markers.normal(m)
    return out


def import_into(p: Project, found: dict[int, dict]) -> int:
    """Adds the markers (one already on a frame is replaced); returns how many."""
    for frame, m in found.items():
        markers.add(p, frame, **m)
    return len(found)
