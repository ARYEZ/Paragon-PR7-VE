"""The render queue kept with the project (Resolve keeps each project's render jobs), no Qt, no MLT.

A saved project's jobs that haven't rendered yet (waiting, failed, stopped; not Quick Exports) are written beside the
user's data (<data>/RenderQueue/<backups.key_for(project)>.json) when the project is saved, and come back as waiting
jobs when it's opened again. Each job keeps its own project snapshot, as a queued job always does, so later edits
don't change what it renders. Never in the project file or Undo."""
from __future__ import annotations

import dataclasses
import json
import os
from pathlib import Path

from . import backups, deliver, powerbins

KEPT = ("waiting", "failed", "stopped")
VERSION = 1


def folder() -> Path:
    return powerbins.data_dir() / "RenderQueue"


def file_for(project_path) -> Path:
    return folder() / (backups.key_for(project_path, "") + ".json")


def dump(jobs) -> list[dict]:
    out = []
    for j in jobs:
        if j.state not in KEPT or j.quick:
            continue
        out.append({"settings": dataclasses.asdict(j.settings), "project": j.project, "first": j.first,
                    "last": j.last, "title": j.title, "detail": j.detail})
    return out


def _settings(d: dict) -> deliver.Settings:
    names = {f.name: f for f in dataclasses.fields(deliver.Settings)}
    s = deliver.Settings()
    for k, v in d.items():
        if k in names:
            default = getattr(s, k)
            setattr(s, k, tuple(v) if isinstance(default, tuple) and isinstance(v, list) else v)
    return s


def restore(items: list) -> list[deliver.Job]:
    """Jobs from `dump`'s list; broken entries are left out."""
    out = []
    for d in items if isinstance(items, list) else ():
        try:
            out.append(deliver.Job(_settings(d["settings"]), d["project"], int(d["first"]), int(d["last"]),
                                   str(d.get("title", "")), str(d.get("detail", ""))))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def save(project_path, jobs) -> Path | None:
    """Writes the project's unrendered jobs (.part + os.replace), or removes its file when there are none."""
    path = file_for(project_path)
    items = dump(jobs)
    if not items:
        path.unlink(missing_ok=True)
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + f".{os.getpid()}.part")
    part.write_text(json.dumps({"version": VERSION, "jobs": items}), encoding="utf-8")
    os.replace(part, path)
    return path


def load(project_path) -> list[deliver.Job]:
    try:
        d = json.loads(file_for(project_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return restore(d.get("jobs", [])) if isinstance(d, dict) else []
