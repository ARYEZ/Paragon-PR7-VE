"""The media pool's Rename Clip (Resolve's Clip Name): the pool and the timeline show the new name, the file stays,
a relink keeps it, Undo brings the old one back."""
import pytest

from pr7ve import edits, media_manage
from pr7ve.edits import EditError
from pr7ve.main_window import MainWindow
from pr7ve.project import Media, Project


def test_rename_and_relink_keeps_the_name(tmp_path):
    p = Project()
    p.media["m1"] = Media("m1", "/old/a.mov", "a.mov", 100)
    p.media["m2"] = Media("m2", "/old/b.mov", "b.mov", 100)
    edits.rename_media(p, "m1", "  Interview wide  ")
    assert p.media["m1"].name == "Interview wide" and p.media["m1"].path == "/old/a.mov"
    media_manage.relink(p, {"m1": "/new/a.mov", "m2": "/new/b2.mov"})
    assert p.media["m1"].name == "Interview wide"             # the user's name stays
    assert p.media["m2"].name == "b2.mov"                     # a file's own name follows the new file
    with pytest.raises(EditError):
        edits.rename_media(p, "m1", "   ")
    with pytest.raises(EditError):
        edits.rename_media(p, "nope", "x")


def test_rename_from_the_pool_menu(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.answers["unsaved"] = "discard"
    try:
        w.import_media([str(media["bands"])])
        w.append_media("m1")
        w.answers["clip_name"] = "Bands take 2"
        w.rename_media("m1")
        assert w.project.media["m1"].name == "Bands take 2"
        assert w.clip_name(w.project.video_tracks()[0].clips[0]) == "Bands take 2"
        w.acts["undo"].trigger()
        assert w.project.media["m1"].name == "bands.mp4"
        w.pool.select_ids(["m1"]) if hasattr(w.pool, "select_ids") else w.pool.reveal(["m1"])
        asked = []
        w.answers["pool_menu"] = lambda info: asked.append(info) or "rename"
        w.answers["clip_name"] = "From the menu"
        w.proxy.pool_menu(None)                               # the pool's right-click menu
        assert asked[0]["rename"] and w.project.media["m1"].name == "From the menu"
        w.acts["undo"].trigger()
        w.answers["clip_name"] = None                         # cancelled: nothing changes
        w.rename_media("m1")
        assert w.project.media["m1"].name == "bands.mp4"
    finally:
        w.player.stop()
        w.close()
