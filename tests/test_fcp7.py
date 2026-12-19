"""Final Cut Pro 7 XML (Resolve's and Premiere's .xml) out and back in: every cut lands on the same frames of the same
file, picture and sound stay linked, a dissolve comes back, several lanes keep their order, a hand-written Premiere
style file (start / end -1 next to a transition, files referred to by id) reads right, and .xml files holding
FCPXML still read as FCPXML."""
import xml.etree.ElementTree as ET

import pytest

from pr7ve import interchange as ix, timelines
from pr7ve.project import EditError, Project

from test_interchange import cut, layout, project


def back(p, text):
    parsed = ix.parse_fcp7(text, p.rate)
    by_path = {m.path: m.id for m in p.media.values() if m.kind == "file"}
    q = Project.from_dict(p.to_dict())
    tid, offline = ix.build(q, parsed, lambda name, path: by_path.get(path))
    assert offline == [] and q.timeline == tid
    return q


def test_cuts_come_back_on_the_same_frames():
    p = project()
    v1, a1, b = cut(p)
    p.set_transition(b[0].id, 10)
    v2 = p.add_track("video")
    p.place("m2", v2.id if hasattr(v2, "id") else v2, None, 30, 0, 24)   # a second lane, picture only
    p.place("m3", None, a1, 120, 0, 99)                                    # music after the cut
    want = layout(p)
    text, left = ix.export_fcp7(p, "Cut 1")
    assert left == [] and ix.is_fcp7(text)
    root = ET.fromstring(text)
    assert root.tag == "xmeml" and root.find("sequence/name").text == "Cut 1"
    assert len(root.findall(".//file[pathurl]")) == 3          # each file written in full once
    q = back(p, text)
    assert layout(q) == want
    assert timelines.current(q).name == "Cut 1"


def test_out_and_end_are_exclusive():
    p = project()
    cut(p)
    text, _ = ix.export_fcp7(p, "Cut 1")
    first = ET.fromstring(text).find(".//video/track/clipitem")
    assert [first.findtext(t) for t in ("start", "end", "in", "out")] == ["0", "50", "10", "60"]


PREMIERE = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE xmeml>
<xmeml version="4">
  <sequence id="seq">
    <name>From Premiere</name>
    <rate><timebase>25</timebase><ntsc>FALSE</ntsc></rate>
    <media>
      <video>
        <track>
          <clipitem id="c1">
            <name>A001.mov</name><start>0</start><end>-1</end><in>10</in><out>60</out>
            <file id="f1"><name>A001.mov</name><pathurl>file:///media/A001.mov</pathurl></file>
            <link><linkclipref>c1</linkclipref></link><link><linkclipref>c3</linkclipref></link>
          </clipitem>
          <transitionitem><start>45</start><end>55</end><alignment>center</alignment></transitionitem>
          <clipitem id="c2">
            <name>B roll.mp4</name><start>-1</start><end>100</end><in>20</in><out>70</out>
            <file id="f2"><name>B roll.mp4</name><pathurl>file:///media/B%20roll.mp4</pathurl></file>
          </clipitem>
          <generatoritem id="g1"><name>Color</name><start>100</start><end>110</end></generatoritem>
        </track>
      </video>
      <audio>
        <track>
          <clipitem id="c3">
            <name>A001.mov</name><start>0</start><end>50</end><in>10</in><out>60</out><file id="f1"/>
          </clipitem>
        </track>
      </audio>
    </media>
  </sequence>
</xmeml>
"""


def test_reads_a_premiere_style_file():
    parsed = ix.parse_fcp7(PREMIERE, 25)
    assert parsed.name == "From Premiere"
    got = sorted((i.kind, i.start, i.name, i.path, i.src_in, i.frames, i.dissolve) for i in parsed.items)
    assert got == [("audio", 0, "A001.mov", "/media/A001.mov", 10, 50, 0),
                   ("video", 0, "A001.mov", "/media/A001.mov", 10, 50, 0),
                   ("video", 50, "B roll.mp4", "/media/B roll.mp4", 20, 50, 10)]
    a, v = [i for i in parsed.items if i.name == "A001.mov"]
    assert a.group and a.group == v.group                     # linked through <link>
    p = project()
    q = back(p, PREMIERE)
    v1 = q.video_tracks()[0]
    assert [(c.start, c.src_in, c.src_out) for c in sorted(v1.clips, key=lambda c: c.start)] == [(0, 10, 59), (50, 20, 69)]
    first = sorted(v1.clips, key=lambda c: c.start)[0]
    sound = q.audio_tracks()[0].clips[0]
    assert first.link is not None and sound.link == first.link        # picture and sound one linked clip again


def test_xml_suffix_reads_either_kind(tmp_path):
    p = project()
    cut(p)
    for writer, name in ((ix.export_fcpxml, "a.xml"), (ix.export_fcp7, "b.xml")):
        f = tmp_path / name
        f.write_text(writer(p, "Cut 1")[0], encoding="utf-8")
        parsed = ix.parse(f, 25)
        assert sorted((i.kind, i.start, i.src_in, i.frames) for i in parsed.items) == \
            [("audio", 0, 10, 50), ("audio", 50, 20, 50), ("video", 0, 10, 50), ("video", 50, 20, 50)]
    out = tmp_path / "c.xml"
    ix.export(p, out, "Cut 1")
    assert ix.is_fcp7(out.read_text(encoding="utf-8"))


def test_refusals():
    with pytest.raises(EditError):
        ix.parse_fcp7("<xmeml><project/></xmeml>", 25)
    with pytest.raises(EditError):
        ix.parse_fcp7("not xml", 25)
