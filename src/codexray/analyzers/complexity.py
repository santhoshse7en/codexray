"""Complexity analysis via Radon (integrated) with native fallback."""

from __future__ import annotations

import ast
from pathlib import Path

from codexray.analyzers.base import AnalysisContext
from codexray.core.models import Category, Finding, Severity


class ComplexityAnalyzer:
    name = "complexity"
    profiles = {"fast", "standard", "deep"}

    def is_available(self) -> bool:
        try:
            import radon  # noqa: F401

            return True
        except ImportError:
            return True  # native fallback always works

    def analyze(self, ctx: AnalysisContext) -> list[Finding]:
        threshold = ctx.config.complexity_threshold
        mi_threshold = ctx.config.mi_threshold
        findings: list[Finding] = []
        try:
            from radon.complexity import cc_visit
            from radon.metrics import mi_visit

            use_radon = True
        except ImportError:
            use_radon = False

        hotspot_count = 0
        for path in ctx.files:
            rel = _rel(path, ctx.root)
            try:
                source = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue

            if use_radon:
                try:
                    blocks = cc_visit(source)
                    mi = mi_visit(source, multi=True)
                except Exception:
                    blocks, mi = [], 100.0
                for block in blocks:
                    if block.complexity >= threshold:
                        hotspot_count += 1
                        severity = (
                            Severity.HIGH if block.complexity >= threshold * 2 else Severity.MEDIUM
                        )
                        findings.append(
                            Finding(
                                rule="CC001",
                                tool=self.name,
                                message=(
                                    f"High cyclomatic complexity in {block.fullname}: "
                                    f"{block.complexity} (threshold {threshold})"
                                ),
                                severity=severity,
                                category=Category.COMPLEXITY,
                                path=rel,
                                line=block.lineno,
                                confidence=0.95,
                                effort_minutes=min(120, block.complexity * 5),
                                tags=["cyclomatic"],
                                metadata={"complexity": block.complexity},
                            )
                        )
                if isinstance(mi, (int, float)) and mi < mi_threshold:
                    findings.append(
                        Finding(
                            rule="MI001",
                            tool=self.name,
                            message=f"Low maintainability index: {mi:.1f} (threshold {mi_threshold})",
                            severity=Severity.MEDIUM,
                            category=Category.MAINTAINABILITY,
                            path=rel,
                            confidence=0.85,
                            effort_minutes=60,
                            metadata={"mi": mi},
                        )
                    )
            else:
                findings.extend(_native_cc(path, rel, source, threshold))

        ctx.extra["complexity_hotspots"] = hotspot_count
        return findings


def _native_cc(path: Path, rel: str, source: str, threshold: int) -> list[Finding]:
    findings: list[Finding] = []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return findings
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            score = 1
            for child in ast.walk(node):
                if isinstance(
                    child,
                    (
                        ast.If,
                        ast.For,
                        ast.AsyncFor,
                        ast.While,
                        ast.ExceptHandler,
                        ast.With,
                        ast.Assert,
                        ast.BoolOp,
                    ),
                ):
                    score += 1
                if isinstance(child, ast.comprehension):
                    score += 1
            if score >= threshold:
                findings.append(
                    Finding(
                        rule="CC001",
                        tool="complexity",
                        message=f"High cyclomatic complexity in {node.name}: {score}",
                        severity=Severity.MEDIUM,
                        category=Category.COMPLEXITY,
                        path=rel,
                        line=node.lineno,
                        confidence=0.8,
                        effort_minutes=min(120, score * 5),
                    )
                )
    return findings


def _rel(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()
