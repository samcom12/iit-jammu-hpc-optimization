#!/usr/bin/env python3
"""Parse OpenFOAM solver logs, compute speedup vs. baseline, and export CSV/plots.

Works with Python 3.8+ standard library out of the box (prints formatted table
and ASCII bar chart, writes CSV). If matplotlib is installed, also saves a PNG
comparison chart via --plot.
"""

from __future__ import annotations

import argparse
import csv
import re
import statistics
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence

EXEC_CLOCK_RE = re.compile(
    r"ExecutionTime\s*=\s*([0-9]+(?:\.[0-9]+)?)\s*s\s+ClockTime\s*=\s*([0-9]+(?:\.[0-9]+)?)\s*s"
)
NPROCS_RE = re.compile(r"^nProcs\s*:\s*(\d+)", re.MULTILINE)
TIME_STEP_RE = re.compile(r"^Time\s*=\s*([0-9]+(?:\.[0-9eE+-]+)?)\s*$", re.MULTILINE)
PERF_IPC_RE = re.compile(r"#\s*([0-9]+(?:\.[0-9]+)?)\s+insn per cycle")
PERF_MISS_RE = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*%\s+of all LL-cache hits")


@dataclass
class OpenFOAMRun:
    """Parsed metrics from a single OpenFOAM solver log."""

    label: str
    log_path: Path
    nprocs: Optional[int]
    iterations: int
    exec_time_s: float
    clock_time_s: float
    avg_step_s: Optional[float]
    ipc: Optional[float]
    llc_miss_pct: Optional[float]
    completed: bool
    speedup: float = 1.0


def infer_label(path: Path) -> str:
    """Derive a concise human-readable run label from a log path."""
    if path.name.startswith("log.") and path.parent.name not in ("", "."):
        return path.parent.name
    return path.stem


def resolve_log_paths(inputs: Sequence[str]) -> List[Path]:
    """Expand log file paths or run directories containing log.simpleFoam."""
    resolved: List[Path] = []
    for raw in inputs:
        p = Path(raw)
        if p.is_dir():
            candidate = p / "log.simpleFoam"
            if candidate.is_file():
                resolved.append(candidate)
            else:
                resolved.extend(sorted(p.glob("*.log")))
        elif p.is_file():
            resolved.append(p)
        else:
            print(f"[WARN] Skipping missing path: {raw}", file=sys.stderr)
    return resolved


def parse_openfoam_log(path: Path, label: Optional[str] = None) -> OpenFOAMRun:
    """Extract runtime, rank count, step deltas, and optional perf counters."""
    text = path.read_text(encoding="utf-8", errors="replace")

    nprocs_match = NPROCS_RE.search(text)
    nprocs = int(nprocs_match.group(1)) if nprocs_match else None

    exec_matches = [
        (float(m.group(1)), float(m.group(2))) for m in EXEC_CLOCK_RE.finditer(text)
    ]
    if not exec_matches:
        raise ValueError(f"No 'ExecutionTime = ... ClockTime = ...' lines found in {path}")

    exec_times = [e for e, _ in exec_matches]
    final_exec, final_clock = exec_matches[-1]

    # Per-iteration delta execution time (skip first setup step if multiple steps exist)
    step_deltas = [b - a for a, b in zip(exec_times, exec_times[1:]) if b >= a]
    avg_step = statistics.mean(step_deltas) if step_deltas else None

    iterations = len(TIME_STEP_RE.findall(text)) or len(exec_matches)
    completed = bool(re.search(r"^\s*End\s*$", text, re.MULTILINE))

    ipc_match = PERF_IPC_RE.search(text)
    miss_match = PERF_MISS_RE.search(text)

    return OpenFOAMRun(
        label=label or infer_label(path),
        log_path=path,
        nprocs=nprocs,
        iterations=iterations,
        exec_time_s=final_exec,
        clock_time_s=final_clock,
        avg_step_s=avg_step,
        ipc=float(ipc_match.group(1)) if ipc_match else None,
        llc_miss_pct=float(miss_match.group(1)) if miss_match else None,
        completed=completed,
    )


def compute_speedups(runs: List[OpenFOAMRun], baseline_idx: int = 0) -> None:
    """Compute speedup relative to runs[baseline_idx].exec_time_s in place."""
    if not runs:
        return
    base_time = runs[baseline_idx].exec_time_s
    for run in runs:
        run.speedup = (base_time / run.exec_time_s) if run.exec_time_s > 0 else 0.0


