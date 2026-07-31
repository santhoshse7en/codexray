"""Testing health: missing tests, coverage gaps, and suite heuristics."""

from __future__ import annotations

import ast
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from codexray.analyzers.base import AnalysisContext
from codexray.core.models import Category, Finding, Severity

_SKIP_DIR_PARTS = {
    "migrations",
    "alembic",
    "venv",
    ".venv",
    "site-packages",
    "__pycache__",
}


class TestingAnalyzer:
    name = "testing"
    profiles = {"fast", "standard", "deep"}

    def is_available(self) -> bool:
        return True

    def analyze(self, ctx: AnalysisContext) -> list[Finding]:
        findings: list[Finding] = []
        test_files = [p for p in ctx.files if _is_test_file(p)]
        src_files = [
            p
            for p in ctx.files
            if p not in test_files and not _should_skip_source(p, ctx.root)
        ]

        ratio = (len(test_files) / len(src_files)) if src_files else 1.0
        ctx.extra["test_file_ratio"] = round(ratio, 3)
        ctx.extra["test_files"] = len(test_files)
        ctx.extra["source_files"] = len(src_files)

        if src_files and ratio < 0.15:
            findings.append(
                Finding(
                    rule="TEST001",
                    tool=self.name,
                    message=(
                        f"Low test file ratio: {len(test_files)} test files for "
                        f"{len(src_files)} source files ({ratio:.0%})"
                    ),
                    severity=Severity.MEDIUM,
                    category=Category.TESTING,
                    confidence=0.7,
                    effort_minutes=120,
                    tags=["missing-tests"],
                )
            )

        coverage = _read_coverage(ctx.root)
        if coverage is not None:
            ctx.extra["line_coverage"] = coverage
            if coverage < 60:
                findings.append(
                    Finding(
                        rule="TEST002",
                        tool=self.name,
                        message=f"Line coverage is {coverage:.1f}% (below 60%)",
                        severity=Severity.HIGH if coverage < 40 else Severity.MEDIUM,
                        category=Category.TESTING,
                        confidence=0.95,
                        effort_minutes=180,
                        tags=["coverage"],
                    )
                )
        elif ctx.profile != "fast":
            findings.append(
                Finding(
                    rule="TEST003",
                    tool=self.name,
                    message="No coverage.xml / coverage.json found — run tests with coverage",
                    severity=Severity.INFO,
                    category=Category.TESTING,
                    confidence=0.9,
                    effort_minutes=20,
                    tags=["coverage"],
                )
            )

        # Index test corpus once for symbol matching
        test_text = _load_test_corpus(test_files)
        missing_modules = 0
        missing_symbols = 0

        for path in src_files:
            rel = _rel(path, ctx.root)
            stem = path.stem
            if stem in {"__init__", "conftest", "setup", "manage"}:
                continue
            if _is_low_value_for_unit_tests(path, stem):
                continue

            has_module_test = _has_module_test(path, ctx.root, test_files)
            public_symbols = _public_symbols(path)
            if not public_symbols:
                continue

            if not has_module_test:
                missing_modules += 1
                findings.append(
                    Finding(
                        rule="TEST004",
                        tool=self.name,
                        message=(
                            f"Missing test case file for module '{rel}' "
                            f"(expected test_{stem}.py or {stem}_test.py)"
                        ),
                        severity=Severity.MEDIUM,
                        category=Category.TESTING,
                        path=rel,
                        confidence=0.75,
                        effort_minutes=45,
                        tags=["missing-tests", "module"],
                        rationale="No corresponding test module found for this source file.",
                        metadata={"symbols": [s[1] for s in public_symbols[:20]]},
                    )
                )

            # Per-symbol gaps (limit noise when whole module is untested)
            per_file_limit = 3 if not has_module_test else 15
            emitted = 0
            for kind, name, lineno in public_symbols:
                if _symbol_mentioned(name, test_text):
                    continue
                missing_symbols += 1
                if emitted >= per_file_limit:
                    continue
                emitted += 1
                findings.append(
                    Finding(
                        rule="TEST005",
                        tool=self.name,
                        message=f"Missing test case for public {kind} '{name}'",
                        severity=Severity.LOW if has_module_test else Severity.MEDIUM,
                        category=Category.TESTING,
                        path=rel,
                        line=lineno,
                        confidence=0.65,
                        effort_minutes=25,
                        tags=["missing-tests", "symbol"],
                        rationale=(
                            f"No reference to '{name}' found in test files. "
                            f"Add tests/test_{stem}.py::test_{name.replace('.', '_')} or similar."
                        ),
                    )
                )

        # Uncovered files from coverage.xml (precise when available)
        for uncovered in _uncovered_files(ctx.root, ctx.root)[:30]:
            findings.append(
                Finding(
                    rule="TEST006",
                    tool=self.name,
                    message=f"Zero line coverage for '{uncovered}'",
                    severity=Severity.HIGH,
                    category=Category.TESTING,
                    path=uncovered,
                    confidence=0.95,
                    effort_minutes=60,
                    tags=["coverage", "missing-tests"],
                )
            )

        ctx.extra["missing_test_modules"] = missing_modules
        ctx.extra["missing_test_symbols"] = missing_symbols
        return findings


