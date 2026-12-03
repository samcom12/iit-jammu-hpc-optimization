# Lab 2: GROMACS — Hybrid MPI/OpenMP, PP/PME Tuning & GPU Offloading (25 min)

## Objective
Explore why Molecular Dynamics (**GROMACS `mdrun`**) exhibits the *opposite* bottleneck profile from OpenFOAM:
- Short-range non-bonded kernels use **NxM cluster pair-lists** and **AVX-512 / AVX2 SIMD** (compute- and latency-bound).
- Long-range electrostatics use **3D-FFT Particle Mesh Ewald (PME)**, which requires all-to-all communication and careful **PP vs. PME** load balancing.
- Full **GPU residency** (`-nb gpu -pme gpu -bonded gpu -update gpu`) eliminates host↔device PCIe transfers every timestep.

---

## Prerequisites

Load the Spack GROMACS + OpenMPI environment from the repository root:

```bash
# CPU node (loads gromacs@2026.1~cuda -> gmx_mpi with AVX-512):
source ../env/setup_modules.sh

# GPU node (auto-loads custom $HOME/apps/gromacs-2026.1-gpu-a100 if built, plus cuda@13.3.0 nsys/ncu):
source ../env/setup_modules.sh --gpu
```

> **Building Maximum-Performance GPU GROMACS (`CUDA 13.2` + `SM=80` + `AVX_512`):**
> See [../docs/INSTALL_GROMACS_GPU.md](../docs/INSTALL_GROMACS_GPU.md) and run `../env/build_gromacs_gpu.sh` on `login01` so `setup_modules.sh --gpu` activates both thread-MPI `gmx` and GPU-aware `gmx_mpi`.

> **Note on Spack `gmx_mpi` vs. thread-MPI `gmx`:**
> Spack builds GROMACS with external OpenMPI (`gmx_mpi`), where MPI ranks are launched via `mpirun -np <N> gmx_mpi mdrun -ntomp <T>`. The lab scripts auto-detect `gmx_mpi` vs. thread-MPI `gmx` and pass the appropriate flags automatically.

---

## Step 0: Prepare Benchmark Input (`bench.tpr`)

Generate a ~96,000-atom SPC/TIP3P water box `bench.tpr` locally (no internet required) or download `water_GMX50`:

```bash
./inputs/get_inputs.sh
```

---

## Exercises

### Exercise 1: Hybrid MPI × OpenMP Sweep (Fixed Core Count)
Run `sweep_hybrid.sh` across a fixed core budget (default: 16 cores):
- `16 MPI × 1 OpenMP`
- `4 MPI × 4 OpenMP`
- `1 MPI × 16 OpenMP`

```bash
./scripts/sweep_hybrid.sh --cores 16
```

Inspect `ns/day` and the `R E A L   C Y C L E   A N D   T I M E   A C C O U N T I N G` table in `md.log` using `parse_mdlog.py`. Look for:
- High `Wait + Comm. F` / `PME wait for PP` at `16 × 1` (halo/FFT latency overhead).
- Reduced SIMD/NUMA locality or OpenMP thread contention at `1 × 16`.
- Sweet spot around `4 × 4` (or `8 × 2` on larger nodes).

### Exercise 2: Core Pinning (`-pin on`), Dynamic Load Balancing (`-dlb yes`) & `-npme`
`sweep_hybrid.sh` also runs a tuned configuration with `-pin on -dlb yes` (and `-npme` when `ranks >= 4`). Compare `Force %`, `Wait/Comm %`, and `PME %` in the parsed output.

### Exercise 3: GPU Offloading & Nsight Systems Timeline (On `gpu` Partition)
Submit or run interactively on a GPU node (`--partition=gpu`, nodes `rkgpu*`):

```bash
# Prepare offline 98,319-atom water box (auto-called if omitted)
./inputs/get_inputs.sh

# Benchmark CPU vs Partial GPU vs Full GPU-Resident (+ nsys timeline)
sbatch scripts/submit_slurm_gpu.sh

# Dedicated Nsight Systems profiler job (generates nsys_comparison.txt + .nsys-rep)
sbatch scripts/profile_gromacs_gpu_slurm.sh
```

Or run the dedicated CPU profiler Slurm job (VTune + Advisor Roofline + Wallcycle):
```bash
sbatch scripts/submit_slurm_cpu.sh
sbatch scripts/profile_gromacs_cpu_slurm.sh
```

Or run locally inside an allocated GPU shell:
```bash
./scripts/run_gpu_offload.sh --ntmpi 1 --ntomp 8 --nsys
```

Compare:
1. **CPU-only:** `-nb cpu -pme cpu -bonded cpu -update cpu`
2. **Partial GPU (forces only):** `-nb gpu -pme cpu` (PCIe host↔device copies every step)
3. **Full GPU-resident:** `-nb gpu -pme gpu -update gpu` (add `-bonded gpu` for protein/membrane systems with bonded terms)

---

## Analyzing & Plotting Results

```bash
python3 scripts/parse_mdlog.py runs/*/md.log \
  --csv runs/gromacs_summary.csv \
  --plot runs/gromacs_wallcycle.png
```
