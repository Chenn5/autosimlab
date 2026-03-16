from __future__ import annotations

import json
import re
import shlex
from dataclasses import dataclass
from typing import Any


SECTION_PREFIX = "__AUTOSIMLAB_SECTION__:"


@dataclass
class QueueInfo:
    name: str
    state: str
    availability: str | None = None
    time_limit: str | None = None
    total_jobs: int = 0
    running_jobs: int = 0
    queued_jobs: int = 0
    total_nodes: int = 0
    idle_nodes: int = 0
    mixed_nodes: int = 0
    busy_nodes: int = 0
    cpu_nodes: int = 0
    cpu_only_nodes: int = 0
    gpu_nodes: int = 0
    hybrid_nodes: int = 0
    max_node_cpus: int = 0
    max_node_gpus: int = 0
    fullnode_total_nodes: int = 0
    fullnode_idle_nodes: int = 0
    fullnode_mixed_nodes: int = 0
    fullnode_busy_nodes: int = 0
    supports_cpu: bool = False
    supports_gpu: bool = False
    supports_hybrid: bool = False


@dataclass
class NodeInfo:
    name: str
    queues: list[str]
    state: str
    cpus_total: int = 0
    cpus_allocated: int = 0
    gpus_total: int = 0
    gpus_allocated: int = 0
    idle: bool = False
    mixed: bool = False
    available: bool = False


@dataclass
class QueueRecommendation:
    resource: str
    queue: str | None
    reason: str
    idle_nodes: int = 0
    queued_jobs: int = 0


@dataclass
class TaskProfileRecommendation:
    name: str
    policy: str
    recommended_now: QueueRecommendation
    fallback_when_full: QueueRecommendation
    recommended_ppn: int | None = None


@dataclass
class SchedulerSnapshot:
    target: str
    scheduler: str
    queues: list[QueueInfo]
    nodes: list[NodeInfo]
    recommendations: list[QueueRecommendation]
    fallbacks: list[QueueRecommendation]


def infer_scheduler(submit_command: str | None, scheduler: str | None = None) -> str:
    if scheduler:
        return scheduler.lower()
    command = (submit_command or "").strip().lower()
    if command in {"sbatch", "srun", "salloc"}:
        return "slurm"
    if command in {"qsub", "pbs"}:
        return "pbs"
    raise RuntimeError("Could not infer scheduler type; set targets.<name>.scheduler in config/net/targets.yaml")


def build_remote_probe_command(scheduler: str) -> str:
    scheduler = scheduler.lower()
    if scheduler == "pbs":
        script = "\n".join(
            [
                "set -euo pipefail",
                f"printf '%s\\n' {shlex.quote(SECTION_PREFIX + 'QUEUES')}",
                "if queues_json=\"$(qstat -Qf -F json 2>/dev/null)\"; then",
                "  printf '%s\\n' \"$queues_json\"",
                "else",
                "  qstat -Qf",
                "fi",
                f"printf '\\n%s\\n' {shlex.quote(SECTION_PREFIX + 'NODES')}",
                "if nodes_json=\"$(pbsnodes -av -F json 2>/dev/null)\"; then",
                "  printf '%s\\n' \"$nodes_json\"",
                "else",
                "  pbsnodes -a",
                "fi",
            ]
        )
        return f"/bin/bash -lc {shlex.quote(script)}"

    if scheduler == "slurm":
        script = "\n".join(
            [
                "set -euo pipefail",
                f"printf '%s\\n' {shlex.quote(SECTION_PREFIX + 'PARTITIONS')}",
                "sinfo -h -o '%P|%a|%l'",
                f"printf '\\n%s\\n' {shlex.quote(SECTION_PREFIX + 'NODES')}",
                "sinfo -N -h -e -o '%N|%P|%t|%c|%G'",
                f"printf '\\n%s\\n' {shlex.quote(SECTION_PREFIX + 'JOBS')}",
                "squeue -h -t pending,running -o '%P|%T'",
            ]
        )
        return f"/bin/bash -lc {shlex.quote(script)}"

    raise RuntimeError(f"Unsupported scheduler: {scheduler}")


