#!/usr/bin/env bash
#SBATCH --job-name=openfoam_opt_lab
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=48
#SBATCH --time=00:25:00
#SBATCH --exclusive
#SBATCH --output=slurm_openfoam_%j.out
#SBATCH --error=slurm_openfoam_%j.err
#SBATCH --partition=cpu
# Override partition on CLI if needed: `sbatch --partition=standard 01_openfoam_lab/scripts/submit_slurm.sh`

set -euo pipefail

# Locate repository root regardless of whether sbatch was launched from repo root, lab dir, or scripts dir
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
source "${REPO_ROOT}/env/setup_modules.sh"

RANKS="${RANKS:-${SLURM_NTASKS:-48}}"
END_TIME="${END_TIME:-300}"
PROFILER="${PROFILER:-none}"
WITH_GAMG="${WITH_GAMG:-1}"

GAMG_FLAG=""
if [[ "$WITH_GAMG" -eq 1 ]]; then
    GAMG_FLAG="--with-gamg"
fi

echo "[INFO] Running OpenFOAM Lab 1 on $(hostname) with RANKS=${RANKS}, END_TIME=${END_TIME}, WITH_GAMG=${WITH_GAMG}"
# shellcheck disable=SC2086
"${REPO_ROOT}/01_openfoam_lab/scripts/run_local.sh" \
    --ranks "$RANKS" \
    --end-time "$END_TIME" \
    --profiler "$PROFILER" \
    ${GAMG_FLAG}
