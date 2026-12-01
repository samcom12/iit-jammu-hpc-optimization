#!/usr/bin/env bash
#SBATCH --job-name=openfoam_opt_lab
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=16
#SBATCH --time=00:20:00
#SBATCH --exclusive
#SBATCH --output=slurm_openfoam_%j.out
#SBATCH --error=slurm_openfoam_%j.err
# Optional: specify partition via `sbatch --partition=cpu submit_slurm.sh`
#SBATCH --partition=cpu

set -euo pipefail

REPO_ROOT="${SLURM_SUBMIT_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
if [[ -f "${REPO_ROOT}/env/setup_modules.sh" ]]; then
    # shellcheck disable=SC1091
    source "${REPO_ROOT}/env/setup_modules.sh"
elif [[ -f "${REPO_ROOT}/../env/setup_modules.sh" ]]; then
    REPO_ROOT="$(cd "${REPO_ROOT}/.." && pwd)"
    # shellcheck disable=SC1091
    source "${REPO_ROOT}/env/setup_modules.sh"
fi

RANKS="${RANKS:-${SLURM_NTASKS:-16}}"
END_TIME="${END_TIME:-100}"
PROFILER="${PROFILER:-none}"

echo "[INFO] Running OpenFOAM Lab 1 on $(hostname) with RANKS=${RANKS}, END_TIME=${END_TIME}"
"${REPO_ROOT}/01_openfoam_lab/scripts/run_local.sh" \
    --ranks "$RANKS" \
    --end-time "$END_TIME" \
    --profiler "$PROFILER"
