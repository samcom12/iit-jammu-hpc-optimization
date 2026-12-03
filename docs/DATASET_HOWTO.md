# Datasets, Input Generation & Case Scaling Guide

This guide explains **both benchmark datasets**, how to generate them **completely offline on compute/login nodes without internet access**, how to scale problem sizes up or down, and how every script locates them automatically without manual file edits.

---

## Quick Summary (Zero-Intervention Defaults)

| Lab | Dataset | Size / System | How It Is Prepared | External Download Needed? |
| :--- | :--- | :--- | :--- | :--- |
| **Lab 1 (OpenFOAM)** | 3D Lid-Driven Cavity (laminar steady-state `simpleFoam`) | `68 × 68 × 68 = 314,432` hexahedral cells | Built-in template [01_openfoam_lab/case_baseline/](../01_openfoam_lab/case_baseline/); `blockMesh` generates the mesh automatically | **No** (100% self-contained) |
| **Lab 2 (GROMACS)** | SPC/E Cubic Water Box (Verlet `1.0 nm` + PME, `2 fs` step) | `10 nm × 10 nm × 10 nm` (`98,319` atoms / `32,773` water molecules) | Auto-generated offline by [02_gromacs_lab/inputs/get_inputs.sh](../02_gromacs_lab/inputs/get_inputs.sh) using built-in `spc216.gro` + `oplsaa.ff` + 200-step energy minimization | **No** (optional `--mode download` available) |

---

## Dataset 1: OpenFOAM 3D Cavity (`314,432` Cells)

### 1. Structure Checked Into Git
All mesh/boundary/solver dictionaries live under `01_openfoam_lab/case_baseline/`:
- `0/U`, `0/p` — Moving top lid (`U = (1 0 0)`), fixed no-slip walls (`fixedWalls`), zero-gradient front/back (`empty` removed for 3D depth).
- `constant/transportProperties`, `constant/turbulenceProperties` — Incompressible Newtonian laminar flow (`nu = 1e-05`).
- `system/blockMeshDict` — `hex (0 1 2 3 4 5 6 7) (68 68 68) simpleGrading (1 1 1)` = **`314,432` cells** (`~6,550` cells/rank on 48 cores).
- `system/fvSolution` & [configs/fvSolution.gamg](../01_openfoam_lab/configs/fvSolution.gamg) — Baseline uses `PCG` + `DIC` (SpMV memory-bandwidth bound); `--with-gamg` switches `p` to `GAMG` + `GaussSeidel` plus `fileHandler collated`.

### 2. Zero-Intervention Execution
You do **not** need to run `blockMesh` or `decomposePar` manually:
```bash
# Generates _mesh_base once via blockMesh, decomposes with simple & scotch, and runs sweeps
./01_openfoam_lab/scripts/run_local.sh --ranks 48 --end-time 300 --with-gamg
```

### 3. How to Scale the Mesh Up/Down (Optional Exploration)
To test larger memory footprints (> L3 cache `2 × 35.75 MiB`), edit the single cell-count tuple in [01_openfoam_lab/case_baseline/system/blockMeshDict](../01_openfoam_lab/case_baseline/system/blockMeshDict):
- `(68 68 68)` → **`314,432` cells** (workshop default, ~3–10 s per 300 steps on 48 cores)
- `(100 100 100)` → **`1,000,000` cells** (~20,833 cells/rank on 48 cores)
- `(128 128 128)` → **`2,097,152` cells** (~43,690 cells/rank on 48 cores, multi-node candidate)

---

## Dataset 2: GROMACS `bench.tpr` (`98,319`-Atom Water Box or `water_GMX50`)

### 1. Default Offline Mode (`--mode local`)
Run once from anywhere in the repo (all Lab 2 scripts also auto-invoke this atomically if `bench.tpr` is missing):
```bash
./02_gromacs_lab/inputs/get_inputs.sh --mode local --box-nm 10 --nsteps 3000
```
What `get_inputs.sh` does under the hood:
1. Solvates a `10 × 10 × 10 nm` cubic box using GROMACS's shipped `spc216.gro` template + `oplsaa.ff/spce.itp` (`32,773` water molecules = `98,319` atoms).
2. Runs a **200-step steepest-descent energy minimization (`steep`)** so raw solvated water molecules never have close atomic overlaps that trigger SETTLE/LINCS coordinate blow-ups (which otherwise dump `step*.pdb` crash files).
3. Compiles [02_gromacs_lab/inputs/benchmark.mdp](../02_gromacs_lab/inputs/benchmark.mdp) (`dt = 0.002 ps`, Verlet `1.0 nm`, `nstlist = 20`, PME `fourierspacing = 0.12`, V-rescale `300 K`, compressed/coord I/O disabled) into `02_gromacs_lab/inputs/bench.tpr` via an atomic temporary file move (`mv -f`), making it safe even when multiple Slurm jobs inspect it.

### 2. Download Mode (`--mode download` — Official `water_GMX50` Dataset)
On internet-enabled nodes (`login01`), fetch the official GROMACS `water_GMX50_bare` benchmark tarball (`0096` = `96,000` atoms, `0384` = `384,000` atoms, `1536` = `1.536M` atoms):
```bash
./02_gromacs_lab/inputs/get_inputs.sh --mode download --nsteps 5000
```

### 3. Scaling the Water Box for Larger Nodes or Multi-GPU Runs
```bash
# ~170k atoms (12 nm cube) for 5,000 steps
./02_gromacs_lab/inputs/get_inputs.sh --mode local --box-nm 12 --nsteps 5000

# ~330k atoms (15 nm cube) for multi-GPU saturation (2x A100)
./02_gromacs_lab/inputs/get_inputs.sh --mode local --box-nm 15 --nsteps 20000
```

---

## Common Pitfalls Handled Automatically by Scripts
1. **Compute nodes missing `/usr/bin/git`:** `env/setup_modules.sh` & `env/build_gromacs_gpu.sh` prepend Spack's `git` binary before initializing Spack.
2. **Spack `GMXRC` under `set -u`:** All scripts wrap `source GMXRC` with `set +u ... set -u` so Bash strict mode never aborts.
3. **Intel Advisor locale crash (`LC_ALL`):** Profiler scripts explicitly export `LC_ALL=C` before running `advisor`.
4. **VTune hardware PMU permissions (`perf_event_paranoid = 2`):** Profiler scripts auto-check `/proc/sys/kernel/perf_event_paranoid` and use `-knob sampling-mode=sw` safely when kernel PMU access is restricted.
5. **Parallel Slurm race on `bench.tpr`:** Pre-run `./env/preflight_check.sh --prepare-inputs` (or `./env/submit_all_labs_slurm.sh`), and `get_inputs.sh` writes `bench.tpr` via a PID-scoped temporary file and atomic `mv -f`.
