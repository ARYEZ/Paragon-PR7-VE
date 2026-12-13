"""Split Screen (Resolve's COLOR page): the viewer tiled with the chosen clips or the current clip's grade versions;
each tile read back from the painted picture."""
from PySide6.QtCore import QSize

from test_color import settle, win  # noqa: F401  (the COLOR page's window fixture)
from test_nodes_window import color_page, grey, red

from pr7ve import splitscreen
from pr7ve.project import Clip, Project


def test_grid_and_cells():
    assert [splitscreen.grid(n) for n in (1, 2, 3, 4, 5, 7, 10, 16, 40)] == \
        [(1, 1), (2, 1), (2, 2), (2, 2), (3, 2), (3, 3), (4, 3), (4, 4), (4, 4)]
    cells = splitscreen.cells(4, 1600, 900)
    assert len(cells) == 4
    for x, y, w, h in cells:                              # every tile keeps the frame's shape, inside the frame
        assert abs(w / h - 16 / 9) < 0.02 and x >= 0 and y >= 0 and x + w <= 1600 and y + h <= 900
    assert cells[0][0] < cells[1][0] and cells[0][1] < cells[2][1]
    assert len(splitscreen.cells(40, 320, 180)) == splitscreen.MAX_TILES


def test_clip_ids_and_frames():
    p = Project()
    a = p.add_media("/x/a.mp4", {"frames": 500, "video": True})
    v = p.track("v1")
    for i in range(6):
        v.clips.append(Clip(f"c{i}", a.id, i * 10, 0, 9))
    assert splitscreen.clip_ids(p, ["c4", "c1"], "c0") == ["c1", "c4"]          # chosen, in timeline order
    assert splitscreen.clip_ids(p, ["c4"], "c1") == ["c1", "c2", "c3", "c4"]   # one chosen: current + following
    assert splitscreen.clip_ids(p, [], None) == []
    c = v.clips[2]
    assert splitscreen.frame_for(c, 25) == 25 and splitscreen.frame_for(c, 90) == 25


def tile_centres(win):
    img = win.color.split_screen_image(QSize(320, 180))
    assert img is not None
    cells = splitscreen.cells(len(win.color.tiled), 320, 180)
    return [img.pixelColor(x + w // 2, y + h // 3).getRgb()[:3] for x, y, w, h in cells]


def test_clips_mode(win):
    clip = color_page(win)
    first = win.project.track("v1").clips[0]
    win.acts["splitscreen"].trigger()
    assert win.color.split_on and win.color.splitscreen_key.isChecked() and win.acts["splitscreen"].isChecked()
    settle(win)
    ids = [i for i, _ in win.color.tiled]
    assert ids[0] == clip.id and first.id not in ids      # the current clip and the ones after it
    assert red(tile_centres(win)[0])
    win.tl.selected = {first.id, clip.id}                 # two chosen: just those, in timeline order
    pics = tile_centres(win)
    assert [i for i, _ in win.color.tiled] == [first.id, clip.id]
    assert red(pics[1]) and not red(pics[0])
    assert win.color.tiled[0][1].startswith("1  ")
    win.acts["splitscreen"].trigger()                     # off: the plain viewer again
    assert not win.color.split_on and not win.acts["splitscreen"].isChecked()


def test_versions_mode(win):
    color_page(win)
    win.color.set_value("saturation", 0.0)                # Version 1 grey
    settle(win)
    win.acts["cleanversion"].trigger()                    # Version 2 clean: red
    settle(win)
    win.acts["splitmode_versions"].trigger()
    assert win.color.split_on and win.color.split_mode == "versions"
    assert win.acts["splitmode_versions"].isChecked() and not win.acts["splitmode_clips"].isChecked()
    pics = tile_centres(win)
    assert [label for _, label in win.color.tiled] == ["VERSION 1", "VERSION 2"]
    assert grey(pics[0]) and red(pics[1])
    win.acts["splitmode_clips"].trigger()
    assert win.color.split_mode == "clips" and win.color.split_on
