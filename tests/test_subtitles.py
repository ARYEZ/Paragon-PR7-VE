"""Subtitles: SubRip read (BOM, CRLF, dots, tags, cp1252) and written, subtitle tracks and captions (an overwrite, locked
tracks, edits that work on them unchanged, saving), importing and exporting with a render's range, what makes a
caption hard to read, burn-in checked in real frames (the box, the words, a hidden track, two lines growing upwards)
and DELIVER's three choices on real renders."""
import pytest
from conftest import close_to

from pr7ve import build, deliver, edits, subtitles
from pr7ve.project import EditError, Project

RED = (255, 24, 0)            # the sample's red after the encoder
SRT = ("﻿1\r\n00:00:00,400 --> 00:00:01,200\r\n<i>First</i> line\r\n\r\n"
       "2\r\n00:00:02.000 --> 00:00:03.000\r\nTwo\r\nlines\r\n\r\n"
       "00:00:04,000 --> 00:00:04,500\r\n{\\an8}No number\r\n\r\n"
       "4\r\n00:00:05,000 --> 00:00:06,000\r\n\r\n")


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    p.add_media(media["red"], build.probe(eng, media["red"]))
    p.place("m1", "v1", "a1", 0)                    # 60 frames of red
    return p


def test_parse_and_write_srt(tmp_path):
    cues = subtitles.parse_srt(SRT)
    assert cues == [(0.4, 1.2, "First line"), (2.0, 3.0, "Two\nlines"), (4.0, 4.5, "No number")]   # empty cue left out
    text = subtitles.to_srt(cues)
    assert text.startswith("1\n00:00:00,400 --> 00:00:01,200\nFirst line\n\n2\n")
    assert subtitles.parse_srt(text) == cues
    assert subtitles.srt_time(3723.0456) == "01:02:03,046"
    f = tmp_path / "old.srt"
    f.write_bytes("1\r\n00:00:01,000 --> 00:00:02,000\r\nCaf\xe9 \x93quoted\x94\r\n".encode("latin-1"))
    assert subtitles.parse_srt(subtitles.read_srt(f))[0][2] == "Café “quoted”"     # not UTF-8: Windows' cp1252


def test_tracks_and_captions(proj):
    st1, st2 = subtitles.add_track(proj), proj.add_track("subtitle")
    assert (st1.name, st2.name) == ("ST1", "ST2") and st1.id.startswith("s")
    assert st1 not in proj.video_tracks() and st1 not in proj.audio_tracks()
    a = subtitles.add(proj, st1.id, 10)
    assert (a.start, a.frames, subtitles.text(a)) == (10, 75, "Subtitle")             # three seconds at 25 fps
    b = subtitles.add(proj, st1.id, 40, 10, "Over it")                                  # an overwrite: the first is cut
    assert [(c.start, c.end) for c in st1.clips] == [(10, 40), (40, 50), (50, 85)]
    subtitles.set_text(proj, b.id, "New words")
    assert subtitles.at(proj, 45) == ["New words"]
    with pytest.raises(EditError):
        subtitles.add(proj, "v1", 0)                                                    # captions only on subtitle tracks
    with pytest.raises(EditError):
        subtitles.set_text(proj, proj.track("v1").clips[0].id, "x")
    st1.locked = True
    with pytest.raises(EditError, match="locked"):
        subtitles.add(proj, st1.id, 0)
    st1.locked, st1.hidden = False, True
    assert subtitles.at(proj, 45) == []
    back = Project.from_dict(proj.to_dict())                                             # saved and opened again
    assert [subtitles.text(c) for c in back.track(st1.id).clips] == [subtitles.text(c) for c in st1.clips]
    assert back.track(st1.id).kind == "subtitle" and back.media[subtitles.SUBTITLE_MEDIA].kind == "subtitle"


def test_edits_work_on_captions(proj):
    t = subtitles.add_track(proj)
    c = subtitles.add(proj, t.id, 10, 20, "Hello")
    proj.move([c.id], 5)
    assert c.start == 15
    proj.blade(25, {t.id})
    assert [(x.start, x.end, subtitles.text(x)) for x in t.clips] == [(15, 25, "Hello"), (25, 35, "Hello")]
    edits.make_room(proj, 0, 10)                                                         # an insert keeps them in sync
    assert t.clips[0].start == 25
    copied = edits.copy_clips(proj, [t.clips[0].id])
    assert copied.items[0][0] == "subtitle"
    target = edits._target(proj, "subtitle", 1)                                          # a paste onto ST2 makes it
    assert target.name == "ST2"


def test_import_and_export_with_a_range(proj):
    t, n = subtitles.import_srt(proj, SRT)
    assert n == 3 and t.name == "ST1"
    assert [(c.start, c.end, subtitles.text(c)) for c in t.clips] == [
        (10, 30, "First line"), (50, 75, "Two\nlines"), (100, 112, "No number")]
    t2, _n = subtitles.import_srt(proj, SRT, offset=25)
    assert t2.name == "ST2" and t2.clips[0].start == 35
    with pytest.raises(EditError, match="no subtitles"):
        subtitles.import_srt(proj, "just text")
    # a render of frames 20-99: the first caption cut to its last 10 frames, times from the range's start
    assert subtitles.cues(proj, t.id, 20, 100) == [(0.0, 0.4, "First line"), (1.2, 2.2, "Two\nlines")]
    assert subtitles.export_srt(proj, t.id).startswith("1\n00:00:00,400 --> 00:00:01,200\nFirst line\n")


def test_what_makes_a_caption_hard_to_read(proj):
    t = subtitles.add_track(proj)
    subtitles.add(proj, t.id, 0, 50, "Fine\nfine")
    subtitles.add(proj, t.id, 100, 50, "one\ntwo\nthree")
    subtitles.add(proj, t.id, 200, 50, "x" * 43)
    subtitles.add(proj, t.id, 300, 10, "Quick")                                          # 0.4 s
    got = subtitles.problems(proj, t.id)
    assert len(got) == 3
    assert "0:04 has 3 lines" in got[0] and "over 42 characters" in got[1] and "less than 0.8 s" in got[2]


def covered(pic, y):
    """Whether anything along row y near the middle isn't the red picture (a caption's box or words)."""
    return any(not close_to(pic.pixel(x, y), RED, 40) for x in range(110, 210, 2))


def caption_box(pic):
    """(onyx box pixel, the words' brightest pixel) along the frame's middle near the foot."""
    box = pic.pixel(130, 160)
    brightest = max((pic.pixel(x, y) for x in range(140, 180) for y in range(150, 168)), key=lambda px: sum(px[:3]))
    return box, brightest


def test_burned_into_the_picture(eng, proj):
    t = subtitles.add_track(proj)
    subtitles.add(proj, t.id, 10, 20, "HELLO WORLD")
    pic = build.Timeline(eng, proj).producer.picture(15)
    box, words = caption_box(pic)
    assert box[0] < 140 and close_to(box, (103, 15, 6), 30)                           # 62 % onyx over red
    assert min(words[:3]) > 190                                                        # white words in it
    assert close_to(pic.pixel(160, 100), RED) and close_to(pic.pixel(160, 175), RED)    # only the box changes
    assert close_to(build.Timeline(eng, proj).producer.picture(5).pixel(130, 160), RED)  # before the caption: nothing
    assert close_to(build.Timeline(eng, proj, subtitles=False).producer.picture(15).pixel(130, 160), RED)
    t.hidden = True
    assert close_to(build.Timeline(eng, proj).producer.picture(15).pixel(130, 160), RED)
    t.hidden = False
    subtitles.set_text(proj, t.clips[0].id, "TWO\nLINES")                              # the bottom line stays put
    one = subtitles.title_values(proj, t, t.clips[0])
    pic = build.Timeline(eng, proj).producer.picture(15)
    assert covered(pic, 162) and covered(pic, 150)                                      # the box grew upwards
    assert one["ty"] < 75                                                               # centre above the bottom line


def test_deliver_off_file_and_burn(eng, proj, tmp_path):
    t = subtitles.add_track(proj)
    subtitles.add(proj, t.id, 10, 20, "Hello")
    st2 = subtitles.add_track(proj)
    subtitles.add(proj, st2.id, 30, 10, "Hola")
    subtitles.add_track(proj)                                                           # an empty one: no file
    s = deliver.Settings(name="film", folder=str(tmp_path), hardware=False, range="inout", subtitles="file")
    job = deliver.make_job(proj, s, (5, 49))
    deliver.render(job)
    assert job.state == "done", job.note
    assert (tmp_path / "film.srt").read_bytes() == b"1\r\n00:00:00,200 --> 00:00:01,000\r\nHello\r\n\r\n"
    assert (tmp_path / "film - ST2.srt").read_text(encoding="utf-8").startswith("1\n00:00:01,000 --> 00:00:01,400")
    assert sorted(x.name for x in tmp_path.iterdir()) == ["film - ST2.srt", "film.mp4", "film.srt"]
    back = eng.media(tmp_path / "film.mp4")
    assert not covered(back.picture(10), 160)                                           # a file: the picture is clean
    s = deliver.Settings(name="burnt", folder=str(tmp_path), hardware=False, subtitles="burn")
    deliver.render(job := deliver.make_job(proj, s))
    assert job.state == "done", job.note
    back = eng.media(tmp_path / "burnt.mp4")
    assert covered(back.picture(15), 160) and covered(back.picture(35), 160)            # both tracks, in the picture
    assert not covered(back.picture(45), 160)
    assert not (tmp_path / "burnt.srt").exists()
    s = deliver.Settings(name="plain", folder=str(tmp_path), hardware=False)
    deliver.render(job := deliver.make_job(proj, s))
    assert not (tmp_path / "plain.srt").exists()
    assert not covered(eng.media(tmp_path / "plain.mp4").picture(15), 160)
