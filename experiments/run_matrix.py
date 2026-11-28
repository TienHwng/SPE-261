"""
Run the experiment grid, real or simulated: same grid(), same csv schema, same seeds.

Real mode starts a fresh server per cell, waits for READY, runs the client (warm-up + measurement + drain), stops the server.
"""
from __future__ import annotations
import argparse
import logging
import math
import subprocess
from pathlib import Path
from typing import Dict, List

from common.records import max_overlap, read_csv
from common.spec import CONFIG_PATH, DATA_DIR, ROOT, Cell, grid, load_config

logger = logging.getLogger("run_matrix")
SERVER_START_S = 8.0     # interpreter/JVM start + calibration, used by the time estimate only
SIM_JOBS_PER_S = 8000.0  # simulator speed, estimate only, set by hand; this machine runs 1 150-1 270 jobs/s


def server_cmd(cell: Cell, cfg: Dict) -> List[str]:
    args = ["--port", str(cfg["port"]), "--d-io-ms", str(cfg["d_io_ms"]), "--s-cpu-ms", str(cfg["s_cpu_ms"]),
            "--c", str(cell.c)]
    vt = "-Djdk.virtualThreadScheduler."
    return {"eventloop_py312": [cfg["python312"], "-m", "servers.eventloop_py312.server"],
            "threads_py313": [cfg["python313t"], "-X", "gil=0", "-m", "servers.threads_py313.server"],
            "virtual_java21": [cfg["java"], f"{vt}parallelism={cell.c}", f"{vt}maxPoolSize={cell.c}",
                               "servers/virtual_java21/Server.java"]}[cell.mechanism] + args


def client_cmd(cell: Cell, cfg: Dict, out: Path) -> List[str]:
    pin = ["taskset", "-c", str(cfg["client_cpu"])] if cfg.get("client_cpu") is not None else []
    return pin + [cfg["python_client"], "-m", "client.loadgen", "--mechanism", cell.mechanism, "--c", str(cell.c),
                  "--lam", f"{cell.lam:g}", "--rep", str(cell.rep), "--host", cfg["host"], "--port", str(cfg["port"]),
                  "--warmup-s", str(cfg["warmup_s"]), "--duration-s", str(cfg["duration_s"]),
                  "--drain-s", str(cfg["drain_s"]), "--out", str(out)]


def run_real_cell(cell: Cell, cfg: Dict, out: Path) -> None:
    """Fresh server per cell; its stderr (calibration value, errors) goes to <out dir>/logs/."""
    log_path = out.parent / "logs" / (out.stem + ".server.log")
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "w") as log, subprocess.Popen(server_cmd(cell, cfg), cwd=ROOT, stdout=subprocess.PIPE,
                                                       stderr=log, text=True) as srv:
        try:
            if not any(line.strip() == "READY" for line in srv.stdout):
                raise RuntimeError(f"server exited before READY, see {log_path}")
            subprocess.run(client_cmd(cell, cfg, out), cwd=ROOT, check=True)
        finally:
            srv.terminate()
            srv.wait(timeout=10)


def sanity(path: Path, cfg: Dict) -> Dict[str, float]:
    """
    S4/S5 anti-bugging on one real run: stamps in order (0.002 ms rounding slack), nothing
    lost, s close to the calibrated s_cpu, at most c CPU stages at once (sweep O(n log n)), and the
    capacity c/E[s] that follows (Jain p.129-130: c must really be c CPU units).
    """
    rows = list(read_csv(path))
    ok = [r for r in rows if not math.isnan(r.t_recv_client)]
    stamps = lambda r: (r.t_send, r.t_recv_server, r.t_io_end, r.t_cpu_start, r.t_cpu_end, r.t_reply, r.t_recv_client)
    disorder = sum(any(b < a - 0.002 for a, b in zip(stamps(r), stamps(r)[1:])) for r in ok)
    s_mean = sum(r.t_cpu_end - r.t_cpu_start for r in ok) / max(1, len(ok))
    c = rows[0].c if rows else 0
    out = {"lost": len(rows) - len(ok), "disorder": disorder, "s_mean": s_mean,
           "max_cpu_overlap": max_overlap((r.t_cpu_start, r.t_cpu_end) for r in ok),
           "capacity_per_s": c * 1000.0 / s_mean if s_mean else float("nan")}
    bad = out["lost"] or disorder or out["max_cpu_overlap"] > c or abs(s_mean / cfg["s_cpu_ms"] - 1) > 0.1
    (logger.warning if bad else logger.info)("sanity %s: %s", path.name, out)
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode", choices=("real", "sim"), required=True)
    p.add_argument("--only", nargs="*", help="mechanisms to run")
    p.add_argument("--c", type=int, nargs="*")
    p.add_argument("--rho-offered", type=float, nargs="*")
    p.add_argument("--reps", type=int)
    p.add_argument("--force", action="store_true", help="overwrite existing CSVs")
    p.add_argument("--estimate", action="store_true", help="print the time estimate and exit")
    p.add_argument("--config", type=Path, default=CONFIG_PATH)
    p.add_argument("--data", type=Path, default=DATA_DIR, help="output root (pilot/smoke runs)")
    a = p.parse_args()
    logging.getLogger("bkitevsim").setLevel(logging.ERROR)   # framework logs a false WARNING at normal end
    cfg = load_config(a.config)
    cfg["reps"] = a.reps or cfg["reps"]
    if a.rho_offered:
        cfg["rho_offered_levels"] = a.rho_offered
    out_dir = a.data / a.mode
    cells = [x for x in grid(cfg) if (not a.only or x.mechanism in a.only) and x.c in (a.c or cfg["c_default"])
             and (a.force or not (out_dir / x.csv_name()).exists())]
    run_s = cfg["warmup_s"] + cfg["duration_s"]
    est = sum(SERVER_START_S + run_s + 1 if a.mode == "real" else x.lam * run_s / SIM_JOBS_PER_S for x in cells)
    print(f"{len(cells)} cells to run in {a.mode} mode, estimated {est / 3600:.2f} h ({est / 60:.0f} min)", flush=True)
    for c in sorted({x.c for x in cells if x.c + 1 > cfg["physical_cores"]}):
        logger.warning("c=%d needs %d cores (server + client), machine has %d physical: hardware limit, results flagged",
                       c, c + 1, cfg["physical_cores"])
    if a.estimate:
        return
    for i, cell in enumerate(cells, 1):
        logger.info("[%d/%d] %s", i, len(cells), cell.csv_name())
        if a.mode == "sim":
            from scenarios.request_server_sim import simulate_cell
            simulate_cell(cell, cfg, out_dir)
        else:
            run_real_cell(cell, cfg, out_dir / cell.csv_name())
            sanity(out_dir / cell.csv_name(), cfg)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    main()
