"""
Mecha 1: single thread + event loop (Python 3.12, asyncio.start_server); c is always 1.

The I/O wait is an asyncio timer due at t_recv + d_io, so it never blocks other requests,
the CPU stage runs burn() on the loop thread, so ready requests queue FIFO for the single CPU unit.
"""
from __future__ import annotations
import asyncio
import logging
import sys

from common.spec import burn, calibrate, now_ms, reply_line, server_args

logger = logging.getLogger("eventloop_py312")


async def serve(host: str, port: int, d_io_ms: float, n_burn: int) -> None:
    """Accept connections forever; one coroutine per connection, no thread."""

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            req_id = (await reader.readline()).strip().decode()
            t_recv = now_ms()
            t_io_end = t_recv + d_io_ms
            await asyncio.sleep(max(0.0, t_io_end - now_ms()) / 1000.0)   # non-blocking I/O wait
            t_cpu_start = now_ms()
            burn(n_burn)                                                   # holds the only CPU unit
            t_cpu_end = now_ms()
            writer.write(reply_line(req_id, t_recv, t_io_end, t_cpu_start, t_cpu_end, now_ms()))
            await writer.drain()
        except (ConnectionError, UnicodeDecodeError) as e:
            logger.warning("request failed: %s", e)
        finally:
            writer.close()

    server = await asyncio.start_server(handle, host, port, backlog=4096)
    print("READY", flush=True)
    async with server:
        await server.serve_forever()


def main() -> None:
    args = server_args(__doc__)
    if args.c != 1:
        sys.exit("mechanism 1 is single-threaded: --c must be 1")
    n_burn = calibrate(args.s_cpu_ms)
    logger.info("python %s, calibrated burn n=%d for s_cpu=%.1f ms", sys.version.split()[0], n_burn, args.s_cpu_ms)
    asyncio.run(serve(args.host, args.port, args.d_io_ms, n_burn))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    main()
