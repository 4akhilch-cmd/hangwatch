# MCP Agent Loop: Diagnose, Locate, Patch, and Verify a QNX 8.0 Hang

Any MCP-compatible coding agent (Claude Code, GitHub Copilot, Cursor, Gemini CLI) can attach to `hangwatch mcp` over stdio and run the full hang-debugging loop on a QNX 8.0 project. Rather than stopping at build commands, Hangwatch's MCP server explains live hangs with ELF-resolved mutex names, pinpoints the exact C source line via `lint`, and verifies the fix with `verify`.

## Real Transcript (`python scripts/mcp_demo.py`)

```text
1. initialize -> hangwatch v0.1.0
2. tools/list -> snapshot, analyze, explain, verify, lint, doctor
3. analyze(samples/incident_bugs) -> 2 deadlocks (1 IPC, 1 mutex) and 1 starved control thread.
   mutex finding: Mutex deadlock: mutex_demo:config_writer(729109:2) <-> mutex_demo:stats_reporter(729109:3)
   fix: Enforce a strict global lock acquisition order: take cfg_lock before stats_lock in both threads (or use pthread_mutex_trylock() / pthread_mutex_timedlock() with backoff).
4. lint(target/src/mutex_demo.c) -> HW-L001 at line 67: Lock-order inversion between cfg_lock and stats_lock: cfg_lock -> stats_lock at target/src/mutex_demo.c:54 (config_writer) vs stats_lock -> cfg_lock at target/src/mutex_demo.c:67 (stats_reporter).
5. patch (target/src/mutex_demo.c):
--- target/src/mutex_demo.c (bug, line 67)
+++ target/src/mutex_demo.c (-DHANGWATCH_FIXED, line 65)
-    lock_pair(&stats_lock, &cfg_lock);   /* BUG: reverse order -> ABBA deadlock */
+    lock_pair(&cfg_lock, &stats_lock);   /* FIX: same global lock order */
6. verify(incident_bugs -> incident_fixed) -> PASS (fixed: deadlock, mutex_deadlock, starvation, cpu_hog, log_anomaly)
```

Reproduce locally (offline, no QNX target required):

```bash
python scripts/mcp_demo.py
```
