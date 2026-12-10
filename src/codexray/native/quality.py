"""Native AST indexer and basic quality checks."""

from __future__ import annotations

import ast
from pathlib import Path

from codexray.analyzers.base import AnalysisContext
from codexray.core.models import Category, Finding, Severity


class NativeQualityAnalyzer:
    name = "native-quality"
    profiles = {"fast", "standard", "deep"}

    def is_available(self) -> bool:
        return True

    def analyze(self, ctx: AnalysisContext) -> list[Finding]:
        findings: list[Finding] = []
        for path in ctx.files:
            findings.extend(self._analyze_file(path, ctx.root))
        return findings

    def _analyze_file(self, path: Path, root: Path) -> list[Finding]:
        findings: list[Finding] = []
        try:
            source = path.read_text(encoding="utf-8", errors="ignore")
            tree = ast.parse(source, filename=str(path))
        except SyntaxError as exc:
            rel = _rel(path, root)
            findings.append(
                Finding(
                    rule="SYN001",
                    tool=self.name,
                    message=f"Syntax error: {exc.msg}",
                    severity=Severity.CRITICAL,
                    category=Category.BUG,
                    path=rel,
                    line=exc.lineno,
                    col=exc.offset,
                    confidence=1.0,
                    effort_minutes=15,
                    rationale="File cannot be parsed; blocks all downstream analysis.",
                )
            )
            return findings
        except OSError:
            return findings

        rel = _rel(path, root)
        lines = source.splitlines()

        # Bare except
        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler) and node.type is None:
                findings.append(
                    Finding(
                        rule="BUG001",
                        tool=self.name,
                        message="Bare except clause swallows all exceptions",
                        severity=Severity.HIGH,
                        category=Category.BUG,
                        path=rel,
                        line=node.lineno,
                        confidence=0.95,
                        effort_minutes=10,
                        rationale="Bare except hides bugs and KeyboardInterrupt.",
                        tags=["exception-handling"],
                    )
                )
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                if node.func.id in {"eval", "exec"}:
                    findings.append(
                        Finding(
                            rule="SEC001",
                            tool=self.name,
                            message=f"Use of {node.func.id}() is dangerous",
                            # HIGH, not CRITICAL: often deliberate (setup.py version
                            # loading, code generation) and needs review, not a release stop.
                            severity=Severity.HIGH,
                            category=Category.SECURITY,
                            path=rel,
                            line=node.lineno,
                            confidence=0.9,
                            effort_minutes=30,
                            tags=["injection"],
                        )
                    )
            if isinstance(node, ast.FunctionDef):
                # Mutable default argument
                for default in node.args.defaults + node.args.kw_defaults:
                    if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                        findings.append(
                            Finding(
                                rule="BUG002",
                                tool=self.name,
                                message=f"Mutable default argument in '{node.name}'",
                                severity=Severity.HIGH,
                                category=Category.BUG,
                                path=rel,
                                line=node.lineno,
                                confidence=0.95,
                                effort_minutes=10,
                                rationale="Mutable defaults are shared across calls.",
                            )
                        )
                        break

        # TODO / FIXME density signal
        for i, line in enumerate(lines, start=1):
            stripped = line.strip()
            if stripped.startswith("#") and any(
                m in stripped.upper() for m in ("TODO", "FIXME", "XXX", "HACK")
            ):
                findings.append(
                    Finding(
                        rule="MAINT001",
                        tool=self.name,
                        message=f"Outstanding marker: {stripped[:80]}",
                        severity=Severity.INFO,
                        category=Category.MAINTAINABILITY,
                        path=rel,
                        line=i,
                        confidence=0.6,
                        effort_minutes=15,
                    )
                )
        return findings


def _rel(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()
