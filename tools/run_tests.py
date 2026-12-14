"""Run the test suite in several pytest processes, one after another (CI uses this).

Why: one pytest process for the whole suite keeps every test's leftovers (MLT producers, Qt windows, caches) until it
ends, and by 0.156.0 that grew past what GitHub's runner has (the Linux runner lost contact: out of memory). Each
chunk starts a fresh process, so memory is handed back between chunks. Usage:

    python tools/run_tests.py [--chunks N] [pytest options...]

The test files are split into N chunks in name order; the exit code is non-zero when any chunk failed.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def chunks(files: list, n: int) -> list[list]:
    """`files` in n runs of about the same size, in order."""
    n = max(1, min(n, len(files)))
    size, extra = divmod(len(files), n)
    out, at = [], 0
    for i in range(n):
        step = size + (1 if i < extra else 0)
        out.append(files[at:at + step])
        at += step
    return out


def main(argv: list[str]) -> int:
    n = 4
    if argv[:1] == ["--chunks"]:
        n, argv = int(argv[1]), argv[2:]
    files = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "tests").glob("test_*.py"))
    worst = 0
    for i, part in enumerate(chunks(files, n), 1):
        print(f"\n===== chunk {i} of {n}: {part[0]} ... {part[-1]} ({len(part)} files) =====", flush=True)
        code = subprocess.call([sys.executable, "-m", "pytest", *argv, *part], cwd=ROOT)
        print(f"===== chunk {i} of {n}: exit {code} =====", flush=True)
        worst = worst or code
    return worst


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
