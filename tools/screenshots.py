"""Screenshots of the real window on generated media: QT_SCALE_FACTOR=2 python tools/screenshots.py OUT_DIR

The footage: the mock-up's made-up sunsets as pictures (drawn by tools/mockup.py's `scene`) and colour-band clips
with a tone, written by the engine (pr7ve/sample.py)."""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from PySide6.QtCore import QRectF, QSettings  # noqa: E402
from PySide6.QtGui import QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

out = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/screens")
out.mkdir(parents=True, exist_ok=True)
QSettings.setDefaultFormat(QSettings.Format.IniFormat)               # never the real settings
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, tempfile.mkdtemp())
os.environ["PARAGON_FAMILY_FILE"] = os.path.join(tempfile.mkdtemp(), "finish")
os.environ["PR7VE_DATA"] = tempfile.mkdtemp(prefix="pr7ve-data-")    # never the real power bins

import mockup  # noqa: E402  (its QApplication, fonts and `scene`)
from pr7ve import sample, smartbins, theme  # noqa: E402
from pr7ve.main_window import MainWindow  # noqa: E402

app = QApplication.instance()
media = Path(tempfile.mkdtemp(prefix="pr7ve-shots-"))
stills = []
for i, v in enumerate((0.05, 0.3, 0.55, 0.8)):
    img = QImage(1280, 720, QImage.Format.Format_RGB32)
    p = QPainter(img)
    mockup.scene(p, QRectF(0, 0, 1280, 720), v)
    p.end()
    path = media / f"A00{i + 1}_C00{i + 3}.png"
    img.save(str(path))
    stills.append(path)
# demo clips in the family's hues only (the tests' colour bands include green)
FAMILY = ["#DE0639", "#D42E2A", "#CF5C1C", "#CD6619", "#F4B49A", "#3A1E16"]
sample.write(media / "B_ROLL_0031.mp4", [(c, 40) for c in FAMILY], 440, (640, 360))
sample.write(media / "first_dance.mp4", [(c, 70) for c in reversed(FAMILY)], 330, (640, 360))

theme.set_finish("obsidian")
w = MainWindow(audio=False)
w.analyser.sync = True
w.answers["say"] = lambda *a: None
w.resize(1640, 1000)
w.show()
added = w.import_media([str(p) for p in stills] + [str(media / "B_ROLL_0031.mp4"), str(media / "first_dance.mp4")])
ids = {m.name: m.id for m in added}
for s in stills:
    w.append_media(ids[s.name])
p = w.project
v1 = p.track("v1").clips
w.edit(lambda p: [p.trim(c.id, "in", 25) for c in p.track("v1").clips[1:]] and None)       # handles for dissolves
w.edit(lambda p: p.move([c.id for c in p.track("v1").clips[1:2]], -25))
w.edit(lambda p: p.add_track("audio"))
w.tl.place(ids["first_dance.mp4"], w.project.audio_tracks()[1].id, 0)        # the music on A2
w.edit(lambda p: p.add_track("video"))
w.tl.place(ids["B_ROLL_0031.mp4"], w.project.video_tracks()[1].id, 60)        # its own sound goes to A1
w.edit(lambda p: p.set_props([w.project.video_tracks()[1].clips[0].id], zoom=0.4, x=520.0, y=270.0))
second = w.project.track("v1").clips[1]
w.tl.selected = set(w.project.linked([second.id]))
w._selection_changed()
w.tl.fit()
w.seek(140)
app.processEvents()
w.grab().save(str(out / "1_edit.png"))
theme.set_finish("aurora")
w.restyle()
app.processEvents()
w.grab().save(str(out / "1_edit_aurora.png"))

# COLOR: the mock-up's state: clip 3 of 5 under the playhead, graded (warm gain, lifted blacks, an S curve), split on
theme.set_finish("obsidian")
w.restyle()
w.show_page("COLOR")
c = w.color
clips = c.video_clips()
c.choose(clips[0].id)
c.set_value("saturation", 1.2)
c.choose(clips[2].id)
c.set_value("gain", (1.12, 1.0, 0.9))
c.set_value("lift", (0.03, 0.0, -0.02))
c.set_value("contrast", 1.15)
c.set_value("curve_y", ((0.25, 0.2), (0.75, 0.82)))
w._grade_timer.stop()
w._rebuild()
c.split_key.click()
c.scope_keys["waveform"].click()
app.processEvents()
w.grab().save(str(out / "2_color.png"))
theme.set_finish("aurora")
w.restyle()
app.processEvents()
w.grab().save(str(out / "2_color_aurora.png"))
theme.set_finish("obsidian")
w.restyle()

