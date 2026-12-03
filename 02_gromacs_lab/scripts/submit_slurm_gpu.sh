#!/usr/bin/env bash
#SBATCH --job-name=gromacs_gpu_lab
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --gres=gpu:1
#SBATCH --time=00:25:00
#SBATCH --output=slurm_gromacs_gpu_%j.out
#SBATCH --error=slurm_gromacs_gpu_%j.err
#SBATCH --partition=gpu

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

NTOMP="${NTOMP:-${SLURM_CPUS_PER_TASK:-8}}"
NSTEPS="${NSTEPS:-20000}"
NSYS_FLAG=""
if [[ "${USE_NSYS:-1}" -eq 1 ]]; then
    NSYS_FLAG="--nsys"
fi

echo "[INFO] Running GROMACS GPU offload progression on $(hostname) with NTOMP=${NTOMP}, NSTEPS=${NSTEPS}"
# shellcheck disable=SC2086
"${REPO_ROOT}/02_gromacs_lab/scripts/run_gpu_offload.sh" --ntmpi 1 --ntomp "$NTOMP" --nsteps "$NSTEPS" ${NSYS_FLAG}
