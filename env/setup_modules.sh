#!/usr/bin/env bash
# ==============================================================================
# Environment Setup for IIT Jammu HPC Optimization Workshop
# ==============================================================================
# Usage:
#   source env/setup_modules.sh                  # Default CPU stack + profilers
#   source env/setup_modules.sh --gpu            # Include CUDA GROMACS & Nsight
#   source env/setup_modules.sh --no-profilers   # Skip VTune / Advisor / CUDA
#
# Environment overrides (optional):
#   SPACK_ROOT=/home/apps/spack
#   SPACK_OPENFOAM_SPEC="openfoam@2512"
#   SPACK_GROMACS_CPU_SPEC="gromacs@2026.1~cuda"
#   SPACK_GROMACS_GPU_SPEC="gromacs@2026.1+cuda"
#   SPACK_MPI_SPEC="openmpi@5.0.10"
#   SPACK_VTUNE_SPEC="intel-oneapi-vtune@2026.2.0"
#   SPACK_ADVISOR_SPEC="intel-oneapi-advisor@2026.0.0"
#   SPACK_CUDA_SPEC="cuda@13.3.0"
# ==============================================================================

# Detect whether script is sourced
if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    echo "[ERROR] Please source this script instead of executing it:" >&2
    echo "        source ${0} $*" >&2
    exit 1
fi

USE_GPU=0
LOAD_PROFILERS=1
for arg in "$@"; do
    case "$arg" in
        --gpu)          USE_GPU=1 ;;
        --profilers)    LOAD_PROFILERS=1 ;;
        --no-profilers) LOAD_PROFILERS=0 ;;
        -h|--help)
            echo "Usage: source env/setup_modules.sh [--gpu] [--profilers|--no-profilers]"
            return 0
            ;;
        *)
            echo "[WARN] Unknown option ignored: $arg" >&2
            ;;
    esac
done

# Auto-enable GPU stack if NVIDIA GPUs are visible on the current node
if [[ "$USE_GPU" -eq 0 ]] && command -v nvidia-smi >/dev/null 2>&1; then
    if nvidia-smi -L >/dev/null 2>&1; then
        USE_GPU=1
    fi
fi

SPACK_ROOT="${SPACK_ROOT:-/home/apps/spack}"
GROMACS_GPU_PREFIX="${GROMACS_GPU_PREFIX:-${HOME}/apps/gromacs-2026.1-gpu-a100}"
SPACK_OPENFOAM_SPEC="${SPACK_OPENFOAM_SPEC:-openfoam@2512}"
SPACK_GROMACS_CPU_SPEC="${SPACK_GROMACS_CPU_SPEC:-gromacs@2026.1~cuda}"
SPACK_GROMACS_GPU_SPEC="${SPACK_GROMACS_GPU_SPEC:-gromacs@2026.1+cuda}"
SPACK_MPI_SPEC="${SPACK_MPI_SPEC:-openmpi@5.0.10}"
SPACK_MPI_GPU_SPEC="${SPACK_MPI_GPU_SPEC:-/ofpxhin}"
SPACK_VTUNE_SPEC="${SPACK_VTUNE_SPEC:-intel-oneapi-vtune@2026.2.0}"
SPACK_ADVISOR_SPEC="${SPACK_ADVISOR_SPEC:-intel-oneapi-advisor@2026.0.0}"
SPACK_CUDA_SPEC="${SPACK_CUDA_SPEC:-cuda@13.3.0}"

_spack_try_load() {
    local spec="$1"
    if spack load "$spec" >/dev/null 2>&1; then
        echo "[OK] spack load $spec"
        return 0
    else
        echo "[WARN] Could not spack load '$spec' (skipping)" >&2
        return 1
    fi
}

