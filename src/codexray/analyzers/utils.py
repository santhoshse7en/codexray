"""Shared subprocess helpers for analyzer adapters."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any


def is_test_path(path: Path | str) -> bool:
    """True for pytest-style test code.

    Matches test_*.py, *_test.py, conftest.py, and anything under a tests/ or test/ directory.
    """
    p = Path(path)
    name = p.name
    if name.startswith("test_") or name.endswith("_test.py") or name == "conftest.py":
        return True
    parts = {part.lower() for part in p.parts}
    return "tests" in parts or "test" in parts


def which(cmd: str) -> str | None:
    return shutil.which(cmd)


def run_json(
    args: list[str],
    *,
    cwd: Path,
    timeout: int = 120,
) -> Any | None:
    try:
        proc = subprocess.run(
            args,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    payload = proc.stdout.strip() or proc.stderr.strip()
    if not payload:
        return None
    try:
        return json.loads(payload)
    except json.JSONDecodeError:
        # Some tools emit JSONL or trailing logs — try first JSON object/array
        for start in ("{", "["):
            idx = payload.find(start)
            if idx >= 0:
                try:
                    return json.loads(payload[idx:])
                except json.JSONDecodeError:
                    continue
        return None


def run_text(
    args: list[str],
    *,
    cwd: Path,
    timeout: int = 120,
) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            args,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, "", str(exc)
