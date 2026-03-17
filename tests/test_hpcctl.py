import io
import sys
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from autosimlab.hpcctl import _print_preflight, _print_resources, build_parser
from autosimlab.models import EnsureResult
from autosimlab.scheduler import NodeInfo, QueueInfo, QueueRecommendation, SchedulerSnapshot


def test_print_resources_shows_sections_and_recommendations() -> None:
    snapshot = SchedulerSnapshot(
        target="clusterA",
        scheduler="pbs",
        queues=[
            QueueInfo(
                name="cpuq",
                state="up",
                running_jobs=2,
                queued_jobs=3,
                total_nodes=2,
                idle_nodes=1,
                busy_nodes=1,
                cpu_nodes=2,
                cpu_only_nodes=2,
                supports_cpu=True,
            ),
            QueueInfo(
                name="gpuq",
                state="up",
                running_jobs=4,
                queued_jobs=5,
                total_nodes=2,
                idle_nodes=1,
                gpu_nodes=2,
                hybrid_nodes=2,
                supports_cpu=True,
                supports_gpu=True,
                supports_hybrid=True,
            ),
        ],
        nodes=[
            NodeInfo(name="cpu01", queues=["cpuq"], state="idle", cpus_total=32, idle=True, available=True),
            NodeInfo(name="cpu02", queues=["cpuq"], state="alloc", cpus_total=32, available=True),
            NodeInfo(name="gpu01", queues=["gpuq"], state="mix", cpus_total=64, gpus_total=4, mixed=True, available=True),
            NodeInfo(name="gpu02", queues=["gpuq"], state="idle", cpus_total=64, gpus_total=4, idle=True, available=True),
        ],
        recommendations=[
            QueueRecommendation(resource="cpu", queue="cpuq", reason="1 node group(s) available now (idle + mixed)"),
            QueueRecommendation(resource="gpu", queue="gpuq", reason="2 node group(s) available now (idle + mixed)"),
        ],
        fallbacks=[
            QueueRecommendation(resource="cpu", queue="cpuq", reason="All matching queues look busy; this queue currently has the shortest pending backlog"),
            QueueRecommendation(resource="gpu", queue="gpuq", reason="All matching queues look busy; this queue currently has the shortest pending backlog"),
        ],
    )

    output = io.StringIO()
    with redirect_stdout(output):
        _print_resources(snapshot)

    rendered = output.getvalue()
    assert "Overview" in rendered
    assert "Node Views" in rendered
    assert "Queue Details" in rendered
    assert "Best Queue Right Now" in rendered
    assert "If All Matching Queues Are Full" in rendered
    assert "cpu-only nodes" in rendered
    assert "gpu nodes" in rendered
    assert "cpu+gpu nodes" in rendered
    assert "idle nodes" in rendered
    assert "cpuq [CPU-only]" in rendered
    assert "gpuq [CPU+GPU]" in rendered


def test_print_resources_shows_task_profiles_when_configured() -> None:
    snapshot = SchedulerSnapshot(
        target="clusterA",
        scheduler="pbs",
        queues=[
            QueueInfo(
                name="cpuq",
                state="up",
                queued_jobs=1,
                cpu_nodes=2,
                cpu_only_nodes=2,
                max_node_cpus=64,
                fullnode_total_nodes=2,
                fullnode_idle_nodes=1,
                supports_cpu=True,
            ),
            QueueInfo(
                name="gpuq",
                state="up",
                queued_jobs=3,
                cpu_nodes=2,
                gpu_nodes=2,
                hybrid_nodes=2,
                max_node_cpus=64,
                max_node_gpus=4,
                fullnode_total_nodes=2,
                fullnode_idle_nodes=1,
                supports_cpu=True,
                supports_gpu=True,
                supports_hybrid=True,
            ),
        ],
        nodes=[],
        recommendations=[],
        fallbacks=[],
    )

    output = io.StringIO()
    with redirect_stdout(output):
        _print_resources(snapshot, {"default": "any", "cp2k": "cpu_fullnode_flexible", "gpumd": "gpu_fullnode"})

    rendered = output.getvalue()
    assert "Configured Task Profiles" in rendered
    assert "cp2k" in rendered
    assert "gpumd" in rendered
    assert "ppn=64" in rendered


def test_print_preflight_shows_focus_and_dashboard_url() -> None:
    results = {
        "gengzi": EnsureResult(ok=True, target="gengzi", profile="hillstone", actions=["ok"]),
        "zstu_grjin": EnsureResult(
            ok=False,
            target="zstu_grjin",
            profile="easyconnect",
            actions=["blocked"],
            message="VPN unavailable",
        ),
    }
    output = io.StringIO()
    with redirect_stdout(output):
        _print_preflight(results, focus_target="gengzi", dashboard_url="http://127.0.0.1:8787/?target=gengzi")

    rendered = output.getvalue()
    assert "Submit Preflight" in rendered
    assert "Focus target: gengzi" in rendered
    assert "gengzi: ok" in rendered
    assert "zstu_grjin: blocked" in rendered
    assert "Dashboard: http://127.0.0.1:8787/?target=gengzi" in rendered


def test_parser_accepts_prepare_submit_command() -> None:
    parser = build_parser()
    args = parser.parse_args(["prepare-submit", "gengzi", "--open"])
    assert args.command == "prepare-submit"
    assert args.target == "gengzi"
    assert args.open is True


def test_parser_accepts_dashboard_session_command() -> None:
    parser = build_parser()
    args = parser.parse_args(
        [
            "dashboard-session",
            "--open",
            "--focus-target",
            "gengzi",
            "--close-vpn-on-exit",
            "--close-vpn-on-idle",
            "--keep-running-on-idle",
        ]
    )
    assert args.command == "dashboard-session"
    assert args.focus_target == "gengzi"
    assert args.close_vpn_on_exit is True
    assert args.close_vpn_on_idle is True
    assert args.keep_running_on_idle is True
    assert args.open is True
    assert args.port == 8787
