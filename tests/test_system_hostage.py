"""Hostage on a real QNX 8.0 system driver (devc-ser8250 stopped with SIGSTOP)."""

from pathlib import Path

from hangwatch.collect import load_snapshot
from hangwatch.rules.hostage import check_hostage

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "incident_system_hostage"
SERIAL_DRIVER_PID = 49157


def test_stopped_driver_with_interrupt_threads_is_a_hostage_server() -> None:
    findings = check_hostage(load_snapshot(SAMPLE))
    servers = {f.pids[0] for f in findings}
    clients = {f.pids[1] for f in findings}
    assert servers == {SERIAL_DRIVER_PID}
    assert len(clients) == len(findings) >= 1
    assert all("devc-ser8250" in f.title for f in findings)
