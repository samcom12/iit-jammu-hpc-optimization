# GROMACS Lab Benchmark Inputs

Run `./get_inputs.sh` from `02_gromacs_lab/` (or `02_gromacs_lab/inputs/`) to create `bench.tpr`:

- **Default (`--mode local`):** Uses GROMACS's built-in `spc216.gro` and `oplsaa.ff` to build a ~100k-atom cubic water box (`10 nm × 10 nm × 10 nm`) compiled with [benchmark.mdp](benchmark.mdp) (`nsteps = 3000`, Verlet + PME). Works completely offline.
- **Download (`--mode download`):** Downloads the official `water_GMX50_bare.tar.gz` benchmark (~96k–1.5M atoms) and compiles the `0096` (~96k atoms) system with `benchmark.mdp`.
