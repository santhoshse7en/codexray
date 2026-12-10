"""pip-audit dependency vulnerability adapter."""

from __future__ import annotations

from pathlib import Path

from codexray.analyzers.base import AnalysisContext
from codexray.analyzers.utils import run_json, which
from codexray.core.models import Category, Finding, Severity


class PipAuditAnalyzer:
    name = "pip-audit"
    profiles = {"standard", "deep"}

    def is_available(self) -> bool:
        return which("pip-audit") is not None

    def analyze(self, ctx: AnalysisContext) -> list[Finding]:
        if not self.is_available():
            return []
        target = _audit_target(ctx.root)
        if target is None:
            return []
        data = run_json(
            [which("pip-audit") or "pip-audit", "-f", "json", "--progress-spinner", "off", *target],
            cwd=ctx.root,
            timeout=240,
        )
        findings: list[Finding] = []
        # pip-audit JSON shapes vary by version
        items = data if isinstance(data, list) else (data or {}).get("dependencies") or []
        if isinstance(data, dict) and "dependencies" not in data and not items:
            # Newer format: list under different key
            items = data.get("vulns") or []

        for dep in items if isinstance(items, list) else []:
            name = dep.get("name") or dep.get("package") or "unknown"
            version = dep.get("version") or ""
            vulns = dep.get("vulns") or dep.get("vulnerabilities") or []
            if not vulns and dep.get("id"):
                vulns = [dep]
            for vuln in vulns:
                vid = vuln.get("id") or vuln.get("advisory") or "CVE"
                desc = vuln.get("description") or vuln.get("aliases") or vid
                if isinstance(desc, list):
                    desc = ", ".join(str(x) for x in desc)
                findings.append(
                    Finding(
                        rule=str(vid),
                        tool=self.name,
                        message=f"Vulnerable dependency {name}=={version}: {desc}"[:300],
                        severity=Severity.CRITICAL,
                        category=Category.DEPENDENCY,
                        confidence=0.95,
                        effort_minutes=30,
                        tags=["cve", "supply-chain"],
                        metadata={"package": name, "version": version},
                    )
                )
        return findings


def _audit_target(root: Path) -> list[str] | None:
    """pip-audit arguments that audit the *project's* dependencies.

    Without a target, pip-audit audits whatever environment it is installed in. Under
    pipx or uvx that is CodexRay's own environment, so it would report CodexRay's
    dependencies as the project's. Returns None when the project declares none.
    """
    requirements = root / "requirements.txt"
    if requirements.is_file():
        return ["-r", str(requirements)]
    if (root / "pyproject.toml").is_file():
        return [str(root)]
    return None
