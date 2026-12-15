"""Live QNX session recorder (``hangwatch record``) reusing ``watch.py`` SSH polling."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from hangwatch.collect import REMOTE_COMMANDS, SshClientProtocol, SshTarget
from hangwatch.dashboard.frames import build_frame
from hangwatch.watch import (
    _DAEMON_CMD,
    _WATCH_HOGS_CMD,
    _build_poll_snapshot,
    _exec_text,
    _open_ssh,
)


@dataclass(frozen=True)
class RecordConfig:
    """Configuration for ``hangwatch record``."""

    target: SshTarget
    seconds: int
    out_dir: Path
    interval: float = 1.0


def record_session(
    cfg: RecordConfig,
    client: SshClientProtocol | None = None,
) -> Path:
    """Poll a live QNX target and write ``session.json`` + ``frames/NNNN.json``."""
    frames_dir = cfg.out_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    ssh = _open_ssh(cfg.target, client=client)
    started_at = datetime.now(tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    source = f"{cfg.target.user}@{cfg.target.host}"
    count = max(1, int(cfg.seconds / max(cfg.interval, 0.1)))
    hogs_text = ""
    start = time.monotonic()
    try:
        for idx in range(1, count + 1):
            pidin_text = _exec_text(ssh, REMOTE_COMMANDS["pidin.txt"])
            daemon_json = _exec_text(ssh, _DAEMON_CMD)
            if idx == 1 or idx % 5 == 0:
                hogs_text = _exec_text(ssh, _WATCH_HOGS_CMD)
            snap = _build_poll_snapshot(source, pidin_text, daemon_json, hogs_text)
            elapsed = (idx - 1) * cfg.interval if client else time.monotonic() - start
            frame = build_frame(snap, scan=idx, t=round(elapsed, 2))
            (frames_dir / f"{idx:04d}.json").write_text(
                json.dumps(frame, indent=2), encoding="utf-8"
            )
            if idx < count and client is None:
                time.sleep(cfg.interval)
    finally:
        ssh.close()
    session_meta = {
        "started_at": started_at,
        "target": source,
        "interval_s": cfg.interval,
        "frame_count": count,
    }
    (cfg.out_dir / "session.json").write_text(json.dumps(session_meta, indent=2), encoding="utf-8")
    return cfg.out_dir
