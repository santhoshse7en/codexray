# CodexRay

[![PyPI version](https://img.shields.io/pypi/v/py-codexray?style=flat-square)](https://pypi.org/project/py-codexray/)
[![Python versions](https://img.shields.io/pypi/pyversions/py-codexray?style=flat-square)](https://pypi.org/project/py-codexray/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green?style=flat-square)](LICENSE)
[![GitHub stars](https://img.shields.io/github/stars/santhoshse7en/codexray?style=flat-square)](https://github.com/santhoshse7en/codexray/stargazers)

**One command, one health score for your whole Python repo, and a short list of what to fix first.**

Ruff, Bandit, Radon, Vulture, pip-audit and BasedPyright are great, but each one checks one thing. Run
them all and you get six reports, overlapping warnings and no sense of priority. CodexRay runs them for
you, merges and de-duplicates the results, adds its own architecture, duplicate-code and documentation
checks, and turns everything into a **score out of 100** with **ranked recommendations**.

<p align="center">
  <img src="https://raw.githubusercontent.com/santhoshse7en/codexray/main/assets/demo.png" width="780" alt="Terminal output of codexray analyze on a real project: a health score of 88.4 out of 100, grade B, a table of scores per category, and five ranked recommendations" />
</p>

```bash
pip install py-codexray
codexray analyze .
```

## What you get

| Without CodexRay | With CodexRay |
|---|---|
| Six tools to install, configure and run | One command (`codexray analyze .`) |
| Six reports in six formats | One report: terminal, HTML, Markdown, JSON or SARIF |
| The same problem flagged by several tools | Findings merged, de-duplicated and clustered |
| No overall picture | A transparent score per category and overall |
| You decide what matters | Recommendations ranked by impact, with cleanup estimates |

It also covers what the individual tools don't: **import graphs and cycles**, **duplicate code**,
**untested modules and functions**, and **docstring coverage**.

## Use it in CI

Fail the build when health drops, and send findings to GitHub code scanning as SARIF:

```yaml
# .github/workflows/codexray.yml
name: CodexRay
on: [pull_request]
permissions:
  contents: read
  security-events: write
jobs:
  health:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install 'py-codexray[full]'
      - run: codexray analyze . -f sarif -o codexray.sarif --fail-under 70
      - uses: github/codeql-action/upload-sarif@v3
        if: always()
        with:
          sarif_file: codexray.sarif
```

## Use it with pre-commit

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/santhoshse7en/codexray
    rev: v1.0.0
    hooks:
      - id: codexray
```

The hook fails the commit when the score is below `fail_under` (default 70).

## Install

```bash
pip install py-codexray

# Recommended full toolchain
pip install 'py-codexray[full]'
```

Requires **Python 3.10+** to *run* CodexRay. You can still **analyze projects on Python 3.6–3.14**.

```bash
# Legacy company codebase on 3.6
codexray analyze . --python-version 3.6

# Untyped apps: keep type noise low (default)
codexray analyze . --type-mode basic

# Stricter typing audit
codexray analyze . --type-mode strict
```

Or in config:

```toml
[tool.codexray]
python_version = "3.6"
```

CodexRay also auto-detects from `.python-version`, `runtime.txt`, `requires-python`, and Ruff's `target-version`.

## CLI

```bash
codexray analyze .                 # full health analysis
codexray report . -f html -o out.html
codexray fix .                     # safe autofixes via Ruff
codexray doctor .                  # environment & analyzer diagnosis
codexray graph .                   # import graph + cycles
codexray diff . --save             # save / compare baseline
codexray watch . --profile fast    # re-analyze on changes
```

### Profiles

| Profile | Engines | Use |
|---------|---------|-----|
| `fast` | Native + Ruff + complexity | Pre-commit |
| `standard` | + Bandit + Vulture + pip-audit + docs/tests + **types (if installed)** | Default CI |
| `deep` | Same, forces type-checker emphasis / release audits | Release audits |

### Exit codes

`analyze` exits `1` when the score is below `--fail-under` (default `70`, configurable).

### Missing tests

CodexRay reports:

| Rule | Meaning |
|------|---------|
| `TEST004` | No test file for a source module |
| `TEST005` | Public function/class/method never referenced in tests |
| `TEST006` | File has 0% coverage (when `coverage.xml` exists) |
| `TEST001`–`TEST003` | Suite ratio / overall coverage health |

## Configuration

`pyproject.toml`:

```toml
[tool.codexray]
profile = "standard"
fail_under = 70
exclude = [".venv", "dist", "build"]
complexity_threshold = 10
ignore_rules = ["DOC001"]
security_in_tests = false   # true: also run security rules on test code
```

Or `codexray.toml`:

```toml
[codexray]
profile = "fast"
fail_under = 80
```

## Reports

```bash
codexray analyze . -f json -o report.json
codexray analyze . -f sarif -o results.sarif
codexray report . -f md -o HEALTH.md
codexray report . -f html -o health.html
```

## Architecture (short)

See [docs/architecture.md](docs/architecture.md), [docs/ecosystem-analysis.md](docs/ecosystem-analysis.md), and [docs/feature-matrix.md](docs/feature-matrix.md).

```
discover → parallel analyzers → normalize → intelligence → report / fix
```

**Integrate, don't reinvent:** Ruff, Bandit, Radon, Vulture, pip-audit, BasedPyright.

**Native where tools fall short:** import graphs, cycles, duplicates, health scoring, clustering.

## Plugin API

Entry point group: `codexray.analyzers`

```python
class MyAnalyzer:
    name = "mine"
    profiles = {"standard", "deep"}

    def is_available(self) -> bool:
        return True

    def analyze(self, ctx):
        return []  # list[Finding]
```

```toml
[project.entry-points."codexray.analyzers"]
mine = "mypkg:MyAnalyzer"
```

## Development

```bash
python -m pip install -e '.[dev,full]'
pytest
codexray analyze src
```

## License

MIT — © 2026 [M SANTHOSH KUMAR](https://github.com/santhoshse7en)

Repository: https://github.com/santhoshse7en/codexray

If CodexRay helps you, a ⭐ on GitHub helps other people find it.
