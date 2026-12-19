"""OpenEXR sequences on DELIVER (0.310.0, Resolve's EXR render): a folder "<name>" of "<name>_00000.exr" pictures,
one per frame, each the frame it should be (read back through MLT), stored as half floats with ZIP compression as
Resolve's default; Export Alpha adds an A channel."""
import struct

import pytest
from conftest import band, close_to

from pr7ve import build, deliver
from pr7ve.deliver import Settings
from pr7ve.project import Project


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    p.add_media(media["bands"], build.probe(eng, media["bands"]))
    p.place("m1", "v1", "a1", 0)
    return p


def header(path):
    """The EXR header's channels (name -> pixel type: 0 uint, 1 half, 2 float) and compression (3 = ZIP 16 lines)."""
    data = path.read_bytes()
    assert data[:4] == b"\x76\x2f\x31\x01"
    at, out = 8, {}
    while data[at] != 0:
        name_end = data.index(b"\0", at)
        name = data[at:name_end].decode()
        kind_end = data.index(b"\0", name_end + 1)
        size = struct.unpack("<i", data[kind_end + 1:kind_end + 5])[0]
        value = data[kind_end + 5:kind_end + 5 + size]
        if name == "channels":
            chans, i = {}, 0
            while value[i] != 0:
                e = value.index(b"\0", i)
                chans[value[i:e].decode()] = struct.unpack("<i", value[e + 1:e + 5])[0]
                i = e + 1 + 16
            out["channels"] = chans
        elif name == "compression":
            out["compression"] = value[0]
        at = kind_end + 5 + size
    return out


def test_each_frame_is_one_half_float_picture(eng, proj, tmp_path):
    s = Settings(name="shot", folder=str(tmp_path), hardware=False, format="exr", range="inout")
    assert s.sequence and deliver.problem(s, proj, (20, 27)) is None
    job = deliver.make_job(proj, s, (20, 27))
    deliver.render(job)
    assert job.state == "done", job.note
    folder = tmp_path / "shot"
    names = sorted(f.name for f in folder.iterdir())
    assert names == [f"shot_{n:05d}.exr" for n in range(8)]
    for n in (0, 7):
        px = eng.media(folder / names[n]).picture(0).pixel(160, 90)
        assert close_to(px[:3], band(20 + n)), (n, px)
    h = header(folder / names[0])
    assert h["channels"] == {"B": 1, "G": 1, "R": 1}
    assert h["compression"] == 3


def test_export_alpha_adds_an_alpha_channel(eng, proj, tmp_path):
    s = Settings(name="shot", folder=str(tmp_path), hardware=False, format="exr", range="inout", alpha=True)
    assert deliver.can_alpha(s)
    job = deliver.make_job(proj, s, (0, 1))
    deliver.render(job)
    assert job.state == "done", job.note
    h = header(sorted((tmp_path / "shot").iterdir())[0])
    assert h["channels"] == {"A": 1, "B": 1, "G": 1, "R": 1}
