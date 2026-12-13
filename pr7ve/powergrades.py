"""Resolve's PowerGrade album (COLOR page Gallery): stills kept outside any project, so their grades can go on clips in
every project. No Qt, no MLT.

They live in <data>/powergrades.json (powerbins.data_dir: PR7VE_DATA in tests), never in the .pr7ve file or its Undo:
{"stills": [{"id" ("pg" + 12 hex), "label", "grade", "image" (base64 JPEG), "clip", "frame", "timeline"}]}, the same
shape as a project's gallery still. The file is read again on every look (another window or project may have changed
it) and written through a .part file then os.replace."""
from __future__ import annotations

import copy
import json
import os
import uuid
from pathlib import Path

from .powerbins import data_dir
from .project import EditError

FILE = "powergrades.json"
PREFIX = "pg"
KEYS = ("label", "grade", "image", "clip", "frame", "timeline")


def is_power(still_id) -> bool:
    return isinstance(still_id, str) and still_id.startswith(PREFIX) and len(still_id) == len(PREFIX) + 12


class Store:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else data_dir() / FILE

    def load(self) -> list[dict]:
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []                    # none yet, or unreadable: an empty album (never an error)
        return [s for s in (d.get("stills", []) if isinstance(d, dict) else [])
                if isinstance(s, dict) and is_power(s.get("id")) and isinstance(s.get("grade"), dict)]

    def save(self, stills: list[dict]):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        part = self.path.with_name(self.path.name + ".part")
        part.write_text(json.dumps({"stills": stills}), encoding="utf-8")
        os.replace(part, self.path)

    def find(self, still_id: str) -> dict:
        for s in self.load():
            if s["id"] == still_id:
                return s
        raise EditError("That still isn't in the PowerGrade album any more.")

    def add(self, still: dict) -> str:
        """A copy of a gallery still (its grade and picture) into the album; returns its new id."""
        stills = self.load()
        new = {k: copy.deepcopy(still.get(k)) for k in KEYS}
        new["id"] = PREFIX + uuid.uuid4().hex[:12]
        new["label"] = str(new.get("label") or "PowerGrade")
        stills.append(new)
        self.save(stills)
        return new["id"]

    def rename(self, still_id: str, label: str):
        label = " ".join(str(label).split())
        if not label:
            raise EditError("A still needs a label.")
        stills = self.load()
        for s in stills:
            if s["id"] == still_id:
                s["label"] = label
                return self.save(stills)
        raise EditError("That still isn't in the PowerGrade album any more.")

    def delete(self, still_id: str):
        stills = self.load()
        self.save([s for s in stills if s["id"] != still_id])
