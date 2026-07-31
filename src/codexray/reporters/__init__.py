"""Report renderers."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from codexray.core.models import HealthReport, Severity

_SEV_COLOR = {
    Severity.CRITICAL: "bold red",
    Severity.HIGH: "red",
    Severity.MEDIUM: "yellow",
    Severity.LOW: "cyan",
    Severity.INFO: "dim",
}


def render_terminal(report: HealthReport, *, console: Console | None = None, limit: int = 30) -> None:
    console = console or Console()
    grade_style = "green" if report.score >= 80 else "yellow" if report.score >= 70 else "red"
    header = Text.assemble(
        ("CodexRay ", "bold"),
        (f"{report.score}", grade_style),
        (f"/100  grade {report.grade}", grade_style),
        (
            f"  ·  py{report.metrics.get('python_version', '?')}"
            f"  ·  types={report.metrics.get('type_checking_mode', 'n/a')}"
            f"  ·  {report.files_analyzed} files  ·  {report.lines_of_code} LOC"
            f"  ·  {report.duration_ms}ms",
            "dim",
        ),
    )
    console.print(Panel(header, title="Repository Health", border_style=grade_style))

    cat = Table(title="Category Scores", show_header=True, header_style="bold")
    cat.add_column("Category")
    cat.add_column("Score", justify="right")
    cat.add_column("Findings", justify="right")
    for cs in sorted(
        report.category_scores,
        key=lambda c: (not c.scanned, c.score if c.scanned else 999),
    ):
        if not cs.scanned:
            cat.add_row(cs.category.value, "[dim]n/a[/dim]", "—")
            continue
        style = "green" if cs.score >= 80 else "yellow" if cs.score >= 60 else "red"
        cat.add_row(cs.category.value, f"[{style}]{cs.score}[/{style}]", str(cs.finding_count))
    console.print(cat)

    if report.recommendations:
        console.print("\n[bold]Recommendations[/bold]")
        for i, rec in enumerate(report.recommendations, 1):
            console.print(f"  {i}. {rec}", markup=False)

    if report.clusters:
        console.print("\n[bold]Top Debt Clusters[/bold]")
        for c in report.clusters[:5]:
            console.print(f"  • {c['summary']}", markup=False)

    findings = report.findings[:limit]
    if findings:
        ft = Table(title=f"Findings (showing {len(findings)}/{len(report.findings)})", show_lines=False)
        ft.add_column("Sev", width=8)
        ft.add_column("Rule", width=12)
        ft.add_column("Location", overflow="fold")
        ft.add_column("Message", overflow="fold")
        for f in findings:
            loc = f"{f.path or '-'}:{f.line or '-'}"
            ft.add_row(
                Text(f.severity.value, style=_SEV_COLOR[f.severity]),
                f.rule,
                loc,
                f.message,
            )
        console.print(ft)

    if report.missing_analyzers:
        console.print(
            f"\n[dim]Optional analyzers unavailable: {', '.join(report.missing_analyzers)}[/dim]"
        )
        console.print("Install with: pip install \"py-codexray[full]\"", markup=False)


def to_json(report: HealthReport) -> str:
    return report.model_dump_json(indent=2)


def to_markdown(report: HealthReport) -> str:
    lines = [
        f"# CodexRay Report",
        "",
        f"**Root:** `{report.root}`  ",
        f"**Score:** {report.score}/100 (grade {report.grade})  ",
        f"**Profile:** {report.profile}  ",
        f"**Files:** {report.files_analyzed}  ·  **LOC:** {report.lines_of_code}  ·  **Duration:** {report.duration_ms}ms",
        "",
        "## Recommendations",
        "",
    ]
    for rec in report.recommendations:
        lines.append(f"- {rec}")
    lines += ["", "## Category Scores", "", "| Category | Score | Findings |", "|---|---:|---:|"]
    for cs in report.category_scores:
        if not cs.scanned:
            lines.append(f"| {cs.category.value} | n/a | — |")
        else:
            lines.append(f"| {cs.category.value} | {cs.score} | {cs.finding_count} |")
    if report.clusters:
        lines += ["", "## Debt Clusters", ""]
        for c in report.clusters[:10]:
            lines.append(f"- {c['summary']}")
    lines += ["", "## Findings", ""]
    for f in report.findings[:200]:
        loc = f"{f.path}:{f.line}" if f.path else "-"
        lines.append(f"- **[{f.severity.value}]** `{f.rule}` ({f.tool}) {loc} — {f.message}")
    lines.append("")
    return "\n".join(lines)


def to_html(report: HealthReport) -> str:
    rows = "".join(
        f"<tr><td>{f.severity.value}</td><td>{f.rule}</td><td>{f.path}:{f.line}</td>"
        f"<td>{_esc(f.message)}</td></tr>"
        for f in report.findings[:500]
    )
    cats = "".join(
        (
            f"<li>{cs.category.value}: <strong>n/a</strong> (analyzer not run)</li>"
            if not cs.scanned
            else f"<li>{cs.category.value}: <strong>{cs.score}</strong> ({cs.finding_count})</li>"
        )
        for cs in report.category_scores
    )
    recs = "".join(f"<li>{_esc(r)}</li>" for r in report.recommendations)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>CodexRay — {report.score}/100</title>
<style>
  :root {{ --bg:#0f1419; --fg:#e7ecf1; --muted:#8b9aab; --accent:#3dd6c6; --bad:#ff6b6b; --ok:#7bd88f; }}
  body {{ font-family: "IBM Plex Sans", "Segoe UI", sans-serif; background:
    radial-gradient(1200px 600px at 10% -10%, #1b3a4b 0%, transparent 50%),
    radial-gradient(900px 500px at 100% 0%, #243b2f 0%, transparent 45%),
    var(--bg); color: var(--fg); margin:0; padding:2rem; }}
  h1 {{ font-size: 2.4rem; letter-spacing: -0.03em; margin:0 0 .25rem; }}
  .score {{ font-size: 3rem; color: {"var(--ok)" if report.score>=80 else "var(--bad)" if report.score<70 else "#f0c674"}; }}
  .meta {{ color: var(--muted); margin-bottom: 1.5rem; }}
  section {{ margin: 1.5rem 0; }}
  table {{ width:100%; border-collapse: collapse; }}
  th, td {{ text-align:left; padding:.5rem .6rem; border-bottom:1px solid #243041; font-size:.92rem; }}
  th {{ color: var(--accent); }}
</style>
</head>
<body>
  <h1>CodexRay</h1>
  <div class="score">{report.score}<span style="font-size:1.2rem">/100 · {report.grade}</span></div>
  <div class="meta">{_esc(report.root)} · {report.files_analyzed} files · {report.lines_of_code} LOC · {report.duration_ms}ms</div>
  <section><h2>Recommendations</h2><ul>{recs}</ul></section>
  <section><h2>Categories</h2><ul>{cats}</ul></section>
  <section><h2>Findings</h2><table><thead><tr><th>Sev</th><th>Rule</th><th>Location</th><th>Message</th></tr></thead><tbody>{rows}</tbody></table></section>
</body>
</html>
"""


