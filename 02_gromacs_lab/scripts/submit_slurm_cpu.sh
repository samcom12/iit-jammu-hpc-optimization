#!/usr/bin/env bash
#SBATCH --job-name=gromacs_cpu_lab
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=48
#SBATCH --time=00:25:00
#SBATCH --exclusive
#SBATCH --output=slurm_gromacs_cpu_%j.out
#SBATCH --error=slurm_gromacs_cpu_%j.err
#SBATCH --partition=cpu
# Override partition on CLI if needed: `sbatch --partition=standard 02_gromacs_lab/scripts/submit_slurm_cpu.sh`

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
source "${REPO_ROOT}/env/setup_modules.sh" --no-profilers

CORES="${CORES:-${SLURM_NTASKS:-48}}"
NSTEPS="${NSTEPS:-5000}"

echo "[INFO] Running GROMACS CPU hybrid sweep on $(hostname) with CORES=${CORES}, NSTEPS=${NSTEPS}"
"${REPO_ROOT}/02_gromacs_lab/scripts/sweep_hybrid.sh" --cores "$CORES" --nsteps "$NSTEPS"
