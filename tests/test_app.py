"""The command line: --selftest (what CI runs on the installed exe) as a real process, the encoder check, and the
files a start hands to the window."""
import json
import os
import subprocess
import sys

from pr7ve import app, deliver

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(*args, timeout=600):
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    return subprocess.run([sys.executable, "-m", "pr7ve.app", *args], cwd=ROOT, env=env, timeout=timeout,
                          capture_output=True)


def test_selftest_edits_renders_and_reads_back(tmp_path):
    out = tmp_path / "out.json"
    r = run("--selftest", str(out))
    got = json.loads(out.read_text(encoding="utf-8"))
    assert r.returncode == 0, got
    assert got["clips"] == 3 and got["frames"] == 60 and got["codec"] == "hevc" and got["colours_ok"]


def test_probe_encoder():
    assert run("--probe-encoder", "libx264", timeout=120).returncode == 0
    assert run("--probe-encoder", "no_such_encoder", timeout=120).returncode != 0
    assert deliver.probe_command("libx264")[-1] == "libx264"


def test_open_args_opens_a_project_and_imports_the_rest(tmp_path):
    seen = []

    class Window:
        def open_project(self, p):
            seen.append(("open", p))

        def import_media(self, paths):
            seen.append(("import", paths))
    proj, clip = tmp_path / "film.pr7ve", tmp_path / "a.mp4"
    proj.write_text("{}")
    clip.write_bytes(b"x")
    app.open_args(Window(), [str(clip), str(proj), str(tmp_path / "missing.mov")])
    assert seen == [("open", str(proj)), ("import", [str(clip)])]
