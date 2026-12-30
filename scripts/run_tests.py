#!/usr/bin/env python3
"""Runs the test suite exactly the way ./release does before cutting a
release (see RELEASE.md's "Test suite" step). Invoked via the `./test`
wrapper at the repo root; scripts/release.py imports run_tests from here
too, so the two can never drift out of sync with each other.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run_tests(pytest_args: list[str] | None = None) -> int:
    """`docker compose run --rm --build web pytest` - rebuilds the image
    first (so the suite runs against the same code/deps a release would
    build), then runs pytest inside it with live, streamed output. Extra
    `pytest_args` (e.g. `-k foo`, a specific test path) are forwarded
    straight through, same as running pytest locally.
    """
    # The full suite (no args - also what release runs) goes parallel via
    # pytest-xdist; a targeted run stays serial, since each xdist worker
    # builds its own test DB and that costs more than one file saves.
    pytest_args = list(pytest_args or []) or ["-n", "auto"]
    cmd = ["docker", "compose", "run", "--rm", "--build", "web", "pytest", *pytest_args]
    print(f"Running: {' '.join(cmd)}")
    result = subprocess.run(cmd, cwd=ROOT)
    return result.returncode


def main() -> None:
    sys.exit(run_tests(sys.argv[1:]))


if __name__ == "__main__":
    main()
