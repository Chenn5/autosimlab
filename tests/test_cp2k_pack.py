from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

PACK_ROOT = ROOT / "autosimlab_cp2k_codex_pack"
FIXTURES = ROOT / "tests" / "fixtures" / "cp2k"

from autosimlab.cp2k.errors import Cp2kPackValidationError, TaskSpecNotFoundError
from autosimlab.cp2k.pack import load_cp2k_pack
from autosimlab.cp2k.repository import Cp2kTaskRepository


def _copy_pack(tmp_path: Path) -> Path:
    destination = tmp_path / "autosimlab_cp2k_codex_pack"
    shutil.copytree(PACK_ROOT, destination)
    return destination


def test_load_cp2k_pack_reads_catalogs_and_specs() -> None:
    pack = load_cp2k_pack(PACK_ROOT)

    assert pack.root == PACK_ROOT.resolve()
    assert pack.list_task_ids() == [
        "aimd_npt_i_gamma",
        "aimd_nve_gamma",
        "aimd_nvt_gamma",
        "band_structure_kpath",
        "cell_opt_crystal_kpoints",
        "geo_opt_crystal_kpoints",
        "geo_opt_periodic_gamma_ot",
        "geo_opt_slab_xy",
        "pdos_gamma_supercell",
        "sp_periodic_gamma_ot",
        "sp_periodic_kpoints_smearing",
        "vibrational_analysis_molecule",
    ]
    assert pack.task_catalog["aimd_nvt_gamma"].display_name == "AIMD NVT（Γ 点大胞）"
    assert pack.task_specs["band_structure_kpath"].restart.resume_level == "warm_restart_only"
    assert pack.task_specs["geo_opt_periodic_gamma_ot"].outputs.launcher_stdout == "{{PROJECT}}.out"
    assert pack.parser_catalog["cp2k_main_out"].kind == "text_log"
    assert pack.parser_catalog["cp2k_ener_table"].kind == "whitespace_table"
    assert pack.decision_rules.status_priority[0] == "FAILED"
    assert "task_id" in pack.task_spec_schema["required"]


def test_repository_returns_task_spec_and_rejects_unknown_ids() -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)

    spec = repo.get_task_spec("aimd_nvt_gamma")
    assert spec.task_id == "aimd_nvt_gamma"
    assert spec.source_path.name == "aimd_nvt_gamma.yaml"
    assert repo.get_template_path("aimd_nvt_gamma").name == "aimd_nvt_gamma.inp.j2"

    with pytest.raises(TaskSpecNotFoundError):
        repo.get_task_spec("does_not_exist")


def test_load_cp2k_pack_rejects_unknown_parser_reference(tmp_path: Path) -> None:
    pack_copy = _copy_pack(tmp_path)
    invalid_spec = (FIXTURES / "invalid_specs" / "aimd_nvt_gamma_unknown_parser.yaml").read_text(encoding="utf-8")
    (pack_copy / "task_specs" / "aimd_nvt_gamma.yaml").write_text(invalid_spec, encoding="utf-8")

    with pytest.raises(Cp2kPackValidationError) as excinfo:
        load_cp2k_pack(pack_copy)

    text = str(excinfo.value)
    assert "unknown_parser" in text
    assert "not_a_real_parser" in text


def test_load_cp2k_pack_rejects_missing_required_field(tmp_path: Path) -> None:
    pack_copy = _copy_pack(tmp_path)
    invalid_spec = (FIXTURES / "invalid_specs" / "band_structure_kpath_missing_confirmation.yaml").read_text(
        encoding="utf-8"
    )
    (pack_copy / "task_specs" / "band_structure_kpath.yaml").write_text(invalid_spec, encoding="utf-8")

    with pytest.raises(Cp2kPackValidationError) as excinfo:
        load_cp2k_pack(pack_copy)

    text = str(excinfo.value)
    assert "schema_validation_error" in text
    assert "required_human_confirmation" in text
