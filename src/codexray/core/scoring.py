"""Health score computation."""

from __future__ import annotations

import math
from collections import defaultdict

from codexray.core.models import Category, CategoryScore, Finding, Severity

SEVERITY_PENALTY = {
    Severity.CRITICAL: 8.0,
    Severity.HIGH: 4.0,
    Severity.MEDIUM: 1.5,
    Severity.LOW: 0.5,
    Severity.INFO: 0.1,
}

CATEGORY_WEIGHTS: dict[Category, float] = {
    Category.BUG: 1.3,
    Category.SECURITY: 1.4,
    Category.TYPE: 0.7,  # dampened — untyped apps otherwise always score ~0
    Category.QUALITY: 0.8,
    Category.COMPLEXITY: 0.9,
    Category.DEAD_CODE: 0.7,
    Category.ARCHITECTURE: 1.1,
    Category.DEPENDENCY: 1.2,
    Category.PERFORMANCE: 0.8,
    Category.DOCUMENTATION: 0.5,
    Category.TESTING: 1.0,
    Category.MAINTAINABILITY: 0.9,
}

ANALYZER_CATEGORIES: dict[str, set[Category]] = {
    "native-quality": {Category.BUG, Category.SECURITY, Category.MAINTAINABILITY},
    "native-unused": {Category.QUALITY},
    "native-architecture": {Category.ARCHITECTURE, Category.DEAD_CODE},
    "complexity": {Category.COMPLEXITY, Category.MAINTAINABILITY},
    "native-duplicates": {Category.MAINTAINABILITY},
    "native-docs": {Category.DOCUMENTATION},
    "testing": {Category.TESTING},
    "ruff": {Category.QUALITY, Category.BUG, Category.DOCUMENTATION, Category.COMPLEXITY},
    "bandit": {Category.SECURITY},
    "vulture": {Category.DEAD_CODE},
    "pip-audit": {Category.DEPENDENCY},
    "types": {Category.TYPE},
}


def grade_for_score(score: float) -> str:
    if score >= 90:
        return "A"
    if score >= 80:
        return "B"
    if score >= 70:
        return "C"
    if score >= 60:
        return "D"
    return "F"


def covered_categories(analyzer_names: list[str]) -> set[Category]:
    covered: set[Category] = set()
    for name in analyzer_names:
        covered |= ANALYZER_CATEGORIES.get(name, set())
    return covered


def compute_scores(
    findings: list[Finding],
    *,
    loc: int,
    scanned: set[Category] | None = None,
) -> tuple[float, list[CategoryScore]]:
    """Return overall score and per-category scores.

    Type findings use log dampening so floods from untyped code don't zero the repo.
    """
    by_cat: dict[Category, list[Finding]] = defaultdict(list)
    for f in findings:
        by_cat[f.category].append(f)

    loc_factor = max(loc / 1000.0, 1.0)
    category_scores: list[CategoryScore] = []
    weighted_sum = 0.0
    weight_total = 0.0

    for category, weight in CATEGORY_WEIGHTS.items():
        is_scanned = scanned is None or category in scanned
        cat_findings = by_cat.get(category, [])
        if not is_scanned:
            category_scores.append(
                CategoryScore(
                    category=category,
                    score=0.0,
                    finding_count=0,
                    weight=weight,
                    scanned=False,
                )
            )
            continue

        raw_penalty = sum(SEVERITY_PENALTY[f.severity] * f.confidence for f in cat_findings)
        if category == Category.TYPE:
            penalty = math.log1p(raw_penalty) * 12.0
        else:
            penalty = raw_penalty
        normalized = min(100.0, (penalty / loc_factor) * 3.0)
        score = max(0.0, 100.0 - normalized)
        category_scores.append(
            CategoryScore(
                category=category,
                score=round(score, 1),
                finding_count=len(cat_findings),
                weight=weight,
                scanned=True,
            )
        )
        weighted_sum += score * weight
        weight_total += weight

    overall = weighted_sum / weight_total if weight_total else 100.0
    return round(overall, 1), category_scores
