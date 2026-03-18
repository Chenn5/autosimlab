import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from autosimlab import job_templates as job_templates_module
from autosimlab.job_templates import (
    TEMPLATE_SPECS,
    TemplateSpec,
    normalize_walltime_for_scheduler,
    normalize_generated_input_file,
    recommend_software_template,
    render_generated_script,
    supported_templates,
    template_defaults,
    template_gap_candidates,
    template_library_payload,
)
from autosimlab.models import Target
from autosimlab.scheduler import QueueInfo, QueueRecommendation, SchedulerSnapshot


def _snapshot() -> SchedulerSnapshot:
    return SchedulerSnapshot(
        target="zstu_grjin",
        scheduler="pbs",
        queues=[
            QueueInfo(
                name="gpu",
                state="up",
                time_limit="240:00:00",
                gpu_nodes=4,
                hybrid_nodes=4,
                max_node_cpus=64,
                max_node_gpus=4,
                fullnode_total_nodes=4,
                fullnode_idle_nodes=1,
                supports_cpu=True,
                supports_gpu=True,
                supports_hybrid=True,
            ),
            QueueInfo(
                name="sugon",
                state="up",
                time_limit="120:00:00",
                cpu_nodes=10,
                cpu_only_nodes=10,
                max_node_cpus=64,
                fullnode_total_nodes=10,
                fullnode_idle_nodes=2,
                supports_cpu=True,
            ),
        ],
        nodes=[],
        recommendations=[
            QueueRecommendation(resource="any", queue="sugon", reason="ok"),
            QueueRecommendation(resource="cpu", queue="sugon", reason="ok"),
            QueueRecommendation(resource="gpu", queue="gpu", reason="ok"),
            QueueRecommendation(resource="hybrid", queue="gpu", reason="ok"),
        ],
        fallbacks=[
            QueueRecommendation(resource="any", queue="sugon", reason="ok"),
            QueueRecommendation(resource="cpu", queue="sugon", reason="ok"),
            QueueRecommendation(resource="gpu", queue="gpu", reason="ok"),
            QueueRecommendation(resource="hybrid", queue="gpu", reason="ok"),
        ],
    )


def test_supported_templates_match_target_capabilities() -> None:
    assert supported_templates("zstu_grjin") == ["cp2k", "vasp"]
    assert supported_templates("zstu_zqjiang") == ["cp2k"]
    assert supported_templates("gengzi") == ["cp2k"]


def test_template_defaults_choose_queue_by_software_preference() -> None:
    target = Target(
        name="zstu_grjin",
        kind="hpc",
        vpn_profile="easyconnect",
        scheduler="pbs",
        submit_command="qsub",
        task_profiles={
            "default": "any",
            "cp2k": "cpu_fullnode_flexible",
            "vasp": "cpu_fullnode_flexible",
        },
    )
    defaults = {item["software"]: item for item in template_defaults(target, _snapshot())}
    assert defaults["cp2k"]["recommended_queue"] == "sugon"
    assert defaults["vasp"]["recommended_queue"] == "sugon"
    assert defaults["cp2k"]["recommended_walltime"] == "120:00:00"
    assert defaults["cp2k"]["recommended_ppn"] == 64


def test_recommend_software_template_prefers_complete_required_file_match(tmp_path: Path) -> None:
    for name in ("INCAR", "KPOINTS", "POSCAR", "POTCAR"):
        (tmp_path / name).write_text("test\n", encoding="utf-8")
    (tmp_path / "notes.inp").write_text("&GLOBAL\n", encoding="utf-8")
    recommendation = recommend_software_template("zstu_grjin", tmp_path)
    assert recommendation is not None
    assert recommendation["software"] == "vasp"


def test_recommend_software_template_detects_cp2k_from_inp_files(tmp_path: Path) -> None:
    nested = tmp_path / "nested"
    nested.mkdir()
    (nested / "md.inp").write_text("&GLOBAL\n", encoding="utf-8")
    recommendation = recommend_software_template("zstu_grjin", tmp_path)
    assert recommendation is not None
    assert recommendation["software"] == "cp2k"


def test_render_generated_cp2k_script_uses_selected_input() -> None:
    script_name, content = render_generated_script(
        "zstu_grjin",
        software="cp2k",
        job_name="aimd-sic",
        queue="gpu",
        ppn=64,
        walltime="24:00:00",
        input_file="SiC.inp",
    )
    assert script_name == "job.pbs"
    assert "#PBS -N aimd-sic" in content
    assert "#PBS -q gpu" in content
    assert 'INPUT_FILE="SiC.inp"' in content
    assert 'OUTPUT_FILE="SiC.out"' in content


