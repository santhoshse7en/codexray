"""Bandit security analyzer adapter."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from codexray.analyzers.base import AnalysisContext
from codexray.analyzers.utils import (
    TEST_ONLY_SUPPRESSED_RULES,
    is_test_path,
    run_json,
    which,
)
from codexray.core.models import Category, Finding, Severity

_SEV = {
    "HIGH": Severity.HIGH,
    "MEDIUM": Severity.MEDIUM,
    "LOW": Severity.LOW,
    "UNDEFINED": Severity.INFO,
}

_CONFIDENCE = {"HIGH": 0.9, "MEDIUM": 0.7, "LOW": 0.5}


class BanditAnalyzer:
    name = "bandit"
    profiles = {"standard", "deep"}

    def is_available(self) -> bool:
        return which("bandit") is not None

    def analyze(self, ctx: AnalysisContext) -> list[Finding]:
        if not self.is_available():
            return []
        data = run_json(
            [
                which("bandit") or "bandit",
                "-r",
                str(ctx.root),
                "-f",
                "json",
                "-q",
                "-x",
                ",".join(ctx.config.exclude),
            ],
            cwd=ctx.root,
            timeout=180,
        )
        return self.parse_results(
            data, ctx.root, security_in_tests=ctx.config.security_in_tests
        )

    def parse_results(
        self, data: Any, root: Path, *, security_in_tests: bool = False
    ) -> list[Finding]:
        """Normalise Bandit JSON output into findings.

        Findings in test files are dropped unless ``security_in_tests`` is set: test
        code is full of fake credentials and deliberately unsafe calls. B101 (``assert``
        used) is always dropped there, since plain asserts are how pytest works.
        """
        if not isinstance(data, dict):
            return []
        findings: list[Finding] = []
        for item in data.get("results") or []:
            filename = item.get("filename") or ""
            try:
                rel = Path(filename).resolve().relative_to(root.resolve()).as_posix()
            except Exception:
                rel = filename
            rule = item.get("test_id") or "B000"
            # Test code is full of fake passwords, pickle round-trips and requests
            # without timeouts. Skip it unless security_in_tests is set (B101 always).
            if is_test_path(rel) and (
                rule in TEST_ONLY_SUPPRESSED_RULES or not security_in_tests
            ):
                continue
            conf = item.get("issue_confidence") or "MEDIUM"
            findings.append(
                Finding(
                    rule=rule,
                    tool=self.name,
                    message=item.get("issue_text") or "Security issue",
                    severity=_SEV.get(item.get("issue_severity") or "MEDIUM", Severity.MEDIUM),
                    category=Category.SECURITY,
                    path=rel,
                    line=item.get("line_number"),
                    confidence=_CONFIDENCE.get(conf, 0.7),
                    effort_minutes=25,
                    rationale=item.get("more_info"),
                    tags=["security", "bandit"],
                )
            )
        return findings
