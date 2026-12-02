#!/usr/bin/env python3
"""Generate 4 crisp 300-DPI dark-navy themed PNG charts for the IIT Jammu HPC slides."""

from __future__ import annotations

import csv
import os
import re
from pathlib import Path
from typing import Dict, List, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np


# ---------------------------------------------------------------------------
# Theme & Paths
# ---------------------------------------------------------------------------
BG_DARK = "#0b1120"
PANEL_BG = "#111a2e"
GRID_COL = "#1e293b"
SPINE_COL = "#334155"
TEXT_MAIN = "#f1f5f9"
TEXT_MUTED = "#94a3b8"
TEXT_SUB = "#cbd5e1"

SKY = "#38bdf8"
EMERALD = "#34d399"
AMBER = "#fbbf24"
ROSE = "#fb7185"
SLATE_BAR = "#64748b"

ASSETS_DIR = Path(__file__).resolve().parent
REPO_ROOT = ASSETS_DIR.parent.parent
REF_DIR = REPO_ROOT / "reference_results"

plt.rcParams.update(
    {
        "figure.facecolor": BG_DARK,
        "axes.facecolor": PANEL_BG,
        "axes.edgecolor": SPINE_COL,
        "axes.labelcolor": TEXT_MAIN,
        "axes.titlecolor": TEXT_MAIN,
        "xtick.color": TEXT_SUB,
        "ytick.color": TEXT_SUB,
        "text.color": TEXT_MAIN,
        "font.family": "sans-serif",
        "font.sans-serif": ["DejaVu Sans", "Liberation Sans", "Arial", "sans-serif"],
        "axes.grid": True,
        "grid.color": GRID_COL,
        "grid.linestyle": "-",
        "grid.linewidth": 0.8,
        "savefig.facecolor": BG_DARK,
        "savefig.edgecolor": BG_DARK,
        "savefig.dpi": 300,
    }
)


def style_axes(ax: plt.Axes, grid_axis: str = "y") -> None:
    """Apply consistent dark-slate styling to an Axes object."""
    ax.set_facecolor(PANEL_BG)
    ax.grid(True, axis=grid_axis, color=GRID_COL, linewidth=0.9, zorder=0)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(SPINE_COL)
    ax.spines["bottom"].set_color(SPINE_COL)
    ax.tick_params(colors=TEXT_SUB, labelsize=10.5)


def read_csv_rows(path: Path) -> List[Dict[str, str]]:
    """Load CSV rows as dicts."""
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


