"""The COLOR page's Lightbox (Resolve: View > Lightbox): every clip's graded picture in a grid; a click picks the clip."""
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest

from test_color import settle, win  # noqa: F401  (the COLOR page's window fixture)
from test_nodes_window import color_page

from pr7ve import lightbox, settings


def test_layout_rows_and_centring():
    rects = lightbox.layout(5, 1000, 240)
    per = int((1000 - lightbox.GAP) // (240 + lightbox.GAP))       # 3 a row
    assert per == 3
    assert [r[1] for r in rects] == [rects[0][1]] * 3 + [rects[3][1]] * 2
    assert rects[3][1] == rects[0][1] + 135 + lightbox.CAPTION + lightbox.GAP     # 240 x 135 (16:9)
    used = 3 * 240 + 2 * lightbox.GAP
    assert rects[0][0] == (1000 - used) / 2                          # the rows are centred
    assert rects[2][0] + 240 == 1000 - (1000 - used) / 2
    assert lightbox.layout(3, 100, 240)[1][1] > lightbox.layout(3, 100, 240)[0][1]   # one a row when narrow
    assert lightbox.content_height(0, 1000, 240) == 0


def test_lightbox_shows_every_clip_and_picks_one(win):
    color_page(win, 10)                                    # the bands clip (0..99)
    win.color.set_value("saturation", 0.0)                 # graded
    settle(win)
    win.acts["lightbox"].trigger()
    box = win.color.box
    assert win.color.lightbox_open() and win.acts["lightbox"].isChecked()
    assert box.geometry() == win.color.rect()              # over the whole page
    ids = [it[0].id for it in box.grid.items]
    assert ids == [c.id for c in win.project.track("v1").clips]
    assert box.grid.current == ids[0]
    assert [it[3] for it in box.grid.items] == [True, False]       # GRADED on the first only
    assert "2 CLIPS" in box.title.text() and "1 GRADED" in box.title.text()
    r = box.grid.rects()[1]
    QTest.mouseClick(box.grid, Qt.MouseButton.LeftButton, pos=r.center().toPoint())
    assert win.color.current().id == ids[1] and win.player.position == 100     # the red clip's first frame
    assert box.grid.current == ids[1] and win.color.lightbox_open()          # a click stays in the Lightbox
    QTest.mouseDClick(box.grid, Qt.MouseButton.LeftButton, pos=box.grid.rects()[0].center().toPoint())
    assert not win.color.lightbox_open() and not win.acts["lightbox"].isChecked()
    assert win.color.current().id == ids[0]


def test_lightbox_size_esc_and_from_edit(win):
    win.acts["page_edit"].trigger()
    win.acts["lightbox"].trigger()                         # from EDIT: the COLOR page, Lightbox open
    assert win.page == "COLOR" and win.color.lightbox_open()
    box = win.color.box
    box.size_keys["large"].click()
    assert box.grid.tile == lightbox.SIZES["large"] and settings.get("lightbox_size") == "large"
    assert box.grid.rects()[0].width() == lightbox.SIZES["large"]
    assert box.grid.at(QPointF(box.grid.rects()[1].center())) == win.project.track("v1").clips[1].id
    QTest.keyClick(box.grid, Qt.Key.Key_Escape)
    assert not win.color.lightbox_open()
    win.color.lightbox_key.click()                         # the page's own LIGHTBOX key
    assert win.color.lightbox_open() and box.size == "large"
    box.close_key.click()
    assert not win.color.lightbox_open()
    win.color.set_value("saturation", 0.0)                 # a grade while it's shut doesn't open it
    settle(win)
    assert not win.color.lightbox_open()
