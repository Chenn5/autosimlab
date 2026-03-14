from __future__ import annotations

import argparse
import shlex
import subprocess
from pathlib import Path

from .config import load_config
from .dashboard import run_dashboard_server
from .orchestrator import NetBroker
from .scheduler import QueueInfo, SchedulerSnapshot, build_task_profile_recommendations
from .system import dumps_pretty


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="hpcctl")
    parser.add_argument("--profiles", type=Path, default=None)
    parser.add_argument("--targets", type=Path, default=None)
    parser.add_argument("--json", action="store_true")
    subparsers = parser.add_subparsers(dest="command", required=True)

    login_parser = subparsers.add_parser("login")
    login_parser.add_argument("--json", action="store_true")
    login_parser.add_argument("target")
    login_parser.add_argument("--account", default="default")
    login_parser.add_argument("--dry-run", action="store_true")
    login_parser.add_argument("extra", nargs=argparse.REMAINDER)

    submit_parser = subparsers.add_parser("submit")
    submit_parser.add_argument("--json", action="store_true")
    submit_parser.add_argument("target")
    submit_parser.add_argument("--account", default="default")
    submit_parser.add_argument("--dry-run", action="store_true")
    submit_parser.add_argument("scheduler_args", nargs=argparse.REMAINDER)

    sync_parser = subparsers.add_parser("sync")
    sync_parser.add_argument("--json", action="store_true")
    sync_parser.add_argument("target")
    sync_parser.add_argument("local_path")
    sync_parser.add_argument("remote_path")
    sync_parser.add_argument("--account", default="default")
    sync_parser.add_argument("--dry-run", action="store_true")

    resources_parser = subparsers.add_parser("resources")
    resources_parser.add_argument("--json", action="store_true")
    resources_parser.add_argument("target")
    resources_parser.add_argument("--account", default="default")

    dashboard_parser = subparsers.add_parser("dashboard")
    dashboard_parser.add_argument("--host", default="127.0.0.1")
    dashboard_parser.add_argument("--port", type=int, default=8787)
    dashboard_parser.add_argument("--open", action="store_true")

    prepare_parser = subparsers.add_parser("prepare-submit")
    prepare_parser.add_argument("--json", action="store_true")
    prepare_parser.add_argument("target")
    prepare_parser.add_argument("--host", default="127.0.0.1")
    prepare_parser.add_argument("--port", type=int, default=8787)
    prepare_parser.add_argument("--open", action="store_true")
    prepare_parser.add_argument("--timeout", type=float, default=15.0)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    json_output = bool(getattr(args, "json", False))
    config = load_config(profiles_path=args.profiles, targets_path=args.targets)
    broker = NetBroker(config=config)

    if args.command == "dashboard":
        if json_output:
            parser.error("dashboard does not support --json")
        return run_dashboard_server(
            broker=broker,
            host=args.host,
            port=args.port,
            open_browser=bool(args.open),
        )

    if args.command == "prepare-submit":
        target_names = broker.hpc_target_names()
        if args.target not in target_names:
            parser.error(f"Unknown HPC target: {args.target}")
        results = {
            name: broker.ensure(name, timeout=args.timeout)
            for name in target_names
        }
        payload = {
            "focus_target": args.target,
            "preflight": results,
            "dashboard_url": f"http://{args.host}:{args.port}/?target={args.target}",
        }
        if json_output:
            print(dumps_pretty(payload))
            return 0 if all(result.ok for result in results.values()) else 1
        _print_preflight(results, focus_target=args.target, dashboard_url=payload["dashboard_url"])
        return run_dashboard_server(
            broker=broker,
            host=args.host,
            port=args.port,
            open_browser=bool(args.open),
            focus_target=args.target,
        )

    ensure = broker.ensure(args.target)
    if not ensure.ok:
        if json_output:
            print(dumps_pretty(ensure))
        else:
            for action in ensure.actions:
                print(action)
            if ensure.message:
                print(ensure.message)
        return 1

    if args.command == "login":
        extra = list(args.extra)
        if extra and extra[0] == "--":
            extra = extra[1:]
        command = broker.build_login_command(args.target, account=args.account, extra=extra)
    elif args.command == "submit":
        scheduler_args = list(args.scheduler_args)
        if scheduler_args and scheduler_args[0] == "--":
            scheduler_args = scheduler_args[1:]
        if not scheduler_args:
            parser.error("submit requires scheduler args after --")
        command = broker.build_submit_command(args.target, scheduler_args, account=args.account)
    elif args.command == "sync":
        command = broker.build_sync_command(
            args.target,
            local_path=args.local_path,
            remote_path=args.remote_path,
            account=args.account,
        )
    elif args.command == "resources":
        snapshot = broker.scheduler_snapshot(args.target, account=args.account)
        if json_output:
            print(dumps_pretty({"ensure": ensure, "resources": snapshot}))
        else:
            _print_resources(snapshot, broker.config.target(args.target).resolved_task_profiles())
        return 0
    else:
        parser.error(f"Unknown command: {args.command}")
        return 2

    if json_output:
        print(dumps_pretty({"ensure": ensure, "command": command}))
        return 0

    if args.dry_run:
        print(shlex.join(command))
        return 0

    completed = subprocess.run(command, check=False)
    return completed.returncode