# ---------------------------------------------------------------------------
# Chart 1: Dual-Architecture Roofline Contrast
# ---------------------------------------------------------------------------
def generate_roofline_contrast() -> Path:
    """Plot log-log dual-architecture Roofline contrasting Xeon 6240R and A100."""
    fig, ax = plt.subplots(figsize=(11.5, 6.2))
    style_axes(ax, grid_axis="both")
    ax.grid(True, which="major", color=GRID_COL, linewidth=0.9, zorder=0)
    ax.grid(True, which="minor", color="#162036", linewidth=0.5, linestyle=":", zorder=0)

    ai = np.logspace(np.log10(0.05), np.log10(80.0), 600)

    # Theoretical peak reference hardware ceilings
    # Cascade Lake Dual-Socket Xeon Gold 6240R: ~200 GB/s DRAM, ~3.6 TFLOP/s AVX-512
    xeon_bw = 200.0        # GB/s
    xeon_peak = 3600.0     # GFLOP/s (3.6 TFLOP/s)
    xeon_ridge = xeon_peak / xeon_bw  # 18.0 FLOP/B
    xeon_roof = np.minimum(xeon_bw * ai, xeon_peak)

    # NVIDIA A100 80GB: ~1935 GB/s HBM2e, ~19.5 TFLOP/s FP32
    a100_bw = 1935.0       # GB/s
    a100_peak = 19500.0    # GFLOP/s (19.5 TFLOP/s)
    a100_ridge = a100_peak / a100_bw  # ~10.08 FLOP/B
    a100_roof = np.minimum(a100_bw * ai, a100_peak)

    # Plot theoretical reference ceilings
    ax.loglog(
        ai, a100_roof, color=EMERALD, linewidth=2.8, linestyle="-", zorder=3,
        label="NVIDIA A100 80GB Theoretical Peak (1,935 GB/s HBM2e, 19.5 TFLOP/s FP32)",
    )
    ax.loglog(
        ai, xeon_roof, color=SKY, linewidth=2.8, linestyle="--", zorder=3,
        label="Dual Xeon Gold 6240R Theoretical Peak (~200 GB/s DRAM, ~3.6 TFLOP/s AVX-512)",
    )

    # Subtle shaded transition gap between architectures
    ax.fill_between(ai, xeon_roof, a100_roof, color=EMERALD, alpha=0.05, zorder=1)

    # Workload Regimes (vertical shaded AI bands + markers)
    # 1. OpenFOAM SpMV (~0.15 - 0.25 FLOP/B, centered ~0.20 FLOP/B)
    ax.axvspan(0.14, 0.28, color=AMBER, alpha=0.10, zorder=1)
    of_ai = 0.20
    of_perf = xeon_bw * of_ai * 0.78  # realistic ~78% of DRAM BW roof (~31 GFLOP/s)
    ax.scatter(
        [of_ai], [of_perf], s=190, color=AMBER, edgecolor=BG_DARK,
        linewidth=1.8, zorder=6, marker="o",
    )
    ax.vlines(of_ai, of_perf, xeon_bw * of_ai, color=AMBER, linestyle=":", linewidth=1.6, zorder=4)

    # 2. GROMACS Verlet NxM (~6 - 10 FLOP/B, centered ~8.0 FLOP/B)
    ax.axvspan(6.0, 10.0, color=ROSE, alpha=0.10, zorder=1)
    gmx_ai = 8.0
    gmx_cpu_perf = min(xeon_bw * gmx_ai, xeon_peak) * 0.55  # AVX-512 CPU regime
    gmx_gpu_perf = min(a100_bw * gmx_ai, a100_peak) * 0.65  # A100 GPU-resident regime

    ax.scatter(
        [gmx_ai], [gmx_cpu_perf], s=190, color=ROSE, edgecolor=BG_DARK,
        linewidth=1.8, zorder=6, marker="s",
    )
    ax.scatter(
        [gmx_ai], [gmx_gpu_perf], s=220, color=EMERALD, edgecolor=TEXT_MAIN,
        linewidth=1.8, zorder=6, marker="D",
    )

    # Annotate OpenFOAM SpMV clearly
    ax.annotate(
        "OpenFOAM SpMV (lduMatrix::Amul)\n"
        "AI ≈ 0.20 FLOP/B  →  DRAM-Bound\n"
        "24→48 cores: 1.33× (saturates 200 GB/s)",
        xy=(of_ai, of_perf),
        xytext=(0.060, 290.0),
        color=AMBER, fontsize=10.0, fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.4", facecolor=BG_DARK, edgecolor=AMBER, alpha=0.94, lw=1.2),
        arrowprops=dict(arrowstyle="-|>,head_width=0.35,head_length=0.6", color=AMBER, lw=1.8,
                        connectionstyle="arc3,rad=0.18"),
        zorder=7,
    )

    # Annotate GROMACS CPU NxM regime cleanly
    ax.annotate(
        "GROMACS Verlet NxM (CPU AVX-512)\n"
        "AI ≈ 6–10 FLOP/B  →  Compute / Vector Bound\n"
        "AVX2 → AVX-512 & 48×1 MPI: 79.95 ns/day",
        xy=(gmx_ai, gmx_cpu_perf),
        xytext=(0.56, 85.0),
        color=ROSE, fontsize=10.0, fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.4", facecolor=BG_DARK, edgecolor=ROSE, alpha=0.94, lw=1.2),
        arrowprops=dict(arrowstyle="-|>,head_width=0.35,head_length=0.6", color=ROSE, lw=1.8,
                        connectionstyle="arc3,rad=-0.15"),
        zorder=7,
    )

    # Arrow showing CPU -> A100 offload jump (box placed cleanly between 3.6 TF and 19.5 TF ceilings)
    ax.annotate(
        "",
        xy=(gmx_ai, gmx_gpu_perf * 0.80),
        xytext=(gmx_ai, gmx_cpu_perf * 1.28),
        arrowprops=dict(arrowstyle="-|>,head_width=0.45,head_length=0.7", color=EMERALD, lw=2.2),
        zorder=5,
    )
    ax.annotate(
        "A100 GPU-Resident Offload Jump\n"
        "4.2× vs. 48c CPU  |  15.72× vs. 8c",
        xy=(gmx_ai * 1.07, gmx_gpu_perf),
        xytext=(14.5, 8600.0),
        color=EMERALD, fontsize=9.8, fontweight="bold", va="center", ha="left",
        bbox=dict(boxstyle="round,pad=0.38", facecolor=BG_DARK, edgecolor=EMERALD, alpha=0.94, lw=1.2),
        arrowprops=dict(arrowstyle="-|>,head_width=0.35,head_length=0.6", color=EMERALD, lw=1.6,
                        connectionstyle="arc3,rad=0.12"),
        zorder=7,
    )

    # Slope & Ceiling direct labels (placed along clear sections of lines)
    ax.text(
        0.55, 1935 * 0.55 * 1.48, "1,935 GB/s HBM2e Roof",
        color=EMERALD, fontsize=9.8, fontweight="bold", rotation=30, ha="left", va="bottom",
    )
    ax.text(
        0.42, 200 * 0.42 * 0.58, "200 GB/s DDR4 DRAM Roof",
        color=SKY, fontsize=9.8, fontweight="bold", rotation=30, ha="left", va="top",
    )
    ax.text(
        78.0, 19500 * 1.18, "19.5 TFLOP/s FP32 Peak (A100)",
        color=EMERALD, fontsize=10.0, fontweight="bold", ha="right", va="bottom",
    )
    ax.text(
        78.0, 3600 * 0.80, "3.6 TFLOP/s AVX-512 Peak\n(Dual Xeon Gold 6240R)",
        color=SKY, fontsize=9.8, fontweight="bold", ha="right", va="top",
    )

    # Ridge points
    ax.scatter([xeon_ridge], [xeon_peak], s=70, color=SKY, zorder=5)
    ax.scatter([a100_ridge], [a100_peak], s=70, color=EMERALD, zorder=5)

    # Zone labels at bottom
    ax.text(0.20, 7.5, "MEMORY-BOUND\nREGIME", color=TEXT_MUTED, fontsize=9.5,
            fontweight="bold", ha="center", va="bottom", alpha=0.85)
    ax.text(38.0, 7.5, "COMPUTE-BOUND\nREGIME", color=TEXT_MUTED, fontsize=9.5,
            fontweight="bold", ha="center", va="bottom", alpha=0.85)

    ax.set_xlim(0.05, 85.0)
    ax.set_ylim(5.0, 55000.0)
    ax.set_xlabel("Arithmetic Intensity  [FLOP / Byte]", fontsize=12, fontweight="bold", labelpad=8)
    ax.set_ylabel("Attainable Performance  [GFLOP/s]", fontsize=12, fontweight="bold", labelpad=8)

    # Readable tick formatting
    ax.set_xticks([0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50])
    ax.get_xaxis().set_major_formatter(matplotlib.ticker.FuncFormatter(lambda x, _: f"{x:g}"))
    ax.set_yticks([10, 100, 1000, 10000])
    ax.set_yticklabels(["10\nGFLOP/s", "100\nGFLOP/s", "1 TFLOP/s\n(1,000)", "10 TFLOP/s\n(10,000)"])

    ax.set_title(
        "Dual-Architecture Roofline Contrast: OpenFOAM SpMV vs. GROMACS Verlet NxM",
        fontsize=14.5, fontweight="bold", pad=22, color=TEXT_MAIN,
    )
    fig.text(
        0.5, 0.915,
        "Hardware ceilings show theoretical peak reference lines; markers denote characterized workload AI regimes",
        ha="center", va="center", fontsize=10.5, color=TEXT_MUTED,
    )

    leg = ax.legend(
        loc="upper left", frameon=True, facecolor=BG_DARK, edgecolor=SPINE_COL,
        fontsize=9.5, framealpha=0.92,
    )
    for text in leg.get_texts():
        text.set_color(TEXT_SUB)

    plt.tight_layout(rect=[0, 0, 1, 0.90])
    out = ASSETS_DIR / "01_roofline_contrast.png"
    fig.savefig(out, dpi=300)
    plt.close(fig)
    return out