def parse_snapshot(target: str, scheduler: str, raw_output: str) -> SchedulerSnapshot:
    scheduler = scheduler.lower()
    sections = _split_sections(raw_output)
    if scheduler == "pbs":
        queues, nodes = _parse_pbs(sections)
    elif scheduler == "slurm":
        queues, nodes = _parse_slurm(sections)
    else:
        raise RuntimeError(f"Unsupported scheduler: {scheduler}")
    recommendations = _build_recommendations(queues)
    fallbacks = _build_fallbacks(queues)
    return SchedulerSnapshot(
        target=target,
        scheduler=scheduler,
        queues=sorted(queues, key=lambda item: item.name),
        nodes=sorted(nodes, key=lambda item: item.name),
        recommendations=recommendations,
        fallbacks=fallbacks,
    )


def _split_sections(raw_output: str) -> dict[str, str]:
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for line in raw_output.splitlines():
        if line.startswith(SECTION_PREFIX):
            current = line[len(SECTION_PREFIX) :].strip().upper()
            sections[current] = []
            continue
        if current is not None:
            sections[current].append(line)
    return {name: "\n".join(lines).strip() for name, lines in sections.items()}


def _parse_pbs(sections: dict[str, str]) -> tuple[list[QueueInfo], list[NodeInfo]]:
    if "QUEUES" not in sections or "NODES" not in sections:
        raise RuntimeError("PBS probe output is missing QUEUES or NODES sections")

    raw_queues = _pbs_queue_records(sections["QUEUES"])
    raw_nodes = _pbs_node_records(sections["NODES"], raw_queues)

    queues: dict[str, QueueInfo] = {}
    queue_hints: dict[str, tuple[bool, bool]] = {}
    for name, attrs in raw_queues.items():
        counts = _parse_pbs_state_count(str(_lookup(attrs, "state_count") or ""))
        running_jobs = counts.get("Running", 0) + counts.get("Begun", 0) + counts.get("Exiting", 0)
        queued_jobs = (
            counts.get("Queued", 0)
            + counts.get("Held", 0)
            + counts.get("Waiting", 0)
            + counts.get("Transit", 0)
        )
        total_jobs = sum(counts.values()) or _int_value(_lookup(attrs, "total_jobs"))
        supports_cpu = _pbs_queue_supports_cpu(attrs)
        supports_gpu = _pbs_queue_supports_gpu(attrs) or bool(re.search(r"gpu", name, flags=re.IGNORECASE))
        queue_hints[name] = (supports_cpu, supports_gpu)
        queues[name] = QueueInfo(
            name=name,
            state=_pbs_queue_state(attrs),
            total_jobs=total_jobs,
            running_jobs=running_jobs,
            queued_jobs=queued_jobs,
            supports_cpu=supports_cpu,
            supports_gpu=supports_gpu,
            supports_hybrid=supports_cpu and supports_gpu,
        )

    nodes: list[NodeInfo] = []
    for name, attrs in raw_nodes.items():
        available_resources = _resource_group(attrs, "resources_available")
        assigned_resources = _resource_group(attrs, "resources_assigned")
        cpus_total = _int_value(available_resources.get("ncpus"))
        cpus_allocated = _int_value(assigned_resources.get("ncpus"))
        gpus_total = _extract_gpu_count(available_resources)
        gpus_allocated = _extract_gpu_count(assigned_resources)
        queue_names = _pbs_node_queues(attrs)
        if not queue_names and len(queues) == 1:
            queue_names = [next(iter(queues))]
        state = str(_lookup(attrs, "state") or "unknown")
        node = NodeInfo(
            name=name,
            queues=queue_names,
            state=state,
            cpus_total=cpus_total,
            cpus_allocated=cpus_allocated,
            gpus_total=gpus_total,
            gpus_allocated=gpus_allocated,
            idle=_pbs_state_idle(state, cpus_allocated=cpus_allocated, gpus_allocated=gpus_allocated),
            mixed=_pbs_state_mixed(state, cpus_total, cpus_allocated, gpus_total, gpus_allocated),
            available=_pbs_state_available(state),
        )
        nodes.append(node)

    _apply_queue_node_stats(queues, nodes)
    for name, queue in queues.items():
        hinted_cpu, hinted_gpu = queue_hints.get(name, (False, False))
        queue.supports_cpu = queue.supports_cpu or queue.cpu_nodes > 0 or hinted_cpu
        queue.supports_gpu = queue.supports_gpu or hinted_gpu or (
            queue.gpu_nodes > 0 and queue.cpu_only_nodes == 0
        )
        queue.supports_hybrid = queue.supports_hybrid or (queue.supports_cpu and queue.supports_gpu)

    return list(queues.values()), nodes


