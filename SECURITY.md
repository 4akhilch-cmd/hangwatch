# Security Policy

## Scope of `hangwatchd` (On-Target Daemon)

- **Read-only inspection**: `hangwatchd` only reads QNX kernel/process diagnostic interfaces (`devctl` on `/proc/<pid>/as` for `DCMD_PROC_TIDSTATUS` and `DCMD_PROC_MAPINFO`) and exposes a read-only resource manager file at `/dev/hangwatch`.
- **No process modification**: Neither `hangwatchd` nor the host `hangwatch` CLI ever signals, kills, patches, or alters target processes during analysis or watching.
- **Root requirement**: Reading `/proc/<pid>/as` across all processes on QNX Neutrino 8.0 requires `root` (or `PROCMGR_AID_DEBUG`). Run `hangwatchd` on lab/bench targets or with least-privilege SSH keys.
- **Optional kernel trace (`-t`)**: When started with `-t <seconds>`, `hangwatchd` invokes `tracelogger` to capture a short `.kev` trace to `/tmp/hangwatch-*.kev`. Kernel trace files are gitignored (`samples/**/*.kev`) and should never be published publicly.
- **Browser app (`docs/app.html`)**: Runs 100% locally in WebAssembly (Pyodide). Uploaded or pasted captures never leave the browser.

## Reporting a Vulnerability

Please open a private security advisory on GitHub or contact the maintainer directly before disclosing any issue publicly.
