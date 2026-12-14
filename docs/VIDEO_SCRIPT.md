# QNX Lens: demo video script (target 2:40, hard limit < 3:00)

Format: 1920x1080 screen recording of the real thing (no slides except the 5-second title), voice-over recorded live or added after. Public on YouTube, no copyrighted music.
Rule from the hackathon: the video must show the project working on the device it was built for, so shots 3-5 are the QEMU QNX 8.0 target, live.

## Before recording (10 min)
1. In WSL: `./target/rebuild_vm.sh` (image with demos, boots QEMU, IP 192.168.122.50). Confirm `ssh root@192.168.122.50 uname -a` shows `QNX qnxlens 8.0.0`.
2. Terminal font 18 pt, dark theme, window 1920x1080. Close notifications.
3. Two terminal tabs: **A** = SSH session on the QNX target, **B** = host shell in `qnx-lens` with the venv active.
4. Make sure no demo is running yet: in A, `slay -f deadlock_demo hog_demo`.
5. Have the browser ready for `reports/live.html`.
6. Record with OBS (Display Capture) or Xbox Game Bar (Win+Alt+R). Do 1 rehearsal.

## Shot list

| # | Time | Screen | Voice-over |
|---|---|---|---|
| 1 | 0:00-0:12 | Title card: "QNX Lens: see why your real-time system stopped" | "Real-time bugs rarely crash. Threads just stop making progress, and the evidence is buried in pidin and slog2 output." |
| 2 | 0:12-0:25 | Tab A: `uname -a`, `pidin info` | "This is a QNX 8.0 target running in QEMU, built with mkqnximage and the SDP 8.0 toolchain." |
| 3 | 0:25-0:50 | Code editor: `deadlock_demo.c` MsgSend line, then `hog_demo.c` priorities/runmask (2-3 s each) | "We built two realistic bugs with qcc. Two services that each MsgSend to the other before receiving. And a FIFO priority-60 telemetry thread that shares a CPU with a priority-10 sensor loop." |
| 4 | 0:50-1:10 | Tab A: `/system/bin/lens_bugs.sh 3`, then `pidin -F "%a %b %28n %h %p %J %B" \| grep demo` | "We start them on the target. Here is the raw truth: two threads in SEND, a sensor loop stuck in READY, a hog RUNNING. Now imagine finding that among 120 threads." |
| 5 | 1:10-1:40 | Tab B: `qnx-lens analyze --host 192.168.122.50 --html reports/live.html` (terminal report scrolls) | "QNX Lens collects pidin, hogs, slog2 and the buildfiles over SSH and runs QNX-aware rules. Critical: a message-passing deadlock between these two pids. High: sensor_loop starved by telemetry_compress at priority 60, about 950 ms late every second." |
| 6 | 1:40-2:10 | Browser: `reports/live.html`. Hover the wait-for graph (red cycle), scroll to the thread table, then the slog2 timeline | "The dashboard shows the wait-for graph with the cycle in red, the exact threads involved and the deadline misses on a timeline." |
| 7 | 2:10-2:30 | Browser: fix cards / AI explanation panel | "Each finding comes with a fix: serve the channel in a receive thread or use timeouts, and give the control loop a guaranteed budget or lower the hog's priority. An LLM can summarise the root cause; without a key it still works offline." |
| 8 | 2:30-2:40 | Tab B: `qnx-lens analyze samples/healthy --offline` (no serious findings), then the GitHub repo page | "On a healthy system it stays quiet. QNX Lens: from raw QNX output to a fix in seconds. MIT licensed." |

## Checklist after recording
- [ ] Length < 3:00 (aim 2:40)
- [ ] QNX 8.0 target visible (shot 2), bugs triggered live (shot 4), report from the live target (shots 5-6)
- [ ] No API keys, emails or passwords visible on screen
- [ ] Upload to YouTube as **Public**, title "QNX Lens - AI-assisted diagnostics for QNX 8.0 (QNX Global Hackathon)", link the GitHub repo in the description
- [ ] Paste the YouTube link into Devpost
