# CodexRay — Python Static Analysis Ecosystem Analysis

> Mandatory pre-implementation analysis. Decisions here drive every integration,
> native engine, and intelligence-layer design choice in CodexRay.

## Executive Summary

The Python static analysis landscape is fragmented but mature. Individual tools
excel in narrow domains (Ruff for lint speed, Bandit for security heuristics,
Radon for complexity metrics). No open-source tool unifies findings into a
**repository-level engineering judgment** with prioritization, root-cause
correlation, effort estimates, and multi-format reporting.

**CodexRay's opportunity:** become the single trusted entry point — orchestrate
best-in-class engines, add native cross-cutting analysis, and apply an
intelligence layer that behaves like a staff engineer reviewing the repo.

---

## 1. Code Quality & Formatting

### Ruff (Astral) — **INTEGRATE (primary lint engine)**

| Dimension | Assessment |
|-----------|------------|
| Architecture | Rust; custom Python parser; single-pass AST checker with SemanticModel (scopes, bindings, references); token/physical/logical line phases |
| Performance | Orders of magnitude faster than Flake8/Pylint; practical at 100k+ LOC |
| Rules | 800–900+ rules covering Flake8 plugins, isort, pyupgrade, pydocstyle subsets |
| Fixes | Safe autofixes; `--fix` / `--unsafe-fixes` |
| Config | `pyproject.toml` `[tool.ruff]`; cascading ignores |
| Licensing | MIT |

**Strengths:** Speed, rule breadth, fixes, DX, active maintenance.
**Weaknesses:** Not a full type checker (Astral `ty` is separate/alpha); limited deep architectural reasoning.
**CodexRay decision:** **Integrate** as the default lint + format-adjacent engine via `ruff check --output-format=json`. Never reimplement Flake8-family rules.

### Pylint — **INTEGRATE (optional deep pass)**

| Dimension | Assessment |
|-----------|------------|
| Architecture | AST visitors + inference engine; plugin API |
| Performance | Slow on large repos; high memory |
| Strengths | Deep semantic checks, duplicate-code detection, extensibility |
| Weaknesses | Noise, config complexity, speed |

**Decision:** Optional analyzer behind `--deep`. Prefer Ruff for default path.

### Flake8 / Pyflakes / pycodestyle / autoflake / isort / Black / autopep8 — **IGNORE as direct deps**

Superseded by Ruff for lint/format/import sorting in modern stacks. CodexRay
reads existing configs for compatibility messaging in `doctor`, but does not
shell out to these tools by default.

---

## 2. Dead Code

### Vulture — **INTEGRATE**

| Dimension | Assessment |
|-----------|------------|
| Method | AST reachability heuristics + whitelist |
| FP rate | Medium (dynamic attributes, frameworks, `__all__`) |
| Strengths | Simple, useful for unused functions/classes/vars |
| Weaknesses | No cross-process dynamic call graphs |

**Decision:** Integrate; confidence-score findings; correlate with coverage data when available.

### deadcode / eradicate — **EXTEND selectively**

`eradicate` (commented-out code) can be covered by Ruff/ERA rules. Prefer Ruff
where equivalent; keep eradicate optional.

---

## 3. Type Analysis

### BasedPyright — **INTEGRATE (preferred type engine)**

Community Pyright fork: PyPI packaging, stricter defaults, Pylance-like LSP
features without Node-only distribution friction. ~98% typing-spec conformance
(inherited from Pyright).

**Decision:** Preferred optional type analyzer. Parse JSON diagnostics into
unified findings.

### Pyright — **INTEGRATE (alternative)**

Same engine family. Use if already configured via `pyrightconfig.json`.

### MyPy — **INTEGRATE (optional)**

Still valuable for plugin ecosystems (Django, SQLAlchemy, Pydantic). Optional
adapter for teams already on mypy.

### Pyre — **IGNORE (default)**

Maintenance mode for most OSS consumers; Meta-focused.

### ty / Pyrefly — **WATCH / FUTURE**

Rust-speed type checkers. Revisit as primary engines when CI-grade conformance
and stable JSON output mature. Architecture should allow swapping type backends.

---

## 4. Security

### Bandit — **INTEGRATE**

