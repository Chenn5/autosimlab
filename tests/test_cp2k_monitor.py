from __future__ import annotations

import os
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

PACK_ROOT = ROOT / "autosimlab_cp2k_codex_pack"
FIXTURES = ROOT / "tests" / "fixtures" / "cp2k"

from autosimlab.cp2k import Cp2kMonitorService, Cp2kTaskRepository, PreparedStructure
from autosimlab.cp2k.context import build_render_context


def _load_case(name: str) -> dict[str, object]:
    path = FIXTURES / "render_contexts" / f"{name}.yaml"
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(payload, dict)
    return payload


def _build_structure(payload: dict[str, object]) -> PreparedStructure:
    structure = payload["structure"]
    assert isinstance(structure, dict)
    return PreparedStructure(
        cell_block=structure.get("cell_block"),
        coord_block=structure.get("coord_block"),
        kind_blocks=structure.get("kind_blocks"),
        periodicity=structure.get("periodicity"),
        is_slab=bool(structure.get("is_slab", False)),
        needs_kpoints=bool(structure.get("needs_kpoints", False)),
        is_supercell=bool(structure.get("is_supercell", False)),
        band_path_block=structure.get("band_path_block"),
        cell_block_with_vacuum=structure.get("cell_block_with_vacuum"),
        cell_block_supercell=structure.get("cell_block_supercell"),
        coord_block_supercell=structure.get("coord_block_supercell"),
        coord_block_or_xyz=structure.get("coord_block_or_xyz"),
    )


def _build_context(task_id: str, repo: Cp2kTaskRepository, case_name: str):
    payload = _load_case(case_name)
    assert task_id == str(payload["task_id"])
    return build_render_context(
        repo.get_task_spec(task_id),
        _build_structure(payload),
        payload["parameters"],
        restart=None,
    )


