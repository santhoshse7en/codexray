"""File discovery and project scanning."""

from __future__ import annotations

import os
from pathlib import Path

from codexray.config import CodexRayConfig


def _is_excluded(path: Path, root: Path, exclude: list[str]) -> bool:
    try:
        rel = path.relative_to(root).as_posix()
    except ValueError:
        rel = path.as_posix()
    parts = set(path.parts)
    for pattern in exclude:
        clean = pattern.strip("/").rstrip("*")
        if clean in parts:
            return True
        if rel == clean or rel.startswith(clean + "/"):
            return True
        if path.name == clean:
            return True
    return False


def discover_python_files(root: Path, config: CodexRayConfig) -> list[Path]:
    """Return sorted Python source files under root, honoring excludes."""
    root = root.resolve()
    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        current = Path(dirpath)
        dirnames[:] = [
            d
            for d in sorted(dirnames)
            if not d.startswith(".")
            and d not in config.exclude
            and not _is_excluded(current / d, root, config.exclude)
        ]
        for name in filenames:
            if not name.endswith(".py"):
                continue
            path = current / name
            if _is_excluded(path, root, config.exclude):
                continue
            files.append(path)
    return sorted(files)


def count_lines(files: list[Path]) -> int:
    total = 0
    for path in files:
        try:
            with path.open("r", encoding="utf-8", errors="ignore") as fh:
                total += sum(1 for _ in fh)
        except OSError:
            continue
    return total
