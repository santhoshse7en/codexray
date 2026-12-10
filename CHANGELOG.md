# Changelog

## Unreleased

### Fixed
- Bandit `B101` (use of `assert`) is no longer reported in test code (`tests/`, `test/`, `test_*.py`,
  `*_test.py`, `conftest.py`). pytest relies on plain asserts, so these findings were noise and could
  dominate the security score (e.g. 172 of 173 security findings on a typical project).
- The "Add tests for N untested modules" recommendation no longer always says "Start with routes/ and
  handler/". It now names the directories with the most untested modules, or leaves the hint out when
  they're all at the top level.
- `conftest.py` is treated as test code by the testing analyzer.

## 0.1.7 — 2026-07-31

### Fixed
- `--type-mode` now applies via `.codexray/pyrightconfig.json` (basedpyright-compatible)
- Report header shows active `types=basic|standard|strict`
- Short flag `-t` for type mode

## 0.1.6 — 2026-07-31

### Fixed
- BasedPyright flood on untyped apps: default `type_checking_mode=basic`, cap findings, log-dampen type score
- CLI `--type-mode off|basic|standard|strict`

## 0.1.5 — 2026-07-31

### Fixed
- Rich was swallowing `[full]` in install hints (showed `pip install 'py-codexray'` incorrectly)
- Promote `ruff` to a core dependency so lint/unused-var analysis works without extras

## 0.1.4 — 2026-07-31

### Added
- Analyze legacy Python **3.6+** projects via `--python-version 3.6` / `[tool.codexray] python_version`
- Auto-detect target version from `.python-version`, `runtime.txt`, `requires-python`, Ruff config
- Pass target version through to Ruff / BasedPyright / MyPy

## 0.1.3 — 2026-07-31

### Fixed
- Unscanned categories (e.g. types when BasedPyright missing) show as `n/a`, not fake 100
- Recommendations no longer say "Excellent health" when testing debt is large
- Prompt `pip install 'py-codexray[full]'` when optional analyzers are missing
- Skip low-value TEST004 noise for constants/config modules

## 0.1.2 — 2026-07-31

### Added
- Missing test detection: `TEST004` (module), `TEST005` (public symbol), `TEST006` (0% coverage file)

## 0.1.1 — 2026-07-31

### Fixed
- Detect unused locals/args with PyCharm-style messages (`F841` / `ARG001`)
- Run type checking on `standard` profile when BasedPyright/Pyright/MyPy is installed
- Surface union/optional attribute errors (`does not have attribute ...`)

## 0.1.0 — 2026-07-31

### Added
- Initial CodexRay release: unified Python code health analysis
- PyPI package name: `py-codexray` (CLI/import remain `codexray`)
- CLI: `analyze`, `report`, `fix`, `doctor`, `graph`, `diff`, `watch`
- Profiles: `fast`, `standard`, `deep`
- Analyzers: native quality/architecture/docs/duplicates, Radon complexity,
  Ruff, Bandit, Vulture, pip-audit, BasedPyright/Pyright/MyPy, testing/coverage
- Intelligence layer: dedupe, clustering, prioritization, recommendations, health score
- Reports: terminal, Markdown, HTML, JSON, SARIF
- Plugin entry point group `codexray.analyzers`
- Ecosystem analysis and feature matrix documentation