def _write_geo_opt_run(work_dir: Path) -> None:
    project = "geo_opt_periodic_gamma_ot"
    (work_dir / f"{project}.out").write_text("PROGRAM ENDED AT\n", encoding="utf-8")
    (work_dir / f"{project}-geo.extxyz").write_text(
        "\n".join(
            [
                "1",
                "step 1",
                "H 0.0 0.0 0.0",
                "1",
                "step 2",
                "H 0.1 0.0 0.0",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}-forces.xyz").write_text(
        "\n".join(
            [
                "1",
                "step 1",
                "H 0.0 0.0 0.0003",
                "1",
                "step 2",
                "H 0.0 0.0 0.0001",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}.restart").write_text("restart\n", encoding="utf-8")


def _write_geo_opt_completed_converged_run(work_dir: Path) -> None:
    project = "geo_opt_periodic_gamma_ot"
    (work_dir / f"{project}.out").write_text(
        "\n".join(
            [
                "SCF WAVEFUNCTION OPTIMIZATION",
                "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.0000000",
                "  *** SCF run converged in    2 steps ***",
                " --------  Informations at step =     1 ------------",
                "  Optimization Method   = LBFGS",
                "  Total Energy         =       -10.100000000",
                "  Real energy change   =        -0.100000000",
                "  Used time            =               12.000",
                "  Convergence check :",
                "  Max. step size       =         0.0010000000",
                "  Conv. limit for step =         0.0012000000",
                "  Convergence in step  =                   YES",
                "  RMS step size        =         0.0005000000",
                "  Conv. limit for RMS  =         0.0008000000",
                "  Convergence in RMS   =                   YES",
                "  Max. gradient        =         0.0003000000",
                "  Conv. limit for grad =         0.0004500000",
                "  Convergence in grad  =                   YES",
                "  RMS gradient         =         0.0002000000",
                "  Conv. limit for RMS  =         0.0003000000",
                "  Convergence in RMS   =                   YES",
                "PROGRAM ENDED AT",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}-geo.extxyz").write_text("1\nstep 1\nH 0.0 0.0 0.0\n", encoding="utf-8")
    (work_dir / f"{project}-forces.xyz").write_text("1\nstep 1\nH 0.0 0.0 0.0002\n", encoding="utf-8")
    (work_dir / f"{project}.restart").write_text("restart\n", encoding="utf-8")


def _write_aimd_run(work_dir: Path) -> None:
    project = "aimd_nvt_gamma"
    (work_dir / f"{project}.out").write_text("CP2K version\n", encoding="utf-8")
    (work_dir / f"{project}.ener").write_text(
        "\n".join(
            [
                "# step time_fs kinetic temperature potential total cpu",
                *[
                    f"{step} {step * 0.5:.1f} 10.0 {300.0 + (0.2 if step % 2 else -0.2):.1f} -50.0 -40.0 {1.0 + step * 0.01:.2f}"
                    for step in range(1, 26)
                ],
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}-pos.extxyz").write_text(
        "\n".join(
            [
                "1",
                "step 1",
                "H 0.0 0.0 0.0",
                "1",
                "step 2",
                "H 0.1 0.0 0.0",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}-cell.dat").write_text("1 10 10 10 90 90 90 1000\n", encoding="utf-8")
    (work_dir / f"{project}.restart").write_text("restart\n", encoding="utf-8")


def _write_aimd_nve_run(work_dir: Path) -> None:
    project = "aimd_nve_gamma"
    (work_dir / f"{project}.out").write_text("CP2K version\n", encoding="utf-8")
    (work_dir / f"{project}.ener").write_text(
        "\n".join(
            [
                "# step time_fs kinetic temperature potential total cpu",
                *[
                    f"{step} {step * 0.5:.1f} 10.0 {300.0 + (0.2 if step % 2 else -0.2):.1f} -50.0 -40.0 {1.0 + step * 0.01:.2f}"
                    for step in range(1, 26)
                ],
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}-pos.extxyz").write_text(
        "\n".join(
            [
                "1",
                "step 1",
                "H 0.0 0.0 0.0",
                "1",
                "step 2",
                "H 0.1 0.0 0.0",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}.restart").write_text("restart\n", encoding="utf-8")


def _write_band_run(work_dir: Path) -> None:
    project = "band_structure_kpath"
    (work_dir / f"{project}.out").write_text("SCF run converged\nPROGRAM ENDED AT\n", encoding="utf-8")
    (work_dir / f"{project}.bs").write_text("band data\n", encoding="utf-8")
    (work_dir / f"{project}.wfn").write_text("wfn\n", encoding="utf-8")


def _write_geo_opt_nonconverged_run(work_dir: Path) -> None:
    project = "geo_opt_periodic_gamma_ot"
    (work_dir / f"{project}.out").write_text(
        "\n".join(
            [
                "SCF WAVEFUNCTION OPTIMIZATION",
                "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.0000000",
                "  2 OT DIIS     0.80E-01    0.4     0.00010000  -10.1000000",
                "  *** SCF run converged in    2 steps ***",
                " --------  Informations at step =     1 ------------",
                "  Total Energy         =       -10.100000000",
                "  Real energy change   =        -0.100000000",
                "  Used time            =               12.000",
                "  Convergence check :",
                "  Max. step size       =         0.0020000000",
                "  Conv. limit for step =         0.0030000000",
                "  Convergence in step  =                   YES",
                "  RMS step size        =         0.0010000000",
                "  Conv. limit for RMS  =         0.0015000000",
                "  Convergence in RMS   =                   YES",
                "  Max. gradient        =         0.0006000000",
                "  Conv. limit for grad =         0.0004500000",
                "  Convergence in grad  =                   NO",
                "  RMS gradient         =         0.0002000000",
                "  Conv. limit for RMS  =         0.0003000000",
                "  Convergence in RMS   =                   YES",
                " --------  Informations at step =     2 ------------",
                "  Total Energy         =       -10.089000000",
                "  Real energy change   =         0.011000000",
                "  Used time            =               13.000",
                "  Convergence check :",
                "  Max. step size       =         0.0025000000",
                "  Conv. limit for step =         0.0030000000",
                "  Convergence in step  =                   YES",
                "  RMS step size        =         0.0011000000",
                "  Conv. limit for RMS  =         0.0015000000",
                "  Convergence in RMS   =                   YES",
                "  Max. gradient        =         0.0005500000",
                "  Conv. limit for grad =         0.0004500000",
                "  Convergence in grad  =                   NO",
                "  RMS gradient         =         0.0001900000",
                "  Conv. limit for RMS  =         0.0003000000",
                "  Convergence in RMS   =                   YES",
                "PROGRAM ENDED AT",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}-geo.extxyz").write_text(
        "\n".join(
            [
                "1",
                "step 1",
                "H 0.0 0.0 0.0",
                "1",
                "step 2",
                "H 0.1 0.0 0.0",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}-forces.xyz").write_text(
        "\n".join(
            [
                "1",
                "step 1",
                "H 0.0 0.0 0.15",
                "1",
                "step 2",
                "H 0.0 0.0 0.12",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}.restart").write_text("restart\n", encoding="utf-8")


def _write_geo_opt_eta_run(work_dir: Path) -> None:
    project = "geo_opt_periodic_gamma_ot"
    (work_dir / f"{project}.out").write_text(
        "\n".join(
            [
                "SCF WAVEFUNCTION OPTIMIZATION",
                "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.0000000",
                "  *** SCF run converged in    6 steps ***",
                "SCF WAVEFUNCTION OPTIMIZATION",
                "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.0100000",
                "  *** SCF run converged in    5 steps ***",
                " --------  Informations at step =     1 ------------",
                "  Optimization Method   = LBFGS",
                "  Total Energy         =       -10.100000000",
                "  Real energy change   =        -0.100000000",
                "  Used time            =               30.000",
                "  Convergence check :",
                "  Max. step size       =         0.0100000000",
                "  Conv. limit for step =         0.0012000000",
                "  RMS step size        =         0.0050000000",
                "  Conv. limit for RMS  =         0.0008000000",
                "  Max. gradient        =         0.0050000000",
                "  Conv. limit for grad =         0.0004500000",
                "  RMS gradient         =         0.0020000000",
                "  Conv. limit for RMS  =         0.0003000000",
                "SCF WAVEFUNCTION OPTIMIZATION",
                "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.0800000",
                " outer SCF loop converged in 2 iterations or 12 steps",
                " --------  Informations at step =     2 ------------",
                "  Optimization Method   = LBFGS",
                "  Total Energy         =       -10.180000000",
                "  Real energy change   =        -0.080000000",
                "  Used time            =               24.000",
                "  Convergence check :",
                "  Max. step size       =         0.0060000000",
                "  Conv. limit for step =         0.0012000000",
                "  RMS step size        =         0.0030000000",
                "  Conv. limit for RMS  =         0.0008000000",
                "  Max. gradient        =         0.0025000000",
                "  Conv. limit for grad =         0.0004500000",
                "  RMS gradient         =         0.0010000000",
                "  Conv. limit for RMS  =         0.0003000000",
                "SCF WAVEFUNCTION OPTIMIZATION",
                "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.2000000",
                "  *** SCF run converged in    6 steps ***",
                " --------  Informations at step =     3 ------------",
                "  Optimization Method   = LBFGS",
                "  Total Energy         =       -10.240000000",
                "  Real energy change   =        -0.060000000",
                "  Used time            =               18.000",
                "  Convergence check :",
                "  Max. step size       =         0.0032000000",
                "  Conv. limit for step =         0.0012000000",
                "  RMS step size        =         0.0016000000",
                "  Conv. limit for RMS  =         0.0008000000",
                "  Max. gradient        =         0.0012000000",
                "  Conv. limit for grad =         0.0004500000",
                "  RMS gradient         =         0.0005500000",
                "  Conv. limit for RMS  =         0.0003000000",
                "SCF WAVEFUNCTION OPTIMIZATION",
                "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.2600000",
                "  *** SCF run converged in    4 steps ***",
                " --------  Informations at step =     4 ------------",
                "  Optimization Method   = LBFGS",
                "  Total Energy         =       -10.285000000",
                "  Real energy change   =        -0.045000000",
                "  Used time            =               13.000",
                "  Convergence check :",
                "  Max. step size       =         0.0019000000",
                "  Conv. limit for step =         0.0012000000",
                "  RMS step size        =         0.0009000000",
                "  Conv. limit for RMS  =         0.0008000000",
                "  Max. gradient        =         0.0007500000",
                "  Conv. limit for grad =         0.0004500000",
                "  RMS gradient         =         0.0003400000",
                "  Conv. limit for RMS  =         0.0003000000",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}-geo.extxyz").write_text("1\nstep 1\nH 0.0 0.0 0.0\n", encoding="utf-8")
    (work_dir / f"{project}-forces.xyz").write_text("1\nstep 1\nH 0.0 0.0 0.10\n", encoding="utf-8")
    (work_dir / f"{project}.restart").write_text("restart\n", encoding="utf-8")


def _write_cell_opt_pulay_run(work_dir: Path) -> None:
    project = "cell_opt_crystal_kpoints"
    (work_dir / f"{project}.out").write_text(
        "\n".join(
            [
                "SCF WAVEFUNCTION OPTIMIZATION",
                "  1 OT DIIS     0.80E-01    0.3     0.01000000  -20.0000000",
                "  2 OT DIIS     0.80E-01    0.4     0.00010000  -20.1000000",
                "  *** SCF run converged in    2 steps ***",
                " --------  Informations at step =     1 ------------",
                "  Total Energy         =       -20.100000000",
                "  Real energy change   =        -0.100000000",
                "  Used time            =               20.000",
                "  Convergence check :",
                "  Max. step size       =         0.0020000000",
                "  Conv. limit for step =         0.0030000000",
                "  Convergence in step  =                   YES",
                "  RMS step size        =         0.0010000000",
                "  Conv. limit for RMS  =         0.0015000000",
                "  Convergence in RMS   =                   YES",
                "  Max. gradient        =         0.0003000000",
                "  Conv. limit for grad =         0.0004500000",
                "  Convergence in grad  =                   YES",
                "  RMS gradient         =         0.0002000000",
                "  Conv. limit for RMS  =         0.0003000000",
                "  Convergence in RMS   =                   YES",
                "  Max. pressure change =         5.0000000000",
                "  Conv. limit for pres =         1.0000000000",
                "  Convergence in press =                   NO",
                "PROGRAM ENDED AT",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}-cellopt.extxyz").write_text(
        "\n".join(
            [
                "1",
                "step 1",
                "Si 0.0 0.0 0.0",
                "1",
                "step 2",
                "Si 0.0 0.0 0.1",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}-forces.xyz").write_text(
        "\n".join(
            [
                "1",
                "step 1",
                "Si 0.0 0.0 0.08",
                "1",
                "step 2",
                "Si 0.0 0.0 0.06",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}-cell.dat").write_text(
        "\n".join(
            [
                "1 10.0 10.0 10.0 90.0 90.0 90.0 1000.0",
                "2 10.3 10.3 10.3 90.0 90.0 90.0 1092.7",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}-stress.dat").write_text(
        "\n".join(
            [
                "# GPa",
                "1 -5.0 -5.0 -5.0 0.0 0.0 0.0",
                "2 -4.8 -4.8 -4.8 0.0 0.0 0.0",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}.restart").write_text("restart\n", encoding="utf-8")


def _write_band_flat_run(work_dir: Path) -> None:
    project = "band_structure_kpath"
    (work_dir / f"{project}.out").write_text("SCF run converged in 12 steps\nPROGRAM ENDED AT\n", encoding="utf-8")
    (work_dir / f"{project}.bs").write_text(
        "\n".join(
            [
                "0.0 1 -1.0000",
                "0.5 1 -0.9000",
                "1.0 1 -0.8000",
                "0.0 2 0.0001",
                "0.5 2 0.0002",
                "1.0 2 0.0001",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}.wfn").write_text("wfn\n", encoding="utf-8")


def _write_dos_rough_run(work_dir: Path) -> None:
    project = "pdos_gamma_supercell"
    (work_dir / f"{project}.out").write_text("SCF run converged in 8 steps\nPROGRAM ENDED AT\n", encoding="utf-8")
    (work_dir / f"{project}-DOS-total.dat").write_text(
        "\n".join(
            [
                "# Fermi 0.0",
                "-1.0 0.1",
                "-0.5 2.0",
                "0.0 0.2",
                "0.5 3.5",
                "1.0 0.3",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}-PDOS-Si-s.dat").write_text(
        "\n".join(
            [
                "# Fermi 0.0",
                "-1.0 2.0 0.1",
                "-0.5 2.0 0.8",
                "0.0 0.0 0.5",
                "0.5 0.0 1.2",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}.wfn").write_text("wfn\n", encoding="utf-8")


def _write_vibrational_run(work_dir: Path) -> None:
    project = "vibrational_analysis_molecule"
    (work_dir / f"{project}.out").write_text(
        "\n".join(
            [
                " ENERGY| Total FORCE_EVAL ( QS ) energy [a.u.]:    -1.000000000000",
                " Max. gradient = 0.0008000000",
                " VIB| REPLICA Nr.     1 ATOM      1 DIR  1 DISPLACEMENT  +0.01000 bohr",
                " SCF WAVEFUNCTION OPTIMIZATION",
                "   1 OT DIIS     0.80E-01    0.3     0.01000000  -0.9500000",
                "   2 OT DIIS     0.80E-01    0.4     0.00010000  -0.9501000",
                " *** SCF run converged in    12 steps ***",
                " ENERGY| Total FORCE_EVAL ( QS ) energy [a.u.]:    -0.950000000000",
                " VIB| REPLICA Nr.     2 ATOM      1 DIR  1 DISPLACEMENT  -0.01000 bohr",
                " SCF WAVEFUNCTION OPTIMIZATION",
                "   1 OT DIIS     0.80E-01    0.3     0.01000000  -0.8000000",
                "   2 OT DIIS     0.80E-01    0.4     0.00010000  -0.8001000",
                " *** SCF run converged in    13 steps ***",
                " ENERGY| Total FORCE_EVAL ( QS ) energy [a.u.]:    -0.800000000000",
                " VIB| Frequency (cm^-1)   IR int (KM/Mole)   Raman (A^4/amu)",
                " VIB|       1      -120.000          0.000          0.000",
                " VIB|       2         0.000          2.000          0.000",
                " VIB|       3       100.000          0.100          0.200",
                " VIB|       4      4200.000          0.200          0.300",
                " VIB| Zero point energy (kJ/mol) =      10.000",
                " VIB| Entropy (J/mol/K)          =      50.000",
                " VIB| Enthalpy (kJ/mol)          =      12.000",
                " VIB| Gibbs free energy (kJ/mol) =       8.000",
                " PROGRAM ENDED AT",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}.eig").write_text(
        "1 -120.0 0.0 0.0\n2 0.0 2.0 0.0\n3 100.0 0.1 0.2\n4 4200.0 0.2 0.3\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}.molden").write_text("[Molden Format]\n[Vibrations]\nvibration 1\nvibration 2\n", encoding="utf-8")
    (work_dir / f"{project}.Hessian").write_text("binary\n", encoding="utf-8")
    (work_dir / f"{project}.wfn").write_text("wfn\n", encoding="utf-8")


def test_geo_opt_monitor_finishes_when_main_output_and_forces_are_ready(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    monitor = Cp2kMonitorService(repo)
    task_id = "geo_opt_periodic_gamma_ot"
    context = _build_context(task_id, repo, "geo_opt_periodic_gamma_ot")
    _write_geo_opt_run(tmp_path)

    report = monitor.evaluate(task_id, work_dir=tmp_path, context=context)

    assert report.status == "FINISHED_OK"
    metric_map = {item.metric_id: item for item in report.metric_results}
    assert metric_map["fatal_markers"].status == "continue"
    assert metric_map["opt_step_progress"].status == "continue"
    assert metric_map["force_convergence"].values["max_force_ratio_to_target"] is not None
    assert metric_map["restart_freshness"].status == "continue"


def test_aimd_monitor_stays_healthy_with_fresh_outputs_and_good_temperature(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    monitor = Cp2kMonitorService(repo)
    task_id = "aimd_nvt_gamma"
    context = _build_context(task_id, repo, "aimd_nvt_gamma")
    _write_aimd_run(tmp_path)

    report = monitor.evaluate(task_id, work_dir=tmp_path, context=context)

    assert report.status == "RUNNING_HEALTHY"
    metric_map = {item.metric_id: item for item in report.metric_results}
    assert metric_map["out_freshness"].status == "continue"
    assert metric_map["ener_freshness"].status == "continue"
    assert metric_map["fatal_markers"].status == "continue"
    assert metric_map["md_step_progress"].values["step_fraction"] is not None
    assert metric_map["temperature_control"].status in {"neutral", "continue"}
    assert metric_map["restart_freshness"].status == "continue"


def test_nve_monitor_stays_healthy_with_fresh_outputs(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    monitor = Cp2kMonitorService(repo)
    task_id = "aimd_nve_gamma"
    context = _build_context(task_id, repo, "aimd_nve_gamma")
    _write_aimd_nve_run(tmp_path)

    report = monitor.evaluate(task_id, work_dir=tmp_path, context=context)

    assert report.status == "RUNNING_HEALTHY"
    metric_map = {item.metric_id: item for item in report.metric_results}
    assert metric_map["out_freshness"].status == "continue"
    assert metric_map["ener_freshness"].status == "continue"
    assert metric_map["fatal_markers"].status == "continue"
    assert metric_map["md_step_progress"].values["step_fraction"] is not None
    assert metric_map["restart_freshness"].status == "continue"


def test_band_monitor_finishes_when_band_file_is_written(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    monitor = Cp2kMonitorService(repo)
    task_id = "band_structure_kpath"
    context = _build_context(task_id, repo, "band_structure_kpath")
    _write_band_run(tmp_path)

    report = monitor.evaluate(task_id, work_dir=tmp_path, context=context)

    assert report.status == "FINISHED_OK"
    metric_map = {item.metric_id: item for item in report.metric_results}
    assert metric_map["fatal_markers"].status == "continue"
    assert metric_map["scf_convergence"].status == "continue"
    assert metric_map["band_file_written"].values["exists"] is True


def test_geo_opt_monitor_detects_nonconverged_optimization(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    monitor = Cp2kMonitorService(repo)
    _write_geo_opt_nonconverged_run(tmp_path)

    report = monitor.evaluate(
        "geo_opt_periodic_gamma_ot",
        work_dir=tmp_path,
        context={"PROJECT": "geo_opt_periodic_gamma_ot", "MAX_GEO_ITER": 2, "MAX_FORCE": 0.1, "MAX_SCF": 50, "EPS_SCF": 1.0e-6},
    )

    metric_map = {item.metric_id: item for item in report.metric_results}
    assert report.status == "STOP_RECOMMENDED"
    assert metric_map["geo_opt_diagnostics"].status == "stop"
    assert metric_map["geo_opt_diagnostics"].values["latest_all_converged"] is False
    assert metric_map["geo_opt_diagnostics"].values["energy_pattern"] == "spike"


def test_geo_opt_monitor_prefers_finished_over_stale_freshness_after_completion(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    monitor = Cp2kMonitorService(repo)
    _write_geo_opt_completed_converged_run(tmp_path)

    stale_epoch = 1
    for path in tmp_path.iterdir():
        os.utime(path, (stale_epoch, stale_epoch))

    report = monitor.evaluate(
        "geo_opt_periodic_gamma_ot",
        work_dir=tmp_path,
        context={
            "PROJECT": "geo_opt_periodic_gamma_ot",
            "MAX_GEO_ITER": 50,
            "MAX_FORCE": 4.5e-4,
            "RMS_FORCE": 3.0e-4,
            "MAX_DR": 1.2e-3,
            "RMS_DR": 8.0e-4,
            "MAX_SCF": 80,
            "EPS_SCF": 1.0e-6,
        },
        now_epoch_s=7200,
    )

    assert report.status == "FINISHED_OK"


def test_geo_opt_monitor_computes_dual_layer_eta_outputs(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    monitor = Cp2kMonitorService(repo)
    _write_geo_opt_eta_run(tmp_path)

    report = monitor.evaluate(
        "geo_opt_periodic_gamma_ot",
        work_dir=tmp_path,
        context={
            "PROJECT": "geo_opt_periodic_gamma_ot",
            "MAX_GEO_ITER": 10,
            "MAX_FORCE": 4.5e-4,
            "RMS_FORCE": 3.0e-4,
            "MAX_DR": 1.2e-3,
            "RMS_DR": 8.0e-4,
            "MAX_SCF": 80,
            "EPS_SCF": 1.0e-6,
        },
    )

    metric_map = {item.metric_id: item for item in report.metric_results}
    geo = metric_map["geo_opt_diagnostics"].values
    assert geo["estimated_remaining_seconds"] is not None
    assert geo["estimated_total_runtime_seconds"] is not None
    assert geo["remaining_force_evals_estimate"] is not None
    assert geo["remaining_scf_steps_estimate"] is not None
    assert str(geo["eta_model"]).startswith("geoopt_dual_layer_")
    assert str(geo["eta_confidence"]) in {"low", "medium", "high"}


def test_cell_opt_monitor_detects_pulay_risk(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    monitor = Cp2kMonitorService(repo)
    _write_cell_opt_pulay_run(tmp_path)

    report = monitor.evaluate(
        "cell_opt_crystal_kpoints",
        work_dir=tmp_path,
        context={"PROJECT": "cell_opt_crystal_kpoints", "MAX_CELL_ITER": 2, "MAX_FORCE": 0.1, "MAX_SCF": 50, "EPS_SCF": 1.0e-6, "CUTOFF_RY": 600},
    )

    metric_map = {item.metric_id: item for item in report.metric_results}
    assert report.status == "STOP_RECOMMENDED"
    assert metric_map["cell_opt_diagnostics"].status == "stop"
    assert metric_map["cell_opt_diagnostics"].values["pulay_risk"] == "high"
    assert metric_map["cell_opt_diagnostics"].values["volume_pattern"] == "expanding"


def test_band_monitor_warns_on_flat_band_near_fermi(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    monitor = Cp2kMonitorService(repo)
    _write_band_flat_run(tmp_path)

    report = monitor.evaluate(
        "band_structure_kpath",
        work_dir=tmp_path,
        context={"PROJECT": "band_structure_kpath", "MAX_SCF": 50, "EPS_SCF": 1.0e-6},
    )

    metric_map = {item.metric_id: item for item in report.metric_results}
    assert report.status == "RUNNING_WARN"
    assert metric_map["band_structure_diagnostics"].status == "warn"
    assert metric_map["band_structure_diagnostics"].values["flat_band_near_fermi_count"] == 1


def test_dos_monitor_warns_on_rough_curve(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    monitor = Cp2kMonitorService(repo)
    _write_dos_rough_run(tmp_path)

    report = monitor.evaluate(
        "pdos_gamma_supercell",
        work_dir=tmp_path,
        context={"PROJECT": "pdos_gamma_supercell", "MAX_SCF": 50, "EPS_SCF": 1.0e-6},
    )

    metric_map = {item.metric_id: item for item in report.metric_results}
    assert report.status == "RUNNING_WARN"
    assert metric_map["dos_diagnostics"].status == "warn"
    assert metric_map["dos_diagnostics"].values["roughness_ratio"] is not None


def test_vibrational_monitor_detects_incomplete_and_imaginary_modes(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    monitor = Cp2kMonitorService(repo)
    _write_vibrational_run(tmp_path)

    report = monitor.evaluate(
        "vibrational_analysis_molecule",
        work_dir=tmp_path,
        context={
            "PROJECT": "vibrational_analysis_molecule",
            "MAX_SCF": 80,
            "EPS_SCF": 1.0e-6,
            "PERIODICITY": "NONE",
            "COORD_BLOCK_FROM_CIF_OR_XYZ": "H 0 0 0\nH 0.7 0 0\n",
        },
    )

    metric_map = {item.metric_id: item for item in report.metric_results}
    assert report.status == "STOP_RECOMMENDED"
    assert metric_map["vibrational_diagnostics"].status == "stop"
    assert metric_map["vibrational_diagnostics"].values["completed_displacements"] == 2
    assert metric_map["vibrational_diagnostics"].values["expected_displacements"] == 12
    assert metric_map["vibrational_diagnostics"].values["imaginary_mode_count"] == 1
    assert metric_map["vibrational_diagnostics"].values["severe_energy_asymmetry_count"] == 1


def test_npt_monitor_computes_volume_fluctuation_signal(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    monitor = Cp2kMonitorService(repo)
    project = "aimd_npt_i_gamma"
    (tmp_path / f"{project}.out").write_text("CP2K version\n", encoding="utf-8")
    (tmp_path / f"{project}.ener").write_text(
        "\n".join(
            [
                "# step time_fs kinetic temperature potential total cpu",
                *[
                    f"{step} {step * 0.5:.1f} 10.0 300.0 -50.0 -40.0 1.0"
                    for step in range(1, 61)
                ],
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (tmp_path / f"{project}-cell.dat").write_text(
        "\n".join(
            [
                f"{step} 10.0 10.0 10.0 90.0 90.0 90.0 {1000.0 + ((-1) ** step) * 5.0}"
                for step in range(1, 61)
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (tmp_path / f"{project}.restart").write_text("restart\n", encoding="utf-8")

    report = monitor.evaluate(
        "aimd_npt_i_gamma",
        work_dir=tmp_path,
        context={"PROJECT": project, "MD_STEPS": 100, "TEMPERATURE_K": 300.0},
    )

    metric_map = {item.metric_id: item for item in report.metric_results}
    assert metric_map["volume_stability"].values["rolling_rel_fluctuation"] is not None