# AUDIO: the mock-up's mix: A1 with EQ and compression, the music on A2 ducked by volume points with fades, effects on
# A3; two seconds really played so the meters and the loudness are the engine's
c.split_key.click()
sample.write(media / "door_close.mp4", [("#3A1E16", 75)], 1200, (320, 180))
w.edit(lambda p: p.add_track("audio"))
a1, a2, a3 = (t.id for t in w.project.audio_tracks())
door = w.import_media([str(media / "door_close.mp4")])[0]
w.tl.place(door.id, a3, 200)
music = w.project.track(a2).clips[0]
fps = int(w.project.rate)
w.edit(lambda p: p.set_props([music.id], fade_in=3 * fps, fade_out=2 * fps,
                             points=((4 * fps, 0.0), (5 * fps, -9.0), (9 * fps, -9.0), (10 * fps, 0.0))))
w.edit(lambda p: p.set_track_props(a1, eq_hp=80.0, eq1_freq=180.0, eq1_gain=-3.0, eq3_freq=3200.0, eq3_gain=2.5,
                                   eq3_q=1.4, eq4_freq=10000.0, eq4_gain=1.5, comp_on=True, comp_threshold=-24.0,
                                   comp_ratio=3.0))
w.edit(lambda p: p.set_track_props(a2, fader=-2.0, pan=-0.2, eq_hp=60.0, eq2_freq=900.0, eq2_gain=-2.0))
w.edit(lambda p: p.set_track_props(a3, fader=-4.5, pan=0.35))
w.show_page("AUDIO")
au = w.audio
au.choose(a2, "EQ")
w.tl.selected = {music.id}
w._selection_changed()
w.seek(6 * fps)
w.player.play(1.0)
import time  # noqa: E402
end = time.time() + 2.0
while time.time() < end:
    app.processEvents()
    time.sleep(0.01)
w.player._halt.set()                     # freeze the meters where they are (no stop: that drops them)
w.player._thread.join()
app.processEvents()
au.tl.fit()
app.processEvents()
w.grab().save(str(out / "4_audio.png"))
theme.set_finish("aurora")
w.restyle()
app.processEvents()
w.grab().save(str(out / "4_audio_aurora.png"))
theme.set_finish("obsidian")
w.restyle()
w.player._thread = None
w.player.stop()

# TITLES: the mock-up's state: the Effects library open, a lower third on its own track, selected, its box in the viewer
w.show_page("EDIT")
w.show_left("EFFECTS")
w.edit(lambda p: p.add_track("video"))
top = w.project.video_tracks()[-1].id
w.tl.place_title("lower_left", top, 90)
t = w.project.track(top).clips[0]
w.edit(lambda p: p.set_props([t.id], text="Ana Lopez\nMaid of honour"))
w.tl.selected = {t.id}
w._selection_changed()
w._rebuild()
w.seek(140)
app.processEvents()
w.grab().save(str(out / "5_titles.png"))
theme.set_finish("aurora")
w.restyle()
app.processEvents()
w.grab().save(str(out / "5_titles_aurora.png"))
theme.set_finish("obsidian")
w.restyle()
w.show_left("MEDIA POOL")