# ---------------------------------------------------------------------------
# Chart 2: OpenFOAM Scaling & Execution Time
# ---------------------------------------------------------------------------
def generate_openfoam_scaling() -> Path:
    """Read openfoam_summary.csv and plot 2-panel execution time & 24c->48c speedup."""
    csv_path = REF_DIR / "openfoam" / "openfoam_summary.csv"
    rows = read_csv_rows(csv_path)

    label_map = {
        "01_simple_unpinned": "01 Simple\nUnpinned (48c)",
        "02_scotch_unpinned": "02 Scotch\nUnpinned (48c)",
        "03_scotch_pinned_48c": "03 Scotch\nPinned (48c)",
        "04_scotch_pinned_24c_50pct": "04 Scotch\nPinned (24c)",
    }

    labels = [label_map.get(r["label"], r["label"]) for r in rows]
    exec_times = [float(r["exec_time_s"]) for r in rows]
    ms_per_iter = [float(r["avg_step_s"]) * 1000.0 for r in rows]
    nprocs = [int(r["nprocs"]) for r in rows]
    raw_labels = [r["label"] for r in rows]

    # Map by label for speedup vs 24c baseline
    by_label = {r["label"]: float(r["exec_time_s"]) for r in rows}
    t_24c = by_label["04_scotch_pinned_24c_50pct"]
    t_48c_scotch = by_label["03_scotch_pinned_48c"]
    t_48c_simple = by_label["01_simple_unpinned"]

    sp_24c = t_24c / t_24c                 # 1.00x
    sp_48c_scotch = t_24c / t_48c_scotch   # 1.33x
    sp_48c_simple = t_24c / t_48c_simple   # 1.41x

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 5.6), gridspec_kw={"width_ratios": [1.15, 1.0]})
    style_axes(ax1, grid_axis="x")
    style_axes(ax2, grid_axis="y")

    # Left Panel: Horizontal bars for ExecutionTime (s) + ms/iter annotations
    y_pos = np.arange(len(labels))
    bar_colors = []
    for rl in raw_labels:
        if rl == "01_simple_unpinned":
            bar_colors.append(EMERALD)
        elif rl == "03_scotch_pinned_48c":
            bar_colors.append(SKY)
        elif rl == "02_scotch_unpinned":
            bar_colors.append(AMBER)
        else:
            bar_colors.append(ROSE)

    bars = ax1.barh(y_pos, exec_times, height=0.56, color=bar_colors, edgecolor=BG_DARK, linewidth=1.2, zorder=3)
    ax1.set_yticks(y_pos)
    ax1.set_yticklabels(labels, fontsize=10.5, fontweight="bold", color=TEXT_MAIN)
    ax1.set_ylim(3.65, -0.55)
    ax1.set_xlim(0, 12.8)
    ax1.set_xlabel("Execution Time [s]  (300 iterations, lower is better)", fontsize=11, fontweight="bold", labelpad=8)
    ax1.set_title("Solver Execution Time & Step Latency", fontsize=12.5, fontweight="bold", pad=12)

    for bar, t_val, ms_val in zip(bars, exec_times, ms_per_iter):
        ax1.text(
            t_val - 0.25, bar.get_y() + bar.get_height() / 2.0,
            f"{t_val:.2f} s ({ms_val:.1f} ms/iter)",
            va="center", ha="right", fontsize=10.0, fontweight="bold", color=BG_DARK, zorder=4,
        )

    # Callout highlighting pinning gain (8.35s -> 7.99s) cleanly in open right area
    ax1.annotate(
        "MPI Pinning: -4.3%\n(8.35 s → 7.99 s)",
        xy=(8.05, 2.0), xytext=(10.55, 1.55),
        color=SKY, fontsize=9.5, fontweight="bold", ha="center", va="center",
        bbox=dict(boxstyle="round,pad=0.32", facecolor=BG_DARK, edgecolor=SKY, lw=1.1),
        arrowprops=dict(arrowstyle="-|>,head_width=0.35,head_length=0.55", color=SKY, lw=1.6,
                        connectionstyle="arc3,rad=-0.12"),
        zorder=6,
    )

    # Right Panel: Scaling vs 24c Baseline (DRAM Saturation Gap)
    cores_x = np.array([24, 48])
    ideal_y = np.array([1.00, 2.00])
    actual_y = np.array([sp_24c, sp_48c_scotch])

    ax2.plot(cores_x, ideal_y, linestyle="--", color=TEXT_MUTED, linewidth=2.2, marker="o",
             markersize=7, label="Ideal Linear Scaling (2.00×)", zorder=3)
    ax2.plot(cores_x, actual_y, linestyle="-", color=SKY, linewidth=3.2, marker="o",
             markersize=10, markeredgecolor=BG_DARK, markeredgewidth=1.5,
             label="Measured Scotch Pinned (1.33×)", zorder=5)

    # Also plot Simple Unpinned 48c reference dot
    ax2.scatter([48], [sp_48c_simple], s=110, color=EMERALD, edgecolor=BG_DARK, linewidth=1.4,
                zorder=6, label=f"Measured Simple 48c ({sp_48c_simple:.2f}×)")

    # Shade DRAM saturation gap
    ax2.fill_between(cores_x, actual_y, ideal_y, color=ROSE, alpha=0.16, zorder=2)

    # Vertical double arrow at 48 cores showing gap
    ax2.annotate(
        "", xy=(48.0, 2.00), xytext=(48.0, sp_48c_scotch),
        arrowprops=dict(arrowstyle="<->", color=ROSE, lw=2.2), zorder=5,
    )
    ax2.text(
        46.6, (2.00 + sp_48c_scotch) / 2.0,
        f"DRAM Bandwidth\nSaturation Gap\n(-{(2.00 - sp_48c_scotch)/2.00*100:.0f}% vs Ideal)",
        color=ROSE, fontsize=10.0, fontweight="bold", ha="right", va="center",
        bbox=dict(boxstyle="round,pad=0.35", facecolor=BG_DARK, edgecolor=ROSE, alpha=0.92, lw=1.1),
        zorder=6,
    )

    # Point labels
    ax2.text(24.8, 0.98, "1.00×\n(10.66 s)", color=TEXT_MAIN, fontsize=10.2, fontweight="bold", va="top", ha="left")
    ax2.text(47.2, 2.04, "2.00× Ideal", color=TEXT_SUB, fontsize=10.0, fontweight="bold", va="bottom", ha="right")
    ax2.text(47.0, sp_48c_scotch - 0.08, f"{sp_48c_scotch:.2f}×\n(7.99 s)", color=SKY,
             fontsize=10.5, fontweight="bold", va="top", ha="right")
    ax2.text(47.0, sp_48c_simple + 0.04, f"{sp_48c_simple:.2f}× (7.58 s)", color=EMERALD,
             fontsize=9.6, fontweight="bold", va="bottom", ha="right")

    ax2.set_xticks([24, 48])
    ax2.set_xticklabels(["24 Cores\n(50% node)", "48 Cores\n(Full node)"], fontsize=10.5, fontweight="bold")
    ax2.set_xlim(20, 52)
    ax2.set_ylim(0.75, 2.30)
    ax2.set_ylabel("Speedup vs. 24-Core Scotch Baseline  [×]", fontsize=11, fontweight="bold", labelpad=8)
    ax2.set_title("24c → 48c Scaling: DRAM Saturation Gap", fontsize=12.5, fontweight="bold", pad=12)

    leg2 = ax2.legend(loc="upper left", frameon=True, facecolor=BG_DARK, edgecolor=SPINE_COL, fontsize=9.2)
    for text in leg2.get_texts():
        text.set_color(TEXT_SUB)

    fig.suptitle(
        "OpenFOAM simpleFoam (rkcn051 — Dual Xeon Gold 6240R, 48 Cores)",
        fontsize=14.5, fontweight="bold", y=0.97, color=TEXT_MAIN,
    )
    fig.text(
        0.5, 0.91,
        "Source: reference_results/openfoam/openfoam_summary.csv  |  SpMV sits on the 200 GB/s DRAM roof → 2× cores yields only 1.33× speedup",
        ha="center", va="center", fontsize=10.0, color=TEXT_MUTED,
    )

    plt.tight_layout(rect=[0, 0, 1, 0.88])
    out = ASSETS_DIR / "02_openfoam_scaling.png"
    fig.savefig(out, dpi=300)
    plt.close(fig)
    return out


