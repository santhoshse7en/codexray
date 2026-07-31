"""Core domain models for CodexRay findings and reports."""

from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class Severity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class Category(str, Enum):
    QUALITY = "quality"
    BUG = "bug"
    SECURITY = "security"
    TYPE = "type"
    COMPLEXITY = "complexity"
    DEAD_CODE = "dead_code"
    ARCHITECTURE = "architecture"
    DEPENDENCY = "dependency"
    PERFORMANCE = "performance"
    DOCUMENTATION = "documentation"
    TESTING = "testing"
    MAINTAINABILITY = "maintainability"


class Fix(BaseModel):
    description: str
    old_text: str | None = None
    new_text: str | None = None
    safe: bool = True
    command: str | None = None


class Finding(BaseModel):
    rule: str
    tool: str
    message: str
    severity: Severity = Severity.MEDIUM
    category: Category = Category.QUALITY
    path: str | None = None
    line: int | None = None
    col: int | None = None
    end_line: int | None = None
    end_col: int | None = None
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)
    effort_minutes: int = 5
    rationale: str | None = None
    fix: Fix | None = None
    tags: list[str] = Field(default_factory=list)
    fingerprint: str = ""
    cluster_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    def model_post_init(self, __context: Any) -> None:
        if not self.fingerprint:
            loc = f"{self.path}:{self.line}:{self.col}"
            self.fingerprint = f"{self.tool}|{self.rule}|{loc}|{self.message[:80]}"


class CategoryScore(BaseModel):
    category: Category
    score: float
    finding_count: int
    weight: float
    scanned: bool = True


class HealthReport(BaseModel):
    root: str
    score: float
    grade: str
    profile: str
    files_analyzed: int
    lines_of_code: int
    findings: list[Finding]
    category_scores: list[CategoryScore]
    clusters: list[dict[str, Any]] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)
    missing_analyzers: list[str] = Field(default_factory=list)
    duration_ms: int = 0

    @property
    def path(self) -> Path:
        return Path(self.root)
