"""Mechanism 2: a pool of T kernel threads.

The main thread accepts a connection, reads the request and hands it to a
ThreadPoolExecutor. A worker thread then does the whole request: the 100 ms
I/O wait is a blocking `time.sleep`, so the thread is held while it waits,
and the CPU work runs on that thread.

Run it on free-threaded Python 3.14t for real parallelism (mechanism 2), or on
normal Python 3.14 as the GIL control case (2'):

    & (uv python find 3.14t) -m real_system.servers.thread_server --port 9100 --num-threads 16
"""
from __future__ import annotations

import argparse
import socket
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from real_system import protocol
from real_system.cpu_work import CpuBurner
from real_system.windows_helpers import use_1ms_timer


def read_line(conn: socket.socket) -> bytes:
    data = b""
    while not data.endswith(b"\n"):
        chunk = conn.recv(256)
        if not chunk:
            break
        data += chunk
    return data


def close_connection(conn: socket.socket) -> None:
    try:
        conn.close()
    except OSError:
        pass


class ThreadServer:
    def __init__(self, io_wait_ms: float, max_in_system: int, num_threads: int, burner: CpuBurner):
        self.io_wait_ms = io_wait_ms
        self.max_in_system = max_in_system  # K
        self.num_threads = num_threads  # T
        self.burner = burner
        self.in_system = 0
        # Needed for real on 3.14t: without the GIL, += on a shared int is a race.
        self.lock = threading.Lock()
        self.pool = ThreadPoolExecutor(max_workers=num_threads)

    def try_admit(self) -> bool:
        with self.lock:
            if self.in_system >= self.max_in_system:
                return False
            self.in_system += 1
            return True

    def leave(self) -> None:
        with self.lock:
            self.in_system -= 1

    def accept_forever(self, listener: socket.socket) -> None:
        while True:
            conn, _ = listener.accept()
            conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            try:
                line = read_line(conn)
                t_recv = time.perf_counter_ns()
                req_id, cpu_us = protocol.parse_request(line)
            except (OSError, ValueError):
                close_connection(conn)
                continue

            if not self.try_admit():
                try:
                    conn.sendall(protocol.format_reject(req_id))
                except OSError:
                    pass
                close_connection(conn)
                continue
            # If all T threads are busy the request waits in the executor's
            # queue; that wait shows up as io_start - t_recv.
            self.pool.submit(self.handle_request, conn, req_id, cpu_us, t_recv)

    def handle_request(self, conn: socket.socket, req_id: str, cpu_us: int, t_recv: int) -> None:
        try:
            io_start = time.perf_counter_ns()
            time.sleep(self.io_wait_ms / 1000)  # holds this thread for the whole wait
            io_done = io_start + int(self.io_wait_ms * 1e6)
            cpu_start = time.perf_counter_ns()
            self.burner.burn_us(cpu_us)
            cpu_end = time.perf_counter_ns()
            self.leave()
            reply = time.perf_counter_ns()
            conn.sendall(protocol.format_ok(req_id, t_recv, io_start, io_done, cpu_start, cpu_end, reply))
        except OSError:
            pass
        finally:
            close_connection(conn)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=9100)
    parser.add_argument("--io-wait-ms", type=float, default=100.0)
    parser.add_argument("--max-in-system", type=int, default=200)
    parser.add_argument("--num-threads", type=int, default=16)
    args = parser.parse_args()

    use_1ms_timer()
    server = ThreadServer(args.io_wait_ms, args.max_in_system, args.num_threads, CpuBurner())
    gil_enabled = sys._is_gil_enabled() if hasattr(sys, "_is_gil_enabled") else True
    listener = socket.create_server(("127.0.0.1", args.port), backlog=1024)
    print(f"READY threads port={args.port} iterations_per_us={server.burner.iterations_per_us:.3f} "
          f"threads={args.num_threads} gil={gil_enabled}", flush=True)
    server.accept_forever(listener)


if __name__ == "__main__":
    main()
