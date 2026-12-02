# Building & Tuning High-Performance GROMACS 2026.1 for NVIDIA A100 GPUs

This guide documents how to build a maximum-performance **GROMACS 2026.1** GPU installation on the IIT Jammu cluster (`Intel Xeon Gold 6240R` Cascade Lake + `NVIDIA A100 80GB PCIe` nodes) using the pre-installed `/home/apps/spack` toolchain.

---

## Why Build a Custom GPU Binary?

The pre-installed Spack `gromacs@2026.1+cuda` package has three mismatches with the `rkgpu` nodes:
1. **CUDA Driver vs. Runtime mismatch:** It links against `cuda@13.3.0` (`libcudart.so.13`), while `rkgpu` nodes run NVIDIA Driver `595.58.03` (**CUDA `13.2`**), causing CUDA kernel launches to hang at step 0.
2. **Sub-optimal SIMD:** It was compiled with `AVX2_256` instead of Cascade Lake **`AVX_512`**.
3. **External MPI only (`gmx_mpi`):** Single-node GPU runs benefit from **thread-MPI (`gmx`)** to avoid OpenMPI/IB initialization latency.

Our automated build script ([env/build_gromacs_gpu.sh](../env/build_gromacs_gpu.sh)) builds **both**:
- **`gmx`** (`thread_mpi` + OpenMP) — lowest latency for single-node 1–2× A100 runs.
- **`gmx_mpi`** (GPU-aware `openmpi@4.1.8+cuda` + OpenMP) — multi-node / `mpirun` runs.

Both are compiled with:
- **CUDA `13.2`** (`cuda@13.2` + `math_libs/13.2` `cuFFT` from NVHPC 26.5) — matches Driver `595.58.03`.
- **`-DGMX_CUDA_TARGET_SM=80`** — native NVIDIA A100 Ampere SASS (no PTX JIT overhead).
- **`-DGMX_SIMD=AVX_512`** — full Cascade Lake vectorization (`gcc@13.4.0 -march=skylake-avx512 -O3`).
- **`fftw@3.3.11` + `hwloc@2.13.0` + `RDTSCP`**.

---

## Step 1: Build on `login01`

> **Important:** Run the build on **`login01`**, not on compute nodes (`rkcn*`). Minimal compute-node images lack `/usr/include/features.h` (`glibc-devel`), whereas `login01` has full development headers and 48 CPU cores.

```bash
git clone https://github.com/samcom12/iit-jammu-hpc-optimization.git
cd iit-jammu-hpc-optimization

# Builds both `gmx` and `gmx_mpi` into $HOME/apps/gromacs-2026.1-gpu-a100
./env/build_gromacs_gpu.sh --jobs 24
```

Verify the installed binaries:
```bash
set +u; source ~/apps/gromacs-2026.1-gpu-a100/bin/GMXRC; set -u
gmx --version | grep -E "GROMACS version|MPI library|GPU support|SIMD|GPU FFT"
```

Expected output:
```text
GROMACS version:     2026.1
MPI library:         thread_mpi
GPU support:         CUDA
SIMD instructions:   AVX_512
GPU FFT library:     cuFFT
```

---

## Step 2: Activate Seamlessly in Workshop Scripts

[env/setup_modules.sh](../env/setup_modules.sh) automatically detects `$HOME/apps/gromacs-2026.1-gpu-a100/bin/GMXRC` whenever `--gpu` is passed (or when an NVIDIA GPU is detected on `rkgpu*`):

```bash
source env/setup_modules.sh --gpu
```

Override the install path if you installed elsewhere:
```bash
GROMACS_GPU_PREFIX=/path/to/your/gromacs source env/setup_modules.sh --gpu
```

---

## Step 3: Run & Profile Maximum-Performance GPU Offload on `rkgpu`

Submit the automated progression (`01_cpu_only` → `02_gpu_nb_only` → `03_gpu_resident`) with Nsight Systems (`nsys`):

```bash
# 1. Generate energy-minimized 98,319-atom water box bench.tpr
./02_gromacs_lab/inputs/get_inputs.sh

# 2. Submit to the `gpu` partition (NVIDIA A100 80GB)
NTOMP=8 NSTEPS=20000 USE_NSYS=1 sbatch 02_gromacs_lab/scripts/submit_slurm_gpu.sh
```

### Measured A100 80GB Performance (`rkgpu002`, 98,319-atom SPC/E water box)

| Mode | Flags | Throughput (`ns/day`) | Speedup vs. 8 CPU cores |
| :--- | :--- | ---: | ---: |
| CPU-only (8 cores `AVX_512`) | `-nb cpu -pme cpu -bonded cpu -update cpu` | 22.22 | 1.00× |
| Partial GPU (forces only) | `-nb gpu -pme cpu` | 63.54 | 2.86× |
| **Full GPU-resident** | **`-nb gpu -pme gpu -update gpu`** | **366.87** | **16.51×** |

### Multi-GPU / Maximum-Throughput Tips (2× A100 Node)
- **Single-node 2× A100 (`gmx` thread-MPI):**
  ```bash
  GMX_ENABLE_DIRECT_GPU_COMM=1 gmx mdrun -s bench.tpr -ntmpi 2 -ntomp 8 -npme 1 \
    -nb gpu -pme gpu -bonded gpu -update gpu -pin on
  ```
- **Pure-water vs. biomolecular systems:** Pure water (`SOL`) uses SETTLE constraints with no bonded potential terms, so omit `-bonded gpu` on pure-water boxes; enable `-bonded gpu` on protein/membrane systems.
- **Avoid unminimized coordinate blow-ups:** Always run energy minimization (`steep`) before MD benchmarks (`get_inputs.sh` now runs a 200-step minimization automatically).
