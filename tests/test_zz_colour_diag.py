"""Temporary (0.131.0): Windows' MLT shows the render cache 43 levels off; read the same red clip every way and
print it, so the fix is aimed at the side that is wrong. Fails on purpose on Windows; skipped elsewhere."""
import sys

import pytest

from pr7ve import build, mlt, rendercache
from pr7ve.project import Project


@pytest.mark.skipif(sys.platform != "win32" and not __import__("os").environ.get("DIAG"), reason="Windows only")
def test_colour_diagnosis(media, tmp_path, monkeypatch):
    monkeypatch.setenv("PR7VE_CACHE", str(tmp_path))
    out = []
    for size in ((320, 180), (1920, 1080)):
        eng = mlt.Engine(*size, (25, 1))
        p = Project(*size)
        p.add_media(media["red"], build.probe(eng, media["red"]))
        c = p.place("m1", "v1", None, 0, 0, 39)[0]
        tl = build.Timeline(eng, p)
        for w, h in ((320, 180), (1920, 1080)):
            out.append(f"project {size} live asked {w}x{h}: {tl.producer.picture(20, w, h).pixel(w // 2, h // 2)[:3]}")
        raw = eng.media(str(media["red"]))
        for w, h in ((320, 180), (1920, 1080)):
            out.append(f"project {size} raw asked {w}x{h}: {raw.picture(20, w, h).pixel(w // 2, h // 2)[:3]}")
        f = rendercache.render(p, c.id)
        cache = eng.media(str(f))
        for w, h in ((320, 180), (1920, 1080)):
            out.append(f"project {size} cache asked {w}x{h}: {cache.picture(20, w, h).pixel(w // 2, h // 2)[:3]}")
        tl.close()
    for k in ("meta.media.colorspace", "meta.media.0.codec.colorspace", "meta.media.color_range",
              "meta.media.0.codec.pix_fmt"):
        out.append(f"{k} = {raw[k]}")
    pytest.fail("\n".join(out))
