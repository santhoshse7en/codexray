"""Analyzer protocol and registry."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, runtime_checkable

from codexray.cache import AnalysisCache
from codexray.config import CodexRayConfig, ProfileName
from codexray.core.models import Finding


@dataclass
class AnalysisContext:
    root: Path
    files: list[Path]
    config: CodexRayConfig
    cache: AnalysisCache
    profile: ProfileName
    extra: dict = field(default_factory=dict)


@runtime_checkable
class Analyzer(Protocol):
    name: str
    profiles: set[str]

    def is_available(self) -> bool:
        ...

    def analyze(self, ctx: AnalysisContext) -> list[Finding]:
        ...
