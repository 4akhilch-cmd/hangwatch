# QNX Lens Implementation Checklist

## Completed

- [x] `pyproject.toml` with package metadata, `qnx-lens` console script, `[ai]` and `[dev]` extras, Ruff/Mypy/Pytest config
- [x] `qnx_lens/model.py` typed dataclasses (`Thread`, `ProcessCpu`, `LogEvent`, `SystemInfo`, `BuildEntry`, `Finding`, `RuleConfig`, `Snapshot`)
- [x] Real QNX 8.0 parsers: `pidin.py`, `hogs.py`, `slog2.py`, `info.py`, `buildfile.py`, `elf.py` (`pyelftools`)
- [x] Diagnostic rules:
  - [x] `deadlock.py` (process wait-for graph + Tarjan SCC cycle detection; non-cyclic REPLY chains ignored)
  - [x] `starvation.py` (READY lower-priority thread preempted by higher-priority RUNNING CPU hog, corroborated by slog2)
  - [x] `cpu.py` (non-idle processes exceeding `cpu_equiv` threshold)
  - [x] `logs.py` (normalised slog2 repeat counts and error/deadline-miss pattern matching)
  - [x] `buildfile.py` (ELF `DT_NEEDED` verification against union of buildfiles + `bin/` executable permission checks)
  - [x] `rules/__init__.py` (`run_all` sorted by severity)
- [x] `qnx_lens/collect.py` local folder loader and Paramiko SSH live collector (`REMOTE_COMMANDS` matching `target/run_demo.sh`)
- [x] `qnx_lens/explain.py` LLM explanation with Gemini (`google-genai`), OpenAI-compatible HTTP endpoint, <= 8 KB prompt budget, and offline/error fallback
- [x] `qnx_lens/report/text.py` Rich terminal report
- [x] `qnx_lens/report/html.py` + `qnx_lens/report/svg.py` single-file offline accessible dark HTML report with inline SVG wait-for graph
- [x] `qnx_lens/cli.py` Typer CLI (`analyze`, `analyze --host`, `collect`, `--binary`, `--html`, `--json`, `--offline`, exit code 2 on critical findings)
- [x] Offline test suite (`tests/test_parsers.py`, `tests/test_rules.py`, `tests/test_buildfile.py`, `tests/test_report_and_cli.py`, `tests/test_explain.py`, `tests/test_collect.py`) + `tests/fixtures/broken_ifs.build`
- [x] `.github/workflows/ci.yml` (Ubuntu, Python 3.11 & 3.12, all 4 quality gates)
- [x] All 4 quality gates passing (`ruff check .`, `ruff format --check .`, `mypy --strict qnx_lens`, `pytest --cov=qnx_lens --cov-fail-under=90`)

## Not Applicable / Out of Scope

- [ ] `README.md` / `docs/` (maintained separately)
- [ ] Live QEMU SSH smoke test (mocked in unit tests; no live QNX VM running in this host session)
