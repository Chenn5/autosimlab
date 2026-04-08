from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ase import Atoms
from ase.io import write as ase_write

from autosimlab.cp2k import Cp2kTaskPreparationService, Cp2kTaskRepository
from autosimlab.cp2k.preparation import _format_cell_block, _format_coord_block


PACK_ROOT = ROOT / "autosimlab_cp2k_codex_pack"


def _write_periodic_cif(path: Path) -> Path:
    atoms = Atoms(
        "SiC",
        positions=[(0.0, 0.0, 0.0), (1.09, 1.09, 1.09)],
        cell=[4.36, 4.36, 4.36],
        pbc=True,
    )
    ase_write(path, atoms, format="cif")
    return path


def _write_repeated_species_cif(path: Path) -> Path:
    atoms = Atoms(
        "Si2C2",
        positions=[
            (0.0, 0.0, 0.0),
            (1.09, 1.09, 1.09),
            (2.18, 2.18, 0.0),
            (3.27, 3.27, 1.09),
        ],
        cell=[5.45, 5.45, 5.45],
        pbc=True,
    )
    ase_write(path, atoms, format="cif")
    return path


def _write_ceo2_cif(path: Path) -> Path:
    atoms = Atoms(
        "CeO2",
        positions=[(0.0, 0.0, 0.0), (1.3, 1.3, 0.0), (1.3, 0.0, 1.3)],
        cell=[5.4, 5.4, 5.4],
        pbc=True,
    )
    ase_write(path, atoms, format="cif")
    return path


def _write_uo2_cif(path: Path) -> Path:
    atoms = Atoms(
        "UO2",
        positions=[(0.0, 0.0, 0.0), (1.35, 1.35, 0.0), (1.35, 0.0, 1.35)],
        cell=[5.47, 5.47, 5.47],
        pbc=True,
    )
    ase_write(path, atoms, format="cif")
    return path


def _write_large_cell_sic_cif(path: Path) -> Path:
    atoms = Atoms(
        "SiC",
        positions=[(0.0, 0.0, 0.0), (2.225, 2.225, 2.225)],
        cell=[8.9, 8.9, 8.9],
        pbc=True,
    )
    ase_write(path, atoms, format="cif")
    return path


def _write_feo_cif(path: Path) -> Path:
    atoms = Atoms(
        "FeO",
        positions=[(0.0, 0.0, 0.0), (1.1, 1.1, 1.1)],
        cell=[4.3, 4.3, 4.3],
        pbc=True,
    )
    ase_write(path, atoms, format="cif")
    return path


