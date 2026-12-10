"""Documentation coverage metrics."""

from __future__ import annotations

import ast
from pathlib import Path

from codexray.analyzers.base import AnalysisContext
from codexray.analyzers.utils import is_test_path
from codexray.core.models import Category, Finding, Severity


class DocCoverageAnalyzer:
    name = "native-docs"
    profiles = {"standard", "deep"}

    def is_available(self) -> bool:
        return True

    def analyze(self, ctx: AnalysisContext) -> list[Finding]:
        findings: list[Finding] = []
        documented = 0
        total = 0
        for path in ctx.files:
            rel = _rel(path, ctx.root)
            # Test functions are named for what they check; docstrings there are optional
            # and would otherwise swamp the documentation score.
            if is_test_path(rel):
                continue
            try:
                tree = ast.parse(path.read_text(encoding="utf-8", errors="ignore"))
            except (OSError, SyntaxError):
                continue
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    if node.name.startswith("_"):
                        continue
                    total += 1
                    if ast.get_docstring(node):
                        documented += 1
                    else:
                        findings.append(
                            Finding(
                                rule="DOC002",
                                tool=self.name,
                                message=f"Missing docstring on public {type(node).__name__} '{node.name}'",
                                severity=Severity.LOW,
                                category=Category.DOCUMENTATION,
                                path=rel,
                                line=node.lineno,
                                confidence=0.8,
                                effort_minutes=5,
                            )
                        )
        coverage = (documented / total * 100.0) if total else 100.0
        ctx.extra["doc_coverage"] = round(coverage, 1)
        if total and coverage < 50:
            findings.append(
                Finding(
                    rule="DOC003",
                    tool=self.name,
                    message=f"Low public docstring coverage: {coverage:.1f}% ({documented}/{total})",
                    severity=Severity.MEDIUM,
                    category=Category.DOCUMENTATION,
                    confidence=0.9,
                    effort_minutes=max(30, (total - documented) * 5),
                )
            )
        return findings


def _rel(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()
