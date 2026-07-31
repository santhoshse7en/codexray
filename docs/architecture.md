# CodexRay Architecture

## Design Thesis

CodexRay is an **orchestration + intelligence** platform, not a reimplementation
of Ruff/Pyright/Bandit. Competitive advantage lives in:

1. Unified finding model
2. Cross-tool correlation and deduplication
3. Repository-scale native analysis (graphs, scores, trends)
4. Actionable reporting and safe fixes
5. Extensible plugin ABI

## Package Layout

```
src/codexray/
  cli/           # Typer commands
  config/        # pyproject / codexray.toml loading
  core/          # models, pipeline, discovery, scoring
  cache/         # content-hash caches
  analyzers/     # adapters for external tools
  native/        # AST index, import graph, duplicates, docs
  intelligence/  # merge, cluster, prioritize, explain
  reporters/     # terminal, markdown, html, json, sarif
  plugins/       # entry-point plugin loader
```

## Pipeline

```
discover → cache lookup → parallel analyzers → normalize →
intelligence (merge/cluster/root-cause/score) → report / fix
```

## Unified Finding Schema

Every analyzer emits `Finding` objects:

* `id`, `rule`, `tool`, `severity`, `confidence`
* `path`, `line`, `col`, `end_line`, `end_col`
* `message`, `rationale`, `fix` (optional)
* `effort_minutes`, `tags`, `fingerprint`

Fingerprints enable deterministic dedupe across tools and runs.

## Health Score

Weighted composite (0–100), deducted by severity buckets and category coverage:

* Correctness / bugs
* Security
* Types
* Maintainability / complexity
* Architecture (cycles, fan-out)
* Dependencies (CVEs, unused)
* Tests / coverage
* Documentation

Exact weights live in `core/scoring.py` and are documented in reports.

## Plugin ABI

Entry point group: `codexray.analyzers`

Plugins implement `Analyzer` protocol: `name`, `profile`, `analyze(ctx) -> list[Finding]`.

## Performance

* ProcessPool / ThreadPool for I/O-bound tool invocation
* File content hash cache under `.codexray/cache`
* Incremental: skip unchanged files for native passes
* Analyzer timeouts and isolation
