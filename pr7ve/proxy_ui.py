"""Proxies in the window (Resolve's): the media pool's Generate / Link / Unlink / Delete Proxy Media, the Playback
menu's Proxy Handling, Proxy Settings, the queue's news, and which media the viewer plays from a proxy.

`ProxyManager` belongs to the MainWindow; proxies.py does the work. Questions go through the window's `_ask`
(tests: `answers`), links are kept out of Undo (project.History keeps them) and mark the project changed.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QRadioButton, QVBoxLayout)

from . import edits, metadata, powerbins, proxies, settings, transcripts


def options() -> dict:
    """The proxy settings: format, size ("auto" ...), folder ("" = a Proxy folder beside the media)."""
    fmt = settings.get("proxy_format", proxies.DEFAULT_FORMAT)
    size = settings.get("proxy_size", "auto")
    return {"format": fmt if fmt in proxies.FORMATS else proxies.DEFAULT_FORMAT,
            "size": size if size in proxies.SIZES else "auto",
            "folder": settings.get("proxy_folder", "")}


class _Bridge(QObject):
    news = Signal(object)          # (job, its state then, frames done then) from the proxy thread


class ProxyManager(QObject):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.queue = proxies.Queue()
        self.bridge = _Bridge()
        self.bridge.news.connect(self._news, Qt.ConnectionType.QueuedConnection)
        # the state travels with the news: the job object may have moved on by the time the GUI reads it
        self.queue.changed = lambda job: self.bridge.news.emit((job, job and job.state, job and job.done))

    # ------------------------------------------------------------------ handling
    @property
    def mode(self) -> str:
        m = settings.get("proxy_handling", proxies.DEFAULT_MODE)
        return m if m in proxies.MODES else proxies.DEFAULT_MODE

    def set_mode(self, mode: str):
        settings.set("proxy_handling", mode)
        for k, a in self.win.proxy_acts.items():
            a.setChecked(k == mode)
        self.win._rebuild()

    def in_use(self) -> dict:
        return proxies.chosen(self.win.project, self.mode)

    def auto_link(self) -> list:
        """Link the proxies already in the usual places (on import and on opening: Resolve does it by itself)."""
        return proxies.link_found(self.win.engine, self.win.project, options()["folder"])

    # ------------------------------------------------------------------ what the window shows
    def pool_state(self, media) -> tuple[str, float]:
        j = self.queue.job_for(media.id)
        st = proxies.state(media, self.queue)
        return st, (j.fraction if j is not None and st in ("making", "waiting") else 0.0)

    def status(self) -> str:
        busy = self.queue.busy()
        if not busy:
            return ""
        making = next((j for j in busy if j.state == "making"), None)
        n = len([j for j in self.queue.jobs if j.state in ("waiting", "making", "done")])
        done = n - len(busy)
        text = f"GENERATING PROXIES {done + 1} OF {n}"
        if making is not None:
            text += f" · {int(round(making.fraction * 100))} %"
        return text

    def viewer_note(self, frame: int) -> str:
        """"PROXY · 960 × 540" when the picture at `frame` (the top visible video clip there) plays from a proxy."""
        used = self.in_use()
        if not used:
            return ""
        p = self.win.project
        for t in reversed(p.video_tracks()):
            if t.hidden:
                continue
            for c in t.clips:
                if c.start <= frame < c.start + c.frames and c.media in used:
                    w, h = self.size_of(c.media)
                    return f"PROXY · {w} × {h}" if w else "PROXY"
                if c.start <= frame < c.start + c.frames:
                    return ""
        return ""

    def size_of(self, media_id: str) -> tuple[int, int]:
        """The linked proxy's frame size (read once per file)."""
        m = self.win.project.media.get(media_id)
        if m is None or not m.proxy:
            return 0, 0
        cache = getattr(self, "_sizes", None)
        if cache is None:
            cache = self._sizes = {}
        if m.proxy not in cache:
            from .build import probe
            try:
                info = probe(self.win.engine, m.proxy)
                cache[m.proxy] = (info["width"], info["height"])
            except OSError:
                cache[m.proxy] = (0, 0)
        return cache[m.proxy]

    # ------------------------------------------------------------------ actions
    def generate(self, media_ids: list[str]) -> int:
        """Generate Proxy Media for these media (moving pictures only); the number queued."""
        p = self.win.project
        chosen = [p.media[i] for i in media_ids if i in p.media and proxies.usable(p.media[i])]
        if not chosen:
            self.win._say("info", "Proxies are made for video clips (not pictures, titles or sound).")
            return 0
        have = [m for m in chosen if m.proxy and Path(m.proxy).is_file()]
        if have and not self.win._ask("proxy_replace", [m.name for m in have]):
            chosen = [m for m in chosen if m not in have]
        o = options()
        n = 0
        for m in chosen:
            w, h = proxies.at_least(o["format"], *proxies.size_for(m.width or p.width, m.height or p.height,
                                                                    o["size"]))
            out = proxies.target(m.path, o["format"], o["folder"] or None)
            job = proxies.Job(m.id, m.name, m.path, str(out), w, h, tuple(p.fps), o["format"], m.audio,
                              frames=m.frames)
            n += self.queue.add(job)
        self.win.pool.view.viewport().update()
        self.win._sync()
        return n

    def link(self, media_id: str, path=None) -> bool:
        """Link Proxy Media: a file the user picks, if it matches the clip (its length in frames)."""
        m = self.win.project.media.get(media_id)
        if m is None or not proxies.usable(m):
            return False
        path = path or self.win._ask("proxy_file", m)
        if not path:
            return False
        if not proxies.fits(self.win.engine, path, m.frames):
            self.win._say("warning", f"{Path(path).name} doesn't match {m.name}: a proxy must be the same clip, "
                                     "the same length.")
            return False
        self._set(m, str(path))
        return True

    def unlink(self, media_ids: list[str]):
        for i in media_ids:
            m = self.win.project.media.get(i)
            if m is not None and m.proxy:
                self._set(m, "")

    def delete(self, media_ids: list[str]) -> int:
        """Delete Proxy Media: unlink, then remove the files (after the rebuild that stops reading them)."""
        p = self.win.project
        ms = [p.media[i] for i in media_ids if i in p.media and p.media[i].proxy]
        files = [m.proxy for m in ms if Path(m.proxy).is_file()]
        if not ms or not self.win._ask("proxy_delete", [m.name for m in ms]):
            return 0
        for m in ms:
            self.queue.cancel(m.id)
            m.proxy = ""
        self._changed()
        gone = 0
        for f in files:
            if any(m.proxy == f for m in p.files()):      # another media item still plays from it
                continue
            try:
                Path(f).unlink()
                gone += 1
            except OSError as e:
                self.win._say("warning", f"PR7-VE couldn't delete {Path(f).name}: {e}")
        return gone

    def stop(self):
        self.queue.stop()
        self.win.pool.view.viewport().update()
        self.win._sync()

    def _set(self, m, path: str):
        m.proxy = path
        self._changed()

    def _changed(self):
        self.win.links_changed = True
        self.win._rebuild()
        self.win.pool.view.viewport().update()

    # ------------------------------------------------------------------ the queue's news
    def _news(self, news):
        job, state, _done = news
        if job is not None and state == "done":
            m = self.win.project.media.get(job.media_id)
            if m is not None and m.path == job.original:
                if proxies.fits(self.win.engine, job.out, m.frames):
                    self._sizes = {}
                    self._set(m, job.out)
                else:
                    self.win._say("warning", f"The proxy made for {m.name} doesn't match it and wasn't linked.")
        elif job is not None and state == "failed":
            self.win._say("warning", f"PR7-VE couldn't make a proxy of {job.name}: {job.note}")
        self.win.pool.view.viewport().update()
        self.win._sync()

    # ------------------------------------------------------------------ the pool's menu
    def pool_menu(self, where):
        ids = [m.id for m in self.win.pool.selected()]
        if not ids:
            return
        if any(powerbins.is_power(i) for i in ids):      # shown from a power bin: not the project's media (yet)
            self.win.power_item_menu(where)
            return
        p = self.win.project
        ms = [p.media[i] for i in ids]
        info = {"where": where, "usable": any(proxies.usable(m) for m in ms),
                "linked": any(m.proxy for m in ms), "one": len(ms) == 1 and proxies.usable(ms[0]),
                "busy": any(proxies.state(m, self.queue) in ("making", "waiting") for m in ms),
                "power_bins": powerbins.Store().names() if any(m.kind == "file" for m in ms) else [],
                "newtimeline": any(m.kind != "timeline" for m in ms),
                "bins": [b for b in p.bins if any(m.bin != b for m in ms)],
                "multicam": sum(1 for m in ms if m.kind == "file" and m.video) >= 2, "rename": len(ms) == 1,
                "duplicate": any(m.kind in edits.DUPLICABLE for m in ms),
                "replace": len(ms) == 1 and ms[0].kind == "file",
                "findtimeline": any(c.media in set(ids) | {m.id for m in p.media.values() if m.parent in ids}
                                    for t in p.tracks for c in t.clips),
                "reveal": len(ms) == 1 and bool(ms[0].path) and ms[0].kind in ("file", "subclip"),
                "audiosync": len(ms) == 2 and all(m.kind == "file" for m in ms)
                and sorted(bool(m.video) for m in ms) == [False, True],
                "metadata": any(m.kind not in metadata.NO_META for m in ms),
                "colors": sorted({m.color for m in ms}),
                "attributes": any(m.kind in ("file", "subclip") and m.video and not m.still for m in ms),
                "remove": all(m.kind != "timeline" for m in ms),
                "poster": len(ms) == 1 and ms[0].kind in ("file", "subclip") and ms[0].video and not ms[0].still,
                "clear_poster": any(m.poster >= 0 for m in ms),
                "transcribe": any(transcripts.can_transcribe(m) for m in ms),
                "transcribed": any(transcripts.has(p, m.id) for m in ms),
                "classify": any(m.kind in ("file", "subclip") and m.audio and not m.still for m in ms)}
        a = self.win._ask("pool_menu", info)
        if a == "generate":
            self.generate(ids)
        elif a == "link":
            self.link(ids[0])
        elif a == "unlink":
            self.unlink(ids)
        elif a == "delete":
            self.delete(ids)
        elif a == "stop":
            self.stop()
        elif a == "append":
            for i in ids:
                self.win.append_media(i)
        elif a == "settings":
            self.settings_dialog()
        elif a == "rename":
            self.win.rename_media(ids[0])
        elif a == "duplicate":
            self.win.duplicate_media(ids)
        elif a == "replace":
            self.win.replace_clip(ids[0])
        elif a == "reveal":
            self.win.reveal_media(ids[0])
        elif a == "findtimeline":
            self.win.find_in_timeline(ids)
        elif a == "metadata":
            self.win.edit_metadata(ids)
        elif a == "attributes":
            self.win.clip_attributes(ids)
        elif a == "remove":
            self.win.remove_media(ids)
        elif a == "poster":
            self.win.set_poster(ids[0])
        elif a == "clear_poster":
            self.win.clear_poster(ids)
        elif a == "remove_unused":
            self.win.remove_unused()
        elif a == "transcribe":
            self.win.transcribe_media(ids)
        elif a == "classify":
            self.win.classify_audio(ids)
        elif a == "show_transcript":
            self.win.show_transcript(next(i for i in ids if transcripts.has(p, i)))
        elif a == "clear_transcript":
            self.win.clear_transcripts(ids)
        elif a == "multicam":
            self.win.new_multicam(ids)
        elif a == "newtimeline":
            self.win.timeline_from_clips(ids)
        elif a in ("audiosync", "audiosync_append", "audiosync_tc", "audiosync_tc_append"):
            self.win.auto_sync_audio(ids, keep_camera=a.endswith("_append"), timecode="_tc" in a)
        elif isinstance(a, tuple) and a[0] == "color":
            self.win.media_color(ids, a[1])
        elif a == "binwith":
            self.win.bin_with_clips(ids)
        elif isinstance(a, tuple) and a[0] == "bin":
            self.win.move_to_bin(ids, a[1])
        elif isinstance(a, tuple) and a[0] == "power":
            self.win.add_to_power_bin(a[1])

    def settings_dialog(self):
        o = self.win._ask("proxy_settings", options())
        if o:
            settings.set("proxy_format", o["format"])
            settings.set("proxy_size", o["size"])
            settings.set("proxy_folder", o["folder"])


