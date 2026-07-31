"""Main analysis pipeline."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from codexray.analyzers.base import AnalysisContext
from codexray.cache import AnalysisCache
from codexray.config import CodexRayConfig, ProfileName
from codexray.core.discovery import count_lines, discover_python_files
from codexray.core.models import Finding, HealthReport
from codexray.core.scoring import compute_scores, covered_categories, grade_for_score
from codexray.intelligence.engine import (
    cluster_findings,
    dedupe_findings,
    generate_recommendations,
    prioritize,
)
from codexray.plugins import load_analyzers


def run_analysis(
    root: Path,
    *,
    profile: ProfileName | None = None,
    config: CodexRayConfig | None = None,
) -> HealthReport:
    started = time.perf_counter()
    root = root.resolve()
    config = config or CodexRayConfig.load(root)
    profile = profile or config.profile

    files = discover_python_files(root, config)
    loc = count_lines(files)
    cache = AnalysisCache(root, enabled=config.cache)

    ctx = AnalysisContext(
        root=root,
        files=files,
        config=config,
        cache=cache,
        profile=profile,
    )
    python_version = config.resolved_python_version(root)
    ctx.extra["python_version"] = python_version
    ctx.extra["type_checking_mode"] = config.type_checking_mode

    analyzers = load_analyzers()
    selected = []
    missing: list[str] = []
    for a in analyzers:
        enabled = config.analyzers.get(a.name, True)
        if not enabled:
            continue
        if profile not in a.profiles:
            continue
        if not a.is_available():
            missing.append(a.name)
            continue
        selected.append(a)

    findings: list[Finding] = []

    def _run(analyzer):  # type: ignore[no-untyped-def]
        try:
            return analyzer.name, analyzer.analyze(ctx), None
        except Exception as exc:  # noqa: BLE001 — isolate plugin failures
            return analyzer.name, [], str(exc)

    with ThreadPoolExecutor(max_workers=max(1, config.max_workers)) as pool:
        futures = [pool.submit(_run, a) for a in selected]
        for fut in as_completed(futures):
            name, result, err = fut.result()
            findings.extend(result)
            if err:
                missing.append(f"{name} (error: {err})")

    # Filter ignored rules
    if config.ignore_rules:
        ignore = set(config.ignore_rules)
        findings = [f for f in findings if f.rule not in ignore]

    findings = dedupe_findings(findings)
    findings = prioritize(findings)
    clusters = cluster_findings(findings)
    ran = [a.name for a in selected]
    scanned = covered_categories(ran)
    score, category_scores = compute_scores(findings, loc=loc, scanned=scanned)
    metrics = {
        "python_version": python_version,
        "type_checking_mode": ctx.extra.get("type_checking_mode", config.type_checking_mode),
        "doc_coverage": ctx.extra.get("doc_coverage"),
        "line_coverage": ctx.extra.get("line_coverage"),
        "test_file_ratio": ctx.extra.get("test_file_ratio"),
        "missing_test_modules": ctx.extra.get("missing_test_modules"),
        "complexity_hotspots": ctx.extra.get("complexity_hotspots"),
        "modules": len((ctx.extra.get("import_graph") or {}).get("modules") or []),
        "analyzers_run": ran,
    }
    recommendations = generate_recommendations(
        findings,
        score=score,
        metrics=metrics,
        clusters=clusters,
        missing_analyzers=sorted(set(missing)),
        category_scores=category_scores,
    )
    cache.save()
    duration_ms = int((time.perf_counter() - started) * 1000)

    return HealthReport(
        root=str(root),
        score=score,
        grade=grade_for_score(score),
        profile=profile,
        files_analyzed=len(files),
        lines_of_code=loc,
        findings=findings,
        category_scores=category_scores,
        clusters=clusters,
        recommendations=recommendations,
        metrics=metrics,
        missing_analyzers=sorted(set(missing)),
        duration_ms=duration_ms,
    )
