"""Tests for target Python version detection (legacy 3.6 support)."""

from __future__ import annotations

from pathlib import Path

from codexray.config import CodexRayConfig
from codexray.core.python_version import (
    detect_python_version,
    normalize_python_version,
    ruff_target_version,
)


def test_normalize_and_ruff_target() -> None:
    assert normalize_python_version("3.6") == "3.6"
    assert normalize_python_version("python3.6") == "3.6"
    assert normalize_python_version("2.7") is None
    assert ruff_target_version("3.6") == "py36"


def test_detect_from_python_version_file(tmp_path: Path) -> None:
    (tmp_path / ".python-version").write_text("3.6.15\n", encoding="utf-8")
    assert detect_python_version(tmp_path) == "3.6"


def test_detect_from_requires_python(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname="legacy"\nversion="0"\nrequires-python = ">=3.6,<3.8"\n',
        encoding="utf-8",
    )
    assert detect_python_version(tmp_path) == "3.6"


def test_config_override(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[tool.codexray]\npython_version = "3.6"\n',
        encoding="utf-8",
    )
    cfg = CodexRayConfig.load(tmp_path)
    assert cfg.resolved_python_version(tmp_path) == "3.6"
