from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

PACK_ROOT = ROOT / "autosimlab_cp2k_codex_pack"
FIXTURES = ROOT / "tests" / "fixtures" / "cp2k"

from autosimlab.cp2k import Cp2kRestartService, Cp2kTaskRepository, PreparedStructure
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


def test_exact_resume_prefers_restart_and_wfn(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    restart = Cp2kRestartService(repo)
    payload = _load_case("aimd_nvt_gamma")
    task_id = str(payload["task_id"])
    context = build_render_context(repo.get_task_spec(task_id), _build_structure(payload), payload["parameters"])
    (tmp_path / "aimd_nvt_gamma.restart").write_text("restart\n", encoding="utf-8")
    (tmp_path / "aimd_nvt_gamma.wfn").write_text("wfn\n", encoding="utf-8")

    plan = restart.plan_resume(task_id, work_dir=tmp_path, context=context)
    resumed = restart.build_resume_context(task_id, base_context=context, work_dir=tmp_path)

    assert plan.can_resume is True
    assert plan.resume_mode == "exact_resume"
    assert plan.startup_capability == "resume_exact"
    assert plan.stitch_capability == "no_stitch"
    assert plan.selected_restart_file == "aimd_nvt_gamma.restart"
    assert plan.selected_wfn_file == "aimd_nvt_gamma.wfn"
    assert resumed["SCF_GUESS"] == "RESTART"
    assert "RESTART_FILE_NAME aimd_nvt_gamma.restart" in resumed["EXT_RESTART_BLOCK_OPTIONAL"]
    assert resumed["WFN_RESTART_LINE_OPTIONAL"] == "WFN_RESTART_FILE_NAME aimd_nvt_gamma.wfn"


def test_exact_resume_falls_back_to_warm_restart_when_restart_missing(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    restart = Cp2kRestartService(repo)
    payload = _load_case("geo_opt_periodic_gamma_ot")
    task_id = str(payload["task_id"])
    context = build_render_context(repo.get_task_spec(task_id), _build_structure(payload), payload["parameters"])
    (tmp_path / "geo_opt_periodic_gamma_ot.wfn").write_text("wfn\n", encoding="utf-8")
    (tmp_path / "geo_opt_periodic_gamma_ot-restart-history-1.restart").write_text("history-1\n", encoding="utf-8")

    plan = restart.plan_resume(task_id, work_dir=tmp_path, context=context)
    resumed = restart.build_resume_context(task_id, base_context=context, work_dir=tmp_path)

    assert plan.can_resume is True
    assert plan.resume_mode == "warm_restart_fallback"
    assert plan.selected_restart_file is None
    assert plan.candidate_restart_points == []
    assert resumed["SCF_GUESS"] == "RESTART"
    assert resumed["EXT_RESTART_BLOCK_OPTIONAL"] == ""
    assert resumed["WFN_RESTART_LINE_OPTIONAL"] == "WFN_RESTART_FILE_NAME geo_opt_periodic_gamma_ot.wfn"


def test_warm_restart_only_uses_primary_wfn(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    restart = Cp2kRestartService(repo)
    payload = _load_case("band_structure_kpath")
    task_id = str(payload["task_id"])
    context = build_render_context(repo.get_task_spec(task_id), _build_structure(payload), payload["parameters"])
    (tmp_path / "band_structure_kpath.wfn").write_text("wfn\n", encoding="utf-8")

    plan = restart.plan_resume(task_id, work_dir=tmp_path, context=context)
    resumed = restart.build_resume_context(task_id, base_context=context, work_dir=tmp_path)

    assert plan.can_resume is True
    assert plan.resume_mode == "warm_restart_only"
    assert plan.selected_wfn_file == "band_structure_kpath.wfn"
    assert resumed["EXT_RESTART_BLOCK_OPTIONAL"] == ""
    assert resumed["WFN_RESTART_LINE_OPTIONAL"] == "WFN_RESTART_FILE_NAME band_structure_kpath.wfn"


def test_rerun_only_allows_fresh_rerun_without_wfn(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    restart = Cp2kRestartService(repo)
    payload = _load_case("band_structure_kpath")
    context = build_render_context(repo.get_task_spec("vibrational_analysis_molecule"), _build_structure(payload), {
        "PROJECT": "vibrational_analysis_molecule",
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
        "COORD_BLOCK_FROM_CIF_OR_XYZ": "H 0 0 0",
        "KIND_BLOCKS": "&KIND H\n&END KIND",
    })

    plan = restart.plan_resume("vibrational_analysis_molecule", work_dir=tmp_path, context=context)
    resumed = restart.build_resume_context("vibrational_analysis_molecule", base_context=context, work_dir=tmp_path)

    assert plan.can_resume is True
    assert plan.resume_mode == "rerun_fresh"
    assert resumed["SCF_GUESS"] == "RESTART"


def test_exact_resume_with_continuity_files_enables_strict_stitch(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    restart = Cp2kRestartService(repo)
    payload = _load_case("aimd_nvt_gamma")
    task_id = str(payload["task_id"])
    context = build_render_context(repo.get_task_spec(task_id), _build_structure(payload), payload["parameters"])
    (tmp_path / "aimd_nvt_gamma.restart").write_text("restart\n", encoding="utf-8")
    (tmp_path / "aimd_nvt_gamma.wfn").write_text("wfn\n", encoding="utf-8")
    (tmp_path / "aimd_nvt_gamma.ener").write_text("# header\n", encoding="utf-8")
    (tmp_path / "aimd_nvt_gamma-pos.extxyz").write_text("1\ncomment\nH 0 0 0\n", encoding="utf-8")

    plan = restart.plan_resume(task_id, work_dir=tmp_path, context=context)

    assert plan.startup_capability == "resume_exact"
    assert plan.stitch_capability == "strict_stitch"
    assert plan.analysis_capability == "partial"
    assert plan.diagnostic_capability == "unavailable"


def test_manual_retry_selection_can_force_warm_restart(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    restart = Cp2kRestartService(repo)
    payload = _load_case("aimd_nvt_gamma")
    task_id = str(payload["task_id"])
    context = build_render_context(repo.get_task_spec(task_id), _build_structure(payload), payload["parameters"])
    (tmp_path / "aimd_nvt_gamma.restart").write_text("restart\n", encoding="utf-8")
    (tmp_path / "aimd_nvt_gamma.wfn").write_text("wfn\n", encoding="utf-8")

    plan = restart.plan_resume(
        task_id,
        work_dir=tmp_path,
        context=context,
        selection={"retry_action_type": "resume_warm", "selected_wfn_file": "aimd_nvt_gamma.wfn"},
    )

    assert plan.startup_capability == "resume_warm"
    assert plan.selected_restart_file is None
    assert plan.selected_wfn_file == "aimd_nvt_gamma.wfn"


def test_exact_resume_can_select_aimd_history_backup_by_step_without_wfn(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    restart = Cp2kRestartService(repo)
    payload = _load_case("aimd_nvt_gamma")
    task_id = str(payload["task_id"])
    context = build_render_context(repo.get_task_spec(task_id), _build_structure(payload), payload["parameters"])
    (tmp_path / "aimd_nvt_gamma.restart").write_text("restart\n", encoding="utf-8")
    (tmp_path / "aimd_nvt_gamma-restart-history-1.restart").write_text("history-1\n", encoding="utf-8")
    (tmp_path / "aimd_nvt_gamma-restart-history-2.restart").write_text("history-2\n", encoding="utf-8")
    (tmp_path / "aimd_nvt_gamma.wfn").write_text("wfn\n", encoding="utf-8")

    plan = restart.plan_resume(
        task_id,
        work_dir=tmp_path,
        context=context,
        selection={"retry_action_type": "resume_exact", "selected_resume_step": 1000, "selected_wfn_file": "aimd_nvt_gamma.wfn"},
    )
    resumed = restart.build_resume_context(
        task_id,
        base_context=context,
        work_dir=tmp_path,
        selection={"retry_action_type": "resume_exact", "selected_resume_step": 1000, "selected_wfn_file": "aimd_nvt_gamma.wfn"},
    )

    assert plan.startup_capability == "resume_exact"
    assert plan.selected_restart_file == "aimd_nvt_gamma-restart-history-2.restart"
    assert plan.selected_resume_step == 1000
    assert any(item["step"] == 1000 for item in plan.candidate_restart_points)
    assert plan.selected_wfn_file is None
    assert any("without WFN injection" in item for item in plan.notes)
    assert "RESTART_FILE_NAME aimd_nvt_gamma-restart-history-2.restart" in resumed["EXT_RESTART_BLOCK_OPTIONAL"]
    assert resumed["WFN_RESTART_LINE_OPTIONAL"] == ""
