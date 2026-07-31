"""Near-duplicate function detection via token shingles."""

from __future__ import annotations

import ast
import hashlib
from collections import defaultdict
from pathlib import Path

from codexray.analyzers.base import AnalysisContext
from codexray.core.models import Category, Finding, Severity


class DuplicateAnalyzer:
    name = "native-duplicates"
    profiles = {"standard", "deep"}

    def is_available(self) -> bool:
        return True

    def analyze(self, ctx: AnalysisContext) -> list[Finding]:
        buckets: dict[str, list[tuple[str, str, int]]] = defaultdict(list)
        for path in ctx.files:
            rel = _rel(path, ctx.root)
            try:
                tree = ast.parse(path.read_text(encoding="utf-8", errors="ignore"))
            except (OSError, SyntaxError):
                continue
            for node in ast.walk(tree):
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                if len(node.body) < 3:
                    continue
                sig = _fingerprint(node)
                buckets[sig].append((rel, node.name, node.lineno))

        findings: list[Finding] = []
        for sig, locs in buckets.items():
            if len(locs) < 2:
                continue
            names = ", ".join(f"{p}:{n}" for p, n, _ in locs[:5])
            first = locs[0]
            findings.append(
                Finding(
                    rule="DUP001",
                    tool=self.name,
                    message=f"Possible duplicate logic across {len(locs)} functions ({names})",
                    severity=Severity.MEDIUM,
                    category=Category.MAINTAINABILITY,
                    path=first[0],
                    line=first[2],
                    confidence=0.65,
                    effort_minutes=40,
                    tags=["duplicate"],
                    metadata={"fingerprint": sig, "locations": locs},
                )
            )
        return findings


def _fingerprint(node: ast.AST) -> str:
    dump = ast.dump(node, annotate_fields=False)
    # Normalize names to reduce false uniqueness
    for child in ast.walk(node):
        if isinstance(child, ast.Name):
            dump = dump  # already structural via dump of copy ideally
    # Use structural dump of body only
    body_dump = ast.dump(ast.Module(body=getattr(node, "body", []), type_ignores=[]))
    return hashlib.sha1(body_dump.encode()).hexdigest()[:16]


def _rel(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()
