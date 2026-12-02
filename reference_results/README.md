# Reference Benchmark Logs, Nsight Summaries & Generated Plots

This directory contains **real cluster outputs** captured via SLURM on:
- **`rkcn051`** (OpenFOAM v2512, 48-core Cascade Lake `Intel Xeon Gold 6240R`)
- **`rkcn055`** (GROMACS 2026.1 `AVX_512` CPU, 48-core Cascade Lake)
- **`rkgpu001`** (Custom GROMACS 2026.1 `AVX_512` + `CUDA 13.2` + `SM_80` build on `NVIDIA A100 80GB PCIe`)

## Quick Verification

```bash
# OpenFOAM (48-core vs. 24-core memory-bandwidth saturation, 300 iterations)
python3 ../01_openfoam_lab/scripts/parse_times.py openfoam/*.log

# GROMACS (48-core CPU hybrid sweep + NVIDIA A100 GPU offload progression)
python3 ../02_gromacs_lab/scripts/parse_mdlog.py gromacs/*.log
```

## Key Observations from Captured Cluster Runs

### OpenFOAM (`openfoam/`)
- Generated artifacts: [openfoam_summary.csv](openfoam/openfoam_summary.csv) and [openfoam_speedup.svg](openfoam/openfoam_speedup.svg).
- Scaling from `24` pinned cores (`10.66 s`) to `48` pinned cores (`7.99 s`) yields only **1.33× speedup** for 2× cores because `simpleFoam` saturates socket memory bandwidth.
- Explicit core/NUMA pinning (`03_scotch_pinned_48c`: `7.99 s`) improves on unpinned `scotch` (`8.35 s`).

### GROMACS (`gromacs/`)
- Generated artifacts: [gromacs_summary.csv](gromacs/gromacs_summary.csv), [gromacs_wallcycle.svg](gromacs/gromacs_wallcycle.svg), [gromacs_gpu_summary.csv](gromacs/gromacs_gpu_summary.csv), [gromacs_gpu_wallcycle.svg](gromacs/gromacs_gpu_wallcycle.svg), and [nsys_a100_summary.txt](gromacs/nsys_a100_summary.txt).
- **48-core CPU (`rkcn055`, 98,319-atom SPC/E water box, 5000 steps):**
  - `01_48mpi_1omp` (`79.95 ns/day`, auto-split `32 PP + 16 PME`) leads on CPU.
  - `04_6mpi_8omp_dlb` (`66.60 ns/day`) improves over `02_6mpi_8omp` (`64.80 ns/day`) via dynamic load balancing.
  - `05_6mpi_8omp_npme1` (`50.91 ns/day`) exposes PP/PME imbalance (`40.1%` Wait/Comm) when forcing `5 PP + 1 PME`.
- **NVIDIA A100 80GB PCIe (`rkgpu001`, 98,319-atom minimized water box, 20,000 steps, 8 CPU cores):**
  - `06_a100_cpu_only_8c`: `21.45 ns/day` (`161.11 s`, `1.00×`)
  - `07_a100_gpu_nb_only` (`-nb gpu -pme cpu`): `60.15 ns/day` (`57.46 s`, `2.80×`; `25,809` D2H + `24,619` H2D PCIe transfers in `nsys`)
  - `08_a100_gpu_resident` (`-nb gpu -pme gpu -update gpu`): **`337.22 ns/day`** (`10.25 s`, **`15.72×`** vs. 8 CPU cores and **4.22×** faster than 48 CPU cores; PCIe transfers cut to `6,411` D2H + `4,830` H2D)