def test_render_generated_cp2k_script_honors_output_override() -> None:
    _, content = render_generated_script(
        "zstu_grjin",
        software="cp2k",
        job_name="aimd-sic",
        queue="gpu",
        ppn=64,
        walltime="24:00:00",
        input_file="input.inp",
        output_file="project-name.out",
    )
    assert 'OUTPUT_FILE="project-name.out"' in content
    assert "cp2k.psmp -i $INPUT_FILE -o $OUTPUT_FILE" in content


def test_normalize_walltime_for_pbs_accepts_slurm_day_style() -> None:
    assert normalize_walltime_for_scheduler("pbs", "5-00:00:00") == "120:00:00"


def test_normalize_walltime_for_pbs_accepts_compact_duration_units() -> None:
    assert normalize_walltime_for_scheduler("pbs", "2d 6h 30m") == "54:30:00"


def test_render_generated_cp2k_script_normalizes_pbs_walltime() -> None:
    _, content = render_generated_script(
        "zstu_grjin",
        software="cp2k",
        job_name="aimd-sic",
        queue="gpu",
        ppn=64,
        walltime="5-00:00:00",
        input_file="SiC.inp",
    )
    assert "#PBS -l walltime=120:00:00" in content


def test_normalize_walltime_rejects_invalid_minutes() -> None:
    try:
        normalize_walltime_for_scheduler("pbs", "12:99:00")
    except RuntimeError as exc:
        assert "Invalid walltime" in str(exc)
    else:  # pragma: no cover - safety net
        raise AssertionError("expected invalid walltime to raise RuntimeError")


def test_normalize_generated_input_file_accepts_prefixed_folder_value(tmp_path: Path) -> None:
    nested = tmp_path / "nested"
    nested.mkdir()
    (nested / "md.inp").write_text("&GLOBAL\n", encoding="utf-8")
    assert normalize_generated_input_file(tmp_path, "cp2k_test/nested/md.inp") == "nested/md.inp"


def test_render_generated_cp2k_slurm_script_for_gengzi_uses_requested_module() -> None:
    script_name, content = render_generated_script(
        "gengzi",
        software="cp2k",
        job_name="aimd-sic",
        queue="cpu",
        ppn=64,
        walltime="24:00:00",
        input_file="SiC.inp",
    )
    assert script_name == "job.slurm"
    assert "#SBATCH --partition=cpu" in content
    assert "#SBATCH --ntasks-per-node=64" in content
    assert "module load CP2K/2024.3-intel" in content
    assert "export CP2K_DATA_DIR=/opt/gengzi/pub/softwares/CP2K/2024.3-intel/data" in content
    assert "mpirun -np ${SLURM_NTASKS:-1} cp2k.psmp -i $INPUT_FILE -o $OUTPUT_FILE" in content


def test_render_generated_vasp_script_targets_grjin_only() -> None:
    script_name, content = render_generated_script(
        "zstu_grjin",
        software="vasp",
        job_name="vasp-sic",
        queue="sugon",
        ppn=32,
        walltime="48:00:00",
        input_file=None,
    )
    assert script_name == "job.pbs"
    assert "vasp_std" in content
    assert "#PBS -l nodes=1:ppn=32" in content


def test_render_generated_vasp_script_uses_gamma_binary_for_gamma_only_kpoints(tmp_path: Path) -> None:
    (tmp_path / "KPOINTS").write_text("Gamma only\n0\nGamma\n1 1 1\n0 0 0\n", encoding="utf-8")
    script_name, content = render_generated_script(
        "zstu_grjin",
        software="vasp",
        job_name="vasp-gamma",
        queue="sugon",
        ppn=32,
        walltime="48:00:00",
        input_file=None,
        local_dir=tmp_path,
    )
    assert script_name == "job.pbs"
    assert "vasp_gam" in content


def test_render_generated_vasp_script_keeps_std_binary_for_non_gamma_mesh(tmp_path: Path) -> None:
    (tmp_path / "KPOINTS").write_text("Automatic mesh\n0\nGamma\n2 2 2\n0 0 0\n", encoding="utf-8")
    _, content = render_generated_script(
        "zstu_grjin",
        software="vasp",
        job_name="vasp-mesh",
        queue="sugon",
        ppn=32,
        walltime="48:00:00",
        input_file=None,
        local_dir=tmp_path,
    )
    assert "vasp_std" in content


