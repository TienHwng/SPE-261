"""Mechanism 1: a single-thread event loop (Python asyncio).

Every connection is a coroutine on one loop. The 100 ms I/O wait is an
`await asyncio.sleep`, which hands the loop to other requests. The CPU work
runs on the loop itself, so while one request computes, nobody else moves:
the loop is the single CPU server (c = 1) no matter how many cores we pin.

    uv run python -m real_system.servers.asyncio_server --port 9100
"""
from __future__ import annotations

import argparse
import asyncio
import time

from real_system import protocol
from real_system.cpu_work import CpuBurner
from real_system.windows_helpers import use_1ms_timer


class AsyncioServer:
    def __init__(self, io_wait_ms: float, max_in_system: int, burner: CpuBurner):
        self.io_wait_ms = io_wait_ms
        self.max_in_system = max_in_system  # K
        self.burner = burner
        self.in_system = 0

    async def handle_connection(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            line = await reader.readline()
            t_recv = time.perf_counter_ns()
            req_id, cpu_us = protocol.parse_request(line)

            if self.in_system >= self.max_in_system:
                writer.write(protocol.format_reject(req_id))
            else:
                self.in_system += 1
                io_start = time.perf_counter_ns()
                await asyncio.sleep(self.io_wait_ms / 1000)
                # We report the nominal end of the wait, not when the loop got
                # back to us: the gap until cpu_start is time spent queueing for
                # the loop, which is the waiting time of this mechanism.
                io_done = io_start + int(self.io_wait_ms * 1e6)
                cpu_start = time.perf_counter_ns()
                self.burner.burn_us(cpu_us)  # blocks the loop on purpose
                cpu_end = time.perf_counter_ns()
                self.in_system -= 1
                reply = time.perf_counter_ns()
                writer.write(protocol.format_ok(req_id, t_recv, io_start, io_done, cpu_start, cpu_end, reply))
            await writer.drain()
        except (ConnectionError, ValueError):
            pass
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except ConnectionError:
                pass


async def serve(port: int, server: AsyncioServer) -> None:
    listener = await asyncio.start_server(server.handle_connection, "127.0.0.1", port, backlog=1024)
    print(f"READY asyncio port={port} iterations_per_us={server.burner.iterations_per_us:.3f}", flush=True)
    async with listener:
        await listener.serve_forever()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=9100)
    parser.add_argument("--io-wait-ms", type=float, default=100.0)
    parser.add_argument("--max-in-system", type=int, default=200)
    args = parser.parse_args()

    use_1ms_timer()
    server = AsyncioServer(args.io_wait_ms, args.max_in_system, CpuBurner())
    with asyncio.Runner() as runner:
        runner.run(serve(args.port, server))


if __name__ == "__main__":
    main()
