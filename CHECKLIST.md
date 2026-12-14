# Hangwatch Implementation Checklist

## Completed

- [x] **Task 1 — Rename + correctness fixes**:
  - [x] Renamed package to `hangwatch`, console script `hangwatch = hangwatch.cli:app`, report title "Hangwatch Report"
  - [x] Removed every mention of discontinued QNX 8.0 Adaptive Partitioning (APS); updated fixes to priority lowering, `SCHED_SPORADIC`, `ThreadCtl(_NTO_TCTL_RUNMASK_GET_AND_SET_INHERIT)`, yield/sleep
  - [x] Process basenames in finding titles, full paths in evidence
  - [x] Noise control: low-severity log notes hidden behind `"N low-severity log notes (use --all)"`, live-PID filtering on slog2 unless `--all`
  - [x] HTML report hero layout: one-sentence verdict + inline SVG wait-for graph first, right under header
- [x] **Task 2 — Licence-safe published samples**:
  - [x] `scripts/sanitize_samples.py` documented and run on `samples/healthy` and `samples/demo_live`
  - [x] `samples/healthy` yields zero findings
- [x] **Task 3 — Multi-snapshot persistence + watch + incident bundle**:
  - [x] Loader accepts both `pidin.txt` and `pidin_1.txt..pidin_N.txt` (and `hangwatch_1.json..N`)
  - [x] Persistence annotation (`N/N snapshots over T s`) and severity downgrade for single-frame transients
  - [x] `hangwatch watch --host IP [--interval 2] [--out incidents/] [--once]` with live Rich table and frozen SHA-256 incident bundles (`MANIFEST.sha256`)
- [x] **Task 4 — `verify` + `check` (prove the fix)**:
  - [x] `hangwatch verify BEFORE_DIR AFTER_DIR [--html out.html]` with fixed / still present / new diff table and exit 0 only when all critical/high are fixed with no new high+
  - [x] `hangwatch check DIR --fail-on {critical,high,medium}` CI gate
- [x] **Task 5 — Deeper QNX rules + `hangwatchd` parser**:
  - [x] `hangwatch/parsers/hangwatchd.py` preferred over `pidin` when `hangwatch.json` is present
  - [x] Blame chain traversal (`hangwatch/rules/blame.py`), `root blocker:` in findings, `[ROOT]` markers in SVG
  - [x] Server saturation rule (`hangwatch/rules/saturation.py`)
  - [x] Mutex deadlock rule (`hangwatch/rules/mutex.py`) + hand-written fixture `tests/fixtures/hangwatchd_mutex.json` and `tests/fixtures/README.txt`
- [x] **Task 6 — AI layer + MCP server + Agent skill**:
  - [x] 4-section incident report (online + deterministic offline) with QNX 8.0 system prompt facts
  - [x] Stdlib stdio JSON-RPC 2.0 MCP server (`hangwatch mcp`) with `snapshot`, `analyze`, `explain`, `verify`
  - [x] `skills/hangwatch/SKILL.md` agent skill
- [x] **Task 7 — 30-second judge path**:
  - [x] `Makefile` (`make judge`) and cross-platform `scripts/judge.py`
  - [x] `.devcontainer/devcontainer.json`
  - [x] Committed offline GitHub Pages reports `docs/index.html` and `docs/verify.html`
  - [x] `.github/workflows/ci.yml` matrix (Ubuntu Python 3.11 & 3.12 + judge path; Windows Python 3.12)
- [x] All 4 quality gates green (`ruff check .`, `ruff format --check .`, `mypy --strict hangwatch`, `pytest --cov=hangwatch --cov-fail-under=90`), all files <= 250 lines, all functions <= 40 lines, zero `noqa`/`type: ignore`

## Out of Scope / Environment Dependent

- [ ] `target/`, `README.md`, `docs/*.md` (owned separately)
- [ ] Live QEMU target `192.168.122.50` smoke test (depends on whether QEMU VM is running on the host)
