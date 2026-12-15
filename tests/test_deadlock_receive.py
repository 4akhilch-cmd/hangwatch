"""A SEND to a process that has a thread in MsgReceive() is not a deadlock edge."""

from __future__ import annotations

from hangwatch.model import Thread
from hangwatch.rules.deadlock import build_wait_for_graph


def _t(pid: int, tid: int, state: str, blocked: int | None = None) -> Thread:
    return Thread(
        pid=pid,
        tid=tid,
        process_name="svc",
        thread_name=f"t{tid}",
        prio=10,
        policy="r",
        state=state,
        blocked_raw=str(blocked or ""),
        blocked_int=blocked,
        raw_line="",
    )


def test_send_to_receiving_process_is_ignored() -> None:
    threads = [
        _t(100, 1, "SEND", 200),
        _t(200, 1, "SEND", 100),
        _t(200, 2, "RECEIVE", 1),
    ]
    assert build_wait_for_graph(threads) == {200: {100}}


def test_mutual_send_without_receivers_is_a_cycle() -> None:
    threads = [_t(100, 1, "SEND", 200), _t(200, 1, "SEND", 100)]
    assert build_wait_for_graph(threads) == {100: {200}, 200: {100}}
