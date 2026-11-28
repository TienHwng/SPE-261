"""
Report from data/real and data/sim (ms, req/s) 
"""
from __future__ import annotations
import argparse
import itertools
import logging
import math
import re
import statistics
import textwrap
from collections import defaultdict
from pathlib import Path
from statistics import NormalDist
from typing import Dict, List, Tuple

from analysis.stats import ci_diff_unpaired, ci_mean, f_crit, factorial, initial_data_deletion
from analysis.theory import reference
from common.records import quantile, read_csv, summarize
from common.spec import CONFIG_PATH, DATA_DIR, load_config, mu_per_s

logger = logging.getLogger("compare")
Key = Tuple[str, int, float]
METRICS = ("throughput", "r_server_mean", "r_server_p95", "r_client_mean", "w_mean", "s_mean", "utilization")
VALIDATE = ("throughput", "r_server_mean", "r_server_p95", "r_client_mean")  
PASS_REL = 0.10   
COLORS = {"eventloop_py312": "#2a78d6", "threads_py313": "#eb6834", "virtual_java21": "#1baf7a"}
OFFSET = {"eventloop_py312": -0.008, "threads_py313": 0.0, "virtual_java21": 0.008}   # x shift: error bars apart
SIM_SHIFT = 0.003   
PLOTS = {  
    "r_server_mean": ("r_vs_rho.png", "mean r_server (ms)", "r"),
    "r_client_mean": ("r_client_vs_rho.png", "mean r_client (ms)", "r"),
    "r_server_p95": ("r_p95_vs_rho.png", "p95 r_server (ms)", None),
    "w_mean": ("w_vs_rho.png", "mean w, wait for the CPU (ms)", "w"),
    "s_mean": ("s_vs_rho.png", "mean s, CPU time per request (ms)", "s"),
    "throughput": ("throughput_vs_rho.png", "throughput (req/s)", "x"),
    "utilization": ("utilization_vs_rho.png", "utilization per CPU server", "u"),
}
REF_LABEL = {"r": "d_io + M/D/1 (c = 1)", "w": "M/D/1 w (c = 1)", "s": "s = s_cpu",
             "x": "X = lam (no loss)", "u": "U = rho_offered"}
REF_COLOR, BAND_COLOR = "#898781", "#e4e2dc"
PAIR_COLORS = ("#eda100", "#e87ba4", "#6250d6")   
PAIR_MARKERS = ("o", "s", "^")
COMPARE = ("r_server_mean", "r_client_mean", "throughput")
VALIDATION_PLOT, MECHANISM_PLOT = "validation_rel_err.png", "mechanism_diff.png"
FACTOR_PLOTS, RESIDUAL_PLOT = ("factors_c1.png", "factors_c124.png"), "residuals.png"
F_LEVEL = 0.95      # F-test at the same 95 % as every CI of the report
NOTE_COLOR = "#52514e"
KNEE_TOL = 0.02     
PRECISION = 0.10    
LAG_LINE = re.compile(r"schedule lag mean=([\d.]+) ms max=([\d.]+) ms")


def parse_name(path: Path) -> Tuple[Key, int]:
    mech, c, lam, rep = path.stem.rsplit("_", 3)
    return (mech, int(c[1:]), float(lam[1:])), int(rep[1:])


def load(folder: Path, cfg: Dict) -> Dict[Key, List[Dict]]:
    """Summaries of every run file, grouped by cell (one entry per replication)."""
    groups = defaultdict(list)
    for path in sorted(folder.glob("*_r*.csv")):
        groups[parse_name(path)[0]].append(summarize(read_csv(path), cfg["warmup_s"] * 1e3, cfg["duration_s"] * 1e3))
    return groups


def fmt(ci: Tuple[float, float]) -> str:
    return f"{ci[0]:.2f} ± {ci[1]:.2f}" if not math.isnan(ci[1]) else f"{ci[0]:.2f}"


def table(header: List[str], rows: List[List[str]]) -> str:
    return "\n".join(["| " + " | ".join(header) + " |", "|" + "---|" * len(header)] +
                     ["| " + " | ".join(map(str, r)) + " |" for r in rows])


