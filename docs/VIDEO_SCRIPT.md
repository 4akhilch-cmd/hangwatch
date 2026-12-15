# Hangwatch: demo video script (target 2:50, hard limit < 2:55)

A 1920x1080 screen recording of real Hangwatch screens and the live QNX 8.0 target in QEMU.
No slide decks, no company logos, and no third-party trademarks. Upload as **Public** on YouTube
with no copyrighted music.

## Recording settings
- **Resolution:** 1920x1080 (16:9), 30 fps.
- **Browser zoom:** 100% for Hangwatch pages (`index.html`, `live.html`, `system_hostage.html`), **125% zoom** (or font size 18) for terminal windows so every command and PID is readable on laptop screens.
- **Recorder:** OBS Studio or Windows Game Bar (`Win+Alt+R`). Turn on Focus / Do Not Disturb.
- **Target prep (10 min before recording):**
  1. WSL: `cd /mnt/c/dev/qnx-lens && ./target/rebuild_vm.sh` (wait for `QNX target up at 192.168.122.50`).
  2. WSL: `ssh root@192.168.122.50 /system/bin/lens_demo.sh stop`.
  3. Open browser tabs in order:
     - `https://4akhilch-cmd.github.io/hangwatch/`
     - `https://4akhilch-cmd.github.io/hangwatch/live.html?present=1&speed=2`
     - `https://4akhilch-cmd.github.io/hangwatch/system_hostage.html`
     - `https://github.com/qnx/codelabs/pull/163`
  4. In WSL terminal, run `bash target/video_demo.sh` (types each command, runs it live against QNX 8.0, and pauses for Enter).

## Shot list (total 2:50; every voice line <= 2.5 words/sec)

| # | Time | Dur | URL or exact command | Voice-over |
|---|---|---|---|---|
| 1 | 0:00–0:05 | 5 s | Browser: `https://4akhilch-cmd.github.io/hangwatch/` (isometric hero) | "Hangwatch catches QNX 8.0 hangs live, names the lock, and verifies the fix." (13 w) |
| 2 | 0:05–0:20 | 15 s | Browser: `https://4akhilch-cmd.github.io/hangwatch/live.html?present=1&speed=2` (named locks `stats_lock` / `cfg_lock` turn crimson within 5 s, `hog_demo` 95%, then Pass) | "On a live QNX 8.0 system, Hangwatch flags both deadlocks, names `stats_lock` and `cfg_lock` from ELF symbols, spots the 95 percent FIFO hog, and confirms recovery." (27 w) |
| 3 | 0:20–0:50 | 30 s | Terminal (`bash target/video_demo.sh` steps 1–3): `ssh root@192.168.122.50 uname -a`; `lens_demo.sh bugs 2 &`; `timeout 25 hangwatch watch --host 192.168.122.50 --interval 1 --out incidents`; `ls incidents/*/ && head -3 incidents/*/MANIFEST.sha256` | "Here is the live QNX 8.0 QEMU target built with SDP 8.0 `qcc` and `mkqnximage`. We start the bug workloads and run `hangwatch watch`. Within seconds it confirms the deadlocks and freezes a SHA-256 incident bundle." (37 w) |
| 4 | 0:50–1:15 | 25 s | Terminal (`video_demo.sh` step 4): `ssh root@192.168.122.50 'cat /dev/hangwatch'`; `ssh root@192.168.122.50 'slog2info -b hangwatchd'` | "Detection runs on QNX itself. `hangwatchd` is a C resource manager at `/dev/hangwatch` that reads procfs, extracts mutex owners from `/proc/<pid>/as`, logs to `slog2`, and triggers `tracelogger` for a kernel trace." (34 w) |
| 5 | 1:15–1:35 | 20 s | Browser: `https://4akhilch-cmd.github.io/hangwatch/system_hostage.html` | "It is not limited to our demos. Stopping QNX's own `devc-ser8250` serial driver with `SIGSTOP` immediately flags the console shell and `echo > /dev/ser1` as hostage clients." (28 w) |
| 6 | 1:35–1:55 | 20 s | Terminal: `hangwatch lint target/src --capture samples/incident_bugs --fixed samples/incident_fixed` | "Before code even ships, `hangwatch lint` catches four QNX hang patterns in C and links `mutex_demo.c:67` straight to the live daemon confirmation and verified fix." (26 w) |
| 7 | 1:55–2:20 | 25 s | Terminal (`video_demo.sh` steps 6–7): `./target/run_demo.sh bugs video_bugs && ./target/run_demo.sh fixed video_fixed`; `hangwatch verify samples/video_bugs samples/video_fixed --html reports/video_verify.html`; `hangwatch check samples/video_fixed --fail-on high` | "Now we deploy the fixed builds on the same target. `hangwatch verify` diffs before against after: every critical and high finding is fixed, and the CI release gate passes." (29 w) |
| 8 | 2:20–2:35 | 15 s | Terminal (`video_demo.sh` step 9): `sed -n 8,18p docs/evidence/MATRIX.md` | "Across fifty-five runs and nine scenarios on QNX 8.0, Hangwatch passes fifty-five of fifty-five with zero false alarms across 118 to 132 threads per scan." (25 w) |
| 9 | 2:35–2:45 | 10 s | Browser: `https://github.com/qnx/codelabs/pull/163` | "We also submitted a twenty-minute hands-on QNX Codelab so any developer can reproduce and fix these hangs." (17 w) |
| 10 | 2:45–2:50 | 5 s | Browser: `https://4akhilch-cmd.github.io/hangwatch/` | "Download release v1.0.0 or try the live replay in your browser." (11 w) |

## After recording checklist
- [ ] Duration under 2:55 (target 2:50)
- [ ] Real QNX 8.0 target visible (`uname -a`, `/dev/hangwatch`, `slog2info -b hangwatchd`)
- [ ] Zero company logos, zero API keys, zero personal emails on screen
- [ ] Upload to YouTube as **Public**, title: `Hangwatch: Catch QNX 8.0 Hangs Live, Name the Lock, Verify the Fix`
- [ ] Paste the YouTube URL into `VIDEO_URL_TODO` in [`docs/DEVPOST_FORM.md`](DEVPOST_FORM.md)