AST-based security heuristics; low false-negative cost for common pitfalls
(`eval`, weak crypto, hardcoded passwords). JSON output.

### Semgrep — **INTEGRATE (optional)**

Powerful pattern/taint rules; heavier install. Optional deep security profile.

### pip-audit — **INTEGRATE**

OSV-based dependency vulnerability scanning. Essential for supply-chain health.

### Safety — **IGNORE (default)**

Overlaps pip-audit; licensing/API friction historically. Prefer pip-audit.

---

## 5. Complexity & Maintainability

### Radon — **INTEGRATE**

McCabe CC, Halstead, Maintainability Index, raw metrics. Fast enough; Python API.

### Xenon / Wily / Lizard — **IGNORE / EXTEND**

Xenon = Radon threshold CI wrapper → fold into CodexRay thresholds.
Wily = historical trends → inspire CodexRay `diff`/trend store.
Lizard = multi-language; not needed for Python-first product.

---

## 6. Dependency Analysis

| Tool | Decision | Rationale |
|------|----------|-----------|
| deptry | **Integrate** | Unused/missing/transitive dep detection for Poetry/Pip/uv |
| pipdeptree | **Extend natively** | Dependency graph for reporting; native graph preferred |
| pip-check-reqs | Optional | Overlaps deptry |
| Poetry / uv | **Read configs** | Resolve project metadata; do not reimplement resolvers |
| pip-audit | **Integrate** | CVE surface |

---

## 7. Testing & Coverage

| Tool | Decision |
|------|----------|
| coverage.py | **Integrate** — parse `.coverage` / XML if present |
| pytest / pytest-cov | **Detect** — do not run full suites by default (too slow/noisy); `doctor` checks presence |

Native: test file ratio, assert density heuristics, missing test modules for public APIs.

---

## 8. Documentation

| Tool | Decision |
|------|----------|
| pydocstyle | Covered largely by Ruff `D` rules |
| interrogate | **Integrate or native equivalent** for docstring coverage % |

---

## 9. Architecture

| Tool | Decision |
|------|----------|
| grimp | **Integrate or reimplement lightly** for import graphs |
| import-linter | **Integrate** when contracts exist; else native cycle/layer checks |

**Native must-haves:** import graph, SCC cycle detection, layer violations,
orphan modules, fan-in/fan-out hotspots.

---

## 10. Duplicate Code

jscpd is JS-centric. Pylint duplicate-code is slow.

**Decision:** Native token/AST fingerprinting for near-duplicate function bodies
(Jaccard / hash shingles). Keep scope bounded to avoid noise.

---

## 11. Enterprise Platforms

| Platform | Lesson for CodexRay |
|----------|---------------------|
| SonarQube | Quality gates, issue types, historical trends, dashboards |
| CodeQL | Query-based deep semantic bugs — aspirational; not v1 |
| DeepSource / Codacy | Opinionated auto-fix + review bots |
| Sourcery | Refactor suggestions — AI layer inspiration |

CodexRay should feel like SonarQube's *insights* with Ruff's *speed* and a
staff-engineer *narrative report* — without requiring a server for the core CLI.

---

## Gap Analysis — What Nobody Does Well Together

1. **Cross-tool deduplication** (same unused import from Ruff + Vulture)
2. **Root-cause clustering** (one missing `__init__` export → cascade of F821)
3. **Repo health score** with transparent formula
4. **Effort estimation** (minutes/hours per finding cluster)
5. **Architecture + security + types + deps in one report**
6. **Incremental + cached multi-engine orchestration**
7. **Deterministic, CI-friendly SARIF + human Markdown/HTML**
8. **Plugin model that is not Flake8-era fragile**

These gaps define CodexRay's Unified Intelligence Layer and Native Engine.

---

## Performance Architecture Implications

Inspired by Ruff's caching and Pyright's incremental checking:

* Content-hash AST cache (file mtime + hash)
* Parallel analyzer process pool with timeouts
* Lazy analyzer enablement by profile (`fast`, `standard`, `deep`)
* Import graph cache invalidated on import-line changes
* Deterministic sort keys for all findings

Target: useful `fast` profile on 100k LOC in seconds to low tens of seconds when
engines are warm; `standard` in under a minute on typical hardware.