def to_sarif(report: HealthReport) -> str:
    rules = {}
    results = []
    for f in report.findings:
        rules[f.rule] = {
            "id": f.rule,
            "name": f.rule,
            "shortDescription": {"text": f.message[:120]},
            "properties": {"category": f.category.value, "tags": f.tags},
        }
        level = {
            Severity.CRITICAL: "error",
            Severity.HIGH: "error",
            Severity.MEDIUM: "warning",
            Severity.LOW: "note",
            Severity.INFO: "note",
        }[f.severity]
        loc = {
            "physicalLocation": {
                "artifactLocation": {"uri": f.path or report.root},
                "region": {"startLine": f.line or 1, "startColumn": f.col or 1},
            }
        }
        results.append(
            {
                "ruleId": f.rule,
                "level": level,
                "message": {"text": f.message},
                "locations": [loc],
                "properties": {
                    "tool": f.tool,
                    "confidence": f.confidence,
                    "effort_minutes": f.effort_minutes,
                },
            }
        )
    sarif = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "CodexRay",
                        "version": "0.1.0",
                        "informationUri": "https://github.com/santhoshse7en/codexray",
                        "rules": list(rules.values()),
                    }
                },
                "results": results,
                "properties": {
                    "score": report.score,
                    "grade": report.grade,
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                },
            }
        ],
    }
    return json.dumps(sarif, indent=2)


def write_report(report: HealthReport, path: Path, fmt: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "json":
        path.write_text(to_json(report), encoding="utf-8")
    elif fmt == "markdown" or fmt == "md":
        path.write_text(to_markdown(report), encoding="utf-8")
    elif fmt == "html":
        path.write_text(to_html(report), encoding="utf-8")
    elif fmt == "sarif":
        path.write_text(to_sarif(report), encoding="utf-8")
    else:
        raise ValueError(f"Unknown format: {fmt}")


def _esc(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )
