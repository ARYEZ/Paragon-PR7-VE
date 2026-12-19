"""More of Resolve's media pool list columns (0.341.0) and the header's column chooser: END TC, FRAMES, FILE NAME,
FILE PATH, SIZE and DATE MODIFIED, off until chosen; the choice is remembered."""
import os

import pytest

from pr7ve import pool, settings
from pr7ve.project import Media, Project


def test_new_columns_read_the_file(tmp_path):
    f = tmp_path / "Clip 2.mov"
    f.write_bytes(b"x" * 12345)
    os.utime(f, (1_700_000_000, 1_700_000_000))
    m = Media("m1", str(f), "Clip 2", 100, 320, 180, tc=250)
    assert pool.column_text(m, "file_name", 25) == "Clip 2.mov"
    assert pool.column_text(m, "file_path", 25) == str(tmp_path)
    assert pool.column_text(m, "size", 25) == "12.3 KB"
    assert pool.column_text(m, "modified", 25).startswith("2023-11-1")
    assert pool.column_text(m, "frames", 25) == "100"
    assert pool.column_text(m, "end_tc", 25) == "00:00:13:24"          # 250 + 99 frames at 25 fps
    gone = Media("m2", str(tmp_path / "missing.mov"), "x", 10)
    assert pool.column_text(gone, "size", 25) == "" and pool.column_text(gone, "file_name", 25) == "missing.mov"
    assert pool.sort_value(gone, "size") == -1 and pool.sort_value(m, "size") == 12345
    assert pool.size_text(900) == "900 B" and pool.size_text(4_560_000) == "4.56 MB" and pool.size_text(2e9) == "2 GB"


def test_shown_columns_setting():
    keys = lambda cols: [c[0] for c in cols]
    assert keys(pool.shown_columns("")) == list(pool.SHOWN)
    assert keys(pool.shown_columns("size, frames,bogus")) == ["name", "frames", "size"]   # COLUMNS' order, name kept


def test_window_chooses_columns(qapp, media):
    from pr7ve.main_window import MainWindow
    p = Project()
    p.add_media(media["red"], {"frames": 60, "width": 640, "height": 360, "video": True, "audio": True})
    w = MainWindow(audio=False)
    w.sync = True
    w.answers["unsaved"] = "discard"
    w._autosave.stop()
    try:
        w._load_project(p)
        pl = w.pool
        pl.mode_keys["list"].click()
        assert "size" not in [c[0] for c in pl.columns]
        pl.set_column("size", True)
        assert [c[0] for c in pl.columns][-1] == "size" and "size" in settings.get("pool_columns")
        pl.click_column("size")
        pl.set_column("size", False)                           # hiding the sorted column stops the sort
        assert "size" not in [c[0] for c in pl.columns] and pl.sort_by is None
        pl.set_column("name", False)                           # the name always shows
        assert pl.columns[0][0] == "name"
        pl.resize(2000, 600)
        pl.set_column("file_name", True)
        assert len(pl.column_rects(2000)) == len(pl.columns)
        pl.view.viewport().grab()                              # rows paint with the new columns
        pl.header.grab()
    finally:
        w.close()