def summary_table(name: str, groups: Dict[Key, List[Dict]], cfg: Dict) -> str:
    """
    (a) mean ± CI half width per metric. theory r = d_io + M/D/1 for c = 1; for c > 1
    d_io + M/M/c (Erlang C), an approximation only, never a PASS criterion.
    """
    mu, rows = mu_per_s(cfg), []
    for (mech, c, lam), runs in sorted(groups.items()):
        ref = reference(lam / 1e3, mu / 1e3, c, cfg["d_io_ms"], deterministic_service=c == 1)
        flag = " ⚠hw" if c + 1 > cfg["physical_cores"] else ""
        rows.append([mech, f"{c}{flag}", f"{lam:g}", f"{lam / (c * mu):.2f}", len(runs)] +
                    [fmt(ci_mean([r[m] for r in runs])) for m in METRICS] +
                    [f"{ref['r']:.2f} ({'M/D/1' if c == 1 else 'M/M/c approx.'})"])
    note = ("\n\ntheory r: M/D/1 for c = 1; for c > 1 M/M/c is an approximation that does not hold for "
            "deterministic service. ⚠hw: c + 1 > physical cores, hardware limit, not validation evidence.")
    return f"## (a) {name}\n\n" + table(["mechanism", "c", "lam", "rho_offered", "m", *METRICS, "theory r"], rows) + note


def check(a: List[float], b: List[float]) -> Tuple[float, Tuple[float, float], Tuple[float, float], bool]:
    """One metric of one cell, real a vs sim b: real mean, sim mean ± CI, CI of real - sim, pass rule PASS_REL."""
    (ra, _), (sb, hb) = ci_mean(a), ci_mean(b)
    return ra, (sb, hb), ci_diff_unpaired(a, b), abs(ra - sb) <= hb or abs(sb - ra) <= PASS_REL * abs(ra)


def validation_table(real: Dict, sim: Dict) -> str:
    """(b) relative error (sim - real)/real, CI of real - sim (Jain §13.4), pass rule PASS_REL."""
    rows, failed = [], []
    for key in sorted(set(real) & set(sim)):
        for m in VALIDATE:
            ra, (sb, hb), (d, hd), ok = check([r[m] for r in real[key]], [r[m] for r in sim[key]])
            rows.append([*key, m, f"{ra:.2f}", fmt((sb, hb)), f"{(sb - ra) / ra:+.1%}", fmt((d, hd)), "PASS" if ok else "FAIL"])
            failed += [] if ok else [f"{key} {m}"]
    note = "\n\nFAIL: " + ", ".join(failed) if failed else "\n\nAll cases pass."
    return "## (b) Validation sim vs real\n\n" + table(
        ["mechanism", "c", "lam", "metric", "real", "sim (95% CI)", "rel. err", "real − sim (95% CI)", "result"], rows) + note


def mechanism_table(real: Dict) -> str:
    """(c) every mechanism pair at the same (c, lam); 0 outside the CI means a significant difference."""
    rows = []
    for (c, lam), keys in itertools.groupby(sorted(real, key=lambda k: (k[1], k[2], k[0])), key=lambda k: (k[1], k[2])):
        for ka, kb in itertools.combinations(list(keys), 2):
            for m in COMPARE:
                d, h = ci_diff_unpaired([r[m] for r in real[ka]], [r[m] for r in real[kb]])
                rows.append([c, f"{lam:g}", f"{ka[0]} − {kb[0]}", m, fmt((d, h)), "yes" if abs(d) > h else "no"])
    return "## (c) Mechanism comparison (real)\n\n" + table(["c", "lam", "pair", "metric", "difference (95% CI)", "significant"], rows)


def figures_section() -> str:
    """(d) the figures, embedded in report.md next to the tables they draw."""
    items = [(f"{metric} vs rho_offered", name) for metric, (name, _, _) in PLOTS.items()] + [
        ("(b) as a figure: relative error sim vs real", VALIDATION_PLOT),
        ("(c) as a figure: difference between mechanisms (real)", MECHANISM_PLOT)]
    return "## (d) Figures\n\n" + "\n\n".join(f"### {title}\n\n![{title}]({name})" for title, name in items)


