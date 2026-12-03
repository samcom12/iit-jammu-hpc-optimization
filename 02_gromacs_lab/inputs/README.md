# GROMACS Lab Benchmark Inputs

See [../../docs/DATASET_HOWTO.md](../../docs/DATASET_HOWTO.md) for the full offline/online dataset preparation and scaling guide.

Run `./get_inputs.sh` from `02_gromacs_lab/inputs/` (or `./inputs/get_inputs.sh` from `02_gromacs_lab/`) to generate `bench.tpr`:

```bash
# Default offline ~98,319-atom SPC/E water box (200-step EM + grompp)
./get_inputs.sh

# Larger ~170k-atom box for 10,000 steps
./get_inputs.sh --mode local --box-nm 12 --nsteps 10000

# Official GROMACS water_GMX50 benchmark (requires internet on login01)
./get_inputs.sh --mode download --nsteps 5000
```

- **Default (`--mode local`):** Uses GROMACS's shipped `spc216.gro` and `oplsaa.ff`, runs a 200-step `steep` minimization to prevent atomic overlaps, and compiles [benchmark.mdp](benchmark.mdp) atomically into `bench.tpr`.
- **Download (`--mode download`):** Downloads `water_GMX50_bare.tar.gz` and compiles the `0096` (~96k-atom) system with `benchmark.mdp`.
- Every Lab 2 benchmark and Slurm profiler script auto-calls `get_inputs.sh` if `bench.tpr` is not yet present.