# ---------------------------------------------------------------------------
# Chart 3: GROMACS Hybrid MPI/OpenMP & Wallcycle Breakdown
# ---------------------------------------------------------------------------
def generate_gromacs_hybrid_wallcycle() -> Path:
    """Read gromacs_summary.csv (01..05) and plot throughput + stacked wallcycle %."""
    csv_path = REF_DIR / "gromacs" / "gromacs_summary.csv"
    rows = read_csv_rows(csv_path)
    target_order = [
        "01_48mpi_1omp",
        "02_6mpi_8omp",
        "03_1mpi_48omp",
        "04_6mpi_8omp_dlb",
        "05_6mpi_8omp_npme1",
    ]
    row_by_label = {r["label"]: r for r in rows}
    sel = [row_by_label[k] for k in target_order]

    short_labels = [
        "01: 48×1\n(Pure MPI)",
        "02: 6×8\n(Hybrid)",
        "03: 1×48\n(Pure OMP)",
        "04: 6×8\n(-dlb yes)",
        "05: 6×8\n(-npme 1)",
    ]

    ns_day = np.array([float(r["ns_per_day"]) for r in sel])
    force_pct = np.array([float(r["force_pct"]) for r in sel])
    pme_pct = np.array([float(r["pme_mesh_pct"]) for r in sel])
    wait_pct = np.array([float(r["wait_comm_pct"]) for r in sel])
    other_pct = np.maximum(0.0, 100.0 - (force_pct + pme_pct + wait_pct))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 5.8), gridspec_kw={"width_ratios": [1.0, 1.15]})
    style_axes(ax1, grid_axis="y")
    style_axes(ax2, grid_axis="y")

    x = np.arange(len(short_labels))
    bar_w = 0.56

    # Left Panel: Throughput (ns/day)
    t_colors = [EMERALD, SKY, SKY, SKY, ROSE]
    bars = ax1.bar(x, ns_day, width=bar_w, color=t_colors, edgecolor=BG_DARK, linewidth=1.2, zorder=3)
    ax1.set_xticks(x)
    ax1.set_xticklabels(short_labels, fontsize=9.8, fontweight="bold")
    ax1.set_ylim(0, 96)
    ax1.set_ylabel("Simulation Throughput  [ns/day]", fontsize=11, fontweight="bold", labelpad=8)
    ax1.set_title("48-Core CPU Throughput (Higher is Better)", fontsize=12.5, fontweight="bold", pad=12)

    for i, (b, val) in enumerate(zip(bars, ns_day)):
        tag = "Best" if i == 0 else ("-36%" if i == 4 else "")
        txt = f"{val:.2f}\n({tag})" if tag else f"{val:.2f}"
        ax1.text(
            b.get_x() + b.get_width() / 2.0, val + 1.5, txt,
            ha="center", va="bottom", fontsize=9.8, fontweight="bold",
            color=EMERALD if i == 0 else (ROSE if i == 4 else TEXT_MAIN),
        )

    # Right Panel: 100% Stacked Wallcycle %
    b_force = ax2.bar(x, force_pct, width=bar_w, color=SKY, edgecolor=BG_DARK, linewidth=1.0, label="Force", zorder=3)
    b_pme = ax2.bar(x, pme_pct, width=bar_w, bottom=force_pct, color=EMERALD, edgecolor=BG_DARK, linewidth=1.0, label="PME Mesh", zorder=3)
    b_wait = ax2.bar(x, wait_pct, width=bar_w, bottom=force_pct + pme_pct, color=ROSE, edgecolor=BG_DARK, linewidth=1.0, label="Wait / Comm", zorder=3)
    b_other = ax2.bar(x, other_pct, width=bar_w, bottom=force_pct + pme_pct + wait_pct, color=SLATE_BAR, edgecolor=BG_DARK, linewidth=1.0, label="Other (NS/Upd)", zorder=3)

    # Segment percentage labels where >= 10%
    for i in range(len(x)):
        if force_pct[i] >= 10:
            ax2.text(x[i], force_pct[i] / 2.0, f"{force_pct[i]:.1f}%", ha="center", va="center",
                     fontsize=9.2, fontweight="bold", color=BG_DARK, zorder=4)
        if pme_pct[i] >= 10:
            ax2.text(x[i], force_pct[i] + pme_pct[i] / 2.0, f"{pme_pct[i]:.1f}%", ha="center", va="center",
                     fontsize=9.2, fontweight="bold", color=BG_DARK, zorder=4)
        if wait_pct[i] >= 10:
            ax2.text(x[i], force_pct[i] + pme_pct[i] + wait_pct[i] / 2.0, f"{wait_pct[i]:.1f}%",
                     ha="center", va="center", fontsize=9.8 if i == 4 else 9.0,
                     fontweight="bold", color=BG_DARK if i != 4 else "#ffffff", zorder=5)
        if other_pct[i] >= 10:
            ax2.text(x[i], force_pct[i] + pme_pct[i] + wait_pct[i] + other_pct[i] / 2.0,
                     f"{other_pct[i]:.1f}%", ha="center", va="center", fontsize=8.8,
                     fontweight="bold", color=TEXT_MAIN, zorder=4)

    # Highlight border + callout on the 40.1% Wait/Comm spike on 05_6mpi_8omp_npme1
    wait_bottom_5 = force_pct[4] + pme_pct[4]
    rect = mpatches.FancyBboxPatch(
        (x[4] - bar_w / 2.0 - 0.03, wait_bottom_5 - 0.5),
        bar_w + 0.06, wait_pct[4] + 1.0,
        boxstyle="round,pad=0.02", fill=False, edgecolor=AMBER, linewidth=2.4, linestyle="--", zorder=6,
    )
    ax2.add_patch(rect)

    ax2.annotate(
        "40.1% Wait/Comm Spike!\n(1 PME rank starves 5 PP ranks)",
        xy=(x[4] - bar_w / 2.0 - 0.04, wait_bottom_5 + wait_pct[4] * 0.55),
        xytext=(3.22, 113.0),
        color=AMBER, fontsize=9.5, fontweight="bold", ha="center", va="center",
        bbox=dict(boxstyle="round,pad=0.34", facecolor=BG_DARK, edgecolor=AMBER, lw=1.2),
        arrowprops=dict(arrowstyle="-|>,head_width=0.35,head_length=0.6", color=AMBER, lw=1.8,
                        connectionstyle="arc3,rad=-0.18"),
        zorder=7,
    )

    ax2.set_xticks(x)
    ax2.set_xticklabels(short_labels, fontsize=9.8, fontweight="bold")
    ax2.set_ylim(0, 126)
    ax2.set_yticks([0, 20, 40, 60, 80, 100])
    ax2.set_ylabel("Wallcycle Time Share  [%]", fontsize=11, fontweight="bold", labelpad=8)
    ax2.set_title("md.log Wallcycle Breakdown (%)", fontsize=12.5, fontweight="bold", pad=12)

    leg2 = ax2.legend(
        loc="upper left", ncol=2, frameon=True, facecolor=BG_DARK, edgecolor=SPINE_COL,
        fontsize=8.8, columnspacing=1.0,
    )
    for text in leg2.get_texts():
        text.set_color(TEXT_SUB)

    fig.suptitle(
        "GROMACS 2026.1 Hybrid MPI × OpenMP Sweep (rkcn055 — 48 Cores, AVX-512)",
        fontsize=14.5, fontweight="bold", y=0.97, color=TEXT_MAIN,
    )
    fig.text(
        0.5, 0.91,
        "Source: reference_results/gromacs/gromacs_summary.csv  |  98,319-atom SPC/E water box, 5,000 steps",
        ha="center", va="center", fontsize=10.0, color=TEXT_MUTED,
    )

    plt.tight_layout(rect=[0, 0, 1, 0.88])
    out = ASSETS_DIR / "03_gromacs_hybrid_wallcycle.png"
    fig.savefig(out, dpi=300)
    plt.close(fig)
    return out


