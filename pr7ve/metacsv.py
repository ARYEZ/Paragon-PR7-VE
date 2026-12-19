"""Resolve's File > Export > Metadata From > Media Pool Clips and File > Import > Metadata To > Media Pool: clip
metadata as a CSV file (UTF-8 with a BOM, CRLF, as Resolve writes it) with "File Name" and "Clip Directory" first
and a column per metadata field. Importing matches rows to the project's files by name and folder (by name alone when
the row has no folder or no file in that folder matches). No Qt."""
from __future__ import annotations

import csv
import io
import ntpath
import os

from . import metadata
from .project import EditError, Project

NAME, FOLDER = "File Name", "Clip Directory"
TRUE = {"1", "true", "yes", "y", "x", "on"}


def _folder(path: str) -> str:
    return os.path.dirname(path) if os.sep in path or "/" in path else ntpath.dirname(path)


def text(p: Project, ids) -> str:
    """The CSV text for the files `ids` (titles, captions, compound clips and timelines skipped)."""
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\r\n")
    w.writerow([NAME, FOLDER] + list(metadata.FIELDS.values()))
    count = 0
    for i in ids:
        m = p.media.get(i)
        if m is None or m.kind != "file":
            continue
        row = [os.path.basename(m.path), _folder(m.path)]
        for key in metadata.FIELDS:
            v = metadata.get(m, key)
            row.append(("Yes" if v else "") if key == "good_take" else v)
        w.writerow(row)
        count += 1
    if not count:
        raise EditError("Choose clips from files in the media pool first.")
    return "\ufeff" + out.getvalue()


def write(p: Project, ids, path) -> None:
    data = text(p, ids)
    part = str(path) + ".part"
    with open(part, "w", encoding="utf-8", newline="") as f:
        f.write(data)
    os.replace(part, path)


def _norm(folder: str) -> str:
    return os.path.normcase(os.path.normpath(folder.replace("\\", "/"))) if folder else ""


def parse(data: str) -> list[dict]:
    """The rows as {field key: value} plus "_name" / "_folder"; columns matched by Resolve's names, any case."""
    rows = list(csv.reader(io.StringIO(data.lstrip("\ufeff"))))
    if not rows:
        raise EditError("The file is empty.")
    head = [h.strip().casefold() for h in rows[0]]
    if NAME.casefold() not in head:
        raise EditError(f'The file has no "{NAME}" column, so its rows can\'t be matched to clips.')
    col = {key: head.index(label.casefold()) for key, label in metadata.FIELDS.items() if label.casefold() in head}
    name_i = head.index(NAME.casefold())
    folder_i = head.index(FOLDER.casefold()) if FOLDER.casefold() in head else None
    out = []
    for r in rows[1:]:
        if not any(x.strip() for x in r):
            continue
        cell = lambda i: r[i].strip() if i is not None and i < len(r) else ""   # noqa: E731
        row = {"_name": cell(name_i), "_folder": cell(folder_i)}
        for key, i in col.items():
            v = cell(i)
            row[key] = v.casefold() in TRUE if key == "good_take" else v
        out.append(row)
    return out


def apply(p: Project, rows: list[dict]) -> tuple[int, list[str]]:
    """Write each row's fields onto the files it matches; returns (clips changed, names no file matched). An empty
    cell clears that field (as Resolve's import does); a column that isn't there is left alone."""
    files = [m for m in p.media.values() if m.kind == "file"]
    changed, missing = 0, []
    for row in rows:
        named = [m for m in files if os.path.basename(m.path).casefold() == row["_name"].casefold()]
        exact = [m for m in named if row["_folder"] and _norm(_folder(m.path)) == _norm(row["_folder"])]
        hits = exact or named
        if not hits:
            missing.append(row["_name"])
            continue
        values = {k: v for k, v in row.items() if not k.startswith("_")}
        changed += metadata.set_values(p, [m.id for m in hits], values) if values else 0
    return changed, missing
