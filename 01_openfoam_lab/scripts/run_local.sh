#!/usr/bin/env bash
# ==============================================================================
# Lab 1 Runner: OpenFOAM Decomposition, NUMA Pinning & Memory Bandwidth Sweep
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
REPO_ROOT="$(cd "${LAB_DIR}/.." && pwd)"
CASE_TEMPLATE="${LAB_DIR}/case_baseline"
CONFIGS_DIR="${LAB_DIR}/configs"
RUNS_DIR="${LAB_DIR}/runs"

RANKS=16
END_TIME=100
PROFILER="none"
WITH_GAMG=0
DRY_RUN=0

usage() {
    cat <<EOF
Usage: $(basename "$0") [OPTIONS]

Options:
  -n, --ranks N         MPI ranks for 100% subscription runs (default: 16; 50% run uses N/2)
  -e, --end-time T      Override controlDict endTime (default: 100)
  -p, --profiler TOOL   Optional profiler: none | vtune | advisor | perf (default: none)
      --with-gamg       Also run 05_scotch_pinned_<N>c_gamg_collated (GAMG + collated I/O)
      --dry-run         Print planned commands without executing OpenFOAM
  -h, --help            Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        -n|--ranks)    RANKS="$2"; shift 2 ;;
        -e|--end-time) END_TIME="$2"; shift 2 ;;
        -p|--profiler) PROFILER="$2"; shift 2 ;;
        --with-gamg)   WITH_GAMG=1; shift ;;
        --dry-run)     DRY_RUN=1; shift ;;
        -h|--help)     usage; exit 0 ;;
        *)             echo "[ERROR] Unknown option: $1" >&2; usage; exit 1 ;;
    esac
done

if [[ "$RANKS" -lt 2 ]]; then
    echo "[ERROR] --ranks must be >= 2 (got $RANKS)" >&2
    exit 1
fi

HALF_RANKS=$(( RANKS / 2 ))
NUMA_NODES=1
if command -v lscpu >/dev/null 2>&1; then
    NUMA_NODES=$(lscpu | awk -F: '/NUMA node\(s\)/{gsub(/[ \t]/,"",$2); print $2}')
    NUMA_NODES="${NUMA_NODES:-1}"
fi

# Auto-load Spack environment if simpleFoam is not yet in PATH
if [[ "$DRY_RUN" -eq 0 ]] && ! command -v simpleFoam >/dev/null 2>&1; then
    if [[ -f "${REPO_ROOT}/env/setup_modules.sh" ]]; then
        # shellcheck disable=SC1091
        source "${REPO_ROOT}/env/setup_modules.sh" --no-profilers
    fi
fi

if [[ "$DRY_RUN" -eq 0 ]]; then
    for cmd in blockMesh decomposePar simpleFoam mpirun; do
        if ! command -v "$cmd" >/dev/null 2>&1; then
            echo "[ERROR] Required command '$cmd' not found. Run: source env/setup_modules.sh" >&2
            exit 1
        fi
    done
fi

# Compute simple (nx ny nz) factorization using Python stdlib
compute_simple_dims() {
    local nranks="$1"
    python3 - "$nranks" <<'PY'
import math, sys
n = int(sys.argv[1])
# Factor into 3 integers with modest aspect ratio for baseline simple slicing
nz = 1
for cand in range(int(round(n ** (1/3))), 0, -1):
    if n % cand == 0:
        nz = cand
        break
rem = n // nz
ny = 1
for cand in range(int(math.isqrt(rem)), 0, -1):
    if rem % cand == 0:
        ny = cand
        break
nx = rem // ny
# Sort descending so nx >= ny >= nz
dims = sorted([nx, ny, nz], reverse=True)
print(f"({dims[0]} {dims[1]} {dims[2]})")
PY
}

prepare_decompose_dict() {
    local method="$1"
    local nranks="$2"
    local target="$3"
    cp "${CONFIGS_DIR}/decomposeParDict.${method}" "$target"
    sed -i -E "s/^numberOfSubdomains[[:space:]]+[0-9]+;/numberOfSubdomains ${nranks};/" "$target"
    if [[ "$method" == "simple" ]]; then
        local dims
        dims="$(compute_simple_dims "$nranks")"
        sed -i -E "s/n[[:space:]]+\([0-9]+ [0-9]+ [0-9]+\);/n           ${dims};/" "$target"
    fi
}

build_mpi_pin_flags() {
    local nranks="$1"
    local pinned="$2"
    if [[ "$pinned" -eq 0 ]]; then
        echo "--bind-to none"
        return
    fi
    if [[ "$NUMA_NODES" -gt 1 ]] && (( nranks >= NUMA_NODES )) && (( nranks % NUMA_NODES == 0 )); then
        local per_numa=$(( nranks / NUMA_NODES ))
        echo "--bind-to core --map-by ppr:${per_numa}:numa"
    else
        echo "--bind-to core"
    fi
}

