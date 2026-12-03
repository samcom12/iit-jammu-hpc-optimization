#!/usr/bin/env bash
# ==============================================================================
# Zero-Intervention Preflight Verification for Workshop Participants
# ==============================================================================
# Usage:
#   ./env/preflight_check.sh
#   ./env/preflight_check.sh --prepare-inputs   # Also pre-build GROMACS bench.tpr
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

PREPARE_INPUTS=0
CHECK_GPU=0
for arg in "$@"; do
    case "$arg" in
        --prepare-inputs) PREPARE_INPUTS=1 ;;
        --gpu)            CHECK_GPU=1 ;;
        -h|--help)
            echo "Usage: $(basename "$0") [--prepare-inputs] [--gpu]"
            exit 0
            ;;
        *)
            echo "[ERROR] Unknown option: $arg" >&2
            exit 1
            ;;
    esac
done

echo "=== IIT Jammu HPC Workshop Preflight Check ==="
echo "Host       : $(hostname)"
echo "Repo Root  : ${REPO_ROOT}"

# Load CPU + Profiler stack (plus GPU stack if --gpu or GPU visible)
if [[ "$CHECK_GPU" -eq 1 ]]; then
    # shellcheck disable=SC1091
    source "${SCRIPT_DIR}/setup_modules.sh" --gpu --profilers
else
    # shellcheck disable=SC1091
    source "${SCRIPT_DIR}/setup_modules.sh" --profilers
fi

echo ""
echo "=== Required Tools & Profilers Check ==="
FAILS=0
check_cmd() {
    local name="$1"
    local req="$2"
    if command -v "$name" >/dev/null 2>&1; then
        printf "  [OK]   %-14s -> %s\n" "$name" "$(command -v "$name")"
    elif [[ "$req" == "required" ]]; then
        printf "  [FAIL] %-14s -> not found\n" "$name"
        FAILS=$((FAILS + 1))
    else
        printf "  [WARN] %-14s -> not found (optional / node-specific)\n" "$name"
    fi
}

OPENFOAM_REQ="required"
if [[ "$CHECK_GPU" -eq 1 ]]; then
    OPENFOAM_REQ="optional"
fi

check_cmd "simpleFoam"   "$OPENFOAM_REQ"
check_cmd "blockMesh"    "$OPENFOAM_REQ"
check_cmd "decomposePar" "$OPENFOAM_REQ"
check_cmd "mpirun"       "required"
check_cmd "python3"      "required"
check_cmd "gmx_mpi"      "optional"
check_cmd "gmx"          "optional"
check_cmd "vtune"        "optional"
check_cmd "advisor"      "optional"
check_cmd "nsys"         "optional"
check_cmd "ncu"          "optional"
check_cmd "sbatch"       "optional"
check_cmd "sinfo"        "optional"

if ! command -v gmx_mpi >/dev/null 2>&1 && ! command -v gmx >/dev/null 2>&1; then
    echo "  [FAIL] Neither gmx_mpi nor gmx is available."
    FAILS=$((FAILS + 1))
fi

echo ""
echo "=== Kernel Profiling & Dataset Readiness ==="
PARANOID=$(cat /proc/sys/kernel/perf_event_paranoid 2>/dev/null || echo "unknown")
echo "  perf_event_paranoid : ${PARANOID} (<=1 allows VTune hardware PMU; >1 uses sw sampling + Advisor Roofline)"

if [[ -f "${REPO_ROOT}/01_openfoam_lab/case_baseline/system/blockMeshDict" ]]; then
    echo "  [OK] OpenFOAM 3D cavity baseline case present (314,432 cells generated automatically by blockMesh)"
else
    echo "  [FAIL] Missing 01_openfoam_lab/case_baseline/system/blockMeshDict"
    FAILS=$((FAILS + 1))
fi

BENCH_TPR="${REPO_ROOT}/02_gromacs_lab/inputs/bench.tpr"
if [[ -f "$BENCH_TPR" ]]; then
    echo "  [OK] GROMACS bench.tpr already prepared: ${BENCH_TPR}"
elif [[ "$PREPARE_INPUTS" -eq 1 ]]; then
    echo "  [INFO] Preparing offline GROMACS bench.tpr now..."
    "${REPO_ROOT}/02_gromacs_lab/inputs/get_inputs.sh" --mode local -o "$BENCH_TPR"
else
    echo "  [INFO] GROMACS bench.tpr not built yet (auto-built when running any Lab 2 script, or run: ./02_gromacs_lab/inputs/get_inputs.sh)"
fi

if command -v sinfo >/dev/null 2>&1; then
    echo ""
    echo "=== Slurm Partitions Visible ==="
    sinfo -s 2>/dev/null || sinfo 2>/dev/null || true
fi

echo ""
if [[ "$FAILS" -gt 0 ]]; then
    echo "[ERROR] Preflight finished with ${FAILS} missing required tool(s)."
    exit 1
fi
echo "[READY] Environment verified. See README.md or run ./env/submit_all_labs_slurm.sh --help"
