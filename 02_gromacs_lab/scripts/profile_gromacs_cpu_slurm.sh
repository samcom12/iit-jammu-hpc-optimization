#!/usr/bin/env bash
#SBATCH --job-name=gromacs_cpu_prof
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=48
#SBATCH --time=00:30:00
#SBATCH --exclusive
#SBATCH --output=slurm_gromacs_cpu_prof_%j.out
#SBATCH --error=slurm_gromacs_cpu_prof_%j.err
#SBATCH --partition=cpu
# Usage:
#   sbatch 02_gromacs_lab/scripts/profile_gromacs_cpu_slurm.sh
#   CORES=48 NSTEPS=5000 sbatch 02_gromacs_lab/scripts/profile_gromacs_cpu_slurm.sh

set -euo pipefail

_resolve_repo_root() {
    local start="${SLURM_SUBMIT_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)}"
    local d="$start"
    for _ in 0 1 2 3; do
        if [[ -f "${d}/env/setup_modules.sh" ]]; then
            echo "$d"
            return 0
        fi
        d="$(cd "${d}/.." && pwd)"
    done
    return 1
}

REPO_ROOT="$(_resolve_repo_root)"
# shellcheck disable=SC1091
source "${REPO_ROOT}/env/setup_modules.sh" --profilers

LAB_DIR="${REPO_ROOT}/02_gromacs_lab"
PROF_DIR="${LAB_DIR}/runs_profile_cpu"
TPR_FILE="${LAB_DIR}/inputs/bench.tpr"
CORES="${CORES:-${SLURM_NTASKS:-48}}"
NSTEPS="${NSTEPS:-5000}"

if [[ ! -f "$TPR_FILE" ]]; then
    "${LAB_DIR}/inputs/get_inputs.sh" --mode local -o "$TPR_FILE"
fi

GMX_BIN="$(command -v gmx_mpi 2>/dev/null || command -v gmx 2>/dev/null || true)"
if [[ -z "$GMX_BIN" ]]; then
    echo "[ERROR] Neither gmx_mpi nor gmx found." >&2
    exit 1
fi

IS_EXT_MPI=1
if "$GMX_BIN" --version 2>/dev/null | grep -qiE "MPI library:[[:space:]]*thread_mpi"; then
    IS_EXT_MPI=0
fi

MID_MPI=$(python3 -c "import math; c=${CORES}; r=next((i for i in range(int(math.isqrt(c)),0,-1) if c%i==0),1); print(r)")
MID_OMP=$(( CORES / MID_MPI ))

rm -rf "$PROF_DIR"
mkdir -p "$PROF_DIR"

run_gmx_case() {
    local label="$1"
    local nmpi="$2"
    local nomp="$3"
    local extra="$4"
    local prefix="${5:-}"
    local out_dir="${PROF_DIR}/${label}"
    mkdir -p "$out_dir"
    local cmd=()
    if [[ "$IS_EXT_MPI" -eq 1 ]]; then
        if (( nmpi > 1 )); then
            cmd=(mpirun -np "$nmpi" --bind-to core --map-by "ppr:${nmpi}:node:PE=${nomp}" "$GMX_BIN" mdrun)
        else
            cmd=(mpirun -np 1 --bind-to none "$GMX_BIN" mdrun)
        fi
    else
        cmd=("$GMX_BIN" mdrun -ntmpi "$nmpi")
    fi
    # shellcheck disable=SC2206
    local extra_arr=( $extra )
    cmd+=(-s "$TPR_FILE" -ntomp "$nomp" -nsteps "$NSTEPS" -noconfout -notunepme "${extra_arr[@]}")
    (
        cd "$out_dir"
        # shellcheck disable=SC2086
        OMP_NUM_THREADS="$nomp" ${prefix} "${cmd[@]}" > mdrun.stdout.log 2>&1
    )
    grep -E "^Performance:" "${out_dir}/md.log" | tail -n 1 || true
}

echo "=== GROMACS CPU Profiler Run on $(hostname) (CORES=${CORES}, NSTEPS=${NSTEPS}) ==="

# 1. Clean Wallcycle & PP/PME Imbalance comparison
run_gmx_case "01_${CORES}mpi_1omp" "$CORES" 1 "-pin on -dlb auto"
run_gmx_case "02_${MID_MPI}mpi_${MID_OMP}omp_dlb" "$MID_MPI" "$MID_OMP" "-pin on -dlb yes"
if (( MID_MPI >= 4 )); then
    run_gmx_case "03_${MID_MPI}mpi_${MID_OMP}omp_npme1" "$MID_MPI" "$MID_OMP" "-pin on -dlb yes -npme 1"
fi

# 2. Intel VTune Hotspots / Memory-Access on hybrid run
if command -v vtune >/dev/null 2>&1; then
    PARANOID=$(cat /proc/sys/kernel/perf_event_paranoid 2>/dev/null || echo 2)
    if [[ "$PARANOID" -le 1 ]]; then
        run_gmx_case "04_vtune_membw" "$MID_MPI" "$MID_OMP" "-pin on -dlb yes" "vtune -collect memory-access -r ${PROF_DIR}/vtune_membw --" || true
        vtune -report summary -r "${PROF_DIR}/vtune_membw" -report-output "${PROF_DIR}/vtune_membw_summary.txt" >/dev/null 2>&1 || true
    else
        run_gmx_case "04_vtune_hotspots" "$MID_MPI" "$MID_OMP" "-pin on -dlb yes" "vtune -collect hotspots -knob sampling-mode=sw -r ${PROF_DIR}/vtune_hotspots --" || true
        vtune -report hotspots -r "${PROF_DIR}/vtune_hotspots" -report-output "${PROF_DIR}/vtune_hotspots_report.txt" >/dev/null 2>&1 || true
        vtune -report summary -r "${PROF_DIR}/vtune_hotspots" -report-output "${PROF_DIR}/vtune_summary.txt" >/dev/null 2>&1 || true
    fi
fi

# 3. Intel Advisor Roofline (LC_ALL=C required)
if command -v advisor >/dev/null 2>&1; then
    export LC_ALL=C
    run_gmx_case "05_advisor_roofline" "$MID_MPI" "$MID_OMP" "-pin on -dlb yes" "advisor --collect=roofline --project-dir=${PROF_DIR}/advisor_roofline --" || true
    if [[ -d "${PROF_DIR}/advisor_roofline" ]]; then
        advisor --report=roofline --project-dir="${PROF_DIR}/advisor_roofline" --report-output="${PROF_DIR}/advisor_roofline.html" >/dev/null 2>&1 || true
    fi
fi

python3 "${LAB_DIR}/scripts/parse_mdlog.py" \
    "${PROF_DIR}"/0*/md.log \
    --csv "${PROF_DIR}/gromacs_cpu_profile_summary.csv" \
    --plot "${PROF_DIR}/gromacs_cpu_profile_wallcycle.png" || true

echo "[DONE] GROMACS CPU profiler artifacts written to ${PROF_DIR}/"