def _parse_slurm(sections: dict[str, str]) -> tuple[list[QueueInfo], list[NodeInfo]]:
    if "PARTITIONS" not in sections or "NODES" not in sections or "JOBS" not in sections:
        raise RuntimeError("Slurm probe output is missing PARTITIONS, NODES, or JOBS sections")

    queues: dict[str, QueueInfo] = {}

    for raw_line in sections["PARTITIONS"].splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parts = line.split("|", 2)
        if len(parts) != 3:
            continue
        partition, availability, time_limit = parts
        name = _normalize_slurm_partition_name(partition)
        if not name:
            continue
        queue = queues.setdefault(name, QueueInfo(name=name, state=availability, availability=availability))
        queue.availability = availability
        queue.time_limit = time_limit
        queue.state = availability

    nodes: list[NodeInfo] = []
    for raw_line in sections["NODES"].splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parts = line.split("|", 4)
        if len(parts) != 5:
            continue
        name, partitions, state, cpus, gres = parts
        queue_names = _split_slurm_partitions(partitions)
        node = NodeInfo(
            name=name,
            queues=queue_names,
            state=state,
            cpus_total=_int_value(cpus),
            gpus_total=_extract_gpu_count(gres),
            idle=_normalize_slurm_state(state) == "idle",
            mixed=_normalize_slurm_state(state) == "mix",
            available=_slurm_state_available(state),
        )
        nodes.append(node)
        for queue_name in queue_names:
            queue = queues.setdefault(queue_name, QueueInfo(name=queue_name, state="unknown"))
            if node.cpus_total > 0:
                queue.supports_cpu = True
            if node.gpus_total > 0:
                queue.supports_gpu = True

    _apply_queue_node_stats(queues, nodes)

    for raw_line in sections["JOBS"].splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parts = line.split("|", 1)
        if len(parts) != 2:
            continue
        partition, state = parts
        name = _normalize_slurm_partition_name(partition)
        if not name:
            continue
        queue = queues.setdefault(name, QueueInfo(name=name, state="unknown"))
        queue.total_jobs += 1
        if state.upper().startswith("RUNNING"):
            queue.running_jobs += 1
        else:
            queue.queued_jobs += 1

    for queue in queues.values():
        queue.supports_cpu = queue.supports_cpu or queue.cpu_nodes > 0
        queue.supports_gpu = queue.supports_gpu or queue.gpu_nodes > 0
        queue.supports_hybrid = queue.supports_cpu and queue.supports_gpu

    return list(queues.values()), nodes


def _build_recommendations(queues: list[QueueInfo]) -> list[QueueRecommendation]:
    return [
        _recommend_queue("any", queues),
        _recommend_queue("cpu", queues),
        _recommend_queue("gpu", queues),
        _recommend_queue("hybrid", queues),
    ]


def _build_fallbacks(queues: list[QueueInfo]) -> list[QueueRecommendation]:
    return [
        _fallback_queue("any", queues),
        _fallback_queue("cpu", queues),
        _fallback_queue("gpu", queues),
        _fallback_queue("hybrid", queues),
    ]


def build_task_profile_recommendations(
    queues: list[QueueInfo],
    task_profiles: dict[str, str],
) -> list[TaskProfileRecommendation]:
    return [
        task_profile_recommendation(queues, task_profiles, name)
        for name in task_profiles
    ]