# ---------------------------------------------------------------------------
# Chart 4: GROMACS A100 GPU Offload & PCIe Transfer Reduction
# ---------------------------------------------------------------------------
def parse_nsys_pcie(path: Path) -> Dict[str, Dict[str, float]]:
    """Parse D2H/H2D calls and total time (s) for 02_gpu_nb_only and 03_gpu_resident."""
    text = path.read_text(encoding="utf-8")
    sections = text.split("--- [2] Full GPU-Resident")
    if len(sections) != 2:
        raise ValueError(f"Unexpected nsys summary format in {path}")

    def extract_metrics(block: str) -> Dict[str, float]:
        # Match: <pct> <ns_with_commas> <count_with_commas> ... [CUDA memcpy Device-to-Host]
        d2h = re.search(r"([\d,]+)\s+([\d,]+)\s+[\d,.]+\s+[\d,.]+\s+[\d,.]+\s+[\d,.]+\s+[\d,.]+\s+\[CUDA memcpy Device-to-Host\]", block)
        h2d = re.search(r"([\d,]+)\s+([\d,]+)\s+[\d,.]+\s+[\d,.]+\s+[\d,.]+\s+[\d,.]+\s+[\d,.]+\s+\[CUDA memcpy Host-to-Device\]", block)
        if not d2h or not h2d:
            raise ValueError("Failed to parse CUDA memcpy lines from nsys summary")
        d2h_ns = int(d2h.group(1).replace(",", ""))
        d2h_cnt = int(d2h.group(2).replace(",", ""))
        h2d_ns = int(h2d.group(1).replace(",", ""))
        h2d_cnt = int(h2d.group(2).replace(",", ""))
        return {
            "d2h_calls": d2h_cnt,
            "h2d_calls": h2d_cnt,
            "total_calls": d2h_cnt + h2d_cnt,
            "d2h_s": d2h_ns / 1e9,
            "h2d_s": h2d_ns / 1e9,
            "total_s": (d2h_ns + h2d_ns) / 1e9,
        }

    return {
        "partial": extract_metrics(sections[0]),
        "resident": extract_metrics(sections[1]),
    }


