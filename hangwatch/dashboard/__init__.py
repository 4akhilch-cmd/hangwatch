"""Live SSE dashboard and session recorder for Hangwatch."""

from hangwatch.dashboard.frames import build_frame, frames_from_capture, load_replay_session
from hangwatch.dashboard.record import RecordConfig, record_session
from hangwatch.dashboard.server import (
    DashboardConfig,
    format_sse_event,
    iter_live_frames,
    iter_replay_frames,
    make_handler,
    serve_dashboard,
)

__all__ = [
    "DashboardConfig",
    "RecordConfig",
    "build_frame",
    "format_sse_event",
    "frames_from_capture",
    "iter_live_frames",
    "iter_replay_frames",
    "load_replay_session",
    "make_handler",
    "record_session",
    "serve_dashboard",
]
