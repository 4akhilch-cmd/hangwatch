# Evidence Index — Real QNX Neutrino 8.0 Captures

All captures below were recorded on a live QNX Neutrino 8.0 x86_64 QEMU target (`192.168.122.50`, 2 vCPUs) running our own demo programs and `hangwatchd`.

| Capture Folder | Scenario | Command | Raw Files |
| --- | --- | --- | --- |
| [`samples/incident_bugs/`](../../samples/incident_bugs/) | IPC deadlock (`deadlock_demo`), ABBA mutex deadlock (`mutex_demo`, with ELF symbols `stats_lock`/`cfg_lock`), CPU starvation (`hog_demo`), kernel trace | `target/run_demo.sh bugs incident_bugs` | `pidin_1..3.txt`, `hangwatch_1..3.json`, `hogs.txt`, `slog2info.txt`, `pidin_info.txt`, `bin/mutex_demo` |
| [`samples/incident_fixed/`](../../samples/incident_fixed/) | Fixed counterparts (`fixed/*_demo`), 0 critical/high findings | `target/run_demo.sh fixed incident_fixed` | `pidin_1..3.txt`, `hangwatch_1..3.json`, `hogs.txt`, `slog2info.txt`, `pidin_info.txt` |
| [`samples/incident_inversion/`](../../samples/incident_inversion/) | Priority inversion (`brake_ctl` 40f -> `actuator_srv` 10r, preempted by `infotainment` 20f) | `target/run_demo.sh inversion incident_inversion` | `pidin_1..3.txt`, `hangwatch_1..3.json`, `hogs.txt`, `slog2info.txt`, `pidin_info.txt` |
| [`samples/incident_inversion_fixed/`](../../samples/incident_inversion_fixed/) | Fixed priority inversion (`actuator_srv` raised to 40r), 0 critical/high | `target/run_demo.sh inversion_fixed incident_inversion_fixed` | `pidin_1..3.txt`, `hangwatch_1..3.json`, `hogs.txt`, `slog2info.txt`, `pidin_info.txt` |
| [`samples/incident_orphan/`](../../samples/incident_orphan/) | Orphaned mutex (`orphan_demo` `control_loop` waits on `calib_lock`, owner tid 3 exited) | `target/run_demo.sh orphan incident_orphan` | `pidin_1..3.txt`, `hangwatch_1..3.json`, `hogs.txt`, `slog2info.txt`, `pidin_info.txt`, `bin/orphan_demo` |
| [`samples/incident_orphan_fixed/`](../../samples/incident_orphan_fixed/) | Fixed orphaned mutex (unlocks `calib_lock` before thread exit), 0 critical/high | `target/run_demo.sh orphan_fixed incident_orphan_fixed` | `pidin_1..3.txt`, `hangwatch_1..3.json`, `hogs.txt`, `slog2info.txt`, `pidin_info.txt` |
| [`samples/incident_hostage/`](../../samples/incident_hostage/) | Hostage client (`deadlock_demo` REPLY-blocked on peer frozen with `SIGSTOP`) | `target/run_demo.sh hostage incident_hostage` | `pidin_1..3.txt`, `hangwatch_1..3.json`, `hogs.txt`, `slog2info.txt`, `pidin_info.txt` |
| [`samples/incident_hostage_fixed/`](../../samples/incident_hostage_fixed/) | Running peer counterpart (no `SIGSTOP`), 0 critical/high | `target/run_demo.sh hostage_fixed incident_hostage_fixed` | `pidin_1..3.txt`, `hangwatch_1..3.json`, `hogs.txt`, `slog2info.txt`, `pidin_info.txt` |
| [`samples/demo_live/`](../../samples/demo_live/) | Initial single-frame live capture with buildfiles and ELF binaries | `target/run_demo.sh bugs demo_live` | `pidin.txt`, `hogs.txt`, `slog2info.txt`, `pidin_info.txt`, `ifs.build`, `system.build`, `bin/*` |
| [`samples/healthy/`](../../samples/healthy/) | Clean idle QNX 8.0 baseline, 0 critical/high | `target/run_demo.sh healthy healthy` | `pidin.txt`, `hogs.txt`, `slog2info.txt`, `pidin_info.txt` |
| [`docs/evidence/MATRIX.md`](MATRIX.md) | 45-run repeated detection matrix across 7 live scenarios | `bash scripts/matrix.sh` | [`MATRIX.md`](MATRIX.md), [`matrix.csv`](matrix.csv) |