if [[ -f "${SPACK_ROOT}/share/spack/setup-env.sh" ]]; then
    echo "[INFO] Initializing Spack from ${SPACK_ROOT}"
    if ! command -v git >/dev/null 2>&1; then
        _spack_git_bin="$(ls -d "${SPACK_ROOT}"/opt/spack/linux-*/git-*/bin 2>/dev/null | head -n 1 || true)"
        if [[ -n "$_spack_git_bin" ]]; then
            export PATH="${_spack_git_bin}:${PATH}"
        fi
    fi
    # shellcheck disable=SC1091
    source "${SPACK_ROOT}/share/spack/setup-env.sh"
    spack unload --all >/dev/null 2>&1 || true

    if [[ "$USE_GPU" -eq 1 ]]; then
        _spack_try_load "$SPACK_MPI_GPU_SPEC" || _spack_try_load "openmpi@4.1.8+cuda" || true
        _gmx_gpu_rc=""
        for _cand in "$GROMACS_GPU_PREFIX" "/home/samirs/apps/gromacs-2026.1-gpu-a100" "/home/apps/gromacs-2026.1-gpu-a100"; do
            if [[ -n "$_cand" && -r "${_cand}/bin/GMXRC" ]]; then
                _gmx_gpu_rc="${_cand}/bin/GMXRC"
                GROMACS_GPU_PREFIX="$_cand"
                break
            fi
        done
        if [[ -n "$_gmx_gpu_rc" ]]; then
            # Temporarily disable nounset because GMXRC references unset env vars
            set +u
            # shellcheck disable=SC1090
            source "$_gmx_gpu_rc"
            set -u
            echo "[OK] Loaded custom A100 GPU GROMACS from ${GROMACS_GPU_PREFIX}"
        else
            echo "[WARN] Custom A100 GROMACS not found; falling back to Spack '${SPACK_GROMACS_GPU_SPEC}'." >&2
            echo "[WARN] On rkgpu nodes with Driver CUDA 13.2, run './env/build_gromacs_gpu.sh' on login01 for SM_80 + AVX_512 + CUDA 13.2." >&2
            _spack_try_load "$SPACK_GROMACS_GPU_SPEC" || _spack_try_load "$SPACK_GROMACS_CPU_SPEC" || true
            _spack_try_load "$SPACK_MPI_GPU_SPEC" || _spack_try_load "openmpi@4.1.8+cuda" || true
        fi
    else
        _spack_try_load "$SPACK_MPI_SPEC" || true
        _spack_try_load "$SPACK_OPENFOAM_SPEC" || true
        _spack_try_load "$SPACK_GROMACS_CPU_SPEC" || true
    fi

    if [[ "$LOAD_PROFILERS" -eq 1 ]]; then
        _spack_try_load "$SPACK_VTUNE_SPEC" || true
        _spack_try_load "$SPACK_ADVISOR_SPEC" || true
        if [[ "$USE_GPU" -eq 1 ]]; then
            _spack_try_load "$SPACK_CUDA_SPEC" || true
        fi
    fi
elif command -v module >/dev/null 2>&1; then
    echo "[INFO] Spack not found at ${SPACK_ROOT}; falling back to Lmod modules"
    module purge >/dev/null 2>&1 || true
    for mod in "${MPI_MODULE:-}" "${OPENFOAM_MODULE:-}" "${GROMACS_MODULE:-}" "${VTUNE_MODULE:-intel-oneapi/vtune/2026.2}"; do
        if [[ -n "$mod" ]]; then
            module load "$mod" 2>/dev/null && echo "[OK] module load $mod" || echo "[WARN] Failed module load $mod" >&2
        fi
    done
else
    echo "[WARN] Neither Spack (${SPACK_ROOT}) nor Environment Modules found; using system PATH." >&2
fi

# Fallback: source OpenFOAM bashrc if WM_PROJECT_DIR exists and simpleFoam is missing
if ! command -v simpleFoam >/dev/null 2>&1 && [[ -n "${WM_PROJECT_DIR:-}" && -f "${WM_PROJECT_DIR}/etc/bashrc" ]]; then
    # shellcheck disable=SC1091
    source "${WM_PROJECT_DIR}/etc/bashrc"
fi

echo ""
echo "=== Hardware & Toolchain Summary ==="
if command -v lscpu >/dev/null 2>&1; then
    lscpu | awk -F: '/Model name|Socket\(s\)|Core\(s\) per socket|NUMA node\(s\)|CPU\(s\):/{gsub(/^[ \t]+/, "", $2); printf "  %-22s %s\n", $1":", $2}'
fi
if command -v nvidia-smi >/dev/null 2>&1; then
    nvidia-smi -L 2>/dev/null | sed 's/^/  GPU: /' || true
fi
echo "  mpirun     : $(command -v mpirun 2>/dev/null || echo 'not found')"
echo "  simpleFoam : $(command -v simpleFoam 2>/dev/null || echo 'not found')"
echo "  gmx        : $(command -v gmx 2>/dev/null || echo 'not found')"
echo "  gmx_mpi    : $(command -v gmx_mpi 2>/dev/null || echo 'not found')"
echo "  vtune      : $(command -v vtune 2>/dev/null || echo 'not found')"
echo "  advisor    : $(command -v advisor 2>/dev/null || echo 'not found')"
echo "  nsys       : $(command -v nsys 2>/dev/null || echo 'not found')"
echo "  python3    : $(command -v python3 2>/dev/null || echo 'not found')"
echo "===================================="
