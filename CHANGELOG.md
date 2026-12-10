# Changelog

## 1.0.1 — 2026-12-10

### Fixed
- Bundled tools (Bandit, Vulture, pip-audit, Ruff, BasedPyright) were not found when CodexRay's
  environment wasn't on `PATH`: installs with `pipx` or `uvx`, or running a virtualenv's
  `bin/codexray` without activating it. They were reported as missing and their checks silently
  skipped. Tools are now looked up next to the running interpreter first, then on `PATH`.
- pip-audit audited whatever environment it was installed in, not the project. It now audits the
  project's declared dependencies: `requirements.txt` if present, otherwise `pyproject.toml`. It's
  skipped when the project declares neither.

## 1.0.0 — 2026-12-10

First stable release. Tuned by running CodexRay on requests, flask, httpx and attrs and fixing
every false positive that stood out. On those four projects, findings dropped by 17–34% and the
remaining ones are real.

### Added
- `security_in_tests` setting (default `false`). Security rules (Bandit, Ruff `S`) now skip test
  code, which is full of fake passwords, pickle round-trips and requests without timeouts.
  Set it to `true` to scan tests as well. `assert` in tests is never reported.
- pre-commit hook (`.pre-commit-hooks.yaml`).
- CI workflow running the test suite on Python 3.10–3.14.

### Fixed
- Ruff `SIM` (flake8-simplify) and other `S`-prefixed rule families were counted as security
  findings. Only flake8-bandit codes (`S` + digits) are now.
- Import cycles: imports inside `if TYPE_CHECKING:` blocks and inside functions no longer count.
  They never run at import time, so they can't cause a cycle (flask: 17 false cycles → 0).
- Unused arguments (`ARG001`):
  - The message said "Local variable 'x' value is not used". It now says "Argument 'x' of 'f'
    is never used".
  - No longer reported for test functions (pytest fixtures), decorated functions (routes,
    fixtures, signal handlers), nested callbacks, or stub bodies (`pass`, `...`,
    `raise NotImplementedError`). flask: 169 → 19.
- `eval()`/`exec()` (`SEC001`) is HIGH, not CRITICAL. It's often deliberate (for example
  reading a version in `setup.py`) and needs review, not a release block.
- The security recommendation names the most common issue found, instead of always saying
  "prefer eliminating eval/exec and weak crypto".
- "Address 1 critical finding first — it blocks safe releases" (was "they block").

## 0.1.9 — 2026-12-10

### Fixed
- `codexray --version` and `codexray doctor` reported 0.1.7 in the 0.1.8 release. `__version__` is now read
  from the installed package metadata, so it always matches `pyproject.toml`.

## 0.1.8 — 2026-12-10

### Fixed
- Bandit `B101` (and Ruff `S101`) "assert used" is no longer reported as a security
  finding in test files (`tests/`, `test/`, `test_*.py`, `*_test.py`, `conftest.py`).
  Plain asserts are how pytest works; on a typical project they made up almost all
  security findings and dragged the security score down. Asserts in library code are
  still reported.
- The missing-tests recommendation no longer always says "Start with routes/ and
  handler/". It now names the project's directories with the most untested modules
  (from `TEST004`/`TEST006` findings), or leaves the clause out when there are none.
- Missing docstrings in test files are no longer reported (native `DOC002`/`DOC003`
  and Ruff `D1xx`), and test files no longer count toward docstring coverage. On a
  typical project they were the largest "debt cluster" and pulled the documentation
  score down.
- Recommendations use the singular for a count of one ("Review 1 security finding",
  not "findings").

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
