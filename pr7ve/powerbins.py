"""Resolve's Power Bins: bins kept outside any project, so the media in them is there in every project.

They live in <data>/powerbins.json (<data> = PR7VE_DATA in tests, else %APPDATA%\\Paragon\\PR7-VE), not in the .pr7ve
file: {"bins": [{"name", "items": [{"path", "name", "frames", "rate", "width", "height", "video", "audio", "still"}]}]}.
An item remembers what the engine read from the file (its length at the rate of the project it came from), so the pool
can show it without reading the file again. Using one (double-click, drag) imports the file into the project like File >
Import, unless the project has that file already; the length is then read again at the project's rate.

The file is read again on every look (`Store.load`): another PR7-VE window, or another project open later, may have
changed it. Writes go to a temporary file first, then os.replace (a power bin is never half written).
No Qt, no MLT."""

import hashlib
import json
import os
from pathlib import Path

from .project import Media, EditError

FILE = "powerbins.json"
PREFIX = "power:"                  # a power bin item's media id in the pool: PREFIX + a hash of its path
FIELDS = ("frames", "rate", "width", "height", "video", "audio", "still")


def data_dir() -> Path:
    env = os.environ.get("PR7VE_DATA")
    if env:
        return Path(env)
    base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    return base / "Paragon" / "PR7-VE"


def item_id(path: str) -> str:
    """The same file has the same id in every power bin and every time (thumbnails are cached by id)."""
    return PREFIX + hashlib.sha1(os.path.normcase(str(path)).encode("utf-8")).hexdigest()[:16]


def is_power(media_id: str) -> bool:
    return media_id.startswith(PREFIX)


def same_file(a: str, b: str) -> bool:
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


class Store:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else data_dir() / FILE

    # ------------------------------------------------------------------ the file
    def load(self) -> list[dict]:
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []                         # none yet, or unreadable: no power bins (never an error at start-up)
        out = []
        for b in d.get("bins", []) if isinstance(d, dict) else []:
            if isinstance(b, dict) and isinstance(b.get("name"), str) and b["name"].strip():
                items = [i for i in b.get("items", []) if isinstance(i, dict) and isinstance(i.get("path"), str)]
                out.append({"name": b["name"], "items": items})
        return out

    def save(self, bins: list[dict]):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        part = self.path.with_name(self.path.name + ".part")
        part.write_text(json.dumps({"bins": bins}, indent=1), encoding="utf-8")
        os.replace(part, self.path)

    # ------------------------------------------------------------------ bins
    def names(self) -> list[str]:
        return [b["name"] for b in self.load()]

    def find(self, name: str) -> dict | None:
        return next((b for b in self.load() if b["name"] == name), None)

    def _check_name(self, bins, name: str, old: str | None = None) -> str:
        name = (name or "").strip()
        if not name:
            raise EditError("A power bin needs a name.")
        if any(b["name"].casefold() == name.casefold() and b["name"] != old for b in bins):
            raise EditError(f"There is a power bin called {name} already.")
        return name

    def new(self, name: str) -> str:
        bins = self.load()
        name = self._check_name(bins, name)
        bins.append({"name": name, "items": []})
        self.save(bins)
        return name

    def rename(self, old: str, new: str) -> str:
        bins = self.load()
        b = next((b for b in bins if b["name"] == old), None)
        if b is None:
            raise EditError(f"There is no power bin called {old}.")
        b["name"] = self._check_name(bins, new, old)
        self.save(bins)
        return b["name"]

    def delete(self, name: str):
        """The bin goes; the files it listed stay where they are (and in every project that imported them)."""
        bins = self.load()
        left = [b for b in bins if b["name"] != name]
        if len(left) == len(bins):
            raise EditError(f"There is no power bin called {name}.")
        self.save(left)

    def new_name(self) -> str:
        names = {n.casefold() for n in self.names()}
        n = 1
        while f"power bin {n}" in names:
            n += 1
        return f"Power Bin {n}"

    # ------------------------------------------------------------------ items
    def add(self, name: str, media: list[Media], rate: float) -> int:
        """Files from a project into a power bin (a file already in it isn't added twice); how many were added.
        Only files: a compound clip or a timeline belongs to its project."""
        bins = self.load()
        b = next((b for b in bins if b["name"] == name), None)
        if b is None:
            raise EditError(f"There is no power bin called {name}.")
        files = [m for m in media if m.kind == "file" and m.path]
        if not files:
            raise EditError("Only media files go into a power bin (not compound clips, timelines or titles).")
        added = 0
        for m in files:
            if any(same_file(i["path"], m.path) for i in b["items"]):
                continue
            b["items"].append({"path": m.path, "name": m.name, "frames": m.frames, "rate": rate, "width": m.width,
                               "height": m.height, "video": m.video, "audio": m.audio, "still": m.still})
            added += 1
        self.save(bins)
        return added

    def remove(self, name: str, ids: list[str]):
        """Items out of a power bin (by their pool ids); the files themselves stay."""
        bins = self.load()
        for b in bins:
            if b["name"] == name:
                b["items"] = [i for i in b["items"] if item_id(i["path"]) not in ids]
        self.save(bins)

    def items(self, name: str, rate: float) -> list[Media]:
        """A power bin's items as the pool shows them: Media with PREFIX ids, lengths at this project's rate."""
        b = self.find(name)
        if b is None:
            return []
        return [as_media(i, name, rate) for i in b["items"]]

    def item(self, media_id: str) -> dict | None:
        for b in self.load():
            for i in b["items"]:
                if item_id(i["path"]) == media_id:
                    return i
        return None


def as_media(i: dict, bin_name: str, rate: float) -> Media:
    frames = int(i.get("frames", 0))
    if not i.get("still") and i.get("rate"):
        frames = max(1, round(frames * rate / float(i["rate"])))      # read at another project's rate
    return Media(item_id(i["path"]), i["path"], i.get("name") or Path(i["path"]).name, frames,
                 int(i.get("width", 0)), int(i.get("height", 0)), bool(i.get("video", True)),
                 bool(i.get("audio", False)), bool(i.get("still", False)), bin_name)


def in_project(project, path: str) -> Media | None:
    """The project's own media for this file, when it was imported already."""
    return next((m for m in project.files() if same_file(m.path, path)), None)
