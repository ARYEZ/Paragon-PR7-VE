"""Resolve's Media Storage browser (the MEDIA page's, here a left-panel page on EDIT): folders and media files only,
a double-click shows a file in the source viewer without importing it, an edit from the source viewer or ADD TO MEDIA
POOL imports it (once). Real files in a temp folder, the real window."""
import os
import shutil

import pytest

from pr7ve import storage
from test_color import win  # noqa: F401  (the window fixture: bands.mp4 at 0..99, red.mp4 at 100..159)


@pytest.fixture
def shoot(tmp_path, media):
    """A folder like a card's: two clips (named so a plain sort would put them the wrong way round), a text file, a
    hidden file and a sub folder with one more clip."""
    d = tmp_path / "Shoot"
    (d / "Day 2").mkdir(parents=True)
    shutil.copy(media["blue"], d / "Clip 10.mp4")
    shutil.copy(media["red"], d / "Clip 2.mp4")
    (d / "notes.txt").write_text("not media")
    (d / ".hidden.mp4").write_bytes(b"")
    shutil.copy(media["blue"], d / "Day 2" / "Interview.mp4")
    return d


def test_listing_shows_folders_then_media_in_natural_order(shoot):
    names = [e.name for e in storage.listing(str(shoot))]
    assert names == ["Day 2", "Clip 2.mp4", "Clip 10.mp4"]           # no text file, no hidden file
    every = [e.name for e in storage.listing(str(shoot), all_files=True)]
    assert "notes.txt" in every and ".hidden.mp4" not in every
    clip = storage.listing(str(shoot))[1]
    assert not clip.folder and clip.kind == "video" and clip.size > 0
    assert storage.media_in(str(shoot)) == [str(shoot / "Clip 2.mp4"), str(shoot / "Clip 10.mp4")]
    assert storage.parent(str(shoot)) == str(shoot.parent.resolve())
    assert storage.kind_of("a.WAV") == "audio" and storage.kind_of("b.JPG") == "still" and not storage.is_media("x.txt")


def test_ids_and_places(shoot):
    a = storage.item_id(str(shoot / "Clip 2.mp4"))
    assert storage.is_storage(a) and a == storage.item_id(str(shoot / "Day 2" / ".." / "Clip 2.mp4"))
    assert a != storage.item_id(str(shoot / "Clip 10.mp4"))
    labels = [label for label, _p in storage.places(str(shoot))]
    assert labels[0] == "HOME" and "DAY 2" not in labels
    with pytest.raises(OSError):
        storage.listing(str(shoot / "missing"))


def test_browse_preview_and_edit_in(win, shoot):  # noqa: F811
    win.show_left("STORAGE")
    panel = win.storage
    assert win.left.currentWidget() is panel and not win.import_key.isVisible()
    assert panel.open(str(shoot))
    assert [e.name for e in panel.model.entries] == ["Day 2", "Clip 2.mp4", "Clip 10.mp4"]
    assert "2 MEDIA FILES" in panel.note.text()
    assert not panel.open(str(shoot / "missing")) and panel.folder == str(shoot)     # a bad path keeps the folder
    panel._activated(panel.model.index(0))                           # a folder opens
    assert panel.folder == str(shoot / "Day 2")
    panel.up()
    assert os.path.samefile(panel.folder, shoot)
    before = set(win.project.media)
    panel._activated(panel.model.index(1))                           # Clip 2.mp4: shown, not imported
    assert win.viewing == "source" and storage.is_storage(win.source["media"])
    assert win.source["name"] == "Clip 2.mp4" and win.source["length"] == 60
    assert set(win.project.media) == before
    win.source["marks"] = [10, 29]
    win.append_selected()                                            # Shift+F12: now it's imported, its In..Out placed
    new = set(win.project.media) - before
    assert len(new) == 1
    (mid,) = new
    assert win.project.media[mid].path == str(shoot / "Clip 2.mp4")
    last = max((c for c in win.project.track("v1").clips), key=lambda c: c.start)
    assert last.media == mid and (last.src_in, last.src_out) == (10, 29)
    win.append_selected()                                            # again: the same media, not a second import
    assert set(win.project.media) - before == {mid}


def test_add_to_media_pool(win, shoot):  # noqa: F811
    win.show_left("STORAGE")
    panel = win.storage
    panel.open(str(shoot))
    before = len(win.project.media)
    panel.choose(["Day 2", "Clip 10.mp4"])                           # a folder: its media; a file: itself
    panel.add_chosen()
    paths = sorted(m.path for m in win.project.media.values())
    assert len(win.project.media) == before + 2
    assert str(shoot / "Day 2" / "Interview.mp4") in paths and str(shoot / "Clip 10.mp4") in paths
    panel.add_chosen()                                               # nothing new: said, nothing added
    assert len(win.project.media) == before + 2
    assert any("already" in s for s in win.said_list)
    win.undo()
    assert len(win.project.media) == before
