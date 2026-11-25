"""Figures for the report (matplotlib, saved as PNG).

Colours: the first four slots of a colour-blind-checked categorical palette,
one fixed colour per mechanism in every figure. Each mechanism also has its
own marker, so the lines can be told apart without colour.
"""
from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # no window, files only
import matplotlib.pyplot as plt  # noqa: E402

from experiments import config  # noqa: E402

MECHANISM_STYLE = {
    "asyncio": {"color": "#2a78d6", "marker": "o"},
    "threads": {"color": "#eb6834", "marker": "s"},
    "threads_gil": {"color": "#1baf7a", "marker": "^"},
    "loom": {"color": "#eda100", "marker": "D"},
}
TEXT_COLOR = "#52514e"
GRID_COLOR = "#e4e3df"


def _style_axes(ax) -> None:
    ax.grid(True, color=GRID_COLOR, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(TEXT_COLOR)
    ax.tick_params(colors=TEXT_COLOR)


def _rho(row: dict) -> float:
    return row["lambda"] * config.CPU_MEAN_MS / 1000 / row["c"]


def plot_validation(table: list[dict], out_dir: Path, tag: str) -> list[Path]:
    """One figure per c: measured R (points with 95% CI), simulated R (dashed), formula (dotted)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for c in sorted({row["c"] for row in table}):
        fig, ax = plt.subplots(figsize=(7, 4.5))
        for mechanism, style in MECHANISM_STYLE.items():
            rows = sorted((r for r in table if r["c"] == c and r["mechanism"] == mechanism), key=_rho)
            if not rows:
                continue
            x = [_rho(r) for r in rows]
            label = config.MECHANISM_LABELS[mechanism]
            ax.errorbar(x, [r["real_R_mean_ms"] for r in rows], yerr=[r["real_R_ci_ms"] for r in rows],
                        color=style["color"], marker=style["marker"], markersize=8, linewidth=2, capsize=3,
                        label=f"{label}: measured")
            ax.plot(x, [r["sim_R_mean_ms"] for r in rows], color=style["color"], linestyle="--", linewidth=1.5,
                    marker=style["marker"], markersize=8, markerfacecolor="none", label=f"{label}: simulated")
            formula = [(xi, r["formula_R_ms"]) for xi, r in zip(x, rows) if not math.isnan(r["formula_R_ms"])]
            if formula:
                ax.plot([p[0] for p in formula], [p[1] for p in formula], color=style["color"], linestyle=":",
                        linewidth=1.5)
        ax.set_yscale("log")
        ax.set_xlabel("nominal utilisation rho = lambda * s_cpu / c", color=TEXT_COLOR)
        ax.set_ylabel("mean response time R (ms, log scale)", color=TEXT_COLOR)
        ax.set_title(f"Measured vs simulated, c = {c} (dotted: formula)", color="#0b0b0b", loc="left")
        _style_axes(ax)
        ax.legend(fontsize=7, frameon=False, loc="upper left")
        fig.tight_layout()
        path = out_dir / f"validation_{tag}_c{c}.png"
        fig.savefig(path, dpi=150)
        plt.close(fig)
        paths.append(path)
    return paths


def plot_metric_by_rho(cells: list[dict], metric: str, ylabel: str, out_path: Path, log_y: bool = False) -> Path:
    """Small multiples, one panel per c, one line per mechanism, with 95% CI bars."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    core_levels = sorted({int(cell["c"]) for cell in cells})
    fig, axes = plt.subplots(1, len(core_levels), figsize=(4.2 * len(core_levels), 4), sharey=True, squeeze=False)
    for ax, c in zip(axes[0], core_levels):
        for mechanism, style in MECHANISM_STYLE.items():
            rows = sorted((r for r in cells if int(r["c"]) == c and r["mechanism"] == mechanism), key=_rho)
            if not rows:
                continue
            ax.errorbar([_rho(r) for r in rows], [r[metric] for r in rows], yerr=[r[metric + "_ci"] for r in rows],
                        color=style["color"], marker=style["marker"], markersize=8, linewidth=2, capsize=3,
                        label=config.MECHANISM_LABELS[mechanism])
        ax.set_title(f"c = {c}", color="#0b0b0b", loc="left")
        ax.set_xlabel("nominal rho", color=TEXT_COLOR)
        if log_y:
            ax.set_yscale("log")
        _style_axes(ax)
    axes[0][0].set_ylabel(ylabel, color=TEXT_COLOR)
    handles, labels = axes[0][0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=4, frameon=False, fontsize=8)
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    return out_path
