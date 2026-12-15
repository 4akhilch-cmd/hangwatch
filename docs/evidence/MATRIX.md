# Live detection matrix (QNX 8.0, QEMU x86_64)

Every run is a fresh start of the scenario on the real target (`target/run_demo.sh`),
three `pidin` + `/dev/hangwatch` snapshots 2 s apart, then `hangwatch analyze --json`.
Only our own demo programs are measured. A run passes when every expected rule is
found and no other critical/high finding is reported.

| Scenario | Expected | Runs | Passed | Unexpected critical/high | IPC detect (min/median/max) | Mutex detect |
| --- | --- | ---: | ---: | ---: | --- | --- |
| `bugs` | IPC + mutex deadlock + starvation | 10 | 10/10 | 0 | 2.2 / 2.5 / 3.0 s | 2.1 / 2.5 / 3.0 s |
| `fixed` | no critical/high finding | 10 | 10/10 | 0 | - | - |
| `healthy` | no critical/high finding | 5 | 5/5 | 0 | - | - |
| `inversion` | priority inversion | 5 | 5/5 | 0 | - | - |
| `inversion_fixed` | no critical/high finding | 5 | 5/5 | 0 | - | - |
| `orphan` | orphaned mutex | 5 | 5/5 | 0 | - | - |
| `orphan_fixed` | no critical/high finding | 5 | 5/5 | 0 | - | - |
| `hostage` | hostage (server stopped) | 5 | 5/5 | 0 | - | - |
| `hostage_fixed` | no critical/high finding | 5 | 5/5 | 0 | - | - |

Detection time: from the second `MsgSend()` (IPC) or the second lock attempt (mutex) to
`hangwatchd`'s `HANG ... confirmed` slog2 line, with 1 s scans and 3 confirmations,
using only that run's own processes.

Reproduce from WSL: `bash scripts/matrix.sh` (captures + report) or
`SKIP_CAPTURE=1 bash scripts/matrix.sh` (re-score existing runs). Per-run data:
[`matrix.csv`](matrix.csv).
