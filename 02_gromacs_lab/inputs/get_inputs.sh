#!/usr/bin/env bash
# ==============================================================================
# Prepare bench.tpr for Lab 2 (GROMACS Hybrid & GPU Offload Benchmarks)
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
REPO_ROOT="$(cd "${LAB_DIR}/.." && pwd)"

MODE="local"
BOX_NM=10
NSTEPS=3000
OUT_TPR="${SCRIPT_DIR}/bench.tpr"

usage() {
    cat <<EOF
Usage: $(basename "$0") [OPTIONS]

Options:
  --mode local|download   'local' builds a ~99k-atom water box offline (default);
                          'download' fetches official water_GMX50_bare.tar.gz
  --box-nm N              Cubic water box edge length in nm for local mode (default: 10)
  --nsteps N              Override nsteps in benchmark.mdp (default: 3000)
  -o, --output PATH       Output .tpr path (default: ${OUT_TPR})
  -h, --help              Show this help
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --mode)    MODE="$2"; shift 2 ;;
        --box-nm)  BOX_NM="$2"; shift 2 ;;
        --nsteps)  NSTEPS="$2"; shift 2 ;;
        -o|--output) OUT_TPR="$2"; shift 2 ;;
        -h|--help) usage; exit 0 ;;
        *)         echo "[ERROR] Unknown option: $1" >&2; usage; exit 1 ;;
    esac
done

# Auto-load Spack GROMACS if needed
if ! command -v gmx_mpi >/dev/null 2>&1 && ! command -v gmx >/dev/null 2>&1; then
    if [[ -f "${REPO_ROOT}/env/setup_modules.sh" ]]; then
        # shellcheck disable=SC1091
        source "${REPO_ROOT}/env/setup_modules.sh" --no-profilers
    fi
fi

GMX_BIN="$(command -v gmx_mpi 2>/dev/null || command -v gmx 2>/dev/null || true)"
if [[ -z "$GMX_BIN" ]]; then
    echo "[ERROR] Neither 'gmx_mpi' nor 'gmx' found. Run: source ../env/setup_modules.sh" >&2
    exit 1
fi

WORK_DIR="$(mktemp -d "${SCRIPT_DIR}/.prep_XXXXXX")"
trap 'rm -rf "$WORK_DIR"' EXIT

OUT_DIR="$(dirname "$OUT_TPR")"
mkdir -p "$OUT_DIR"
TMP_TPR="${OUT_DIR}/.$(basename "$OUT_TPR").tmp.$$"
trap 'rm -rf "$WORK_DIR" "$TMP_TPR"' EXIT

MDP_FILE="${WORK_DIR}/benchmark.mdp"
cp "${SCRIPT_DIR}/benchmark.mdp" "$MDP_FILE"
sed -i -E "s/^nsteps[[:space:]]*=.*/nsteps                   = ${NSTEPS}/" "$MDP_FILE"

if [[ "$MODE" == "download" ]]; then
    URL="https://ftp.gromacs.org/pub/benchmarks/water_GMX50_bare.tar.gz"
    TARBALL="${WORK_DIR}/water_GMX50_bare.tar.gz"
    echo "[INFO] Downloading ${URL}..."
    curl -fsSL "$URL" -o "$TARBALL"
    tar -xzf "$TARBALL" -C "$WORK_DIR"
    SUBDIR="$(find "$WORK_DIR" -type d -name "0096" | head -n 1 || true)"
    if [[ -z "$SUBDIR" ]]; then
        echo "[ERROR] Could not locate 0096 water benchmark inside tarball." >&2
        exit 1
    fi
    "$GMX_BIN" grompp -f "$MDP_FILE" -po "${WORK_DIR}/mdout.mdp" -c "${SUBDIR}/conf.gro" -p "${SUBDIR}/topol.top" -o "$TMP_TPR" -maxwarn 2
elif [[ "$MODE" == "local" ]]; then
    echo "[INFO] Generating ${BOX_NM}x${BOX_NM}x${BOX_NM} nm SPC/E water box offline using ${GMX_BIN}..."
    "$GMX_BIN" solvate -cs spc216.gro -box "$BOX_NM" "$BOX_NM" "$BOX_NM" -o "${WORK_DIR}/water.gro" >/dev/null
    NWAT=$(awk '/OW/{c++} END{print c+0}' "${WORK_DIR}/water.gro")
    cat > "${WORK_DIR}/topol.top" <<EOF
#include "oplsaa.ff/forcefield.itp"
#include "oplsaa.ff/spce.itp"

[ system ]
IIT Jammu Workshop Water Box (${NWAT} molecules)

[ molecules ]
SOL    ${NWAT}
EOF
cat > "${WORK_DIR}/em.mdp" <<EOF
integrator               = steep
nsteps                   = 200
emtol                    = 500.0
cutoff-scheme            = Verlet
coulombtype              = PME
rcoulomb                 = 1.0
rvdw                     = 1.0
EOF
    "$GMX_BIN" grompp -f "${WORK_DIR}/em.mdp" -po "${WORK_DIR}/em_out.mdp" -c "${WORK_DIR}/water.gro" -p "${WORK_DIR}/topol.top" -o "${WORK_DIR}/em.tpr" -maxwarn 2 >/dev/null 2>&1
    echo "[INFO] Relaxing water box with 200-step energy minimization..."
    if [[ "$GMX_BIN" == *gmx_mpi ]]; then
        mpirun -np 1 --bind-to none "$GMX_BIN" mdrun -s "${WORK_DIR}/em.tpr" -ntomp 4 -noconfout -c "${WORK_DIR}/em.gro" -o "${WORK_DIR}/em.trr" -e "${WORK_DIR}/em.edr" -g "${WORK_DIR}/em.log" >/dev/null 2>&1
    else
        "$GMX_BIN" mdrun -s "${WORK_DIR}/em.tpr" -ntmpi 1 -ntomp 4 -noconfout -c "${WORK_DIR}/em.gro" -o "${WORK_DIR}/em.trr" -e "${WORK_DIR}/em.edr" -g "${WORK_DIR}/em.log" >/dev/null 2>&1
    fi
    "$GMX_BIN" grompp -f "$MDP_FILE" -po "${WORK_DIR}/mdout.mdp" -c "${WORK_DIR}/em.gro" -p "${WORK_DIR}/topol.top" -o "$TMP_TPR" -maxwarn 2
else
    echo "[ERROR] Invalid --mode '$MODE' (use 'local' or 'download')" >&2
    exit 1
fi

mv -f "$TMP_TPR" "$OUT_TPR"
echo "[OK] Generated benchmark TPR: ${OUT_TPR}"
ls -lh "$OUT_TPR"
