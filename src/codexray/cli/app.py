"""CodexRay CLI."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from codexray import __version__
from codexray.analyzers.utils import which
from codexray.config import CodexRayConfig, ProfileName
from codexray.core.pipeline import run_analysis
from codexray.native.architecture import build_import_graph
from codexray.core.discovery import discover_python_files
from codexray.reporters import render_terminal, write_report

app = typer.Typer(
    name="codexray",
    help="CodexRay — the ultimate Python code health analyzer.",
    no_args_is_help=True,
    add_completion=False,
)
console = Console()


def _root(path: Path) -> Path:
    return path.expanduser().resolve()


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"codexray {__version__}")
        raise typer.Exit()


@app.callback()
def main_callback(
    version: bool = typer.Option(
        False,
        "--version",
        "-V",
        help="Show version and exit.",
        callback=_version_callback,
        is_eager=True,
    ),
) -> None:
    return


@app.command()
def analyze(
    path: Path = typer.Argument(Path("."), help="Project root to analyze."),
    profile: Optional[str] = typer.Option(None, "--profile", "-p", help="fast|standard|deep"),
    python_version: Optional[str] = typer.Option(
        None,
        "--python-version",
        help="Target Python of the project under analysis (e.g. 3.6). CodexRay runs on 3.10+.",
    ),
    type_mode: Optional[str] = typer.Option(
        None,
        "--type-mode",
        "-t",
        help="Type checking mode: off|basic|standard|strict (default: basic).",
    ),
    format: str = typer.Option("terminal", "--format", "-f", help="terminal|json|md|html|sarif"),
    output: Optional[Path] = typer.Option(None, "--output", "-o", help="Write report to file."),
    fail_under: Optional[float] = typer.Option(None, "--fail-under", help="Exit 1 if score below."),
    quiet: bool = typer.Option(False, "--quiet", "-q"),
) -> None:
    """Run a full repository health analysis."""
    root = _root(path)
    config = CodexRayConfig.load(root)
    if python_version:
        config.python_version = python_version
    if type_mode:
        if type_mode not in {"off", "basic", "standard", "strict"}:
            console.print(f"[red]Unknown type mode: {type_mode}[/red]")
            raise typer.Exit(2)
        config.type_checking_mode = type_mode  # type: ignore[assignment]
    prof: ProfileName = profile or config.profile  # type: ignore[assignment]
    if prof not in {"fast", "standard", "deep"}:
        console.print(f"[red]Unknown profile: {prof}[/red]")
        raise typer.Exit(2)

    report = run_analysis(root, profile=prof, config=config)

    if output:
        fmt = format if format != "terminal" else "json"
        write_report(report, output, "markdown" if fmt == "md" else fmt)
        if not quiet:
            console.print(f"[green]Wrote {fmt} report to {output}[/green]")
    elif format == "terminal":
        if not quiet:
            render_terminal(report, console=console)
    elif format == "json":
        console.print_json(report.model_dump_json())
    elif format in {"md", "markdown"}:
        from codexray.reporters import to_markdown

        console.print(to_markdown(report))
    elif format == "html":
        from codexray.reporters import to_html

        console.print(to_html(report))
    elif format == "sarif":
        from codexray.reporters import to_sarif

        console.print(to_sarif(report))
    else:
        console.print(f"[red]Unknown format: {format}[/red]")
        raise typer.Exit(2)

    threshold = fail_under if fail_under is not None else config.fail_under
    if report.score < threshold:
        if not quiet:
            console.print(f"[red]Score {report.score} is below fail-under={threshold}[/red]")
        raise typer.Exit(1)


@app.command()
def report(
    path: Path = typer.Argument(Path("."), help="Project root."),
    format: str = typer.Option("html", "--format", "-f"),
    output: Path = typer.Option(Path("codexray-report.html"), "--output", "-o"),
    profile: Optional[str] = typer.Option(None, "--profile", "-p"),
) -> None:
    """Generate a standalone engineering report."""
    root = _root(path)
    config = CodexRayConfig.load(root)
    prof: ProfileName = profile or config.profile  # type: ignore[assignment]
    result = run_analysis(root, profile=prof, config=config)
    fmt = "markdown" if format == "md" else format
    write_report(result, output, fmt)
    console.print(f"[green]Report written to {output}[/green] (score {result.score})")


@app.command()
def fix(
    path: Path = typer.Argument(Path("."), help="Project root."),
    unsafe: bool = typer.Option(False, "--unsafe", help="Allow unsafe ruff fixes."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Show what would be fixed."),
) -> None:
    """Apply safe automatic fixes (delegates to Ruff when available)."""
    root = _root(path)
    ruff = which("ruff")
    if not ruff:
        console.print("[yellow]ruff not installed. pip install ruff[/yellow]")
        raise typer.Exit(1)
    args = [ruff, "check", str(root)]
    if dry_run:
        args += ["--diff"]
    else:
        args += ["--fix"]
        if unsafe:
            args += ["--unsafe-fixes"]
    proc = subprocess.run(args, cwd=str(root))
    # Also format if ruff format available
    if not dry_run:
        subprocess.run([ruff, "format", str(root)], cwd=str(root))
    raise typer.Exit(proc.returncode)


@app.command()
def doctor(
    path: Path = typer.Argument(Path("."), help="Project root."),
) -> None:
    """Diagnose environment, analyzers, and project configuration."""
    root = _root(path)
    config = CodexRayConfig.load(root)
    table = Table(title="CodexRay Doctor")
    table.add_column("Check")
    table.add_column("Status")
    table.add_column("Detail")

    table.add_row("Python (CodexRay host)", "ok", sys.version.split()[0])
    table.add_row("CodexRay", "ok", __version__)
    table.add_row("Profile", "ok", config.profile)
    table.add_row(
        "Target Python (project)",
        "ok",
        config.resolved_python_version(root),
    )
    table.add_row("Root", "ok", str(root))

    core_tools = {
        "ruff": "lint/format",
        "bandit": "security",
        "vulture": "dead code",
        "pip-audit": "dependency CVEs",
    }
    missing_core: list[str] = []
    for tool, desc in core_tools.items():
        ok = which(tool) is not None
        if not ok:
            missing_core.append(tool)
        table.add_row(tool, "ok" if ok else "missing", desc)

    present_types = [name for name in ("basedpyright", "pyright", "mypy") if which(name)]
    if present_types:
        table.add_row("types", "ok", f"via {', '.join(present_types)}")
    else:
        table.add_row("types", "missing", "install basedpyright (recommended)")
        missing_core.append("basedpyright")

    try:
        import radon  # noqa: F401

        table.add_row("radon", "ok", "complexity (library)")
    except ImportError:
        table.add_row("radon", "missing", "complexity (library)")
        missing_core.append("radon")

    pyproject = root / "pyproject.toml"
    table.add_row(
        "pyproject.toml",
        "ok" if pyproject.exists() else "missing",
        str(pyproject) if pyproject.exists() else "optional — add for project metadata/config",
    )
    tests = any((root / d).exists() for d in ("tests", "test"))
    table.add_row(
        "tests/",
        "ok" if tests else "missing",
        "test suite layout" if tests else "no tests/ or test/ directory found",
    )

    console.print(table)

    if missing_core:
        console.print("\n[yellow]Missing analyzers[/yellow] — install:")
        console.print('  pip install "py-codexray[full]"', markup=False)
    else:
        console.print("\n[green]Analyzer toolchain looks complete.[/green]")

    if not tests:
        console.print(
            "[yellow]Tip:[/yellow] add a tests/ package — "
            "analyze will keep flagging TEST004/TEST005 until coverage improves."
        )
    if config.resolved_python_version(root) == "3.10" and not (
        (root / ".python-version").exists() or pyproject.exists()
    ):
        console.print(
            'Tip: for legacy 3.6 apps use: codexray analyze . --python-version 3.6',
            markup=False,
        )


@app.command()
def graph(
    path: Path = typer.Argument(Path("."), help="Project root."),
    output: Optional[Path] = typer.Option(None, "--output", "-o", help="Write JSON/DOT."),
    format: str = typer.Option("terminal", "--format", "-f", help="terminal|json|dot"),
) -> None:
    """Visualize the module import graph and highlight cycles."""
    root = _root(path)
    config = CodexRayConfig.load(root)
    files = discover_python_files(root, config)
    g = build_import_graph(files, root)
    from codexray.native.architecture import find_cycles

    cycles = find_cycles(g["module_edges"])

    if format == "json" or (output and output.suffix == ".json"):
        payload = {**g, "cycles": cycles}
        text = json.dumps(payload, indent=2)
        if output:
            output.write_text(text, encoding="utf-8")
            console.print(f"[green]Wrote {output}[/green]")
        else:
            console.print_json(text)
        return

    if format == "dot" or (output and output.suffix == ".dot"):
        lines = ["digraph imports {", '  rankdir=LR;']
        for src, deps in g["module_edges"].items():
            for dst in deps:
                lines.append(f'  "{src}" -> "{dst}";')
        lines.append("}")
        text = "\n".join(lines)
        if output:
            output.write_text(text, encoding="utf-8")
            console.print(f"[green]Wrote {output}[/green]")
        else:
            console.print(text)
        return

    console.print(f"[bold]Modules:[/bold] {len(g['modules'])}")
    console.print(f"[bold]Edges:[/bold] {sum(len(v) for v in g['module_edges'].values())}")
    console.print(f"[bold]Cycles:[/bold] {len(cycles)}")
    for c in cycles[:20]:
        console.print("  → " + " → ".join(c + [c[0]]))


@app.command()
def diff(
    path: Path = typer.Argument(Path("."), help="Project root."),
    baseline: Path = typer.Option(
        Path(".codexray/baseline.json"), "--baseline", "-b", help="Baseline report JSON."
    ),
    save: bool = typer.Option(False, "--save", help="Save current report as baseline."),
    profile: Optional[str] = typer.Option(None, "--profile", "-p"),
) -> None:
    """Compare current health against a saved baseline."""
    root = _root(path)
    config = CodexRayConfig.load(root)
    prof: ProfileName = profile or config.profile  # type: ignore[assignment]
    report = run_analysis(root, profile=prof, config=config)

    baseline_path = baseline if baseline.is_absolute() else root / baseline
    if save or not baseline_path.exists():
        baseline_path.parent.mkdir(parents=True, exist_ok=True)
        baseline_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
        console.print(f"[green]Baseline saved to {baseline_path}[/green] (score {report.score})")
        if save:
            return

    prev = json.loads(baseline_path.read_text(encoding="utf-8"))
    prev_score = float(prev.get("score", 0))
    prev_fps = {f.get("fingerprint") for f in prev.get("findings", [])}
    curr_fps = {f.fingerprint for f in report.findings}
    introduced = curr_fps - prev_fps
    resolved = prev_fps - curr_fps
    delta = report.score - prev_score

    style = "green" if delta >= 0 else "red"
    console.print(f"Score: {prev_score} → {report.score} ([{style}]{delta:+.1f}[/{style}])")
    console.print(f"Resolved findings: {len(resolved)}")
    console.print(f"New findings: {len(introduced)}")
    if introduced:
        console.print("[bold]New issues:[/bold]")
        for f in report.findings:
            if f.fingerprint in introduced:
                console.print(f"  + [{f.severity.value}] {f.rule} {f.path}:{f.line} — {f.message}")


@app.command()
def watch(
    path: Path = typer.Argument(Path("."), help="Project root."),
    interval: float = typer.Option(2.0, "--interval", "-i", help="Poll interval seconds."),
    profile: str = typer.Option("fast", "--profile", "-p"),
) -> None:
    """Re-analyze on file changes (polling watcher)."""
    root = _root(path)
    config = CodexRayConfig.load(root)
    console.print(f"[dim]Watching {root} every {interval}s (Ctrl+C to stop)[/dim]")
    last_stamp: dict[str, float] = {}

    def snapshot() -> dict[str, float]:
        files = discover_python_files(root, config)
        stamps: dict[str, float] = {}
        for f in files:
            try:
                stamps[str(f)] = f.stat().st_mtime
            except OSError:
                continue
        return stamps

    last_stamp = snapshot()
    try:
        while True:
            time.sleep(interval)
            current = snapshot()
            if current != last_stamp:
                last_stamp = current
                console.clear()
                console.print(f"[cyan]Change detected — analyzing ({profile})…[/cyan]")
                report = run_analysis(root, profile=profile, config=config)  # type: ignore[arg-type]
                render_terminal(report, console=console, limit=15)
    except KeyboardInterrupt:
        console.print("\n[dim]Stopped.[/dim]")


if __name__ == "__main__":
    app()
