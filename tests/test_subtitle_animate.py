"""Animated captions (0.406.0, Resolve 19's animated subtitles): a subtitle track whose style says "highlight" lights
each word in the spoken-word colour for its share of the caption (by letters), in real frames; off = plain captions.
The style is saved per track and set in the Caption Style box."""
import numpy as np
import pytest

from pr7ve import build, subtitles, titles
from pr7ve.project import EditError, Project
from test_window import win  # noqa: F401  (the window fixture)


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    p.add_media(media["red"], build.probe(eng, media["red"]))
    p.place("m1", "v1", "a1", 0)
    return p


def lit(pic, left: bool) -> int:
    """Orange (the spoken word) pixels in the caption rows, on the left or right half."""
    n = 0
    for y in range(140, 178):
        for x in (range(40, 158) if left else range(162, 280)):
            r, g, b = pic.pixel(x, y)[:3]
            n += r > 200 and 80 < g < 170 and b < 90
    return n


def test_word_steps():
    assert titles.word_steps("aaa bbb", 8) == [(0, 4), (1, 4)]
    assert sum(f for _, f in titles.word_steps("one two three four", 50)) == 50
    assert titles.word_steps("  ", 10) == [(-1, 10)]
    assert [w for w, _ in titles.word_steps("a bb ccc", 30)] == [0, 1, 2]
    assert titles.word_spans(["ab cd", "ef"]) == [(0, 0, 2), (0, 3, 5), (1, 0, 2)]


def test_each_word_lights_in_turn(eng, proj):
    t = subtitles.add_track(proj)
    subtitles.add(proj, t.id, 10, 40, "WWWW MMMM")
    plain = build.Timeline(eng, proj).producer.picture(15)
    assert lit(plain, True) == 0 and lit(plain, False) == 0
    subtitles.set_style(proj, t.id, animate="highlight")
    tl = build.Timeline(eng, proj)
    early, late = tl.producer.picture(12), tl.producer.picture(45)
    assert lit(early, True) > 20 and lit(early, False) == 0
    assert lit(late, False) > 20 and lit(late, True) == 0
    assert np.array_equal(np.array(early.pixel(160, 60)), np.array(plain.pixel(160, 60)))     # the picture untouched


def test_style_is_checked_and_saved(proj):
    t = subtitles.add_track(proj)
    with pytest.raises(EditError):
        subtitles.set_style(proj, t.id, animate="bounce")
    subtitles.set_style(proj, t.id, animate="highlight", word_color="#f4353a")
    back = Project.from_dict(proj.to_dict()).track(t.id)
    assert subtitles.style(back)["animate"] == "highlight" and subtitles.style(back)["word_color"] == "#F4353A"
    subtitles.set_style(proj, t.id, animate="")
    assert "animate" not in proj.track(t.id).props


def test_the_caption_style_box_sets_it(win):  # noqa: F811
    win.edit(lambda p: subtitles.add_track(p), "Add Subtitle Track")
    t = subtitles.tracks(win.project)[0]
    win.answers["caption_style"] = dict(subtitles.style(t), animate="highlight")
    win.track_action(t.id, "caption_style")
    assert subtitles.style(win.project.track(t.id))["animate"] == "highlight"
    win.undo()
    assert subtitles.style(win.project.track(t.id))["animate"] == ""


def test_word_times_from_the_speech_light_each_word_when_it_is_said():
    """Captions made from transcription keep each word's spoken start (0.410.0): a word stays lit until the next."""
    from pr7ve import titles
    assert titles.word_steps("one two three", 30, (0, 5, 20)) == [(0, 5), (1, 15), (2, 10)]
    assert titles.word_steps("one two three", 20, (0, 5, 20), src_in=5) == [(1, 15), (2, 5)]   # trimmed head
    assert titles.word_steps("one two", 30, (0,)) == titles.word_steps("one two", 30)            # wrong count: shares


def test_timed_captions_and_import_keep_word_starts():
    from pr7ve import subtitles, transcribe
    from pr7ve.project import Project
    from pr7ve.transcribe import Segment, Word
    seg = Segment(0, 2, "", [Word(0.0, 0.3, "Hello"), Word(0.6, 0.9, "big"), Word(1.2, 1.6, "world.")])
    cues, starts = transcribe.timed_captions([seg], offset=1.0)
    assert cues == transcribe.captions([seg], offset=1.0) and starts == [[1.0, 1.6, 2.2]]
    p = Project(320, 180)
    t, n = subtitles.import_srt(p, subtitles.to_srt(cues), word_starts=starts)
    c = t.clips[0]
    assert c.start == 25 and c.props["word_at"] == [0, 15, 30]
    assert subtitles.title_values(p, t, c)["word_at"] == [0, 15, 30]