def task_profile_recommendation(
    queues: list[QueueInfo],
    task_profiles: dict[str, str],
    profile_name: str,
) -> TaskProfileRecommendation:
    policy = task_profiles.get(profile_name, task_profiles.get("default", "any"))
    recommended_now: QueueRecommendation
    fallback_when_full: QueueRecommendation
    if policy == "cpu_fullnode_flexible":
        recommended_now = _recommend_cpu_fullnode_flexible(queues)
        fallback_when_full = _fallback_cpu_fullnode_flexible(queues)
    elif policy == "gpu_fullnode":
        recommended_now = _recommend_fullnode("gpu", queues)
        fallback_when_full = _fallback_fullnode("gpu", queues)
    elif policy == "hybrid_fullnode":
        recommended_now = _recommend_fullnode("hybrid", queues)
        fallback_when_full = _fallback_fullnode("hybrid", queues)
    else:
        recommended_now = _recommend_queue("any", queues)
        fallback_when_full = _fallback_queue("any", queues)
    return TaskProfileRecommendation(
        name=profile_name,
        policy=policy,
        recommended_now=recommended_now,
        fallback_when_full=fallback_when_full,
        recommended_ppn=_queue_recommended_ppn(queues, recommended_now.queue),
    )


def _recommend_queue(resource: str, queues: list[QueueInfo]) -> QueueRecommendation:
    matches = _matching_queues(resource, queues)
    if not matches:
        return QueueRecommendation(resource=resource, queue=None, reason="No matching queues were detected")

    available_matches = [queue for queue in matches if _available_node_count(queue) > 0]
    if available_matches:
        best = sorted(
            available_matches,
            key=lambda queue: (
                -_available_node_count(queue),
                -queue.idle_nodes,
                -queue.total_nodes,
                queue.queued_jobs,
                queue.name,
            ),
        )[0]
        reason = f"{_available_node_count(best)} node group(s) available now (idle + mixed)"
        return QueueRecommendation(
            resource=resource,
            queue=best.name,
            reason=reason,
            idle_nodes=best.idle_nodes,
            queued_jobs=best.queued_jobs,
        )

    return _fallback_queue(resource, queues)


def _fallback_queue(resource: str, queues: list[QueueInfo]) -> QueueRecommendation:
    matches = _matching_queues(resource, queues)
    if not matches:
        return QueueRecommendation(resource=resource, queue=None, reason="No matching queues were detected")

    best = sorted(
        matches,
        key=lambda queue: (queue.queued_jobs, -queue.total_nodes, queue.running_jobs, queue.name),
    )[0]
    reason = "All matching queues look busy; this queue currently has the shortest pending backlog"
    return QueueRecommendation(
        resource=resource,
        queue=best.name,
        reason=reason,
        idle_nodes=best.idle_nodes,
        queued_jobs=best.queued_jobs,
    )


def _matching_queues(resource: str, queues: list[QueueInfo]) -> list[QueueInfo]:
    if resource == "gpu":
        return [queue for queue in queues if queue.supports_gpu]
    if resource == "hybrid":
        return [queue for queue in queues if queue.supports_hybrid]
    if resource == "cpu":
        cpu_only = [queue for queue in queues if queue.cpu_only_nodes > 0]
        return cpu_only or [queue for queue in queues if queue.supports_cpu]
    return list(queues)


def _available_node_count(queue: QueueInfo) -> int:
    return queue.idle_nodes + queue.mixed_nodes


