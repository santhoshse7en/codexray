"""Import graph, circular dependency, and architecture analysis."""

from __future__ import annotations

import ast
from collections import defaultdict
from pathlib import Path

from codexray.analyzers.base import AnalysisContext
from codexray.core.models import Category, Finding, Severity


class ImportGraphAnalyzer:
    name = "native-architecture"
    profiles = {"fast", "standard", "deep"}

    def is_available(self) -> bool:
        return True

    def analyze(self, ctx: AnalysisContext) -> list[Finding]:
        graph = build_import_graph(ctx.files, ctx.root)
        ctx.extra["import_graph"] = graph
        findings: list[Finding] = []

        cycles = find_cycles(graph["module_edges"])
        for cycle in cycles[:50]:
            findings.append(
                Finding(
                    rule="ARCH001",
                    tool=self.name,
                    message=f"Circular import: {' → '.join(cycle + [cycle[0]])}",
                    severity=Severity.HIGH,
                    category=Category.ARCHITECTURE,
                    path=cycle[0].replace(".", "/") + ".py",
                    confidence=0.85,
                    effort_minutes=45,
                    rationale="Circular imports increase coupling and complicate testing.",
                    tags=["cycle"],
                    metadata={"cycle": cycle},
                )
            )

        # High fan-out modules
        fan_out = {m: len(deps) for m, deps in graph["module_edges"].items()}
        for module, count in sorted(fan_out.items(), key=lambda x: -x[1])[:20]:
            if count >= 15:
                findings.append(
                    Finding(
                        rule="ARCH002",
                        tool=self.name,
                        message=f"High fan-out module '{module}' imports {count} modules",
                        severity=Severity.MEDIUM,
                        category=Category.ARCHITECTURE,
                        path=module.replace(".", "/") + ".py",
                        confidence=0.75,
                        effort_minutes=60,
                        tags=["fan-out"],
                    )
                )

        # Orphan modules — deep profile only (higher false-positive rate)
        if ctx.profile == "deep":
            imported: set[str] = set()
            for deps in graph["module_edges"].values():
                imported.update(deps)
            for module in graph["modules"]:
                name = module.rsplit(".", 1)[-1]
                if module in imported:
                    continue
                if name in {"__init__", "conftest", "setup", "__main__"}:
                    continue
                if any(
                    part in {"tests", "test", "cli", "examples"}
                    for part in module.split(".")
                ):
                    continue
                if module.count(".") >= 1:
                    findings.append(
                        Finding(
                            rule="ARCH003",
                            tool=self.name,
                            message=f"Possibly orphaned module '{module}' (never imported)",
                            severity=Severity.LOW,
                            category=Category.DEAD_CODE,
                            path=module.replace(".", "/") + ".py",
                            confidence=0.45,
                            effort_minutes=20,
                            tags=["orphan"],
                        )
                    )
        return findings


def _detect_src_layout(root: Path) -> bool:
    return (root / "src").is_dir()


def build_import_graph(files: list[Path], root: Path) -> dict:
    modules: set[str] = set()
    edges: dict[str, set[str]] = defaultdict(set)
    file_to_module: dict[str, str] = {}
    strip_src = _detect_src_layout(root)

    for path in files:
        mod = path_to_module(path, root, strip_src=strip_src)
        modules.add(mod)
        file_to_module[str(path)] = mod

    module_set = modules
    for path in files:
        mod = file_to_module[str(path)]
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="ignore"))
        except (OSError, SyntaxError):
            continue
        for node in _runtime_imports(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    target = _resolve(alias.name, module_set)
                    if target:
                        edges[mod].add(target)
            elif isinstance(node, ast.ImportFrom):
                if node.module is None and not node.level:
                    continue
                base = node.module or ""
                if node.level:
                    parts = mod.split(".")
                    base_parts = parts[: max(0, len(parts) - node.level)]
                    if node.module:
                        base_parts.append(node.module)
                    base = ".".join(p for p in base_parts if p)
                target = _resolve(base, module_set)
                if target:
                    edges[mod].add(target)

    return {
        "modules": sorted(modules),
        "module_edges": {k: sorted(v) for k, v in sorted(edges.items())},
        "file_to_module": file_to_module,
    }


def _runtime_imports(tree: ast.Module) -> list[ast.Import | ast.ImportFrom]:
    """Imports that run when the module is imported.

    Skips ``if TYPE_CHECKING:`` blocks (never executed) and function bodies (deferred
    imports, the usual way to break a cycle), so neither creates a false cycle.
    """
    found: list[ast.Import | ast.ImportFrom] = []

    def visit(stmts: list[ast.stmt]) -> None:
        for stmt in stmts:
            if isinstance(stmt, (ast.Import, ast.ImportFrom)):
                found.append(stmt)
            elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            elif isinstance(stmt, ast.If):
                if _is_type_checking(stmt.test):
                    visit(stmt.orelse)
                else:
                    visit(stmt.body)
                    visit(stmt.orelse)
            elif isinstance(stmt, ast.ClassDef):
                visit(stmt.body)
            elif isinstance(stmt, (ast.Try, ast.With)) or type(stmt).__name__ == "TryStar":
                for field in ("body", "orelse", "finalbody"):
                    visit(getattr(stmt, field, []) or [])
                for handler in getattr(stmt, "handlers", []) or []:
                    visit(handler.body)

    visit(tree.body)
    return found


def _is_type_checking(test: ast.expr) -> bool:
    """``TYPE_CHECKING``, ``typing.TYPE_CHECKING`` or ``t.TYPE_CHECKING``."""
    if isinstance(test, ast.Name):
        return test.id == "TYPE_CHECKING"
    return isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"


def path_to_module(path: Path, root: Path, *, strip_src: bool | None = None) -> str:
    rel = path.relative_to(root).with_suffix("")
    parts = list(rel.parts)
    if strip_src is None:
        strip_src = _detect_src_layout(root)
    if strip_src and parts and parts[0] == "src":
        parts = parts[1:]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts) if parts else path.stem


def _resolve(name: str, modules: set[str]) -> str | None:
    if not name:
        return None
    if name in modules:
        return name
    candidates = [m for m in modules if m == name or m.startswith(name + ".")]
    if not candidates:
        return None
    return min(candidates, key=len)


def find_cycles(edges: dict[str, list[str]]) -> list[list[str]]:
    """Tarjan-inspired simple cycle enumeration via DFS (bounded)."""
    graph = {k: list(v) for k, v in edges.items()}
    cycles: list[list[str]] = []
    visited: set[str] = set()

    def dfs(node: str, stack: list[str], in_stack: set[str]) -> None:
        if len(cycles) >= 50:
            return
        visited.add(node)
        stack.append(node)
        in_stack.add(node)
        for nxt in graph.get(node, []):
            if nxt not in visited:
                dfs(nxt, stack, in_stack)
            elif nxt in in_stack:
                i = stack.index(nxt)
                cycle = stack[i:]
                # Canonical rotation
                rot = min(range(len(cycle)), key=lambda i: cycle[i:])
                canon = cycle[rot:] + cycle[:rot]
                if canon not in cycles and len(canon) > 1:
                    cycles.append(canon)
        stack.pop()
        in_stack.remove(node)

    for node in sorted(graph):
        if node not in visited:
            dfs(node, [], set())
    return cycles