run_case() {
    local label="$1"
    local method="$2"
    local nranks="$3"
    local pinned="$4"
    local use_gamg="${5:-0}"
    local case_dir="${RUNS_DIR}/${label}"
    local mpi_flags
    mpi_flags="$(build_mpi_pin_flags "$nranks" "$pinned")"

    local profile_prefix=""
    case "$PROFILER" in
        none) ;;
        vtune)
            if command -v vtune >/dev/null 2>&1; then
                local vknob=""
                local paranoid
                paranoid=$(cat /proc/sys/kernel/perf_event_paranoid 2>/dev/null || echo 2)
                if [[ "$paranoid" -gt 1 ]]; then
                    vknob="-knob sampling-mode=sw"
                fi
                profile_prefix="vtune -collect hotspots ${vknob} -r ${case_dir}/vtune_hotspots --"
            else
                echo "[WARN] vtune not found; running without profiler" >&2
            fi
            ;;
        advisor)
            if command -v advisor >/dev/null 2>&1; then
                export LC_ALL=C
                profile_prefix="advisor --collect=roofline --project-dir=${case_dir}/advisor_roofline --"
            else
                echo "[WARN] advisor not found; running without profiler" >&2
            fi
            ;;
        perf)
            if command -v perf >/dev/null 2>&1; then
                profile_prefix="perf stat -e cycles,instructions,LLC-loads,LLC-load-misses"
            else
                echo "[WARN] perf not found; running without profiler" >&2
            fi
            ;;
        *)
            echo "[ERROR] Unknown profiler: $PROFILER" >&2
            exit 1
            ;;
    esac

    echo ""
    echo "============================================================"
    echo " Run: ${label} | method=${method} | ranks=${nranks} | gamg=${use_gamg} | mpi=${mpi_flags}"
    echo "============================================================"

    if [[ "$DRY_RUN" -eq 1 ]]; then
        echo "[DRY-RUN] prepare ${case_dir} from mesh_base (gamg=${use_gamg})"
        echo "[DRY-RUN] decomposePar (${method}, ${nranks} subdomains)"
        echo "[DRY-RUN] ${profile_prefix} mpirun -np ${nranks} ${mpi_flags} simpleFoam -parallel"
        return 0
    fi

    rm -rf "$case_dir"
    cp -r "${RUNS_DIR}/_mesh_base" "$case_dir"
    sed -i -E "s/^endTime[[:space:]]+[0-9.eE+-]+;/endTime         ${END_TIME};/" "${case_dir}/system/controlDict"
    sed -i -E "s/^writeInterval[[:space:]]+[0-9.eE+-]+;/writeInterval   ${END_TIME};/" "${case_dir}/system/controlDict"

    if [[ "$use_gamg" -eq 1 ]]; then
        cp "${CONFIGS_DIR}/fvSolution.gamg" "${case_dir}/system/fvSolution"
        cat >> "${case_dir}/system/controlDict" <<'EOF'

OptimisationSwitches
{
    fileHandler             collated;
    maxThreadFileBufferSize 1e9;
}
EOF
    fi

    prepare_decompose_dict "$method" "$nranks" "${case_dir}/system/decomposeParDict"

    (
        cd "$case_dir"
        decomposePar -force > log.decomposePar 2>&1
        # shellcheck disable=SC2086
        ${profile_prefix} mpirun -np "${nranks}" ${mpi_flags} simpleFoam -parallel > log.simpleFoam 2>&1
    )

    local exec_line
    exec_line=$(grep -E "ExecutionTime =" "${case_dir}/log.simpleFoam" | tail -n 1 || true)
    echo "[DONE] ${label}: ${exec_line:-completed}"
}

mkdir -p "$RUNS_DIR"
if [[ "$DRY_RUN" -eq 0 ]]; then
    rm -rf "${RUNS_DIR}"/0*
fi

# Step 0: Build base mesh once
if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[DRY-RUN] blockMesh in ${RUNS_DIR}/_mesh_base (endTime=${END_TIME})"
else
    rm -rf "${RUNS_DIR}/_mesh_base"
    cp -r "$CASE_TEMPLATE" "${RUNS_DIR}/_mesh_base"
    echo "[INFO] Generating 68x68x68 (314,432 cells) mesh via blockMesh..."
    (cd "${RUNS_DIR}/_mesh_base" && blockMesh > log.blockMesh 2>&1)
fi

# Exercises 1-3 (plus optional GAMG + collated I/O)
run_case "01_simple_unpinned"          "simple" "$RANKS"      0 0
run_case "02_scotch_unpinned"          "scotch" "$RANKS"      0 0
run_case "03_scotch_pinned_${RANKS}c"  "scotch" "$RANKS"      1 0
run_case "04_scotch_pinned_${HALF_RANKS}c_50pct" "scotch" "$HALF_RANKS" 1 0
if [[ "$WITH_GAMG" -eq 1 ]]; then
    run_case "05_scotch_pinned_${RANKS}c_gamg_collated" "scotch" "$RANKS" 1 1
fi

if [[ "$DRY_RUN" -eq 0 ]]; then
    echo ""
    python3 "${SCRIPT_DIR}/parse_times.py" \
        "${RUNS_DIR}"/0*/log.simpleFoam \
        --csv "${RUNS_DIR}/openfoam_summary.csv" \
        --plot "${RUNS_DIR}/openfoam_speedup.png"
fi
