"""Bounce Mix to Track (Resolve's Fairlight command, 0.209.0): the chosen audio tracks' mix rendered to a WAV and laid
on a new audio track where the render began; the bounced tracks muted when asked; In / Out limits it. The WAV is read
back by frequency."""
import wave

import pytest
from test_deliver_stems import strength, tones, two_tracks  # noqa: F401  (tones is a fixture)

from pr7ve import bounce, build, deliver
from pr7ve.project import EditError


def test_the_bounce_holds_the_chosen_tracks(eng, tones, tmp_path):  # noqa: F811
    p, a2 = two_tracks(eng, tones)
    a3 = p.add_track("audio").id                     # empty: not offered
    assert [t for t, _n in bounce.candidates(p)] == ["a1", a2]
    job = bounce.job(p, ["a1", a2, a3], tmp_path)
    deliver.render(job)
    assert job.state == "done", job.note
    out = job.settings.path
    assert out.name == "Timeline 1 Bounce 1.wav"
    assert strength(out, 440) > 0.05 and strength(out, 2000) > 0.05
    only = bounce.job(p, [a2], tmp_path)             # the next name, one track
    assert only.settings.path.name == "Timeline 1 Bounce 2.wav"
    deliver.render(only)
    assert strength(only.settings.path, 2000) > 0.05 and strength(only.settings.path, 440) < 0.003
    assert not any(t.get("solo") for t in p.audio_tracks())  # the project is untouched


def test_in_out_and_placing(eng, tones, tmp_path):  # noqa: F811
    p, a2 = two_tracks(eng, tones)
    fps = p.rate
    job = bounce.job(p, ["a1"], tmp_path, (25, 74))
    assert (job.first, job.last) == (25, 74)
    deliver.render(job)
    with wave.open(str(job.settings.path)) as w:
        assert abs(w.getnframes() / w.getframerate() - 50 / fps) < 0.05
    info = build.probe(eng, str(job.settings.path))
    tid = bounce.place(p, str(job.settings.path), info, job.first, ["a1"], True)
    t = p.track(tid)
    assert len(t.clips) == 1 and t.clips[0].start == 25 and t.clips[0].frames == 50
    assert p.track("a1").hidden and not p.track(a2).hidden


def test_refusals(eng, tones, tmp_path):  # noqa: F811
    p, _a2 = two_tracks(eng, tones)
    with pytest.raises(EditError):
        bounce.job(p, [], tmp_path)
    with pytest.raises(EditError):
        bounce.job(p, ["v1"], tmp_path)


def test_window_bounce(qapp, tones, tmp_path):  # noqa: F811
    from pr7ve import settings
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    try:
        w.import_media([str(tones[0]), str(tones[1])])
        p = w.project
        a2 = p.add_track("audio").id
        lo, hi = list(p.media)[-2:]
        p.place(lo, None, "a1", 0)
        p.place(hi, None, a2, 0)
        w._rebuild()
        asked = []
        w.answers["bounce"] = lambda pl: asked.append(pl) or {"tracks": ["a1", a2], "mute": True,
                                                                "folder": str(tmp_path)}
        w.bounce_mix()
        assert [t for t, _n, on in asked[0]["tracks"]] == ["a1", a2] and all(on for *_x, on in asked[0]["tracks"])
        p = w.project
        new = p.audio_tracks()[-1]
        assert new.id not in ("a1", a2) and len(new.clips) == 1 and new.clips[0].start == 0
        path = p.media[new.clips[0].media].path
        assert strength(path, 440) > 0.05 and strength(path, 2000) > 0.05
        assert p.track("a1").hidden and p.track(a2).hidden and not new.hidden
        assert settings.get_bool("bounce_mute") is True
        w.undo()                                     # one step
        assert len(w.project.audio_tracks()) == 2 and not w.project.track("a1").hidden
    finally:
        w.player.stop()
        w.close()
