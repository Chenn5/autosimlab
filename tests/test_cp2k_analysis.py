from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

PACK_ROOT = ROOT / "autosimlab_cp2k_codex_pack"
FIXTURES = ROOT / "tests" / "fixtures" / "cp2k"

from autosimlab.cp2k import Cp2kAnalysisService, Cp2kTaskRepository, PreparedStructure
from autosimlab.cp2k.context import build_render_context


def _load_case(name: str) -> dict[str, object]:
    payload = yaml.safe_load((FIXTURES / "render_contexts" / f"{name}.yaml").read_text(encoding="utf-8"))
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


def _build_context(task_id: str):
    repo = Cp2kTaskRepository(PACK_ROOT)
    if task_id in {"aimd_nvt_gamma", "aimd_nve_gamma", "geo_opt_periodic_gamma_ot", "band_structure_kpath"}:
        payload = _load_case(task_id)
        return repo, build_render_context(
            repo.get_task_spec(task_id),
            _build_structure(payload),
            payload["parameters"],
            restart=None,
        )
    structure_payload = _load_case("band_structure_kpath")
    structure = _build_structure(structure_payload)
    if task_id == "cell_opt_crystal_kpoints":
        params = {
            "PROJECT": task_id,
            "CHARGE": 0,
            "MULTIPLICITY": 1,
            "UKS": False,
            "CUTOFF_RY": 600,
            "REL_CUTOFF_RY": 60,
            "EPS_SCF": "1.0E-6",
            "MAX_SCF": 80,
            "ADDED_MOS": 20,
            "KX": 2,
            "KY": 2,
            "KZ": 2,
            "MAX_CELL_ITER": 10,
            "MAX_FORCE": 0.01,
            "RMS_FORCE": 0.005,
            "MAX_DR": 0.003,
            "RMS_DR": 0.0015,
            "EXTERNAL_PRESSURE_BAR": 1.0,
            "PRESSURE_TOLERANCE_BAR": 0.5,
            "KEEP_ANGLES": "F",
            "KEEP_SYMMETRY": "F",
        }
    elif task_id == "pdos_gamma_supercell":
        params = {
            "PROJECT": task_id,
            "CHARGE": 0,
            "MULTIPLICITY": 1,
            "UKS": False,
            "CUTOFF_RY": 600,
            "REL_CUTOFF_RY": 60,
            "EPS_SCF": "1.0E-6",
            "MAX_SCF": 80,
            "ADDED_MOS": 20,
            "ELEC_TEMP_K": 300,
            "NLUMO_FOR_DOS": 40,
            "CELL_BLOCK_SUPERCELL": structure.cell_block,
            "COORD_BLOCK_SUPERCELL": structure.coord_block,
        }
    elif task_id == "vibrational_analysis_molecule":
        structure = PreparedStructure(
            coord_block_or_xyz="H 0 0 0\nH 0.7 0 0",
            kind_blocks="&KIND H\n  BASIS_SET DZVP-MOLOPT-SR-GTH\n  POTENTIAL GTH-PBE-q1\n&END KIND",
        )
        params = {
            "PROJECT": task_id,
            "CHARGE": 0,
            "MULTIPLICITY": 1,
            "UKS": False,
            "CUTOFF_RY": 600,
            "REL_CUTOFF_RY": 60,
            "EPS_SCF": "1.0E-6",
            "MAX_SCF": 80,
            "DX_ANG": 0.01,
            "NPROC_REP": 4,
            "BOX_A": 20,
            "BOX_B": 20,
            "BOX_C": 20,
        }
    else:
        raise AssertionError(f"Unhandled task_id {task_id}")
    return repo, build_render_context(repo.get_task_spec(task_id), structure, params, restart=None)


