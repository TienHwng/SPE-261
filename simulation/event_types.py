"""Event types and LP ids of the server model.

The first three names come from scenarios/coroutine_network_sim.py, so the
model reads as an extension of the instructor's socket/app example.
"""
from __future__ import annotations

from enum import Enum


class ServerEventType(Enum):
    NETWORK_DATA = "NETWORK_DATA"  # client -> socket: a request arrives
    APP_DATA = "APP_DATA"          # socket -> app (thread pool or I/O wait)
    APP_ACK = "APP_ACK"            # app -> socket: the request is finished
    CPU_WORK = "CPU_WORK"          # socket or I/O wait -> CPU: payload is (stage, record)
    REPLY = "REPLY"                # socket -> client: OK or REJ
    RESULT = "RESULT"              # client -> collector: all timestamps of one request


CLIENT_LP_ID = 1
SOCKET_LP_ID = 2
THREAD_POOL_LP_ID = 3
IO_WAIT_LP_ID = 4
CPU_LP_ID = 5
COLLECTOR_LP_ID = 6
