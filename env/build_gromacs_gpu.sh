#!/usr/bin/env bash
# ==============================================================================
# Build High-Performance GROMACS 2026.1 (GPU CUDA 13.2 + SM_80 + AVX_512)
# ==============================================================================
# Builds both:
#   1. `gmx`     (thread-MPI + OpenMP, lowest latency on single-node 1-2x A100)
#   2. `gmx_mpi` (GPU-aware OpenMPI 4.1.8 + OpenMP, multi-node capable)
#
# Usage:
#   ./env/build_gromacs_gpu.sh [OPTIONS]
#
# Options:
#   --prefix DIR     Install prefix (default: $HOME/apps/gromacs-2026.1-gpu-a100)
#   --cuda-home DIR  Explicit CUDA toolkit root (default: auto-detect cuda@13.2)
#   --version VER    GROMACS version (default: 2026.1)
#   --sm ARCH        CUDA target SM architecture (default: 80 for NVIDIA A100)
#   --simd SET       CPU SIMD instruction set (default: AVX_512)
#   --jobs N         Parallel build jobs (default: nproc)
#   --mpi-only       Build only gmx_mpi (skip thread-MPI gmx)
#   --tmpi-only      Build only thread-MPI gmx (skip gmx_mpi)
#   -h, --help       Show this help
# ==============================================================================
set -euo pipefail

GMX_VERSION="2026.1"
INSTALL_PREFIX="${HOME}/apps/gromacs-${GMX_VERSION}-gpu-a100"
USER_CUDA_HOME="${CUDA_HOME:-}"
USER_MATH_HOME="${MATH_HOME:-}"
CUDA_SM="80"
SIMD_SET="AVX_512"
JOBS="$(nproc 2>/dev/null || echo 16)"
BUILD_TMPI=1
BUILD_MPI=1
SPACK_ROOT="${SPACK_ROOT:-/home/apps/spack}"

usage() {
    grep '^#' "$0" | sed -n '2,23p' | sed 's/^# \{0,1\}//'
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --prefix)    INSTALL_PREFIX="$2"; shift 2 ;;
        --cuda-home) USER_CUDA_HOME="$2"; shift 2 ;;
        --version)   GMX_VERSION="$2"; shift 2 ;;
        --sm)        CUDA_SM="$2"; shift 2 ;;
        --simd)      SIMD_SET="$2"; shift 2 ;;
        --jobs)      JOBS="$2"; shift 2 ;;
        --mpi-only)  BUILD_TMPI=0; shift ;;
        --tmpi-only) BUILD_MPI=0; shift ;;
        -h|--help)   usage; exit 0 ;;
        *)           echo "[ERROR] Unknown option: $1" >&2; usage; exit 1 ;;
    esac
done

# Ensure Spack & git are available (compute nodes may omit /usr/bin/git)
if [[ -f "${SPACK_ROOT}/share/spack/setup-env.sh" ]]; then
    if ! command -v git >/dev/null 2>&1; then
        _git_bin="$(ls -d "${SPACK_ROOT}"/opt/spack/linux-*/git-*/bin 2>/dev/null | head -n 1 || true)"
        [[ -n "$_git_bin" ]] && export PATH="${_git_bin}:${PATH}"
    fi
    # shellcheck disable=SC1091
    source "${SPACK_ROOT}/share/spack/setup-env.sh"
    spack unload --all >/dev/null 2>&1 || true

    # Prefer Spack toolchain specs tested on Cascade Lake + A100 nodes
    spack load /agbbak4 >/dev/null 2>&1 || spack load gcc@13.4.0 >/dev/null 2>&1 || spack load gcc@11.5.0 >/dev/null 2>&1 || true
    spack load /mgeroh5 >/dev/null 2>&1 || spack load cmake@3.31.12 >/dev/null 2>&1 || spack load cmake >/dev/null 2>&1 || true
    spack load /b6vjdqc >/dev/null 2>&1 || spack load fftw@3.3.11 >/dev/null 2>&1 || true
    spack load /vrdjdfz >/dev/null 2>&1 || spack load hwloc@2.13.0~cuda >/dev/null 2>&1 || true
    if [[ "$BUILD_MPI" -eq 1 ]]; then
        spack load /ofpxhin >/dev/null 2>&1 || spack load openmpi@4.1.8+cuda >/dev/null 2>&1 || true
    fi
fi

# Locate CUDA 13.2 (matches rkgpu NVIDIA Driver 595.58.03 / CUDA 13.2)
CUDA_HOME="${USER_CUDA_HOME}"
MATH_HOME="${USER_MATH_HOME}"
if [[ -z "$CUDA_HOME" ]] && command -v spack >/dev/null 2>&1; then
    CUDA_HOME="$(spack location -i /5o77mac 2>/dev/null || spack location -i cuda@13.2 2>/dev/null || true)"
fi
if [[ -n "$CUDA_HOME" && -z "$MATH_HOME" ]]; then
    _nvhpc_base="$(cd "${CUDA_HOME}/../.." 2>/dev/null && pwd || true)"
    if [[ -d "${_nvhpc_base}/math_libs/13.2" ]]; then
        MATH_HOME="${_nvhpc_base}/math_libs/13.2"
    else
        MATH_HOME="${CUDA_HOME}"
    fi
fi
if [[ -z "$CUDA_HOME" || ! -x "${CUDA_HOME}/bin/nvcc" ]]; then
    echo "[ERROR] CUDA 13.2 nvcc not found. Set --cuda-home /path/to/cuda-13.2" >&2
    exit 1
