# `hangwatch lint` — Static QNX C Hang Predictor

`hangwatch lint` completes the **predict -> catch -> prove** loop by finding the four QNX 8.0 hang patterns directly in C source files before the binary is even flashed to the target.

## Usage

```bash
hangwatch lint target/src/
hangwatch lint target/src/ --define HANGWATCH_FIXED
hangwatch lint target/src/ --capture samples/incident_bugs --fixed samples/incident_fixed
hangwatch lint target/src/ --sarif reports/lint.sarif --json reports/lint.json
```

Exit code is `2` if any `error`-level finding (`HW-L001`, `HW-L002`) is reported, and `0` otherwise.

## Rules

| Rule | Level | Pattern | QNX 8.0 Fix |
| --- | --- | --- | --- |
| **HW-L001** | `error` | **Lock-order inversion (ABBA)**: two functions (or one-level helper calls like `lock_pair(a, b)`) acquire mutexes in opposite order, forming a cycle. | Enforce one global lock acquisition order across all threads. |
| **HW-L002** | `error` | **Return while holding mutex**: a `return` statement is reached while a mutex acquired in that function is still held — orphans the mutex if the thread exits. | Unlock before returning (e.g. shared `goto out;` cleanup) or use `pthread_mutexattr_setrobust()`. |
| **HW-L003** | `warning` | **Send before receive**: a function calls `MsgSend*()` before any `MsgReceive*()` on its own channel with no dedicated receiver thread started via `pthread_create()`. | Serve the channel from a dedicated `MsgReceive()` thread before sending, or bound sends with `TimerTimeout()`. |
| **HW-L004** | `warning` | **Fixed-priority channel**: `ChannelCreate()` flags (after macro expansion) contain `_NTO_CHF_FIXED_PRIORITY`, disabling QNX priority inheritance. | Use `ChannelCreate(0)` so the server inherits its client's priority. |

## Real Bug vs. Fixed Results (`target/src/`)

| Source File | Bug Build (`hangwatch lint`) | Fixed Build (`--define HANGWATCH_FIXED`) | Live Capture Match |
| --- | --- | --- | --- |
| `target/src/mutex_demo.c` | `HW-L001` at line 67 (`cfg_lock` <-> `stats_lock`, lines 54 & 67) | 0 findings | `samples/incident_bugs` (`mutex_deadlock`, seen in 20 scans) |
| `target/src/orphan_demo.c` | `HW-L002` at line 54 (`calib_lock` held on `return NULL`) | 0 findings | `samples/incident_orphan` (`orphaned_mutex`, `calib_lock`) |
| `target/src/deadlock_demo.c` | `HW-L003` at line 133 (`MsgSend` before `MsgReceive`) | 0 findings | `samples/incident_bugs` (`deadlock`, seen in 17 scans) |
| `target/src/inversion_demo.c` | `HW-L004` at line 147 (`CHAN_FLAGS` -> `_NTO_CHF_FIXED_PRIORITY`) | 0 findings | `samples/incident_inversion` (`priority_inversion`) |
| `target/src/hog_demo.c` | 0 findings | 0 findings | Runtime scheduling/CPU rule (`starvation`) |

## Limits

- Heuristic parser (no full C compiler front-end or system header inclusion).
- Evaluates `#ifdef` / `#ifndef` / `#if defined(...)` / `#else` / `#endif` and simple object-like `#define` macros within each file.
- Single translation unit per file (cross-file calls are not resolved); follows one level of helper calls with mutex pointer parameters.
- Does not model runtime-only scheduling issues such as CPU starvation (`hog_demo.c`), which are caught live by `hangwatchd` and `hangwatch watch`.
