"""Resolve's Relink Media and Media Management (copy / move), for a project's files.

**Relink**: media whose file isn't where the project expects it is *offline* (`offline`). `find_in(folder, media)`
searches a folder and every folder under it for the same file names (case doesn't matter: Windows doesn't care) and,
when one name is found more than once, prefers the copy whose size matches the old file... which is gone, so it
prefers the path that ends with the most of the old path's folders (".../Day 2/A001.mov" beats ".../Day 1/A001.mov"
for a clip that was in "Day 2"). `relink(p, found)` points the media at the new paths; a file whose picture size
differs is still linked (Resolve warns but links), the window says so.

**Media Management** (`plan` / `run`): copy or move the project's files into one folder. "Used" = only the files a
timeline, compound clip or stored timeline uses (`used_ids`); "all" = every file in the pool. Names that clash in the
target get " (2)", " (3)" ... ; a file already in the target is left alone. Copies go through `<name>.part` then
os.replace (never half a file under the real name), in 4 MB pieces with progress and a stop check; a move on the same
drive is a rename. The window then points the project's media at the new files (`relink`).
No Qt, no MLT."""
from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

from .project import EditError, Project

CHUNK = 4 * 1024 * 1024


def offline(p: Project) -> list:
    """The pool's files that aren't on disk (titles, compound clips and timelines have no file)."""
    return [m for m in p.files() if not Path(m.path).exists()]


def _parts(path: str) -> list[str]:
    """A path's folder and file names, lower case, from either kind of separator (a project made on Windows can be
    relinked anywhere)."""
    return [x.casefold() for x in PureWindowsPath(path.replace("/", "\\")).parts if x not in ("\\", "/")]


def find_in(folder, media, limit: int = 200_000) -> dict:
    """{media id: new path} for the media found under `folder` by file name. `limit` stops a walk of a whole drive
    from running for ever (Resolve asks for a folder, not a disk)."""
    wanted: dict[str, list] = {}
    for m in media:
        wanted.setdefault(Path(m.path.replace("\\", "/")).name.casefold(), []).append(m)
    seen: dict[str, list[str]] = {}
    n = 0
    for root, dirs, files in os.walk(folder):
        dirs.sort()
        for f in sorted(files):
            n += 1
            key = f.casefold()
            if key in wanted:
                seen.setdefault(key, []).append(os.path.join(root, f))
        if n > limit:
            break
    found = {}
    for key, ms in wanted.items():
        paths = seen.get(key)
        if not paths:
            continue
        for m in ms:
            old = _parts(m.path)

            def tail(p, old=old):            # how many trailing names the candidate shares with the old path
                new = _parts(p)
                k = 0
                while k < min(len(old), len(new)) and old[-1 - k] == new[-1 - k]:
                    k += 1
                return k
            found[m.id] = max(paths, key=lambda p: (tail(p), -len(p)))
    return found


def relink(p: Project, found: dict) -> list[str]:
    """Point media at their new files; returns the names relinked."""
    done = []
    for mid, path in found.items():
        m = p.media.get(mid)
        if m is None or m.kind != "file":
            continue
        if m.name == Path(m.path.replace("\\", "/")).name:   # still the file's name: follow it (a name the user
            m.name = Path(path).name                           # gave the clip in the pool stays)
        m.path = str(path)
        done.append(m.name)
    return done


def used_ids(p: Project) -> set:
    """Media used anywhere: the open timeline, stored timelines and compound insides, the timelines waiting while a
    compound clip is open. A compound or timeline counts its inside's files too."""
    d = p.to_dict()
    tracks = list(d["tracks"])
    for c in list(d.get("compounds", {}).values()) + list(d.get("stack", [])):
        tracks += c.get("tracks", [])
    return {c["media"] for t in tracks for c in t["clips"]}


@dataclass
class Step:
    media_id: str
    source: Path
    target: Path
    size: int


def _free(target: Path, taken: set) -> Path:
    stem, ext, n = target.stem, target.suffix, 2
    t = target
    while t.exists() or str(t).casefold() in taken:
        t = target.with_name(f"{stem} ({n}){ext}")
        n += 1
    return t


def plan(p: Project, dest, used_only: bool = True) -> list[Step]:
    """What copying / moving into `dest` will do, one Step per file (EditError when a file needed is offline)."""
    dest = Path(dest)
    ids = used_ids(p) if used_only else {m.id for m in p.files()}
    files = [m for m in p.files() if m.id in ids]
    gone = [m.name for m in files if not Path(m.path).exists()]
    if gone:
        raise EditError("These files are offline; relink them first:\n" + "\n".join(gone))
    steps, taken = [], set()
    for m in sorted(files, key=lambda m: m.name.casefold()):
        src = Path(m.path)
        if src.parent.resolve() == dest.resolve():
            continue                                  # already there
        t = _free(dest / src.name, taken)
        taken.add(str(t).casefold())
        steps.append(Step(m.id, src, t, src.stat().st_size))
    return steps


def _copy(src: Path, target: Path, progress, stop) -> bool:
    part = target.with_name(target.name + ".part")
    try:
        with open(src, "rb") as a, open(part, "wb") as b:
            while True:
                if stop is not None and stop():
                    raise InterruptedError
                buf = a.read(CHUNK)
                if not buf:
                    break
                b.write(buf)
                if progress is not None:
                    progress(len(buf))
        shutil.copystat(src, part)
        os.replace(part, target)
        return True
    except InterruptedError:
        part.unlink(missing_ok=True)
        return False
    except BaseException:
        part.unlink(missing_ok=True)
        raise


def run(steps: list[Step], move: bool = False, progress=None, stop=None) -> dict:
    """Copy (or move) the files; `progress(done_bytes, total_bytes)`; stops between pieces when `stop()` says so.
    Returns {media id: new path} for the files done (the window relinks them, even after a stop)."""
    Path(steps[0].target.parent if steps else ".").mkdir(parents=True, exist_ok=True)
    total = sum(s.size for s in steps) or 1
    done_bytes = [0]

    def tick(n):
        done_bytes[0] += n
        if progress is not None:
            progress(done_bytes[0], total)
    out = {}
    for s in steps:
        if stop is not None and stop():
            break
        if move:
            try:
                os.rename(s.source, s.target)          # same drive: instant
                tick(s.size)
                out[s.media_id] = str(s.target)
                continue
            except OSError:
                pass                                   # another drive: copy, then delete the original
        if not _copy(s.source, s.target, tick, stop):
            break
        if move:
            try:
                s.source.unlink()
            except OSError:
                pass                                   # the copy is used; the original stays (said by the window)
        out[s.media_id] = str(s.target)
    return out