def _apply_queue_node_stats(queues: dict[str, QueueInfo], nodes: list[NodeInfo]) -> None:
    for node in nodes:
        for queue_name in node.queues:
            queue = queues.setdefault(queue_name, QueueInfo(name=queue_name, state="unknown"))
            queue.total_nodes += 1
            if node.idle:
                queue.idle_nodes += 1
            elif node.mixed:
                queue.mixed_nodes += 1
            elif node.available:
                queue.busy_nodes += 1
            if node.cpus_total > 0:
                queue.cpu_nodes += 1
            if node.cpus_total > 0 and node.gpus_total == 0:
                queue.cpu_only_nodes += 1
            if node.gpus_total > 0:
                queue.gpu_nodes += 1
            if node.cpus_total > 0 and node.gpus_total > 0:
                queue.hybrid_nodes += 1
            queue.max_node_cpus = max(queue.max_node_cpus, node.cpus_total)
            queue.max_node_gpus = max(queue.max_node_gpus, node.gpus_total)
    for node in nodes:
        for queue_name in node.queues:
            queue = queues.setdefault(queue_name, QueueInfo(name=queue_name, state="unknown"))
            if not _is_fullnode_member(queue, node):
                continue
            queue.fullnode_total_nodes += 1
            if node.idle:
                queue.fullnode_idle_nodes += 1
            elif node.mixed:
                queue.fullnode_mixed_nodes += 1
            elif node.available:
                queue.fullnode_busy_nodes += 1


def _recommend_cpu_fullnode_flexible(queues: list[QueueInfo]) -> QueueRecommendation:
    matches = [queue for queue in queues if queue.supports_cpu]
    if not matches:
        return QueueRecommendation(
            resource="cpu_fullnode_flexible",
            queue=None,
            reason="No matching queues were detected",
        )
    available_matches = [queue for queue in matches if _fullnode_available_count(queue) > 0]
    if available_matches:
        best = sorted(
            available_matches,
            key=lambda queue: (
                -_fullnode_available_count(queue),
                -queue.fullnode_idle_nodes,
                -queue.fullnode_total_nodes,
                queue.queued_jobs,
                queue.name,
            ),
        )[0]
        return QueueRecommendation(
            resource="cpu_fullnode_flexible",
            queue=best.name,
            reason=f"{_fullnode_available_count(best)} node group(s) available now (idle + mixed)",
            idle_nodes=best.fullnode_idle_nodes,
            queued_jobs=best.queued_jobs,
        )
    return _fallback_cpu_fullnode_flexible(queues)


def _fallback_cpu_fullnode_flexible(queues: list[QueueInfo]) -> QueueRecommendation:
    matches = _cpu_fullnode_fallback_queues(queues)
    if not matches:
        return QueueRecommendation(
            resource="cpu_fullnode_flexible",
            queue=None,
            reason="No matching queues were detected",
        )
    best = sorted(
        matches,
        key=lambda queue: (
            queue.queued_jobs,
            -queue.fullnode_total_nodes,
            queue.running_jobs,
            queue.name,
        ),
    )[0]
    return QueueRecommendation(
        resource="cpu_fullnode_flexible",
        queue=best.name,
        reason="All matching queues look busy; this queue currently has the shortest pending backlog",
        idle_nodes=best.fullnode_idle_nodes,
        queued_jobs=best.queued_jobs,
    )


def _recommend_fullnode(resource: str, queues: list[QueueInfo]) -> QueueRecommendation:
    matches = _matching_queues(resource, queues)
    if not matches:
        return QueueRecommendation(resource=resource, queue=None, reason="No matching queues were detected")
    available_matches = [queue for queue in matches if _fullnode_available_count(queue) > 0]
    if available_matches:
        best = sorted(
            available_matches,
            key=lambda queue: (
                -_fullnode_available_count(queue),
                -queue.fullnode_idle_nodes,
                -queue.fullnode_total_nodes,
                queue.queued_jobs,
                queue.name,
            ),
        )[0]
        return QueueRecommendation(
            resource=resource,
            queue=best.name,
            reason=f"{_fullnode_available_count(best)} node group(s) available now (idle + mixed)",
            idle_nodes=best.fullnode_idle_nodes,
            queued_jobs=best.queued_jobs,
        )
    return _fallback_fullnode(resource, queues)


def _fallback_fullnode(resource: str, queues: list[QueueInfo]) -> QueueRecommendation:
    matches = _matching_queues(resource, queues)
    if not matches:
        return QueueRecommendation(resource=resource, queue=None, reason="No matching queues were detected")
    best = sorted(
        matches,
        key=lambda queue: (
            queue.queued_jobs,
            -queue.fullnode_total_nodes,
            queue.running_jobs,
            queue.name,
        ),
    )[0]
    return QueueRecommendation(
        resource=resource,
        queue=best.name,
        reason="All matching queues look busy; this queue currently has the shortest pending backlog",
        idle_nodes=best.fullnode_idle_nodes,
        queued_jobs=best.queued_jobs,
    )


