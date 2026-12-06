"""Proxies in the real window (offscreen): the media pool's right-click menu (Generate, Link, Unlink, Delete, Stop),
its badges, Playback > Proxy Handling, the viewer's PROXY note, auto-linking on import, the project's changed mark,
Proxy Settings and DELIVER's Use proxy media; each checked on the files and on the frames the timeline gives."""
import shutil
from pathlib import Path

import pytest
from conftest import band, close_to

from pr7ve import proxies, settings
from pr7ve.main_window import MainWindow
from pr7ve.sample import write


def green(px):
    return px[1] > 150 and px[0] < 50 and px[2] < 50


@pytest.fixture
def card(tmp_path, media):
    d = tmp_path / "card"
    d.mkdir()
    shutil.copy(media["bands"], d / "bands.mp4")
    shutil.copy(media["red"], d / "red.mp4")
    return d


@pytest.fixture
def win(qapp, card):
    settings.set("proxy_handling", "prefer")
    settings.set("proxy_format", "h264")              # quick to make in tests
    settings.set("proxy_size", "auto")
    settings.set("proxy_folder", "")
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.proxy.queue.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: None
    w.resize(1400, 900)
    w.show()
    w.import_media([str(card / "bands.mp4"), str(card / "red.mp4")])
    w.edit(lambda p: p.place(p.files()[0].id, "v1", "a1", 0, 0, 99), "Place")
    qapp.processEvents()
    yield w
    w.proxy.queue.stop()
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def bands(win):
    return win.project.files()[0]


def px(win, frame=40):
    return win.timeline.producer.picture(frame, 320, 180).pixel(160, 90)[:3]


def select(win, *media):
    sm = win.pool.view.selectionModel()
    sm.clearSelection()
    for i in range(win.pool.model.rowCount()):
        idx = win.pool.model.index(i)
        if idx.data(256).id in [m.id for m in media]:
            sm.select(idx, sm.SelectionFlag.Select)


def menu(win, choice):
    asked = []
    win.answers["pool_menu"] = lambda info: asked.append(info) or choice
    win.proxy.pool_menu(None)
    return asked[-1] if asked else None


def test_generate_from_the_pool_menu(win, qapp, card):
    m = bands(win)
    select(win, m)
    info = menu(win, "generate")
    assert info["usable"] and not info["linked"] and info["one"]
    qapp.processEvents()                                        # the queue's news arrives queued
    out = card / "Proxy" / "bands.mp4"
    assert m.proxy == str(out) and out.is_file()
    assert win.proxy.pool_state(m) == ("linked", 0.0)
    assert win.proxy.size_of(m.id) == (160, 90)                 # half of 320 x 180, automatically
    assert win.modified                                         # a link is a change to save
    assert win.proxy.viewer_note(40) == "PROXY · 160 × 90"
    assert close_to(px(win), band(40))                          # the proxy's frame 40 is the original's frame 40
    win.answers["save_path"] = str(card / "edit.pr7ve")
    assert win.save() and not win.modified
    info = menu(win, None)
    assert info["linked"]


def test_handling_and_unlink(win, qapp, card):
    m = bands(win)
    proxy = card / "Proxy" / "bands.mov"
    proxy.parent.mkdir()
    write(proxy, [("#00ff00", 100)], 440)                       # a stand-in that looks nothing like the original
    select(win, m)
    win.answers["proxy_file"] = str(proxy)
    menu(win, "link")
    assert m.proxy == str(proxy) and green(px(win))
    win.acts["proxy_originals"].trigger()                       # Prefer Camera Originals
    assert close_to(px(win), band(40)) and win.proxy.viewer_note(40) == ""
    assert win.acts["proxy_originals"].isChecked() and not win.acts["proxy_prefer"].isChecked()
    win.acts["proxy_off"].trigger()
    assert close_to(px(win), band(40))
    win.acts["proxy_prefer"].trigger()
    assert green(px(win)) and settings.get("proxy_handling") == "prefer"
    win.edit(lambda p: p.trim(p.video_tracks()[0].clips[0].id, "out", -10), "Trim")
    win.undo()                                                  # Undo doesn't take the link away
    assert bands(win).proxy == str(proxy) and green(px(win))
    menu(win, "unlink")
    assert bands(win).proxy == "" and close_to(px(win), band(40)) and proxy.exists()


