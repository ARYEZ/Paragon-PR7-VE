"""Recent projects (Resolve's Project Manager shows the projects worked on), no Qt: the `recent_projects` setting is a
list of .pr7ve paths, newest first, LIMIT long; the same file is kept once (Windows' case-blind names compared as
Windows compares them)."""
import os

LIMIT = 10


def _same(a: str, b: str) -> bool:
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def add(paths: list, path) -> list:
    """The list with `path` first (moved there when it was already in it)."""
    path = str(path)
    return ([path] + [p for p in paths if isinstance(p, str) and p and not _same(p, path)])[:LIMIT]


def remove(paths: list, path) -> list:
    return [p for p in paths if isinstance(p, str) and p and not _same(p, str(path))]


def shown(paths: list) -> list[tuple[str, str, str, bool]]:
    """[(path, name, folder, exists)] for the File menu: a missing file is listed, greyed."""
    out = []
    for p in paths:
        if not isinstance(p, str) or not p:
            continue
        name = os.path.splitext(os.path.basename(p))[0]
        out.append((p, name, os.path.dirname(p), os.path.isfile(p)))
    return out
