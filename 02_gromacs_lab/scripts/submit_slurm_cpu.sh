#!/usr/bin/env bash
#SBATCH --job-name=gromacs_cpu_lab
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=48
#SBATCH --time=00:20:00
#SBATCH --exclusive
#SBATCH --output=slurm_gromacs_cpu_%j.out
#SBATCH --error=slurm_gromacs_cpu_%j.err
#SBATCH --partition=cpu

set -euo pipefail

REPO_ROOT="${SLURM_SUBMIT_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
if [[ ! -f "${REPO_ROOT}/env/setup_modules.sh" && -f "${REPO_ROOT}/../env/setup_modules.sh" ]]; then
    REPO_ROOT="$(cd "${REPO_ROOT}/.." && pwd)"
fi

# shellcheck disable=SC1091
source "${REPO_ROOT}/env/setup_modules.sh" --no-profilers

CORES="${CORES:-${SLURM_NTASKS:-16}}"
NSTEPS="${NSTEPS:-3000}"

echo "[INFO] Running GROMACS CPU hybrid sweep on $(hostname) with CORES=${CORES}, NSTEPS=${NSTEPS}"
"${REPO_ROOT}/02_gromacs_lab/scripts/sweep_hybrid.sh" --cores "$CORES" --nsteps "$NSTEPS"
