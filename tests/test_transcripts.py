"""Audio Transcription / text-based editing (0.243.0, Resolve 19's): a file's words kept in the project, laid out,
searched, and turned into the source viewer's In / Out, then edited into the timeline. The model is a stand-in here
(this container can't download one); the sound handed to it is the file's, checked by length."""
from types import SimpleNamespace

from pr7ve import transcribe, transcripts
from pr7ve.project import Project
from pr7ve.transcribe import Segment, Word
from tests.test_color import win  # noqa: F401  (the window fixture)
from tests.test_transcribe import StandIn


def segs():
    w = [("Welcome", 0.0, 0.2), ("to", 0.22, 0.3), ("the", 0.32, 0.4), ("show.", 0.42, 0.6),   # the test file
         ("Today", 2.7, 2.9), ("we", 2.92, 3.0), ("cook", 3.0, 3.3), ("pasta.", 3.32, 3.6)]        # is 4 s long
    return [Segment(0, 3.6, "", [Word(a, b, t) for t, a, b in w])]


def test_layout_paragraphs_search_and_frames():
    p = Project(320, 180)
    transcripts.store(p, "m1", segs(), "tiny", "en")
    ws = transcripts.words(p, "m1")
    assert [w[2] for w in ws][:2] == ["Welcome", "to"]
    assert transcripts.paragraphs(ws) == [[0, 1, 2, 3], [4, 5, 6, 7]]       # the 2.1 s pause starts a paragraph
    text, spans, starts = transcripts.layout(ws)
    assert text == "Welcome to the show.\n\nToday we cook pasta."
    assert text[slice(*spans[6])] == "cook" and starts == [0, 4]
    assert transcripts.word_at(spans, spans[6][0] + 1) == 6
    assert transcripts.word_at(spans, spans[3][1] + 1) == 3                # the blank line belongs to the word before
    assert transcripts.words_in(spans, spans[1][0] + 1, spans[2][1] - 1) == (1, 2)
    assert transcripts.search(ws, "cook PASTA") == [(6, 7)]                 # case and the full stop ignored
    assert transcripts.search(ws, "the sh") == [(2, 3)]                     # the last word as typed so far
    assert transcripts.search(ws, "   ") == []
    assert transcripts.frames(ws, 6, 7, 25.0, 1000) == (75, 89)            # 3.0 s .. 3.6 s, Out inclusive
    assert transcripts.frames(ws, 6, 7, 25.0, 80) == (75, 79)              # never past the file
    assert transcripts.word_at_frame(ws, 76, 25.0) == 6
    assert transcripts.word_at_frame(ws, 0, 25.0) == 0
    d = p.to_dict()
    assert Project.from_dict(d).transcripts == p.transcripts                 # saved with the project
    assert transcripts.clear(p, "m1") and not transcripts.has(p, "m1")


def test_transcribe_select_words_and_insert(win):
    win.sync = True
    fps = win.project.rate
    seen = []

    class Model(StandIn):
        def transcribe(self, samples, **options):
            seen.append(len(samples) / transcribe.RATE)
            return super().transcribe(samples, **options)
    raw = [SimpleNamespace(start=s.start, end=s.end, text="", words=[SimpleNamespace(start=w.start, end=w.end,
                                                                                    word=" " + w.text)
                                                                    for w in s.words]) for s in segs()]
    win.transcriber = Model(raw)
    win.answers["transcribe"] = {"language": "en", "model": "tiny"}
    m = win.project.media["m1"]
    win.transcribe_media(["m1"])
    assert abs(seen[0] - m.frames / fps) < 0.1                               # the whole file was read
    assert transcripts.has(win.project, "m1")
    panel = win.transcript
    assert win.left.currentWidget() is panel and panel.media_id == "m1"
    assert panel.text.toPlainText().startswith("Welcome to the show.")
    win.undo()                                                               # one Undo step
    assert not transcripts.has(win.project, "m1") and not panel.words
    win.redo()
    assert panel.words
    panel.click_word(6)                                                      # "cook": the source viewer at 3.0 s
    assert win.viewing == "source" and win.source["media"] == "m1"
    assert win.player.position == round(3.0 * fps)
    panel.select_words(4, 5)                                                 # "Today we": In / Out
    assert win.source["marks"] == list(transcripts.frames(panel.words, 4, 5, fps, m.frames))
    length = win.project.length
    win.player.seek(0)
    win.show_viewer("timeline")
    win.player.seek(length)
    a, b = win.source["marks"]
    panel.append.emit()                                                      # APPEND: the marked words at the end
    assert win.project.length == length + (b - a + 1)
    v = [c for c in win.project.video_tracks()[0].clips if c.start == length]
    assert v and v[0].src_in == a and v[0].src_out == b
    panel.search.setText("pasta")
    panel.search.returnPressed.emit()
    assert win.source["marks"][0] == transcripts.frames(panel.words, 7, 7, fps, m.frames)[0]


def test_pool_menu_offers_it_and_removing_the_clip_drops_it(win):
    win.sync = True
    win.transcriber = StandIn([SimpleNamespace(start=0, end=1, text="", words=[
        SimpleNamespace(start=0.0, end=0.5, word=" Hi")])])
    win.answers["transcribe"] = {"language": "auto", "model": "tiny"}
    menus = []
    win.answers["pool_menu"] = lambda info: menus.append(info) or "transcribe"
    win.pool.choose(["m1"]) if hasattr(win.pool, "choose") else win.pool.reveal(["m1"])
    win.proxy.pool_menu(None)
    assert menus[0]["transcribe"] and not menus[0]["transcribed"]
    assert transcripts.words(win.project, "m1")[0][2] == "Hi"
    win.answers["pool_menu"] = "clear_transcript"
    win.proxy.pool_menu(None)
    assert not transcripts.has(win.project, "m1")


def test_the_transcribe_dialog_has_no_caption_fields(qapp):
    from pr7ve.transcribe_dialog import SubtitlesDialog
    d = SubtitlesDialog(None, {"language": "fr", "model": "base"}, subtitles=False)
    assert d.windowTitle() == "Transcribe" and d.chars.isHidden()
    assert d.values()["language"] == "fr" and d.values()["model"] == "base"
