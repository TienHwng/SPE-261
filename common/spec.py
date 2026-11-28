"""
Experiment contract shared by the real system and the DES model.

Holds the wire protocol, the csv schema, the seed policy, the experiment grid built from experiments/config.json, and the calibrated cpu-work loop used by the py servers.
"""
from __future__ import annotations
import argparse
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterator, List, Tuple

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "experiments" / "config.json"
DATA_DIR = ROOT / "data"
CSV_FIELDS = ("mechanism", "c", "lambda", "rep", "req_id", "t_send", "t_recv_server",
              "t_cpu_start", "t_cpu_end", "t_reply", "t_recv_client", "t_io_end")   # extra column last
_STREAMS = {"arrival": 1, "service": 2, "io": 3, "net": 4}


def now_ms() -> float:
    """Epoch wall-clock time in ms (same clock as Java Instant.now)."""
    return time.time_ns() / 1e6


def reply_line(req_id: str, *stamps: float) -> bytes:
    """Server reply "<req_id> t_recv t_io_end t_cpu_start t_cpu_end t_reply\\n", epoch ms with 3 decimals."""
    return (req_id + "".join(f" {t:.3f}" for t in stamps) + "\n").encode()


def parse_reply(line: bytes) -> Tuple[int, List[float]]:
    rid, *stamps = line.split()
    return int(rid), [float(t) for t in stamps]


def server_args(description: str) -> argparse.Namespace:
    """Common server CLI: --port --d-io-ms --s-cpu-ms --c [--host]."""
    p = argparse.ArgumentParser(description=description)
    for flag, typ in (("--port", int), ("--d-io-ms", float), ("--s-cpu-ms", float), ("--c", int)):
        p.add_argument(flag, type=typ, required=True)
    p.add_argument("--host", default="127.0.0.1")
    return p.parse_args()


def stream_seed(stream: str, rep: int) -> int:
    """Odd, non-zero seed fixed by (stream, rep): one seed per stream, no clock seeds."""
    if rep < 1:
        raise ValueError("rep starts at 1")
    return 2 * (16 * rep + _STREAMS[stream]) + 1


def load_config(path: Path = CONFIG_PATH) -> Dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def mu_per_s(cfg: Dict) -> float:
    """Service rate per CPU unit, mu = 1/E[s]."""
    return 1000.0 / cfg["s_cpu_ms"]


def lam_of(cfg: Dict, c: int, rho_offered: float) -> float:
    """lam = rho_offered * c * mu, so rho_offered = lam/(c mu)."""
    return round(rho_offered * c * mu_per_s(cfg), 6)


@dataclass(frozen=True)
class Cell:
    """One run: study factor `mechanism`, level `c`, workload `lam` (req/s), replication `rep`."""
    mechanism: str
    c: int
    lam: float
    rep: int

    def rho_offered(self, mu: float) -> float:
        return self.lam / (self.c * mu)

    def csv_name(self) -> str:
        return f"{self.mechanism}_c{self.c}_l{self.lam:g}_r{self.rep}.csv"


def grid(cfg: Dict) -> Iterator[Cell]:
    """Full-factorial cells: mechanism x c x rho_offered x rep."""
    for mech, c_levels in cfg["mechanisms"].items():
        for c in c_levels:
            for rho_offered in cfg["rho_offered_levels"]:
                for rep in range(1, cfg["reps"] + 1):
                    yield Cell(mech, c, lam_of(cfg, c, rho_offered), rep)


def burn(n: int) -> int:
    """Fixed CPU work: n LCG steps. No sleep and no clock spin, so CPU contention stays visible."""
    x = 1
    for _ in range(n):
        x = (x * 1103515245 + 12345) & 0x7FFFFFFF
    return x


def calibrate(s_cpu_ms: float, rounds: int = 5) -> int:
    """n so that burn(n) takes about s_cpu_ms on one idle core: grow n (also warms up the core), then median of `rounds` >= 0.2 s timings."""
    n, est = 10_000, []
    while len(est) < rounds:
        t = time.perf_counter(); burn(n); dt = time.perf_counter() - t
        if dt < 0.2:
            n *= 2
        else:
            est.append(dt)
    return max(1, int(n * (s_cpu_ms / 1000.0) / sorted(est)[rounds // 2]))
