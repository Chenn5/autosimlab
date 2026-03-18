from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

PACK_ROOT = ROOT.parent / "autosimlab_cp2k_codex_pack"
FIXTURES = ROOT / "tests" / "fixtures" / "cp2k"

from autosimlab.cp2k import Cp2kLaunchService, Cp2kTaskRepository, PreparedStructure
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


def test_prepare_run_dir_writes_rendered_input_context_and_launcher(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    launch = Cp2kLaunchService(repo)
    payload = _load_case("aimd_nvt_gamma")
    task_id = str(payload["task_id"])
    context = build_render_context(
        repo.get_task_spec(task_id),
        _build_structure(payload),
        payload["parameters"],
        restart=None,
    )

    layout = launch.prepare_run_dir(
        task_id,
        context,
        run_dir=tmp_path / "run",
        cp2k_executable="cp2k.popt",
    )

    assert layout.project == "aimd_nvt_gamma"
    assert layout.input_file_name == "input.inp"
    assert layout.main_output_file_name == "aimd_nvt_gamma.out"
    assert layout.input_file_path.exists()
    assert layout.context_path.exists()
    assert layout.task_spec_snapshot_path.exists()
    assert layout.launcher_script_name == "run.sh"
    assert layout.launcher_script_path.exists()
    assert layout.launcher_script_path.read_text(encoding="utf-8").strip().endswith('-o "$OUTPUT_FILE"')

    rendered_input = layout.input_file_path.read_text(encoding="utf-8")
    assert "PROJECT aimd_nvt_gamma" in rendered_input

    context_payload = json.loads(layout.context_path.read_text(encoding="utf-8"))
    assert context_payload["PROJECT"] == "aimd_nvt_gamma"
    assert context_payload["SCF_GUESS"] == "ATOMIC"
    assert json.loads(layout.task_spec_snapshot_path.read_text(encoding="utf-8"))["task_id"] == task_id


def test_prepare_run_dir_remote_launcher_uses_o_output_contract(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    launch = Cp2kLaunchService(repo)
    payload = _load_case("geo_opt_periodic_gamma_ot")
    task_id = str(payload["task_id"])
    context = build_render_context(
        repo.get_task_spec(task_id),
        _build_structure(payload),
        payload["parameters"],
        restart=None,
    )

    layout = launch.prepare_run_dir(
        task_id,
        context,
        run_dir=tmp_path / "remote-run",
        target_name="zstu_grjin",
        job_name="geo-opt",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    content = layout.launcher_script_path.read_text(encoding="utf-8")
    assert layout.launcher_script_name == "job.pbs"
    assert "cp2k.psmp -i $INPUT_FILE -o $OUTPUT_FILE" in content
    assert 'OUTPUT_FILE="geo_opt_periodic_gamma_ot.out"' in content
    assert "-o $OUTPUT_FILE" in content
    assert layout.submit_dir.joinpath("input.inp").exists()
