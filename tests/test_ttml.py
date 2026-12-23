"""TTML subtitles (0.436.0): written as TTML 1 (one <p> per caption, <br/> between lines, the track's language) and read
back with clock times, frame times, offsets, dur, inherited <div> begin times and spans; a DELIVER render writes a .ttml
beside the video; File > Import Subtitle reads .ttml / .dfxp."""
import xml.etree.ElementTree as ET

import pytest

from pr7ve import build, deliver, subtitles
from pr7ve.project import EditError, Project

NS = "{http://www.w3.org/ns/ttml}"

OTHER = """<?xml version="1.0" encoding="utf-8"?>
<tt xmlns="http://www.w3.org/ns/ttml" xmlns:ttp="http://www.w3.org/ns/ttml#parameter"
    xmlns:tts="http://www.w3.org/ns/ttml#styling" ttp:frameRate="25" ttp:tickRate="10000000" xml:lang="fr">
  <head><styling><style xml:id="s1" tts:color="white"/></styling></head>
  <body><div begin="10s">
    <p begin="00:00:01.500" end="00:00:02.000">Bonjour <span tts:fontStyle="italic">tout</span>
       le   monde</p>
    <p begin="00:00:03:05" dur="12f">Deux<br/>lignes</p>
    <p begin="40000000t" end="45000000t">Ticks</p>
    <p begin="5s">No end: left out</p>
  </div></body>
</tt>"""


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    p.add_media(media["red"], build.probe(eng, media["red"]))
    p.place("m1", "v1", "a1", 0)
    return p


def test_reads_other_programs_files():
    assert subtitles.is_ttml(OTHER) and subtitles.is_ttml("", "a.dfxp") and not subtitles.is_ttml("WEBVTT\n")
    cues = subtitles.parse_ttml(OTHER)
    assert cues == [(11.5, 12.0, "Bonjour tout le monde"), (13.2, 13.68, "Deux\nlignes"), (14.0, 14.5, "Ticks")]
    with pytest.raises(EditError):
        subtitles.parse_ttml("<tt><p>")


def test_written_and_read_back(proj, tmp_path):
    t = subtitles.add_track(proj)
    subtitles.add(proj, t.id, 10, 20, "Hello & <you>\nsecond line")
    subtitles.add(proj, t.id, 40, 5, "Bye")
    subtitles.set_language(proj, t.id, "de")
    path = tmp_path / "out.ttml"
    subtitles.write_file(proj, t.id, path)
    root = ET.parse(path).getroot()
    assert root.tag == NS + "tt" and root.get("{http://www.w3.org/XML/1998/namespace}lang") == "de"
    ps = root.findall(f".//{NS}p")
    assert [(p.get("begin"), p.get("end")) for p in ps] == [("00:00:00.400", "00:00:01.200"),
                                                            ("00:00:01.600", "00:00:01.800")]
    assert subtitles.parse_ttml(path.read_text(encoding="utf-8")) == [(0.4, 1.2, "Hello & <you>\nsecond line"),
                                                                       (1.6, 1.8, "Bye")]


def test_deliver_writes_ttml(eng, proj, tmp_path):
    t = subtitles.add_track(proj)
    subtitles.add(proj, t.id, 10, 20, "Hello")
    s = deliver.Settings(name="film", folder=str(tmp_path), hardware=False, subtitles="ttml")
    job = deliver.make_job(proj, s)
    deliver.render(job)
    assert job.state == "done", job.note
    assert subtitles.parse_ttml((tmp_path / "film.ttml").read_text(encoding="utf-8")) == [(0.4, 1.2, "Hello")]


def test_window_import(qapp, media, tmp_path):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w._autosave.stop()
    w.answers["say"] = lambda kind, text: None
    w.import_media([str(media["red"])])
    w.append_media("m1")
    f = tmp_path / "theirs.dfxp"
    f.write_text(OTHER, encoding="utf-8")
    w.import_subtitle(str(f))
    t = subtitles.tracks(w.project)[0]
    assert [(c.start, subtitles.text(c)) for c in t.clips][0] == (int(round(11.5 * w.project.rate)),
                                                                   "Bonjour tout le monde")
    bad = tmp_path / "bad.ttml"
    bad.write_text("<tt><p>", encoding="utf-8")
    assert w.import_subtitle(str(bad)) is None and len(subtitles.tracks(w.project)) == 1
    assert w.said[-1][0] == "error" and "bad.ttml" in w.said[-1][1]
    w.answers["unsaved"] = "discard"
    w.close()