# KEYFRAMES: the mock-up's state: a clip pushed in and drifting, its KEYFRAMES lane open, the motion path in the viewer
c = w.project.track("v1").clips[1]
a, b = c.start + 5, c.start + min(c.frames - 5, 70)
w.tl.selected = {c.id}
w._selection_changed()
w.seek(a)
w.toggle_key("video", "zoom")
w.toggle_key("video", "x")
w.toggle_key("video", "y")
w.toggle_key("video", "opacity")
w.seek((a + b) // 2)
w.inspector.begin.emit()
w.inspector.change.emit("video", "x", -120.0)
w.inspector.change.emit("video", "y", 90.0)
w.seek(b)
w.inspector.begin.emit()
for key, value in (("zoom", 1.35), ("x", 180.0), ("y", -40.0)):
    w.inspector.change.emit("video", key, value)
w.edit(lambda p: p.set_key_ease(c.id, "zoom", a - c.start, "inout"))
w.tl.keys_open = c.id
w._rebuild()
w._selection_changed()
w.seek((a + b) // 2)
app.processEvents()
w.grab().save(str(out / "6_keyframes.png"))
theme.set_finish("aurora")
w.restyle()
app.processEvents()
w.grab().save(str(out / "6_keyframes_aurora.png"))
theme.set_finish("obsidian")
w.restyle()
w.tl.keys_open = None

# SPEED: the mock-up's state: a clip with its retime controls open, 100 % then a slow 50 % stretch, a freeze and a fast
# 200 % end; the inspector's SPEED section on the slow stretch
c = next(c for t in w.project.video_tracks() for c in t.clips if not w.project.media[c.media].still)
w.tl.selected = {c.id}
w._selection_changed()
n = c.frames
for rel in (n // 4, n // 2, 3 * n // 4):
    w.edit(lambda p, f=c.start + rel: p.retime(c.id, "add_point", f), "Add speed point")
w.edit(lambda p: p.retime(c.id, "segment", c.start + n // 4, 50.0), "Change speed")
c = w.project.find(c.id)[1]
pts = __import__("pr7ve.speed", fromlist=["points"]).points(c)
w.edit(lambda p: p.retime(c.id, "freeze", c.start + pts[1]), "Freeze frame")
w.edit(lambda p: p.retime(c.id, "segment", c.start + pts[2], 200.0), "Change speed")
w.toggle_retime()
w.seek(c.start + pts[0] + 6)
app.processEvents()
w._selection_changed()
w.grab().save(str(out / "7_speed.png"))
theme.set_finish("aurora")
w.restyle()
app.processEvents()
w.grab().save(str(out / "7_speed_aurora.png"))
theme.set_finish("obsidian")
w.restyle()
w.tl.retime_ids.clear()

# TRANSITIONS: the mock-up's state: an edge wipe at 30 degrees chosen (the inspector's TRANSITION section, the viewer
# halfway through it), a dissolve, a dip and a push on V1's other cuts, the Effects library on TRANSITIONS
from pr7ve import transitions  # noqa: E402
v1 = w.project.track("v1")
cuts = [c for c in v1.clips if any(x.end == c.start for x in v1.clips)]
for c, k in zip(cuts, ("edge", "dissolve", "dip", "push")):
    w.edit(lambda p, c=c, k=k: p.set_transition(c.id, 25, **{**transitions.DEFAULTS, "tr_kind": k,
                                                              "tr_angle": 30.0 if k == "edge" else 0.0}), "Transition")
    for i in w.project.linked([c.id]):
        if w.project.find(i)[0].kind == "audio" and any(x.end == w.project.find(i)[1].start
                                                         for x in w.project.find(i)[0].clips):
            w.edit(lambda p, i=i: p.set_transition(i, 25), "Cross fade")
w.show_left("EFFECTS")
w.effects.show_tab("TRANSITIONS")
w.choose_transition(cuts[0].id)
w.seek(cuts[0].start + 1)
app.processEvents()
w._selection_changed()
w.grab().save(str(out / "8_transitions.png"))
theme.set_finish("aurora")
w.restyle()
app.processEvents()
w.grab().save(str(out / "8_transitions_aurora.png"))
theme.set_finish("obsidian")
w.restyle()
w.choose_transition(None)
w.show_left("MEDIA POOL")

# EFFECTS: a vignette and a mosaic on a V1 clip (the inspector's EFFECTS section, the viewer showing both), the Effects
# library on EFFECTS
from pr7ve import fx  # noqa: E402
fxc = w.project.track("v1").clips[1]
w.edit(lambda p: (fx.add(p, fxc.id, "vignette"), fx.add(p, fxc.id, "mosaic")), "Effects")
w.tl.selected = {fxc.id}
w.seek(fxc.start + fxc.frames // 2)
w.show_left("EFFECTS")
w.effects.show_tab("EFFECTS")
app.processEvents()
w._selection_changed()
app.processEvents()
w.grab().save(str(out / "8b_effects.png"))
w.show_left("MEDIA POOL")

# PROXIES: B_ROLL's proxy made for real (DNxHR LB, a Proxy folder beside it) and playing in the viewer; first_dance's
# being made (a job shown part way); the media pool's badges and the status line
from pr7ve import proxies  # noqa: E402
w.proxy.queue.sync = True
w.proxy.generate([ids["B_ROLL_0031.mp4"]])
app.processEvents()
fd = w.project.media[ids["first_dance.mp4"]]
busy = proxies.Job(fd.id, fd.name, fd.path, str(proxies.target(fd.path)), 320, 180, (25, 1), frames=fd.frames,
                   state="making", done=int(fd.frames * 0.42))
w.proxy.queue.jobs.append(busy)
w.tl.selected = set(w.project.linked([w.project.video_tracks()[1].clips[0].id]))
w._selection_changed()
w.tl.selected.clear()
w._selection_changed()
w.seek(80)
w.pool.view.scrollToBottom()                     # the two clips with proxies
app.processEvents()
w._sync()
app.processEvents()                              # the viewer note's label takes its new width
w.grab().save(str(out / "9_proxies.png"))
theme.set_finish("aurora")
w.restyle()
app.processEvents()
w.grab().save(str(out / "9_proxies_aurora.png"))
theme.set_finish("obsidian")
w.restyle()
w.proxy.queue.jobs.remove(busy)

# PASTE ATTRIBUTES (Alt+V): the dialog for B_ROLL's settings copied, in both finishes
from pr7ve.paste_dialog import PasteAttributesDialog  # noqa: E402
for fin in ("obsidian", "aurora"):
    theme.set_finish(fin)
    w.restyle()
    pa = PasteAttributesDialog(w, "B_ROLL_0031.mp4", True, True)
    pa.show()
    app.processEvents()
    pa.grab().save(str(out / ("10_paste_attributes.png" if fin == "obsidian" else "10_paste_attributes_aurora.png")))
    pa.close()
theme.set_finish("obsidian")
w.restyle()

# TRIM EDIT MODE (T): V chose the cut nearest the playhead on V1 and it's rolling (orange bars on both sides, on the
# sound's cut too), the status line's keys
from pr7ve import trims  # noqa: E402
w.set_tool("trim")
w.seek(int(w.project.rate * 6))
w.select_nearest_edit()
app.processEvents()
w._sync()
app.processEvents()
w.grab().save(str(out / "12_trim.png"))
theme.set_finish("aurora")
w.restyle()
app.processEvents()
w.grab().save(str(out / "12_trim_aurora.png"))
theme.set_finish("obsidian")
w.restyle()
w.clear_range()
w.set_tool("select")

# MARKERS: named flags in the family's colours on the ruler (two with durations: a bar under the ruler), the
# viewer naming the one under the playhead; then the marker dialog in both finishes
from pr7ve import markers  # noqa: E402
from pr7ve.marker_dialog import MarkerDialog  # noqa: E402
from pr7ve.timeline_view import timecode as _tc  # noqa: E402
_rate = w.project.rate
for at, name, colour, frames in ((0, "Opening", "pink", 1), (int(_rate * 2), "Vows", "orange", int(_rate * 1.5)),
                                 (int(_rate * 5), "Rings", "amber", 1), (int(_rate * 7), "First dance", "red",
                                                                        int(_rate * 2)), (int(_rate * 11), "", "pearl", 1)):
    w.edit(lambda p, a=at, n=name, c=colour, f=frames: markers.add(p, a, name=n, color=c, frames=f), "Marker")
w.seek(int(_rate * 2.5))
app.processEvents()
w._sync()
app.processEvents()
w.grab().save(str(out / "11_markers.png"))
for fin in ("obsidian", "aurora"):
    theme.set_finish(fin)
    w.restyle()
    at = int(_rate * 2)
    md = MarkerDialog(w, {**markers.of(w.project, at), "note": "Wide, then the close-up from camera B"},
                      _tc(at, _rate), _rate)
    md.show()
    app.processEvents()
    md.grab().save(str(out / ("11_marker_dialog.png" if fin == "obsidian" else "11_marker_dialog_aurora.png")))
    md.close()
theme.set_finish("obsidian")
w.restyle()
w.edit(lambda p: markers.clear(p), "Markers")

# SUBTITLES: an ST1 track on top of the timeline with its captions, the one under the playhead burned into the viewer
from pr7ve import subtitles  # noqa: E402
_srt = ("1\n00:00:00,500 --> 00:00:02,400\nWe met on a rainy Tuesday.\n\n"
        "2\n00:00:02,800 --> 00:00:05,600\nShe was holding two umbrellas\nand neither of them was hers.\n\n"
        "3\n00:00:06,200 --> 00:00:08,400\nI asked if I could borrow one.\n\n"
        "4\n00:00:09,000 --> 00:00:11,000\nShe never asked for it back.\n\n")
w.edit(lambda p: subtitles.import_srt(p, _srt), "Import subtitle")
w.seek(int(_rate * 4))
w.tl.selected = {subtitles.tracks(w.project)[0].clips[1].id}
w._selection_changed()
app.processEvents()
w._sync()
app.processEvents()
w.grab().save(str(out / "13_subtitles.png"))
theme.set_finish("aurora")
w.restyle()
app.processEvents()
w.grab().save(str(out / "13_subtitles_aurora.png"))
theme.set_finish("obsidian")
w.restyle()
w.edit(lambda p: p.tracks.remove(subtitles.tracks(p)[0]), "Remove subtitles")

# COMPOUND CLIPS: the first two clips as one compound clip, opened: the breadcrumb, its inside on the timeline, the
# pool's COMPOUND badge
from pr7ve import compound  # noqa: E402
_v1 = w.project.video_tracks()[0].clips
if len(_v1) >= 2:
    w.tl.selected = {_v1[0].id, _v1[1].id}
    w.answers["compound_name"] = "Arrival"
    w.acts["newcompound"].trigger()
    w.answers.pop("compound_name", None)
    w.seek(int(_rate * 1))
    w.acts["opencompound"].trigger()
    app.processEvents()
    w.pool.view.scrollToBottom()
    w._sync()
    app.processEvents()
    w.grab().save(str(out / "14_compound.png"))
    theme.set_finish("aurora")
    w.restyle()
    app.processEvents()
    w.grab().save(str(out / "14_compound_aurora.png"))
    theme.set_finish("obsidian")
    w.restyle()
    w.acts["closecompound"].trigger()
    w.acts["undo"].trigger()
    w.acts["undo"].trigger()
    w.acts["undo"].trigger()

# TIMELINES: a second timeline, "Social cut", holding Timeline 1 nested; the pool shows both (the open one marked)
w.answers["timeline_name"] = "Social cut"
_before = len(w.history.undo_stack)
w.acts["newtimeline"].trigger()
w.answers.pop("timeline_name", None)
w.edit(lambda p: p.place("t1", "v1", None, 0, int(_rate * 2), int(_rate * 11) - 1), "Place")
w.edit(lambda p: p.place(ids["first_dance.mp4"], None, "a1", 0, 0, int(_rate * 9) - 1), "Place")
w.tl.fit()
w.seek(int(_rate * 3))
app.processEvents()
w.pool.view.scrollToBottom()
w._sync()
app.processEvents()
w.grab().save(str(out / "15_timelines.png"))
theme.set_finish("aurora")
w.restyle()
app.processEvents()
w.grab().save(str(out / "15_timelines_aurora.png"))
theme.set_finish("obsidian")
w.restyle()
while len(w.history.undo_stack) > _before:
    w.acts["undo"].trigger()

# SMART BINS: "Long clips" (video longer than 5 s), shown with its rules in the dialog beside
w.edit(lambda p: smartbins.add(p, {"name": "Long clips", "match": "all", "rules": [
    {"field": "type", "op": "is", "value": "video"},
    {"field": "duration", "op": "greater", "value": "5"}]}), "New smart bin")
w.pool.show_bin("Long clips")
app.processEvents()
w.grab().save(str(out / "16_smartbins.png"))
from pr7ve.smartbin_dialog import SmartBinDialog
for fin in ("obsidian", "aurora"):
    theme.set_finish(fin)
    w.restyle()
    sd = SmartBinDialog(w, w.project, smartbins.find(w.project, "Long clips"))
    sd.show()
    app.processEvents()
    sd.grab().save(str(out / ("16_smartbin_dialog.png" if fin == "obsidian" else "16_smartbin_dialog_aurora.png")))
    sd.close()
theme.set_finish("obsidian")
w.restyle()
w.pool.show_bin("MASTER")
w.acts["undo"].trigger()

# POWER BINS: "Stock footage" (in every project) beside the project's bins, shown
from pr7ve import powerbins  # noqa: E402
_store = powerbins.Store()
_store.new("Stock footage")
_store.add("Stock footage", [m for m in w.project.files() if m.video and not m.still][:3], w.project.rate)
_store.new("Music")
w.pool.show_power("Stock footage")
app.processEvents()
w.grab().save(str(out / "17_powerbins.png"))
theme.set_finish("aurora")
w.restyle()
app.processEvents()
w.grab().save(str(out / "17_powerbins_aurora.png"))
theme.set_finish("obsidian")
w.restyle()
w.pool.show_bin("MASTER")

# SOURCE VIEWER: the second file shown on its own with In / Out set, ready for F9 / F10
_src = [m for m in w.project.files() if m.video and not m.still][1]
w.load_source(_src.id)
w.seek(min(20, _src.frames - 1))
w.mark(0)
w.seek(max(0, _src.frames - 21))
w.mark(1)
w.seek(min(40, _src.frames - 1))
app.processEvents()
w.grab().save(str(out / "18_source_viewer.png"))
theme.set_finish("aurora")
w.restyle()
app.processEvents()
w.grab().save(str(out / "18_source_viewer_aurora.png"))
theme.set_finish("obsidian")
w.restyle()
w.show_viewer("timeline")

# MULTICAM: the two moving shots as angles, the angle viewer beside the viewer, one cut made from it
_steps = len(w.history.undo_stack)
_cams = [m.id for m in w.project.files() if m.video and not m.still]
w.answers["multicam"] = {"name": "Ceremony", "sync": "in"}
w.new_multicam(_cams[:2])
_mc = next(m for m in w.project.media.values() if m.kind == "multicam")
w.append_media(_mc.id)
_at = w.project.length - _mc.frames
w.seek(_at + 20)
w.cut_angle(1, "both")
w.seek(_at + 28)
w.show_multicam(True)
app.processEvents()
w.grab().save(str(out / "19_multicam.png"))
theme.set_finish("aurora")
w.restyle()
app.processEvents()
w.grab().save(str(out / "19_multicam_aurora.png"))
theme.set_finish("obsidian")
w.restyle()
w.show_multicam(False)
while len(w.history.undo_stack) > _steps:
    w.undo()

# NODES: a clip with a warm node 01 and a node 02 that takes colour out around a soft circle (a vignette)
_steps = len(w.history.undo_stack)
w.show_page("COLOR")
c = w.color
if c.split_key.isChecked():
    c.split_key.click()
_clip = c.video_clips()[4]
c.choose(_clip.id)
c.set_value("gain", (1.1, 1.0, 0.92))
w.acts["addnode"].trigger()
c.set_value("saturation", 0.25)
c.set_value("lift", (-0.04, -0.04, -0.04))
c.set_shape("circle")
c.window_begin()
c.set_window_value("w", 0.62)
c.set_window_value("h", 0.7)
c.set_window_value("soft", 0.18)
c.invert_key.click()
w._grade_timer.stop()
w._rebuild()
app.processEvents()
w.grab().save(str(out / "20_nodes.png"))
theme.set_finish("aurora")
w.restyle()
app.processEvents()
w.grab().save(str(out / "20_nodes_aurora.png"))
theme.set_finish("obsidian")
w.restyle()
# GALLERY: two stills grabbed, the reference wipe against the first
w.player.show_current()
app.processEvents()
c.grab_still()
c.choose(c.video_clips()[0].id)
w.player.show_current()
app.processEvents()
c.grab_still()
c.choose(_clip.id)
w.player.show_current()
c.choose_still(w.project.stills[1]["id"])
c.wipe_key.setChecked(True)
w.player.show_current()
app.processEvents()
w.grab().save(str(out / "21_gallery.png"))
c.wipe_key.setChecked(False)
c.show_strip("clips")
theme.set_finish("obsidian")
w.restyle()
while len(w.history.undo_stack) > _steps:
    w.undo()
w.show_page("EDIT")

# DELIVER: one render done (real, small and quick), one waiting
renders = Path(tempfile.mkdtemp(prefix="pr7ve-renders-"))
d = w.deliver
w.show_page("DELIVER")
d.preset_keys["H.265 SMALL"].click()
d._set(folder=str(renders), name="Teaser - 30 s")
d.combos["size"].setCurrentIndex(d.combos["size"].findData("854x480"))
d.add_job()
d.queue.sync = True
d.render_or_stop()
d.queue.sync = False
d.preset_keys["PRORES MASTER"].click()
d._set(name="Wedding film - master")
d.add_job()
d.preset_keys["YOUTUBE 1080P"].click()
d._set(name="Wedding film - final")
w.mark(0)
app.processEvents()
w.grab().save(str(out / "3_deliver.png"))
w.answers["unsaved"] = "discard"
w.close()
print("written to", out)