def test_preview_from_cif_builds_geo_opt_input_and_script(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_periodic_cif(tmp_path / "sic.cif")

    preview = service.preview_from_cif(
        "geo_opt_periodic_gamma_ot",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    assert preview.script_name == "job.pbs"
    assert "PROJECT sic" in preview.rendered_input
    assert "PERIODIC XYZ #Direction(s) of applied PBC (geometry aspect)" in preview.rendered_input
    assert "PRINT_LEVEL LOW" in preview.rendered_input
    assert "ELEMENT Si" in preview.rendered_input
    assert "DZVP-MOLOPT-SR-GTH-q4" in preview.rendered_input
    assert "GTH-PBE-q4" in preview.rendered_input
    assert "POISSON_SOLVER PERIODIC" in preview.rendered_input
    assert "LINESEARCH 2PNT" in preview.rendered_input
    assert "RESTART_EVERY_GEO: 5" in preview.context_text
    assert "WFN_RESTART_EVERY_GEO: 5" in preview.context_text
    assert "&RESTART_HISTORY ON" not in preview.rendered_input
    assert preview.rendered_input.count("BACKUP_COPIES 1") == 2
    assert "mpirun -np $MPI_RANKS" in preview.script_content
    assert "structure:" in preview.context_text
    assert "parameters:" in preview.context_text
    assert preview.structure_summary["formula"]
    assert preview.periodicity_recommendation["recommended_periodicity"] == "XYZ"
    assert preview.periodicity_recommendation["matches_applied"] is True


def test_preview_from_cif_keeps_cell_output_enabled_for_aimd_npt(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_periodic_cif(tmp_path / "sic-npt.cif")

    preview = service.preview_from_cif(
        "aimd_npt_i_gamma",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    assert "CELL_EVERY: 1" in preview.context_text
    assert "RESTART_EVERY: 20" in preview.context_text
    assert "RESTART_HISTORY_EVERY: 500" in preview.context_text
    assert "WFN_RESTART_EVERY_MD: 20" in preview.context_text
    assert "&CELL ON" in preview.rendered_input
    assert "FILENAME =sic-npt-cell.dat" in preview.rendered_input
    assert "MD 1" in preview.rendered_input


def test_preview_from_cif_keeps_cell_output_enabled_for_cell_opt(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_periodic_cif(tmp_path / "sic-cellopt.cif")

    preview = service.preview_from_cif(
        "cell_opt_crystal_kpoints",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    assert "&CELL ON" in preview.rendered_input
    assert "FILENAME =sic-cellopt-cell.dat" in preview.rendered_input
    assert "RESTART_EVERY_CELL: 5" in preview.context_text
    assert "WFN_RESTART_EVERY_CELL: 5" in preview.context_text
    assert "&RESTART_HISTORY ON" not in preview.rendered_input
    assert preview.rendered_input.count("BACKUP_COPIES 1") == 2
    assert "CELL_OPT 1" in preview.rendered_input


def test_structure_blocks_use_aligned_fixed_precision_formatting() -> None:
    cell_block = _format_cell_block(
        [
            (12.650262, 0.0, 0.0),
            (0.06036173, 13.27008172, 0.0),
            (-0.00001192, 0.24150649, 29.69842206),
        ]
    )
    coord_block = _format_coord_block(
        ["Li", "O", "Ta"],
        [
            (11.48062875, 10.96564864, 5.47273612),
            (7.06288901, 8.73228259, 9.91974814),
            (-0.0, 3.33528252, 13.44557451),
        ],
    )

    assert cell_block == "\n".join(
        [
            "A    12.65026200    0.00000000    0.00000000",
            "B     0.06036173   13.27008172    0.00000000",
            "C    -0.00001192    0.24150649   29.69842206",
        ]
    )
    assert coord_block == "\n".join(
        [
            "Li         11.48062875   10.96564864    5.47273612",
            "O           7.06288901    8.73228259    9.91974814",
            "Ta          0.00000000    3.33528252   13.44557451",
        ]
    )


def test_preview_from_cif_builds_band_path_block(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_periodic_cif(tmp_path / "band.cif")

    preview = service.preview_from_cif(
        "band_structure_kpath",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    assert "&KPOINT_SET" in preview.rendered_input
    assert "SPECIAL_POINT" in preview.rendered_input
    assert "EXTRAPOLATION USE_GUESS" in preview.rendered_input
    assert "EXTRAPOLATION_ORDER" not in preview.rendered_input
    assert preview.structure_summary["band_segments"] >= 1
    assert preview.structure_summary["suggested_k_mesh"]


def test_preview_from_cif_handles_repeated_species(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_repeated_species_cif(tmp_path / "sic_repeat.cif")

    preview = service.preview_from_cif(
        "geo_opt_periodic_gamma_ot",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    assert preview.structure_summary["natoms"] == 4
    coord_lines = [line.strip() for line in preview.rendered_input.splitlines() if line.strip().startswith(("Si ", "C "))]
    assert sum(1 for line in coord_lines if line.startswith("Si ")) >= 2
    assert sum(1 for line in coord_lines if line.startswith("C ")) >= 2


def test_preview_from_cif_adds_ucl_basis_file_for_lanthanides(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_ceo2_cif(tmp_path / "ceo2.cif")

    preview = service.preview_from_cif(
        "geo_opt_periodic_gamma_ot",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    assert "BASIS_SET_FILE_NAME BASIS_MOLOPT_UCL" in preview.rendered_input
    assert "BASIS_SET_FILE_NAME BASIS_MOLOPT" in preview.rendered_input
    assert "POTENTIAL_FILE_NAME GTH_POTENTIALS" in preview.rendered_input


def test_preview_from_cif_adds_actinide_basis_and_potential_files(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_uo2_cif(tmp_path / "uo2.cif")

    preview = service.preview_from_cif(
        "geo_opt_periodic_gamma_ot",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    assert "BASIS_SET_FILE_NAME BASIS_MOLOPT_AcPP1" in preview.rendered_input
    assert "POTENTIAL_FILE_NAME AcPP1_POTENTIALS" in preview.rendered_input


def test_preview_from_cif_uses_task_tiered_kmesh_recommendations(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_large_cell_sic_cif(tmp_path / "sic_8p9.cif")

    relax_preview = service.preview_from_cif(
        "geo_opt_crystal_kpoints",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )
    smearing_preview = service.preview_from_cif(
        "sp_periodic_kpoints_smearing",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )
    band_preview = service.preview_from_cif(
        "band_structure_kpath",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    assert relax_preview.structure_summary["suggested_k_mesh"] == "4 x 4 x 4"
    assert smearing_preview.structure_summary["suggested_k_mesh"] == "5 x 5 x 5"
    assert band_preview.structure_summary["suggested_k_mesh"] == "6 x 6 x 6"
    assert "EXTRAPOLATION USE_GUESS" in relax_preview.rendered_input
    assert "EXTRAPOLATION_ORDER" not in relax_preview.rendered_input
    assert "EXTRAPOLATION USE_GUESS" in smearing_preview.rendered_input
    assert "EXTRAPOLATION_ORDER" not in smearing_preview.rendered_input
    assert "EXTRAPOLATION USE_GUESS" in band_preview.rendered_input
    assert "EXTRAPOLATION_ORDER" not in band_preview.rendered_input


def test_preview_from_cif_uses_aimd_precision_and_thermostat_defaults(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_periodic_cif(tmp_path / "aimd.cif")

    preview = service.preview_from_cif(
        "aimd_nvt_gamma",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    assert preview.parameter_values["THERMOSTAT_TYPE"] == "CSVR"
    assert preview.parameter_values["OT_MINIMIZER"] == "DIIS"
    assert preview.parameter_values["OT_LINESEARCH"] == "2PNT"
    assert "EPS_DEFAULT 1.0E-12" in preview.rendered_input
    assert "EXTRAPOLATION ASPC" in preview.rendered_input
    assert "TYPE CSVR" in preview.rendered_input
    assert "&CSVR" in preview.rendered_input


def test_preview_from_cif_builds_nve_without_thermostat_block(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_periodic_cif(tmp_path / "aimd-nve.cif")

    preview = service.preview_from_cif(
        "aimd_nve_gamma",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    assert preview.parameter_values["TIMESTEP_FS"] == 0.5
    assert preview.parameter_values["TEMPERATURE_K"] == 300
    assert "ENSEMBLE NVE" in preview.rendered_input
    assert "&THERMOSTAT" not in preview.rendered_input


def test_preview_from_cif_accepts_ot_minimizer_override(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_periodic_cif(tmp_path / "geo_minimizer.cif")

    preview = service.preview_from_cif(
        "geo_opt_periodic_gamma_ot",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
        parameter_overrides={"OT_MINIMIZER": "CG"},
    )

    assert preview.parameter_values["OT_MINIMIZER"] == "CG"
    assert "MINIMIZER CG" in preview.rendered_input


def test_preview_from_cif_infers_metallic_risk_profile(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_feo_cif(tmp_path / "feo.cif")

    preview = service.preview_from_cif(
        "sp_periodic_kpoints_smearing",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    assert preview.material_profile["profile"] == "metallic_risk"
    assert preview.precision_policy["cutoff_ry"] == 750
    assert preview.precision_policy["added_mos"] == 24


def test_preview_from_cif_respects_manual_material_profile_override(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_large_cell_sic_cif(tmp_path / "sic_override.cif")

    auto_preview = service.preview_from_cif(
        "sp_periodic_kpoints_smearing",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )
    manual_preview = service.preview_from_cif(
        "sp_periodic_kpoints_smearing",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
        material_profile_override="metallic_risk",
    )

    assert auto_preview.material_profile["auto_selected"] is True
    assert manual_preview.material_profile["auto_selected"] is False
    assert manual_preview.material_profile["profile"] == "metallic_risk"
    assert manual_preview.structure_summary["suggested_k_mesh"] != auto_preview.structure_summary["suggested_k_mesh"]


def test_preview_from_cif_reports_task_advice_for_small_cell_gamma_task(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_periodic_cif(tmp_path / "sic_small_gamma.cif")

    preview = service.preview_from_cif(
        "geo_opt_periodic_gamma_ot",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    assert preview.task_advice["fit"] == "risky"
    assert any(item["task_id"] == "geo_opt_crystal_kpoints" for item in preview.task_advice["alternatives"])


def test_preview_from_cif_reports_task_mismatch_for_slab_with_bulk_task(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    slab_path = tmp_path / "slab.cif"
    atoms = Atoms(
        "Si2",
        positions=[(0.0, 0.0, 0.0), (1.5, 1.5, 10.0)],
        cell=[3.8, 3.8, 20.0],
        pbc=True,
    )
    ase_write(slab_path, atoms, format="cif")

    preview = service.preview_from_cif(
        "geo_opt_crystal_kpoints",
        cif_path=slab_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    assert preview.task_advice["fit"] == "mismatch"
    assert any(item["task_id"] == "geo_opt_slab_xy" for item in preview.task_advice["alternatives"])
    assert preview.periodicity_recommendation["recommended_periodicity"] == "XY"
    assert preview.periodicity_recommendation["applied_periodicity"] == "XYZ"
    assert preview.periodicity_recommendation["matches_applied"] is False


def test_preview_from_cif_auto_selects_default_task(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_large_cell_sic_cif(tmp_path / "sic_auto.cif")

    preview = service.preview_from_cif(
        None,
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    assert preview.task_selection["mode"] == "auto"
    assert preview.task_id == "geo_opt_periodic_gamma_ot"


def test_preview_from_cif_auto_select_respects_band_intent(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_periodic_cif(tmp_path / "sic_band_intent.cif")

    preview = service.preview_from_cif(
        None,
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
        task_intent_override="band",
    )

    assert preview.task_selection["mode"] == "auto"
    assert preview.task_selection["intent"] == "band"
    assert preview.task_id == "band_structure_kpath"


def test_preview_from_cif_applies_parameter_overrides(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_large_cell_sic_cif(tmp_path / "sic_override_params.cif")

    preview = service.preview_from_cif(
        "sp_periodic_kpoints_smearing",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
        parameter_overrides={
            "KX": "7",
            "KY": "5",
            "KZ": "3",
            "CUTOFF_RY": "900",
            "UKS": "T",
        },
    )

    assert preview.parameter_values["KX"] == 7
    assert preview.parameter_values["KY"] == 5
    assert preview.parameter_values["KZ"] == 3
    assert preview.parameter_values["CUTOFF_RY"] == 900
    assert preview.parameter_values["UKS"] == "T"
    assert "SCHEME MONKHORST-PACK 7 5 3" in preview.rendered_input
    assert "CUTOFF 900" in preview.rendered_input
    assert "UKS T" in preview.rendered_input
