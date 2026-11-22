"""Wire protocol shared by the three servers and the load generator.

One TCP connection carries exactly one request:

    client -> server   "<req_id> <cpu_us>\\n"
    server -> client   "<req_id> OK <io_start> <io_done> <cpu_start> <cpu_end> <reply>\\n"
                    or "<req_id> REJ\\n"

and then the server closes the connection first (so TIME_WAIT stays on the
server side and the client never runs out of ephemeral ports).

The five numbers after OK are microsecond offsets from the moment the server
read the request. Each process only trusts its own clock: the client rebuilds
the server timestamps from these offsets (see load_generator.py).

LoomServer.java implements the same format by hand; keep the two in sync.
"""
from __future__ import annotations

OK = "OK"
REJ = "REJ"


def format_request(req_id: int, cpu_us: int) -> bytes:
    return f"{req_id} {cpu_us}\n".encode("ascii")


def parse_request(line: bytes) -> tuple[str, int]:
    req_id, cpu_us = line.split()
    return req_id.decode("ascii"), int(cpu_us)


def format_ok(req_id: str, t_recv_ns: int, io_start_ns: int, io_done_ns: int,
              cpu_start_ns: int, cpu_end_ns: int, reply_ns: int) -> bytes:
    offsets_us = [(t - t_recv_ns) // 1000
                  for t in (io_start_ns, io_done_ns, cpu_start_ns, cpu_end_ns, reply_ns)]
    return (req_id + " OK " + " ".join(str(x) for x in offsets_us) + "\n").encode("ascii")


def format_reject(req_id: str) -> bytes:
    return f"{req_id} REJ\n".encode("ascii")


def parse_response(line: bytes) -> tuple[str, str, list[int]]:
    """Return (req_id, status, offsets_us). offsets_us is empty for REJ."""
    parts = line.decode("ascii").split()
    req_id, status = parts[0], parts[1]
    offsets_us = [int(x) for x in parts[2:]]
    if status == OK and len(offsets_us) != 5:
        raise ValueError(f"bad OK response: {line!r}")
    return req_id, status, offsets_us
