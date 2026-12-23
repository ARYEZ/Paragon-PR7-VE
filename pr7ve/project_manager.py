"""Resolve's Project Manager window (File > Project Manager…, Shift+1): the projects in the Project Manager's folder
(projects.py) with their details; NEW PROJECT, OPEN, RENAME, DUPLICATE, DELETE and the folder. Every question goes
through the window's `_ask` (tests answer them)."""
from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton,
                               QVBoxLayout)

from . import projects, recent, settings
from .project import EditError


def default_folder() -> str:
    return str(Path.home() / "Documents" / "PR7-VE Projects")


def folder() -> str:
    return settings.get("projects_folder", "") or default_folder()


NOTE_LONGEST = 120                  # the notes' first line shown under the details

class ProjectManager(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Project Manager")
        self.resize(760, 520)
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        self.where = QLabel()
        self.where.setObjectName("dim")
        top.addWidget(self.where, 1)
        self.folder_key = QPushButton("FOLDER…")
        self.folder_key.clicked.connect(self.choose_folder)
        top.addWidget(self.folder_key)
        lay.addLayout(top)
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda _i: self.open_selected())
        self.list.currentRowChanged.connect(lambda _r: self._sync())
        lay.addWidget(self.list, 1)
        self.details = QLabel()
        self.details.setObjectName("dim")
        lay.addWidget(self.details)
        keys = QHBoxLayout()
        self.keys = {}
        for name, slot in (("NEW PROJECT", self.new_project), ("OPEN", self.open_selected),
                           ("RENAME", self.rename_selected), ("DUPLICATE", self.duplicate_selected),
                           ("DELETE", self.delete_selected)):
            b = QPushButton(name)
            b.clicked.connect(slot)
            keys.addWidget(b)
            self.keys[name] = b
        keys.addStretch(1)
        close = QPushButton("CLOSE")
        close.clicked.connect(self.reject)
        keys.addWidget(close)
        lay.addLayout(keys)
        self.entries: list[projects.Entry] = []
        self.refresh()

    # ------------------------------------------------------------------ the list
    def refresh(self, select: str | None = None):
        self.where.setText(f"PROJECTS IN {folder()}")
        self.entries = projects.listing(folder(), settings.get_list("recent_projects"))
        self.list.clear()
        current = str(self.win.path) if self.win.path else ""
        for e in self.entries:
            text = e.name + ("   ·   OPEN" if current and Path(current) == Path(e.path) else "") + \
                ("   ·   ELSEWHERE" if e.elsewhere else "")
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, e.path)
            item.setToolTip(e.path)
            self.list.addItem(item)
        row = next((i for i, e in enumerate(self.entries) if select and Path(e.path) == Path(select)), 0)
        if self.entries:
            self.list.setCurrentRow(row)
        self._sync()

    def selected(self) -> projects.Entry | None:
        row = self.list.currentRow()
        return self.entries[row] if 0 <= row < len(self.entries) else None

    def _sync(self):
        e = self.selected()
        for name in ("OPEN", "RENAME", "DUPLICATE", "DELETE"):
            self.keys[name].setEnabled(e is not None)
        if e is None:
            self.details.setText("NO PROJECTS HERE YET. NEW PROJECT MAKES ONE.")
        elif e.broken:
            self.details.setText(f"CAN'T BE READ: {e.broken}")
        else:
            when = time.strftime("%Y-%m-%d %H:%M", time.localtime(e.modified))
            self.details.setText(f"{e.timelines} TIMELINE{'S' if e.timelines != 1 else ''}   ·   {e.clips} CLIP"
                                 f"{'S' if e.clips != 1 else ''}   ·   {e.length}   ·   CHANGED {when}"
                                 + ("\n" + e.notes.splitlines()[0][:NOTE_LONGEST] if e.notes.strip() else ""))
            self.details.setToolTip(e.notes)

    def _is_open(self, e) -> bool:
        return bool(self.win.path) and Path(self.win.path) == Path(e.path)

    # ------------------------------------------------------------------ actions
    def new_project(self):
        name = self.win._ask("project_name", projects.free_name(folder()))
        if not name:
            return
        try:
            path = projects.create(folder(), name, self.win.project)
        except (EditError, OSError) as x:
            self.win._say("warning", str(x))
            return
        self.refresh(str(path))
        if self.win.open_project(str(path)) is not False and self.win.path and Path(self.win.path) == path:
            self.accept()

    def open_selected(self):
        e = self.selected()
        if e is None:
            return
        if self._is_open(e):
            self.accept()
            return
        self.win.open_project(e.path)
        if self.win.path and Path(self.win.path) == Path(e.path):
            self.accept()

    def rename_selected(self):
        e = self.selected()
        if e is None:
            return
        name = self.win._ask("project_name", e.name)
        if not name or name.strip() == e.name:
            return
        was_open = self._is_open(e)
        try:
            new = projects.rename(e.path, name)
        except (EditError, OSError) as x:
            self.win._say("warning", str(x))
            return
        paths = recent.remove(settings.get_list("recent_projects"), e.path)
        settings.set("recent_projects", recent.add(paths, str(new)) if was_open or len(paths) < len(
            settings.get_list("recent_projects")) else paths)
        if was_open:
            self.win.path = Path(new)
            self.win._sync()
        self.refresh(str(new))

    def duplicate_selected(self):
        e = self.selected()
        if e is None:
            return
        if self._is_open(e) and self.win.modified:
            self.win._say("info", "The copy is the project as last saved; your unsaved changes stay in this one.")
        try:
            new = projects.duplicate(e.path)
        except OSError as x:
            self.win._say("warning", str(x))
            return
        self.refresh(str(new))

    def delete_selected(self):
        e = self.selected()
        if e is None:
            return
        if self._is_open(e):
            self.win._say("warning", f"{e.name} is open. Open or start another project first, then delete it.")
            return
        if not self.win._ask("delete_project", e.name):
            return
        try:
            projects.delete(e.path, projects.send_to_trash)
        except EditError as x:
            self.win._say("warning", str(x))
            return
        settings.set("recent_projects", recent.remove(settings.get_list("recent_projects"), e.path))
        self.refresh()

    def choose_folder(self):
        chosen = self.win._ask("projects_folder", folder())
        if chosen:
            settings.set("projects_folder", str(chosen))
            self.refresh()
