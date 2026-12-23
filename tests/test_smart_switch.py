"""Smart Switch (0.420.0), as Resolve 20's multicam Smart Switch (sound only): two cameras with their own mics take
turns talking; the multicam clip's picture is cut to whoever talks, a short cough doesn't cut, the sound stays as it
is. Real files, real window, one Undo step."""
import subprocess

import numpy as np
import pytest

from pr7ve import build, multicam, smartswitch
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError, Project

FPS = 25


def camera(path, colour, loud):
    """8 s of `colour` with a 440 Hz voice at full level where `loud` (an ffmpeg expression of t) is true."""
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c={colour}:s=160x90:r={FPS}:d=8",
                    "-f", "lavfi", "-i", "sine=f=440:r=48000:d=8", "-af", f"volume='if({loud},1,0.01)':eval=frame",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(path)], check=True)


@pytest.fixture
def cams(tmp_path):
    a, b = tmp_path / "host.mp4", tmp_path / "guest.mp4"
    camera(a, "red", "lt(t,3)+between(t,6,8)")            # the host talks 0-3 s and 6-8 s
    camera(b, "blue", "between(t,3,6)+between(t,7.2,7.5)")  # the guest 3-6 s, and coughs at 7.2 s
    return str(a), str(b)


def test_plan_follows_the_talker():
    lv = np.full((2, 200), -60.0)
    lv[0, :75] = -6
    lv[1, 75:150] = -6
    lv[0, 150:] = -6
    lv[1, 180:188] = 0                                     # a short loud cough
    assert smartswitch.plan(lv, FPS) == [(0, 0), (75, 1), (150, 0)]


def test_the_window_cuts_the_picture(qapp, eng, cams):
    w = MainWindow(audio=False)
    w._autosave.stop()
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    try:
        p = Project(320, 180)
        for path in cams:
            p.add_media(path, build.probe(eng, path))
        mc = multicam.make(p, ["m1", "m2"], "in", "Interview")
        p.place(mc.id, "v1", "a1", 0, 0, mc.frames - 1)
        w._load_project(p)
        steps = len(w.history.undo_stack)
        w.smart_switch()
        v = sorted(w.project.track("v1").clips, key=lambda c: c.start)
        cuts = [(c.start, multicam.angle_of(c)) for c in v]
        assert [a for _s, a in cuts] == [0, 1, 0], cuts
        assert abs(cuts[1][0] - 75) <= 8 and abs(cuts[2][0] - 150) <= 8, cuts
        assert [multicam.angle_of(c) for c in w.project.track("a1").clips] == [0]    # the sound isn't cut
        assert len(w.history.undo_stack) == steps + 1 and "2 cuts" in w.said[-1][1]
        w.undo()
        assert len(w.project.track("v1").clips) == 1
        w.tl.selected = set()
        w.seek(500)
        w.smart_switch()
        assert "multicam" in w.said[-1][1]
    finally:
        w.answers["unsaved"] = "discard"
        w.close()


def test_refused_on_plain_clips():
    p = Project()
    p.add_media("/x/a.mov", {"frames": 50, "width": 320, "height": 180, "video": True, "audio": True})
    p.place("m1", "v1", "a1", 0, 0, 49)
    with pytest.raises(EditError, match="multicam"):
        smartswitch.apply(p, p.tracks[0].clips[0].id, {})
