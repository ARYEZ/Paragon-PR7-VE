"""Resolve's Export / Restore Project Archive: the project with every file it uses, in one folder that can be moved.

Resolve writes a .dra folder holding the project and its media. PR7-VE's archive is a plain folder
"<name> Archive" holding:

- `<name>.pr7ve`: the project, its media pointed at the copies;
- `Media/`: every file the project uses (`media_manage.used_ids`, the files of used subclips too), copied through
  `media_manage.run` (".part" then os.replace, a stop check between pieces); names that clash get " (2)";
- `LUTs/`: every .cube a grade uses (a clip's node 01, its other nodes, gallery stills).

**Restoring** is opening that .pr7ve. Wherever the folder was moved, `relink_beside(p, project_path)` points any
media or LUT that isn't where the project says at `Media/<file name>` / `LUTs/<file name>` next to the project, so
a moved archive opens with everything online. `open_project` runs it for every project (a project saved beside a
Media folder gets the same help). No Qt, no MLT."""
from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path

from . import media_manage, subclips
from .media_manage import Step
from .project import EditError, Project

MEDIA = "Media"
LUTS = "LUTs"


def _name(path: str) -> str:
    """A file's name, whichever system wrote the path (Windows paths keep their backslashes in the file)."""
    return Path(str(path).replace("\\", "/")).name


def _walk(node, fn):
    """Call fn(dict) on every dict inside node (dicts and lists, any depth)."""
    if isinstance(node, dict):
        fn(node)
        for v in node.values():
            _walk(v, fn)
    elif isinstance(node, (list, tuple)):
        for v in node:
            _walk(v, fn)


def _grade_places(p: Project) -> list:
    """Everything that can hold a grade: clip props (open timeline), compound / timeline insides, the stack,
    gallery stills."""
    return [c.props for t in p.tracks for c in t.clips] + [p.compounds, p.stack, p.stills]


def luts_used(p: Project) -> list[str]:
    found = []

    def take(d):
        v = d.get("lut")
        if isinstance(v, str) and v and v not in found:
            found.append(v)
    for place in _grade_places(p):
        _walk(place, take)
    return found


def _set_luts(p: Project, mapping: dict) -> int:
    n = [0]

    def put(d):
        v = d.get("lut")
        if isinstance(v, str) and v in mapping:
            d["lut"] = mapping[v]
            n[0] += 1
    for place in _grade_places(p):
        _walk(place, put)
    return n[0]


@dataclass
class Plan:
    folder: Path                                    # the archive folder (made by `run`)
    project_file: Path
    media: list = field(default_factory=list)       # media_manage.Step
    luts: list = field(default_factory=list)        # Step with media_id = the LUT path in the project

    @property
    def size(self) -> int:
        return sum(s.size for s in self.media + self.luts)


def folder_name(name: str) -> str:
    return f"{name or 'Untitled'} Archive"


def plan(p: Project, parent, name: str) -> Plan:
    """What archiving into `parent / "<name> Archive"` will copy. EditError when a needed file or LUT is offline or
    the folder is already there (an archive is never written over another)."""
    folder = Path(parent) / folder_name(name)
    if folder.exists():
        raise EditError(f"{folder.name} is already in that folder; choose another folder.")
    ids = media_manage.used_ids(p)
    for mid in list(ids):                           # a used subclip needs its file
        m = p.media.get(mid)
        if m is not None and subclips.is_subclip(m):
            ids.add(m.parent)
    files = sorted((m for m in p.files() if m.id in ids), key=lambda m: m.name.casefold())
    gone = [m.name for m in files if not Path(m.path).exists()]
    luts = luts_used(p)
    gone += [_name(x) for x in luts if not Path(x).is_file()]
    if gone:
        raise EditError("These files are offline; relink them first:\n" + "\n".join(gone))
    out = Plan(folder, folder / f"{name or 'Untitled'}.pr7ve")
    taken = set()
    for m in files:
        t = media_manage._free(folder / MEDIA / Path(m.path).name, taken)
        taken.add(str(t).casefold())
        out.media.append(Step(m.id, Path(m.path), t, Path(m.path).stat().st_size))
    for x in luts:
        t = media_manage._free(folder / LUTS / Path(x).name, taken)
        taken.add(str(t).casefold())
        out.luts.append(Step(x, Path(x), t, Path(x).stat().st_size))
    return out


def run(p: Project, pl: Plan, progress=None, stop=None) -> Path | None:
    """Copy the files and write the project copy; the open project is left as it is. Returns the archived project's
    path, or None when stopped (the half-made archive folder is removed)."""
    (pl.folder / MEDIA).mkdir(parents=True)
    if pl.luts:
        (pl.folder / LUTS).mkdir()
    total = pl.size or 1
    base = [0]

    def tick(done, _total):
        if progress is not None:
            progress(base[0] + done, total)
    try:
        done = media_manage.run(pl.media, False, tick, stop)
        base[0] = sum(s.size for s in pl.media)
        luts = media_manage.run(pl.luts, False, tick, stop) if pl.luts else {}
        if len(done) < len(pl.media) or len(luts) < len(pl.luts):
            shutil.rmtree(pl.folder, ignore_errors=True)
            return None
        copy = Project.from_dict(p.to_dict())
        media_manage.relink(copy, done)
        for m in copy.media.values():
            if subclips.is_subclip(m) and m.parent in done:
                m.path = str(done[m.parent])
        _set_luts(copy, luts)
        copy.save(pl.project_file)
    except BaseException:
        shutil.rmtree(pl.folder, ignore_errors=True)
        raise
    return pl.project_file


def relink_beside(p: Project, project_path) -> tuple[dict, int]:
    """Offline media / LUTs found in Media / LUTs next to the project. Returns ({media id: path} for the window's
    `_repath` (or `media_manage.relink`), LUTs relinked). The LUTs are changed in `p` here."""
    folder = Path(project_path).parent
    found = {}
    for m in p.files():
        if Path(m.path).exists():
            continue
        c = folder / MEDIA / _name(m.path)
        if c.is_file():
            found[m.id] = str(c)
    mapping = {}
    for x in luts_used(p):
        if Path(x).is_file():
            continue
        c = folder / LUTS / _name(x)
        if c.is_file():
            mapping[x] = str(c)
    return found, (_set_luts(p, mapping) if mapping else 0)