def _print_resources(snapshot: SchedulerSnapshot, task_profiles: dict[str, str] | None = None) -> None:
    queue_names = [queue.name for queue in snapshot.queues]
    all_nodes = [node.name for node in snapshot.nodes]
    cpu_nodes = [node.name for node in snapshot.nodes if node.cpus_total > 0]
    cpu_only_nodes = [node.name for node in snapshot.nodes if node.cpus_total > 0 and node.gpus_total == 0]
    gpu_nodes = [node.name for node in snapshot.nodes if node.gpus_total > 0]
    hybrid_nodes = [node.name for node in snapshot.nodes if node.cpus_total > 0 and node.gpus_total > 0]
    idle_nodes = [node.name for node in snapshot.nodes if node.idle]
    mixed_nodes = [node.name for node in snapshot.nodes if node.mixed]
    busy_nodes = [
        node.name
        for node in snapshot.nodes
        if node.available and not node.idle and not node.mixed
    ]

    print(f"Target: {snapshot.target}")
    print(f"Scheduler: {snapshot.scheduler}")
    print()
    print("Overview")
    _print_node_group("queues", queue_names)
    _print_node_group("all nodes", all_nodes)

    print()
    print("Node Views")
    _print_node_group("cpu nodes", cpu_nodes)
    _print_node_group("cpu-only nodes", cpu_only_nodes)
    _print_node_group("gpu nodes", gpu_nodes)
    _print_node_group("cpu+gpu nodes", hybrid_nodes)
    _print_node_group("idle nodes", idle_nodes)
    _print_node_group("mixed nodes", mixed_nodes)
    _print_node_group("busy nodes", busy_nodes)

    print()
    print("Queue Details")
    if not snapshot.queues:
        print("  -")
    for queue in snapshot.queues:
        members = [node.name for node in snapshot.nodes if queue.name in node.queues]
        print(
            "  "
            + (
                f"{queue.name} [{_queue_resource_label(queue)}] "
                f"jobs={queue.running_jobs} running / {queue.queued_jobs} queued | "
                f"nodes={queue.total_nodes} total / {queue.idle_nodes} idle / {queue.mixed_nodes} mixed / {queue.busy_nodes} busy | "
                f"members={_render_name_list(members)}"
            )
        )

    print()
    print("Best Queue Right Now")
    for recommendation in snapshot.recommendations:
        choice = recommendation.queue or "-"
        print(f"  {recommendation.resource:6} -> {choice} ({recommendation.reason})")

    print()
    print("If All Matching Queues Are Full")
    for recommendation in snapshot.fallbacks:
        choice = recommendation.queue or "-"
        print(f"  {recommendation.resource:6} -> {choice} ({recommendation.reason})")

    if task_profiles:
        print()
        print("Configured Task Profiles")
        for item in build_task_profile_recommendations(snapshot.queues, task_profiles):
            now_choice = item.recommended_now.queue or "-"
            fallback_choice = item.fallback_when_full.queue or "-"
            ppn = item.recommended_ppn or "-"
            print(
                f"  {item.name:12} [{item.policy}] now={now_choice} "
                f"fallback={fallback_choice} ppn={ppn}"
            )


def _print_node_group(label: str, names: list[str]) -> None:
    print(f"  {label:15} ({len(names)}): {_render_name_list(names)}")


def _render_name_list(names: list[str], limit: int = 12) -> str:
    if not names:
        return "-"
    if len(names) <= limit:
        return ", ".join(names)
    visible = ", ".join(names[:limit])
    return f"{visible}, ... (+{len(names) - limit} more)"


def _queue_resource_label(queue: QueueInfo) -> str:
    if queue.supports_hybrid:
        return "CPU+GPU"
    if queue.supports_gpu:
        return "GPU"
    if queue.cpu_only_nodes > 0:
        return "CPU-only"
    if queue.supports_gpu and queue.supports_cpu:
        return "CPU+GPU"
    if queue.supports_gpu:
        return "GPU"
    if queue.supports_cpu:
        return "CPU"
    return "unknown"


def _print_preflight(results, *, focus_target: str, dashboard_url: str) -> None:
    print("Submit Preflight")
    print(f"Focus target: {focus_target}")
    for name, result in results.items():
        status = "ok" if result.ok else "blocked"
        print(f"  {name}: {status}")
        if not result.ok and result.message:
            print(f"    {result.message}")
    print(f"Dashboard: {dashboard_url}")
