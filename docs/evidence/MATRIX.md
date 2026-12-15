# Hangwatch Live Detection Matrix (QNX Neutrino 8.0)

Executed against the live QNX 8.0 x86_64 QEMU target (`192.168.122.50`) via `scripts/matrix.sh`.
Only measurements of our own demo programs (`deadlock_demo`, `hog_demo`, `mutex_demo`, `inversion_demo`, `hangwatchd`) are recorded.

| Scenario | Runs | Expected | Caught / Clean | False Alarms | Detection Latency (min / median / max) |
| --- | ---: | --- | ---: | ---: | --- |
| `bugs` | 10 | IPC + mutex deadlock + starvation | 9/10 | 0 | 2.09 / 2.38 / 3.03 s |
| `fixed` | 10 | 0 critical/high | 10/10 | 0 | n/a |
| `healthy` | 5 | 0 critical/high | 5/5 | 0 | n/a |
| `inversion` | 5 | Priority inversion | 5/5 | 5 | n/a |
| `inversion_fixed` | 5 | 0 critical/high | 4/5 | 1 | n/a |

## Reproduction

```bash
bash scripts/matrix.sh
```

Raw per-run results: [`matrix.csv`](matrix.csv).
