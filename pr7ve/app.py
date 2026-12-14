"""Start PR7-VE.

    PR7-VE.exe                          the window (one per user: starting it again brings it to the front)
    PR7-VE.exe PROJECT.pr7ve            open that project (in the running window, which asks about unsaved changes)
    PR7-VE.exe FILE ...                 import media files into the open project
    PR7-VE.exe --version
    PR7-VE.exe --probe-encoder NAME     exit 0 when FFmpeg's encoder NAME works on this PC (deliver.hardware_works
                                        asks this in a process of its own: without an NVIDIA card NVENC can crash MLT)
    PR7-VE.exe --selftest OUT.json      the real window offscreen with the bundled engine: writes a test clip, imports
                                        it, cuts it, adds a dissolve, renders through the DELIVER queue and reads the
                                        render back frame by frame; writes what it saw (CI checks the installed exe)
"""
from __future__ import annotations

import getpass
import hashlib
import json
import os
import sys

TIMEOUT_MS = 1500


def server_name() -> str:
    try:
        user = getpass.getuser()
    except Exception:  # noqa: BLE001
        user = "user"
    return "Paragon-PR7-VE-" + hashlib.sha1(user.encode()).hexdigest()[:12]


def hand_over(args: list[str]) -> bool:
    """Give the files to the PR7-VE already running (True), or say there's none (False)."""
    from PySide6.QtNetwork import QLocalSocket
    s = QLocalSocket()
    s.connectToServer(server_name())
    if not s.waitForConnected(TIMEOUT_MS):
        return False
    s.write(json.dumps({"args": [os.path.abspath(a) for a in args]}).encode() + b"\n")
    s.flush()
    s.waitForBytesWritten(TIMEOUT_MS)
    if not s.waitForDisconnected(TIMEOUT_MS):
        s.disconnectFromServer()
    return True


def open_args(window, args: list[str]):
    """A project opens (the first one named); other files are imported as media."""
    from .project import SUFFIX
    files = [a for a in args if os.path.isfile(a)]
    projects = [a for a in files if a.lower().endswith(SUFFIX)]
    if projects:
        window.open_project(projects[0])
    media = [a for a in files if not a.lower().endswith(SUFFIX)]
    if media:
        window.import_media(media)


def listen(window):
    """Later starts hand over to this window (PR7-R's hand-off, with its Windows fix: data may already be waiting)."""
    from PySide6.QtNetwork import QLocalServer
    server = QLocalServer(window)
    QLocalServer.removeServer(server_name())
    if not server.listen(server_name()):
        return None

    def connection():
        sock = server.nextPendingConnection()
        if sock is None:
            return
        buf = bytearray()
        done = []

        def read():
            buf.extend(bytes(sock.readAll()))
            if buf.endswith(b"\n") and not done:
                done.append(True)
                try:
                    args = json.loads(buf.decode()).get("args", [])
                except (ValueError, AttributeError):
                    args = []
                window.showNormal()
                window.raise_()
                window.activateWindow()
                if isinstance(args, list):
                    open_args(window, [a for a in args if isinstance(a, str)])
                sock.disconnectFromServer()
        sock.readyRead.connect(read)
        sock.disconnected.connect(read)
        if sock.bytesAvailable():
            read()
    server.newConnection.connect(connection)
    window.instance_server = server
    return server


