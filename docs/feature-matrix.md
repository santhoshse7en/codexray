# CodexRay — Feature Comparison Matrix & Integration Decisions

Legend for **Decision**: Integrate | Extend | Replace | Ignore

Confidence scoring note: CodexRay maps all findings into a unified schema with
`confidence`, `severity`, `effort_minutes`, and `cluster_id`.

---

## Matrix

| Tool | Purpose | Engine | Plugins | Formats | License | Perf | FP Risk | Decision | Justification |
|------|---------|--------|---------|---------|---------|------|---------|----------|---------------|
| **Ruff** | Lint + many Flake8 rules + isort + pyupgrade | Rust AST + SemanticModel | Limited (external) | text/json/SARIF | MIT | ★★★★★ | Low | **Integrate** | Best lint engine; primary quality source |
| **Pylint** | Deep lint + inference | Python AST + inference | Strong | text/json | GPL-2.0 | ★★ | Med-High | **Integrate (optional)** | Depth when `--deep`; not default |
| **Flake8** | Lint aggregator | AST + plugins | Strong | text | MIT | ★★★ | Low-Med | **Ignore** | Superseded by Ruff |
| **Pyflakes** | Logical errors | AST | No | text | MIT | ★★★★ | Low | **Ignore** | In Ruff `F` |
| **pycodestyle** | PEP 8 | Line/token | No | text | MIT | ★★★★ | Low | **Ignore** | In Ruff `E`/`W` |
| **autoflake** | Remove unused | AST | No | rewrite | MIT | ★★★★ | Med | **Ignore** | Ruff autofix |
| **isort** | Import sort | Token/AST | No | rewrite | MIT | ★★★★ | Low | **Ignore** | Ruff `I` |
| **Black** | Formatter | CST | No | rewrite | MIT | ★★★★ | N/A | **Ignore (detect)** | Format via ruff format optional |
| **autopep8** | Formatter | pep8 | No | rewrite | MIT | ★★★ | N/A | **Ignore** | Legacy |
| **Vulture** | Dead code | AST | Whitelist | text | MIT | ★★★★ | Med | **Integrate** | Best dedicated dead-code heuristic |
| **deadcode** | Dead code | AST | — | text | MIT | ★★★ | Med | **Ignore** | Overlaps Vulture |
| **eradicate** | Commented code | Regex | — | text | MIT | ★★★★★ | Med | **Extend via Ruff** | ERA rules |
| **BasedPyright** | Types + LSP | TS (Pyright fork) | Limited | text/json | MIT | ★★★★ | Low-Med | **Integrate** | Preferred type backend |
| **Pyright** | Types | TS | Limited | text/json | MIT | ★★★★ | Low-Med | **Integrate** | Alt if configured |
| **MyPy** | Types | Python/mypyc | Strong | text/json | MIT | ★★★ | Med | **Integrate (optional)** | Plugin ecosystems |
| **Pyre** | Types | OCaml | — | text | MIT | ★★★★ | Med | **Ignore** | Maint mode / Meta focus |
| **Bandit** | Security | AST | Yes | json/text | Apache-2.0 | ★★★★ | Med | **Integrate** | Standard Py security scan |
| **Semgrep** | Security/bugs | Pattern/taint | Rulesets | json/sarif | LGPL | ★★★ | Low-Med | **Integrate (optional)** | Deep profile |
| **pip-audit** | Dep CVEs | OSV | — | json/text | Apache-2.0 | ★★★★ | Low | **Integrate** | Supply chain |
| **Safety** | Dep CVEs | DB | — | json | Proprietary/OSS mix | ★★★ | Low | **Ignore** | Prefer pip-audit |
| **Radon** | Complexity | AST | — | text/json | MIT | ★★★★★ | Low | **Integrate** | CC/MI metrics |
| **Xenon** | CC thresholds | Radon | — | exit codes | MIT | ★★★★★ | Low | **Replace** | Native gates |
| **Wily** | Complexity trends | Radon+git | — | text | Apache-2.0 | ★★★ | Low | **Extend** | Inspires `diff`/history |
| **Lizard** | Multi-lang CC | Language parsers | — | text | MIT | ★★★★ | Low | **Ignore** | Python-first |
| **deptry** | Dep hygiene | Import+manifest | — | text | MIT | ★★★★ | Med | **Integrate** | Unused/missing deps |
| **pipdeptree** | Dep tree | pkg_resources | — | text/json | MIT | ★★★★ | Low | **Extend natively** | Graph reporting |
| **pip-check-reqs** | Req sync | Imports | — | text | MIT | ★★★ | Med | **Ignore** | Overlaps deptry |
| **coverage.py** | Coverage | Trace | Plugins | xml/json | Apache-2.0 | ★★★★ | Low | **Integrate** | Read existing data |
| **pytest** | Tests | — | Huge | — | MIT | — | — | **Detect** | Don't run by default |
| **pydocstyle** | Docstrings | AST | — | text | MIT | ★★★★ | Med | **Ignore** | Ruff `D` |
| **interrogate** | Doc coverage | AST | — | text | MIT | ★★★★ | Low | **Integrate / native** | % coverage metric |
| **grimp** | Import graph | AST | — | API | MIT | ★★★★ | Low | **Integrate or native** | Architecture |
| **import-linter** | Layer contracts | grimp | Contracts | text | MIT | ★★★★ | Low | **Integrate** | When contracts exist |
| **jscpd** | Clones | Tokens | — | json | MIT | ★★★★ | Med | **Replace natively** | Python-focused clones |
| **SonarQube** | Platform | Multi | Marketplace | UI/API | LGPL/commercial | ★★★ | Med | **Extend (ideas)** | Gates, trends, UX |
| **CodeQL** | Semantic queries | DB | QL | SARIF | Various | ★★ | Low | **Ignore (v1)** | Future aspiration |
| **DeepSource** | SaaS review | Multi | — | UI | Commercial | ★★★★ | Med | **Ignore** | Compete on OSS DX |
| **Sourcery** | Refactors | AI/rules | — | IDE | Commercial | ★★★★ | Med | **Extend (AI layer)** | Recommendation UX |
| **Codacy** | SaaS quality | Multi | — | UI | Commercial | ★★★ | Med | **Ignore** | Compete on OSS |