def generate_gromacs_a100_offload() -> Path:
    """Read gromacs_gpu_summary.csv & nsys_a100_summary.txt and plot A100 offload gains."""
    gpu_csv = REF_DIR / "gromacs" / "gromacs_gpu_summary.csv"
    cpu_csv = REF_DIR / "gromacs" / "gromacs_summary.csv"
    nsys_txt = REF_DIR / "gromacs" / "nsys_a100_summary.txt"

    gpu_rows = read_csv_rows(gpu_csv)
    cpu_rows = {r["label"]: r for r in read_csv_rows(cpu_csv)}
    cpu_48c_ref = float(cpu_rows["01_48mpi_1omp"]["ns_per_day"])  # 79.95 ns/day

    nsys = parse_nsys_pcie(nsys_txt)

    short_labels = [
        "06: CPU Only\n(8 cores)",
        "07: Partial GPU\n(-nb gpu\n-pme cpu)",
        "08: Full GPU-\nResident\n(-nb/pme/upd)",
    ]
    ns_day = [float(r["ns_per_day"]) for r in gpu_rows]
    speedups = [float(r["speedup"]) for r in gpu_rows]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 5.8), gridspec_kw={"width_ratios": [1.05, 1.05]})
    style_axes(ax1, grid_axis="y")
    style_axes(ax2, grid_axis="y")

    # Left Panel: Throughput + Speedup + 48c CPU ref line
    x1 = np.arange(len(short_labels))
    colors1 = [SLATE_BAR, AMBER, EMERALD]
    bars1 = ax1.bar(x1, ns_day, width=0.52, color=colors1, edgecolor=BG_DARK, linewidth=1.2, zorder=3)

    ax1.axhline(cpu_48c_ref, color=SKY, linestyle="--", linewidth=2.0, zorder=4)
    ax1.annotate(
        f"48-Core Xeon 6240R Best CPU\nReference: {cpu_48c_ref:.2f} ns/day",
        xy=(0.35, cpu_48c_ref),
        xytext=(0.45, 205.0),
        color=SKY, fontsize=9.5, fontweight="bold", va="center", ha="center",
        bbox=dict(boxstyle="round,pad=0.32", facecolor=BG_DARK, edgecolor=SKY, alpha=0.92, lw=1.0),
        arrowprops=dict(arrowstyle="-|>,head_width=0.35,head_length=0.55", color=SKY, lw=1.6),
        zorder=6,
    )

    for idx, (b, val, sp, col) in enumerate(zip(bars1, ns_day, speedups, colors1)):
        y_txt = cpu_48c_ref + 9.0 if idx == 1 else val + 12.0
        ax1.text(
            b.get_x() + b.get_width() / 2.0, y_txt,
            f"{val:.2f} ns/day\n({sp:.2f}×)",
            ha="center", va="bottom", fontsize=10.2, fontweight="bold",
            color=TEXT_MAIN if col == SLATE_BAR else col,
        )

    ax1.set_xticks(x1)
    ax1.set_xticklabels(short_labels, fontsize=9.8, fontweight="bold")
    ax1.set_ylim(0, 415)
    ax1.set_ylabel("Simulation Throughput  [ns/day]", fontsize=11, fontweight="bold", labelpad=8)
    ax1.set_title("A100 Offload Throughput & Speedup", fontsize=12.5, fontweight="bold", pad=12)

    # Right Panel: PCIe Transfer Calls (D2H + H2D stacked, left axis) & Total PCIe Memcpy Time (right axis)
    modes = ["07: Partial GPU\n(-nb gpu -pme cpu)", "08: Full GPU-Resident\n(-nb/pme/update gpu)"]
    x2 = np.arange(2)
    d2h_k = [nsys["partial"]["d2h_calls"] / 1000.0, nsys["resident"]["d2h_calls"] / 1000.0]
    h2d_k = [nsys["partial"]["h2d_calls"] / 1000.0, nsys["resident"]["h2d_calls"] / 1000.0]
    tot_calls = [int(nsys["partial"]["total_calls"]), int(nsys["resident"]["total_calls"])]
    tot_s = [nsys["partial"]["total_s"], nsys["resident"]["total_s"]]

    w_bar = 0.28
    pos_calls = x2 - w_bar * 0.60
    pos_time = x2 + w_bar * 0.60

    ax2.bar(pos_calls, d2h_k, width=w_bar, color=ROSE, edgecolor=BG_DARK, linewidth=1.1,
            label="D2H Memcpy Calls (k)", zorder=3)
    ax2.bar(pos_calls, h2d_k, width=w_bar, bottom=d2h_k, color=AMBER, edgecolor=BG_DARK, linewidth=1.1,
            label="H2D Memcpy Calls (k)", zorder=3)

    ax2_r = ax2.twinx()
    ax2_r.spines["top"].set_visible(False)
    ax2_r.spines["left"].set_visible(False)
    ax2_r.spines["bottom"].set_visible(False)
    ax2_r.spines["right"].set_color(SKY)
    ax2_r.tick_params(colors=SKY, labelsize=10.5)
    ax2_r.grid(False)

    ax2_r.bar(
        pos_time, tot_s, width=w_bar, color=SKY, edgecolor=BG_DARK, linewidth=1.1,
        label="Total PCIe Memcpy Time (s)", zorder=3,
    )

    ax2.set_ylim(0, 72)
    ax2_r.set_ylim(0, 6.3)

    # Bar value annotations
    for i in range(2):
        total_k = d2h_k[i] + h2d_k[i]
        ax2.text(
            pos_calls[i], total_k + 1.5,
            f"{tot_calls[i]:,}\ncalls",
            ha="center", va="bottom", fontsize=9.5, fontweight="bold", color=AMBER if i == 0 else EMERALD,
        )
        # Inside segment labels for Partial GPU
        if d2h_k[i] > 10:
            ax2.text(pos_calls[i], d2h_k[i] * 0.5, f"D2H\n{int(nsys['partial']['d2h_calls']):,}",
                     ha="center", va="center", fontsize=8.4, fontweight="bold", color=BG_DARK, zorder=4)
        if h2d_k[i] > 10:
            ax2.text(pos_calls[i], d2h_k[i] + h2d_k[i] * 0.5, f"H2D\n{int(nsys['partial']['h2d_calls']):,}",
                     ha="center", va="center", fontsize=8.4, fontweight="bold", color=BG_DARK, zorder=4)

        ax2_r.text(
            pos_time[i], tot_s[i] + 0.14,
            f"{tot_s[i]:.2f} s",
            ha="center", va="bottom", fontsize=10.0, fontweight="bold", color=SKY,
        )

    # Reduction callout badge placed cleanly in middle-right above the 08 bars
    call_ratio = tot_calls[0] / tot_calls[1]
    time_ratio = tot_s[0] / tot_s[1]
    ax2.annotate(
        f"Eliminating CPU↔GPU Ping-Pong:\n"
        f"{call_ratio:.1f}× fewer copies ({tot_calls[0]:,} → {tot_calls[1]:,})\n"
        f"{time_ratio:.1f}× less time ({tot_s[0]:.2f} s → {tot_s[1]:.2f} s)",
        xy=(pos_calls[1], d2h_k[1] + h2d_k[1] + 9.5),
        xytext=(0.98, 40.0),
        ha="center", va="center", fontsize=8.8, fontweight="bold", color=EMERALD,
        bbox=dict(boxstyle="round,pad=0.35", facecolor=BG_DARK, edgecolor=EMERALD, lw=1.2),
        arrowprops=dict(arrowstyle="-|>,head_width=0.35,head_length=0.6", color=EMERALD, lw=1.7),
        zorder=7,
    )

    ax2.set_xticks(x2)
    ax2.set_xticklabels(modes, fontsize=9.8, fontweight="bold")
    ax2.set_xlim(-0.48, 1.62)
    ax2.set_ylabel("PCIe Transfer Calls  [Thousands]", fontsize=11, fontweight="bold", labelpad=8)
    ax2_r.set_ylabel("PCIe Memcpy Time  [s]", fontsize=11, fontweight="bold", color=SKY, labelpad=8)
    ax2.set_title("nsys PCIe Transfers: Calls & Time Reduction", fontsize=12.5, fontweight="bold", pad=12)

    # Combined legend placed cleanly at upper right above the low 08 bars
    h1, l1 = ax2.get_legend_handles_labels()
    h2, l2 = ax2_r.get_legend_handles_labels()
    leg2 = ax2.legend(
        h1 + h2, l1 + l2, loc="upper right", frameon=True,
        facecolor=BG_DARK, edgecolor=SPINE_COL, fontsize=8.6,
    )
    for text in leg2.get_texts():
        text.set_color(TEXT_SUB)

    fig.suptitle(
        "GROMACS on NVIDIA A100 80GB PCIe: Eliminating the PCIe Bottleneck (rkgpu001)",
        fontsize=14.5, fontweight="bold", y=0.97, color=TEXT_MAIN,
    )
    fig.text(
        0.5, 0.91,
        "Sources: reference_results/gromacs/gromacs_gpu_summary.csv & nsys_a100_summary.txt  |  20,000 steps, 98,319 atoms",
        ha="center", va="center", fontsize=10.0, color=TEXT_MUTED,
    )

    plt.tight_layout(rect=[0, 0, 1, 0.88])
    out = ASSETS_DIR / "04_gromacs_a100_offload.png"
    fig.savefig(out, dpi=300)
    plt.close(fig)
    return out


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    generated = [
        generate_roofline_contrast(),
        generate_openfoam_scaling(),
        generate_gromacs_hybrid_wallcycle(),
        generate_gromacs_a100_offload(),
    ]
    for path in generated:
        print(f"Generated: {path} ({path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
