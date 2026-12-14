"""Resolve's Sound Library (Fairlight), no Qt, no MLT: folders of sound files you add once, indexed, then searched by
name. It lives in <data>/soundlibrary.json (powerbins.data_dir: PR7VE_DATA in tests), outside every project: the same
library in each one, as Resolve's database of sound effects. A sound is previewed in the source viewer and imported
only when it's edited in or added to the media pool (MEDIA STORAGE's ids)."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from . import storage
from .powerbins import data_dir

FILE = "soundlibrary.json"
LIMIT = 500                        # results shown at once (a search narrows it)


def words_of(name: str) -> str:
    """A file name as searchable words: separators to spaces, without case ("Door_Slam-02.wav" -> "door slam 02
    wav")."""
    return " ".join(re.split(r"[\s_\-.,()\[\]]+", name.casefold())).strip()


class Library:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else data_dir() / FILE
        self.folders: list[str] = []
        self.sounds: list[dict] = []           # {path, name, folder (the library it came from), size}
        self.load()

    # ------------------------------------------------------------------ the file
    def load(self):
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            d = {}
        self.folders = [f for f in d.get("folders", []) if isinstance(f, str)] if isinstance(d, dict) else []
        self.sounds = [s for s in d.get("sounds", []) if isinstance(s, dict) and isinstance(s.get("path"), str)] \
            if isinstance(d, dict) else []

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        part = self.path.with_name(self.path.name + ".part")
        part.write_text(json.dumps({"folders": self.folders, "sounds": self.sounds}, indent=1), encoding="utf-8")
        os.replace(part, self.path)

    # ------------------------------------------------------------------ libraries
    @staticmethod
    def scan(folder: str) -> list[dict]:
        """Every sound file under a folder (sub folders too; hidden ones left out), natural order. OSError when the
        folder can't be read."""
        if not os.path.isdir(folder):
            raise OSError(f"{folder} isn't a folder")
        out = []
        for root, dirs, files in os.walk(folder):
            dirs[:] = sorted((d for d in dirs if not d.startswith(".")), key=storage.natural)
            for f in sorted(files, key=storage.natural):
                if f.startswith(".") or storage.kind_of(f) != "audio":
                    continue
                p = os.path.join(root, f)
                try:
                    size = os.path.getsize(p)
                except OSError:
                    continue
                out.append({"path": p, "name": f, "folder": folder, "size": size})
        return out

    def same(self, a: str, b: str) -> bool:
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))

    def add_folder(self, folder: str) -> int:
        """Index a folder (again, if it's there already); returns how many sounds it holds."""
        found = self.scan(folder)
        self.folders = [f for f in self.folders if not self.same(f, folder)] + [folder]
        self.sounds = [s for s in self.sounds if not self.same(s["folder"], folder)] + found
        self.save()
        return len(found)

    def remove_folder(self, folder: str) -> bool:
        """Forget a library (its files stay where they are)."""
        if not any(self.same(f, folder) for f in self.folders):
            return False
        self.folders = [f for f in self.folders if not self.same(f, folder)]
        self.sounds = [s for s in self.sounds if not self.same(s["folder"], folder)]
        self.save()
        return True

    def rescan(self) -> int:
        """Every library indexed again (files added or removed since); one that can't be read now keeps its list."""
        total = 0
        for folder in list(self.folders):
            try:
                found = self.scan(folder)
            except OSError:
                total += sum(1 for s in self.sounds if self.same(s["folder"], folder))
                continue
            self.sounds = [s for s in self.sounds if not self.same(s["folder"], folder)] + found
            total += len(found)
        self.save()
        return total

    # ------------------------------------------------------------------ search
    def search(self, text: str = "", folder: str | None = None, limit: int = LIMIT) -> list[dict]:
        """Sounds whose name holds every word typed (in any order), from one library or all, natural order."""
        words = words_of(text).split()
        out = []
        for s in self.sounds:
            if folder and not self.same(s["folder"], folder):
                continue
            name = words_of(s["name"])
            if all(w in name for w in words):
                out.append(s)
        out.sort(key=lambda s: storage.natural(s["name"]))
        return out[:limit]
