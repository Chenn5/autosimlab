import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from autosimlab.scheduler import (
    QueueInfo,
    build_remote_probe_command,
    build_task_profile_recommendations,
    infer_scheduler,
    parse_snapshot,
)


def test_infer_scheduler_prefers_explicit_value() -> None:
    assert infer_scheduler("sbatch", "pbs") == "pbs"


def test_parse_pbs_snapshot_uses_queue_hints_when_nodes_are_missing() -> None:
    raw_output = "\n".join(
        [
            "__AUTOSIMLAB_SECTION__:QUEUES",
            json.dumps(
                {
                    "Queue": {
                        "cpuq": {
                            "queue_type": "Execution",
                            "enabled": True,
                            "started": True,
                            "state_count": "Queued:1 Running:2",
                        },
                        "gpuq": {
                            "queue_type": "Execution",
                            "enabled": True,
                            "started": True,
                            "state_count": "Queued:4 Running:1",
                            "resources_default": {"ngpus": 1},
                        },
                    }
                }
            ),
            "__AUTOSIMLAB_SECTION__:NODES",
            json.dumps({"nodes": {}}),
        ]
    )

    snapshot = parse_snapshot("clusterA", "pbs", raw_output)
    queues = {queue.name: queue for queue in snapshot.queues}

    assert queues["cpuq"].supports_cpu is True
    assert queues["cpuq"].supports_gpu is False
    assert queues["gpuq"].supports_gpu is True
    recommendations = {item.resource: item.queue for item in snapshot.recommendations}
    assert recommendations["gpu"] == "gpuq"


def test_pbs_remote_probe_command_falls_back_to_text_mode() -> None:
    command = build_remote_probe_command("pbs")
    assert "qstat -Qf -F json" in command
    assert "qstat -Qf" in command
    assert "pbsnodes -av -F json" in command
    assert "pbsnodes -a" in command


def test_parse_pbs_text_snapshot_groups_hosts_and_partial_usage() -> None:
    raw_output = "\n".join(
        [
            "__AUTOSIMLAB_SECTION__:QUEUES",
            "Queue: Sugon1",
            "    queue_type = Execution",
            "    total_jobs = 59",
            "    state_count = Transit:0 Queued:3 Held:0 Waiting:0 Running:56 Exiting:0 Complete:0",
            "    acl_hosts = node13,node2",
            "    enabled = True",
            "    started = True",
            "",
            "Queue: gpu",
            "    queue_type = Execution",
            "    total_jobs = 1",
            "    state_count = Transit:0 Queued:0 Held:0 Waiting:0 Running:1 Exiting:0 Complete:0",
            "    acl_hosts = node210,node212",
            "    enabled = True",
            "    started = True",
            "__AUTOSIMLAB_SECTION__:NODES",
            "node13",
            "     state = free",
            "     np = 64",
            "     jobs = 0/118576.node200,1/118576.node200,2/118576.node200",
            "     status = rectime=1773416143,state=free,ncpus=64",
            "",
            "node2",
            "     state = job-exclusive",
            "     np = 64",
            "     jobs = 0/120093.node200,1/120093.node200,2/120093.node200,3/120093.node200",
            "     status = rectime=1773416167,state=free,ncpus=64",
            "",
            "node210",
            "     state = free",
            "     np = 64",
            "     status = rectime=1773416143,state=free,ncpus=64",
            "     gpus = 1",
            "",
            "node212",
            "     state = free",
            "     np = 64",
            "     jobs = 0/120265.node200",
            "     status = rectime=1773416140,state=free,ncpus=64",
            "     gpus = 1",
        ]
    )

    snapshot = parse_snapshot("clusterA", "pbs", raw_output)
    queues = {queue.name: queue for queue in snapshot.queues}
    nodes = {node.name: node for node in snapshot.nodes}

    assert queues["Sugon1"].queued_jobs == 3
    assert queues["Sugon1"].running_jobs == 56
    assert queues["Sugon1"].total_nodes == 2
    assert queues["Sugon1"].mixed_nodes == 2
    assert queues["gpu"].gpu_nodes == 2
    assert queues["gpu"].idle_nodes == 1
    assert queues["gpu"].mixed_nodes == 1
    assert queues["gpu"].max_node_cpus == 64
    assert queues["gpu"].max_node_gpus == 1
    assert queues["gpu"].fullnode_total_nodes == 2
    assert queues["gpu"].fullnode_idle_nodes == 1
    assert queues["gpu"].fullnode_mixed_nodes == 1
    assert nodes["node13"].mixed is True
    assert nodes["node210"].idle is True
    recommendations = {item.resource: item.queue for item in snapshot.recommendations}
    assert recommendations["gpu"] == "gpu"


