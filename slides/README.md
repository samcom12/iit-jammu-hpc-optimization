# Workshop Slides

Place the exported presentation PDF here as:

```text
slides/HPC_Optimization_IIT_Jammu.pdf
```

## Slide Outline (35–40 Slides)

1. **Module 1: The HPC Optimization Playbook (8–10 slides)**
   - Why naive scaling fails: Amdahl's Law vs. Gustafson's Law, strong vs. weak scaling.
   - The Roofline Model: Arithmetic Intensity (FLOPs/Byte), compute-bound vs. memory-bound kernels.
   - The 4-step workflow: Measure (Profile) → Identify Bottleneck → Optimize → Verify Numerical Accuracy.
   - Tooling overview: `vtune`, `advisor`, `nsys`, `ncu`, `perf`, `likwid`, TAU/Score-P.
   - Side-by-side preview: OpenFOAM vs. GROMACS hardware profiles.

2. **Module 2: Case Study 1 — OpenFOAM (12–14 slides)**
   - Anatomy of a CFD solver: FVM, unstructured meshes, SpMV dominance.
   - Bottleneck 1 — Memory bandwidth & cache (indirect addressing, STREAM triad, core-saturation wall).
   - Bottleneck 2 — Domain decomposition (`simple`, `hierarchical`, `scotch` in `decomposeParDict`).
   - Bottleneck 3 — Process placement & NUMA (`--bind-to core`, `--map-by ppr:X:numa`).
   - Linear solver & I/O tuning (GAMG vs. PCG/DIC, `-O3 -march=native`, collated file handlers).

3. **Module 3: Case Study 2 — GROMACS (12–14 slides)**
   - Anatomy of an MD step: short-range pair lists, bonded forces, PME 3D-FFT.
   - Bottleneck 1 — Compute & SIMD (AVX2 / AVX-512 / NEON, NxM cluster pair-lists).
   - Bottleneck 2 — Hybrid parallelism (`mpirun` / `-ntmpi` vs. `-ntomp`).
   - Bottleneck 3 — PP/PME load balancing (`-dlb`, `-npme`).
   - GPU offloading architecture (`-nb gpu` vs. full GPU-resident `-nb gpu -pme gpu -bonded gpu -update gpu`).
   - Reading `md.log` like a pro (Wallcycle Accounting table).
