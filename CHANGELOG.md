# Changelog

## v1.0.0 — Hangwatch (QNX Neutrino 8.0)

- Renamed project from `qnx-lens` to `hangwatch` (`hangwatch` CLI and package).
- Added on-target `hangwatchd` resource manager (`/dev/hangwatch`) JSON parser and daemon-over-`pidin` frame merge.
- Added pthread **mutex deadlock** detection (`mutex_deadlock`) with ELF symbol resolution (`stats_lock`, `cfg_lock` via `.symtab`/`.dynsym`) and auto-discovery of `<capture>/bin/*`.
- Added **priority inversion** detection (`priority_inversion`), **orphaned mutex** detection (`orphaned_mutex`), and **hostage client** detection (`hostage`).
- Added **server saturation** (`server_saturation`), **blame chain** root-blocker tracing, and **multi-snapshot persistence** filtering.
- Added **buildfile boot race** (`waitfor`) linting alongside ELF `DT_NEEDED` shared-library checks.
- Added **live SSH watch** (`hangwatch watch`) with SHA-256 incident bundle freezing and automatic `kernel.kev` SFTP capture.
- Added **before/after verification** (`hangwatch verify`), **CI release gate** (`hangwatch check --sarif --markdown`), and reusable GitHub Action (`action.yml`).
- Added **in-browser Pyodide analyzer** (`docs/app.html`) running the real Python engine client-side with zero uploads.
- Added exact `"Check it yourself"` source-line evidence references in terminal, HTML, and JSON outputs.
- Added **MCP stdio server** (`hangwatch mcp`) for AI coding assistants.
- Added 55-run live QNX 8.0 detection matrix across 9 scenarios (`docs/evidence/MATRIX.md`).
- Added on-target `hangwatchd` options `-t` (tracelogger kernel trace of the hang) and `-x CMD` (recovery action, logs time until the hang clears), a QNX 8.0 version guard for the `sync_t` owner layout, and `procmgr_ability` lockdown of unused root abilities.
- Added `hangwatch lint` (static lock-order, orphaned-mutex and inversion checks, SARIF), `hangwatch dashboard` (live SSE wait-for graph + replay), `hangwatch doctor` and `hangwatch record`.
- Release binaries `hangwatchd` for QNX 8.0 x86_64 and aarch64le (`docs/evidence/BUILD.md`).
- Removed all references to discontinued QNX 8.0 APS; fixes recommend QNX 8.0-supported mechanisms (`sched_setscheduler`, `pthread_mutexattr_setprotocol`, `TimerTimeout`, `_NTO_CHF_UNBLOCK`, `waitfor`, HAM/SLM).

## v0.1.0 — QNX Lens

- Initial host-side parser suite (`pidin`, `pidin info`, `hogs`, `slog2info`, `.build`, ELF `DT_NEEDED`).
- Core rules: IPC deadlock, CPU starvation, CPU hog, repeated slog2 deadline misses, missing buildfile libraries.
- Single-file offline HTML report with inline SVG wait-for graph and optional LLM explanation.
