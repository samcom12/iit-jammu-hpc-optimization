#!/usr/bin/env bash
#SBATCH --job-name=openfoam_profile
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=48
#SBATCH --time=00:30:00
#SBATCH --exclusive
#SBATCH --output=slurm_openfoam_profile_%j.out
#SBATCH --error=slurm_openfoam_profile_%j.err
#SBATCH --partition=cpu
# Usage:
#   sbatch 01_openfoam_lab/scripts/profile_openfoam_slurm.sh
#   RANKS=16 END_TIME=100 sbatch 01_openfoam_lab/scripts/profile_openfoam_slurm.sh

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

RANKS="${RANKS:-16}"
END_TIME="${END_TIME:-100}"
LAB_DIR="${REPO_ROOT}/01_openfoam_lab"
PROF_DIR="${LAB_DIR}/runs_profile"

NUMA_NODES=$(lscpu 2>/dev/null | awk -F: '/NUMA node\(s\)/{gsub(/[ \t]/,"",$2); print $2}' || echo 1)
NUMA_NODES="${NUMA_NODES:-1}"
if (( NUMA_NODES > 1 && RANKS >= NUMA_NODES && RANKS % NUMA_NODES == 0 )); then
    PER_NUMA=$(( RANKS / NUMA_NODES ))
    MPI_PIN="--bind-to core --map-by ppr:${PER_NUMA}:numa"
else
    MPI_PIN="--bind-to core"
fi

rm -rf "$PROF_DIR"
mkdir -p "$PROF_DIR"

prepare_prof_case() {
    local name="$1"
    local cdir="${PROF_DIR}/${name}"
    cp -r "${LAB_DIR}/case_baseline" "$cdir"
    sed -i -E "s/^endTime[[:space:]]+[0-9.eE+-]+;/endTime         ${END_TIME};/" "${cdir}/system/controlDict"
    sed -i -E "s/^writeInterval[[:space:]]+[0-9.eE+-]+;/writeInterval   ${END_TIME};/" "${cdir}/system/controlDict"
    cp "${LAB_DIR}/configs/decomposeParDict.scotch" "${cdir}/system/decomposeParDict"
    sed -i -E "s/^numberOfSubdomains[[:space:]]+[0-9]+;/numberOfSubdomains ${RANKS};/" "${cdir}/system/decomposeParDict"
    (
        cd "$cdir"
        blockMesh > log.blockMesh 2>&1
        decomposePar -force > log.decomposePar 2>&1
    )
}

echo "=== OpenFOAM Dedicated Profiler Run on $(hostname) (RANKS=${RANKS}, END_TIME=${END_TIME}) ==="

# 1. Clean baseline timing & DICPCG iteration breakdown
prepare_prof_case "01_baseline_clean"
(
    cd "${PROF_DIR}/01_baseline_clean"
    # shellcheck disable=SC2086
    mpirun -np "$RANKS" ${MPI_PIN} simpleFoam -parallel > log.simpleFoam 2>&1
)
echo "[OK] Baseline completed -> ${PROF_DIR}/01_baseline_clean/log.simpleFoam"

# 2. Intel VTune Hotspots (plus Memory-Access if perf_event_paranoid <= 1)
if command -v vtune >/dev/null 2>&1; then
    PARANOID=$(cat /proc/sys/kernel/perf_event_paranoid 2>/dev/null || echo 2)
    prepare_prof_case "02_vtune"
    (
        cd "${PROF_DIR}/02_vtune"
        if [[ "$PARANOID" -le 1 ]]; then
            echo "[INFO] Running VTune hotspots + memory-access (perf_event_paranoid=${PARANOID})..."
            # shellcheck disable=SC2086
            vtune -collect hotspots -r "${PROF_DIR}/vtune_hotspots" -- mpirun -np "$RANKS" ${MPI_PIN} simpleFoam -parallel > log.simpleFoam_vtune_hotspots 2>&1 || true
            # shellcheck disable=SC2086
            vtune -collect memory-access -r "${PROF_DIR}/vtune_membw" -- mpirun -np "$RANKS" ${MPI_PIN} simpleFoam -parallel > log.simpleFoam_vtune_membw 2>&1 || true
        else
            echo "[INFO] Running VTune user-mode hotspots (-knob sampling-mode=sw; perf_event_paranoid=${PARANOID})..."
            # shellcheck disable=SC2086
            vtune -collect hotspots -knob sampling-mode=sw -r "${PROF_DIR}/vtune_hotspots" -- mpirun -np "$RANKS" ${MPI_PIN} simpleFoam -parallel > log.simpleFoam_vtune_hotspots 2>&1 || true
        fi
    )
    [[ -d "${PROF_DIR}/vtune_hotspots" ]] && vtune -report hotspots -r "${PROF_DIR}/vtune_hotspots" -report-output "${PROF_DIR}/vtune_hotspots_report.txt" >/dev/null 2>&1 || true
    [[ -d "${PROF_DIR}/vtune_hotspots" ]] && vtune -report summary -r "${PROF_DIR}/vtune_hotspots" -report-output "${PROF_DIR}/vtune_summary.txt" >/dev/null 2>&1 || true
    [[ -d "${PROF_DIR}/vtune_membw" ]] && vtune -report summary -r "${PROF_DIR}/vtune_membw" -report-output "${PROF_DIR}/vtune_membw_summary.txt" >/dev/null 2>&1 || true
else
    echo "[WARN] vtune not found; skipping VTune stage"
fi

# 3. Intel Advisor Roofline (LC_ALL=C prevents ICU locale crash on minimal compute images)
if command -v advisor >/dev/null 2>&1; then
    export LC_ALL=C
    prepare_prof_case "03_advisor_roofline"
    (
        cd "${PROF_DIR}/03_advisor_roofline"
        echo "[INFO] Collecting Intel Advisor Roofline (survey + tripcounts -flop)..."
        # shellcheck disable=SC2086
        advisor --collect=roofline --project-dir="${PROF_DIR}/advisor_roofline" -- mpirun -np "$RANKS" ${MPI_PIN} simpleFoam -parallel > log.simpleFoam_advisor 2>&1 || true
    )
    if [[ -d "${PROF_DIR}/advisor_roofline" ]]; then
        advisor --report=roofline --project-dir="${PROF_DIR}/advisor_roofline" --report-output="${PROF_DIR}/advisor_roofline.html" >/dev/null 2>&1 || true
        advisor --report=top-down --project-dir="${PROF_DIR}/advisor_roofline" --report-output="${PROF_DIR}/advisor_topdown.txt" >/dev/null 2>&1 || true
    fi
else
    echo "[WARN] advisor not found; skipping Advisor Roofline stage"
fi

# 4. Iteration & Timing Summary
python3 "${LAB_DIR}/scripts/parse_times.py" "${PROF_DIR}/01_baseline_clean/log.simpleFoam" --csv "${PROF_DIR}/openfoam_profile_summary.csv" || true
echo "[DONE] OpenFOAM profiler artifacts written to ${PROF_DIR}/"