---

## CodexRay Capability Ownership

| Capability | Source | CodexRay Value-Add |
|------------|--------|--------------------|
| Style / bugbear / imports | Ruff | Dedupe, prioritize, cluster |
| Types | BasedPyright / Pyright / MyPy | Severity mapping, hotspots |
| Security AST | Bandit | Correlate with deps + call sites |
| Dep CVEs | pip-audit | Health score impact, urgency |
| Complexity | Radon + native | Hotspot ranking, effort |
| Dead code | Vulture + native graph | Confidence via import reachability |
| Import architecture | Native (+ grimp/import-linter) | Cycles, layers, orphans |
| Duplicates | Native fingerprints | Cluster similar debt |
| Coverage | coverage.py artifacts | Untested public API |
| Docs | Ruff D + native % | Module doc health |
| Health score | **Native** | Transparent weighted formula |
| Root cause / effort | **Native intelligence** | Staff-engineer report |
| Fixes | Ruff + safe CodexRay fixes | Unified `codexray fix` |
| Reports | **Native** | terminal/MD/HTML/JSON/SARIF |

---

## Profiles

| Profile | Engines | Use case |
|---------|---------|----------|
| `fast` | Native + Ruff | Pre-commit / tight loops |
| `standard` | + Radon + Bandit + Vulture + pip-audit + coverage read | Default CI / `analyze` |
| `deep` | + BasedPyright/MyPy + deptry + Semgrep + Pylint | Release / audit |

Analyzers degrade gracefully if optional tools are missing (`doctor` explains).