def test_parse_slurm_snapshot_groups_nodes_and_jobs() -> None:
    raw_output = "\n".join(
        [
            "__AUTOSIMLAB_SECTION__:PARTITIONS",
            "cpu*|up|infinite",
            "gpu|up|2-00:00:00",
            "__AUTOSIMLAB_SECTION__:NODES",
            "cpu01|cpu*|idle|64|(null)",
            "cpu02|cpu*|alloc|64|(null)",
            "gpu01|gpu|mix|128|gpu:a100:4",
            "gpu02|gpu|idle|128|gpu:a100:4",
            "__AUTOSIMLAB_SECTION__:JOBS",
            "cpu|RUNNING",
            "cpu|PENDING",
            "gpu|RUNNING",
            "gpu|PENDING",
            "gpu|PENDING",
        ]
    )

    snapshot = parse_snapshot("clusterB", "slurm", raw_output)
    queues = {queue.name: queue for queue in snapshot.queues}

    assert queues["cpu"].running_jobs == 1
    assert queues["cpu"].queued_jobs == 1
    assert queues["cpu"].cpu_only_nodes == 2
    assert queues["gpu"].gpu_nodes == 2
    assert queues["gpu"].idle_nodes == 1
    assert queues["gpu"].mixed_nodes == 1
    assert queues["gpu"].max_node_cpus == 128
    assert queues["gpu"].max_node_gpus == 4
    assert queues["gpu"].fullnode_total_nodes == 2
    assert queues["gpu"].fullnode_idle_nodes == 1
    assert queues["gpu"].fullnode_mixed_nodes == 1
    idle_nodes = [node.name for node in snapshot.nodes if node.idle]
    assert idle_nodes == ["cpu01", "gpu02"]
    recommendations = {item.resource: item.queue for item in snapshot.recommendations}
    assert recommendations["gpu"] == "gpu"


def test_cpu_fullnode_profile_ignores_smaller_idle_nodes_when_max_nodes_are_busy() -> None:
    queues = [
        QueueInfo(
            name="cpuq",
            state="up",
            queued_jobs=1,
            cpu_nodes=2,
            cpu_only_nodes=2,
            max_node_cpus=128,
            fullnode_total_nodes=1,
            supports_cpu=True,
        ),
        QueueInfo(
            name="gpuq",
            state="up",
            queued_jobs=2,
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
    ]

    items = build_task_profile_recommendations(
        queues,
        {"default": "any", "cp2k": "cpu_fullnode_flexible"},
    )
    recommendation = next(item for item in items if item.name == "cp2k")
    assert recommendation.recommended_now.queue == "gpuq"
    assert recommendation.recommended_ppn == 64


def test_cpu_fullnode_profile_uses_gpu_queue_only_as_fallback_when_all_are_full() -> None:
    queues = [
        QueueInfo(
            name="cpuq",
            state="up",
            queued_jobs=3,
            running_jobs=8,
            cpu_nodes=4,
            cpu_only_nodes=4,
            max_node_cpus=64,
            fullnode_total_nodes=4,
            supports_cpu=True,
        ),
        QueueInfo(
            name="gpuq",
            state="up",
            queued_jobs=1,
            running_jobs=2,
            cpu_nodes=2,
            gpu_nodes=2,
            hybrid_nodes=2,
            max_node_cpus=64,
            max_node_gpus=4,
            fullnode_total_nodes=2,
            supports_cpu=True,
            supports_gpu=True,
            supports_hybrid=True,
        ),
    ]

    items = build_task_profile_recommendations(
        queues,
        {"default": "any", "cp2k": "cpu_fullnode_flexible"},
    )
    recommendation = next(item for item in items if item.name == "cp2k")
    assert recommendation.recommended_now.queue == "cpuq"
    assert recommendation.fallback_when_full.queue == "cpuq"


def test_default_any_profile_prefers_shortest_pending_backlog_when_all_queues_are_full() -> None:
    queues = [
        QueueInfo(
            name="slowq",
            state="up",
            queued_jobs=6,
            running_jobs=10,
            total_nodes=8,
            supports_cpu=True,
        ),
        QueueInfo(
            name="fastq",
            state="up",
            queued_jobs=2,
            running_jobs=3,
            total_nodes=4,
            supports_cpu=True,
        ),
    ]

    items = build_task_profile_recommendations(
        queues,
        {"default": "any"},
    )
    recommendation = next(item for item in items if item.name == "default")
    assert recommendation.recommended_now.queue == "fastq"
    assert recommendation.fallback_when_full.queue == "fastq"
