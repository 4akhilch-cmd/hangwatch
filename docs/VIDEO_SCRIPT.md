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
| 1 | 0:00–0:08 | Title card: "Hangwatch: catch QNX hangs live, prove the fix" | "Real-time systems rarely crash. They hang: threads wait on each other forever, and the system still looks alive." |
| 2 | 0:08–0:20 | Step 1: `uname -a` on the target → `QNX ... 8.0.0 ... x86_64` | "This is QNX 8.0 running in QEMU, built with mkqnximage and the SDP 8.0 qcc toolchain." |
| 3 | 0:20–0:40 | Step 2: start `hangwatch watch` in the right pane; step 3: start the three bugs on the target | "On the left, the target. On the right, Hangwatch watching it over SSH. I start three real bugs: two services that MsgSend to each other, two threads that lock two mutexes in opposite order, and a FIFO 60 job sharing a CPU with a 10-millisecond control loop." |
| 4 | 0:40–1:05 | The watch table fills: IPC deadlock, mutex deadlock, starvation, then "Incident frozen: incidents/…" | "Within three seconds Hangwatch confirms both deadlocks and the starved loop, and freezes an incident bundle: every snapshot, the logs and a SHA-256 manifest, so the evidence survives the reboot." |
| 5 | 1:05–1:25 | Step 4: on the target `cat /dev/hangwatch` (JSON with `"kind": "mutex"`), then `slog2info -b hangwatchd` showing `HANG ... confirmed` | "The detection runs on QNX itself. hangwatchd is a resource manager. It reads every thread's state through procfs, reads the owner of each mutex straight out of the stuck process, and finds the cycles. pidin only tells you 'MUTEX'; hangwatchd tells you who holds it." |
| 6 | 1:25–1:45 | Browser: the frozen `report.html` / live Pages report. Graph first, then the mutex card with the fix, then the incident summary | "The report puts the wait-for graph first, names each mutex, and gives every finding its evidence and a QNX 8.0 fix." |
| 7 | 1:45–2:10 | Step 5: `run_demo.sh fixed`, then `hangwatch verify incident fixed` → all FIXED, PASS | "Then we prove the fix. The same programs, rebuilt with the fixes, run on the same target. Hangwatch verify: both deadlocks and the starvation fixed, nothing new. In CI, `hangwatch check` fails the build if a hang comes back." |
| 8 | 2:10–2:30 | Step 7: `run_demo.sh orphan`, `pidin` shows `control_loop MUTEX ... -03`, then analyze → "Orphaned mutex: control_loop waits for calib_lock, owner tid 3 exited" | "And a hang with no cycle at all. A loader thread returned on an error path still holding calib_lock. A cycle search finds nothing. Hangwatch reads the owner from the mutex, sees that thread is gone, and names the lock from the program's symbols." |
| 9 | 2:30–2:40 | Step 8: the detection matrix table | "Forty-five fresh runs on the target: every bug caught, every fixed run clean." |
| 10 | 2:40–2:55 | Browser: Pages `app.html`, pick `incident_bugs`, the report renders in the page; then the README with the Codespaces badge | "Try it now with no QNX: the real engine runs in your browser, even on your own pidin output. Hangwatch." |

## After recording
- [ ] Under 3:00 (aim for 2:55)
- [ ] QNX 8.0 target visible (shot 2), bugs started live (shot 3), daemon output on the target (shot 5)
- [ ] No API keys, emails or passwords on screen
- [ ] Upload to YouTube as **Public**, title "Hangwatch: catch QNX 8.0 hangs live and prove the fix (QNX Global Hackathon)", with the GitHub repo link in the description
- [ ] Paste the YouTube link into Devpost