def print_summary(runs: Sequence[OpenFOAMRun]) -> None:
    """Print an aligned summary table and ASCII speedup bar chart."""
    header = (
        f"{'Run Label':<32} {'Ranks':>5} {'Iters':>5} {'Exec(s)':>9} "
        f"{'Clock(s)':>9} {'ms/iter':>8} {'Speedup':>8} {'Status':>7}"
    )
    print("\n" + "=" * len(header))
    print("OpenFOAM Execution Summary")
    print("=" * len(header))
    print(header)
    print("-" * len(header))
    for r in runs:
        ranks_s = str(r.nprocs) if r.nprocs is not None else "-"
        step_ms = f"{r.avg_step_s * 1000.0:.2f}" if r.avg_step_s is not None else "-"
        status = "OK" if r.completed else "PARTIAL"
        print(
            f"{r.label:<32} {ranks_s:>5} {r.iterations:>5} {r.exec_time_s:>9.2f} "
            f"{r.clock_time_s:>9.2f} {step_ms:>8} {r.speedup:>7.2f}x {status:>7}"
        )
    print("=" * len(header))

    max_speedup = max((r.speedup for r in runs), default=1.0) or 1.0
    bar_width = 32
    print("\nSpeedup vs. Baseline (higher is better):")
    for r in runs:
        filled = max(1, int(round((r.speedup / max_speedup) * bar_width)))
        print(f"  {r.label:<30} |{'#' * filled:<{bar_width}}| {r.speedup:.2f}x ({r.exec_time_s:.2f}s)")
    print()


def write_csv(runs: Sequence[OpenFOAMRun], csv_path: Path) -> None:
    """Export parsed OpenFOAM metrics to CSV."""
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "label",
        "nprocs",
        "iterations",
        "exec_time_s",
        "clock_time_s",
        "avg_step_s",
        "speedup",
        "ipc",
        "llc_miss_pct",
        "completed",
        "log_path",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in runs:
            writer.writerow(
                {
                    "label": r.label,
                    "nprocs": r.nprocs if r.nprocs is not None else "",
                    "iterations": r.iterations,
                    "exec_time_s": f"{r.exec_time_s:.4f}",
                    "clock_time_s": f"{r.clock_time_s:.4f}",
                    "avg_step_s": f"{r.avg_step_s:.6f}" if r.avg_step_s is not None else "",
                    "speedup": f"{r.speedup:.4f}",
                    "ipc": f"{r.ipc:.3f}" if r.ipc is not None else "",
                    "llc_miss_pct": f"{r.llc_miss_pct:.2f}" if r.llc_miss_pct is not None else "",
                    "completed": r.completed,
                    "log_path": str(r.log_path),
                }
            )
    print(f"[INFO] Wrote CSV summary: {csv_path}")


