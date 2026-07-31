"""Tests for CodexRay core behavior."""

from __future__ import annotations

from pathlib import Path

import pytest

from codexray.config import CodexRayConfig
from codexray.core.discovery import discover_python_files
from codexray.core.models import Category, Finding, Severity
from codexray.core.pipeline import run_analysis
from codexray.core.scoring import compute_scores, grade_for_score
from codexray.intelligence.engine import dedupe_findings, prioritize
from codexray.native.architecture import build_import_graph, find_cycles
from codexray.reporters import to_json, to_markdown, to_sarif


@pytest.fixture
def sample_project(tmp_path: Path) -> Path:
    pkg = tmp_path / "demo"
    pkg.mkdir()
    (pkg / "__init__.py").write_text('"""demo package."""\n', encoding="utf-8")
    (pkg / "a.py").write_text(
        '''
def public_fn(x=[]):
    try:
        return eval(x)
    except:
        return None
''',
        encoding="utf-8",
    )
    (pkg / "b.py").write_text(
        '''
from demo import a

def helper():
    """Documented."""
    return a.public_fn("1")
''',
        encoding="utf-8",
    )
    (tmp_path / "pyproject.toml").write_text(
        '[tool.codexray]\nprofile = "fast"\nfail_under = 0\n',
        encoding="utf-8",
    )
    return tmp_path


def test_discover_files(sample_project: Path) -> None:
    config = CodexRayConfig.load(sample_project)
    files = discover_python_files(sample_project, config)
    assert any(p.name == "a.py" for p in files)


def test_run_analysis_fast(sample_project: Path) -> None:
    report = run_analysis(sample_project, profile="fast")
    assert report.files_analyzed >= 2
    assert 0 <= report.score <= 100
    assert report.grade in {"A", "B", "C", "D", "F"}
    rules = {f.rule for f in report.findings}
    assert "BUG001" in rules or "BUG002" in rules or "SEC001" in rules
    assert report.recommendations


def test_scoring_and_grade() -> None:
    findings = [
        Finding(
            rule="X",
            tool="t",
            message="crit",
            severity=Severity.CRITICAL,
            category=Category.SECURITY,
            confidence=1.0,
        )
    ]
    score, cats = compute_scores(findings, loc=100)
    assert score < 100
    assert grade_for_score(95) == "A"
    assert grade_for_score(50) == "F"
    assert cats


def test_dedupe_and_prioritize() -> None:
    a = Finding(
        rule="F401",
        tool="ruff",
        message="unused import",
        path="x.py",
        line=1,
        severity=Severity.LOW,
        confidence=0.5,
    )
    b = Finding(
        rule="F401",
        tool="ruff",
        message="unused import",
        path="x.py",
        line=1,
        severity=Severity.LOW,
        confidence=0.9,
    )
    c = Finding(
        rule="SEC001",
        tool="native",
        message="eval",
        path="x.py",
        line=2,
        severity=Severity.CRITICAL,
        confidence=1.0,
    )
    merged = dedupe_findings([a, b, c])
    assert len(merged) == 2
    ordered = prioritize(merged)
    assert ordered[0].severity == Severity.CRITICAL


def test_import_cycles(tmp_path: Path) -> None:
    (tmp_path / "m1.py").write_text("import m2\n", encoding="utf-8")
    (tmp_path / "m2.py").write_text("import m1\n", encoding="utf-8")
    files = [tmp_path / "m1.py", tmp_path / "m2.py"]
    g = build_import_graph(files, tmp_path)
    cycles = find_cycles(g["module_edges"])
    assert cycles


def test_unused_variable_and_import(tmp_path: Path) -> None:
    src = tmp_path / "sample.py"
    src.write_text(
        """
import os
import sys

def demo(response, used_arg):
    unused = 1
    used = 2
    return used + used_arg
""",
        encoding="utf-8",
    )
    (tmp_path / "pyproject.toml").write_text(
        '[tool.codexray]\nprofile = "fast"\nfail_under = 0\n',
        encoding="utf-8",
    )
    report = run_analysis(tmp_path, profile="fast")
    messages = " | ".join(f.message for f in report.findings)
    assert any(f.rule == "F841" for f in report.findings), messages
    assert any("unused" in f.message.lower() and f.rule == "F841" for f in report.findings), messages
    assert any(f.rule == "F401" for f in report.findings), messages
    assert any(
        f.rule == "ARG001" and "response" in f.message for f in report.findings
    ), messages


def test_missing_test_cases(tmp_path: Path) -> None:
    pkg = tmp_path / "app"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "payments.py").write_text(
        '''
def charge(amount):
    return amount

class Wallet:
    def balance(self):
        return 0
''',
        encoding="utf-8",
    )
    (tmp_path / "pyproject.toml").write_text(
        '[tool.codexray]\nprofile = "fast"\nfail_under = 0\n',
        encoding="utf-8",
    )
    report = run_analysis(tmp_path, profile="fast")
    rules = {f.rule for f in report.findings}
    assert "TEST004" in rules
    assert "TEST005" in rules
    assert any("charge" in f.message for f in report.findings if f.rule == "TEST005")


def test_reporters(sample_project: Path) -> None:
    report = run_analysis(sample_project, profile="fast")
    assert '"score"' in to_json(report)
    assert "# CodexRay Report" in to_markdown(report)
    sarif = to_sarif(report)
    assert "CodexRay" in sarif
