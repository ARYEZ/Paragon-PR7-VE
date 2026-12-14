"""The media pool's Replace Selected Clip (Resolve's): another file for a clip, every edit kept, refused when the new
file can't play what the timelines use. Reveal in File Explorer asks the system to show the file. Real files (bands
100 frames with sound, red 60 with sound, blue 60 without), rendered."""
import shutil

import pytest

from pr7ve import build, replaceclip, subclips
from pr7ve.project import EditError, Project
from test_color import win  # noqa: F401  (bands at 0..99, red at 100..159)


def red_at(eng, p, frame):
    tl = build.Timeline(eng, p)
    r, g, b = tl.producer.picture(frame).pixel(160, 90)[:3]
    tl.close()
    return r > 200 and g < 60 and b < 60


def test_replace_keeps_the_edit_and_plays_the_new_file(eng, media):
    p = Project(320, 180)
    m = p.add_media(str(media["bands"]), build.probe(eng, str(media["bands"])))
    p.place(m.id, "v1", "a1", 10, 5, 44)                     # frames 5..44 of the file at 10
    p.track("v1").clips[0].props["volume"] = -6.0
    assert not red_at(eng, p, 20)
    name = replaceclip.replace(p, m.id, str(media["red"]), build.probe(eng, str(media["red"])))
    assert name == "red.mp4" and m.path == str(media["red"]) and m.frames == 60
    c = p.track("v1").clips[0]
    assert (c.start, c.src_in, c.src_out, c.props["volume"]) == (10, 5, 44, -6.0)     # the edit is the same
    assert red_at(eng, p, 20)                                # ... and plays the new file


def test_replace_refuses_what_the_new_file_cannot_play(eng, media):
    p = Project(320, 180)
    m = p.add_media(str(media["bands"]), build.probe(eng, str(media["bands"])))
    p.place(m.id, "v1", "a1", 0, 0, 79)                      # 80 frames used
    red = build.probe(eng, str(media["red"]))
    with pytest.raises(EditError, match="60 frames"):
        replaceclip.replace(p, m.id, str(media["red"]), red)
    p2 = Project(320, 180)
    m2 = p2.add_media(str(media["bands"]), build.probe(eng, str(media["bands"])))
    p2.place(m2.id, "v1", "a1", 0, 0, 20)
    with pytest.raises(EditError, match="no sound"):
        replaceclip.replace(p2, m2.id, str(media["blue"]), build.probe(eng, str(media["blue"])))
    assert m2.path == str(media["bands"])                    # nothing changed
    sub = subclips.make(p2, m2.id, 30, 39)                   # a subclip counts: frames 30..39 of the file
    assert replaceclip.needs(p2, m2.id)["frames"] == 40
    replaceclip.replace(p2, m2.id, str(media["red"]), red)
    assert p2.media[sub.id].path == str(media["red"])         # the subclip follows its file


def test_reveal_command():
    cmd = replaceclip.reveal_command("C:/Shoot/a.mp4", "win32")
    assert cmd[0] == "explorer.exe" and cmd[1].startswith("/select,")
    assert replaceclip.reveal_command("/x/a.mp4", "linux") is None


def test_pool_menu_replaces_undoes_and_reveals(win, media, tmp_path):  # noqa: F811
    take2 = tmp_path / "take2.mp4"
    shutil.copy(media["bands"], take2)
    win.pool.reveal(["m1"])
    seen = {}
    win.answers["pool_menu"] = lambda info: seen.update(info) or "replace"
    win.answers["replace_clip"] = str(take2)
    win.proxy.pool_menu(None)
    assert seen["replace"] and seen["reveal"]
    m = win.project.media["m1"]
    assert m.path == str(take2) and m.name == "take2.mp4"
    assert [(c.media, c.start) for c in win.project.track("v1").clips] == [("m1", 0), ("m2", 100)]
    win.undo()
    assert win.project.media["m1"].path == str(media["bands"])
    win.answers["replace_clip"] = str(media["red"])           # 60 frames: the timeline uses 100
    win.proxy.pool_menu(None)
    assert win.project.media["m1"].path == str(media["bands"]) and "60 frames" in win.said_list[-1]
    shown = []
    win.answers["pool_menu"] = "reveal"
    win.answers["reveal"] = lambda path: shown.append(path) or True
    win.proxy.pool_menu(None)
    assert shown == [str(media["bands"])]
