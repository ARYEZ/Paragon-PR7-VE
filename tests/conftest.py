"""Real media for the tests, written once per session by the engine itself (FFmpeg through MLT's avformat)."""
import os
import sys
import tempfile
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["PARAGON_FAMILY_FILE"] = os.path.join(tempfile.mkdtemp(prefix="family-"), "finish")  # never the real choice
os.environ["PR7VE_LUTS"] = tempfile.mkdtemp(prefix="pr7ve-luts-")                 # grade files never in the real temp folder
os.environ["PR7VE_TITLES"] = tempfile.mkdtemp(prefix="pr7ve-titles-")             # title pictures too
os.environ["PR7VE_LUMAS"] = tempfile.mkdtemp(prefix="pr7ve-lumas-")             # and wipe maps
os.environ["PR7VE_PROXIES"] = tempfile.mkdtemp(prefix="pr7ve-proxies-")         # and proxies that can't go beside
os.environ["PR7VE_NO_HW_PROBE"] = "1"                                              # no hardware decoding probe processes (test_hw_decode asks itself)
os.environ["PR7VE_DATA"] = tempfile.mkdtemp(prefix="pr7ve-data-")               # power bins (each test gets its own below)

from pr7ve import mlt  # noqa: E402
from pr7ve.sample import band  # noqa: E402,F401  (the tests import it from here)
from pr7ve.sample import write as _write  # noqa: E402

W, H, FPS = 320, 180, (25, 1)


def pytest_configure(config):
    """One QApplication for the whole run, made before any test: a title drawn first (titles.py) would otherwise make a
    bare QGuiApplication, and the next window test's QWidget aborts the process (CI's 0.163.0 chunk 3: test_edits.py
    then test_edits_window.py)."""
    from PySide6.QtWidgets import QApplication
    if QApplication.instance() is None:
        config._pr7ve_app = QApplication([])


def close_to(px, rgb, tol=28):
    return all(abs(a - b) <= tol for a, b in zip(px[:3], rgb))


@pytest.fixture(scope="session")
def media(tmp_path_factory):
    """bands.mp4: 100 frames in 10 colour bands with a 440 Hz tone; red.mp4 / blue.mp4: 60 frames, 880 Hz / no sound track."""
    d = tmp_path_factory.mktemp("media")
    out = {}
    hexes = ["#%02x%02x%02x" % band(n) for n in range(0, 100, 10)]
    out["bands"] = d / "bands.mp4"
    _write(out["bands"], [(h, 10) for h in hexes], 440)
    out["red"] = d / "red.mp4"
    _write(out["red"], [("#ff0000", 60)], 880)
    out["blue"] = d / "blue.mp4"
    _write(out["blue"], [("#0000ff", 60)], None)
    return out


@pytest.fixture(autouse=True)
def free_windows():
    """After each test, closed windows are deleted for real: a closed MainWindow is only hidden, and each holds its
    MLT engines, builds and frames (~60 MB), so a long run (CI runs every test in one process) kept growing past 15 GB."""
    yield
    import gc
    import sys
    mw = sys.modules.get("pr7ve.main_window")
    if mw is None:
        return
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        return
    for w in app.topLevelWidgets():
        if isinstance(w, mw.MainWindow) and not w.isVisible():
            w.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    gc.collect()


@pytest.fixture(autouse=True)
def no_real_dialogs(monkeypatch):
    """Tests answer questions through `window.answers`; a real dialog or menu would wait for a click forever
    (offscreen), so opening one fails the test at once. Windows close without asking about unsaved changes or a running
    render unless a test says otherwise (0.258.0: before it, those boxes failed with an error and closed anyway)."""
    from PySide6.QtWidgets import QDialog, QMenu, QMessageBox

    def refuse(self, *a, **k):
        raise RuntimeError(f"a real {type(self).__name__} opened in a test: answer it with window.answers")

    for cls in (QDialog, QMessageBox, QMenu):
        monkeypatch.setattr(cls, "exec", refuse)
    from pr7ve import main_window as mw
    init = mw.MainWindow.__init__

    def answered(self, *a, **k):
        init(self, *a, **k)
        self.answers.setdefault("unsaved", "discard")
        self.answers.setdefault("rendering", "stop")

    monkeypatch.setattr(mw.MainWindow, "__init__", answered)


@pytest.fixture(autouse=True)
def straight_timecode():
    """Drop-frame timecode is the open project's choice, held by the module (dropframe.ON): each test starts without."""
    from pr7ve import dropframe
    dropframe.ON = False
    yield
    dropframe.ON = False


@pytest.fixture(autouse=True)
def own_data(tmp_path_factory, monkeypatch):
    """Power bins live outside projects (<data>/powerbins.json): each test starts with none of its own, never the
    real ones (a folder of its own: some tests count what's in tmp_path)."""
    d = tmp_path_factory.mktemp("pr7ve-data")
    monkeypatch.setenv("PR7VE_DATA", str(d))
    return d


@pytest.fixture
def eng():
    e = mlt.Engine(W, H, FPS)
    yield e
    e.close()


SETTINGS_DIR: list = []      # the temp folder qapp points QSettings at (empty until then)


@pytest.fixture(autouse=True)
def fresh_settings():
    """Each test starts with no settings. They used to live for the whole pytest process, so a setting one test
    changed reached later ones (0.320.0's CI: test_highlight_modes left the highlight mode on black and white for
    test_nodes_window, in the chunk CI runs them together). Only the tests' own INI file in the temp folder is ever
    cleared: before qapp has pointed QSettings there, nothing is touched."""
    if SETTINGS_DIR:
        from PySide6.QtCore import QSettings
        from pr7ve import settings
        s = settings._s()
        same = os.path.normcase(os.path.abspath(s.fileName())).startswith(os.path.normcase(os.path.abspath(SETTINGS_DIR[0])))
        if s.format() == QSettings.Format.IniFormat and same:     # Qt writes / on Windows, the temp path has \
            s.clear()
            s.sync()
    yield


@pytest.fixture(scope="session")
def qapp(tmp_path_factory):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)           # never the real settings
    folder = str(tmp_path_factory.mktemp("settings"))
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, folder)
    SETTINGS_DIR[:] = [folder]
    app = QApplication.instance() or QApplication([])
    from pr7ve import theme
    theme.load_fonts()
    yield app


def wait(cond, timeout=10.0, step=0.01):
    """Spin the Qt event loop until cond() is true."""
    from PySide6.QtWidgets import QApplication
    end = time.time() + timeout
    while time.time() < end:
        QApplication.processEvents()
        if cond():
            return True
        time.sleep(step)
    return cond()
