#!/usr/bin/env python3
"""Parse GROMACS md.log performance (ns/day) and Wallcycle Accounting tables.

Uses Python 3.8+ standard library for parsing, terminal tables, ASCII bar
charts, and CSV export. Generates PNG plots via --plot if matplotlib is present.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence

PERF_RE = re.compile(
    r"^\s*Performance:\s+([0-9]+(?:\.[0-9]+)?)\s+([0-9]+(?:\.[0-9]+)?)",
    re.MULTILINE,
)
TIME_RE = re.compile(
    r"^\s*Time:\s+([0-9]+(?:\.[0-9]+)?)\s+([0-9]+(?:\.[0-9]+)?)",
    re.MULTILINE,
)
MPI_THREADS_RE = re.compile(
    r"(?:Using\s+(\d+)\s+MPI\s+(?:thread|process)|On\s+(\d+)\s+MPI\s+rank)",
    re.IGNORECASE,
)
OMP_THREADS_RE = re.compile(
    r"(?:Using\s+(\d+)\s+OpenMP\s+thread|each\s+using\s+(\d+)\s+OpenMP\s+thread)",
    re.IGNORECASE,
)
SIMD_RE = re.compile(r"SIMD instructions:\s*(.+)")
VERSION_RE = re.compile(r"GROMACS version:\s*(.+)")
GPU_SELECTED_RE = re.compile(r"(\d+)\s+GPU[s]?\s+selected", re.IGNORECASE)

WALLCYCLE_HEADER = "R E A L   C Y C L E   A N D   T I M E   A C C O U N T I N G"
WALLCYCLE_ROW_RE = re.compile(
    r"^\s*([A-Za-z0-9 .+/_*-]+?)\s{2,}(?:(?:\d+\s+){0,3})?"
    r"([0-9]+(?:\.[0-9]+)?)\s+([0-9]+(?:\.[0-9]+)?)\s+([0-9]+(?:\.[0-9]+)?)\s*$"
)
WAIT_KEYS = (
    "Wait + Comm. F",
    "Wait + Comm. X",
    "Wait + Recv. PME F",
    "PME wait for PP",
    "Wait GPU NB nonloc.",
    "Wait GPU NB local",
)
PME_KEYS = ("PME mesh", "PME GPU mesh")


@dataclass
class GROMACSRun:
    """Parsed metrics and wallcycle percentages from a GROMACS md.log file."""

    label: str
    log_path: Path
    version: str
    simd: str
    mpi_ranks: int
    omp_threads: int
    gpus_selected: int
    ns_per_day: float
    hour_per_ns: float
    core_time_s: Optional[float]
    wall_time_s: Optional[float]
    wallcycle_pct: Dict[str, float] = field(default_factory=dict)
    speedup: float = 1.0

    @property
    def hybrid_tag(self) -> str:
        return f"{self.mpi_ranks}x{self.omp_threads}"

    def pct(self, *names: str) -> float:
        """Sum matching wallcycle categories safely."""
        return sum(self.wallcycle_pct.get(name, 0.0) for name in names)


def infer_label(path: Path) -> str:
    if path.name == "md.log" and path.parent.name not in ("", "."):
        return path.parent.name
    return path.stem


def resolve_mdlogs(inputs: Sequence[str]) -> List[Path]:
    resolved: List[Path] = []
    for raw in inputs:
        p = Path(raw)
        if p.is_dir():
            candidate = p / "md.log"
            if candidate.is_file():
                resolved.append(candidate)
            else:
                resolved.extend(sorted(p.glob("*.log")))
        elif p.is_file():
            resolved.append(p)
        else:
            print(f"[WARN] Skipping missing path: {raw}", file=sys.stderr)
    return resolved


def parse_wallcycle_table(text: str) -> Dict[str, float]:
    """Extract % time rows from the Real Cycle and Time Accounting section(s).

    When separate PME ranks are used (-npme), GROMACS prints an 'On X PP ranks'
    table followed by an 'On Y PME ranks' table. We parse the primary table and
    supplement any missing PME keys from the secondary PME-rank table.
    """
    idx = text.find(WALLCYCLE_HEADER)
    if idx == -1:
        return {}

    block = text[idx:]
    pct_map: Dict[str, float] = {}
    in_table = False
    tables_seen = 0
    for line in block.splitlines()[1:]:
        stripped = line.strip()
        if stripped.startswith(("Core t (s)", "Performance:")):
            break
        if stripped.startswith("---"):
            in_table = True
            continue
        if stripped.startswith("Total"):
            in_table = False
            tables_seen += 1
            continue
        if not in_table or not stripped or stripped.startswith("Breakdown of PME"):
            continue
        m = WALLCYCLE_ROW_RE.match(line)
        if m:
            name = " ".join(m.group(1).split()).rstrip(" *")
            if tables_seen == 0 or name not in pct_map:
                pct_map[name] = float(m.group(4))
    return pct_map


def _first_group(match: Optional[re.Match[str]], default: int = 1) -> int:
    if not match:
        return default
    for g in match.groups():
        if g is not None:
            return int(g)
    return default


def parse_mdlog(path: Path, label: Optional[str] = None) -> GROMACSRun:
    """Parse performance, hardware/parallelism config, and wallcycle breakdown."""
    text = path.read_text(encoding="utf-8", errors="replace")

    perf_m = PERF_RE.search(text)
    if not perf_m:
        raise ValueError(f"No 'Performance:' line found in {path}")

    ns_per_day = float(perf_m.group(1))
    hour_per_ns = float(perf_m.group(2))

    time_m = TIME_RE.search(text)
    core_time_s = float(time_m.group(1)) if time_m else None
    wall_time_s = float(time_m.group(2)) if time_m else None

    mpi_m = MPI_THREADS_RE.search(text)
    omp_m = OMP_THREADS_RE.search(text)
    simd_m = SIMD_RE.search(text)
    ver_m = VERSION_RE.search(text)
    gpu_m = GPU_SELECTED_RE.search(text)

    return GROMACSRun(
        label=label or infer_label(path),
        log_path=path,
        version=ver_m.group(1).strip() if ver_m else "unknown",
        simd=simd_m.group(1).strip() if simd_m else "unknown",
        mpi_ranks=_first_group(mpi_m, 1),
        omp_threads=_first_group(omp_m, 1),
        gpus_selected=int(gpu_m.group(1)) if gpu_m else 0,
        ns_per_day=ns_per_day,
        hour_per_ns=hour_per_ns,
        core_time_s=core_time_s,
        wall_time_s=wall_time_s,
        wallcycle_pct=parse_wallcycle_table(text),
    )


def compute_speedups(runs: List[GROMACSRun], baseline_idx: int = 0) -> None:
    if not runs:
        return
    base_perf = runs[baseline_idx].ns_per_day
    for run in runs:
        run.speedup = (run.ns_per_day / base_perf) if base_perf > 0 else 0.0


def print_summary(runs: Sequence[GROMACSRun]) -> None:
    header = (
        f"{'Run Label':<28} {'MPIxOMP':>8} {'GPU':>3} {'ns/day':>9} "
        f"{'Wall(s)':>8} {'Force%':>7} {'Wait/Comm%':>10} {'PME%':>7} {'Speedup':>8}"
    )
    print("\n" + "=" * len(header))
    print("GROMACS Performance & Wallcycle Summary")
    print("=" * len(header))
    print(header)
    print("-" * len(header))
    for r in runs:
        wall_s = f"{r.wall_time_s:.2f}" if r.wall_time_s is not None else "-"
        force_p = r.pct("Force")
        wait_p = r.pct(*WAIT_KEYS)
        pme_p = r.pct(*PME_KEYS)
        print(
            f"{r.label:<28} {r.hybrid_tag:>8} {r.gpus_selected:>3} {r.ns_per_day:>9.2f} "
            f"{wall_s:>8} {force_p:>6.1f}% {wait_p:>9.1f}% {pme_p:>6.1f}% {r.speedup:>7.2f}x"
        )
    print("=" * len(header))

    max_perf = max((r.ns_per_day for r in runs), default=1.0) or 1.0
    bar_width = 32
    print("\nThroughput Comparison (ns/day, higher is better):")
    for r in runs:
        filled = max(1, int(round((r.ns_per_day / max_perf) * bar_width)))
        print(f"  {r.label:<26} |{'#' * filled:<{bar_width}}| {r.ns_per_day:.2f} ns/day ({r.speedup:.2f}x)")
    print()


def write_csv(runs: Sequence[GROMACSRun], csv_path: Path) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "label",
        "version",
        "simd",
        "mpi_ranks",
        "omp_threads",
        "gpus_selected",
        "ns_per_day",
        "hour_per_ns",
        "core_time_s",
        "wall_time_s",
        "speedup",
        "neighbor_search_pct",
        "force_pct",
        "wait_comm_pct",
        "pme_mesh_pct",
        "update_constraints_pct",
        "log_path",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in runs:
            writer.writerow(
                {
                    "label": r.label,
                    "version": r.version,
                    "simd": r.simd,
                    "mpi_ranks": r.mpi_ranks,
                    "omp_threads": r.omp_threads,
                    "gpus_selected": r.gpus_selected,
                    "ns_per_day": f"{r.ns_per_day:.4f}",
                    "hour_per_ns": f"{r.hour_per_ns:.4f}",
                    "core_time_s": f"{r.core_time_s:.3f}" if r.core_time_s is not None else "",
                    "wall_time_s": f"{r.wall_time_s:.3f}" if r.wall_time_s is not None else "",
                    "speedup": f"{r.speedup:.4f}",
                    "neighbor_search_pct": f"{r.pct('Neighbor search'):.2f}",
                    "force_pct": f"{r.pct('Force'):.2f}",
                    "wait_comm_pct": f"{r.pct(*WAIT_KEYS):.2f}",
                    "pme_mesh_pct": f"{r.pct(*PME_KEYS):.2f}",
                    "update_constraints_pct": f"{r.pct('Update', 'Constraints'):.2f}",
                    "log_path": str(r.log_path),
                }
            )
    print(f"[INFO] Wrote CSV summary: {csv_path}")


def write_svg(runs: Sequence[GROMACSRun], svg_path: Path) -> None:
    """Write a standalone zero-dependency SVG throughput & wallcycle chart."""
    width, height = 900, 400
    pad_l, pad_r, pad_t, pad_b = 60, 30, 55, 85
    chart_w = (width - pad_l - pad_r - 70) // 2
    chart_h = height - pad_t - pad_b
    max_perf = max((r.ns_per_day for r in runs), default=1.0) or 1.0
    n = max(1, len(runs))
    step = chart_w / n
    bar_w = step * 0.62

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'style="background:#ffffff;font-family:sans-serif">',
        '<text x="450" y="26" text-anchor="middle" font-size="16" font-weight="bold" fill="#1a202c">'
        'GROMACS Throughput &amp; Wallcycle Breakdown</text>',
        f'<text x="{pad_l + chart_w/2:.1f}" y="45" text-anchor="middle" font-size="12" fill="#2d3748">'
        'Throughput (ns/day, higher is better)</text>',
        f'<text x="{pad_l + chart_w + 70 + chart_w/2:.1f}" y="45" text-anchor="middle" font-size="12" fill="#2d3748">'
        'Wallcycle Share (%): Force / PME / Wait+Comm / Other</text>',
    ]

    x0 = pad_l
    lines.append(
        f'<line x1="{x0}" y1="{pad_t}" x2="{x0}" y2="{pad_t + chart_h}" stroke="#cbd5e0"/>'
        f'<line x1="{x0}" y1="{pad_t + chart_h}" x2="{x0 + chart_w}" y2="{pad_t + chart_h}" stroke="#4a5568"/>'
    )
    for i, r in enumerate(runs):
        bh = (r.ns_per_day / max_perf) * (chart_h * 0.9)
        bx = x0 + i * step + (step - bar_w) / 2
        by = pad_t + chart_h - bh
        lbl = r.label[:18]
        lines.append(
            f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" fill="#2b6cb0" rx="3"/>'
            f'<text x="{bx + bar_w/2:.1f}" y="{by - 5:.1f}" text-anchor="middle" font-size="10" fill="#1a202c">'
            f'{r.ns_per_day:.1f}</text>'
            f'<text x="{bx + bar_w/2:.1f}" y="{pad_t + chart_h + 15}" text-anchor="end" '
            f'transform="rotate(-20 {bx + bar_w/2:.1f},{pad_t + chart_h + 15})" font-size="10" fill="#4a5568">{lbl}</text>'
        )

    x1 = pad_l + chart_w + 70
    lines.append(
        f'<line x1="{x1}" y1="{pad_t}" x2="{x1}" y2="{pad_t + chart_h}" stroke="#cbd5e0"/>'
        f'<line x1="{x1}" y1="{pad_t + chart_h}" x2="{x1 + chart_w}" y2="{pad_t + chart_h}" stroke="#4a5568"/>'
    )
    colors = ["#3182ce", "#38a169", "#e53e3e", "#a0aec0"]
    for i, r in enumerate(runs):
        force_v = r.pct("Force")
        pme_v = r.pct(*PME_KEYS)
        wait_v = r.pct(*WAIT_KEYS)
        other_v = max(0.0, 100.0 - (force_v + pme_v + wait_v))
        bx = x1 + i * step + (step - bar_w) / 2
        cur_y = pad_t + chart_h
        for seg, col in zip([force_v, pme_v, wait_v, other_v], colors):
            sh = (min(seg, 100.0) / 100.0) * (chart_h * 0.92)
            cur_y -= sh
            if sh > 0.5:
                lines.append(f'<rect x="{bx:.1f}" y="{cur_y:.1f}" width="{bar_w:.1f}" height="{sh:.1f}" fill="{col}"/>')
        lbl = r.label[:18]
        lines.append(
            f'<text x="{bx + bar_w/2:.1f}" y="{pad_t + chart_h + 15}" text-anchor="end" '
            f'transform="rotate(-20 {bx + bar_w/2:.1f},{pad_t + chart_h + 15})" font-size="10" fill="#4a5568">{lbl}</text>'
        )

    # Legend
    lx = x1
    for idx, (name, col) in enumerate(zip(["Force", "PME", "Wait/Comm", "Other"], colors)):
        rx = lx + idx * 82
        lines.append(
            f'<rect x="{rx}" y="{height - 20}" width="10" height="10" fill="{col}"/>'
            f'<text x="{rx + 14}" y="{height - 11}" font-size="10" fill="#2d3748">{name}</text>'
        )

    lines.append("</svg>")
    svg_path.parent.mkdir(parents=True, exist_ok=True)
    svg_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[INFO] Saved SVG plot: {svg_path}")


def write_plot(runs: Sequence[GROMACSRun], plot_path: Path) -> None:
    if plot_path.suffix.lower() == ".svg":
        write_svg(runs, plot_path)
        return

    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        svg_fallback = plot_path.with_suffix(".svg")
        print(
            f"[INFO] matplotlib not installed; writing zero-dependency SVG plot instead: {svg_fallback}",
            file=sys.stderr,
        )
        write_svg(runs, svg_fallback)
        return

    labels = [r.label for r in runs]
    throughputs = [r.ns_per_day for r in runs]
    x = list(range(len(labels)))

    force_vals = [r.pct("Force") for r in runs]
    pme_vals = [r.pct(*PME_KEYS) for r in runs]
    wait_vals = [r.pct(*WAIT_KEYS) for r in runs]
    other_vals = [max(0.0, 100.0 - (f + p + w)) for f, p, w in zip(force_vals, pme_vals, wait_vals)]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))

    bars = ax1.bar(x, throughputs, color="#2b6cb0")
    ax1.set_title("GROMACS Throughput (Higher is Better)")
    ax1.set_ylabel("Performance (ns/day)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, rotation=20, ha="right")
    ax1.grid(axis="y", linestyle="--", alpha=0.4)
    for bar, val in zip(bars, throughputs):
        ax1.text(bar.get_x() + bar.get_width() / 2, val, f"{val:.1f}", ha="center", va="bottom", fontsize=8)

    ax2.bar(x, force_vals, label="Force", color="#3182ce")
    ax2.bar(x, pme_vals, bottom=force_vals, label="PME mesh", color="#38a169")
    bottom2 = [f + p for f, p in zip(force_vals, pme_vals)]
    ax2.bar(x, wait_vals, bottom=bottom2, label="Wait / Comm", color="#e53e3e")
    bottom3 = [b + w for b, w in zip(bottom2, wait_vals)]
    ax2.bar(x, other_vals, bottom=bottom3, label="Neighbor/Update/Rest", color="#a0aec0")
    ax2.set_title("Wallcycle Time Breakdown (%)")
    ax2.set_ylabel("Wall Time (%)")
    ax2.set_ylim(0, 105)
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, rotation=20, ha="right")
    ax2.legend(loc="upper right", fontsize=8)

    fig.tight_layout()
    plot_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(plot_path, dpi=150)
    plt.close(fig)
    print(f"[INFO] Saved plot: {plot_path}")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Parse GROMACS md.log files and summarize wallcycle metrics.")
    parser.add_argument("logs", nargs="+", help="GROMACS md.log files or run directories")
    parser.add_argument("--baseline", type=int, default=0, help="0-based index of baseline run (default: 0)")
    parser.add_argument("--csv", type=Path, help="Optional path to save CSV summary")
    parser.add_argument("--plot", type=Path, help="Optional path to save PNG plot (requires matplotlib)")
    args = parser.parse_args(argv)

    log_paths = resolve_mdlogs(args.logs)
    if not log_paths:
        print("[ERROR] No valid md.log files found.", file=sys.stderr)
        return 1

    runs: List[GROMACSRun] = []
    for p in log_paths:
        try:
            runs.append(parse_mdlog(p))
        except ValueError as exc:
            print(f"[WARN] {exc}", file=sys.stderr)

    if not runs:
        print("[ERROR] Failed to parse performance data from any input file.", file=sys.stderr)
        return 1

    baseline_idx = max(0, min(args.baseline, len(runs) - 1))
    compute_speedups(runs, baseline_idx=baseline_idx)
    print_summary(runs)

    if args.csv:
        write_csv(runs, args.csv)
    if args.plot:
        write_plot(runs, args.plot)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
