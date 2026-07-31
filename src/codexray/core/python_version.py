"""Target Python version detection for analyzing legacy codebases (e.g. 3.6)."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

# CodexRay itself needs 3.10+, but it can *analyze* these runtimes.
SUPPORTED_TARGET_MIN = (3, 6)
SUPPORTED_TARGET_MAX = (3, 14)

_RUFF_TARGET = {
    "3.6": "py36",
    "3.7": "py37",
    "3.8": "py38",
    "3.9": "py39",
    "3.10": "py310",
    "3.11": "py311",
    "3.12": "py312",
    "3.13": "py313",
    "3.14": "py314",
}


def normalize_python_version(value: str | None) -> str | None:
    if not value:
        return None
    text = value.strip().lower().removeprefix("python").strip()
    m = re.search(r"(\d+)\.(\d+)", text)
    if not m:
        return None
    major, minor = int(m.group(1)), int(m.group(2))
    if major != 3:
        return None
    if (major, minor) < SUPPORTED_TARGET_MIN or (major, minor) > SUPPORTED_TARGET_MAX:
        return None
    return f"{major}.{minor}"


def ruff_target_version(python_version: str) -> str:
    return _RUFF_TARGET.get(python_version, "py310")


def pyright_python_version(python_version: str) -> str:
    return python_version


def detect_python_version(root: Path, configured: str | None = None) -> str:
    """Resolve analysis target version (default 3.10).

    Priority:
      1. Explicit CodexRay config / CLI
      2. .python-version
      3. runtime.txt (Heroku-style)
      4. pyproject requires-python / tool.ruff target-version
      5. setup.cfg python_requires
      6. Fallback 3.10
    """
    explicit = normalize_python_version(configured)
    if explicit:
        return explicit

    py_version_file = root / ".python-version"
    if py_version_file.exists():
        detected = normalize_python_version(py_version_file.read_text(encoding="utf-8").splitlines()[0])
        if detected:
            return detected

    runtime = root / "runtime.txt"
    if runtime.exists():
        detected = normalize_python_version(runtime.read_text(encoding="utf-8").splitlines()[0])
        if detected:
            return detected

    detected = _from_pyproject(root)
    if detected:
        return detected

    detected = _from_setup_cfg(root)
    if detected:
        return detected

    return "3.10"


def _from_pyproject(root: Path) -> str | None:
    path = root / "pyproject.toml"
    if not path.exists():
        return None
    try:
        if sys.version_info >= (3, 11):
            import tomllib
        else:
            import tomli as tomllib

        with path.open("rb") as fh:
            data: dict[str, Any] = tomllib.load(fh)
    except Exception:
        return None

    project = data.get("project") or {}
    req = project.get("requires-python")
    if isinstance(req, str):
        # Prefer the minimum declared version for legacy support
        # e.g. ">=3.6,<3.8" -> 3.6 ; "==3.6.*" -> 3.6
        versions = re.findall(r"3\.(\d+)", req)
        if versions and (">=" in req or "==" in req or req.strip().startswith("~=")):
            minor = min(int(v) for v in versions)
            return normalize_python_version(f"3.{minor}")
        if versions and "<=" in req:
            minor = max(int(v) for v in versions)
            return normalize_python_version(f"3.{minor}")

    ruff = ((data.get("tool") or {}).get("ruff") or {})
    target = ruff.get("target-version")
    if isinstance(target, str):
        m = re.search(r"py(\d)(\d+)", target.lower())
        if m:
            return normalize_python_version(f"{m.group(1)}.{m.group(2)}")

    return None


def _from_setup_cfg(root: Path) -> str | None:
    path = root / "setup.cfg"
    if not path.exists():
        return None
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None
    m = re.search(r"python_requires\s*=\s*([^\n]+)", text)
    if not m:
        return None
    req = m.group(1)
    versions = re.findall(r"3\.(\d+)", req)
    if versions and (">=" in req or "==" in req):
        return normalize_python_version(f"3.{min(int(v) for v in versions)}")
    return None
