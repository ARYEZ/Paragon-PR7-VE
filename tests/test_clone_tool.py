"""Clone Tool: a folder copied to several destinations at once, every copy checked by MD5."""
import hashlib
import os

import pytest

from test_color import win  # noqa: F401  (the window fixture)

from pr7ve import clonetool
from pr7ve.project import EditError


def card(tmp_path):
    src = tmp_path / "CARD_A001"
    (src / "CLIPS").mkdir(parents=True)
    (src / "CLIPS" / "A001.mov").write_bytes(os.urandom(9 * 1024 * 1024 + 7))   # more than two pieces
    (src / "CLIPS" / "A002.mov").write_bytes(os.urandom(1000))
    (src / "card.xml").write_bytes(b"<card/>")
    (src / "empty.txt").write_bytes(b"")
    return src


def md5(path):
    return hashlib.md5(path.read_bytes()).hexdigest()


def test_clones_every_file_to_every_destination(tmp_path):
    src = card(tmp_path)
    d1, d2 = tmp_path / "RAID", tmp_path / "SHUTTLE"
    d1.mkdir(); d2.mkdir()
    seen = []
    pl = clonetool.plan(src, [d1, d2, d1])                # the same destination twice is one
    assert pl.targets == [d1.resolve() / "CARD_A001", d2.resolve() / "CARD_A001"]
    res = clonetool.run(pl, lambda k, n: seen.append((k, n)))
    assert res.ok and res.copied == 4 and res.verified == 4
    for t in (d1, d2):
        for f in src.rglob("*"):
            if f.is_file():
                copy = t / "CARD_A001" / f.relative_to(src)
                assert md5(copy) == md5(f)
        assert not list((t / "CARD_A001").rglob("*.part"))
    assert seen[-1][0] == seen[-1][1] == pl.size * 3        # read once, checked once per copy
    assert "every copy matches" in clonetool.report(pl, res)
    assert all(f.exists() for f in src.rglob("*"))         # the card is never touched


def test_a_copy_that_differs_is_named(tmp_path, monkeypatch):
    src = card(tmp_path)
    d = tmp_path / "RAID"
    d.mkdir()
    pl = clonetool.plan(src, [d])
    real = clonetool.md5

    def damaged(path, *a):                               # a bad drive: the copy reads back differently
        return "0" * 32 if path.name == "A002.mov" else real(path, *a)
    monkeypatch.setattr(clonetool, "md5", damaged)
    res = clonetool.run(pl)
    assert not res.ok and res.verified == 3
    assert res.mismatched == [str(pl.targets[0] / "CLIPS" / "A002.mov")]
    assert "Don't wipe the card" in clonetool.report(pl, res)


def test_stopping_leaves_no_part_files(tmp_path):
    src = card(tmp_path)
    d = tmp_path / "RAID"
    d.mkdir()
    pl = clonetool.plan(src, [d])
    calls = []
    res = clonetool.run(pl, lambda k, n: calls.append(k), stop=lambda: len(calls) >= 1)
    assert res.stopped and not res.ok
    assert not list(d.rglob("*.part"))


def test_refusals(tmp_path):
    src = card(tmp_path)
    with pytest.raises(EditError):
        clonetool.plan(tmp_path / "missing", [tmp_path])
    with pytest.raises(EditError):
        clonetool.plan(src, [])
    with pytest.raises(EditError):
        clonetool.plan(src, [src / "CLIPS"])                # inside the card
    with pytest.raises(EditError):
        clonetool.plan(src, [src])
    with pytest.raises(EditError):
        clonetool.plan(src, [tmp_path / "nowhere"])
    (tmp_path / "blank").mkdir()
    with pytest.raises(EditError):
        clonetool.plan(tmp_path / "blank", [tmp_path / "CARD_A001" / "CLIPS"])


def test_the_window_clones(win, tmp_path):
    src = card(tmp_path)
    d1, d2 = tmp_path / "A", tmp_path / "B"
    d1.mkdir(); d2.mkdir()
    win.sync = True                                      # the job runs inline
    win.answers["clone"] = {"source": str(src), "destinations": [str(d1), str(d2)]}
    win.said_list.clear()
    win.acts["clonetool"].trigger()
    assert any("every copy matches" in t for t in win.said_list)
    assert md5(d2 / "CARD_A001" / "CLIPS" / "A001.mov") == md5(src / "CLIPS" / "A001.mov")
    win.answers["clone"] = {"source": str(src), "destinations": [str(src / "CLIPS")]}
    win.said_list.clear()
    win.clone_tool()
    assert any("inside the folder" in t for t in win.said_list)