fi

FFTW_DIR="${FFTW_DIR:-$(spack location -i /b6vjdqc 2>/dev/null || true)}"
HWLOC_DIR="${HWLOC_DIR:-$(spack location -i /vrdjdfz 2>/dev/null || true)}"

export CUDA_HOME MATH_HOME
export PATH="${CUDA_HOME}/bin:${PATH}"
export LD_LIBRARY_PATH="${CUDA_HOME}/lib64:${MATH_HOME}/lib64:${LD_LIBRARY_PATH:-}"

CC_BIN="$(command -v gcc)"
CXX_BIN="$(command -v g++)"

BUILD_ROOT="${BUILD_ROOT:-${HOME}/.cache/gmx_build_${GMX_VERSION}}"
SRC_TAR="gromacs-${GMX_VERSION}.tar.gz"
SRC_URL="https://ftp.gromacs.org/gromacs/${SRC_TAR}"

mkdir -p "$BUILD_ROOT" "$INSTALL_PREFIX"
cd "$BUILD_ROOT"

if [[ ! -f "$SRC_TAR" ]]; then
    echo "[INFO] Downloading ${SRC_URL}..."
    curl -fSL "$SRC_URL" -o "$SRC_TAR"
fi

if [[ ! -d "gromacs-${GMX_VERSION}" ]]; then
    echo "[INFO] Extracting ${SRC_TAR}..."
    tar -xzf "$SRC_TAR"
fi

RPATH_DIRS="${CUDA_HOME}/lib64;${MATH_HOME}/lib64;$(dirname "$CXX_BIN")/../lib64"
[[ -n "$FFTW_DIR" ]] && RPATH_DIRS="${RPATH_DIRS};${FFTW_DIR}/lib"
[[ -n "$HWLOC_DIR" ]] && RPATH_DIRS="${RPATH_DIRS};${HWLOC_DIR}/lib"

build_variant() {
    local mode="$1"  # tmpi or mpi
    local bdir="${BUILD_ROOT}/build_${mode}"
    local mpi_flag="OFF"
    local tmpi_flag="ON"
    local extra_mpi=()

    if [[ "$mode" == "mpi" ]]; then
        mpi_flag="ON"
        tmpi_flag="OFF"
        local mpicc mpicxx mpi_root
        mpicc="$(command -v mpicc)"
        mpicxx="$(command -v mpicxx)"
        mpi_root="$(cd "$(dirname "$mpicc")/.." && pwd)"
        extra_mpi=(
            "-DMPI_C_COMPILER=${mpicc}"
            "-DMPI_CXX_COMPILER=${mpicxx}"
            "-DCMAKE_INSTALL_RPATH=${RPATH_DIRS};${mpi_root}/lib"
        )
    else
        extra_mpi=("-DCMAKE_INSTALL_RPATH=${RPATH_DIRS}")
    fi

    echo ""
    echo "============================================================"
    echo " Building GROMACS ${GMX_VERSION} (${mode}) -> ${INSTALL_PREFIX}"
    echo " CUDA=${CUDA_HOME} | SM=${CUDA_SM} | SIMD=${SIMD_SET} | -j${JOBS}"
    echo "============================================================"

    rm -rf "$bdir"
    cmake -S "${BUILD_ROOT}/gromacs-${GMX_VERSION}" -B "$bdir" \
        -DCMAKE_INSTALL_PREFIX="$INSTALL_PREFIX" \
        -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_C_COMPILER="$CC_BIN" \
        -DCMAKE_CXX_COMPILER="$CXX_BIN" \
        -DGMX_MPI="$mpi_flag" \
        -DGMX_THREAD_MPI="$tmpi_flag" \
        -DGMX_OPENMP=ON \
        -DGMX_SIMD="$SIMD_SET" \
        -DGMX_GPU=CUDA \
        -DGMX_CUDA_TARGET_SM="$CUDA_SM" \
        -DCUDAToolkit_ROOT="$CUDA_HOME" \
        -DCMAKE_CUDA_COMPILER="${CUDA_HOME}/bin/nvcc" \
        -DCMAKE_CUDA_HOST_COMPILER="$CXX_BIN" \
        -DCUDA_CUFFT_INCLUDE_DIRS="${MATH_HOME}/include" \
        -DCUDA_cufft_LIBRARY="${MATH_HOME}/lib64/libcufft.so" \
        -DCMAKE_PREFIX_PATH="${MATH_HOME};${FFTW_DIR};${HWLOC_DIR}" \
        -DGMX_FFT_LIBRARY=fftw3 \
        -DGMX_HWLOC=ON \
        -DGMX_USE_RDTSCP=ON \
        -DGMX_BUILD_OWN_FFTW=OFF \
        -DCMAKE_INSTALL_RPATH_USE_LINK_PATH=ON \
        -DREGRESSIONTEST_DOWNLOAD=OFF \
        "${extra_mpi[@]}"

    cmake --build "$bdir" -j "$JOBS"
    cmake --install "$bdir"
}

if [[ "$BUILD_TMPI" -eq 1 ]]; then
    build_variant "tmpi"
fi
if [[ "$BUILD_MPI" -eq 1 ]]; then
    build_variant "mpi"
fi

echo ""
echo "[OK] Installed GROMACS ${GMX_VERSION} GPU into ${INSTALL_PREFIX}"
ls -lh "${INSTALL_PREFIX}/bin/gmx"*
echo "To activate: source ${INSTALL_PREFIX}/bin/GMXRC"
