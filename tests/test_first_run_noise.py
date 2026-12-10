"""Regression tests for first-run noise: test-file asserts and generic advice."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from codexray.analyzers.bandit import BanditAnalyzer
from codexray.analyzers.utils import is_test_path
from codexray.core.models import Category, Finding, Severity
from codexray.core.pipeline import run_analysis
from codexray.intelligence.engine import (
    generate_recommendations,
    untested_module_hotspots,
)


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("tests/test_api.py", True),
        ("tests/helpers.py", True),
        ("pkg/tests/unit/factory.py", True),
        ("test/thing.py", True),
        ("test_api.py", True),
        ("pkg/api_test.py", True),
        ("conftest.py", True),
        ("pkg/conftest.py", True),
        ("pkg/api.py", False),
        ("pkg/testing_utils.py", False),
        ("pkg/contest.py", False),
    ],
)
def test_is_test_path(path: str, expected: bool) -> None:
    assert is_test_path(path) is expected


def _bandit_item(root: Path, rel: str, test_id: str) -> dict:
    return {
        "filename": str(root / rel),
        "test_id": test_id,
        "issue_text": "issue",
        "issue_severity": "LOW",
        "issue_confidence": "HIGH",
        "line_number": 3,
    }


def test_bandit_skips_b101_in_test_files_only(tmp_path: Path) -> None:
    data = {
        "results": [
            _bandit_item(tmp_path, "tests/test_api.py", "B101"),
            _bandit_item(tmp_path, "pkg/api_test.py", "B101"),
            _bandit_item(tmp_path, "conftest.py", "B101"),
            _bandit_item(tmp_path, "pkg/api.py", "B101"),
            _bandit_item(tmp_path, "tests/test_api.py", "B307"),
        ]
    }
    findings = BanditAnalyzer().parse_results(data, tmp_path)
    got = {(f.path, f.rule) for f in findings}
    assert got == {("pkg/api.py", "B101")}

    # Opting in keeps other security rules in tests, but never B101.
    findings = BanditAnalyzer().parse_results(data, tmp_path, security_in_tests=True)
    got = {(f.path, f.rule) for f in findings}
    assert got == {("pkg/api.py", "B101"), ("tests/test_api.py", "B307")}


@pytest.mark.skipif(shutil.which("bandit") is None, reason="bandit not installed")
def test_analyze_ignores_pytest_asserts(tmp_path: Path) -> None:
    pkg = tmp_path / "newsapp"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "core.py").write_text(
        "def add(a, b):\n    assert a is not None\n    return a + b\n",
        encoding="utf-8",
    )
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_core.py").write_text(
        "from newsapp.core import add\n\n\n"
        "def test_add():\n    assert add(1, 2) == 3\n    assert add(0, 0) == 0\n",
        encoding="utf-8",
    )
    (tmp_path / "pyproject.toml").write_text(
        "[tool.codexray]\nfail_under = 0\n", encoding="utf-8"
    )
    report = run_analysis(tmp_path, profile="standard")
    asserts = [f for f in report.findings if f.rule in {"B101", "S101"}]
    # The assert in library code is still reported; the test-file ones are not.
    assert [f.path for f in asserts] == ["newsapp/core.py"]


def _testing(rule: str, path: str) -> Finding:
    return Finding(
        rule=rule,
        tool="testing",
        message="missing",
        severity=Severity.MEDIUM,
        category=Category.TESTING,
        path=path,
    )


def test_untested_module_hotspots_ranks_directories() -> None:
    findings = [
        _testing("TEST004", "newsfetch/parsers/a.py"),
        _testing("TEST004", "newsfetch/parsers/b.py"),
        _testing("TEST006", "newsfetch/parsers/b.py"),  # same module, counted once
        _testing("TEST005", "newsfetch/parsers/b.py"),  # symbol-level, ignored
        _testing("TEST004", "newsfetch/utils.py"),
        _testing("TEST004", "cli.py"),  # root file, no directory to name
    ]
    assert untested_module_hotspots(findings) == ["newsfetch/parsers", "newsfetch"]


def test_recommendation_names_project_directories() -> None:
    findings = [
        _testing("TEST004", "newsfetch/parsers/a.py"),
        _testing("TEST004", "newsfetch/parsers/b.py"),
        _testing("TEST004", "newsfetch/utils.py"),
    ]
    recs = generate_recommendations(findings, score=80, metrics={}, clusters=[])
    rec = next(r for r in recs if r.startswith("Add tests for"))
    assert "routes/" not in rec and "handler/" not in rec
    assert rec.endswith("Start with newsfetch/parsers/ and newsfetch/.")


def test_recommendation_drops_clause_without_directories() -> None:
    findings = [_testing("TEST004", "app.py"), _testing("TEST005", "app.py")]
    recs = generate_recommendations(findings, score=80, metrics={}, clusters=[])
    rec = next(r for r in recs if r.startswith("Add tests for"))
    assert "Start with" not in rec
    assert rec.endswith("testing findings).")


def test_docstring_coverage_ignores_test_files(tmp_path: Path) -> None:
    from codexray.analyzers.base import AnalysisContext
    from codexray.cache import AnalysisCache
    from codexray.config import CodexRayConfig
    from codexray.core.discovery import discover_python_files
    from codexray.native.docs import DocCoverageAnalyzer

    (tmp_path / "app.py").write_text(
        'def documented():\n    """Doc."""\n\n\ndef bare():\n    pass\n', encoding="utf-8"
    )
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_app.py").write_text(
        "def test_one():\n    pass\n\n\ndef test_two():\n    pass\n", encoding="utf-8"
    )
    (tmp_path / "conftest.py").write_text("def fixture_helper():\n    pass\n", encoding="utf-8")

    config = CodexRayConfig.load(tmp_path)
    ctx = AnalysisContext(
        root=tmp_path,
        files=discover_python_files(tmp_path, config),
        config=config,
        cache=AnalysisCache(tmp_path, enabled=False),
        profile="standard",
    )
    findings = DocCoverageAnalyzer().analyze(ctx)

    assert {f.path for f in findings if f.rule == "DOC002"} == {"app.py"}
    assert ctx.extra["doc_coverage"] == 50.0


def test_recommendations_use_singular_for_one() -> None:
    from codexray.intelligence.engine import generate_recommendations

    one_sec = Finding(
        rule="B105",
        tool="bandit",
        message="Possible hardcoded password",
        severity=Severity.LOW,
        category=Category.SECURITY,
        path="app.py",
    )
    recs = generate_recommendations([one_sec], score=90.0, metrics={}, clusters=[])

    assert "Review 1 security finding, starting with Possible hardcoded password (B105)." in recs
