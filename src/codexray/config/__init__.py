"""Configuration loading for CodexRay."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

from codexray.core.python_version import detect_python_version, normalize_python_version

ProfileName = Literal["fast", "standard", "deep"]
TypeCheckingMode = Literal["off", "basic", "standard", "strict"]


class CodexRayConfig(BaseModel):
    profile: ProfileName = "standard"
    fail_under: float = 70.0
    # Target language version of the *project under analysis* (3.6+ supported).
    # CodexRay itself still runs on Python 3.10+.
    python_version: str | None = None
    # BasedPyright defaults to noisy "strict-ish" behavior; CodexRay defaults to basic
    # so legacy untyped apps remain readable.
    type_checking_mode: TypeCheckingMode = "basic"
    type_finding_limit: int = 100
    # Run security rules (Bandit, Ruff S) on test code too. Off by default: tests are
    # full of fake credentials, pickle round-trips and other deliberate "unsafe" code.
    security_in_tests: bool = False
    exclude: list[str] = Field(
        default_factory=lambda: [
            ".venv",
            "venv",
            ".git",
            "node_modules",
            "dist",
            "build",
            ".codexray",
            "__pycache__",
            ".tox",
            ".mypy_cache",
            ".ruff_cache",
            ".pytest_cache",
        ]
    )
    include: list[str] = Field(default_factory=lambda: ["**/*.py"])
    analyzers: dict[str, bool] = Field(default_factory=dict)
    max_workers: int = 4
    cache: bool = True
    complexity_threshold: int = 10
    mi_threshold: float = 50.0
    ignore_rules: list[str] = Field(default_factory=list)

    def resolved_python_version(self, root: Path) -> str:
        return detect_python_version(root, self.python_version)

    @classmethod
    def load(cls, root: Path) -> CodexRayConfig:
        data: dict[str, Any] = {}
        for candidate in (root / "codexray.toml", root / "pyproject.toml"):
            if not candidate.exists():
                continue
            with candidate.open("rb") as fh:
                parsed = tomllib.load(fh)
            if candidate.name == "codexray.toml":
                data = parsed.get("codexray", parsed)
            else:
                tool = parsed.get("tool", {}).get("codexray", {})
                if tool:
                    data = tool
            if data:
                break
        cfg = cls.model_validate(data or {})
        if cfg.python_version:
            cfg.python_version = normalize_python_version(cfg.python_version)
        return cfg
