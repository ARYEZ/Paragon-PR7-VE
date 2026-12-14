"""Resolve's Network Optimization on DELIVER (0.163.0): MP4 / MOV with the index (moov) before the media (mdat),
read from the rendered file's top-level atoms. On by default: every MP4 / MOV render did it before the setting."""
import struct

from pr7ve import deliver
from tests.test_deliver import settings
from tests.test_deliver_bitrate import noisy  # noqa: F401  (fixture)


def atoms(path):
    """The file's top-level atom names, in order."""
    out = []
    with open(path, "rb") as f:
        while True:
            head = f.read(8)
            if len(head) < 8:
                return out
            size, kind = struct.unpack(">I4s", head)
            out.append(kind.decode("latin-1"))
            if size == 0:
                return out
            if size == 1:
                size = struct.unpack(">Q", f.read(8))[0] - 8
            f.seek(size - 8, 1)



def test_the_index_goes_first(noisy, tmp_path):
    for fmt, video in (("mp4", "h264"), ("mov", "h264")):
        for on in (False, True):
            name = f"{fmt}_{int(on)}"
            s = settings(tmp_path, format=fmt, video=video, audio="aac", network=on, name=name)
            deliver.render(job := deliver.make_job(noisy, s, None))
            assert job.state == "done", job.note
            a = atoms(tmp_path / f"{name}.{fmt}")
            assert "moov" in a and "mdat" in a, a
            if on:
                assert a.index("moov") < a.index("mdat"), (fmt, a)
            else:
                assert a.index("moov") > a.index("mdat"), (fmt, a)      # FFmpeg's own order: index written last


def test_props_presets_and_page(noisy, tmp_path, qapp):
    assert deliver.consumer_props(settings("/tmp", network=True), "libx264", 1080)["movflags"] == "+faststart"
    assert "movflags" not in deliver.consumer_props(settings("/tmp", network=False), "libx264", 1080)
    assert "movflags" not in deliver.consumer_props(settings("/tmp", format="mkv", network=True), "libx264", 1080)
    assert "network" in deliver.PRESET_FIELDS and deliver.Settings.from_dict({}).network     # on, as before 0.163
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w._autosave.stop()
    w.answers["unsaved"] = "discard"
    try:
        w._load_project(noisy)
        page = w.deliver
        page._set(name="x", folder=str(tmp_path), format="mp4", video="h264", audio="aac", network=True)
        assert page.network.isEnabled() and page.network.isChecked()
        page.network.setChecked(False)
        assert not page.settings.network
        page._set(format="mkv")
        assert not page.network.isEnabled()
    finally:
        w.close()
