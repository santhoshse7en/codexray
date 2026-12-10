"""CLI smoke tests."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from codexray.cli.app import app

runner = CliRunner()


def test_version() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert "codexray" in result.stdout


def test_doctor(tmp_path: Path) -> None:
    result = runner.invoke(app, ["doctor", str(tmp_path)])
    assert result.exit_code == 0
    assert "CodexRay Doctor" in result.stdout


def test_analyze_fast(tmp_path: Path) -> None:
    (tmp_path / "hello.py").write_text("def hi():\n    return 1\n", encoding="utf-8")
    result = runner.invoke(
        app,
        ["analyze", str(tmp_path), "--profile", "fast", "--fail-under", "0", "-q"],
    )
    assert result.exit_code == 0


def test_version_matches_package_metadata() -> None:
    from importlib.metadata import version

    import codexray

    assert codexray.__version__ == version("py-codexray")
