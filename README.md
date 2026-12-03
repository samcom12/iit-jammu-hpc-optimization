# IIT Jammu HPC Optimization Workshop: OpenFOAM & GROMACS Case Studies

Companion repository for the 3-hour hands-on workshop **"Contrasting Performance Bottlenecks in HPC: Unstructured CFD (OpenFOAM) vs. Molecular Dynamics (GROMACS)"** at IIT Jammu.

- **Repository:** `https://github.com/samcom12/iit-jammu-hpc-optimization`
- **Core Narrative:**
  - **OpenFOAM** (unstructured Finite Volume Method) is **memory-bandwidth, indirect-addressing, MPI-halo, and NUMA-placement bound**.
  - **GROMACS** (Molecular Dynamics) is **compute-, SIMD- (AVX2/AVX-512), latency-, load-balance-, and GPU-offload bound**.

---

## 3-Hour Session Schedule

| Time | Duration | Segment | Focus |
| :--- | :--- | :--- | :--- |
| 0:00 – 0:25 | 25 min | **Part 1: Optimization Methodology** | Roofline model, profiling-first mindset, hardware bottlenecks |
| 0:25 – 1:05 | 40 min | **Part 2: OpenFOAM Case Study** | Memory bandwidth, mesh decomposition, NUMA & MPI pinning |
| 1:05 – 1:20 | 15 min | **Break** | Q&A and environment check for hands-on |
| 1:20 – 2:00 | 40 min | **Part 3: GROMACS Case Study** | Hybrid MPI+OpenMP, SIMD, PP/PME load balancing, GPU offload |
| 2:00 – 2:50 | 50 min | **Part 4: Hands-On Lab** | Live profiling, parameter sweeps, and speedup analysis |
| 2:50 – 3:00 | 10 min | **Wrap-Up & Q&A** | Key takeaways, profiling checklist, GitHub repo walkthrough |

---

## Repository Layout

```text
iit-jammu-hpc-optimization/
├── README.md                     # Workshop overview, prerequisites, quickstart
├── slides/                       # 36-slide deck in HTML5, PPTX, & PDF + 300-DPI charts
├── env/
│   ├── setup_modules.sh          # Spack (/home/apps/spack) & custom GPU GROMACS loader
│   ├── build_gromacs_gpu.sh      # Builds CUDA 13.2 + SM_80 + AVX_512 GROMACS (gmx & gmx_mpi)
│   └── spack.yaml                # Reproducible Spack environment specification
├── docs/
│   └── INSTALL_GROMACS_GPU.md    # Seamless A100 GROMACS GPU build & tuning guide
├── 01_openfoam_lab/              # Lab 1: 3D cavity OpenFOAM decomposition, NUMA pinning & VTune/Advisor
├── 02_gromacs_lab/               # Lab 2: GROMACS hybrid MPI/OpenMP, -pin/-dlb/-npme, GPU offload & nsys
├── reference_results/            # Sample/reference logs & analysis examples
└── tests/                        # Unit tests for log-parsing scripts
```

---

## Prerequisites & Software Stack

This repository is pre-configured to leverage the cluster Spack installation (`/home/apps/spack`) and installed profilers:

| Component | Cluster Spack / Module | Role |
| :--- | :--- | :--- |
| **OpenFOAM** | `openfoam@2512` (`+scotch`) | Lab 1 solver (`simpleFoam`, `blockMesh`, `decomposePar`) |
| **GROMACS** | `gromacs@2026.1` (`~cuda`) or custom A100 build (`build_gromacs_gpu.sh`) | Lab 2 MD engine (`gmx` / `gmx_mpi`, see [INSTALL_GROMACS_GPU.md](docs/INSTALL_GROMACS_GPU.md)) |
| **MPI** | `openmpi@5.0.10` / `openmpi@4.1.8` | Rank placement & core/NUMA binding (`--bind-to core`) |
| **CPU Profilers** | `intel-oneapi-vtune@2026.2.0`, `intel-oneapi-advisor@2026.0.0` | Hotspots, memory access, and Roofline analysis (`vtune`, `advisor`) |
| **GPU Profilers** | `cuda@13.3.0` (`nsys`, `ncu`) | Nsight Systems timeline & Nsight Compute kernel analysis |
| **Python** | `python3` (3.8+ stdlib; optional `matplotlib` for PNG plots) | Log parsing, ASCII/CSV/PNG speedup & wallcycle plots |

---

## Quickstart (Zero-Intervention Participant Workflow)

1. **Clone and run preflight verification + offline dataset prep:**
   ```bash
   git clone https://github.com/samcom12/iit-jammu-hpc-optimization.git
   cd iit-jammu-hpc-optimization

   # Verifies Spack modules, profilers, Slurm partitions, and builds offline GROMACS bench.tpr
   ./env/preflight_check.sh --prepare-inputs
   ```

