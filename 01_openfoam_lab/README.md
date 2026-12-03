# Lab 1: OpenFOAM — Mesh Decomposition, NUMA Pinning & Memory Bandwidth (25 min)

## Objective
Investigate why unstructured Finite Volume CFD (**OpenFOAM `simpleFoam`**) is dominated by **Sparse Matrix-Vector Multiplication (SpMV)**, indirect memory accesses, MPI halo exchange, and NUMA memory bandwidth saturation.

- **Case:** Refined 3D Lid-Driven Cavity (`68 × 68 × 68 = 314,432` cells, laminar steady-state `simpleFoam`, 100 iterations).
- **Target runtime:** ~30–60 seconds per configuration on 1 compute node (16–48 cores).

---

## Prerequisites

Load the Spack OpenFOAM + OpenMPI + Intel VTune/Advisor environment from the repository root:

```bash
source ../env/setup_modules.sh
```

---

## Exercises

### Exercise 1: Baseline (`simple` Decomposition, Unpinned) & Profiling
1. Inspect the default decomposition in [configs/decomposeParDict.simple](configs/decomposeParDict.simple).
2. Run the automated benchmark suite (or run individually):
   ```bash
   ./scripts/run_local.sh --ranks 16 --end-time 100
   ```
3. **Optional Hardware Profiling (VTune / Advisor / perf):**
   Since `intel-oneapi-vtune` and `intel-oneapi-advisor` are installed in `/home/apps/spack`:
   ```bash
   # Profile hotspots or memory bandwidth saturation with VTune:
   ./scripts/run_local.sh --ranks 16 --end-time 50 --profiler vtune

   # Or collect a Roofline survey with Intel Advisor on a decomposed case:
   advisor --collect=roofline --project-dir=./advisor_openfoam -- mpirun -np 16 --bind-to core simpleFoam -parallel
   ```

### Exercise 2: Decomposition Optimization (`simple` vs. `scotch`)
- `simple` slices the domain geometrically along Cartesian axes (`4 × 2 × 2`), which often creates elongated subdomains with high surface-to-volume halo overhead.
- `scotch` ([configs/decomposeParDict.scotch](configs/decomposeParDict.scotch)) uses graph partitioning to minimize inter-rank boundary faces and balance cell counts.
- Compare `01_simple_unpinned` vs. `02_scotch_unpinned` in the `parse_times.py` output.

### Exercise 3: NUMA Pinning & Memory-Bandwidth Saturation
Compare:
- `02_scotch_unpinned`: `mpirun --bind-to none` (OS scheduler may migrate processes across NUMA sockets).
- `03_scotch_pinned`: `mpirun --bind-to core --map-by ppr:<ranks/2>:numa` (locks each rank to a physical core and balances evenly across both NUMA sockets).
- `04_scotch_pinned_50pct`: Uses **50% of the ranks** (`ranks/2`) pinned evenly across sockets (`--bind-to core --map-by ppr:<ranks/4>:numa`). Notice how sub-linearly the runtime increases—or even approaches 100% performance—because `simpleFoam` saturates memory channels long before all cores are busy!

### Optional Stretch: Linear Solver (`GAMG`) & Collated I/O (Zero Manual Edits)
Use `--with-gamg` (or `WITH_GAMG=1` in Slurm) to run `05_scotch_pinned_<N>c_gamg_collated` with [configs/fvSolution.gamg](configs/fvSolution.gamg) (`GAMG` + `GaussSeidel`) and `fileHandler collated;`:
```bash
./scripts/run_local.sh --ranks 48 --end-time 300 --with-gamg
```

---

## Submitting Benchmarks & Profilers via SLURM

See [../docs/DATASET_HOWTO.md](../docs/DATASET_HOWTO.md) for mesh generation and scaling details.

1. **Full Benchmark Suite (`simple`, `scotch` unpinned/pinned, 50% cores, + `GAMG` collated):**
   ```bash
   sbatch scripts/submit_slurm.sh
   # Override partition or ranks/steps via CLI flags / env vars:
   RANKS=32 END_TIME=300 sbatch --partition=standard scripts/submit_slurm.sh
   ```

2. **Dedicated Hardware Profiler Job (Intel VTune Hotspots/BW + Intel Advisor Roofline):**
   ```bash
   sbatch scripts/profile_openfoam_slurm.sh
   # Outputs vtune_*.txt, advisor_roofline.html, advisor_topdown.txt in runs_profile/
   ```

---

## Analyzing & Plotting Results

```bash
python3 scripts/parse_times.py runs/*/log.simpleFoam \
  --csv runs/openfoam_summary.csv \
  --plot runs/openfoam_speedup.png
```
(`--plot` generates a PNG figure when `matplotlib` is available, and always prints a terminal table + ASCII speedup chart.)
