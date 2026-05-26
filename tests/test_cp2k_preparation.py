from __future__ import annotations

import sys
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ase import Atoms
from ase.io import write as ase_write

from autosimlab.cp2k import Cp2kTaskPreparationService, Cp2kTaskRepository
from autosimlab.cp2k.preparation import _format_cell_block, _format_coord_block, derive_structure_profile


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


def _write_periodic_poscar(path: Path) -> Path:
    atoms = Atoms(
        "SiC",
        positions=[(0.0, 0.0, 0.0), (1.09, 1.09, 1.09)],
        cell=[4.36, 4.36, 4.36],
        pbc=True,
    )
    ase_write(path, atoms, format="vasp")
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


def _write_compact_30atom_bulk_cif(path: Path) -> Path:
    positions = [
        (0.55 + 1.8 * x, 0.45 + 1.15 * y, 0.65 + 2.45 * z)
        for x, y, z in list(product(range(3), range(5), range(2)))[:30]
    ]
    atoms = Atoms(
        symbols=["Si"] * 30,
        positions=positions,
        cell=[6.4, 6.2, 7.0],
        pbc=True,
    )
    ase_write(path, atoms, format="cif")
    return path


def _write_huge_bulk_cif(path: Path) -> Path:
    atoms = Atoms(
        "Si2",
        positions=[(0.0, 0.0, 0.0), (10.0, 10.0, 10.0)],
        cell=[40.0, 40.0, 40.0],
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


def _write_slab_cif(path: Path) -> Path:
    atoms = Atoms(
        "Si2",
        positions=[(0.0, 0.0, 0.0), (1.5, 1.5, 10.0)],
        cell=[3.8, 3.8, 20.0],
        pbc=True,
    )
    ase_write(path, atoms, format="cif")
    return path


def _write_llzto_like_cif(path: Path) -> Path:
    symbols = ["Li"] * 7 + ["La"] * 3 + ["Zr"] * 2 + ["Ta"] + ["O"] * 12
    positions = [
        (1.2 + 3.8 * x, 1.2 + 3.8 * y, 1.2 + 3.8 * z)
        for x, y, z in list(product(range(3), repeat=3))[: len(symbols)]
    ]
    atoms = Atoms(
        symbols=symbols,
        positions=positions,
        cell=[13.2, 13.2, 13.2],
        pbc=True,
    )
    ase_write(path, atoms, format="cif")
    return path


def _write_layered_bulk_cif(path: Path) -> Path:
    atoms = Atoms(
        "Si4",
        positions=[
            (0.0, 0.0, 0.0),
            (2.5, 2.5, 3.75),
            (0.0, 2.5, 7.50),
            (2.5, 0.0, 11.25),
        ],
        cell=[5.0, 5.0, 15.0],
        pbc=True,
    )
    ase_write(path, atoms, format="cif")
    return path


def test_derive_structure_profile_detects_slab_nonmetal(tmp_path: Path) -> None:
    cif_path = _write_slab_cif(tmp_path / "derived_slab.cif")

    profile = derive_structure_profile(cif_path)

    assert profile.material_profile == "slab_2d"
    assert profile.system_profile == "slab_nonmetal"
    assert profile.recommended_periodicity == "XY"
    assert profile.vacuum_axis == "C"
    assert profile.periodic_from_cif == "XYZ"
    assert "slab_2d" in profile.material_profile_compat
    assert profile.judgements["slab_like"]["confidence"] == "high"
    assert profile.judgements["vacuum_axis"]["value"] == "C"
    assert profile.judgements["recommended_periodicity"]["source"] == "builder_recommendation"
    assert profile.hard_structural_facts["periodic_from_cif"] == "XYZ"
    assert any("builder-side recommendation" in item for item in profile.judgements["recommended_periodicity"]["warnings"])


def test_derive_structure_profile_keeps_llzto_like_oxide_off_metallic_profile(tmp_path: Path) -> None:
    cif_path = _write_llzto_like_cif(tmp_path / "llzto_like.cif")

    profile = derive_structure_profile(cif_path)

    assert profile.material_profile == "bulk_large_cell_supercell"
    assert profile.system_profile == "bulk_3d_nonmetal"
    assert profile.metallic_risk is False
    assert profile.electronic_risk_profile["metallic_risk"] == "possible"
    assert "metallic_risk" in profile.material_profile_compat
    assert profile.judgements["metallic_risk"]["confidence"] == "medium"
    assert any("ionic-oxide-like" in item for item in profile.judgements["metallic_risk"]["reasons"])


def test_derive_structure_profile_does_not_treat_layered_bulk_as_slab(tmp_path: Path) -> None:
    cif_path = _write_layered_bulk_cif(tmp_path / "layered_bulk.cif")

    profile = derive_structure_profile(cif_path)

    assert profile.material_profile == "bulk_small_cell_crystal"
    assert profile.system_profile == "bulk_3d_nonmetal"
    assert profile.slab_like is False
    assert profile.recommended_periodicity == "XYZ"
    assert profile.vacuum_axis is None
    assert profile.judgements["slab_like"]["confidence"] == "medium"
    assert any("elongated axis alone" in item for item in profile.judgements["slab_like"]["reasons"])


def test_preview_from_cif_keeps_layered_bulk_on_bulk_builder_path(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_layered_bulk_cif(tmp_path / "layered_bulk_preview.cif")

    preview = service.preview_from_cif(
        None,
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    assert preview.task_id == "geo_opt_crystal_kpoints"
    assert preview.periodicity_recommendation["recommended_periodicity"] == "XYZ"
    assert preview.periodicity_recommendation["confidence"] == "medium"
    assert preview.periodicity_recommendation["source"] == "builder_recommendation"
    assert preview.derived_profile_summary["slab_like"] is False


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
    assert preview.derived_profile_summary["system_profile"] == "bulk_3d_nonmetal"
    assert preview.recommended_params_summary["scf"]["cutoff_ry"] == preview.precision_policy["cutoff_ry"]
    assert preview.recommended_params_summary["hidden_params"]["SAMPLING_MODE"] == "gamma_like"
    assert preview.parameter_provenance["CUTOFF_RY"].startswith("derived_profile_modifiers:")
    assert preview.policy_output["task_id"] == preview.task_id
    assert preview.policy_output["parameters"]["NGRIDS"] == 5
    assert preview.policy_output["parameters"]["CUTOFF_RY"] == preview.parameter_values["CUTOFF_RY"]
    assert preview.policy_output["provenance"]["CUTOFF_RY"]["final_origin"]["layer"] == "derived_profile_modifiers"
    assert "NGRIDS 5" in preview.rendered_input


def test_preview_from_cif_accepts_poscar_structure_file(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    poscar_path = _write_periodic_poscar(tmp_path / "POSCAR")

    preview = service.preview_from_cif(
        "geo_opt_periodic_gamma_ot",
        cif_path=poscar_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
        project_name="poscar-preview",
    )

    assert preview.structure_summary["source_file"] == "POSCAR"
    assert preview.structure_summary["source_format"] == "poscar"
    assert preview.structure_summary["natoms"] == 2
    assert preview.periodicity_recommendation["recommended_periodicity"] == "XYZ"
    assert "PROJECT poscar-preview" in preview.rendered_input
    assert "PERIODIC XYZ #Direction(s) of applied PBC (geometry aspect)" in preview.rendered_input
    assert "Si " in preview.rendered_input
    assert "C " in preview.rendered_input
    assert preview.periodicity_recommendation["matches_applied"] is True
    assert preview.derived_profile_summary["system_profile"] == "bulk_3d_nonmetal"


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
    assert preview.recommended_params_summary["geometry"]["max_cell_iter"] == 100
    assert preview.recommended_params_summary["geometry"]["keep_symmetry"] == "F"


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
    assert band_preview.output_bundles["analysis_print_bundle"]["apply_now"] is True
    assert any(
        item["code"] == "bundle.band.requires_explicit_kpoints"
        for item in band_preview.output_bundles["analysis_print_bundle"]["requirements"]
    )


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
    assert preview.recommended_params_summary["ot"]["ot_minimizer"] == "DIIS"
    assert preview.recommended_params_summary["advanced_controls"]["nose_length"] == 3
    assert preview.recommended_params_summary["restart"]["poisson_solver"] == "PERIODIC"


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


def test_preview_from_cif_surfaces_motion_policy_validations_for_forbidden_params(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_periodic_cif(tmp_path / "geoopt_forbid_motion.cif")

    preview = service.preview_from_cif(
        "geo_opt_periodic_gamma_ot",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
        parameter_overrides={"PRESSURE_BAR": "1.5"},
    )

    validations = {
        item["code"]: item
        for item in preview.policy_output["validations"]
    }

    assert validations["motion.md.pressure.forbid_non_npt"]["kind"] == "forbid"
    assert validations["motion.md.pressure.forbid_non_npt"]["blocking"] is True
    assert validations["motion.md.pressure.forbid_non_npt"]["condition"] == "Triggered when PRESSURE_BAR is supplied outside NPT MD."
    assert validations["motion.md.pressure.forbid_non_npt"]["scenarios"] == ["non_npt_workflow"]
    assert any(
        item["code"] == "motion.md.pressure.forbid_non_npt"
        for item in preview.recommended_params_summary["validations"]
    )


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


def test_preview_from_cif_route_decision_rejects_gamma_for_compact_30atom_bulk(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_compact_30atom_bulk_cif(tmp_path / "compact_30atom.cif")

    preview = service.preview_from_cif(
        None,
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    assert preview.task_selection["mode"] == "auto"
    assert preview.task_id == "geo_opt_crystal_kpoints"
    assert preview.route_decision["sampling_mode"] == "explicit_k_like"
    assert preview.route_decision["estimated_kmesh"]["label"] != "1 x 1 x 1"
    assert any(
        "estimated explicit-k mesh" in reason.lower() or "reciprocal-space cell metrics" in reason.lower()
        for reason in preview.route_decision["route_reasoning"]
    )


def test_preview_from_cif_emits_route_validation_for_gamma_task_on_compact_bulk(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_compact_30atom_bulk_cif(tmp_path / "compact_30atom_gamma_manual.cif")

    preview = service.preview_from_cif(
        "geo_opt_periodic_gamma_ot",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    validations = {
        item["code"]: item
        for item in preview.policy_output["validations"]
    }

    assert validations["route.sampling.gamma_bulk_mesh.warn"]["kind"] == "warn"
    assert validations["route.sampling.gamma_bulk_mesh.warn"]["parameter"] == "SAMPLING_MODE"
    assert validations["route.sampling.gamma_bulk_mesh.warn"]["scenarios"] == ["gamma_task_with_explicit_kmesh"]
    assert "estimated explicit-k mesh" in validations["route.sampling.gamma_bulk_mesh.warn"]["message"].lower()
    assert any(
        item["code"] == "route.sampling.gamma_bulk_mesh.warn"
        for item in preview.recommended_params_summary["validations"]
    )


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
    cif_path = _write_huge_bulk_cif(tmp_path / "sic_auto.cif")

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
    assert preview.route_decision["sampling_mode"] == "gamma_like"
    assert preview.route_decision["scf_route"] == "ot_like"
    assert any("ot-like scf route" in reason.lower() or "allowed to stay on the ot-like scf route" in reason.lower() for reason in preview.route_decision["route_reasoning"])


def test_preview_from_cif_route_decision_keeps_slab_kz_at_one(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_slab_cif(tmp_path / "slab_route.cif")

    preview = service.preview_from_cif(
        "geo_opt_slab_xy",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    assert preview.route_decision["estimated_kmesh"]["kz"] == 1
    assert preview.route_decision["sampling_mode"] == "explicit_k_like"


def test_preview_from_cif_emits_route_validation_for_slab_gamma_task(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_slab_cif(tmp_path / "slab_gamma_manual.cif")

    preview = service.preview_from_cif(
        "geo_opt_periodic_gamma_ot",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    validations = {
        item["code"]: item
        for item in preview.policy_output["validations"]
    }

    assert validations["route.sampling.topology_explicit_k.require"]["kind"] == "require"
    assert validations["route.sampling.topology_explicit_k.require"]["parameter"] == "SAMPLING_MODE"
    assert validations["route.sampling.topology_explicit_k.require"]["scenarios"] == ["slab_nonperiodic_axis_mismatch"]
    assert "non-periodic axis" in validations["route.sampling.topology_explicit_k.require"]["message"].lower()


def test_preview_from_cif_route_decision_avoids_ot_for_metallic_risk(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_feo_cif(tmp_path / "feo_route.cif")

    preview = service.preview_from_cif(
        None,
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    assert preview.route_decision["scf_route"] != "ot_like"
    assert any("metallic risk" in reason.lower() for reason in preview.route_decision["route_reasoning"])


def test_preview_from_cif_emits_route_validation_for_metallic_risk_ot_task(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_feo_cif(tmp_path / "feo_gamma_manual.cif")

    preview = service.preview_from_cif(
        "geo_opt_periodic_gamma_ot",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    validations = {
        item["code"]: item
        for item in preview.policy_output["validations"]
    }

    assert validations["route.scf.ot_with_metallic_risk.require"]["kind"] == "require"
    assert validations["route.scf.ot_with_metallic_risk.require"]["parameter"] == "SCF_ROUTE"
    assert validations["route.scf.ot_with_metallic_risk.require"]["scenarios"] == ["metallic_risk_with_ot_route"]
    assert "metallic-risk" in validations["route.scf.ot_with_metallic_risk.require"]["message"].lower()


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


def test_preview_from_builder_resolves_bulk_geo_opt_and_tracks_patch_provenance(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_periodic_cif(tmp_path / "builder_bulk.cif")

    preview = service.preview_from_builder(
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
        system_profile="bulk_3d_nonmetal",
        task_blueprint="geo_opt",
        patch_ids=["tight_mgrid", "d3bj"],
    )

    assert preview.task_id == "geo_opt_crystal_kpoints"
    assert preview.assembly["status"] == "supported"
    assert preview.assembly["task_blueprint"] == "geo_opt"
    assert preview.assembly["abstract_contract_family"] == "geometry_optimization"
    assert preview.assembly["support_status"] == "supported_now"
    assert preview.parameter_provenance["CUTOFF_RY"] == "patch:tight_mgrid"
    assert preview.policy_output["provenance"]["CUTOFF_RY"]["final_origin"]["layer"] == "patch"
    assert preview.policy_output["provenance"]["CUTOFF_RY"]["final_origin"]["rule_id"] == "tight_mgrid"
    assert [item["layer"] for item in preview.policy_output["provenance"]["CUTOFF_RY"]["history"]] == [
        "motherboard_defaults",
        "derived_profile_modifiers",
        "patch",
    ]
    assert "TYPE DFTD3(BJ)" in preview.rendered_input
    assert "CUTOFF 800" in preview.rendered_input


def test_preview_from_builder_marks_energy_force_as_compat_reuse(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_periodic_cif(tmp_path / "builder_energy_force.cif")

    preview = service.preview_from_builder(
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
        system_profile="bulk_3d_nonmetal",
        task_blueprint="energy_force",
        patch_ids=[],
    )

    assert preview.task_id == "sp_periodic_kpoints_smearing"
    assert preview.assembly["abstract_contract_family"] == "static_single_point"
    assert preview.assembly["support_status"] == "compat_reuse"


def test_preview_from_builder_applies_slab_dipole_and_fixed_atoms_patches(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_slab_cif(tmp_path / "builder_slab.cif")

    preview = service.preview_from_builder(
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
        system_profile="slab_nonmetal",
        task_blueprint="geo_opt",
        patch_ids=["dipole", "fixed_atoms"],
    )

    assert preview.task_id == "geo_opt_slab_xy"
    assert preview.assembly["status"] == "supported"
    assert preview.assembly["support_status"] == "supported_now"
    assert preview.assembly["effective_motherboard"] == "slab_nonmetal"
    assert "SURFACE_DIPOLE_CORRECTION T" in preview.rendered_input
    assert "&FIXED_ATOMS" in preview.rendered_input
    assert "LIST 1" in preview.rendered_input


def test_preview_from_builder_tracks_csvr_fast_patch_in_provenance(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_large_cell_sic_cif(tmp_path / "builder_nvt_patch.cif")

    preview = service.preview_from_builder(
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
        system_profile="bulk_3d_nonmetal",
        task_blueprint="md_nvt",
        patch_ids=["csvr_fast"],
    )

    assert preview.task_id == "aimd_nvt_gamma"
    assert preview.parameter_values["THERMOSTAT_TYPE"] == "CSVR"
    assert preview.parameter_provenance["THERMO_TIMECON_FS"] == "patch:csvr_fast"
    assert preview.recommended_params_summary["provenance_detail"]["THERMO_TIMECON_FS"]["final_origin"]["layer"] == "patch"


def test_preview_from_builder_rejects_unimplemented_dos_family_on_small_cell(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_periodic_cif(tmp_path / "builder_dos_small_cell.cif")

    try:
        service.preview_from_builder(
            cif_path=cif_path,
            target_name="zstu_grjin",
            queue="sugon",
            ppn=64,
            walltime="24:00:00",
            system_profile="bulk_3d_nonmetal",
            task_blueprint="dos_pdos",
            patch_ids=[],
        )
    except RuntimeError as exc:
        assert "planned" in str(exc).lower()
    else:
        raise AssertionError("Expected the small-cell DOS builder combination to stay planned.")


def test_preview_from_builder_rejects_planned_combination(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_periodic_cif(tmp_path / "builder_planned.cif")

    try:
        service.preview_from_builder(
            cif_path=cif_path,
            target_name="zstu_grjin",
            queue="sugon",
            ppn=64,
            walltime="24:00:00",
            system_profile="bulk_3d_nonmetal",
            task_blueprint="md_npt_f",
            patch_ids=[],
        )
    except RuntimeError as exc:
        assert "planned" in str(exc).lower()
    else:
        raise AssertionError("Expected the planned builder combination to be rejected.")


def test_preview_from_cif_builds_workflow_plan_for_geoopt_to_dos_chain(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_periodic_cif(tmp_path / "workflow_geoopt.cif")

    preview = service.preview_from_cif(
        "geo_opt_crystal_kpoints",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
        previous_task_blueprint="geo_opt",
        downstream_goal="dos_pdos",
    )

    assert preview.workflow_plan["restart_mode"] == "independent"
    assert preview.workflow_plan["inheritance"] == []
    assert any(step["task_blueprint"] == "energy_force" for step in preview.workflow_plan["next_steps"])
    assert any(item["artifact"] == "DOS / PDOS" for item in preview.output_bundles["next_task_expected_outputs"])
    assert preview.output_bundles["analysis_print_bundle"]["settings"]
    assert preview.recommended_params_summary["hidden_params"]["FOLLOWON_BRIDGE_STATIC_REQUIRED"] is True


def test_preview_from_cif_tracks_keep_symmetry_policy_metadata(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_periodic_cif(tmp_path / "cellopt_policy.cif")

    preview = service.preview_from_cif(
        "cell_opt_crystal_kpoints",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    assert preview.parameter_values["KX"] >= 1
    assert preview.policy_output["parameters"]["MAX_CELL_ITER"] == 100
    assert preview.policy_output["parameters"]["KEEP_SYMMETRY"] == "F"
    assert preview.policy_output["hidden_parameters"]["KEEP_SPACE_GROUP"] == "F"
    assert preview.recommended_params_summary["hidden_params"]["KEEP_SPACE_GROUP"] == "F"
    assert preview.parameter_provenance["KEEP_SYMMETRY"].startswith("task_family_modifiers:")
    assert preview.recommended_params_summary["advanced_controls"]["optimizer"] == "BFGS"
    assert any(
        item["code"] == "motion.cell.keep_space_group.alias" and item["kind"] == "warn"
        for item in preview.policy_output["validations"]
    )


def test_preview_from_cif_builds_workflow_plan_for_md_to_static_chain(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_periodic_cif(tmp_path / "workflow_md.cif")

    preview = service.preview_from_cif(
        "sp_periodic_gamma_ot",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
        previous_task_blueprint="md_nvt",
        downstream_goal="charges",
    )

    assert preview.workflow_plan["restart_mode"] == "snapshot_export"
    assert preview.workflow_plan["inheritance"] == ["POS", "CELL"]
    assert any("THERMOSTAT" in item for item in preview.workflow_plan["warnings"])
    assert any(item["artifact"] == "HIRSHFELD / MULLIKEN / LOWDIN" for item in preview.output_bundles["next_task_expected_outputs"])
    assert preview.output_bundles["continuation_print_bundle"]["files"]
    assert any(
        item["code"] == "bundle.charges.requires_bridge_static"
        for item in preview.output_bundles["analysis_print_bundle"]["requirements"]
    )


def test_preview_from_cif_builds_pdos_analysis_bundle_requirements(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_large_cell_sic_cif(tmp_path / "pdos_supercell.cif")

    preview = service.preview_from_cif(
        "pdos_gamma_supercell",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    assert preview.output_bundles["analysis_print_bundle"]["apply_now"] is True
    assert any(
        item["code"] == "bundle.dos.requires_nlumo"
        for item in preview.output_bundles["analysis_print_bundle"]["requirements"]
    )
    assert "NLUMO 80" in preview.rendered_input