def _is_test_file(path: Path) -> bool:
    name = path.name
    if name.startswith("test_") or name.endswith("_test.py"):
        return True
    parts = {p.lower() for p in path.parts}
    return "tests" in parts or "test" in parts


def _should_skip_source(path: Path, root: Path) -> bool:
    parts = {p.lower() for p in path.parts}
    if parts & _SKIP_DIR_PARTS:
        return True
    try:
        rel = path.relative_to(root)
    except ValueError:
        rel = path
    # Skip nested package metadata / examples by name
    if any(p in {"examples", "docs", "scripts"} for p in rel.parts):
        return True
    return False


def _is_low_value_for_unit_tests(path: Path, stem: str) -> bool:
    """Skip pure constants/config/schema modules that rarely need dedicated tests."""
    low_stems = {
        "constants",
        "constant",
        "config",
        "configuration",
        "settings",
        "enums",
        "types",
        "typing",
        "version",
        "paths",
    }
    if stem.lower() in low_stems:
        return True
    # dependencies/constants.py style paths
    if path.parent.name.lower() in {"dependencies", "config", "settings"} and stem.lower() in {
        "constants",
        "configuration",
        "settings",
    }:
        return True
    return False


def _has_module_test(source: Path, root: Path, test_files: list[Path]) -> bool:
    stem = source.stem
    candidates = {
        f"test_{stem}.py",
        f"{stem}_test.py",
    }
    for tf in test_files:
        if tf.name in candidates:
            return True
        # tests/path/test_stem.py mirroring package path
        if tf.stem in {f"test_{stem}", f"{stem}_test"}:
            return True
    # Soft match: any test file that imports the module stem heavily
    pattern = re.compile(rf"\b{re.escape(stem)}\b")
    for tf in test_files:
        try:
            text = tf.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if pattern.search(text) and re.search(
            rf"(?:import|from)\s+[\w.]*\b{re.escape(stem)}\b", text
        ):
            return True
    return False


def _public_symbols(path: Path) -> list[tuple[str, str, int]]:
    """Return (kind, name, lineno) for public functions/classes at module level."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8", errors="ignore"))
    except (OSError, SyntaxError):
        return []
    out: list[tuple[str, str, int]] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name.startswith("_"):
                continue
            out.append(("function", node.name, node.lineno))
        elif isinstance(node, ast.ClassDef):
            if node.name.startswith("_"):
                continue
            out.append(("class", node.name, node.lineno))
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if item.name.startswith("_"):
                        continue
                    # skip trivial dunder besides __init__ optional — include public methods
                    if item.name.startswith("__") and item.name.endswith("__"):
                        continue
                    out.append(("method", f"{node.name}.{item.name}", item.lineno))
    return out


def _load_test_corpus(test_files: list[Path]) -> str:
    chunks: list[str] = []
    for tf in test_files:
        try:
            chunks.append(tf.read_text(encoding="utf-8", errors="ignore"))
        except OSError:
            continue
    return "\n".join(chunks)


def _symbol_mentioned(name: str, test_text: str) -> bool:
    if not test_text:
        return False
    simple = name.rsplit(".", 1)[-1]
    # Match test_foo, TestFoo, foo(, .foo, "foo"
    patterns = [
        rf"\btest_{re.escape(simple)}\b",
        rf"\bTest{re.escape(simple)}\b",
        rf"\b{re.escape(simple)}\s*\(",
        rf"\.{re.escape(simple)}\b",
        rf"\b{re.escape(name)}\b",
    ]
    return any(re.search(p, test_text) for p in patterns)


def _uncovered_files(root: Path, project_root: Path) -> list[str]:
    xml_path = root / "coverage.xml"
    if not xml_path.exists():
        return []
    uncovered: list[str] = []
    try:
        tree = ET.parse(xml_path)
    except ET.ParseError:
        return []
    for cls in tree.findall(".//class"):
        filename = cls.attrib.get("filename") or ""
        line_rate = cls.attrib.get("line-rate")
        if not filename or line_rate is None:
            continue
        try:
            rate = float(line_rate)
        except ValueError:
            continue
        if rate > 0:
            continue
        path = Path(filename)
        try:
            if path.is_absolute():
                rel = path.resolve().relative_to(project_root.resolve()).as_posix()
            else:
                rel = path.as_posix()
        except Exception:
            rel = filename
        if rel.endswith(".py"):
            uncovered.append(rel)
    return sorted(set(uncovered))


def _read_coverage(root: Path) -> float | None:
    xml_path = root / "coverage.xml"
    if xml_path.exists():
        try:
            tree = ET.parse(xml_path)
            attr = tree.getroot().attrib
            if "line-rate" in attr:
                return float(attr["line-rate"]) * 100.0
        except ET.ParseError:
            pass
    json_path = root / "coverage.json"
    if json_path.exists():
        try:
            import json

            data = json.loads(json_path.read_text(encoding="utf-8"))
            totals = data.get("totals") or {}
            if "percent_covered" in totals:
                return float(totals["percent_covered"])
        except (OSError, ValueError, KeyError):
            pass
    return None


def _rel(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()