def _write_aimd_outputs(work_dir: Path) -> None:
    project = "aimd_nvt_gamma"
    (work_dir / f"{project}.out").write_text("PROGRAM ENDED AT\n", encoding="utf-8")
    (work_dir / f"{project}.ener").write_text(
        "\n".join(
            [
                "# step time_fs kinetic temperature potential total cpu",
                "1 0.5 10.0 299.5 -50.0 -40.0 1.0",
                "2 1.0 10.1 300.0 -50.2 -40.1 1.1",
                "3 1.5 10.2 300.5 -50.4 -40.2 1.2",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}-pos.extxyz").write_text(
        "1\nstep 1\nH 0 0 0\n1\nstep 2\nH 0.1 0 0\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}-cell.dat").write_text("1 10 10 10 90 90 90 1000\n2 10 10 10 90 90 90 1000\n", encoding="utf-8")


def _write_aimd_nve_outputs(work_dir: Path) -> None:
    project = "aimd_nve_gamma"
    (work_dir / f"{project}.out").write_text("PROGRAM ENDED AT\n", encoding="utf-8")
    (work_dir / f"{project}.ener").write_text(
        "\n".join(
            [
                "# step time_fs kinetic temperature potential total cpu",
                "1 0.5 10.0 299.5 -50.0 -40.0 1.0",
                "2 1.0 10.1 300.0 -50.2 -40.1 1.1",
                "3 1.5 10.2 300.5 -50.4 -40.2 1.2",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}-pos.extxyz").write_text(
        "1\nstep 1\nH 0 0 0\n1\nstep 2\nH 0.1 0 0\n",
        encoding="utf-8",
    )


def _write_geo_outputs(work_dir: Path) -> None:
    project = "geo_opt_periodic_gamma_ot"
    (work_dir / f"{project}.out").write_text(
        "ENERGY| Total FORCE_EVAL ( QS ) energy [a.u.]:    -12.100000000000\n"
        "ENERGY| Total FORCE_EVAL ( QS ) energy [a.u.]:    -12.200000000000\n"
        "PROGRAM ENDED AT\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}-geo.extxyz").write_text(
        "1\nstep 1\nH 0 0 0\n1\nstep 2\nH 0.1 0 0\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}-forces.xyz").write_text(
        "1\nstep 1\nH 0.0 0.0 0.3\n1\nstep 2\nH 0.0 0.0 0.1\n",
        encoding="utf-8",
    )


def _write_band_outputs(work_dir: Path) -> None:
    project = "band_structure_kpath"
    (work_dir / f"{project}.out").write_text("PROGRAM ENDED AT\n", encoding="utf-8")
    (work_dir / f"{project}.bs").write_text(
        "\n".join(
            [
                "# LABEL GAMMA 0.0",
                "0.0 1 -1.0",
                "0.5 1 -0.4",
                "1.0 1 -0.1",
                "0.0 2 0.2",
                "0.5 2 0.5",
                "1.0 2 0.8",
            ]
        )
        + "\n",
        encoding="utf-8",
    )


def _write_cell_opt_outputs(work_dir: Path) -> None:
    project = "cell_opt_crystal_kpoints"
    (work_dir / f"{project}.out").write_text(
        "ENERGY| Total FORCE_EVAL ( QS ) energy [a.u.]:    -20.100000000000\n"
        "ENERGY| Total FORCE_EVAL ( QS ) energy [a.u.]:    -20.300000000000\n"
        "PROGRAM ENDED AT\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}-cell.dat").write_text(
        "1 10 10 10 90 90 90 1000\n2 10.1 10.0 9.9 90 90 90 999\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}-stress.dat").write_text(
        "1 1.5\n2 0.8\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}-forces.xyz").write_text(
        "1\nstep 1\nH 0.0 0.0 0.3\n1\nstep 2\nH 0.0 0.0 0.1\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}-cellopt.extxyz").write_text(
        "1\nstep 1\nSi 0 0 0\n1\nstep 2\nSi 0.1 0 0\n",
        encoding="utf-8",
    )


def _write_pdos_outputs(work_dir: Path) -> None:
    project = "pdos_gamma_supercell"
    (work_dir / f"{project}.out").write_text("PROGRAM ENDED AT\n", encoding="utf-8")
    (work_dir / f"{project}-DOS-total.dat").write_text(
        "# Fermi 0.5\n-1.0 0.0\n0.0 2.0\n1.0 3.0\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}-PDOS-Si-s.dat").write_text(
        "# Fermi 0.5\n-1.0 0.1\n0.0 1.5\n1.0 0.4\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}-PDOS-O-p.dat").write_text(
        "# Fermi 0.5\n-1.0 0.2\n0.0 0.5\n1.0 1.4\n",
        encoding="utf-8",
    )


def _write_vibrational_outputs(work_dir: Path) -> None:
    project = "vibrational_analysis_molecule"
    (work_dir / f"{project}.out").write_text("PROGRAM ENDED AT\n", encoding="utf-8")
    (work_dir / f"{project}.eig").write_text(
        "1 -50.0\n2 100.0\n3 150.0\n",
        encoding="utf-8",
    )
    (work_dir / f"{project}.molden").write_text("[Molden Format]\n", encoding="utf-8")


def test_aimd_analysis_generates_summary_tables_and_pngs(tmp_path: Path) -> None:
    repo, context = _build_context("aimd_nvt_gamma")
    service = Cp2kAnalysisService(repo)
    _write_aimd_outputs(tmp_path)

    bundle = service.analyze(
        "aimd_nvt_gamma",
        work_dir=tmp_path,
        context=context,
        parsed_dir=tmp_path / "parsed",
        figures_dir=tmp_path / "figures",
        report_dir=tmp_path / "report",
    )

    assert bundle.summary_path.name == "summary.json"
    assert bundle.plot_paths["temperature_vs_time"].name == "aimd_nvt_gamma-temperature-vs-time.png"
    assert bundle.plot_paths["energies_vs_time"].name == "aimd_nvt_gamma-energies-vs-time.png"
    assert bundle.plot_paths["cpu_time_vs_step"].name == "aimd_nvt_gamma-cpu-per-step.png"
    assert all(path.exists() for path in bundle.plot_paths.values())
    summary = json.loads(bundle.summary_path.read_text(encoding="utf-8"))
    assert summary["summary_metrics"]["md_step_count"] == 3
    assert Path(summary["derived_tables"]["temperature_vs_time"]).exists()


def test_nve_analysis_generates_standard_aimd_artifacts(tmp_path: Path) -> None:
    repo, context = _build_context("aimd_nve_gamma")
    service = Cp2kAnalysisService(repo)
    _write_aimd_nve_outputs(tmp_path)

    bundle = service.analyze(
        "aimd_nve_gamma",
        work_dir=tmp_path,
        context=context,
        parsed_dir=tmp_path / "parsed",
        figures_dir=tmp_path / "figures",
        report_dir=tmp_path / "report",
    )

    assert bundle.plot_paths["temperature_vs_time"].name == "aimd_nve_gamma-temperature-vs-time.png"
    assert bundle.plot_paths["energies_vs_time"].name == "aimd_nve_gamma-energies-vs-time.png"
    summary = json.loads(bundle.summary_path.read_text(encoding="utf-8"))
    assert summary["summary_metrics"]["md_step_count"] == 3


def test_geo_opt_analysis_generates_force_and_energy_artifacts(tmp_path: Path) -> None:
    repo, context = _build_context("geo_opt_periodic_gamma_ot")
    service = Cp2kAnalysisService(repo)
    _write_geo_outputs(tmp_path)

    bundle = service.analyze(
        "geo_opt_periodic_gamma_ot",
        work_dir=tmp_path,
        context=context,
        parsed_dir=tmp_path / "parsed",
        figures_dir=tmp_path / "figures",
        report_dir=tmp_path / "report",
    )

    assert bundle.plot_paths["force_vs_step"].name == "geo_opt_periodic_gamma_ot-force-vs-step.png"
    assert bundle.plot_paths["energy_vs_step"].name == "geo_opt_periodic_gamma_ot-energy-vs-step.png"
    assert bundle.table_paths["final_structure"].name == "final_structure.json"
    summary = json.loads(bundle.summary_path.read_text(encoding="utf-8"))
    assert summary["summary_metrics"]["final_total_energy_ha"] == -12.2


def test_band_analysis_generates_band_table_gap_summary_and_png(tmp_path: Path) -> None:
    repo, context = _build_context("band_structure_kpath")
    service = Cp2kAnalysisService(repo)
    _write_band_outputs(tmp_path)

    bundle = service.analyze(
        "band_structure_kpath",
        work_dir=tmp_path,
        context=context,
        parsed_dir=tmp_path / "parsed",
        figures_dir=tmp_path / "figures",
        report_dir=tmp_path / "report",
    )

    assert bundle.plot_paths["band_structure"].name == "band_structure_kpath-band.png"
    gap_info = json.loads(bundle.table_paths["vbm_cbm_and_gap_if_semiconducting"].read_text(encoding="utf-8"))
    assert gap_info["band_gap_ev"] == 0.30000000000000004
    summary = json.loads(bundle.summary_path.read_text(encoding="utf-8"))
    assert summary["summary_metrics"]["label_count"] == 1


def test_cell_opt_analysis_generates_volume_stress_force_artifacts(tmp_path: Path) -> None:
    repo, context = _build_context("cell_opt_crystal_kpoints")
    service = Cp2kAnalysisService(repo)
    _write_cell_opt_outputs(tmp_path)

    bundle = service.analyze(
        "cell_opt_crystal_kpoints",
        work_dir=tmp_path,
        context=context,
        parsed_dir=tmp_path / "parsed",
        figures_dir=tmp_path / "figures",
        report_dir=tmp_path / "report",
    )

    assert bundle.plot_paths["volume_vs_step"].name == "cell_opt_crystal_kpoints-volume-vs-step.png"
    assert bundle.plot_paths["stress_vs_step"].name == "cell_opt_crystal_kpoints-stress-vs-step.png"
    summary = json.loads(bundle.summary_path.read_text(encoding="utf-8"))
    assert summary["summary_metrics"]["final_volume"] == 999.0


def test_pdos_analysis_generates_dos_and_pdos_outputs(tmp_path: Path) -> None:
    repo, context = _build_context("pdos_gamma_supercell")
    service = Cp2kAnalysisService(repo)
    _write_pdos_outputs(tmp_path)

    bundle = service.analyze(
        "pdos_gamma_supercell",
        work_dir=tmp_path,
        context=context,
        parsed_dir=tmp_path / "parsed",
        figures_dir=tmp_path / "figures",
        report_dir=tmp_path / "report",
    )

    assert bundle.plot_paths["total_dos"].name == "pdos_gamma_supercell-dos.png"
    assert bundle.plot_paths["pdos_overlay"].name == "pdos_gamma_supercell-pdos.png"
    gap_info = json.loads(bundle.table_paths["band_gap_estimate_or_metal_flag"].read_text(encoding="utf-8"))
    assert gap_info["is_metal"] is True


def test_vibrational_analysis_generates_frequency_summary_and_plot(tmp_path: Path) -> None:
    repo, context = _build_context("vibrational_analysis_molecule")
    service = Cp2kAnalysisService(repo)
    _write_vibrational_outputs(tmp_path)

    bundle = service.analyze(
        "vibrational_analysis_molecule",
        work_dir=tmp_path,
        context=context,
        parsed_dir=tmp_path / "parsed",
        figures_dir=tmp_path / "figures",
        report_dir=tmp_path / "report",
    )

    assert bundle.plot_paths["frequency_sticks"].name == "vibrational_analysis_molecule-frequencies.png"
    summary = json.loads(bundle.summary_path.read_text(encoding="utf-8"))
    assert summary["summary_metrics"]["imaginary_mode_count"] == 1
