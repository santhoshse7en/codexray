"""Type checker adapters (basedpyright / pyright / mypy)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from codexray.analyzers.base import AnalysisContext
from codexray.analyzers.utils import run_json, run_text, which
from codexray.core.models import Category, Finding, Severity
from codexray.core.python_version import pyright_python_version

# Practical defaults for largely-untyped business apps (avoids 1000+ noise).
_BASIC_DIAGNOSTICS = {
    "reportMissingImports": "error",
    "reportUndefinedVariable": "error",
    "reportAssertAlwaysTrue": "warning",
    "reportInvalidStringEscapeSequence": "warning",
    "reportMissingTypeStubs": "none",
    "reportUnknownParameterType": "none",
    "reportUnknownArgumentType": "none",
    "reportUnknownMemberType": "none",
    "reportUnknownVariableType": "none",
    "reportAny": "none",
    "reportUnusedImport": "none",  # ruff/native-unused covers this
    "reportUnusedVariable": "none",
}


def _cmd_for(tool: str) -> list[str] | None:
    path = which(tool)
    if path:
        return [path]
    try:
        if tool == "basedpyright":
            import basedpyright  # noqa: F401
        elif tool == "pyright":
            import pyright  # noqa: F401
        elif tool == "mypy":
            import mypy  # noqa: F401
        else:
            return None
    except ImportError:
        return None
    return [sys.executable, "-m", tool]


class TypeAnalyzer:
    """Surface Pyright/BasedPyright/MyPy issues without flooding untyped repos."""

    name = "types"
    profiles = {"standard", "deep"}

    def is_available(self) -> bool:
        return any(_cmd_for(c) for c in ("basedpyright", "pyright", "mypy"))

    def analyze(self, ctx: AnalysisContext) -> list[Finding]:
        mode = getattr(ctx.config, "type_checking_mode", "basic") or "basic"
        if mode == "off":
            return []
        for tool in ("basedpyright", "pyright"):
            cmd = _cmd_for(tool)
            if cmd:
                return self._pyright_family(ctx, cmd, tool, mode)
        cmd = _cmd_for("mypy")
        if cmd:
            return self._mypy(ctx, cmd)
        return []

    def _write_config(self, ctx: AnalysisContext, mode: str) -> Path:
        pyver = pyright_python_version(ctx.config.resolved_python_version(ctx.root))
        cfg_dir = ctx.root / ".codexray"
        cfg_dir.mkdir(parents=True, exist_ok=True)
        # basedpyright/pyright require the standard filename when using --project DIR
        path = cfg_dir / "pyrightconfig.json"
        # Analyze the real project root, not .codexray itself
        payload: dict = {
            "executionEnvironments": [{"root": str(ctx.root.resolve())}],
            "include": [str(ctx.root.resolve())],
            "exclude": [
                str((ctx.root / part).resolve())
                for part in ctx.config.exclude
                if not part.startswith("*")
            ]
            + [
                "**/__pycache__",
                "**/node_modules",
                "**/.venv",
                "**/venv",
                "**/.codexray",
            ],
            "pythonVersion": pyver,
            "typeCheckingMode": mode,
        }
        if mode == "basic":
            payload.update(_BASIC_DIAGNOSTICS)
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return cfg_dir

    def _pyright_family(
        self, ctx: AnalysisContext, cmd: list[str], tool: str, mode: str
    ) -> list[Finding]:
        project_dir = self._write_config(ctx, mode)
        ctx.extra["type_checking_mode"] = mode
        data = run_json(
            [*cmd, "--outputjson", "--project", str(project_dir)],
            cwd=ctx.root,
            timeout=300,
        )
        if not isinstance(data, dict):
            # Fallback without project file
            pyver = pyright_python_version(ctx.config.resolved_python_version(ctx.root))
            data = run_json(
                [*cmd, "--outputjson", f"--pythonversion={pyver}", str(ctx.root)],
                cwd=ctx.root,
                timeout=300,
            )
        if not isinstance(data, dict):
            return []

        findings: list[Finding] = []
        for diag in data.get("generalDiagnostics") or []:
            rng = diag.get("range") or {}
            start = rng.get("start") or {}
            file = diag.get("file") or ""
            try:
                rel = Path(file).resolve().relative_to(ctx.root.resolve()).as_posix()
            except Exception:
                rel = file
            if any(part in rel for part in (".venv/", "venv/", "site-packages/")):
                continue
            severity_num = diag.get("severity", 2)
            sev = {
                0: Severity.CRITICAL,
                1: Severity.HIGH,
                2: Severity.MEDIUM,
                3: Severity.LOW,
                4: Severity.INFO,
            }.get(severity_num, Severity.MEDIUM)
            # In basic mode, demote informational noise
            if mode == "basic" and sev in {Severity.LOW, Severity.INFO}:
                continue
            msg = diag.get("message") or "Type error"
            rule = str(diag.get("rule") or "reportGeneralTypeIssues")
            findings.append(
                Finding(
                    rule=rule,
                    tool=tool,
                    message=msg,
                    severity=sev,
                    category=Category.TYPE,
                    path=rel,
                    line=(start.get("line") or 0) + 1,
                    col=(start.get("character") or 0) + 1,
                    confidence=0.85 if mode == "basic" else 0.9,
                    effort_minutes=15,
                    tags=["types"],
                )
            )

        return _cap_type_findings(findings, limit=ctx.config.type_finding_limit)

    def _mypy(self, ctx: AnalysisContext, cmd: list[str]) -> list[Finding]:
        pyver = ctx.config.resolved_python_version(ctx.root)
        _code, out, _ = run_text(
            [
                *cmd,
                str(ctx.root),
                "--no-error-summary",
                "--show-column-numbers",
                f"--python-version={pyver}",
                "--ignore-missing-imports",
            ],
            cwd=ctx.root,
            timeout=300,
        )
        findings: list[Finding] = []
        for line in out.splitlines():
            parts = line.split(":", 4)
            if len(parts) < 5:
                continue
            path, lineno, col, level, msg = (
                parts[0],
                parts[1],
                parts[2],
                parts[3].strip(),
                parts[4].strip(),
            )
            try:
                rel = Path(path).resolve().relative_to(ctx.root.resolve()).as_posix()
            except Exception:
                rel = path
            sev = Severity.HIGH if "error" in level else Severity.MEDIUM
            findings.append(
                Finding(
                    rule="mypy",
                    tool="mypy",
                    message=msg,
                    severity=sev,
                    category=Category.TYPE,
                    path=rel,
                    line=int(lineno) if lineno.isdigit() else None,
                    col=int(col) if col.isdigit() else None,
                    confidence=0.85,
                    effort_minutes=15,
                    tags=["types"],
                )
            )
        return _cap_type_findings(findings, limit=ctx.config.type_finding_limit)


def _cap_type_findings(findings: list[Finding], *, limit: int) -> list[Finding]:
    if len(findings) <= limit:
        return findings
    rank = {
        Severity.CRITICAL: 0,
        Severity.HIGH: 1,
        Severity.MEDIUM: 2,
        Severity.LOW: 3,
        Severity.INFO: 4,
    }
    ordered = sorted(findings, key=lambda f: (rank[f.severity], f.path or "", f.line or 0))
    kept = ordered[:limit]
    omitted = len(findings) - limit
    kept.append(
        Finding(
            rule="TYPE_FLOOD",
            tool="types",
            message=(
                f"{omitted} additional type findings omitted "
                f"(total {len(findings)}; mode is tuned for untyped codebases). "
                f"Raise type_checking_mode to 'standard'/'strict' or type_finding_limit for more."
            ),
            severity=Severity.MEDIUM,
            category=Category.TYPE,
            confidence=1.0,
            effort_minutes=60,
            tags=["types", "summary"],
        )
    )
    return kept