def _cpu_fullnode_fallback_queues(queues: list[QueueInfo]) -> list[QueueInfo]:
    cpu_only = [queue for queue in queues if _is_cpu_only_queue(queue)]
    return cpu_only or [queue for queue in queues if queue.supports_cpu]


def _is_cpu_only_queue(queue: QueueInfo) -> bool:
    return queue.supports_cpu and not queue.supports_gpu and queue.max_node_gpus == 0


def _queue_recommended_ppn(queues: list[QueueInfo], queue_name: str | None) -> int | None:
    if not queue_name:
        return None
    for queue in queues:
        if queue.name == queue_name:
            return queue.max_node_cpus or None
    return None


def _fullnode_available_count(queue: QueueInfo) -> int:
    return queue.fullnode_idle_nodes + queue.fullnode_mixed_nodes


def _is_fullnode_member(queue: QueueInfo, node: NodeInfo) -> bool:
    if queue.max_node_cpus > 0 and node.cpus_total != queue.max_node_cpus:
        return False
    if node.gpus_total != queue.max_node_gpus:
        return False
    return node.cpus_total > 0 or node.gpus_total > 0



def _first_mapping(payload: dict[str, Any], keys: tuple[str, ...]) -> dict[str, Any]:
    for key in keys:
        value = payload.get(key)
        if isinstance(value, dict):
            return value
    return {}


def _pbs_queue_records(raw: str) -> dict[str, dict[str, Any]]:
    stripped = raw.lstrip()
    if stripped.startswith("{"):
        queue_payload = json.loads(raw or "{}")
        return _first_mapping(queue_payload, ("Queue", "Queues", "queue", "queues"))
    return _parse_pbs_text_queue_records(raw)


