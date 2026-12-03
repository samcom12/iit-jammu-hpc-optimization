#!/usr/bin/env bash
#SBATCH --job-name=gromacs_gpu_prof
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --gres=gpu:1
#SBATCH --time=00:25:00
#SBATCH --output=slurm_gromacs_gpu_prof_%j.out
#SBATCH --error=slurm_gromacs_gpu_prof_%j.err
#SBATCH --partition=gpu
# Usage:
#   sbatch 02_gromacs_lab/scripts/profile_gromacs_gpu_slurm.sh
#   NSTEPS=20000 ENABLE_NCU=1 sbatch 02_gromacs_lab/scripts/profile_gromacs_gpu_slurm.sh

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
source "${REPO_ROOT}/env/setup_modules.sh" --gpu --profilers

LAB_DIR="${REPO_ROOT}/02_gromacs_lab"
PROF_DIR="${LAB_DIR}/runs_profile_gpu"
TPR_FILE="${LAB_DIR}/inputs/bench.tpr"
NTOMP="${NTOMP:-${SLURM_CPUS_PER_TASK:-8}}"
NSTEPS="${NSTEPS:-20000}"
ENABLE_NCU="${ENABLE_NCU:-0}"

if [[ ! -f "$TPR_FILE" ]]; then
    "${LAB_DIR}/inputs/get_inputs.sh" --mode local -o "$TPR_FILE"
fi

GMX_BIN="$(command -v gmx 2>/dev/null || command -v gmx_mpi 2>/dev/null || true)"
if [[ -z "$GMX_BIN" ]]; then
    echo "[ERROR] No GPU-enabled GROMACS binary found." >&2
    exit 1
fi

IS_EXT_MPI=1
if "$GMX_BIN" --version 2>/dev/null | grep -qiE "MPI library:[[:space:]]*thread_mpi"; then
    IS_EXT_MPI=0
fi

rm -rf "$PROF_DIR"
mkdir -p "$PROF_DIR"

run_gpu_prof_case() {
    local label="$1"
    local offload_flags="$2"
    local use_nsys="$3"
    local out_dir="${PROF_DIR}/${label}"
    mkdir -p "$out_dir"

    local cmd=()
    if [[ "$use_nsys" -eq 1 ]] && command -v nsys >/dev/null 2>&1; then
        cmd+=(nsys profile --trace=cuda,nvtx,osrt --output="${out_dir}/${label}" --force-overwrite=true)
    fi

    if [[ "$IS_EXT_MPI" -eq 1 ]]; then
        cmd+=(mpirun -np 1 --bind-to none "$GMX_BIN" mdrun)
    else
        cmd+=("$GMX_BIN" mdrun -ntmpi 1)
    fi
    # shellcheck disable=SC2206
    local flag_arr=( $offload_flags )
    cmd+=(-s "$TPR_FILE" -ntomp "$NTOMP" -nsteps "$NSTEPS" -pin on -noconfout -notunepme "${flag_arr[@]}")

    (
        cd "$out_dir"
        OMP_NUM_THREADS="$NTOMP" "${cmd[@]}" > mdrun.stdout.log 2>&1
    )
    grep -E "^Performance:" "${out_dir}/md.log" | tail -n 1 || true
}

echo "=== GROMACS A100 Profiler Run on $(hostname) (NTOMP=${NTOMP}, NSTEPS=${NSTEPS}) ==="
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader || true

run_gpu_prof_case "01_cpu_only_8c"   "-nb cpu -pme cpu -bonded cpu -update cpu" 0
run_gpu_prof_case "02_gpu_nb_only"   "-nb gpu -pme cpu" 1
run_gpu_prof_case "03_gpu_resident"  "-nb gpu -pme gpu -update gpu" 1

# Generate human-readable Nsight Systems kernel & PCIe H2D/D2H comparison report
STATS_OUT="${PROF_DIR}/nsys_comparison.txt"
{
    echo "NVIDIA Nsight Systems Comparison on $(hostname) ($(date -Is))"
    echo "================================================================"
    for rep in "${PROF_DIR}/02_gpu_nb_only/02_gpu_nb_only.nsys-rep" "${PROF_DIR}/03_gpu_resident/03_gpu_resident.nsys-rep"; do
        if [[ -f "$rep" ]] && command -v nsys >/dev/null 2>&1; then
            echo ""
            echo ">>> REPORT: ${rep}"
            nsys stats --report cuda_gpu_kern_sum,cuda_gpu_mem_time_sum "$rep" 2>&1 || true
        fi
    done
} > "$STATS_OUT"
echo "[OK] Nsight Systems stats summary written to ${STATS_OUT}"

# Optional Nsight Compute single-kernel micro-audit (short 100-step probe, launch-count capped)
if [[ "$ENABLE_NCU" -eq 1 ]] && command -v ncu >/dev/null 2>&1; then
    echo "[INFO] Capturing Nsight Compute micro-profile on nbnxn kernel (first 2 launches)..."
    mkdir -p "${PROF_DIR}/04_ncu_kernel"
    (
        cd "${PROF_DIR}/04_ncu_kernel"
        if [[ "$IS_EXT_MPI" -eq 1 ]]; then
            ncu --set roofline --launch-count 2 --kernel-name regex:nbnxn -o ncu_nbnxn \
                mpirun -np 1 --bind-to none "$GMX_BIN" mdrun -s "$TPR_FILE" -ntomp "$NTOMP" -nsteps 100 -noconfout -nb gpu -pme gpu -update gpu > ncu.stdout.log 2>&1 || true
        else
            ncu --set roofline --launch-count 2 --kernel-name regex:nbnxn -o ncu_nbnxn \
                "$GMX_BIN" mdrun -s "$TPR_FILE" -ntmpi 1 -ntomp "$NTOMP" -nsteps 100 -noconfout -nb gpu -pme gpu -update gpu > ncu.stdout.log 2>&1 || true
        fi
    )
fi

python3 "${LAB_DIR}/scripts/parse_mdlog.py" \
    "${PROF_DIR}"/0*/md.log \
    --csv "${PROF_DIR}/gromacs_gpu_profile_summary.csv" \
    --plot "${PROF_DIR}/gromacs_gpu_profile_wallcycle.png" || true

echo "[DONE] GROMACS GPU profiler artifacts written to ${PROF_DIR}/"
