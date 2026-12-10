"""Shared subprocess helpers for analyzer adapters."""

from __future__ import annotations

import contextlib
import json
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path
from typing import Any

_TEST_DIR_NAMES = {"tests", "test"}

# Rules that flag idioms pytest relies on (plain ``assert``); noise in test files.
TEST_ONLY_SUPPRESSED_RULES = {"B101", "S101"}


def is_test_path(path: str | Path) -> bool:
    """Return True for pytest-style test files.

    Matches files under a ``tests/`` or ``test/`` directory, ``test_*.py``,
    ``*_test.py`` and ``conftest.py``.
    """
    parts = Path(str(path).replace("\\", "/")).parts
    if not parts:
        return False
    name = parts[-1]
    if name == "conftest.py" or name.startswith("test_") or name.endswith("_test.py"):
        return True
    return any(part.lower() in _TEST_DIR_NAMES for part in parts[:-1])


def which(cmd: str) -> str | None:
    """Full path to a command-line tool, or None.

    Looks next to the running interpreter first, so tools installed alongside CodexRay are
    found even when its environment isn't on PATH (pipx, uvx, or calling a venv's
    ``bin/codexray`` directly). Then falls back to PATH.
    """
    for scripts in _script_dirs():
        found = shutil.which(cmd, path=str(scripts))
        if found:
            return found
    return shutil.which(cmd)


def _script_dirs() -> list[Path]:
    dirs = [Path(sys.executable).parent]
    with contextlib.suppress(KeyError, TypeError):
        dirs.append(Path(sysconfig.get_path("scripts")))
    unique: list[Path] = []
    for d in dirs:
        if d not in unique and d.is_dir():
            unique.append(d)
    return unique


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