def selftest(out: str) -> int:
    import tempfile
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    work = tempfile.mkdtemp(prefix="pr7ve-selftest-")
    result: dict = {}
    try:
        from PySide6.QtCore import QSettings
        from PySide6.QtGui import QFontDatabase
        from PySide6.QtWidgets import QApplication
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)          # never the real settings
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, tempfile.mkdtemp())
        os.environ["PARAGON_FAMILY_FILE"] = os.path.join(work, "finish")
        from . import __version__, mlt, sample, theme
        from .main_window import MainWindow
        from .project import Project
        app = QApplication.instance() or QApplication(sys.argv[:1])
        theme.load_fonts()
        clip = os.path.join(work, "bands.mp4")
        sample.bands(clip)                                    # 100 frames, a new colour every 10, a 440 Hz tone
        w = MainWindow(Project(320, 180), audio=False)
        w.analyser.sync = True
        w.answers.update({"say": lambda k, t: None, "unsaved": "discard"})
        w.resize(1400, 900)
        w.show()
        w.import_media([clip])
        w.append_media("m1")
        w.append_media("m1")                                  # 0..99 then 100..199
        w.seek(100)
        w.add_transition()                                    # a 1 s dissolve on the cut (Ctrl+T)
        w.seek(50)
        w.tl.selected.clear()
        w.split()                                             # Ctrl+B at the playhead
        clips = len(w.project.track("v1").clips)
        w.show_page("DELIVER")
        d = w.deliver
        d._set(folder=work, name="selftest")
        d.preset_keys["H.265 SMALL"].click()
        d._set(hardware="sw")
        w.seek(10)
        w.mark(0)
        w.seek(69)
        w.mark(1)
        d.range_inout.setChecked(True)
        added = d.add_job()
        d.queue.sync = True
        d.render_or_stop()
        job = d.queue.jobs[0] if d.queue.jobs else None
        eng = mlt.Engine(320, 180, (25, 1))
        back = eng.media(os.path.join(work, "selftest.mp4"))
        frames = back.length
        colours = {k: list(back.picture(k).pixel(160, 90)[:3]) for k in (0, 25, 59)}
        want = {k: list(sample.band(10 + k)) for k in colours}
        near = all(all(abs(a - b) <= 40 for a, b in zip(colours[k], want[k])) for k in colours)
        codec = back["meta.media.0.codec.name"]
        back.close()
        # a proxy in the default format (DNxHR LB) made by the bundled engine, linked, and played in its place
        w.proxy.queue.sync = True
        w.proxy.generate(["m1"])
        app.processEvents()
        m1 = w.project.media["m1"]
        proxy = {"linked": bool(m1.proxy), "file": os.path.basename(m1.proxy)}
        if m1.proxy:
            pb = eng.media(m1.proxy)
            proxy.update(codec=pb["meta.media.0.codec.name"], frames=pb.length,
                         colour=list(pb.picture(45).pixel(160, 90)[:3]))
            pb.close()
            proxy["colour_ok"] = all(abs(a - b) <= 40 for a, b in zip(proxy["colour"], sample.band(45)))
            proxy["playing"] = w.proxy.viewer_note(45).startswith("PROXY")
        proxy_ok = proxy.get("codec") == "dnxhd" and proxy.get("frames") == 100 and proxy.get("colour_ok") and \
            proxy.get("playing")
        eng.close()
        w.grab()
        result = {"version": __version__, "engine": str(mlt.engine_dir() or "system"), "clips": clips,
                  "added": added, "job": job.state if job else None, "note": job.note if job else "",
                  "frames": frames, "codec": codec, "colours": colours, "expected": want, "colours_ok": near,
                  "fonts": "Inter" in QFontDatabase.families(), "proxy": proxy,
                  "ok": bool(added and frames == 60 and near and clips == 3 and codec == "hevc" and proxy_ok)}
        w.close()
    except Exception as e:  # noqa: BLE001 - reported in the output
        import traceback
        result = {"error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()}
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(result, fh)
    return 0 if result.get("ok") else 1


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        if argv[:1] == ["--version"]:
            from . import __version__
            print(__version__)
            return 0
        if argv[:1] == ["--probe-decoder"] and len(argv) == 2:
            from . import hwdecode
            return 0 if hwdecode.try_decoder(argv[1]) else 1
        if argv[:1] == ["--probe-encoder"] and len(argv) == 2:
            from . import deliver
            return 0 if deliver.try_encoder(argv[1]) else 1
        if argv[:1] == ["--selftest"] and len(argv) == 2:
            return selftest(argv[1])
    except Exception:  # noqa: BLE001 - a command-line mode never waits on an error box (PR7-IS's lesson)
        return 1
    from PySide6.QtWidgets import QApplication

    from . import finish, settings, theme
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setOrganizationName("Paragon")
    app.setApplicationName("PR7-VE")
    if hand_over(argv):
        return 0
    theme.set_finish(finish.start(settings.get("finish", "obsidian")))
    theme.load_fonts()
    from PySide6.QtGui import QFont, QIcon
    app.setFont(QFont("Inter", 10))
    icon = os.path.join(os.path.dirname(__file__), "icons", "app.ico")
    if os.path.exists(icon):
        app.setWindowIcon(QIcon(icon))
    from . import mlt
    from .main_window import MainWindow
    try:
        w = MainWindow()
    except mlt.EngineMissing as e:
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.critical(None, "PR7-VE", f"PR7-VE's video engine (MLT) wasn't found: {e}\n\n"
                                             "Reinstall PR7-VE to put it back.")
        return 1
    w.show()
    open_args(w, argv)
    from PySide6.QtCore import QTimer
    follow = QTimer(w)                            # one finish for the family: follow another app's switch
    follow.timeout.connect(lambda: finish.follow(theme.FINISH, w.set_finish))
    follow.start(2000)
    listen(w)
    from . import update_ui
    update_ui.start(w)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
