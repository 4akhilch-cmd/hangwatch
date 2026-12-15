"""Static IPC hang-prediction rules HW-L003 and HW-L004 for QNX C source files."""

from __future__ import annotations

import re

from hangwatch.lint.model import LintFinding, PreprocessedFile

_CALL_RE = re.compile(r"\b([A-Za-z_]\w*)\s*\(([^()]*)\)")
_CHAN_CREATE_RE = re.compile(r"\bChannelCreate(?:_r)?\s*\(([^)]*)\)")
_MSG_SEND_RE = re.compile(r"\bMsgSend(?:v|nc|vnc|s|vs)?\s*\(")
_MSG_RECV_RE = re.compile(r"\bMsgReceive(?:v|Pulse|Pulsev)?\s*\(")
_PTHREAD_CREATE_RE = re.compile(r"\bpthread_create\s*\(")


def _launched_receiver_exists(pfile: PreprocessedFile) -> bool:
    """Return True if a function containing ``MsgReceive`` is launched via ``pthread_create``."""
    receivers = {
        fn.name
        for fn in pfile.functions
        if any(_MSG_RECV_RE.search(line) for _, line in fn.body_lines)
    }
    if not receivers:
        return False
    starters = {"pthread_create"} | {
        fn.name
        for fn in pfile.functions
        if any(_PTHREAD_CREATE_RE.search(line) for _, line in fn.body_lines)
    }
    for fn in pfile.functions:
        for _, line in fn.body_lines:
            for call in _CALL_RE.finditer(line):
                if call.group(1) in starters and any(
                    re.search(rf"\b{re.escape(r)}\b", call.group(2)) for r in receivers
                ):
                    return True
    return False


def check_send_before_receive(files: list[PreprocessedFile]) -> list[LintFinding]:
    """HW-L003: detect ``MsgSend*()`` called before ``MsgReceive*()`` with no server thread."""
    findings: list[LintFinding] = []
    for pfile in files:
        if _launched_receiver_exists(pfile):
            continue
        for func in pfile.functions:
            has_chan = any(_CHAN_CREATE_RE.search(line) for _, line in func.body_lines)
            first_send = next((ln for ln, s in func.body_lines if _MSG_SEND_RE.search(s)), None)
            first_recv = next((ln for ln, s in func.body_lines if _MSG_RECV_RE.search(s)), None)
            if first_send is None or not (has_chan or first_recv is not None):
                continue
            if first_recv is None or first_send < first_recv:
                findings.append(
                    LintFinding(
                        rule_id="HW-L003",
                        severity="warning",
                        file=func.file,
                        line=first_send,
                        message=(
                            f"Function {func.name}() calls MsgSend() before MsgReceive() with no "
                            "dedicated receiver thread: two peers doing this will IPC-deadlock."
                        ),
                        fix=(
                            "Serve your channel from a dedicated MsgReceive() thread started with "
                            "pthread_create() before calling MsgSend(), or bound the send with "
                            "TimerTimeout(_NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY)."
                        ),
                        symbols=[func.name],
                        function=func.name,
                    )
                )
    return findings


def check_fixed_priority_channel(files: list[PreprocessedFile]) -> list[LintFinding]:
    """HW-L004: detect ``ChannelCreate()`` using ``_NTO_CHF_FIXED_PRIORITY``."""
    findings: list[LintFinding] = []
    for pfile in files:
        for line_no, line in enumerate(pfile.lines, start=1):
            for match in _CHAN_CREATE_RE.finditer(line):
                if "_NTO_CHF_FIXED_PRIORITY" in match.group(1):
                    findings.append(
                        LintFinding(
                            rule_id="HW-L004",
                            severity="warning",
                            file=pfile.file,
                            line=line_no,
                            message=(
                                "ChannelCreate() uses _NTO_CHF_FIXED_PRIORITY: disables priority "
                                "inheritance; a high-priority client can wait behind a "
                                "low-priority server."
                            ),
                            fix=(
                                "Remove _NTO_CHF_FIXED_PRIORITY (use ChannelCreate(0)) so QNX "
                                "8.0 boosts the server thread to its client's priority."
                            ),
                            symbols=["_NTO_CHF_FIXED_PRIORITY"],
                        )
                    )
    return findings
