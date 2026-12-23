"""Subtitle track languages (0.411.0, Resolve's subtitle track language): a track's language names its exported file
"<name>.<code>.srt" (the form players and YouTube read) and tags its embedded caption stream; set from the track menu
as one Undo step; saved with the project."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from test_subtitles import proj  # noqa: F401  (fixture)
from test_window import win  # noqa: F401  (fixture)

from pr7ve import deliver, subtitles
from pr7ve.edits import EditError
from pr7ve.project import Project


def test_files_are_named_by_language(proj):  # noqa: F811
    a = subtitles.add_track(proj)
    b = subtitles.add_track(proj)
    c = subtitles.add_track(proj)
    d = subtitles.add_track(proj)
    for t in (a, b, c, d):
        subtitles.add(proj, t.id, 0, 10, "Hi")
    subtitles.set_language(proj, a.id, "en")
    subtitles.set_language(proj, b.id, "es")
    subtitles.set_language(proj, c.id, "en")                          # a second English track keeps its name too
    got = [p.name for _, p in deliver.subtitle_files(proj, Path("/out/film.mp4"))]
    assert got == ["film.en.srt", "film.es.srt", f"film - {c.name}.en.srt", f"film - {d.name}.srt"]
    with pytest.raises(EditError):
        subtitles.set_language(proj, a.id, "xx")
    with pytest.raises(EditError):
        subtitles.set_language(proj, proj.video_tracks()[0].id, "en")
    subtitles.set_language(proj, a.id, "")
    assert subtitles.language(proj.track(a.id)) == "" and "language" not in proj.track(a.id).props
    back = Project.from_dict(proj.to_dict())
    assert subtitles.language(back.track(b.id)) == "es"


@pytest.mark.skipif(not shutil.which("ffprobe") or not deliver.ffmpeg_program(), reason="needs FFmpeg")
def test_embedded_streams_carry_the_language(proj, tmp_path):  # noqa: F811
    t = subtitles.add_track(proj)
    subtitles.add(proj, t.id, 10, 20, "Bonjour")
    subtitles.set_language(proj, t.id, "fr")
    s = deliver.Settings(name="film", folder=str(tmp_path), hardware=False, range="inout", subtitles="embed",
                         format="mkv", video="h264")
    job = deliver.make_job(proj, s, (5, 49))
    deliver.render(job)
    assert job.state == "done", job.note
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "s", "-show_entries", "stream_tags=language",
                          "-of", "json", str(tmp_path / "film.mkv")], capture_output=True, text=True, check=True)
    assert json.loads(out.stdout)["streams"][0]["tags"]["language"] == "fre"


def test_the_track_menu_sets_it(win):  # noqa: F811
    win.edit(lambda p: subtitles.add_track(p), "Add Subtitle Track")
    t = subtitles.tracks(win.project)[0]
    depth = len(win.history.undo_stack)
    win.answers["subtitle_language"] = "de"
    win.track_action(t.id, "language")
    assert subtitles.language(win.project.track(t.id)) == "de" and len(win.history.undo_stack) == depth + 1
    win.answers["subtitle_language"] = "de"
    win.track_action(t.id, "language")                                # unchanged: no Undo step
    assert len(win.history.undo_stack) == depth + 1
    win.undo()
    assert subtitles.language(win.project.track(t.id)) == ""
