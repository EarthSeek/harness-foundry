#!/usr/bin/env python3
"""Thin compatibility forwarder to extras/wsl-agy/sentinel.py.

Retained because existing Windows Scheduled Task `HarnessFoundry-Sentinel` installations
may still invoke `scripts/sentinel.py`. See `extras/wsl-agy/README.md` and
`docs/decisions/ADR-011-batch-b1-repository-pruning-and-extras-split.md`.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import runpy
from pathlib import Path

TARGET = Path(__file__).resolve().parent.parent / "extras" / "wsl-agy" / "sentinel.py"


def main() -> int:
    if not TARGET.is_file():
        print(f"Missing moved sentinel entrypoint: {TARGET}", file=sys.stderr)
        return 2
    try:
        runpy.run_path(str(TARGET), run_name="__main__")
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
