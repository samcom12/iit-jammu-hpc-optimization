"""Verification tests for workshop scripts, Slurm batch jobs, and dataset docs."""

import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestWorkshopZeroIntervention(unittest.TestCase):
    def test_required_scripts_slurm_and_docs_exist(self) -> None:
        required_paths = [
            "README.md",
            "docs/DATASET_HOWTO.md",
            "docs/INSTALL_GROMACS_GPU.md",
            "env/setup_modules.sh",
            "env/preflight_check.sh",
            "env/submit_all_labs_slurm.sh",
            "env/build_gromacs_gpu.sh",
            "env/spack.yaml",
            "01_openfoam_lab/README.md",
            "01_openfoam_lab/configs/decomposeParDict.simple",
            "01_openfoam_lab/configs/decomposeParDict.scotch",
            "01_openfoam_lab/configs/fvSolution.gamg",
            "01_openfoam_lab/scripts/run_local.sh",
            "01_openfoam_lab/scripts/submit_slurm.sh",
            "01_openfoam_lab/scripts/profile_openfoam_slurm.sh",
            "01_openfoam_lab/scripts/parse_times.py",
            "02_gromacs_lab/README.md",
            "02_gromacs_lab/inputs/README.md",
            "02_gromacs_lab/inputs/benchmark.mdp",
            "02_gromacs_lab/inputs/get_inputs.sh",
            "02_gromacs_lab/scripts/sweep_hybrid.sh",
            "02_gromacs_lab/scripts/run_gpu_offload.sh",
            "02_gromacs_lab/scripts/submit_slurm_cpu.sh",
            "02_gromacs_lab/scripts/submit_slurm_gpu.sh",
            "02_gromacs_lab/scripts/profile_gromacs_cpu_slurm.sh",
            "02_gromacs_lab/scripts/profile_gromacs_gpu_slurm.sh",
            "02_gromacs_lab/scripts/parse_mdlog.py",
        ]
        for rel in required_paths:
            p = REPO_ROOT / rel
            self.assertTrue(p.is_file(), f"Missing required workshop file: {rel}")

    def test_all_shell_scripts_syntax_and_executable_bits(self) -> None:
        sh_files = sorted(REPO_ROOT.rglob("*.sh"))
        self.assertGreaterEqual(len(sh_files), 14)
        for sh in sh_files:
            res = subprocess.run(["bash", "-n", str(sh)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, f"bash -n failed for {sh}: {res.stderr}")
            if sh.name != "setup_modules.sh":
                self.assertTrue(sh.stat().st_mode & 0o111, f"Script missing +x: {sh}")

    def test_slurm_scripts_have_sbatch_directives(self) -> None:
        slurm_scripts = [
            "01_openfoam_lab/scripts/submit_slurm.sh",
            "01_openfoam_lab/scripts/profile_openfoam_slurm.sh",
            "02_gromacs_lab/scripts/submit_slurm_cpu.sh",
            "02_gromacs_lab/scripts/submit_slurm_gpu.sh",
            "02_gromacs_lab/scripts/profile_gromacs_cpu_slurm.sh",
            "02_gromacs_lab/scripts/profile_gromacs_gpu_slurm.sh",
        ]
        for rel in slurm_scripts:
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("#SBATCH --job-name=", text, f"Missing job-name in {rel}")
            self.assertIn("#SBATCH --partition=", text, f"Missing partition in {rel}")
            self.assertIn("_resolve_repo_root", text, f"Missing portable repo root resolver in {rel}")


if __name__ == "__main__":
    unittest.main()
