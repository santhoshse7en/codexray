"""Unified intelligence: dedupe, cluster, prioritize, recommend."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from codexray.core.models import Finding, Severity

_SEVERITY_RANK = {
    Severity.CRITICAL: 0,
    Severity.HIGH: 1,
    Severity.MEDIUM: 2,
    Severity.LOW: 3,
    Severity.INFO: 4,
}

def dedupe_findings(findings: list[Finding]) -> list[Finding]:
    """Merge duplicate/overlapping findings; keep highest confidence."""
    by_key: dict[str, Finding] = {}
    for f in findings:
        key = _dedupe_key(f)
        existing = by_key.get(key)
        if existing is None:
            by_key[key] = f
            continue
        # Prefer higher confidence; merge tools into tags
        if f.confidence > existing.confidence:
            f.tags = sorted(set(f.tags + existing.tags + [f"also:{existing.tool}"]))
            by_key[key] = f
        else:
            existing.tags = sorted(set(existing.tags + f.tags + [f"also:{f.tool}"]))
    return list(by_key.values())


def _dedupe_key(f: Finding) -> str:
    # Location + rule is enough for unused findings across tools
    if f.rule in {"F401", "F841", "ARG001"} and f.path and f.line:
        return f"{f.path}:{f.line}|{f.rule}"
    loc = f"{f.path}:{f.line}"
    msg = (f.message or "")[:60].lower()
    rule_family = f.rule.split("[")[0]
    return f"{loc}|{rule_family}|{msg}"


def cluster_findings(findings: list[Finding]) -> list[dict[str, Any]]:
    """Group findings by (category, path directory) for root-cause style clusters."""
    groups: dict[tuple[str, str], list[Finding]] = defaultdict(list)
    for f in findings:
        directory = "/"
        if f.path:
            parts = f.path.rsplit("/", 1)
            directory = parts[0] if len(parts) > 1 else "."
        groups[(f.category.value, directory)].append(f)

    clusters: list[dict[str, Any]] = []
    for (category, directory), items in sorted(
        groups.items(), key=lambda x: -len(x[1])
    ):
        if len(items) < 2:
            continue
        effort = sum(i.effort_minutes for i in items)
        top = sorted(items, key=lambda x: _SEVERITY_RANK[x.severity])[:5]
        cluster_id = f"{category}:{directory}"
        for item in items:
            item.cluster_id = cluster_id
        clusters.append(
            {
                "id": cluster_id,
                "category": category,
                "directory": directory,
                "count": len(items),
                "effort_minutes": effort,
                "summary": (
                    f"{len(items)} {category} issues under {directory}/ "
                    f"(~{effort} min cleanup)"
                ),
                "top_rules": sorted({i.rule for i in top}),
            }
        )
    return clusters


def prioritize(findings: list[Finding]) -> list[Finding]:
    return sorted(
        findings,
        key=lambda f: (
            _SEVERITY_RANK[f.severity],
            -f.confidence,
            -f.effort_minutes,
            f.path or "",
            f.line or 0,
            f.rule,
        ),
    )


_UNTESTED_MODULE_RULES = {"TEST004", "TEST006"}


def untested_module_hotspots(findings: list[Finding], limit: int = 2) -> list[str]:
    """Directories holding the most untested modules, most first.

    Built from TEST004 (no test module) and TEST006 (zero coverage) findings,
    counting each module once. Files at the project root have no directory to
    point at and are ignored. Returns ``[]`` when nothing can be worked out.
    """
    modules_by_dir: dict[str, set[str]] = defaultdict(set)
    for f in findings:
        if f.rule not in _UNTESTED_MODULE_RULES or not f.path:
            continue
        path = f.path.replace("\\", "/").strip("/")
        if "/" not in path:
            continue
        directory = path.rsplit("/", 1)[0]
        modules_by_dir[directory].add(path)
    ranked = sorted(modules_by_dir.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    return [directory for directory, _ in ranked[:limit]]


def _n(count: int, singular: str, plural: str | None = None) -> str:
    """Format a count with the right noun form: '1 import cycle', '3 import cycles'."""
    word = singular if count == 1 else (plural or singular + "s")
    return f"{count} {word}"


def _top_issue(findings: list[Finding]) -> str:
    """', most often: <message> (<rule>, N×)' for the most common rule, if it repeats."""
    counts: dict[str, int] = defaultdict(int)
    sample: dict[str, str] = {}
    for f in findings:
        counts[f.rule] += 1
        sample.setdefault(f.rule, f.message.split(".")[0].rstrip())
    rule, count = max(counts.items(), key=lambda kv: (kv[1], kv[0]))
    if count < 2:
        return f", starting with {sample[rule]} ({rule})" if len(findings) == 1 else ""
    return f", most often: {sample[rule]} ({rule}, {count}×)"


def _join_names(names: list[str]) -> str:
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def generate_recommendations(
    findings: list[Finding],
    *,
    score: float,
    metrics: dict[str, Any],
    clusters: list[dict[str, Any]],
    missing_analyzers: list[str] | None = None,
    category_scores: list[Any] | None = None,
) -> list[str]:
    recs: list[str] = []
    crit = [f for f in findings if f.severity == Severity.CRITICAL]
    high = [f for f in findings if f.severity == Severity.HIGH]
    sec = [f for f in findings if f.category.value == "security"]
    deps = [f for f in findings if f.category.value == "dependency"]
    tests = [f for f in findings if f.category.value == "testing"]
    cycles = [f for f in findings if f.rule == "ARCH001"]
    missing = missing_analyzers or []

    if crit:
        recs.append(
            f"Address {_n(len(crit), 'critical finding')} first — "
            f"{'it blocks' if len(crit) == 1 else 'they block'} safe releases."
        )
    if deps:
        recs.append(
            f"Upgrade {_n(len(deps), 'vulnerable dependency', 'vulnerable dependencies')} "
            "(pip-audit) before feature work."
        )
    if sec:
        recs.append(f"Review {_n(len(sec), 'security finding')}{_top_issue(sec)}.")
    if tests:
        missing_modules = metrics.get("missing_test_modules") or sum(
            1 for f in tests if f.rule == "TEST004"
        )
        rec = (
            f"Add tests for {_n(missing_modules, 'untested module')} "
            f"({_n(len(tests), 'testing finding')})."
        )
        hotspots = untested_module_hotspots(tests)
        if hotspots:
            rec += " Start with " + _join_names([f"{d}/" for d in hotspots]) + "."
        recs.append(rec)
    if cycles:
        recs.append(
            f"Break {_n(len(cycles), 'import cycle')} to reduce coupling and init-order bugs."
        )
    if clusters:
        top = clusters[0]
        recs.append(
            f"Largest debt cluster: {top['summary']}. Tackle as a single focused PR."
        )
    coverage = metrics.get("line_coverage")
    if isinstance(coverage, (int, float)) and coverage < 70:
        recs.append(
            f"Raise line coverage from {coverage:.1f}% toward 80% on public modules."
        )
    if missing:
        recs.append(
            "Install optional analyzers for a complete scan: "
            "pip install \"py-codexray[full]\" "
            f"(missing: {', '.join(missing)})."
        )
    if score < 70:
        recs.append(
            "Health score is below the default gate (70). Use `codexray fix` for safe autofixes, then re-run."
        )
    elif score >= 90 and not tests and not high:
        recs.append("Excellent health. Keep the gate green with `codexray analyze` in CI.")
    elif score >= 80:
        recs.append("Solid baseline — clear the top debt cluster before treating this as merge-ready.")
    if high and not any("high-severity" in r for r in recs):
        recs.append(f"Prioritize {_n(len(high), 'high-severity issue')} next.")
    if not recs:
        recs.append("No major systemic issues detected. Maintain with periodic `codexray watch`.")
    return recs[:8]
