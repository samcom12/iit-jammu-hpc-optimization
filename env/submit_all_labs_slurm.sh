#!/usr/bin/env bash
# ==============================================================================
# Zero-Intervention Workshop Slurm Launcher (Benchmarks + Profilers)
# ==============================================================================
# Prepares shared offline datasets ONCE on the submission node (preventing races
# between parallel Slurm jobs) and submits Lab 1 (OpenFOAM) & Lab 2 (GROMACS)
# benchmark and profiler jobs to Slurm.
#
# Usage:
#   ./env/submit_all_labs_slurm.sh [OPTIONS]
#
# Options:
#   --with-profilers        Also submit dedicated VTune/Advisor and Nsight Slurm jobs
#   --cpu-only              Skip GPU partition jobs
#   --partition-cpu PART    Override CPU Slurm partition (default: cpu)
#   --partition-gpu PART    Override GPU Slurm partition (default: gpu)
#   --dry-run               Print exact sbatch commands without submitting
#   -h, --help              Show this help
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

WITH_PROFILERS=0
CPU_ONLY=0
PART_CPU="cpu"
PART_GPU="gpu"
DRY_RUN=0

while [[ $# -gt 0 ]]; do
    case "$1" in
        --with-profilers)  WITH_PROFILERS=1; shift ;;
        --cpu-only)        CPU_ONLY=1; shift ;;
        --partition-cpu)   PART_CPU="$2"; shift 2 ;;
        --partition-gpu)   PART_GPU="$2"; shift 2 ;;
        --dry-run)         DRY_RUN=1; shift ;;
        -h|--help)
            grep '^#' "$0" | sed -n '2,20p' | sed 's/^# \{0,1\}//'
            exit 0
            ;;
        *)
            echo "[ERROR] Unknown option: $1" >&2
            exit 1
            ;;
    esac
done

echo "=== IIT Jammu HPC Workshop Zero-Intervention Slurm Launcher ==="
cd "$REPO_ROOT"

if [[ "$DRY_RUN" -eq 0 ]]; then
    # 1. Verify toolchain once cleanly
    "${SCRIPT_DIR}/preflight_check.sh" --prepare-inputs
else
    echo "[DRY-RUN] ./env/preflight_check.sh --prepare-inputs"
fi

submit_job() {
    local desc="$1"
    local part="$2"
    local script_path="$3"
    shift 3
    if [[ "$DRY_RUN" -eq 1 ]]; then
        echo "[DRY-RUN] sbatch --partition=${part} ${script_path}  (${desc})"
        return 0
    fi
    local out
    out=$(sbatch --partition="$part" "$script_path")
    echo "[SUBMITTED] ${desc} -> ${out}"
}

echo ""
echo "=== Submitting Benchmark Jobs ==="
submit_job "Lab 1: OpenFOAM Benchmark + GAMG" "$PART_CPU" "${REPO_ROOT}/01_openfoam_lab/scripts/submit_slurm.sh"
submit_job "Lab 2: GROMACS CPU Hybrid Sweep"  "$PART_CPU" "${REPO_ROOT}/02_gromacs_lab/scripts/submit_slurm_cpu.sh"
if [[ "$CPU_ONLY" -eq 0 ]]; then
    submit_job "Lab 2: GROMACS A100 GPU Offload" "$PART_GPU" "${REPO_ROOT}/02_gromacs_lab/scripts/submit_slurm_gpu.sh"
fi

if [[ "$WITH_PROFILERS" -eq 1 ]]; then
    echo ""
    echo "=== Submitting Dedicated Profiler Jobs ==="
    submit_job "Prof 1: OpenFOAM VTune + Advisor Roofline" "$PART_CPU" "${REPO_ROOT}/01_openfoam_lab/scripts/profile_openfoam_slurm.sh"
    submit_job "Prof 2: GROMACS CPU VTune + Advisor"      "$PART_CPU" "${REPO_ROOT}/02_gromacs_lab/scripts/profile_gromacs_cpu_slurm.sh"
    if [[ "$CPU_ONLY" -eq 0 ]]; then
        submit_job "Prof 3: GROMACS A100 Nsight Systems"  "$PART_GPU" "${REPO_ROOT}/02_gromacs_lab/scripts/profile_gromacs_gpu_slurm.sh"
    fi
fi

echo ""
echo "Monitor jobs with: squeue -u ${USER:-$(whoami)}"
