#!/usr/bin/env bash
# ==============================================================================
# Lab 2 (Exercises 1 & 2): Hybrid MPI x OpenMP + Pinning/DLB/NPME Sweep
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
REPO_ROOT="$(cd "${LAB_DIR}/.." && pwd)"

CORES=16
TPR_FILE="${LAB_DIR}/inputs/bench.tpr"
NSTEPS=""
RUNS_DIR="${LAB_DIR}/runs"
DRY_RUN=0

usage() {
    cat <<EOF
Usage: $(basename "$0") [OPTIONS]

Options:
  -c, --cores N     Total CPU cores per run (default: 16; must be divisible by 4 for 4x4 split)
  -t, --tpr PATH    Path to input .tpr (default: inputs/bench.tpr)
  -s, --nsteps N    Optional override of mdrun -nsteps (e.g., 2000)
      --dry-run     Print planned commands without executing GROMACS
  -h, --help        Show this help
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        -c|--cores)   CORES="$2"; shift 2 ;;
        -t|--tpr)     TPR_FILE="$2"; shift 2 ;;
        -s|--nsteps)  NSTEPS="$2"; shift 2 ;;
        --dry-run)    DRY_RUN=1; shift ;;
        -h|--help)    usage; exit 0 ;;
        *)            echo "[ERROR] Unknown option: $1" >&2; usage; exit 1 ;;
    esac
done

if [[ "$DRY_RUN" -eq 0 ]] && ! command -v gmx_mpi >/dev/null 2>&1 && ! command -v gmx >/dev/null 2>&1; then
    if [[ -f "${REPO_ROOT}/env/setup_modules.sh" ]]; then
        # shellcheck disable=SC1091
        source "${REPO_ROOT}/env/setup_modules.sh" --no-profilers
    fi
fi

GMX_BIN="$(command -v gmx_mpi 2>/dev/null || command -v gmx 2>/dev/null || echo "gmx_mpi")"
IS_EXTERNAL_MPI=1
if [[ "$DRY_RUN" -eq 0 ]]; then
    if ! command -v "$GMX_BIN" >/dev/null 2>&1; then
        echo "[ERROR] GROMACS binary not found. Run: source ../env/setup_modules.sh" >&2
        exit 1
    fi
    if "$GMX_BIN" --version 2>/dev/null | grep -qiE "MPI library:[[:space:]]*thread_mpi"; then
        IS_EXTERNAL_MPI=0
    fi
    if [[ ! -f "$TPR_FILE" ]]; then
        echo "[INFO] ${TPR_FILE} not found; generating via inputs/get_inputs.sh..."
        "${LAB_DIR}/inputs/get_inputs.sh" -o "$TPR_FILE"
    fi
fi

# Determine balanced hybrid factor near sqrt(CORES)
MID_MPI=$(python3 -c "import math; c=${CORES}; r=next((i for i in range(int(math.isqrt(c)),0,-1) if c%i==0),1); print(r)")
MID_OMP=$(( CORES / MID_MPI ))

run_md() {
    local label="$1"
    local nmpi="$2"
    local nomp="$3"
    local extra_flags="$4"
    local out_dir="${RUNS_DIR}/${label}"

    local cmd=()
    if [[ "$IS_EXTERNAL_MPI" -eq 1 ]]; then
        if (( nmpi > 1 )); then
            cmd=(mpirun -np "$nmpi" --bind-to core --map-by "ppr:${nmpi}:node:PE=${nomp}" "$GMX_BIN" mdrun)
        else
            cmd=(mpirun -np 1 --bind-to none "$GMX_BIN" mdrun)
        fi
    else
        cmd=("$GMX_BIN" mdrun -ntmpi "$nmpi")
    fi

    cmd+=(-s "$TPR_FILE" -ntomp "$nomp" -noconfout -notunepme)
    if [[ -n "$NSTEPS" ]]; then
        cmd+=(-nsteps "$NSTEPS")
    fi
    # shellcheck disable=SC2206
    local extra_arr=( $extra_flags )
    cmd+=("${extra_arr[@]}")

    echo ""
    echo "============================================================"
    echo " Run: ${label} | MPI=${nmpi} x OpenMP=${nomp} | flags='${extra_flags}'"
    echo "============================================================"

    if [[ "$DRY_RUN" -eq 1 ]]; then
        echo "[DRY-RUN] OMP_NUM_THREADS=${nomp} ${cmd[*]}"
        return 0
    fi

    rm -rf "$out_dir"
    mkdir -p "$out_dir"
    (
        cd "$out_dir"
        OMP_NUM_THREADS="$nomp" "${cmd[@]}" > mdrun.stdout.log 2>&1
    )

    local perf_line
    perf_line=$(grep -E "^Performance:" "${out_dir}/md.log" | tail -n 1 || true)
    echo "[DONE] ${label}: ${perf_line:-completed}"
}

mkdir -p "$RUNS_DIR"
if [[ "$DRY_RUN" -eq 0 ]]; then
    rm -rf "${RUNS_DIR}"/0*
fi

# Exercise 1: Pure MPI vs Hybrid vs Pure OpenMP
run_md "01_${CORES}mpi_1omp"               "$CORES"  1         "-pin on -dlb auto"
run_md "02_${MID_MPI}mpi_${MID_OMP}omp"    "$MID_MPI" "$MID_OMP" "-pin on -dlb auto"
run_md "03_1mpi_${CORES}omp"               1         "$CORES"  "-pin on"

# Exercise 2: Explicit DLB and PME rank split (when >= 4 MPI ranks)
run_md "04_${MID_MPI}mpi_${MID_OMP}omp_dlb" "$MID_MPI" "$MID_OMP" "-pin on -dlb yes"
if (( MID_MPI >= 4 )); then
    run_md "05_${MID_MPI}mpi_${MID_OMP}omp_npme1" "$MID_MPI" "$MID_OMP" "-pin on -dlb yes -npme 1"
fi

if [[ "$DRY_RUN" -eq 0 ]]; then
    echo ""
    python3 "${SCRIPT_DIR}/parse_mdlog.py" \
        "${RUNS_DIR}"/0*/md.log \
        --csv "${RUNS_DIR}/gromacs_hybrid_summary.csv" \
        --plot "${RUNS_DIR}/gromacs_hybrid_wallcycle.png"
fi
