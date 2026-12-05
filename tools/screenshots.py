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

import mockup  # noqa: E402  (its QApplication, fonts and `scene`)
from pr7ve import sample, theme  # noqa: E402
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

# DELIVER: one render done (real, small and quick), one waiting
c.split_key.click()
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
