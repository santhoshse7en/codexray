"""Ruff linter adapter."""

from __future__ import annotations

import sys
from pathlib import Path

from codexray.analyzers.base import AnalysisContext
from codexray.analyzers.utils import (
    TEST_ONLY_SUPPRESSED_RULES,
    is_test_path,
    run_json,
    which,
)
from codexray.core.models import Category, Finding, Fix, Severity
from codexray.core.python_version import ruff_target_version

_SEVERITY_MAP = {
    "E": Severity.MEDIUM,
    "W": Severity.LOW,
    "F": Severity.HIGH,
    "B": Severity.HIGH,
    "S": Severity.HIGH,
    "I": Severity.LOW,
    "UP": Severity.LOW,
    "D": Severity.LOW,
    "C": Severity.MEDIUM,
    "N": Severity.LOW,
    "A": Severity.MEDIUM,
    "SIM": Severity.LOW,
    "RET": Severity.LOW,
    "ARG": Severity.LOW,
    "PTH": Severity.LOW,
    "PL": Severity.MEDIUM,
    "RUF": Severity.MEDIUM,
    "ERA": Severity.LOW,
}


def _severity_for(code: str) -> Severity:
    for prefix, sev in sorted(_SEVERITY_MAP.items(), key=lambda x: -len(x[0])):
        if code.startswith(prefix):
            return sev
    return Severity.MEDIUM


def _category_for(code: str) -> Category:
    if code.startswith(("S", "BANDIT")):
        return Category.SECURITY
    if code.startswith(("F821", "F822", "F823")):
        return Category.BUG
    if code.startswith(("F401", "F841")):
        return Category.QUALITY
    if code.startswith("F"):
        return Category.QUALITY
    if code.startswith("D"):
        return Category.DOCUMENTATION
    if code.startswith(("C90", "C901")):
        return Category.COMPLEXITY
    return Category.QUALITY


def _ruff_cmd() -> list[str] | None:
    if which("ruff"):
        return ["ruff"]
    # Fallback: python -m ruff (works when only installed as module)
    try:
        import ruff  # noqa: F401

        return [sys.executable, "-m", "ruff"]
    except ImportError:
        return None


class RuffAnalyzer:
    name = "ruff"
    profiles = {"fast", "standard", "deep"}

    def is_available(self) -> bool:
        return _ruff_cmd() is not None

    def analyze(self, ctx: AnalysisContext) -> list[Finding]:
        cmd = _ruff_cmd()
        if not cmd:
            return []
        target = ruff_target_version(ctx.config.resolved_python_version(ctx.root))
        # Always include pyflakes (unused imports/vars) even if project config is narrow.
        # Pin target-version so legacy 3.6 code is not flagged with modern pyupgrade rules.
        args = [
            *cmd,
            "check",
            "--output-format=json",
            f"--target-version={target}",
            "--extend-select=F401,F841",
            str(ctx.root),
        ]
        data = run_json(args, cwd=ctx.root, timeout=180)
        if not isinstance(data, list):
            return []
        findings: list[Finding] = []
        for item in data:
            code = item.get("code") or "RUF"
            loc = item.get("location") or {}
            end = item.get("end_location") or {}
            fix_data = item.get("fix")
            fix = None
            if fix_data:
                fix = Fix(
                    description=fix_data.get("message") or "Autofix available via ruff",
                    safe=True,
                    command=f"ruff check --fix {item.get('filename', '')}",
                )
            filename = item.get("filename") or ""
            try:
                rel = Path(filename).resolve().relative_to(ctx.root.resolve()).as_posix()
            except Exception:
                rel = filename
            # S101 (assert used) is pytest's idiom; not a security issue in tests.
            # D1xx (missing docstring) is likewise noise in test code.
            if is_test_path(rel) and (
                code in TEST_ONLY_SUPPRESSED_RULES or code.startswith("D1")
            ):
                continue
            findings.append(
                Finding(
                    rule=code,
                    tool=self.name,
                    message=item.get("message") or code,
                    severity=_severity_for(code),
                    category=_category_for(code),
                    path=rel,
                    line=loc.get("row"),
                    col=loc.get("column"),
                    end_line=end.get("row"),
                    end_col=end.get("column"),
                    confidence=0.9,
                    effort_minutes=5 if fix else 10,
                    fix=fix,
                    tags=["ruff", "unused"] if code in {"F401", "F841"} else ["ruff"],
                )
            )
        return findings