def pyplot():
    """matplotlib.pyplot on the Agg backend, or None when matplotlib is missing."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        return plt
    except ImportError:
        logger.warning("matplotlib missing: plots skipped")
        return None


def save(plt, fig, handles: List, path: Path, note: str = "") -> None:
    """One legend for the whole figure, under the plots; an optional note (one or more lines) under the legend."""
    h = fig.get_figheight()
    note_in = 0.16 * (note.count("\n") + 1) + 0.08 if note else 0.0
    if note:
        fig.text(0.5, 0.04 / h, note, ha="center", va="bottom", fontsize=7, color=NOTE_COLOR)
    fig.legend(handles=handles, loc="lower center", ncol=min(len(handles), 7), fontsize=7, frameon=False,
               **({"bbox_to_anchor": (0.5, note_in / h)} if note else {}))
    fig.tight_layout(rect=(0, (note_in + 0.24 * math.ceil(len(handles) / 7)) / h, 1, 1))
    fig.savefig(path, dpi=150)
    plt.close(fig)


def mechanism_handles() -> List:
    from matplotlib.lines import Line2D
    return [Line2D([], [], color=col, lw=1, marker="o", ms=3, label=mech) for mech, col in COLORS.items()]


def reference_curve(kind: str, c: int, cfg: Dict) -> List[Tuple[float, float]]:
    """
    (rho_offered, value) of the reference line: d_io + M/D/1 r and M/D/1 w for c = 1 only (no formula for
    c > 1 with constant service); s = s_cpu, X = lam and U = X s / c = rho_offered for every c.
    """
    mu, rhos = mu_per_s(cfg), [x / 100 for x in range(5, 95)]
    if kind in ("r", "w"):
        return [(x, reference(x * mu / 1e3, mu / 1e3, 1, cfg["d_io_ms"], True)[kind]) for x in rhos] if c == 1 else []
    law = {"s": lambda x: cfg["s_cpu_ms"], "x": lambda x: x * c * mu, "u": lambda x: x}
    return [(x, law[kind](x)) for x in rhos]


def plot(plt, real: Dict, sim: Dict, cfg: Dict, out: Path, metric: str) -> None:
    """
    (d) small multiples, one per c, one y axis: mean metric ± 95 % CI vs rho_offered.
    Color = mechanism, solid = real, dashed = sim, dotted = reference; one legend for the whole figure.
    """
    from matplotlib.lines import Line2D
    name, ylabel, ref = PLOTS[metric]
    mu, cs = mu_per_s(cfg), sorted({k[1] for k in real} | {k[1] for k in sim})
    fig, axes = plt.subplots(1, len(cs), figsize=(4 * len(cs), 3.4), squeeze=False)
    for ax, c in zip(axes[0], cs):
        for mech, color in COLORS.items():
            for data, ls, face, dx in ((real, "-", color, 0.0), (sim, "--", "none", SIM_SHIFT)):
                pts = sorted((k[2] / (c * mu), ci_mean([r[metric] for r in v])) for k, v in data.items()
                             if k[:2] == (mech, c))
                if pts:
                    ax.errorbar([x + OFFSET[mech] + dx for x, _ in pts], [m for _, (m, _) in pts],
                                yerr=[h for _, (_, h) in pts], color=color, ls=ls, lw=1, marker="o", ms=3, mfc=face,
                                capsize=2, elinewidth=0.7, capthick=0.7)
        line = reference_curve(ref, c, cfg) if ref else []
        if line:
            ax.plot(*zip(*line), ":", color=REF_COLOR, lw=1)
        ax.set(title=f"c = {c}", xlabel="rho_offered", ylabel=ylabel)
        ax.grid(alpha=0.25, lw=0.5)
    handles = mechanism_handles() + [
        Line2D([], [], color="0.35", lw=1, marker="o", ms=3, label="real"),
        Line2D([], [], color="0.35", lw=1, ls="--", marker="o", ms=3, mfc="none", label="sim")] + (
        [Line2D([], [], color=REF_COLOR, lw=1, ls=":", label=REF_LABEL[ref])] if ref else [])
    save(plt, fig, handles, out / name)


def plot_validation(plt, real: Dict, sim: Dict, cfg: Dict, out: Path) -> None:
    """(b) as a figure: (sim - real)/real per metric (row) and c (column); band = ±PASS_REL, open marker = FAIL."""
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    mu, keys = mu_per_s(cfg), sorted(set(real) & set(sim))
    cs = sorted({k[1] for k in keys})
    fig, axes = plt.subplots(len(VALIDATE), len(cs), figsize=(4 * len(cs), 2.3 * len(VALIDATE)),
                             squeeze=False, sharex=True, sharey="row")
    for row, metric in zip(axes, VALIDATE):
        for ax, c in zip(row, cs):
            ax.axhspan(-100 * PASS_REL, 100 * PASS_REL, color=BAND_COLOR, lw=0)
            ax.axhline(0, color=REF_COLOR, lw=0.7)
            for mech, color in COLORS.items():
                pts = []
                for k in (k for k in keys if k[:2] == (mech, c)):
                    ra, (sb, _), _, ok = check([r[metric] for r in real[k]], [r[metric] for r in sim[k]])
                    pts.append((k[2] / (c * mu) + OFFSET[mech], 100 * (sb - ra) / ra, ok))
                if pts:
                    ax.plot([x for x, _, _ in pts], [y for _, y, _ in pts], color=color, lw=1)
                    for x, y, ok in pts:
                        ax.plot(x, y, "o", ms=4, color=color, mfc=color if ok else "white", mew=1)
            ax.set_title(f"{metric}, c = {c}", fontsize=9)
            ax.grid(alpha=0.25, lw=0.5)
        row[0].set_ylabel("(sim − real)/real (%)")
    for ax in axes[-1]:
        ax.set_xlabel("rho_offered")
    handles = mechanism_handles() + [
        Line2D([], [], color="0.35", lw=0, marker="o", ms=4, label=f"PASS: real inside sim 95 % CI or within ±{PASS_REL:.0%}"),
        Line2D([], [], color="0.35", lw=0, marker="o", ms=4, mfc="white", label="FAIL"),
        Patch(color=BAND_COLOR, label=f"±{PASS_REL:.0%}")]
    save(plt, fig, handles, out / VALIDATION_PLOT)


def plot_mechanisms(plt, real: Dict, cfg: Dict, out: Path) -> None:
    """(c) as a figure: real difference a − b of each mechanism pair ± 95 % CI; open marker = CI contains 0."""
    from matplotlib.lines import Line2D
    mu, cs = mu_per_s(cfg), sorted({k[1] for k in real})
    pairs = list(itertools.combinations(COLORS, 2))
    fig, axes = plt.subplots(len(COMPARE), len(cs), figsize=(4 * len(cs), 2.5 * len(COMPARE)),
                             squeeze=False, sharex=True)
    for row, metric in zip(axes, COMPARE):
        for ax, c in zip(row, cs):
            ax.axhline(0, color=REF_COLOR, lw=0.7)
            for i, (ma, mb) in enumerate(pairs):
                pts = []
                for lam in sorted(k[2] for k in real if k[:2] == (ma, c) and (mb, c, k[2]) in real):
                    d, h = ci_diff_unpaired([r[metric] for r in real[(ma, c, lam)]], [r[metric] for r in real[(mb, c, lam)]])
                    pts.append((lam / (c * mu) + (i - 1) * 0.008, d, h))
                if not pts:
                    continue
                ax.errorbar([x for x, _, _ in pts], [d for _, d, _ in pts], yerr=[h for _, _, h in pts],
                            color=PAIR_COLORS[i], lw=1, capsize=2, elinewidth=0.7, capthick=0.7)
                for x, d, h in pts:
                    ax.plot(x, d, PAIR_MARKERS[i], ms=4, color=PAIR_COLORS[i],
                            mfc=PAIR_COLORS[i] if abs(d) > h else "white", mew=1)
            ax.set_title(f"{metric}, c = {c}", fontsize=9)
            ax.grid(alpha=0.25, lw=0.5)
        row[0].set_ylabel(f"difference ({'req/s' if metric == 'throughput' else 'ms'})")
    for ax in axes[-1]:
        ax.set_xlabel("rho_offered")
    handles = [Line2D([], [], color=col, lw=1, marker=mk, ms=4, label=f"{a} − {b}")
               for (a, b), col, mk in zip(pairs, PAIR_COLORS, PAIR_MARKERS)] + [
        Line2D([], [], color="0.35", lw=0, marker="o", ms=4, label="significant"),
        Line2D([], [], color="0.35", lw=0, marker="o", ms=4, mfc="white", label="not significant")]
    save(plt, fig, handles, out / MECHANISM_PLOT)


def factor_designs(real: Dict, cfg: Dict) -> List[Tuple[str, str, Dict, Dict]]:
    """
    The two designs of --factors. Observation = log10 of r_server_mean of one rep (multiplicative model, Jain §21.7).
    (1) c = 1: mechanism × rho, two factors with replications (Jain Ch. 22).
    (2) mechanisms run at every c of c_default (threads, Java): mechanism × c × rho (Jain Ch. 23).
    Returns (title, figure file, cells, factorial result) per design.
    """
    mu = mu_per_s(cfg)
    multi = sorted(m for m, cs in cfg["mechanisms"].items() if set(cfg["c_default"]) <= set(cs))

    def obs(key: Key) -> List[float]:
        return [math.log10(r["r_server_mean"]) for r in real[key]]

    def rho(key: Key) -> float:
        return round(key[2] / (key[1] * mu), 2)

    one = {(k[0], rho(k)): obs(k) for k in real if k[1] == 1}
    many = {(k[0], k[1], rho(k)): obs(k) for k in real if k[0] in multi and k[1] in cfg["c_default"]}
    return [("c = 1: mechanism × rho", FACTOR_PLOTS[0], one, factorial(one, ("mechanism", "rho"))),
            (f"{' and '.join(multi)}: mechanism × c × rho", FACTOR_PLOTS[1], many,
             factorial(many, ("mechanism", "c", "rho")))]


def factor_report(title: str, res: Dict) -> str:
    """One design as markdown: allocation of variation, ANOVA table, effects with their CI."""
    mu, hw = res["mu"]
    terms = res["terms"]
    head = (f"## {title}\n\ny = log10 r_server_mean (ms) of one rep; r = {res['r']}, N = {res['n']}; "
            f"mu = {mu:.4f} ± {hw:.4f} (10^mu = {10 ** mu:.1f} ms); s_e = {math.sqrt(res['mse']):.4f}, df_e = {res['df_e']}")
    alloc = table(["term", "SS", "share of SST"],
                  [[t["name"], f"{t['ss']:.4f}", f"{t['share']:.1%}"] for t in terms] +
                  [["error", f"{res['sse']:.4f}", f"{res['share_e']:.1%}"], ["total (SST)", f"{res['sst']:.4f}", "100.0%"]])
    rows = []
    for t in terms:
        fc = f_crit(F_LEVEL, t["df"], res["df_e"])
        rows.append([t["name"], f"{t['ss']:.4f}", t["df"], f"{t['ms']:.5f}", f"{t['f']:.2f}",
                     "n/a" if math.isnan(fc) else f"{fc:.2f}",
                     "n/a" if math.isnan(fc) else ("yes" if t["f"] > fc else "no")])
    rows += [["error", f"{res['sse']:.4f}", res["df_e"], f"{res['mse']:.5f}", "", "", ""],
             ["total", f"{res['sst']:.4f}", res["n"] - 1, "", "", "", ""]]
    anova = table(["term", "SS", "df", "MS", "F", f"F[{F_LEVEL}; df, df_e]", "significant"], rows)
    effects = table(["term", "levels", "effect", "95% CI", "10^effect", "significant"],
                    [[t["name"], ", ".join(map(str, ls)), f"{e:+.4f}", f"[{e - h:+.4f}, {e + h:+.4f}]", f"{10 ** e:.3f}",
                      "yes" if abs(e) > h else "no"] for t in terms for ls, (e, h) in t["effects"].items()])
    return (f"{head}\n\n### Allocation of variation\n\n{alloc}\n\n### ANOVA\n\n{anova}\n\n"
            f"### Effects (CI with t[0.975; df_e]; 10^effect = multiplicative factor on r)\n\n{effects}")


def variation_note(res: Dict, width: int) -> str:
    text = ("% of variation of log r: " + ", ".join(f"{t['name']} {t['share']:.1%}" for t in res["terms"]) +
            f", error {res['share_e']:.1%}")
    return textwrap.fill(text, width)


def plot_factors(plt, name: str, cells: Dict, res: Dict, out: Path) -> None:
    """
    Interaction plot of one design: mean log10 r ± 95 % CI over the reps vs rho, one line per mechanism, one panel
    per c when c is a factor. Parallel lines = small interaction. Note under the figure = allocation of variation.
    """
    from matplotlib.lines import Line2D
    panels = sorted({k[1] for k in cells}) if len(res["names"]) == 3 else [1]
    mechs = sorted({k[0] for k in cells})
    width = max(6.0, 4.0 * len(panels))
    fig, axes = plt.subplots(1, len(panels), figsize=(width, 3.6), squeeze=False, sharey=True)
    for ax, c in zip(axes[0], panels):
        for mech in mechs:
            pts = sorted((k[-1], ci_mean(v)) for k, v in cells.items() if k[0] == mech and (len(k) == 2 or k[1] == c))
            ax.errorbar([x + OFFSET[mech] for x, _ in pts], [m for _, (m, _) in pts], yerr=[h for _, (_, h) in pts],
                        color=COLORS[mech], lw=1, marker="o", ms=3, capsize=2, elinewidth=0.7, capthick=0.7)
        ax.set(title=f"c = {c}", xlabel="rho_offered")
        ax.grid(alpha=0.25, lw=0.5)
    axes[0][0].set_ylabel("mean log10 r_server (ms)")
    handles = [Line2D([], [], color=COLORS[m], lw=1, marker="o", ms=3, label=m) for m in mechs]
    save(plt, fig, handles, out / name, note=variation_note(res, int(width * 17)))


def plot_residuals(plt, designs: List[Tuple[str, str, Dict, Dict]], out: Path) -> None:
    """
    Visual tests of the ANOVA assumptions (Jain §20.6): residual vs predicted response (no trend, spread not
    growing with the prediction) and normal quantile-quantile plot of the residuals (close to a line = normal
    errors). One row per design; quantile of the i-th smallest residual = (i - 0.5)/n.
    """
    from matplotlib.lines import Line2D
    fig, axes = plt.subplots(len(designs), 2, figsize=(9, 3.3 * len(designs)), squeeze=False)
    for i, (row, (title, _, _, res)) in enumerate(zip(axes, designs), 1):
        title = f"({i}) {title.split(': ')[-1]}"      # short: the full title does not fit above one panel
        pts = res["residuals"]
        row[0].scatter([p for _, p, _ in pts], [e for _, _, e in pts], s=10, c=[COLORS[k[0]] for k, _, _ in pts], lw=0)
        row[0].axhline(0, color=REF_COLOR, lw=0.7)
        row[0].set(xlabel="predicted log10 r (cell mean)", ylabel="residual")
        row[0].set_title(f"{title}: residual vs predicted", fontsize=9)
        order = sorted(pts, key=lambda x: x[2])
        n = len(order)
        z = [NormalDist().inv_cdf((i + 0.5) / n) for i in range(n)]
        sd = math.sqrt(sum(e * e for _, _, e in order) / (n - 1))
        row[1].scatter(z, [e for _, _, e in order], s=10, c=[COLORS[k[0]] for k, _, _ in order], lw=0)
        row[1].plot([z[0], z[-1]], [sd * z[0], sd * z[-1]], ":", color=REF_COLOR, lw=1)
        row[1].set(xlabel="normal quantile", ylabel="residual quantile")
        row[1].set_title(f"{title}: normal Q-Q", fontsize=9)
        for ax in row:
            ax.grid(alpha=0.25, lw=0.5)
    mechs = sorted({k[0] for _, _, _, res in designs for k, _, _ in res["residuals"]})
    handles = [Line2D([], [], color=COLORS[m], lw=0, marker="o", ms=4, label=m) for m in mechs] + [
        Line2D([], [], color=REF_COLOR, lw=1, ls=":", label="normal with the sd of the residuals")]
    save(plt, fig, handles, out / RESIDUAL_PLOT)


def factors(data: Path, cfg: Dict) -> None:
    """--factors: allocation of variation and ANOVA on the real runs, into <data>/report/factors.md and 3 PNG."""
    designs = factor_designs(load(data / "real", cfg), cfg)
    out = data / "report"
    out.mkdir(parents=True, exist_ok=True)
    text = "\n\n".join(factor_report(title, res) for title, _, _, res in designs)
    plt = pyplot()
    if plt:
        for _, name, cells, res in designs:
            plot_factors(plt, name, cells, res, out)
        plot_residuals(plt, designs, out)
        text += "\n\n## Figures\n\n" + "\n\n".join(f"![{n}]({n})" for n in (*FACTOR_PLOTS, RESIDUAL_PLOT))
    (out / "factors.md").write_text(text + "\n", encoding="utf-8")
    print(text)
    print(f"\nwritten to {out}")


def knee(curve: List[Tuple[int, float, float]]) -> Tuple[int, float]:
    """First l whose relative change is within KNEE_TOL of the plateau (median over l in [n/4, n/2])."""
    n = len(curve)
    plateau = statistics.median(rel for _, _, rel in curve[n // 4:n // 2])
    return next((l for l, _, rel in curve if abs(rel - plateau) <= KNEE_TOL), n // 2), plateau


def evidence(data: Path, cfg: Dict) -> None:
    """Numbers behind warmup_s, drain_s, duration_s, reps, the s_mean ± 10 % check and LAG_WARN_MS."""
    from client.loadgen import LAG_WARN_MS
    files, warm = defaultdict(list), cfg["warmup_s"]
    for path in sorted((data / "real").glob("*_r*.csv")):
        files[parse_name(path)[0]].append(path)
    knees, r_cli, s_runs, lost = [], [], [], 0
    print(f"== transient: initial data deletion on r_server, knee = first l within ±{KNEE_TOL:.0%} of the plateau ==")
    for key, paths in sorted(files.items()):
        done = []
        for path in paths:
            rows = list(read_csv(path))
            ok = [r for r in rows if r.t_recv_client == r.t_recv_client]
            lost += len(rows) - len(ok)
            if ok:
                done.append(ok)
                s_runs.append((sum(r.t_cpu_end - r.t_cpu_start for r in ok) / len(ok), path.stem, key[0]))
                r_cli.append((max(r.t_recv_client - r.t_send for r in ok), path.stem))
        curve = initial_data_deletion([[r.t_reply - r.t_recv_server for r in ok] for ok in done])
        l, plateau = knee(curve)
        early = max(abs(rel) for _, _, rel in curve[:min(len(curve), int(key[2] * warm) + 1)])
        knees.append((l / key[2], early, key))
        print(f"  {key}  knee={l / key[2]:5.1f} s  plateau={plateau:+.2%}  max|rel| in first {warm} s={early:.2%}")
    k, e = max(knees), max(knees, key=lambda x: x[1])
    print(f"largest knee: {k[0]:.1f} s at {k[2]}; cells with knee > warmup_s = {warm} s: "
          f"{sum(x[0] > warm for x in knees)}/{len(knees)}")
    print(f"largest |relative change| within the first {warm} s: {e[1]:.2%} at {e[2]}")

    r = max(r_cli)
    print(f"\n== drain ==\nmax r_client over all runs: {r[0]:.1f} ms ({r[1]}); drain_s = {cfg['drain_s']} s "
          f"= {cfg['drain_s'] * 1e3:.0f} ms; total lost = {lost}")

    rel = sorted((h / m, key) for key, runs in load(data / "real", cfg).items()
                 for m, h in [ci_mean([x["r_server_mean"] for x in runs])] if not math.isnan(h))
    print(f"\n== replications: 95 % CI half width / mean of r_server_mean, real, m = {cfg['reps']} ==\n"
          f"min {rel[0][0]:.2%} {rel[0][1]}; median {statistics.median(x for x, _ in rel):.2%}; "
          f"max {rel[-1][0]:.2%} {rel[-1][1]}")
    print(f"cells above {PRECISION:.0%}: " + (", ".join(f"{key} {x:.1%}" for x, key in rel if x > PRECISION) or "none"))

    s = sorted(s_runs)
    dev = max(abs(x / cfg["s_cpu_ms"] - 1) for x, _, _ in s)
    print(f"\n== s_mean per run (all completed requests, as in run_matrix.sanity), s_cpu = {cfg['s_cpu_ms']} ms ==\n"
          f"all: {s[0][0]:.2f} ({s[0][1]}) .. {s[-1][0]:.2f} ({s[-1][1]}); max |s_mean/s_cpu - 1| = {dev:.1%}; "
          f"runs outside ±10 %: {sum(abs(x / cfg['s_cpu_ms'] - 1) > 0.1 for x, _, _ in s)}")
    for mech in sorted({m for _, _, m in s}):
        xs = [x for x, _, m in s if m == mech]
        print(f"  {mech}: {min(xs):.2f} .. {max(xs):.2f} ms over {len(xs)} runs")

    log = data / "run_logs" / "real_all.log"
    lags = [tuple(map(float, m.groups())) for m in LAG_LINE.finditer(log.read_text(encoding="utf-8"))] \
        if log.exists() else []
    print(f"\n== schedule lag of the client ({log}) ==")
    if not lags:
        print("no lag lines found")
        return
    means = sorted(a for a, _ in lags)
    print(f"runs {len(lags)}; lag mean: min {means[0]:.3f}, median {statistics.median(means):.3f}, "
          f"p95 {quantile(means, 0.95):.3f}, max {means[-1]:.3f} ms; largest lag max {max(b for _, b in lags):.3f} ms; "
          f"runs with mean > LAG_WARN_MS = {LAG_WARN_MS} ms: {sum(a > LAG_WARN_MS for a in means)}")


def transient(folder: Path) -> None:
    """Transient check: initial data deletion on per-request r_server (send order) over the replications of each cell."""
    groups = defaultdict(list)
    for path in sorted(folder.glob("*_r*.csv")):
        groups[parse_name(path)[0]].append([r.t_reply - r.t_recv_server for r in read_csv(path) if r.t_reply == r.t_reply])
    for key, reps in sorted(groups.items()):
        curve = initial_data_deletion(reps)
        step = max(1, len(curve) // 20)
        print(f"\n{key}  m={len(reps)}  l (requests) -> mean_l, relative change; knee = transient length")
        for l, m, rel in curve[:len(curve) // 2:step]:
            print(f"  l={l:6d} (≈{l / key[2]:6.1f} s)  {m:9.2f}  {rel:+.4f}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=DATA_DIR)
    p.add_argument("--config", type=Path, default=CONFIG_PATH)
    p.add_argument("--transient", action="store_true")
    p.add_argument("--evidence", action="store_true", help="print the numbers behind docs/CONSTANTS.md")
    p.add_argument("--factors", action="store_true", help="allocation of variation and ANOVA on data/real")
    a = p.parse_args()
    if a.transient:
        return transient(a.data / "real")
    cfg = load_config(a.config)
    if a.evidence:
        return evidence(a.data, cfg)
    if a.factors:
        return factors(a.data, cfg)
    real, sim = load(a.data / "real", cfg), load(a.data / "sim", cfg)
    out = a.data / "report"
    out.mkdir(parents=True, exist_ok=True)
    parts = [summary_table("Real system", real, cfg), summary_table("Simulation", sim, cfg),
             validation_table(real, sim), mechanism_table(real)]
    plt = pyplot()
    if plt:
        for metric in PLOTS:
            plot(plt, real, sim, cfg, out, metric)
        plot_validation(plt, real, sim, cfg, out)
        plot_mechanisms(plt, real, cfg, out)
    (out / "report.md").write_text("\n\n".join(parts + [figures_section()] * bool(plt)) + "\n", encoding="utf-8")
    print("\n\n".join(parts))
    print(f"\nwritten to {out}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    main()
