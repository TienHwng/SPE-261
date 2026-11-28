"""
Mecha 2: multiple kernel threads (free-threaded Python 3.13, GIL disabled).

One thread per connection waits d_io with a blocking sleep in its own thread (no cpu slot held),
then submits cpu stage to ThreadPoolExecutor(c): its FIFO queue feeds c parallel cpu units.
"""
from __future__ import annotations
import logging
import socket
import sys
import sysconfig
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Tuple

from common.spec import burn, calibrate, now_ms, reply_line, server_args

logger = logging.getLogger("threads_py313")


def gil_enabled() -> bool:
    """True unless this is a free-threaded build (Py_GIL_DISABLED) running with the GIL off (3.13+)."""
    return not sysconfig.get_config_var("Py_GIL_DISABLED") or getattr(sys, "_is_gil_enabled", lambda: True)()


def cpu_stage(n_burn: int) -> Tuple[float, float]:
    """Runs on one of the c pool threads."""
    t0 = now_ms()
    burn(n_burn)
    return t0, now_ms()


def handle(conn: socket.socket, d_io_ms: float, pool: ThreadPoolExecutor, n_burn: int) -> None:
    """Connection thread: read, blocking I/O wait, CPU stage on the pool, reply, close."""
    try:
        with conn, conn.makefile("rb") as f:
            req_id = f.readline().strip().decode()
            t_recv = now_ms()
            t_io_end = t_recv + d_io_ms
            time.sleep(max(0.0, t_io_end - now_ms()) / 1000.0)
            t_cpu_start, t_cpu_end = pool.submit(cpu_stage, n_burn).result()
            conn.sendall(reply_line(req_id, t_recv, t_io_end, t_cpu_start, t_cpu_end, now_ms()))
    except (OSError, UnicodeDecodeError) as e:
        logger.warning("request failed: %s", e)


def main() -> None:
    args = server_args(__doc__)
    if gil_enabled():
        sys.exit("GIL is enabled: run a free-threaded build, e.g. python3.13t -X gil=0")
    n_burn = calibrate(args.s_cpu_ms)
    logger.info("python %s (GIL off), calibrated burn n=%d for s_cpu=%.1f ms, c=%d",
                sys.version.split()[0], n_burn, args.s_cpu_ms, args.c)
    pool = ThreadPoolExecutor(max_workers=args.c, thread_name_prefix="cpu")
    with socket.create_server((args.host, args.port), backlog=4096) as srv:
        print("READY", flush=True)
        while True:
            conn, _ = srv.accept()
            threading.Thread(target=handle, args=(conn, args.d_io_ms, pool, n_burn), daemon=True).start()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    main()
