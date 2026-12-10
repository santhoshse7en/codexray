"""Regression tests for noise found by running CodexRay on requests, flask, httpx and attrs."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from codexray.analyzers.ruff import _category_for
from codexray.core.models import Category, Finding, Severity
from codexray.intelligence.engine import generate_recommendations
from codexray.native.quality import NativeQualityAnalyzer
from codexray.native.unused import _unused_locals


@pytest.mark.parametrize(
    ("code", "category"),
    [
        ("S101", Category.SECURITY),
        ("S608", Category.SECURITY),
        ("SIM102", Category.QUALITY),
        ("SIM117", Category.QUALITY),
        ("SLF001", Category.QUALITY),
    ],
)
def test_only_flake8_bandit_codes_are_security(code: str, category: Category) -> None:
    assert _category_for(code) == category


def _arg_findings(source: str, rel: str = "pkg/mod.py") -> set[str]:
    findings = _unused_locals(ast.parse(source), rel)
    return {f.message for f in findings if f.rule == "ARG001"}


def test_unused_argument_message_names_the_argument() -> None:
    got = _arg_findings("def handler(request, extra):\n    return request\n")
    assert got == {"Argument 'extra' of 'handler' is never used"}


@pytest.mark.parametrize(
    "source",
    [
        # decorated: routes, fixtures, signal handlers keep a fixed signature
        "@app.teardown_appcontext\ndef close_db(e=None):\n    db.close()\n",
        # nested callback with a signature set by its caller
        "def outer():\n    def check(sender, template):\n        return template\n"
        "    return check\n",
        # interface / abstract stubs
        "def send(self, request):\n    raise NotImplementedError\n",
        'def send(self, request):\n    """Send it."""\n    ...\n',
    ],
)
def test_unused_argument_skips_fixed_signatures(source: str) -> None:
    assert _arg_findings(source) == set()


def test_unused_argument_skips_test_files() -> None:
    # pytest fixtures are requested by parameter name and often unused in the body.
    source = "def test_index(app, client):\n    assert True\n"
    assert _arg_findings(source, rel="tests/test_app.py") == set()


def test_eval_and_exec_are_high_not_critical(tmp_path: Path) -> None:
    from codexray.analyzers.base import AnalysisContext
    from codexray.cache import AnalysisCache
    from codexray.config import CodexRayConfig
    from codexray.core.discovery import discover_python_files

    (tmp_path / "setup.py").write_text(
        "exec(open('pkg/__version__.py').read())\n", encoding="utf-8"
    )
    config = CodexRayConfig.load(tmp_path)
    ctx = AnalysisContext(
        root=tmp_path,
        files=discover_python_files(tmp_path, config),
        config=config,
        cache=AnalysisCache(tmp_path, enabled=False),
        profile="standard",
    )
    sec = [f for f in NativeQualityAnalyzer().analyze(ctx) if f.rule == "SEC001"]
    assert [f.severity for f in sec] == [Severity.HIGH]


def _sec(rule: str, message: str, severity: Severity = Severity.LOW) -> Finding:
    return Finding(
        rule=rule,
        tool="bandit",
        message=message,
        severity=severity,
        category=Category.SECURITY,
        path="pkg/mod.py",
    )


def test_security_recommendation_names_the_most_common_issue() -> None:
    findings = [
        _sec("B113", "Call to requests without timeout"),
        _sec("B113", "Call to requests without timeout"),
        _sec("B113", "Call to requests without timeout"),
        _sec("B324", "Use of weak SHA1 hash for security. Consider usedforsecurity=False"),
    ]
    recs = generate_recommendations(findings, score=90.0, metrics={}, clusters=[])
    assert (
        "Review 4 security findings, most often: Call to requests without timeout (B113, 3×)."
        in recs
    )


def test_single_critical_finding_uses_singular() -> None:
    crit = _sec("X001", "Hardcoded production key", Severity.CRITICAL)
    recs = generate_recommendations([crit], score=60.0, metrics={}, clusters=[])
    assert "Address 1 critical finding first — it blocks safe releases." in recs


def test_import_cycles_ignore_type_checking_and_deferred_imports(tmp_path: Path) -> None:
    from codexray.native.architecture import build_import_graph, find_cycles

    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "app.py").write_text("from pkg.ctx import current\n", encoding="utf-8")
    (pkg / "ctx.py").write_text(
        "import typing as t\n\n"
        "if t.TYPE_CHECKING:\n    from pkg.app import App\n\n"
        "def current():\n    from pkg.app import App\n    return App\n",
        encoding="utf-8",
    )
    files = sorted(pkg.glob("*.py"))
    assert find_cycles(build_import_graph(files, tmp_path)["module_edges"]) == []

    # A real module-level import back still counts.
    (pkg / "ctx.py").write_text("from pkg.app import App\n", encoding="utf-8")
    assert find_cycles(build_import_graph(files, tmp_path)["module_edges"]) != []


def test_which_finds_tools_next_to_the_interpreter(monkeypatch: pytest.MonkeyPatch) -> None:
    import sys

    from codexray.analyzers.utils import which

    # Simulate pipx/uvx: the tool's environment is not on PATH at all.
    monkeypatch.setenv("PATH", "")
    found = which("ruff")
    assert found is not None
    assert Path(found).parent == Path(sys.executable).parent


def test_pip_audit_targets_the_project_not_the_environment(tmp_path: Path) -> None:
    from codexray.analyzers.pip_audit import _audit_target

    assert _audit_target(tmp_path) is None
    (tmp_path / "pyproject.toml").write_text("[project]\\nname = 'x'\\n", encoding="utf-8")
    assert _audit_target(tmp_path) == [str(tmp_path)]
    (tmp_path / "requirements.txt").write_text("requests\\n", encoding="utf-8")
    assert _audit_target(tmp_path) == ["-r", str(tmp_path / "requirements.txt")]
