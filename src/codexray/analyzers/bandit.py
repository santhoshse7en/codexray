"""Bandit security analyzer adapter."""

from __future__ import annotations

from codexray.analyzers.base import AnalysisContext
from codexray.analyzers.utils import run_json, which
from codexray.core.models import Category, Finding, Severity

_SEV = {
    "HIGH": Severity.HIGH,
    "MEDIUM": Severity.MEDIUM,
    "LOW": Severity.LOW,
    "UNDEFINED": Severity.INFO,
}


class BanditAnalyzer:
    name = "bandit"
    profiles = {"standard", "deep"}

    def is_available(self) -> bool:
        return which("bandit") is not None

    def analyze(self, ctx: AnalysisContext) -> list[Finding]:
        if not self.is_available():
            return []
        # Prefer python -m bandit for reliability
        data = run_json(
            [
                "bandit",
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
        if not isinstance(data, dict):
            return []
        findings: list[Finding] = []
        for item in data.get("results") or []:
            filename = item.get("filename") or ""
            try:
                from pathlib import Path

                rel = Path(filename).resolve().relative_to(ctx.root.resolve()).as_posix()
            except Exception:
                rel = filename
            conf = item.get("issue_confidence") or "MEDIUM"
            conf_map = {"HIGH": 0.9, "MEDIUM": 0.7, "LOW": 0.5}
            findings.append(
                Finding(
                    rule=item.get("test_id") or "B000",
                    tool=self.name,
                    message=item.get("issue_text") or "Security issue",
                    severity=_SEV.get(item.get("issue_severity") or "MEDIUM", Severity.MEDIUM),
                    category=Category.SECURITY,
                    path=rel,
                    line=item.get("line_number"),
                    confidence=conf_map.get(conf, 0.7),
                    effort_minutes=25,
                    rationale=item.get("more_info"),
                    tags=["security", "bandit"],
                )
            )
        return findings
