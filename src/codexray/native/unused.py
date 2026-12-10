"""Native unused import / unused local variable / unused argument detection."""

from __future__ import annotations

import ast
from pathlib import Path

from codexray.analyzers.base import AnalysisContext
from codexray.analyzers.utils import is_test_path
from codexray.core.models import Category, Finding, Severity


class UnusedAnalyzer:
    """Detect unused imports, locals, and arguments via AST scopes."""

    name = "native-unused"
    profiles = {"fast", "standard", "deep"}

    def is_available(self) -> bool:
        return True

    def analyze(self, ctx: AnalysisContext) -> list[Finding]:
        findings: list[Finding] = []
        for path in ctx.files:
            findings.extend(_analyze_file(path, ctx.root))
        return findings


def _analyze_file(path: Path, root: Path) -> list[Finding]:
    try:
        source = path.read_text(encoding="utf-8", errors="ignore")
        tree = ast.parse(source, filename=str(path))
    except (OSError, SyntaxError):
        return []

    rel = _rel(path, root)
    findings: list[Finding] = []
    findings.extend(_unused_imports(tree, rel))
    findings.extend(_unused_locals(tree, rel))
    return findings


def _unused_imports(tree: ast.AST, rel: str) -> list[Finding]:
    imports: dict[str, tuple[int, str]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                name = alias.asname or alias.name.split(".")[0]
                imports[name] = (node.lineno, alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module == "__future__":
                continue
            for alias in node.names:
                if alias.name == "*":
                    continue
                name = alias.asname or alias.name
                imports[name] = (node.lineno, f"{node.module or ''}.{alias.name}")

    used: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            used.add(node.id)
        elif isinstance(node, ast.Attribute):
            root_name = node
            while isinstance(root_name, ast.Attribute):
                root_name = root_name.value  # type: ignore[assignment]
            if isinstance(root_name, ast.Name):
                used.add(root_name.id)

    findings: list[Finding] = []
    for name, (lineno, original) in sorted(imports.items(), key=lambda x: x[1][0]):
        if name.startswith("_"):
            continue
        if name in used:
            continue
        findings.append(
            Finding(
                rule="F401",
                tool="native-unused",
                message=f"Unused import '{original}' (as '{name}')",
                severity=Severity.MEDIUM,
                category=Category.QUALITY,
                path=rel,
                line=lineno,
                confidence=0.85,
                effort_minutes=2,
                tags=["unused", "import"],
            )
        )
    return findings


def _unused_locals(tree: ast.Module, rel: str) -> list[Finding]:
    findings: list[Finding] = []
    funcs = (ast.FunctionDef, ast.AsyncFunctionDef)
    nested: set[ast.AST] = set()
    for node in ast.walk(tree):
        if isinstance(node, funcs):
            nested.update(n for n in ast.walk(node) if n is not node and isinstance(n, funcs))
    in_tests = is_test_path(rel)
    for node in ast.walk(tree):
        if isinstance(node, funcs):
            check_args = not (
                in_tests  # pytest fixtures are requested by parameter name
                or node.decorator_list  # routes, fixtures, signal handlers, overrides
                or node in nested  # callbacks with a signature fixed by the caller
                or _is_stub(node)  # interface / abstract method bodies
            )
            findings.extend(_unused_in_function(node, rel, check_args=check_args))
    return findings


def _is_stub(func: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Body is only a docstring, `pass`, `...` or `raise NotImplementedError`."""
    for stmt in func.body:
        if isinstance(stmt, ast.Pass):
            continue
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
            continue  # docstring or ...
        if isinstance(stmt, ast.Raise):
            exc = stmt.exc.func if isinstance(stmt.exc, ast.Call) else stmt.exc
            if isinstance(exc, ast.Name) and exc.id == "NotImplementedError":
                continue
        return False
    return True


def _unused_in_function(
    func: ast.FunctionDef | ast.AsyncFunctionDef, rel: str, *, check_args: bool = True
) -> list[Finding]:
    """Find unused locals and unused arguments (PyCharm/Ruff F841/ARG style)."""
    nested_scopes: list[ast.AST] = []
    for child in ast.walk(func):
        if child is func:
            continue
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            nested_scopes.append(child)

    nested_store_nodes: set[ast.AST] = set()
    for scope in nested_scopes:
        for sub in ast.walk(scope):
            nested_store_nodes.add(sub)

    assigned: dict[str, int] = {}
    used: set[str] = set()

    arg_nodes = func.args.args + func.args.posonlyargs + func.args.kwonlyargs
    arg_names = {a.arg: (a.lineno if hasattr(a, "lineno") else func.lineno) for a in arg_nodes}
    if func.args.vararg:
        arg_names[func.args.vararg.arg] = getattr(func.args.vararg, "lineno", func.lineno)
    if func.args.kwarg:
        arg_names[func.args.kwarg.arg] = getattr(func.args.kwarg, "lineno", func.lineno)

    for node in ast.walk(func):
        if node is func:
            continue
        if isinstance(node, ast.Name):
            if isinstance(node.ctx, ast.Store):
                if node in nested_store_nodes:
                    continue
                if node.id not in assigned:
                    assigned[node.id] = node.lineno
            elif isinstance(node.ctx, (ast.Load, ast.Del)):
                used.add(node.id)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            if node not in nested_store_nodes and node.name not in assigned:
                assigned[node.name] = node.lineno
        elif isinstance(node, ast.NamedExpr):  # walrus :=
            target = node.target
            if isinstance(target, ast.Name) and target.id not in assigned:
                if target not in nested_store_nodes:
                    assigned[target.id] = node.lineno

    findings: list[Finding] = []

    # Unused locals (assigned, never read) — PyCharm: "value is not used"
    for name, lineno in sorted(assigned.items(), key=lambda x: x[1]):
        if name.startswith("_"):
            continue
        if name in arg_names:
            continue
        if name in used:
            continue
        if name in {"self", "cls"}:
            continue
        findings.append(
            Finding(
                rule="F841",
                tool="native-unused",
                message=f"Local variable '{name}' value is not used",
                severity=Severity.MEDIUM,
                category=Category.QUALITY,
                path=rel,
                line=lineno,
                confidence=0.8,
                effort_minutes=3,
                tags=["unused", "variable"],
                rationale=f"In function '{func.name}', '{name}' is assigned but never read.",
            )
        )

    # Unused arguments — often reported by IDEs as unused local
    for name, lineno in sorted(arg_names.items(), key=lambda x: x[1]) if check_args else ():
        if name.startswith("_"):
            continue
        if name in {"self", "cls"}:
            continue
        if name in used:
            continue
        findings.append(
            Finding(
                rule="ARG001",
                tool="native-unused",
                message=f"Argument '{name}' of '{func.name}' is never used",
                severity=Severity.LOW,
                category=Category.QUALITY,
                path=rel,
                line=lineno,
                confidence=0.75,
                effort_minutes=5,
                tags=["unused", "argument"],
                rationale=(
                    f"Parameter '{name}' of '{func.name}' is never referenced. "
                    f"Prefix with '_' if unused intentionally."
                ),
            )
        )
    return findings


def _rel(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()