def _pbs_node_records(raw: str, queues: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    stripped = raw.lstrip()
    if stripped.startswith("{"):
        node_payload = json.loads(raw or "{}")
        return _first_mapping(node_payload, ("nodes", "Nodes", "vnode", "Vnodes"))
    return _parse_pbs_text_node_records(raw, queues)


def _parse_pbs_text_queue_records(raw: str) -> dict[str, dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    for label, attrs in _parse_pbs_text_blocks(raw).items():
        if not label.lower().startswith("queue:"):
            continue
        name = label.split(":", 1)[1].strip()
        if name:
            records[name] = attrs
    return records


def _parse_pbs_text_node_records(raw: str, queues: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    queue_membership: dict[str, list[str]] = {}
    for queue_name, attrs in queues.items():
        for host in _split_csv(str(attrs.get("acl_hosts", ""))):
            queue_membership.setdefault(host, []).append(queue_name)

    records: dict[str, dict[str, Any]] = {}
    for name, attrs in _parse_pbs_text_blocks(raw).items():
        status_map = _parse_pbs_status_blob(str(attrs.get("status", "")))
        cpus_total = _int_value(status_map.get("ncpus")) or _int_value(attrs.get("np"))
        gpus_total = _int_value(attrs.get("gpus")) or _extract_gpu_count(status_map.get("gres"))
        jobs_field = str(attrs.get("jobs", "")).strip()
        cpus_allocated = _pbs_assigned_cpu_count(jobs_field, status_map)
        gpus_allocated = _pbs_assigned_gpu_count(jobs_field, status_map, gpus_total)
        queue_names = queue_membership.get(name, [])

        normalized = dict(attrs)
        normalized["queue"] = ",".join(queue_names)
        normalized["resources_available"] = {
            "ncpus": cpus_total,
            "ngpus": gpus_total,
            "Qlist": queue_names,
        }
        normalized["resources_assigned"] = {
            "ncpus": cpus_allocated,
            "ngpus": gpus_allocated,
        }
        records[name] = normalized
    return records


def _parse_pbs_text_blocks(raw: str) -> dict[str, dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    current_name: str | None = None
    current_attrs: dict[str, Any] = {}
    last_key: str | None = None

    for raw_line in raw.replace("\r", "").splitlines():
        if not raw_line.strip():
            continue
        if raw_line[:1].isspace():
            stripped = raw_line.strip()
            if "=" in stripped:
                key, value = stripped.split("=", 1)
                last_key = key.strip()
                current_attrs[last_key] = value.strip()
            elif last_key:
                current_attrs[last_key] = f"{current_attrs[last_key]}{stripped}"
            continue

        if current_name is not None:
            records[current_name] = current_attrs
        current_name = raw_line.strip()
        current_attrs = {}
        last_key = None

    if current_name is not None:
        records[current_name] = current_attrs
    return records


def _parse_pbs_status_blob(value: str) -> dict[str, str]:
    payload: dict[str, str] = {}
    for item in value.split(","):
        token = item.strip()
        if not token or "=" not in token:
            continue
        key, raw_value = token.split("=", 1)
        payload[key.strip()] = raw_value.strip()
    return payload


def _pbs_assigned_cpu_count(jobs_field: str, status_map: dict[str, str]) -> int:
    slot_jobs = _pbs_job_entries(jobs_field)
    if slot_jobs:
        return len(slot_jobs)
    status_jobs = status_map.get("jobs", "").strip()
    if status_jobs:
        return len([item for item in status_jobs.split() if item])
    return 0


def _pbs_assigned_gpu_count(jobs_field: str, status_map: dict[str, str], gpus_total: int) -> int:
    if gpus_total <= 0:
        return 0
    slot_jobs = _pbs_job_entries(jobs_field)
    unique_jobs = {job_id for _, job_id in slot_jobs}
    if unique_jobs:
        return min(gpus_total, len(unique_jobs))
    status_jobs = status_map.get("jobs", "").strip()
    if status_jobs:
        return min(gpus_total, len([item for item in status_jobs.split() if item]))
    return 0


def _pbs_job_entries(value: str) -> list[tuple[str | None, str]]:
    entries: list[tuple[str | None, str]] = []
    for chunk in value.split(","):
        token = chunk.strip()
        if not token:
            continue
        if "/" in token:
            slot, job_id = token.split("/", 1)
            entries.append((slot.strip() or None, job_id.strip()))
        else:
            entries.append((None, token))
    return entries


def _lookup(payload: dict[str, Any], key: str) -> Any:
    if key in payload:
        return payload[key]
    parts = key.split(".")
    current: Any = payload
    prefix: list[str] = []
    for part in parts:
        prefix.append(part)
        if isinstance(current, dict) and part in current:
            current = current[part]
            continue
        dotted = ".".join(prefix)
        if isinstance(payload, dict) and dotted in payload:
            current = payload[dotted]
            continue
        return None
    return current


def _resource_group(payload: dict[str, Any], prefix: str) -> dict[str, Any]:
    value = payload.get(prefix)
    if isinstance(value, dict):
        return value
    dotted = prefix + "."
    result: dict[str, Any] = {}
    for key, item in payload.items():
        if key.startswith(dotted):
            result[key[len(dotted) :]] = item
    return result


def _parse_pbs_state_count(value: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for name, number in re.findall(r"([A-Za-z_]+)\s*:\s*(\d+)", value):
        counts[name] = int(number)
    return counts


def _pbs_queue_supports_cpu(attrs: dict[str, Any]) -> bool:
    if _int_value(_lookup(attrs, "default_chunk.ncpus")) > 0:
        return True
    if _int_value(_lookup(attrs, "resources_default.ncpus")) > 0:
        return True
    if _int_value(_lookup(attrs, "resources_max.ncpus")) > 0:
        return True
    return True


def _pbs_queue_supports_gpu(attrs: dict[str, Any]) -> bool:
    for key in (
        "default_chunk.ngpus",
        "resources_default.ngpus",
        "resources_max.ngpus",
        "default_chunk.gpu",
        "resources_default.gpu",
        "resources_max.gpu",
    ):
        if _int_value(_lookup(attrs, key)) > 0:
            return True
    return False


def _pbs_queue_state(attrs: dict[str, Any]) -> str:
    queue_type = str(_lookup(attrs, "queue_type") or "queue")
    enabled = _boolish(_lookup(attrs, "enabled"))
    started = _boolish(_lookup(attrs, "started"))
    return f"{queue_type} enabled={enabled} started={started}"


def _pbs_node_queues(attrs: dict[str, Any]) -> list[str]:
    values: list[str] = []
    queue_value = _lookup(attrs, "queue")
    if isinstance(queue_value, str):
        values.extend(_split_csv(queue_value))
    available = _resource_group(attrs, "resources_available")
    qlist = available.get("Qlist")
    if isinstance(qlist, list):
        values.extend(str(item) for item in qlist)
    elif isinstance(qlist, str):
        values.extend(_split_csv(qlist))
    deduped: list[str] = []
    seen: set[str] = set()
    for value in values:
        if value and value not in seen:
            seen.add(value)
            deduped.append(value)
    return deduped


def _pbs_state_tokens(state: str) -> set[str]:
    return {token.strip().lower() for token in re.split(r"[,+]", state) if token.strip()}


def _pbs_state_idle(state: str, *, cpus_allocated: int = 0, gpus_allocated: int = 0) -> bool:
    tokens = _pbs_state_tokens(state)
    if "free" not in tokens:
        return False
    if cpus_allocated > 0 or gpus_allocated > 0:
        return False
    return not tokens.intersection({"offline", "down", "state-unknown", "unavailable"})


def _pbs_state_available(state: str) -> bool:
    tokens = _pbs_state_tokens(state)
    return not tokens.intersection({"offline", "down", "state-unknown", "unavailable"})


def _pbs_state_mixed(
    state: str,
    cpus_total: int,
    cpus_allocated: int,
    gpus_total: int,
    gpus_allocated: int,
) -> bool:
    if not _pbs_state_available(state):
        return False
    if cpus_total and 0 < cpus_allocated < cpus_total:
        return True
    if gpus_total and 0 < gpus_allocated < gpus_total:
        return True
    tokens = _pbs_state_tokens(state)
    return "free" in tokens and (cpus_allocated > 0 or gpus_allocated > 0)


def _normalize_slurm_partition_name(value: str) -> str:
    return value.replace("*", "").strip()


def _split_slurm_partitions(value: str) -> list[str]:
    partitions = [_normalize_slurm_partition_name(part) for part in value.split(",")]
    return [part for part in partitions if part and part != "(null)"]


def _normalize_slurm_state(value: str) -> str:
    match = re.match(r"[a-z]+", value.lower())
    return match.group(0) if match else value.lower()


def _slurm_state_available(value: str) -> bool:
    state = _normalize_slurm_state(value)
    return not any(state.startswith(prefix) for prefix in ("down", "drain", "drng", "fail", "unk"))


def _extract_gpu_count(value: Any) -> int:
    if value is None:
        return 0
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, dict):
        total = 0
        for key, item in value.items():
            lower = key.lower()
            if lower in {"ngpus", "gpus", "gpu"} or "gpu" in lower:
                total += _extract_gpu_count(item)
        return total
    if isinstance(value, list):
        return sum(_extract_gpu_count(item) for item in value)

    text = str(value).strip()
    if not text or text == "(null)":
        return 0
    if text.isdigit():
        return int(text)

    matches = re.findall(r"(?:^|[, ])gpu(?::[^:,()]+)*(?::(\d+))", text, flags=re.IGNORECASE)
    if matches:
        return sum(int(number) for number in matches if number)

    numbers = re.findall(r"(\d+)", text)
    if len(numbers) == 1 and "gpu" in text.lower():
        return int(numbers[0])
    return 0


def _int_value(value: Any) -> int:
    if value is None:
        return 0
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    text = str(value).strip()
    if not text:
        return 0
    try:
        return int(float(text))
    except ValueError:
        return 0


def _boolish(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _split_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]
