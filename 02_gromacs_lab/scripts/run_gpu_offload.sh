#!/usr/bin/env bash
# ==============================================================================
# Lab 2 (Exercise 3): GPU Offload Progression & Optional Nsight Systems Trace
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
REPO_ROOT="$(cd "${LAB_DIR}/.." && pwd)"

NTMPI=1
NTOMP=8
TPR_FILE="${LAB_DIR}/inputs/bench.tpr"
NSTEPS=""
USE_NSYS=0
DRY_RUN=0
RUNS_DIR="${LAB_DIR}/runs_gpu"

usage() {
    cat <<EOF
Usage: $(basename "$0") [OPTIONS]

Options:
  --ntmpi N         MPI ranks (default: 1 for single-GPU run)
  --ntomp N         OpenMP threads per MPI rank (default: 8)
  -t, --tpr PATH    Path to input .tpr (default: inputs/bench.tpr)
  -s, --nsteps N    Optional override of mdrun -nsteps
  --nsys            Capture Nsight Systems (.nsys-rep) timeline if 'nsys' is available
  --dry-run         Print planned commands without executing GROMACS
  -h, --help        Show this help
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --ntmpi)    NTMPI="$2"; shift 2 ;;
        --ntomp)    NTOMP="$2"; shift 2 ;;
        -t|--tpr)   TPR_FILE="$2"; shift 2 ;;
        -s|--nsteps) NSTEPS="$2"; shift 2 ;;
        --nsys)     USE_NSYS=1; shift ;;
        --dry-run)  DRY_RUN=1; shift ;;
        -h|--help)  usage; exit 0 ;;
        *)          echo "[ERROR] Unknown option: $1" >&2; usage; exit 1 ;;
    esac
done

if [[ "$DRY_RUN" -eq 0 ]] && ! command -v gmx_mpi >/dev/null 2>&1 && ! command -v gmx >/dev/null 2>&1; then
    if [[ -f "${REPO_ROOT}/env/setup_modules.sh" ]]; then
        # shellcheck disable=SC1091
        source "${REPO_ROOT}/env/setup_modules.sh" --gpu
    fi
fi

# Prefer thread-MPI `gmx` for lowest single-node GPU latency, falling back to `gmx_mpi`
GMX_BIN="$(command -v gmx 2>/dev/null || command -v gmx_mpi 2>/dev/null || echo "gmx_mpi")"
IS_EXTERNAL_MPI=1
if [[ "$DRY_RUN" -eq 0 ]]; then
    if ! command -v "$GMX_BIN" >/dev/null 2>&1; then
        echo "[ERROR] GROMACS binary not found. Run: source ../env/setup_modules.sh --gpu" >&2
        exit 1
    fi
    if "$GMX_BIN" --version 2>/dev/null | grep -qiE "MPI library:[[:space:]]*thread_mpi"; then
        IS_EXTERNAL_MPI=0
    fi
    if ! "$GMX_BIN" --version 2>/dev/null | grep -qiE "GPU support:[[:space:]]*CUDA"; then
        echo "[WARN] Active GROMACS build does not report CUDA GPU support; GPU runs may fail." >&2
    fi
    if [[ ! -f "$TPR_FILE" ]]; then
        "${LAB_DIR}/inputs/get_inputs.sh" -o "$TPR_FILE"
    fi
fi

run_offload_mode() {
    local label="$1"
    local offload_flags="$2"
    local out_dir="${RUNS_DIR}/${label}"

    local cmd=()
    if [[ "$USE_NSYS" -eq 1 ]] && command -v nsys >/dev/null 2>&1; then
        cmd+=(nsys profile --trace=cuda,nvtx,osrt --output="${out_dir}/${label}" --force-overwrite=true)
    fi

    if [[ "$IS_EXTERNAL_MPI" -eq 1 ]]; then
        if (( NTMPI > 1 )); then
            cmd+=(mpirun -np "$NTMPI" --bind-to core --map-by "ppr:${NTMPI}:node:PE=${NTOMP}" "$GMX_BIN" mdrun)
        else
            cmd+=(mpirun -np 1 --bind-to none "$GMX_BIN" mdrun)
        fi
    else
        cmd+=("$GMX_BIN" mdrun -ntmpi "$NTMPI")
    fi

    # shellcheck disable=SC2206
    local flag_arr=( $offload_flags )
    cmd+=(-s "$TPR_FILE" -ntomp "$NTOMP" -pin on -noconfout -notunepme "${flag_arr[@]}")
    if [[ -n "$NSTEPS" ]]; then
        cmd+=(-nsteps "$NSTEPS")
    fi

    echo ""
    echo "============================================================"
    echo " GPU Mode: ${label} | flags='${offload_flags}'"
    echo "============================================================"

    if [[ "$DRY_RUN" -eq 1 ]]; then
        echo "[DRY-RUN] OMP_NUM_THREADS=${NTOMP} ${cmd[*]}"
        return 0
    fi

    rm -rf "$out_dir"
    mkdir -p "$out_dir"
    (
        cd "$out_dir"
        OMP_NUM_THREADS="$NTOMP" "${cmd[@]}" > mdrun.stdout.log 2>&1
    )

    local perf_line
    perf_line=$(grep -E "^Performance:" "${out_dir}/md.log" | tail -n 1 || true)
    echo "[DONE] ${label}: ${perf_line:-completed}"
}

mkdir -p "$RUNS_DIR"

run_offload_mode "01_cpu_only"     "-nb cpu -pme cpu -bonded cpu -update cpu"
run_offload_mode "02_gpu_nb_only"  "-nb gpu -pme cpu"
# Note: add -bonded gpu for protein/membrane systems that contain bonded potentials
run_offload_mode "03_gpu_resident" "-nb gpu -pme gpu -update gpu"

if [[ "$DRY_RUN" -eq 0 ]]; then
    echo ""
    python3 "${SCRIPT_DIR}/parse_mdlog.py" \
        "${RUNS_DIR}"/0*/md.log \
        --csv "${RUNS_DIR}/gromacs_gpu_summary.csv" \
        --plot "${RUNS_DIR}/gromacs_gpu_wallcycle.png"
fi
