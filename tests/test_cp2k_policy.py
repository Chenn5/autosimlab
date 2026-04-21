from __future__ import annotations

import sys
from itertools import product
from pathlib import Path

from ase import Atoms
from ase.io import write as ase_write

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from autosimlab.cp2k import Cp2kPolicyService, Cp2kTaskPreparationService, Cp2kTaskRepository
from autosimlab.cp2k.policy import PolicyInput
from autosimlab.cp2k.policy.registry import DEFAULT_PARAMETER_REGISTRY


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


def _write_feo_cif(path: Path) -> Path:
    atoms = Atoms(
        "FeO",
        positions=[(0.0, 0.0, 0.0), (1.1, 1.1, 1.1)],
        cell=[4.3, 4.3, 4.3],
        pbc=True,
    )
    ase_write(path, atoms, format="cif")
    return path


def test_default_policy_registry_covers_core_parameters() -> None:
    expected = {
        "NGRIDS",
        "CUTOFF_RY",
        "REL_CUTOFF_RY",
        "EPS_DEFAULT",
        "EPS_SCF",
        "MAX_SCF",
        "ADDED_MOS",
        "BAND_ADDED_MOS",
        "SCF_GUESS",
        "QS_EXTRAPOLATION",
        "QS_EXTRAPOLATION_ORDER",
        "KX",
        "KY",
        "KZ",
        "TIMESTEP_FS",
        "THERMO_TIMECON_FS",
        "BARO_TIMECON_FS",
        "PRESSURE_BAR",
        "MAX_GEO_ITER",
        "MAX_CELL_ITER",
        "KEEP_SYMMETRY",
        "KEEP_SPACE_GROUP",
        "POISSON_SOLVER",
        "WFN_RESTART_FILE_NAME",
        "WFN_RESTART_LINE_OPTIONAL",
        "SAMPLING_MODE",
        "SAMPLING_SEED_CLASS",
    }

    assert expected.issubset(DEFAULT_PARAMETER_REGISTRY)
    for name in expected:
        entry = DEFAULT_PARAMETER_REGISTRY[name]
        assert entry.owner_class
        assert entry.merge_mode
        assert entry.render_slot


def test_policy_service_resolves_policy_output_from_preview_legacy_payload(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    preparation = Cp2kTaskPreparationService(repo)
    cif_path = _write_periodic_cif(tmp_path / "policy_shell_preview.cif")

    preview = preparation.preview_from_cif(
        "geo_opt_periodic_gamma_ot",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    policy_service = Cp2kPolicyService(repo)
    policy_input = PolicyInput(
        task_id=preview.task_id,
        project=preview.project,
        prepared_structure=None,
        derived_profile=preview.derived_profile_summary,
        material_profile=preview.material_profile,
        motherboard=str(preview.derived_profile_summary.get("system_profile") or ""),
        task_blueprint=str(preview.workflow_plan.get("current_task_blueprint") or ""),
        abstract_contract_family=str(preview.assembly.get("abstract_contract_family") or ""),
        workflow_plan=preview.workflow_plan,
        structure_summary=preview.structure_summary,
    )

    policy_output = policy_service.resolve(
        policy_input,
        legacy_payload={
            "parameters": preview.policy_output["parameters"],
            "recommended_params_summary": preview.recommended_params_summary,
            "parameter_provenance": preview.parameter_provenance,
            "warnings": preview.warnings,
        },
    )

    assert policy_output.task_id == preview.task_id
    assert policy_output.parameters["NGRIDS"] == 5
    assert policy_output.parameters["CUTOFF_RY"] == preview.parameter_values["CUTOFF_RY"]
    assert "CUTOFF_RY" in policy_output.provenance
    assert policy_output.provenance["CUTOFF_RY"].final_origin["layer"] == "derived_profile_modifiers"
    assert isinstance(policy_output.validations, list)
    assert policy_output.route_decision["sampling_mode"]


def test_policy_service_keeps_prior_reasoning_when_user_override_applies(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    preparation = Cp2kTaskPreparationService(repo)
    cif_path = _write_periodic_cif(tmp_path / "policy_override.cif")

    preview = preparation.preview_from_cif(
        "sp_periodic_kpoints_smearing",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
        parameter_overrides={"CUTOFF_RY": "900"},
    )

    history_layers = [item["layer"] for item in preview.policy_output["provenance"]["CUTOFF_RY"]["history"]]
    assert history_layers == ["motherboard_defaults", "derived_profile_modifiers", "user_form_overrides"]
    assert preview.policy_output["provenance"]["CUTOFF_RY"]["final_origin"]["layer"] == "user_form_overrides"


def test_policy_service_resolves_motion_defaults_and_structured_validations(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    preparation = Cp2kTaskPreparationService(repo)
    cif_path = _write_periodic_cif(tmp_path / "policy_motion.cif")

    preview = preparation.preview_from_cif(
        "aimd_npt_i_gamma",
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

    assert preview.policy_output["parameters"]["TIMESTEP_FS"] == 0.5
    assert preview.policy_output["parameters"]["THERMO_TIMECON_FS"] == 100.0
    assert preview.policy_output["parameters"]["PRESSURE_BAR"] == 1.0
    assert preview.policy_output["parameters"]["BARO_TIMECON_FS"] == 1000.0
    assert preview.policy_output["provenance"]["PRESSURE_BAR"]["final_origin"]["rule_id"] == "tf.md_pressure"
    assert validations["motion.md.timestep.required"]["kind"] == "require"
    assert validations["motion.md.timestep.required"]["condition"] == "Triggered when the current workflow is molecular dynamics."
    assert validations["motion.md.pressure.required"]["scenarios"] == ["npt_md"]


def test_policy_service_serializes_explicit_k_route_for_compact_30atom_bulk(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    preparation = Cp2kTaskPreparationService(repo)
    cif_path = _write_compact_30atom_bulk_cif(tmp_path / "policy_compact_30.cif")

    preview = preparation.preview_from_cif(
        None,
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    assert preview.policy_output["route_decision"]["sampling_mode"] == "explicit_k_like"
    assert preview.policy_output["route_decision"]["estimated_kmesh"]["label"] != "1 x 1 x 1"


def test_policy_service_serializes_non_ot_route_for_metallic_risk(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    preparation = Cp2kTaskPreparationService(repo)
    cif_path = _write_feo_cif(tmp_path / "policy_feo.cif")

    preview = preparation.preview_from_cif(
        None,
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    assert preview.policy_output["route_decision"]["scf_route"] != "ot_like"
    assert any(
        "metallic risk" in reason.lower()
        for reason in preview.policy_output["route_decision"]["route_reasoning"]
    )
