"""Run ONE measurement of a real system: start a server, load it, save one CSV.

    uv run python -m real_system.measure_one_run --mechanism loom --num-cores 4 --rate 160 --rep 1

What happens:
1. Start the server of the chosen mechanism, pinned to c physical cores.
2. Pin this process (the load generator) to the last two physical cores.
3. Send the Poisson schedule of evaluation/experiments/workload.py, one connection per request.
4. Write evaluation/results/raw/real/<phase>/<mechanism>_c<c>_lam<lambda>_rep<r>.csv (one row per
   request) and a .json next to it with run info (server CPU time, errors, ...).
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import glob
import json
import os
import socket
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from evaluation.experiments import config
from evaluation.experiments.workload import make_workload
from real_system.load_generator import CSV_REQUEST_COLUMNS, run_load
from real_system.windows_helpers import (count_physical_cores, get_process_cpu_s, logical_cpus_of_cores,
                                         pin_process, use_1ms_timer)

CSV_COLUMNS = ["mechanism", "c", "lambda", "rep"] + CSV_REQUEST_COLUMNS
LOAD_GENERATOR_CORES = 2


@dataclass
class RunSettings:
    mechanism: str
    num_cores: int                       # c, physical cores given to the server
    rate_per_s: float                    # lambda
    rep: int                             # also the seed
    phase: str = "adhoc"
    duration_s: float = config.DURATION_S
    warmup_s: float = config.WARMUP_S
    io_wait_ms: float = config.IO_WAIT_MS
    cpu_mean_ms: float = config.CPU_MEAN_MS
    max_in_system: int = config.MAX_IN_SYSTEM
    num_threads: int = config.NUM_THREADS

    def file_stem(self) -> str:
        return f"{self.mechanism}_c{self.num_cores}_lam{self.rate_per_s:g}_rep{self.rep}"

    def csv_path(self) -> Path:
        return config.REAL_RAW_DIR / self.phase / (self.file_stem() + ".csv")


def find_free_port() -> int:
    # A fresh port per run: the previous server's connections may still sit in
    # TIME_WAIT on its port.
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def normal_python() -> str:
    # Not sys.executable: on Windows the .venv python.exe is only a launcher that
    # starts the real interpreter as a child, so we would pin and time the
    # launcher instead of the server. The servers only need the stdlib.
    return getattr(sys, "_base_executable", sys.executable)


def free_threaded_python() -> str:
    found = subprocess.run(["uv", "python", "find", "3.14t"], capture_output=True, text=True, check=True)
    return found.stdout.strip()


def java_executable() -> str:
    exe = "java.exe" if sys.platform == "win32" else "java"
    found = sorted(glob.glob(str(config.ROOT / "temp" / "jdk" / "jdk-25*" / "bin" / exe)))
    return found[0] if found else "java"


def build_server_command(settings: RunSettings, port: int) -> list[str]:
    common = ["--port", str(port), "--io-wait-ms", str(settings.io_wait_ms),
              "--max-in-system", str(settings.max_in_system)]
    if settings.mechanism == "asyncio":
        return [normal_python(), "-m", "real_system.servers.asyncio_server"] + common
    if settings.mechanism == "threads":
        return [free_threaded_python(), "-m", "real_system.servers.thread_server", *common,
                "--num-threads", str(settings.num_threads)]
    if settings.mechanism == "threads_gil":
        return [normal_python(), "-m", "real_system.servers.thread_server", *common,
                "--num-threads", str(settings.num_threads)]
    if settings.mechanism == "loom":
        c = settings.num_cores
        # maxPoolSize = parallelism stops the JDK from adding extra carriers.
        return [java_executable(), "--enable-native-access=ALL-UNNAMED",
                f"-Djdk.virtualThreadScheduler.parallelism={c}",
                f"-Djdk.virtualThreadScheduler.maxPoolSize={c}",
                str(config.ROOT / "real_system" / "servers" / "LoomServer.java"), *common]
    raise ValueError(f"unknown mechanism {settings.mechanism!r}")


def start_server(command: list[str], logical_cpus: list[int]) -> tuple[subprocess.Popen, str]:
    env = dict(os.environ, PYTHONPATH=str(config.ROOT), PYTHONUNBUFFERED="1")
    server = subprocess.Popen(command, cwd=config.ROOT, env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True)
    # Pin right away; the servers spend their first ~0.5 s starting up and
    # calibrating, so they are pinned before they measure anything.
    pin_process(server._handle if sys.platform == "win32" else server.pid, logical_cpus)
    deadline = time.monotonic() + 60
    while True:
        line = server.stdout.readline()
        if line.startswith("READY"):
            return server, line.strip()
        if not line and server.poll() is not None:
            raise RuntimeError(f"server exited before READY: {server.stdout.read()}")
        if time.monotonic() > deadline:
            server.kill()
            raise RuntimeError("server did not print READY within 60 s")


def stop_server(server: subprocess.Popen) -> None:
    server.kill()
    server.wait()


def write_csv(path: Path, settings: RunSettings, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({"mechanism": settings.mechanism, "c": settings.num_cores,
                             "lambda": settings.rate_per_s, "rep": settings.rep, **row})


def measure_one_run(settings: RunSettings) -> dict:
    physical_cores = count_physical_cores()
    if settings.num_cores + LOAD_GENERATOR_CORES > physical_cores:
        raise RuntimeError(f"c={settings.num_cores} needs {settings.num_cores + LOAD_GENERATOR_CORES} "
                           f"physical cores, this machine has {physical_cores}")
    server_cpus = logical_cpus_of_cores(list(range(settings.num_cores)))
    client_cpus = logical_cpus_of_cores(list(range(physical_cores - LOAD_GENERATOR_CORES, physical_cores)))

    use_1ms_timer()
    pin_process(None, client_cpus)
    schedule = make_workload(settings.rate_per_s, settings.duration_s, settings.cpu_mean_ms, settings.rep)
    port = find_free_port()
    server, banner = start_server(build_server_command(settings, port), server_cpus)

    cpu_samples_s = {}

    def sample_warmup_end():
        cpu_samples_s["warmup_end"] = get_process_cpu_s(server._handle)

    def sample_sending_done():
        cpu_samples_s["sending_done"] = get_process_cpu_s(server._handle)

    try:
        rows, info = asyncio.run(run_load(port, schedule, settings.warmup_s, config.REQUEST_TIMEOUT_S,
                                          sample_warmup_end, sample_sending_done))
    finally:
        stop_server(server)

    csv_path = settings.csv_path()
    write_csv(csv_path, settings, rows)
    run_info = {
        **asdict(settings),
        "banner": banner,
        "server_cpus": server_cpus,
        "client_cpus": client_cpus,
        "server_cpu_s_after_warmup": round(cpu_samples_s.get("sending_done", 0.0)
                                           - cpu_samples_s.get("warmup_end", 0.0), 4),
        **info,
    }
    csv_path.with_suffix(".json").write_text(json.dumps(run_info, indent=1))
    return run_info


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mechanism", choices=config.MECHANISMS, required=True)
    parser.add_argument("--num-cores", type=int, required=True, help="c")
    parser.add_argument("--rate", type=float, required=True, help="lambda in req/s")
    parser.add_argument("--rep", type=int, default=1, help="replication number, also the seed")
    parser.add_argument("--phase", default="adhoc", help="sub-folder of evaluation/results/raw")
    parser.add_argument("--duration-s", type=float, default=config.DURATION_S)
    parser.add_argument("--warmup-s", type=float, default=config.WARMUP_S)
    args = parser.parse_args()
    settings = RunSettings(mechanism=args.mechanism, num_cores=args.num_cores, rate_per_s=args.rate,
                           rep=args.rep, phase=args.phase, duration_s=args.duration_s, warmup_s=args.warmup_s)
    run_info = measure_one_run(settings)
    print(json.dumps(run_info, indent=1))


if __name__ == "__main__":
    main()
