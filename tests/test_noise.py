"""Regression tests for noisy findings and generic recommendations."""

from __future__ import annotations

from pathlib import Path

import pytest

from codexray.analyzers.bandit import BanditAnalyzer
from codexray.analyzers.base import AnalysisContext
from codexray.analyzers.utils import is_test_path
from codexray.cache import AnalysisCache
from codexray.config import CodexRayConfig
from codexray.core.discovery import discover_python_files
from codexray.core.models import Category, Finding, Severity
from codexray.intelligence.engine import generate_recommendations


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("tests/test_api.py", True),
        ("tests/helpers.py", True),
        ("test/unit/thing.py", True),
        ("pkg/test_models.py", True),
        ("pkg/models_test.py", True),
        ("conftest.py", True),
        ("pkg/models.py", False),
        ("pkg/testing_utils.py", False),
        ("contest.py", False),
    ],
)
def test_is_test_path(path: str, expected: bool) -> None:
    assert is_test_path(path) is expected


def _ctx(root: Path) -> AnalysisContext:
    config = CodexRayConfig.load(root)
    return AnalysisContext(
        root=root,
        files=discover_python_files(root, config),
        config=config,
        cache=AnalysisCache(root, enabled=False),
        profile="standard",
    )


def test_bandit_ignores_asserts_in_tests_only(tmp_path: Path) -> None:
    analyzer = BanditAnalyzer()
    if not analyzer.is_available():
        pytest.skip("bandit not installed")
    (tmp_path / "app.py").write_text(
        "def check(x):\n    assert x > 0\n    return x\n", encoding="utf-8"
    )
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_app.py").write_text(
        "from app import check\n\ndef test_check():\n    assert check(1) == 1\n",
        encoding="utf-8",
    )
    (tmp_path / "conftest.py").write_text("assert True\n", encoding="utf-8")

    findings = analyzer.analyze(_ctx(tmp_path))
    b101_paths = {f.path for f in findings if f.rule == "B101"}

    assert b101_paths == {"app.py"}


def _test004(path: str) -> Finding:
    return Finding(
        rule="TEST004",
        tool="testing",
        message=f"Missing test case file for module '{path}'",
        severity=Severity.MEDIUM,
        category=Category.TESTING,
        path=path,
    )


def _testing_rec(findings: list[Finding]) -> str:
    recs = generate_recommendations(findings, score=75.0, metrics={}, clusters=[])
    return next(r for r in recs if r.startswith("Add tests for"))


def test_testing_recommendation_names_real_directories() -> None:
    findings = [
        _test004("newsfetch/strategies/meta.py"),
        _test004("newsfetch/strategies/jsonld.py"),
        _test004("newsfetch/strategies/semantic.py"),
        _test004("newsfetch/client/http.py"),
        _test004("newsfetch/client/proxy.py"),
        _test004("newsfetch/cli.py"),
    ]
    rec = _testing_rec(findings)

    assert "routes/" not in rec and "handler/" not in rec
    assert rec.endswith("Start with newsfetch/strategies/ and newsfetch/client/.")


def test_testing_recommendation_omits_focus_for_flat_layout() -> None:
    rec = _testing_rec([_test004("cli.py"), _test004("api.py")])

    assert rec == "Add tests for 2 untested modules (2 testing findings)."
