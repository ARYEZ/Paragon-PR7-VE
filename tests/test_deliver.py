"""Deliver: every render is read back from disk: its frames (the bands clip says which source frame each one is), its
size, codecs and sound; In / Out ranges, presets, the checks before a job is queued, the queue's stop."""
import array
import threading

import pytest
from conftest import band, close_to

from pr7ve import build, deliver, mlt
from pr7ve.deliver import Settings
from pr7ve.project import Project


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    for key in ("bands", "red"):
        p.add_media(media[key], build.probe(eng, media[key]))
    p.place("m1", "v1", "a1", 0)                       # bands 0..99 with its tone
    return p


def settings(tmp_path, **kw):
    return Settings(**{"name": "out", "folder": str(tmp_path), "hardware": False, **kw})


def codecs(p):
    """{"video": name, "audio": name} from the file's streams."""
    out = {}
    for i in range(int(p["meta.media.nb_streams"] or 0)):
        kind = p[f"meta.media.{i}.stream.type"]
        if kind:                                   # a MOV / MP4 timecode track (0.158.0) is a data stream: no type
            out[kind] = DECODERS.get(p[f"meta.media.{i}.codec.name"], p[f"meta.media.{i}.codec.name"])
    return out


# MLT 7.42 (Windows') names the decoder FFmpeg picked where 7.22 named the format: the same streams either way
DECODERS = {"libvpx-vp9": "vp9", "libvpx": "vp8", "libdav1d": "av1", "libaom-av1": "av1", "libopus": "opus"}


def peak(snd):
    return max((abs(x) for x in array.array("h", snd.s16)), default=0)


def test_in_out_range_renders_those_frames(eng, proj, tmp_path):
    s = settings(tmp_path, range="inout")
    job = deliver.make_job(proj, s, (20, 49))
    deliver.render(job)
    assert job.state == "done", job.note
    assert not list(tmp_path.glob("*.part*"))
    back = eng.media(tmp_path / "out.mp4")
    assert back.length == 30
    for k in (0, 9, 15, 29):
        assert close_to(back.picture(k).pixel(160, 90), band(20 + k)), k
    assert codecs(back) == {"video": "h264", "audio": "aac"}
    assert (int(back["width"]), int(back["height"])) == (320, 180)       # 0 x 0 = the timeline's size
    assert peak(back.sound(10)) > 3000


def test_bigger_size_scales_the_picture_and_its_position(eng, proj, tmp_path):
    v2, a2 = proj.add_track("video"), proj.add_track("audio")
    proj.place("m2", v2.id, a2.id, 0, 0, 29)
    red = v2.clips[0]
    proj.set_props([red.id], zoom=0.5, x=80.0)        # half size, 80 project pixels right: centred at x = 240 of 320
    deliver.render(job := deliver.make_job(proj, settings(tmp_path, width=640, height=360, range="all")))
    assert job.state == "done", job.note
    back = eng.media(tmp_path / "out.mp4")
    assert (int(back["width"]), int(back["height"])) == (640, 360)
    pic = back.picture(5, 640, 360)
    assert close_to(pic.pixel(480, 180), (255, 0, 0))          # 240 x 2
    assert close_to(pic.pixel(160, 180), band(5))               # the bands below, where the red isn't


def test_prores_master_in_mov_with_pcm(eng, proj, tmp_path):
    s = deliver.apply_preset(settings(tmp_path), "PRORES MASTER")
    assert deliver.preset_of(s) == "PRORES MASTER"
    deliver.render(job := deliver.make_job(proj, s))
    assert job.state == "done", job.note
    back = eng.media(tmp_path / "out.mov")
    assert codecs(back) == {"video": "prores", "audio": "pcm_s24le"}
    assert back.length == 100
    assert close_to(back.picture(77).pixel(160, 90), band(77))


def test_audio_only_is_a_wave_file_with_the_sound(eng, proj, tmp_path):
    s = deliver.apply_preset(settings(tmp_path), "AUDIO ONLY")
    deliver.render(job := deliver.make_job(proj, s))
    assert job.state == "done", job.note
    back = eng.media(tmp_path / "out.wav")
    assert codecs(back) == {"audio": "pcm_s24le"}
    assert peak(back.sound(40)) > 3000