def write_svg(runs: Sequence[OpenFOAMRun], svg_path: Path) -> None:
    """Write a standalone zero-dependency SVG speedup & execution-time chart."""
    width, height = 860, 380
    pad_l, pad_r, pad_t, pad_b = 60, 30, 50, 80
    chart_w = (width - pad_l - pad_r - 60) // 2
    chart_h = height - pad_t - pad_b
    max_t = max((r.exec_time_s for r in runs), default=1.0) or 1.0
    max_s = max((r.speedup for r in runs), default=1.0) or 1.0
    n = max(1, len(runs))
    step = chart_w / n
    bar_w = step * 0.62

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'style="background:#ffffff;font-family:sans-serif">',
        '<text x="430" y="26" text-anchor="middle" font-size="16" font-weight="bold" fill="#1a202c">'
        'OpenFOAM Solver Performance Comparison</text>',
        f'<text x="{pad_l + chart_w/2:.1f}" y="44" text-anchor="middle" font-size="12" fill="#2d3748">'
        'Execution Time (s, lower is better)</text>',
        f'<text x="{pad_l + chart_w + 60 + chart_w/2:.1f}" y="44" text-anchor="middle" font-size="12" fill="#2d3748">'
        'Speedup vs. Baseline (x, higher is better)</text>',
    ]
    for panel_idx, (vals, vmax, color, fmt, x0) in enumerate([
        ([r.exec_time_s for r in runs], max_t, "#2b6cb0", "{:.1f}s", pad_l),
        ([r.speedup for r in runs], max_s, "#2f855a", "{:.2f}x", pad_l + chart_w + 60),
    ]):
        lines.append(
            f'<line x1="{x0}" y1="{pad_t}" x2="{x0}" y2="{pad_t + chart_h}" stroke="#cbd5e0"/>'
            f'<line x1="{x0}" y1="{pad_t + chart_h}" x2="{x0 + chart_w}" y2="{pad_t + chart_h}" stroke="#4a5568"/>'
        )
        for i, (r, val) in enumerate(zip(runs, vals)):
            bh = (val / vmax) * (chart_h * 0.9)
            bx = x0 + i * step + (step - bar_w) / 2
            by = pad_t + chart_h - bh
            lbl = r.label[:18]
            lines.append(
                f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" fill="{color}" rx="3"/>'
                f'<text x="{bx + bar_w/2:.1f}" y="{by - 5:.1f}" text-anchor="middle" font-size="10" fill="#1a202c">'
                f'{fmt.format(val)}</text>'
                f'<text x="{bx + bar_w/2:.1f}" y="{pad_t + chart_h + 15}" text-anchor="end" '
                f'transform="rotate(-20 {bx + bar_w/2:.1f},{pad_t + chart_h + 15})" font-size="10" fill="#4a5568">{lbl}</text>'
            )
    lines.append("</svg>")
    svg_path.parent.mkdir(parents=True, exist_ok=True)
    svg_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[INFO] Saved SVG plot: {svg_path}")


def write_plot(runs: Sequence[OpenFOAMRun], plot_path: Path) -> None:
    """Generate a dual-panel Execution Time & Speedup PNG/SVG plot."""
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
    exec_times = [r.exec_time_s for r in runs]
    speedups = [r.speedup for r in runs]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.8))
    x = range(len(labels))

    bars1 = ax1.bar(x, exec_times, color="#2b6cb0")
    ax1.set_title("OpenFOAM Solver Execution Time (Lower is Better)")
    ax1.set_ylabel("ExecutionTime (s)")
    ax1.set_xticks(list(x))
    ax1.set_xticklabels(labels, rotation=20, ha="right")
    ax1.grid(axis="y", linestyle="--", alpha=0.4)
    for bar, val in zip(bars1, exec_times):
        ax1.text(bar.get_x() + bar.get_width() / 2, val, f"{val:.1f}s", ha="center", va="bottom", fontsize=8)

    bars2 = ax2.bar(x, speedups, color="#2f855a")
    ax2.axhline(1.0, color="#718096", linestyle="--", linewidth=1)
    ax2.set_title("Speedup Relative to Baseline")
    ax2.set_ylabel("Speedup (x)")
    ax2.set_xticks(list(x))
    ax2.set_xticklabels(labels, rotation=20, ha="right")
    ax2.grid(axis="y", linestyle="--", alpha=0.4)
    for bar, val in zip(bars2, speedups):
        ax2.text(bar.get_x() + bar.get_width() / 2, val, f"{val:.2f}x", ha="center", va="bottom", fontsize=8)

    fig.tight_layout()
    plot_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(plot_path, dpi=150)
    plt.close(fig)
    print(f"[INFO] Saved plot: {plot_path}")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Parse OpenFOAM log timing and compute speedup.")
    parser.add_argument("logs", nargs="+", help="OpenFOAM log files or run directories")
    parser.add_argument("--baseline", type=int, default=0, help="0-based index of baseline run (default: 0)")
    parser.add_argument("--csv", type=Path, help="Optional path to save CSV summary")
    parser.add_argument("--plot", type=Path, help="Optional path to save PNG plot (requires matplotlib)")
    args = parser.parse_args(argv)

    log_paths = resolve_log_paths(args.logs)
    if not log_paths:
        print("[ERROR] No valid OpenFOAM log files found.", file=sys.stderr)
        return 1

    runs: List[OpenFOAMRun] = []
    for p in log_paths:
        try:
            runs.append(parse_openfoam_log(p))
        except ValueError as exc:
            print(f"[WARN] {exc}", file=sys.stderr)

    if not runs:
        print("[ERROR] Failed to parse timing data from any input file.", file=sys.stderr)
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
