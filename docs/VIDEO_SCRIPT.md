# Hangwatch: demo video script (target 2:55, hard limit < 3:00)

A 1920x1080 screen recording of the real thing: the QNX 8.0 target in QEMU, the live watch and the report. No slides except a 4-second title card. Read the voice-over while recording (or record it afterwards and lay it over the video). Public on YouTube, no copyrighted music.
The rules say the video must show the project running on the device, so shots 2–6 are the live QEMU target.

## Before recording (10 min)
1. WSL: `cd /mnt/c/dev/qnx-lens && ./target/rebuild_vm.sh`, which ends with "QNX target up at 192.168.122.50".
2. WSL: `ssh root@192.168.122.50 /system/bin/lens_demo.sh stop`. Nothing should be running yet; `hangwatchd` starts with the demo.
3. Windows Terminal, dark theme, font size 18, maximised at 1920x1080. Turn on Do Not Disturb (Focus).
4. Run **`bash target/video_demo.sh`** in WSL. It types each command, runs it for real, and waits for Enter before the next one, so you only press Enter and talk. Do one rehearsal.
5. Browser tab ready on `https://4akhilch-cmd.github.io/hangwatch/` (or `docs/index.html`).
6. Record with Xbox Game Bar (Win+Alt+R) or OBS.

## Shot list

| # | Time | Screen (video_demo.sh step) | Voice-over |
|---|---|---|---|
| 1 | 0:00–0:20 | Split screen (no intro card): left = QNX 8.0 target terminal (`uname -a` + `lens_demo.sh bugs`), right = Hangwatch live dashboard (`hangwatch dashboard --host 192.168.122.50`); within 5 s the mutex cycle pulses red with `stats_lock / cfg_lock` and thread swimlanes lock red | "pidin shows a hex address and an owner thread, one thread at a time. It does not name the lock or prove the cycle. Hangwatch does, live, on the target. This is QNX 8.0 in QEMU built with mkqnximage and SDP 8.0 qcc — two services MsgSend to each other, two threads hit an ABBA mutex deadlock, and a FIFO 60 job starves a 10 ms loop." |
| 2 | 0:20–0:45 | `hangwatch watch` table fills and prints `Incident frozen: incidents/…` with `MANIFEST.sha256` and `kernel.kev` | "Within three seconds Hangwatch confirms both deadlocks and the starved loop, freezes a SHA-256 hash-manifested incident bundle, and triggers tracelogger so the kernel trace is ready for System Profiler." |
| 3 | 0:45–1:05 | On the target: `cat /dev/hangwatch` (JSON with `"kind": "mutex"`, `"sync_obj": "mutex_demo"`), then `slog2info -b hangwatchd` showing `HANG ... confirmed` | "Detection runs on QNX itself. hangwatchd is a read-only procfs resource manager that reads the mutex owner from `/proc/<pid>/as` and maps its offset via `/proc/<pid>/pmap`, dropping unused abilities with `procmgr_ability`." |
| 4 | 1:05–1:25 | Browser: `report.html` wait-for graph, named mutex card (`stats_lock`, `cfg_lock`), exact `file:line` source refs, and QNX 8.0 fix | "The single-file report puts the wait-for graph first, names each mutex from ELF symbols, and cites exact source lines and a QNX 8.0 fix." |
| 5 | 1:25–1:50 | `run_demo.sh fixed`, then `hangwatch verify incident fixed` -> all FIXED, PASS | "Then we verify the fix on the target. The corrected builds run on the same QEMU image, and `hangwatch verify` confirms every critical/high issue is gone with zero regressions." |
| 6 | 1:50–2:10 | `run_demo.sh orphan` -> `Orphaned mutex: control_loop waits for calib_lock, owner tid 3 exited` | "And a hang with no cycle at all: a loader thread exited on an error path still holding `calib_lock`. Cycle searches miss it; Hangwatch checks `owner_alive` and names the lock." |
| 7 | 2:10–2:25 | Predict -> catch -> prove: `hangwatch lint target/src --capture samples/incident_bugs --fixed samples/incident_fixed` -> `PREDICTED by lint at mutex_demo.c:67 -> CONFIRMED live by hangwatchd -> FIXED (verify)` | "Before code even runs on the target, `hangwatch lint` pre-flights four hang patterns and links each source line straight to the live confirmation and verified fix." |
| 8 | 2:25–2:35 | 10 s MCP agent loop: `python scripts/mcp_demo.py` (`analyze` -> `lint` -> patch diff -> `verify PASS`) | "Any MCP coding agent can run the entire diagnose, locate, patch, and verify loop over stdio." |
| 9 | 2:35–2:50 | Detection matrix (`45/45 pass, 0 system false alarms across 118–132 threads`) + browser `app.html` & `live.html` replay | "Forty-five runs on a full QNX 8.0 system: every bug caught, zero false alarms on system threads. Try the live replay or in-browser analyzer with no install. Hangwatch." |

## After recording
- [ ] Under 3:00 (aim for 2:55)
- [ ] QNX 8.0 target visible (shot 2), bugs started live (shot 3), daemon output on the target (shot 5)
- [ ] No API keys, emails or passwords on screen
- [ ] Upload to YouTube as **Public**, title "Hangwatch: catch QNX 8.0 hangs live and prove the fix (QNX Global Hackathon)", with the GitHub repo link in the description
- [ ] Paste the YouTube link into Devpost
