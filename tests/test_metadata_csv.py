"""Resolve's Export / Import clip metadata as CSV (0.351.0): Resolve's columns, a BOM and CRLF; importing matches rows
by file name and folder, an empty cell clears a field, a missing column is left alone, unmatched rows are named; the
window does it as one Undo step."""
import os

import pytest

from pr7ve import build, metacsv, metadata
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError, Project


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    for key in ("bands", "red"):
        p.add_media(media[key], build.probe(eng, media[key]))
    metadata.set_values(p, ["m1"], {"scene": "12", "take": "3", "keywords": "beach, sunset", "good_take": True})
    return p


def test_export_text(proj, media):
    text = metacsv.text(proj, ["m1", "m2"])
    assert text.startswith("\ufeffFile Name,Clip Directory,Description,Scene") and "\r\n" in text
    rows = metacsv.parse(text)
    assert rows[0]["_name"] == os.path.basename(media["bands"]) and rows[0]["scene"] == "12"
    assert rows[0]["good_take"] is True and rows[1]["good_take"] is False
    with pytest.raises(EditError):
        metacsv.text(proj, [])


def test_import_matches_and_clears(proj, media):
    name = os.path.basename(media["red"])
    data = f"File Name,Scene,Good Take\r\n{name},44,yes\r\n{os.path.basename(media['bands'])},,\r\nnope.mov,1,\r\n"
    changed, missing = metacsv.apply(proj, metacsv.parse(data))
    assert changed == 2 and missing == ["nope.mov"]
    assert proj.media["m2"].meta == {"scene": "44", "good_take": True}
    assert proj.media["m1"].meta == {"take": "3", "keywords": "beach, sunset"}   # cleared scene / good take only
    with pytest.raises(EditError):
        metacsv.parse("Scene,Take\r\n1,2\r\n")


def test_window_round_trip(qapp, media, tmp_path):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    try:
        w.import_media([str(media["bands"])])
        w.edit(lambda p: metadata.set_values(p, ["m1"], {"shot": "4B"}), "Metadata")
        out = tmp_path / "meta.csv"
        w.answers["metadata_csv_save"] = str(out)
        w.acts["export_metadata"].trigger()
        assert out.read_bytes().startswith(b"\xef\xbb\xbfFile Name")
        out.write_text(out.read_text(encoding="utf-8-sig").replace("4B", "5C"), encoding="utf-8-sig")
        w.answers["metadata_csv_open"] = str(out)
        w.acts["import_metadata"].trigger()
        assert w.project.media["m1"].meta["shot"] == "5C" and "1 clip." in w.said[-1][1]
        w.undo()
        assert w.project.media["m1"].meta["shot"] == "4B"
    finally:
        w.player.stop()
        w.close()