class ProxySettingsDialog(QDialog):
    """Resolve's Optimized and Proxy Media settings: format, resolution, where proxies go."""

    def __init__(self, parent, o: dict):
        super().__init__(parent)
        self.setWindowTitle("Proxy settings")
        v = QVBoxLayout(self)
        v.setSpacing(10)

        def lab(t):
            x = QLabel(t)
            x.setProperty("role", "field")
            return x
        v.addWidget(lab("PROXY MEDIA FORMAT"))
        self.fmt = QComboBox()
        for k, (name, ext, _p) in proxies.FORMATS.items():
            self.fmt.addItem(f"{name} ({ext})", k)
        self.fmt.setCurrentIndex(self.fmt.findData(o["format"]))
        v.addWidget(self.fmt)
        v.addWidget(lab("PROXY MEDIA RESOLUTION"))
        self.size = QComboBox()
        for k, name in proxies.SIZES.items():
            self.size.addItem(name, k)
        self.size.setCurrentIndex(self.size.findData(o["size"]))
        v.addWidget(self.size)
        v.addWidget(lab("PROXY GENERATION LOCATION"))
        self.beside = QRadioButton("A Proxy folder beside the media")
        self.chosen = QRadioButton("This folder:")
        group = QButtonGroup(self)
        group.addButton(self.beside)
        group.addButton(self.chosen)
        v.addWidget(self.beside)
        row = QHBoxLayout()
        row.addWidget(self.chosen)
        self.folder = QLineEdit(o["folder"])
        row.addWidget(self.folder, 1)
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        row.addWidget(browse)
        v.addLayout(row)
        (self.chosen if o["folder"] else self.beside).setChecked(True)
        note = QLabel("Renders use the camera originals unless DELIVER's Use proxy media is ticked. Where the media's "
                      "folder can't be written, proxies go to PR7-VE's own Proxy folder.")
        note.setWordWrap(True)
        note.setProperty("role", "dim")
        v.addWidget(note)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _browse(self):
        from PySide6.QtWidgets import QFileDialog
        d = QFileDialog.getExistingDirectory(self, "Proxy folder", self.folder.text())
        if d:
            self.folder.setText(d)
            self.chosen.setChecked(True)

    def values(self) -> dict:
        folder = self.folder.text().strip() if self.chosen.isChecked() else ""
        return {"format": self.fmt.currentData(), "size": self.size.currentData(), "folder": folder}
