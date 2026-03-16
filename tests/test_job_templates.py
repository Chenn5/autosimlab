import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from autosimlab.job_templates import render_generated_script, supported_templates, template_defaults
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
    assert supported_templates("gengzi") == []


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
