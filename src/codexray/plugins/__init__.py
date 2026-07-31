"""Analyzer registry and plugin loading."""

from __future__ import annotations

from importlib.metadata import entry_points

from codexray.analyzers.bandit import BanditAnalyzer
from codexray.analyzers.base import Analyzer
from codexray.analyzers.complexity import ComplexityAnalyzer
from codexray.analyzers.pip_audit import PipAuditAnalyzer
from codexray.analyzers.ruff import RuffAnalyzer
from codexray.analyzers.testing import TestingAnalyzer
from codexray.analyzers.types_analyzer import TypeAnalyzer
from codexray.analyzers.vulture import VultureAnalyzer
from codexray.native.architecture import ImportGraphAnalyzer
from codexray.native.docs import DocCoverageAnalyzer
from codexray.native.duplicates import DuplicateAnalyzer
from codexray.native.quality import NativeQualityAnalyzer
from codexray.native.unused import UnusedAnalyzer


def builtin_analyzers() -> list[Analyzer]:
    return [
        NativeQualityAnalyzer(),
        UnusedAnalyzer(),
        ImportGraphAnalyzer(),
        ComplexityAnalyzer(),
        DuplicateAnalyzer(),
        DocCoverageAnalyzer(),
        TestingAnalyzer(),
        RuffAnalyzer(),
        BanditAnalyzer(),
        VultureAnalyzer(),
        PipAuditAnalyzer(),
        TypeAnalyzer(),
    ]


def load_analyzers() -> list[Analyzer]:
    analyzers = builtin_analyzers()
    try:
        eps = entry_points()
        selected = eps.select(group="codexray.analyzers") if hasattr(eps, "select") else []
        for ep in selected:
            try:
                obj = ep.load()
                analyzers.append(obj() if callable(obj) else obj)
            except Exception:
                continue
    except Exception:
        pass
    return analyzers