@pytest.mark.parametrize("fmt, video, names", [("mp4", "h265", {"hevc"}), ("mkv", "av1", {"av1", "libdav1d", "libaom-av1"})])
def test_other_codecs(eng, proj, tmp_path, fmt, video, names):
    s = settings(tmp_path, format=fmt, video=video, quality=30)
    deliver.render(job := deliver.make_job(proj, s))
    assert job.state == "done", job.note
    back = eng.media(tmp_path / f"out.{fmt}")
    assert codecs(back)["video"] in names          # the decoder that reads it back names it
    assert close_to(back.picture(55).pixel(160, 90), band(55), tol=40)


def test_hardware_falls_back_to_software(eng, proj, tmp_path):
    deliver.render(job := deliver.make_job(proj, settings(tmp_path, hardware=True)))
    assert job.state == "done", job.note
    if job.encoder == "libx264":                   # no NVIDIA card here: said so, and the software encoder did it
        assert "NVENC" in job.note
    else:
        assert job.encoder == "h264_nvenc"
    assert codecs(eng.media(tmp_path / "out.mp4"))["video"] == "h264"


def test_problems_before_queueing(proj, tmp_path):
    ok = settings(tmp_path)
    assert deliver.problem(ok, proj) is None
    assert "ProRes" in deliver.problem(settings(tmp_path, video="prores"), proj)            # not in MP4
    assert "PCM" in deliver.problem(settings(tmp_path, audio="pcm"), proj)
    assert "folder" in deliver.problem(settings(tmp_path / "nowhere"), proj)
    assert "name" in deliver.problem(settings(tmp_path, name=" "), proj)
    assert "<" in deliver.problem(settings(tmp_path, name="a/b"), proj)
    assert "In or Out" in deliver.problem(settings(tmp_path, range="inout"), proj)
    assert deliver.problem(settings(tmp_path, range="inout"), proj, (10, None)) is None
    assert "empty" in deliver.problem(ok, Project(320, 180))


def test_presets_round_trip(tmp_path):
    for name in deliver.PRESETS:
        assert deliver.preset_of(deliver.apply_preset(settings(tmp_path), name)) == name
    assert deliver.preset_of(settings(tmp_path, quality=5)) == "CUSTOM"
    s = settings(tmp_path, range="inout", open_after=True)
    assert Settings.from_dict(s.to_dict()) == s


def test_a_job_renders_the_project_as_it_was_added(eng, proj, tmp_path):
    job = deliver.make_job(proj, settings(tmp_path))
    proj.delete([c.id for t in proj.video_tracks() + proj.audio_tracks() for c in t.clips], ripple=False)
    proj.place("m2", "v1", "a1", 0)                   # the timeline is red now
    deliver.render(job)
    assert close_to(eng.media(tmp_path / "out.mp4").picture(30).pixel(160, 90), band(30))


def test_queue_runs_jobs_in_turn_and_stop_leaves_no_file(eng, proj, tmp_path):
    q = deliver.Queue()
    seen = []
    q.changed = lambda job: seen.append(job and job.state)
    q.sync = True
    q.add(deliver.make_job(proj, settings(tmp_path, name="one")))
    q.add(deliver.make_job(proj, settings(tmp_path, name="two", range="inout"), (0, 9)))
    q.start()
    assert [j.state for j in q.jobs] == ["done", "done"]
    assert eng.media(tmp_path / "two.mp4").length == 10
    assert "rendering" in seen

    # a long job on the thread, stopped as soon as it has started
    long = Project(1920, 1080)
    long.add_media(proj.media["m1"].path, build.probe(eng, proj.media["m1"].path))
    for n in range(8):
        long.place("m1", "v1", "a1", n * 100)
    q2 = deliver.Queue()
    started = threading.Event()
    q2.changed = lambda job: job and job.done > 0 and started.set()
    q2.add(deliver.make_job(long, settings(tmp_path, name="long")))
    q2.start()
    assert started.wait(60)
    q2.stop()
    assert q2.jobs[0].state == "stopped"
    assert not (tmp_path / "long.mp4").exists()
    assert not list(tmp_path.glob("long*"))            # nor the .part file
