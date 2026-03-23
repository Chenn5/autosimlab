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
                "H 0.0 0.0 0.3",
                "1",
                "step 2",
                "H 0.0 0.0 0.1",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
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


def _write_band_run(work_dir: Path) -> None:
    project = "band_structure_kpath"
    (work_dir / f"{project}.out").write_text("SCF run converged\nPROGRAM ENDED AT\n", encoding="utf-8")
    (work_dir / f"{project}.bs").write_text("band data\n", encoding="utf-8")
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
