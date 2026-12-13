"""Resolve's Clone Tool (Media page): copy a camera card or folder to one or more drives at once and check every copy
against the original by checksum, so the card can be wiped knowing the footage is safe. No Qt, no MLT.

`plan(source, destinations)` -> `Plan`: the files under the source (relative paths kept) and, per destination, the
folder they go in (<destination>/<source folder's name>, as Resolve's clone does). `run(plan, progress, stop)` reads
each file once, writes every destination from the same pieces (through "<name>.part", then os.replace) and hashes
the original as it goes (MD5, Resolve's default); then each copy is read back and hashed. Nothing is ever deleted
from the source. A stop between pieces leaves no .part file behind."""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field
from pathlib import Path

from .project import EditError

CHUNK = 4 * 1024 * 1024


@dataclass
class Plan:
    source: Path
    files: list[Path]                      # relative to source
    targets: list[Path]                    # one folder per destination
    size: int


@dataclass
class Result:
    copied: int = 0
    verified: int = 0
    mismatched: list[str] = field(default_factory=list)
    stopped: bool = False

    @property
    def ok(self) -> bool:
        return not self.stopped and not self.mismatched and self.verified == self.copied


def _inside(a: Path, b: Path) -> bool:
    """Whether a is b or inside it."""
    try:
        a.relative_to(b)
        return True
    except ValueError:
        return False


def plan(source, destinations) -> Plan:
    src = Path(source).resolve()
    if not src.is_dir():
        raise EditError("Choose a folder or card to clone.")
    dests = []
    for d in destinations:
        d = Path(d).resolve()
        if d in dests:
            continue
        if _inside(d, src):
            raise EditError(f"{d} is inside the folder being cloned: choose a destination outside it.")
        if not d.is_dir():
            raise EditError(f"{d} isn't a folder that can be written to.")
        dests.append(d)
    if not dests:
        raise EditError("Choose at least one destination.")
    files = sorted(p.relative_to(src) for p in src.rglob("*") if p.is_file() and not p.is_symlink())
    if not files:
        raise EditError(f"{src.name} has no files to clone.")
    return Plan(src, files, [d / src.name for d in dests], sum((src / f).stat().st_size for f in files))


def md5(path, stop=None, tick=None) -> str | None:
    h = hashlib.md5()
    with open(path, "rb") as fh:
        while True:
            if stop is not None and stop():
                return None
            piece = fh.read(CHUNK)
            if not piece:
                return h.hexdigest()
            h.update(piece)
            if tick:
                tick(len(piece))


def run(pl: Plan, progress=None, stop=None) -> Result:
    """Copies, then verifies; progress(done, total) counts the bytes read (copying once, checking once per copy)."""
    total = pl.size * (1 + len(pl.targets)) or 1
    done = [0]

    def tick(n):
        done[0] += n
        if progress is not None:
            progress(done[0], total)

    res = Result()
    sums: dict[Path, str] = {}
    for rel in pl.files:
        if stop is not None and stop():
            res.stopped = True
            return res
        outs = []
        parts = []
        try:
            for t in pl.targets:
                (t / rel).parent.mkdir(parents=True, exist_ok=True)
                part = (t / rel).with_name((t / rel).name + ".part")
                parts.append(part)
                outs.append(open(part, "wb"))
            h = hashlib.md5()
            with open(pl.source / rel, "rb") as fh:
                while True:
                    if stop is not None and stop():
                        res.stopped = True
                        break
                    piece = fh.read(CHUNK)
                    if not piece:
                        break
                    h.update(piece)
                    for o in outs:
                        o.write(piece)
                    tick(len(piece))
        finally:
            for o in outs:
                o.close()
        if res.stopped:
            for part in parts:
                part.unlink(missing_ok=True)
            return res
        for t, part in zip(pl.targets, parts):
            os.replace(part, t / rel)
        sums[rel] = h.hexdigest()
        res.copied += 1
    res.copied = len(pl.files)
    for rel in pl.files:
        good = True
        for t in pl.targets:
            got = md5(t / rel, stop, tick)
            if got is None:
                res.stopped = True
                return res
            if got != sums[rel]:
                good = False
                res.mismatched.append(str(t / rel))
        if good:
            res.verified += 1
    return res


def report(pl: Plan, res: Result) -> str:
    if res.stopped:
        return "The clone was stopped: the copies made so far are whole files, but not everything was cloned."
    where = len(pl.targets)
    if res.ok:
        return (f"Cloned {len(pl.files)} files of {pl.source.name} to {where} "
                f"destination{'s' if where != 1 else ''}; every copy matches the original (MD5).")
    return (f"{len(res.mismatched)} cop{'ies' if len(res.mismatched) != 1 else 'y'} didn't match the original: "
            + "; ".join(res.mismatched[:5]) + ". Don't wipe the card: clone it again.")