def test_link_refuses_another_clip(win, card, media):
    m = bands(win)
    select(win, m)
    win.answers["proxy_file"] = str(card / "red.mp4")          # 60 frames: not bands' 100
    menu(win, "link")
    assert m.proxy == "" and "doesn't match" in win.said[-1][1]


def test_delete_proxy_media(win, qapp, card):
    m = bands(win)
    select(win, m)
    menu(win, "generate")
    qapp.processEvents()
    out = Path(m.proxy)
    assert out.is_file()
    win.answers["proxy_delete"] = False
    menu(win, "delete")
    assert out.is_file() and m.proxy
    win.answers["proxy_delete"] = True
    menu(win, "delete")
    assert not out.exists() and bands(win).proxy == "" and close_to(px(win), band(40))
    assert not any("proxy" in k for k in win.sources)          # nothing holds the file open (Windows)


def test_auto_link_on_import_and_open(qapp, card, tmp_path):
    proxy = card / "Proxy" / "bands.mov"
    proxy.parent.mkdir()
    write(proxy, [("#00ff00", 100)], 440)
    settings.set("proxy_handling", "prefer")
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.answers["say"] = lambda kind, text: None
    try:
        w.import_media([str(card / "bands.mp4")])
        assert w.project.files()[0].proxy == str(proxy)
        w.edit(lambda p: p.place(p.files()[0].id, "v1", "a1", 0, 0, 99), "Place")
        assert green(px(w))
        w.answers["save_path"] = str(tmp_path / "p.pr7ve")
        w.save_as()
        w.project.files()[0].proxy = ""                         # an older project: no link saved
        w.project.save(tmp_path / "old.pr7ve")
        w.answers["unsaved"] = "discard"
        w.open_project(str(tmp_path / "old.pr7ve"))
        assert w.project.files()[0].proxy == str(proxy) and green(px(w)) and not w.modified
    finally:
        w.answers["unsaved"] = "discard"
        w.close()


def test_pictures_and_sound_get_no_proxy(win, qapp, card, media):
    shutil.copy(media["blue"], card / "blue.mp4")
    snd = card / "tone.wav"
    from pr7ve import mlt
    e = mlt.Engine(320, 180, (25, 1))
    t = e.tone(440, 50)
    t.render(str(snd), vn=1, f="wav", acodec="pcm_s16le")
    e.close()
    added = win.import_media([str(snd)])
    select(win, added[0])
    info = menu(win, "generate")
    assert not info["usable"] and added[0].proxy == ""


def test_settings_and_badges(win, qapp, card):
    win.answers["proxy_settings"] = {"format": "prores", "size": "quarter", "folder": str(card / "elsewhere")}
    win.proxy.settings_dialog()
    m = bands(win)
    win.proxy.queue.sync = False                                # watch it go through the states
    select(win, m)
    menu(win, "generate")
    assert win.proxy.pool_state(m)[0] in ("waiting", "making", "linked")
    from conftest import wait
    assert wait(lambda: m.proxy != "", 30)
    out = Path(m.proxy)
    assert out.parent == card / "elsewhere" and out.suffix == ".mov" and out.name.startswith("bands-")
    assert win.proxy.size_of(m.id) == (80, 46)                 # a quarter of 320 x 180, even numbers
    assert "GENERATING" not in win.status_left.text()
    win.pool.view.viewport().grab()                             # the badge paints


def test_deliver_checkbox(win):
    win.show_page("DELIVER")
    box = win.deliver.use_proxies
    assert not box.isChecked() and not win.deliver.settings.use_proxies
    box.setChecked(True)
    assert win.deliver.settings.use_proxies
