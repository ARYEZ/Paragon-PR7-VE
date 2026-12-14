"""The engine test: MLT through ctypes builds a timeline, plays it frame by frame, renders it, reads it back."""
import array
import json
import shutil
import subprocess

import pytest

from pr7ve import mlt


@pytest.fixture
def eng():
    e = mlt.Engine(320, 180, (25, 1))
    yield e
    e.close()


def close_to(px, rgb, tol=24):
    return all(abs(a - b) <= tol for a, b in zip(px[:3], rgb))


def two_clips(eng):
    track = eng.playlist()
    track.append(eng.colour("#ff0000", 50))
    track.append(eng.colour("#0000ff", 50))
    return track


def test_cut_then_dissolve(eng):
    track = two_clips(eng)
    assert track.length == 100
    assert close_to(track.picture(10).pixel(160, 90), (255, 0, 0))
    assert close_to(track.picture(60).pixel(160, 90), (0, 0, 255))
    track.dissolve(0, 10)                                  # the clips overlap for 10 frames
    assert track.length == 90 and track.count == 3        # clip, mix, clip
    mid = track.picture(45).pixel(160, 90)                # the dissolve's middle: half red, half blue
    assert 90 < mid[0] < 170 and 90 < mid[2] < 170 and mid[1] < 30, mid
    assert close_to(track.picture(85).pixel(160, 90), (0, 0, 255))


def test_trim_and_gap(eng):
    track = eng.playlist()
    track.append(eng.colour("#ff0000", 100), 20, 39)       # 20 frames out of 100
    track.gap(10)
    track.append(eng.colour("#ffffff", 5))
    assert track.length == 35
    bg = eng.playlist()                                     # a timeline's black background (Shotcut's track 0)
    bg.append(eng.colour("#000000", 35))
    tl = eng.tractor([bg, track])
    tl.plant(eng.transition("affine"), 0, 1)
    assert close_to(tl.picture(10).pixel(5, 5), (255, 0, 0))
    assert close_to(tl.picture(25).pixel(5, 5), (0, 0, 0))     # the gap shows the black background
    assert close_to(tl.picture(32).pixel(5, 5), (255, 255, 255))


def test_two_tracks_picture_in_picture_and_mixed_sound(eng):
    v1 = eng.playlist()
    v1.append(eng.colour("#ff0000", 25))
    v2 = eng.playlist()
    v2.append(eng.colour("#ffffff", 25))
    a1 = eng.playlist()
    a1.append(eng.tone(440, 25))
    tl = eng.tractor([v1, v2, a1])
    tl.plant(eng.transition("affine", rect="0 0 50% 50% 100%"), 0, 1)   # V2 small in the top left corner
    tl.plant(eng.transition("mix", always_active=1, sum=1), 0, 2)       # A1's sound into the mix
    pic = tl.picture(5)
    assert close_to(pic.pixel(40, 40), (255, 255, 255))     # V2 over V1, top left quarter
    assert close_to(pic.pixel(280, 150), (255, 0, 0))       # V1 elsewhere
    snd = tl.sound(5)
    assert snd.channels == 2 and snd.samples == 48000 // 25
    peak = max(abs(s) for s in array.array("h", snd.s16))
    assert peak > 1000                                       # the tone is heard


@pytest.mark.skipif(not shutil.which("ffprobe"), reason="needs ffprobe")
def test_render_and_read_back(eng, tmp_path):
    track = two_clips(eng)
    track.dissolve(0, 10)
    a = eng.playlist()
    a.append(eng.tone(440, 90))
    tl = eng.tractor([track, a])
    tl.plant(eng.transition("mix", always_active=1, sum=1), 0, 1)
    out = tmp_path / "out.mp4"
    seen = []
    tl.render(out, progress=lambda pos, total: seen.append(pos))
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(out)],
                                     capture_output=True, text=True, check=True).stdout)
    kinds = {s["codec_type"]: s for s in info["streams"]}
    assert kinds["video"]["codec_name"] == "h264" and kinds["video"]["width"] == 320
    assert kinds["audio"]["codec_name"] == "aac"
    assert int(kinds["video"]["nb_frames"]) == 90
    back = eng.media(out)                                   # FFmpeg decoding through MLT
    assert back.length == 90
    assert close_to(back.picture(10).pixel(160, 90), (255, 0, 0), 30)
    assert close_to(back.picture(80).pixel(160, 90), (0, 0, 255), 30)
    assert max(abs(s) for s in array.array("h", back.sound(30).s16)) > 1000
    # progress is the render's position as a number (0.57.0: reading it as text raced with the render thread)
    assert seen and all(isinstance(s, int) and 0 <= s <= 90 for s in seen) and seen == sorted(seen)


def test_scaling_keeps_full_range_rgb(media):
    """A 320 x 180 clip shown at another size keeps its colours. Windows' MLT 7.42 scaled our frames into video-range
    RGB (red 253 -> 231, and a cache read back at the viewer's size lost it twice) until the engine had our scaler."""
    for size in ((320, 180), (1920, 1080)):
        e = mlt.Engine(*size, (25, 1))
        red = e.media(str(media["red"]))
        got = [red.picture(5, w, h).pixel(w // 2, h // 2)[:3] for w, h in ((320, 180), (1920, 1080), (640, 360))]
        assert all(abs(a - b) <= 6 for g in got for a, b in zip(g, got[0])), (size, got)
        assert got[0][0] > 240, got


def test_scaled_clips_in_a_timeline_keep_their_colours(media):
    """Inside a timeline MLT scales each clip to the frame asked for: a 320 x 180 clip in a 1920 x 1080 project, seen
    at three sizes, keeps the colour it has at its own size (Windows' MLT 7.42 squeezed it until 0.131.0)."""
    from pr7ve import build
    from pr7ve.project import Project
    e = mlt.Engine(1920, 1080, (25, 1))
    p = Project(1920, 1080)
    m = p.add_media(media["red"], build.probe(e, media["red"]))
    p.place(m.id, p.video_tracks()[0].id, None, 0)
    native = e.media(str(media["red"])).picture(5, 320, 180).pixel(160, 90)[:3]
    tl = build.Timeline(e, p).producer
    for w, h in ((1920, 1080), (640, 360), (400, 300)):
        got = tl.picture(5, w, h).pixel(w // 2, h // 2)[:3]
        assert all(abs(a - b) <= 6 for a, b in zip(got, native)), ((w, h), got, native)