2. **Submit all benchmarks & profilers in one command (recommended):**
   ```bash
   # Preview first (dry run), then submit CPU + GPU benchmark & profiler Slurm jobs
   ./env/submit_all_labs_slurm.sh --with-profilers --dry-run
   ./env/submit_all_labs_slurm.sh --with-profilers
   ```
   Or load the stack interactively and run individual labs:
   ```bash
   source env/setup_modules.sh                  # CPU stack + VTune + Advisor
   source env/setup_modules.sh --gpu --profilers # Custom A100 GROMACS + Nsight (rkgpu* nodes)
   # Optional: rebuild A100 GPU GROMACS from source on login01:
   # ./env/build_gromacs_gpu.sh --jobs 24
   ```

3. **Run Lab 1 (OpenFOAM — 25 min):**
   See [01_openfoam_lab/README.md](01_openfoam_lab/README.md) & [docs/DATASET_HOWTO.md](docs/DATASET_HOWTO.md):
   ```bash
   cd 01_openfoam_lab
   ./scripts/run_local.sh --ranks 16 --end-time 100 --with-gamg
   # Or Slurm (48 cores):
   sbatch scripts/submit_slurm.sh
   sbatch scripts/profile_openfoam_slurm.sh
   ```

4. **Run Lab 2 (GROMACS — 25 min):**
   See [02_gromacs_lab/README.md](02_gromacs_lab/README.md) & [docs/DATASET_HOWTO.md](docs/DATASET_HOWTO.md):
   ```bash
   cd 02_gromacs_lab
   ./inputs/get_inputs.sh
   ./scripts/sweep_hybrid.sh --cores 16
   # Or Slurm CPU/GPU benchmarks & dedicated profilers:
   sbatch scripts/submit_slurm_cpu.sh
   sbatch scripts/profile_gromacs_cpu_slurm.sh
   sbatch scripts/submit_slurm_gpu.sh
   sbatch scripts/profile_gromacs_gpu_slurm.sh
   ```

---

## Complete Scripts, Slurm Batch & Dataset Reference

| Component | Path | Purpose |
| :--- | :--- | :--- |
| **Preflight & Env Check** | [env/preflight_check.sh](env/preflight_check.sh) | Verifies Spack tools, Slurm partitions, `perf_event_paranoid`, & datasets |
| **Submit Everything (Slurm)** | [env/submit_all_labs_slurm.sh](env/submit_all_labs_slurm.sh) | Builds `bench.tpr` once + submits Lab 1/2 benchmark & profiler jobs |
| **OpenFOAM Benchmark (Slurm)** | [01_openfoam_lab/scripts/submit_slurm.sh](01_openfoam_lab/scripts/submit_slurm.sh) | Runs `simple`, `scotch` unpinned/pinned, 50% BW test, & `GAMG` + collated |
| **OpenFOAM Profiler (Slurm)** | [01_openfoam_lab/scripts/profile_openfoam_slurm.sh](01_openfoam_lab/scripts/profile_openfoam_slurm.sh) | Runs Intel VTune (`hotspots`/`memory-access`) & Advisor Roofline (`LC_ALL=C`) |
| **GROMACS CPU Sweep (Slurm)** | [02_gromacs_lab/scripts/submit_slurm_cpu.sh](02_gromacs_lab/scripts/submit_slurm_cpu.sh) | Runs 48c `MPI x OMP`, `-pin on -dlb yes`, and `-npme 1` comparison |
| **GROMACS CPU Profiler (Slurm)** | [02_gromacs_lab/scripts/profile_gromacs_cpu_slurm.sh](02_gromacs_lab/scripts/profile_gromacs_cpu_slurm.sh) | Runs Wallcycle audit + Intel VTune + Advisor Roofline reports |
| **GROMACS GPU Offload (Slurm)** | [02_gromacs_lab/scripts/submit_slurm_gpu.sh](02_gromacs_lab/scripts/submit_slurm_gpu.sh) | Compares CPU-only vs Partial GPU vs Full GPU-Resident (+ `nsys`) |
| **GROMACS GPU Profiler (Slurm)** | [02_gromacs_lab/scripts/profile_gromacs_gpu_slurm.sh](02_gromacs_lab/scripts/profile_gromacs_gpu_slurm.sh) | Runs `nsys profile` + `nsys stats` comparison (+ optional `ncu`) |
| **Datasets & Scaling How-To** | [docs/DATASET_HOWTO.md](docs/DATASET_HOWTO.md) | Offline & online dataset generation, EM minimization, & scaling sizes |
| **A100 GPU Build How-To** | [docs/INSTALL_GROMACS_GPU.md](docs/INSTALL_GROMACS_GPU.md) | Seamless CUDA 13.2 + SM_80 + AVX_512 build guide (`gmx` & `gmx_mpi`) |

5. **Inspect Reference Logs & Run Automated Tests:**
   ```bash
   python3 01_openfoam_lab/scripts/parse_times.py reference_results/openfoam/*.log
   python3 02_gromacs_lab/scripts/parse_mdlog.py reference_results/gromacs/*.log
   python3 -m unittest discover -s tests -v
   ```
