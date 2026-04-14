from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

PACK_ROOT = ROOT / "autosimlab_cp2k_codex_pack"
FIXTURES = ROOT / "tests" / "fixtures" / "cp2k"

from autosimlab.cp2k.errors import RenderContextError
from autosimlab.cp2k.models import PreparedStructure, RestartRenderOptions
from autosimlab.cp2k.repository import Cp2kTaskRepository
from autosimlab.cp2k.rendering import Cp2kRenderService


def _load_case(name: str) -> dict[str, object]:
    path = FIXTURES / "render_contexts" / f"{name}.yaml"
    with path.open("r", encoding="utf-8") as handle:
        payload = yaml.safe_load(handle)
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


def _build_restart(payload: dict[str, object]) -> RestartRenderOptions:
    restart = payload.get("restart") or {}
    assert isinstance(restart, dict)
    return RestartRenderOptions(
        scf_guess=str(restart.get("scf_guess") or "RESTART"),
        ext_restart_file_name=restart.get("ext_restart_file_name"),
        wfn_restart_file_name=restart.get("wfn_restart_file_name"),
    )


def _build_params(payload: dict[str, object]) -> dict[str, object]:
    params = payload.get("parameters") or {}
    assert isinstance(params, dict)
    return dict(params)


def _build_policy_output(payload: dict[str, object]) -> dict[str, object] | None:
    raw = payload.get("policy_output")
    if raw is None:
        return None
    assert isinstance(raw, dict)
    return dict(raw)


def _render_case(case_name: str) -> str:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kRenderService(repo)
    payload = _load_case(case_name)
    task_id = str(payload["task_id"])
    structure = _build_structure(payload)
    restart = _build_restart(payload)
    params = _build_params(payload)
    context = service.build_context(task_id, structure, params, restart=restart, policy_output=_build_policy_output(payload))
    service.validate_required_params(task_id, context)
    return service.render(task_id, context)


@pytest.mark.parametrize(
    "case_name",
    [
        "geo_opt_periodic_gamma_ot",
        "aimd_nve_gamma",
        "aimd_nvt_gamma",
        "band_structure_kpath",
        "pdos_gamma_supercell",
    ],
)
def test_cp2k_render_matches_golden_files(case_name: str) -> None:
    rendered = _render_case(case_name)
    expected = (FIXTURES / "golden_render" / f"{case_name}.inp").read_text(encoding="utf-8")
    assert rendered == expected


def test_render_prefers_motion_values_from_policy_output_when_params_omit_them() -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kRenderService(repo)
    payload = _load_case("aimd_nvt_gamma")
    structure = _build_structure(payload)
    params = _build_params(payload)
    params.pop("TIMESTEP_FS")
    params.pop("THERMO_TIMECON_FS")

    context = service.build_context(
        "aimd_nvt_gamma",
        structure,
        params,
        restart=_build_restart(payload),
        policy_output={
            "render_payload": {
                "TIMESTEP_FS": 1.0,
                "THERMO_TIMECON_FS": 250.0,
            }
        },
    )

    rendered = service.render("aimd_nvt_gamma", context)

    assert "TIMESTEP [fs] 1.0" in rendered
    assert "TIMECON [fs] 250.0" in rendered


def test_render_rejects_missing_required_human_confirmation() -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kRenderService(repo)
    payload = _load_case("geo_opt_periodic_gamma_ot")
    structure = _build_structure(payload)
    params = _build_params(payload)
    params.pop("CHARGE")
    context = service.build_context("geo_opt_periodic_gamma_ot", structure, params, restart=_build_restart(payload))

    with pytest.raises(RenderContextError) as excinfo:
        service.validate_required_params("geo_opt_periodic_gamma_ot", context)

    assert "CHARGE" in str(excinfo.value)


def test_render_rejects_missing_scf_guess_without_policy_or_restart_default() -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kRenderService(repo)
    payload = _load_case("geo_opt_periodic_gamma_ot")
    structure = _build_structure(payload)
    params = _build_params(payload)
    params.pop("SCF_GUESS")
    context = service.build_context("geo_opt_periodic_gamma_ot", structure, params, restart=None)

    with pytest.raises(RenderContextError) as excinfo:
        service.render("geo_opt_periodic_gamma_ot", context)

    assert "SCF_GUESS" in str(excinfo.value)


def test_render_rejects_missing_optimizer_without_policy_or_explicit_param() -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kRenderService(repo)
    payload = _load_case("geo_opt_periodic_gamma_ot")
    structure = _build_structure(payload)
    params = _build_params(payload)
    params.pop("OPTIMIZER")
    context = service.build_context("geo_opt_periodic_gamma_ot", structure, params, restart=_build_restart(payload))

    with pytest.raises(RenderContextError) as excinfo:
        service.render("geo_opt_periodic_gamma_ot", context)

    assert "OPTIMIZER" in str(excinfo.value)


def test_render_rejects_missing_thermostat_without_policy_or_explicit_param() -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kRenderService(repo)
    payload = _load_case("aimd_nvt_gamma")
    structure = _build_structure(payload)
    params = _build_params(payload)
    params.pop("THERMOSTAT_TYPE")
    context = service.build_context("aimd_nvt_gamma", structure, params, restart=_build_restart(payload))

    with pytest.raises(RenderContextError) as excinfo:
        service.render("aimd_nvt_gamma", context)

    assert "THERMOSTAT_TYPE" in str(excinfo.value)


def test_render_rejects_missing_nose_controls_without_policy_or_explicit_param() -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kRenderService(repo)
    payload = _load_case("aimd_nvt_gamma")
    structure = _build_structure(payload)
    params = _build_params(payload)
    params["THERMOSTAT_TYPE"] = "NOSE"
    params.pop("NOSE_LENGTH")
    params.pop("NOSE_MTS")
    params.pop("NOSE_YOSHIDA")
    context = service.build_context("aimd_nvt_gamma", structure, params, restart=_build_restart(payload))

    with pytest.raises(RenderContextError) as excinfo:
        service.render("aimd_nvt_gamma", context)

    message = str(excinfo.value)
    assert "NOSE_LENGTH" in message
    assert "NOSE_MTS" in message
    assert "NOSE_YOSHIDA" in message