def test_vasp_family_templates_share_gamma_binary_selection_helper(tmp_path: Path) -> None:
    original = dict(TEMPLATE_SPECS["zstu_grjin"])
    TEMPLATE_SPECS["zstu_grjin"]["vasp_std_like"] = TemplateSpec(
        software="vasp_std_like",
        scheduler="pbs",
        default_ppn=32,
        task_profile="vasp",
        required_files=("INCAR", "KPOINTS", "POSCAR", "POTCAR"),
        input_extensions=(),
        executable_label="vasp_std / vasp_gam",
        notes="test-only vasp family variant",
        software_family="vasp",
        default_executable_name="vasp_std",
        gamma_only_executable_name="vasp_gam",
    )
    try:
        (tmp_path / "KPOINTS").write_text("Gamma only\n0\nGamma\n1 1 1\n0 0 0\n", encoding="utf-8")
        _, content = render_generated_script(
            "zstu_grjin",
            software="vasp_std_like",
            job_name="vasp-family-gamma",
            queue="sugon",
            ppn=32,
            walltime="48:00:00",
            input_file=None,
            local_dir=tmp_path,
        )
        assert "vasp_gam" in content
    finally:
        job_templates_module.TEMPLATE_SPECS["zstu_grjin"] = original


def test_template_gap_candidates_follow_target_task_profiles() -> None:
    target = Target(
        name="gengzi",
        kind="hpc",
        vpn_profile="hillstone",
        scheduler="slurm",
        submit_command="sbatch",
        task_profiles={
            "default": "any",
            "cp2k": "cpu_fullnode_flexible",
            "gpumd": "gpu_fullnode",
        },
    )
    gaps = {item["software"]: item for item in template_gap_candidates(target)}
    assert set(gaps) == {"gpumd"}


def test_template_library_payload_includes_preview_and_gap_summary() -> None:
    grjin = Target(
        name="zstu_grjin",
        kind="hpc",
        vpn_profile="easyconnect",
        scheduler="pbs",
        submit_command="qsub",
        task_profiles={
            "default": "any",
            "cp2k": "cpu_fullnode_flexible",
            "vasp": "cpu_fullnode_flexible",
            "lammps": "cpu_fullnode_flexible",
        },
    )
    gengzi = Target(
        name="gengzi",
        kind="hpc",
        vpn_profile="hillstone",
        scheduler="slurm",
        submit_command="sbatch",
        task_profiles={
            "default": "any",
            "cp2k": "cpu_fullnode_flexible",
            "gpumd": "gpu_fullnode",
        },
    )
    payload = template_library_payload(
        [grjin, gengzi],
        selected_target_name="zstu_grjin",
        selected_snapshot=_snapshot(),
    )
    assert payload["summary"]["configured_templates"] == 3
    assert payload["summary"]["missing_candidates"] == 2
    current = payload["current_target"]
    assert current["configured_count"] == 2
    assert current["missing_count"] == 1
    configured = {item["software"]: item for item in current["configured"]}
    assert configured["cp2k"]["preview"]["script_name"] == "job.pbs"
    assert 'INPUT_FILE="main.inp"' in configured["cp2k"]["preview"]["content"]


def test_template_library_payload_previews_gengzi_cp2k_as_slurm() -> None:
    gengzi = Target(
        name="gengzi",
        kind="hpc",
        vpn_profile="hillstone",
        scheduler="slurm",
        submit_command="sbatch",
        task_profiles={
            "default": "any",
            "cp2k": "cpu_fullnode_flexible",
            "gpumd": "gpu_fullnode",
        },
    )
    slurm_snapshot = SchedulerSnapshot(
        target="gengzi",
        scheduler="slurm",
        queues=[
            QueueInfo(
                name="cpu",
                state="up",
                cpu_nodes=4,
                cpu_only_nodes=4,
                max_node_cpus=64,
                fullnode_total_nodes=4,
                fullnode_idle_nodes=2,
                supports_cpu=True,
            ),
        ],
        nodes=[],
        recommendations=[QueueRecommendation(resource="any", queue="cpu", reason="ok"), QueueRecommendation(resource="cpu", queue="cpu", reason="ok")],
        fallbacks=[QueueRecommendation(resource="any", queue="cpu", reason="ok"), QueueRecommendation(resource="cpu", queue="cpu", reason="ok")],
    )
    payload = template_library_payload(
        [gengzi],
        selected_target_name="gengzi",
        selected_snapshot=slurm_snapshot,
    )
    current = payload["current_target"]
    assert current["configured_count"] == 1
    assert current["missing_count"] == 1
    preview = current["configured"][0]["preview"]
    assert preview["script_name"] == "job.slurm"
    assert "module load CP2K/2024.3-intel" in preview["content"]
