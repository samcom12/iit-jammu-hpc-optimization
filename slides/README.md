# Workshop Presentation Deck

- **Interactive Widescreen Deck (16:9 HTML5 + Print-to-PDF):** [HPC_Optimization_IIT_Jammu.html](HPC_Optimization_IIT_Jammu.html)
- **PDF Export (Optional):** Open `HPC_Optimization_IIT_Jammu.html` in any Chromium/Firefox/Safari browser and press `Ctrl+P` / `Cmd+P` → **Save as PDF** (built-in `@page { size: 16in 9in; margin: 0; }` rule exports exact 16:9 widescreen slides). Optionally save as `slides/HPC_Optimization_IIT_Jammu.pdf`.

## Controls
- `←` / `→` or `Space`: Previous / Next slide
- `G`: Slide overview grid (click to jump)
- `N`: Toggle speaker notes drawer

## Slide Structure (36 Slides — All Profiler Numbers Verbatim from `reference_results/`)

1. **Module 1: The HPC Optimization Playbook (Slides 1–8)**
   - Title & KPI overview, 3-hour agenda, Amdahl vs. Gustafson SVG curve, Roofline SVG plotting OpenFOAM SpMV vs. GROMACS NxM kernels, 4-step iterative loop, `/home/apps/spack` profiler stack, contrasting profiles, and cluster hardware testbed (`rkcn051`/`055` + `rkgpu001`).
2. **Module 2: Case Study 1 — OpenFOAM Iterative Optimization (Slides 9–20)**
   - FVM SIMPLE + `lduMatrix::Amul` anatomy, verbatim `log.simpleFoam` (`smoothSolver` 2 iters vs. `DICPCG` 60–68 iters/step), memory-bandwidth saturation (`24→48` cores = `1.33×`), `simple`/`hierarchical`/`scotch` decomposition & halo verification, NUMA `2.1×` cross-socket latency & OpenMPI 5 pinning (`8.35 s → 7.99 s`), `GAMG` + `collated` I/O, and iterative scorecard.
3. **Module 3: Case Study 2 — GROMACS Iterative Optimization (Slides 21–32)**
   - Verlet NxM + 3D-FFT PME anatomy, `AVX2_256` (`19.63 ns/day`) vs. `AVX_512` (`22.22 ns/day`), verbatim `md.log` wallcycle table (`48×1 = 79.95 ns/day`), 48-core hybrid sweep (`48×1` vs `6×8` vs `1×48`), `-dlb yes` & verbatim `-npme 1` bottleneck (`Wait + Recv. PME F = 34.8%`, `33.8%` lost), custom `CUDA 13.2 + SM_80` build fix, verbatim `nsys stats` on `-nb gpu -pme cpu` (`50,428` PCIe copies, `60.15 ns/day`) vs. full GPU-resident (`11,241` PCIe copies, **`337.22 ns/day`**, **`15.72×`**).
4. **Module 4: Hands-On Labs & Wrap-Up (Slides 33–36)**
   - Lab 1 & Lab 2 quickstarts, side-by-side playbook table, and repository verification links.
