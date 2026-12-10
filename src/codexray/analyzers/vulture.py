"""Vulture dead-code adapter with graceful skip."""

from __future__ import annotations

import re

from codexray.analyzers.base import AnalysisContext
from codexray.analyzers.utils import run_text, which
from codexray.core.models import Category, Finding, Severity

_LINE_RE = re.compile(
    r"^(?P<path>.+?):(?P<line>\d+): (?P<confidence>\d+)% unused (?P<kind>\w+) '(?P<name>[^']+)'"
)


class VultureAnalyzer:
    name = "vulture"
    profiles = {"standard", "deep"}

    def is_available(self) -> bool:
        return which("vulture") is not None

    def analyze(self, ctx: AnalysisContext) -> list[Finding]:
        if not self.is_available():
            return []
        code, out, _ = run_text(
            [which("vulture") or "vulture", str(ctx.root), "--min-confidence", "60"],
            cwd=ctx.root,
            timeout=180,
        )
        findings: list[Finding] = []
        for line in out.splitlines():
            m = _LINE_RE.match(line.strip())
            if not m:
                continue
            conf = int(m.group("confidence")) / 100.0
            try:
                from pathlib import Path

                rel = Path(m.group("path")).resolve().relative_to(ctx.root.resolve()).as_posix()
            except Exception:
                rel = m.group("path")
            findings.append(
                Finding(
                    rule="VULTURE",
                    tool=self.name,
                    message=f"Unused {m.group('kind')} '{m.group('name')}'",
                    severity=Severity.LOW if conf < 0.8 else Severity.MEDIUM,
                    category=Category.DEAD_CODE,
                    path=rel,
                    line=int(m.group("line")),
                    confidence=conf,
                    effort_minutes=10,
                    tags=["dead-code"],
                )
            )
        return findings
