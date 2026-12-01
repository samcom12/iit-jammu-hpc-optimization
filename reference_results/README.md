# Reference Benchmark Logs & Generated Plots

This directory contains **real 48-core Cascade Lake cluster outputs** (`Intel Xeon Gold 6240R`, 2 sockets × 24 cores, 2 NUMA nodes) captured via SLURM on `rkcn051` (OpenFOAM v2512) and `rkcn055` (GROMACS 2026.1 AVX-512), plus sample GPU-node logs for parser verification.

## Quick Verification

```bash
# OpenFOAM (48-core vs. 24-core memory-bandwidth saturation, 300 iterations)
python3 ../01_openfoam_lab/scripts/parse_times.py openfoam/*.log

# GROMACS (48-core hybrid MPI/OpenMP, -dlb, -npme 1, and sample GPU logs)
python3 ../02_gromacs_lab/scripts/parse_mdlog.py gromacs/*.log
```

## Key Observations from Captured Cluster Runs

### OpenFOAM (`openfoam/`)
- Generated artifacts: [openfoam_summary.csv](openfoam/openfoam_summary.csv) and [openfoam_speedup.svg](openfoam/openfoam_speedup.svg).
- Scaling from `24` pinned cores (`10.66 s`) to `48` pinned cores (`7.99 s`) yields only **1.33× speedup** for 2× cores because `simpleFoam` saturates socket memory bandwidth.
- Explicit core/NUMA pinning (`03_scotch_pinned_48c`: `7.99 s`) improves on unpinned `scotch` (`8.35 s`). Note that on a regular Cartesian `blockMesh` cube, `simple` (`4×4×3`) aligns cleanly with the structured grid (`7.58 s`), whereas `scotch` shines on unstructured meshes.

### GROMACS (`gromacs/`)
- Generated artifacts: [gromacs_summary.csv](gromacs/gromacs_summary.csv) and [gromacs_wallcycle.svg](gromacs/gromacs_wallcycle.svg).
- On 48 cores (`98,319`-atom SPC/E water box, 5000 steps):
  - `01_48mpi_1omp` (`79.95 ns/day`, auto-split `32 PP + 16 PME`) leads on this system.
  - `04_6mpi_8omp_dlb` (`66.60 ns/day`) outperforms `02_6mpi_8omp` (`64.80 ns/day`) via dynamic load balancing.
  - `05_6mpi_8omp_npme1` (`50.91 ns/day`) demonstrates severe PP/PME imbalance (`40.1%` Wait/Comm) when forcing `5 PP + 1 PME` ranks (`33.8%` performance loss noted in `md.log`).
- `06_gpu_nb_only_sample.log` and `07_gpu_resident_sample.log` are compact sample GPU-node logs (kept for offline parser/test coverage; on the cluster `rkgpu` nodes, `gromacs@2026.1+cuda` requires matching CUDA 13.3 runtime/driver alignment).
