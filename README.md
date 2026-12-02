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
├── slides/                       # 36-slide HTML5 deck (HPC_Optimization_IIT_Jammu.html) & PDF instructions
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

## Quickstart

1. **Clone the repository:**
   ```bash
   git clone https://github.com/samcom12/iit-jammu-hpc-optimization.git
   cd iit-jammu-hpc-optimization
   ```

2. **Load Spack packages & profilers:**
   ```bash
   # Load CPU stack (OpenFOAM 2512, GROMACS 2026.1 CPU, OpenMPI 5.0.10, VTune, Advisor)
   source env/setup_modules.sh

   # Optional: build maximum-performance A100 GPU GROMACS (CUDA 13.2 + SM_80 + AVX_512)
   # ./env/build_gromacs_gpu.sh --jobs 24

   # Or on a GPU node (auto-loads custom A100 GROMACS + Nsight Systems/Compute from cuda@13.3.0):
   source env/setup_modules.sh --gpu --profilers
   ```

3. **Run Lab 1 (OpenFOAM — 25 min):**
   See [01_openfoam_lab/README.md](01_openfoam_lab/README.md):
   ```bash
   cd 01_openfoam_lab
   ./scripts/run_local.sh --ranks 16 --end-time 100
   python3 scripts/parse_times.py runs/*/log.simpleFoam --csv runs/openfoam_summary.csv
   ```

4. **Run Lab 2 (GROMACS — 25 min):**
   See [02_gromacs_lab/README.md](02_gromacs_lab/README.md):
   ```bash
   cd 02_gromacs_lab
   ./inputs/get_inputs.sh
   ./scripts/sweep_hybrid.sh --cores 16
   python3 scripts/parse_mdlog.py runs/*/md.log --csv runs/gromacs_summary.csv
   ```

5. **Inspect Reference Logs & Run Parser Tests:**
   ```bash
   python3 01_openfoam_lab/scripts/parse_times.py reference_results/openfoam/*.log
   python3 02_gromacs_lab/scripts/parse_mdlog.py reference_results/gromacs/*.log
   python3 -m unittest discover -s tests -v
   ```
