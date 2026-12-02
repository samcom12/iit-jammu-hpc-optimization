# Workshop Presentation Deck

All three synchronized presentation formats (36 widescreen 16:9 slides) are tracked here:

- **Native PowerPoint (16:9 PPTX):** [HPC_Optimization_IIT_Jammu.pptx](HPC_Optimization_IIT_Jammu.pptx) (editable cards, native tables, syntax-highlighted profiler blocks, embedded 300-DPI charts, and speaker notes)
- **Widescreen PDF (16:9):** [HPC_Optimization_IIT_Jammu.pdf](HPC_Optimization_IIT_Jammu.pdf) (36 exact `16in × 9in` pages rendered via WeasyPrint)
- **Interactive HTML5 Deck:** [HPC_Optimization_IIT_Jammu.html](HPC_Optimization_IIT_Jammu.html) (`←`/`→` navigate, `G` overview grid, `N` speaker notes)

## Rebuilding Assets, PPTX, and PDF

```bash
# Requires: python-pptx, matplotlib, pillow, numpy, weasyprint, cairosvg, PyMuPDF
/home/samirs/.venv_slides/bin/python slides/assets/generate_charts.py
/home/samirs/.venv_slides/bin/python slides/assets/build_pptx.py
/home/samirs/.venv_slides/bin/python slides/assets/build_pdf.py
```

## Slide Structure (36 Slides — All Profiler Numbers Verbatim from `reference_results/`)

1. **Module 1: The HPC Optimization Playbook (Slides 1–8)**
   - Title & KPI overview, 3-hour agenda, Amdahl vs. Gustafson curve, dual-architecture 300-DPI Roofline (`01_roofline_contrast.png`), 4-step iterative loop, `/home/apps/spack` profiler stack, contrasting profiles, and cluster hardware testbed (`rkcn051`/`055` + `rkgpu001`/`002`).
2. **Module 2: Case Study 1 — OpenFOAM Iterative Optimization (Slides 9–20)**
   - FVM SIMPLE + `lduMatrix::Amul` anatomy, verbatim `log.simpleFoam` (`smoothSolver` 0–3 iters vs. `DICPCG` 17,935 iters = 87.2% + `5.53e-7` continuity convergence), DRAM saturation evidence (`24→48` cores = `1.33×`), `simple (4 4 3)` vs. `scotch`, `hwloc` `2.10×` cross-socket latency & OpenMPI 5 pinning (`8.35 s → 7.99 s`) with 300-DPI chart (`02_openfoam_scaling.png`), `GAMG` + `collated` I/O, and iterative scorecard.
3. **Module 3: Case Study 2 — GROMACS Iterative Optimization (Slides 21–32)**
   - Verlet `SIMD2xMM 4×8` / `GPU 8×4` + 3D-FFT PME anatomy, `AVX2_256` (`19.63 ns/day`) vs. `AVX_512` (`22.22 ns/day`), verbatim `md.log` wallcycle table (`48×1 = 79.95 ns/day`), 48-core hybrid sweep (`48×1` vs `6×8` vs `1×48`, `03_gromacs_hybrid_wallcycle.png`), `-dlb auto` vs. `-dlb yes` & verbatim `-npme 1` bottleneck (`Wait + Recv. PME F = 34.8%`, `33.8%` lost), custom `CUDA 13.2 + SM_80` build fix, verbatim `nsys stats` on `-nb gpu -pme cpu` (`50,428` PCIe copies, `60.15 ns/day`) vs. full GPU-resident (`11,241` PCIe copies, **`337.22 ns/day`**, **`15.72×`**) + Step 4 ensemble thermodynamics verification, and trajectory chart (`04_gromacs_a100_offload.png`).
4. **Module 4: Hands-On Labs & Wrap-Up (Slides 33–36)**
   - Lab 1 & Lab 2 quickstarts, side-by-side playbook synthesis, and repository verification links.
