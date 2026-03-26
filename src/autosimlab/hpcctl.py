from __future__ import annotations

import argparse
import shlex
import subprocess
import time
from pathlib import Path

from .automation import AutomationService, ImportedRunSpec, RunSpec
from .config import load_config
from .dashboard import DashboardSessionController, run_dashboard_server
from .orchestrator import AutoSimLabBroker
from .scheduler import QueueInfo, SchedulerSnapshot, build_task_profile_recommendations
from .system import dumps_pretty


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="autosimlab")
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

    dashboard_session_parser = subparsers.add_parser("dashboard-session")
    dashboard_session_parser.add_argument("--host", default="127.0.0.1")
    dashboard_session_parser.add_argument("--port", type=int, default=8787)
    dashboard_session_parser.add_argument("--open", action="store_true")
    dashboard_session_parser.add_argument("--focus-target", default=None)
    dashboard_session_parser.add_argument("--heartbeat-interval", type=float, default=2.0)
    dashboard_session_parser.add_argument("--heartbeat-timeout", type=float, default=20.0)
    dashboard_session_parser.add_argument("--disconnect-grace", type=float, default=5.0)
    dashboard_session_parser.add_argument("--startup-timeout", type=float, default=60.0)
    dashboard_session_parser.add_argument("--close-vpn-on-exit", action="store_true")
    dashboard_session_parser.add_argument("--close-vpn-on-idle", action="store_true")
    dashboard_session_parser.add_argument("--keep-running-on-idle", action="store_true")

    prepare_parser = subparsers.add_parser("prepare-submit")
    prepare_parser.add_argument("--json", action="store_true")
    prepare_parser.add_argument("target")
    prepare_parser.add_argument("--host", default="127.0.0.1")
    prepare_parser.add_argument("--port", type=int, default=8787)
    prepare_parser.add_argument("--open", action="store_true")
    prepare_parser.add_argument("--timeout", type=float, default=15.0)

    run_parser = subparsers.add_parser("run")
    run_subparsers = run_parser.add_subparsers(dest="run_command", required=True)

    run_create = run_subparsers.add_parser("create")
    run_create.add_argument("--json", action="store_true")
    run_create.add_argument("--software", required=True)
    run_create.add_argument("--target", required=True)
    run_create.add_argument("--input-dir", required=True)
    run_create.add_argument("--task-profile", default=None)
    run_create.add_argument("--recipe", default="default")
    run_create.add_argument("--report-mode", default="markdown")
    run_create.add_argument("--input-file", default=None)
    run_create.add_argument("--job-name", default=None)
    run_create.add_argument("--account", default="default")

    run_import = run_subparsers.add_parser("import-remote")
    run_import.add_argument("--json", action="store_true")
    run_import.add_argument("--software", required=True)
    run_import.add_argument("--target", required=True)
    run_import.add_argument("--job-id", required=True)
    run_import.add_argument("--remote-dir", required=True)
    run_import.add_argument("--task-profile", default=None)
    run_import.add_argument("--input-file", default=None)
    run_import.add_argument("--job-name", default=None)
    run_import.add_argument("--queue", default=None)
    run_import.add_argument("--ppn", type=int, default=None)
    run_import.add_argument("--walltime", default=None)
    run_import.add_argument("--account", default="default")

    run_list = run_subparsers.add_parser("list")
    run_list.add_argument("--json", action="store_true")
    run_list.add_argument("--status", default=None)
    run_list.add_argument("--software", default=None)

    run_show = run_subparsers.add_parser("show")
    run_show.add_argument("--json", action="store_true")
    run_show.add_argument("run_id")
    run_show.add_argument("--attempt-index", type=int, default=None)

    run_approve = run_subparsers.add_parser("approve")
    run_approve.add_argument("--json", action="store_true")
    run_approve.add_argument("run_id")
    run_approve.add_argument("--action", required=True, choices=["submit", "retry"])
    run_approve.add_argument("--note", default=None)
    run_approve.add_argument("--attempt-index", type=int, default=None)

    run_cancel = run_subparsers.add_parser("cancel")
    run_cancel.add_argument("--json", action="store_true")
    run_cancel.add_argument("run_id")
    run_cancel.add_argument("--note", default=None)

    run_retry = run_subparsers.add_parser("retry")
    run_retry.add_argument("--json", action="store_true")
    run_retry.add_argument("run_id")
    run_retry.add_argument("--note", default=None)
    run_retry.add_argument("--attempt-index", type=int, default=None)
    run_retry.add_argument("--queue", default=None)
    run_retry.add_argument("--ppn", type=int, default=None)
    run_retry.add_argument("--walltime", default=None)
    run_retry.add_argument("--retry-action-type", default=None, choices=["resume_exact", "resume_warm", "rerun_fresh"])
    run_retry.add_argument("--restart-file", default=None)
    run_retry.add_argument("--resume-step", type=int, default=None)
    run_retry.add_argument("--wfn-file", default=None)

    run_retry_withdraw = run_subparsers.add_parser("retry-withdraw")
    run_retry_withdraw.add_argument("--json", action="store_true")
    run_retry_withdraw.add_argument("run_id")
    run_retry_withdraw.add_argument("--note", default=None)
    run_retry_withdraw.add_argument("--attempt-index", type=int, default=None)

    run_analyze = run_subparsers.add_parser("analyze")
    run_analyze.add_argument("--json", action="store_true")
    run_analyze.add_argument("run_id")
    run_analyze.add_argument("--attempt-index", type=int, default=None)

    run_poll = run_subparsers.add_parser("poll")
    run_poll.add_argument("--json", action="store_true")
    run_poll.add_argument("run_id", nargs="?")

    worker_parser = subparsers.add_parser("worker")
    worker_parser.add_argument("--json", action="store_true")
    worker_parser.add_argument("--once", action="store_true")
    worker_parser.add_argument("--interval", type=float, default=None)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    json_output = bool(getattr(args, "json", False))

    config = load_config(profiles_path=args.profiles, targets_path=args.targets)
    broker = AutoSimLabBroker(config=config)
    automation = AutomationService(broker)

    if args.command == "dashboard":
        if json_output:
            parser.error("dashboard does not support --json")
        return run_dashboard_server(
            broker=broker,
            host=args.host,
            port=args.port,
            open_browser=bool(args.open),
        )

    if args.command == "dashboard-session":
        if json_output:
            parser.error("dashboard-session does not support --json")
        session_stop_hook = None
        if args.close_vpn_on_exit or args.close_vpn_on_idle:
            def session_stop_hook() -> None:
                actions = broker.down(args.focus_target)
                for action in actions:
                    print(action)
        return run_dashboard_server(
            broker=broker,
            host=args.host,
            port=args.port,
            open_browser=bool(args.open),
            focus_target=args.focus_target,
            session_controller=DashboardSessionController(
                heartbeat_interval_seconds=args.heartbeat_interval,
                heartbeat_timeout_seconds=args.heartbeat_timeout,
                disconnect_grace_seconds=args.disconnect_grace,
                startup_timeout_seconds=args.startup_timeout,
                stop_server_on_timeout=not args.keep_running_on_idle,
            ),
            session_stop_hook=session_stop_hook,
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

    if args.command == "run":
        run_json = bool(getattr(args, "json", False))
        if args.run_command == "create":
            spec = RunSpec(
                software=args.software,
                target=args.target,
                input_dir=args.input_dir,
                task_profile=args.task_profile or args.software,
                analysis_recipe=args.recipe,
                report_mode=args.report_mode,
                input_file=args.input_file,
                job_name=args.job_name,
                account=args.account,
            )
            run = automation.create_run(spec)
            if run_json:
                print(dumps_pretty({"run": run}))
            else:
                _print_run_created(run)
            return 0
        if args.run_command == "import-remote":
            run = automation.import_remote_run(
                ImportedRunSpec(
                    software=args.software,
                    target=args.target,
                    job_id=args.job_id,
                    remote_dir=args.remote_dir,
                    task_profile=args.task_profile or args.software,
                    input_file=args.input_file,
                    job_name=args.job_name,
                    account=args.account,
                    queue=args.queue,
                    ppn=args.ppn,
                    walltime=args.walltime,
                )
            )
            if run_json:
                print(dumps_pretty({"run": run}))
            else:
                _print_run_status(run, prefix="Imported")
            return 0
        if args.run_command == "list":
            statuses = [item.strip() for item in (args.status or "").split(",") if item.strip()] or None
            runs = automation.list_runs(statuses=statuses, software=args.software)
            if run_json:
                print(dumps_pretty({"runs": runs}))
            else:
                _print_run_list(runs)
            return 0
        if args.run_command == "show":
            detail = automation.get_run_detail(args.run_id, attempt_index=getattr(args, "attempt_index", None))
            if run_json:
                print(dumps_pretty(detail))
            else:
                _print_run_detail(detail)
            return 0
        if args.run_command == "approve":
            run = automation.approve(args.run_id, action=args.action, note=args.note, attempt_index=args.attempt_index)
            if run_json:
                print(dumps_pretty({"run": run}))
            else:
                _print_run_status(run, prefix="Approved")
            return 0
        if args.run_command == "cancel":
            run = automation.cancel(args.run_id, note=args.note)
            if run_json:
                print(dumps_pretty({"run": run}))
            else:
                _print_run_status(run, prefix="Cancelled")
            return 0
        if args.run_command == "retry":
            run = automation.request_retry(
                args.run_id,
                attempt_index=args.attempt_index,
                note=args.note,
                queue=args.queue,
                ppn=args.ppn,
                walltime=args.walltime,
                retry_action_type=args.retry_action_type,
                selected_restart_file=args.restart_file,
                selected_resume_step=args.resume_step,
                selected_wfn_file=args.wfn_file,
            )
            if run_json:
                print(dumps_pretty({"run": run}))
            else:
                _print_run_status(run, prefix="Retry Requested")
            return 0
        if args.run_command == "retry-withdraw":
            run = automation.withdraw_retry_request(args.run_id, note=args.note, attempt_index=args.attempt_index)
            if run_json:
                print(dumps_pretty({"run": run}))
            else:
                _print_run_status(run, prefix="Retry Withdrawn")
            return 0
        if args.run_command == "analyze":
            run = automation.analyze_run(args.run_id, attempt_index=args.attempt_index)
            if run_json:
                print(dumps_pretty({"run": run}))
            else:
                _print_run_status(run, prefix="Analyzed")
            return 0
        if args.run_command == "poll":
            runs = automation.poll_runs(args.run_id)
            monitored = automation.monitor_live_runs(args.run_id)
            monitored_map = {run.run_id: run for run in monitored}
            runs = [monitored_map.get(run.run_id, run) for run in runs]
            if run_json:
                print(dumps_pretty({"runs": runs}))
            else:
                _print_run_statuses(runs, title="Polled Runs")
            return 0
        parser.error(f"Unknown run subcommand: {args.run_command}")
        return 2

    if args.command == "worker":
        interval = args.interval if args.interval is not None else _default_worker_interval(config)
        if args.once:
            result = automation.worker_once()
            if json_output:
                print(dumps_pretty(result))
            else:
                print("Worker completed one automation pass.")
                for key in ("submitted", "polled", "monitored", "finalized"):
                    print(f"  {key:10}: {', '.join(result.get(key, [])) or '-'}")
            return 0
        if json_output:
            parser.error("worker loop does not support --json without --once")
        print(f"Starting automation worker (interval={interval:.1f}s)")
        while True:
            try:
                result = automation.worker_once()
                print(f"[worker] submitted={len(result['submitted'])} polled={len(result['polled'])} monitored={len(result['monitored'])}")
            except Exception as exc:
                print(f"[worker] {exc}")
            time.sleep(interval)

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


def _print_run_created(run) -> None:
    print(f"Created run {run.run_id}")
    print(f"  status: {run.status}")
    print(f"  software: {run.software}")
    print(f"  target: {run.target}")
    print(f"  queue: {run.queue or '-'}")
    print(f"  ppn: {run.ppn or '-'}")
    print(f"  run_dir: {run.run_dir}")


def _print_run_status(run, *, prefix: str) -> None:
    print(f"{prefix}: {run.run_id}")
    print(f"  status: {run.status}")
    print(f"  queue: {run.queue or '-'}")
    print(f"  job_id: {run.job_id or '-'}")
    print(f"  remote_dir: {run.remote_dir or '-'}")
    current_attempt = getattr(run, "manifest", {}).get("attempts", []) if hasattr(run, "manifest") else []
    retry_reason = getattr(run, "manifest", {}).get("current_retry_reason") if hasattr(run, "manifest") else None
    retry_action = getattr(run, "manifest", {}).get("current_retry_action_type") if hasattr(run, "manifest") else None
    if retry_reason:
        print(f"  重试原因: {retry_reason}")
    if retry_action:
        print(f"  恢复方式: {retry_action}")
    if current_attempt:
        print(f"  当前尝试: {getattr(run, 'manifest', {}).get('current_attempt_index', 0)}")


def _print_run_statuses(runs, *, title: str) -> None:
    print(title)
    if not runs:
        print("  -")
        return
    for run in runs:
        print(f"  {run.run_id}: {run.status} job_id={run.job_id or '-'} queue={run.queue or '-'}")


def _print_run_list(runs: list[dict[str, object]]) -> None:
    if not runs:
        print("No runs found.")
        return
    for item in runs:
        print(
            f"{item['run_id']}  {item['status']:>24}  "
            f"{item['software']}  {item['target']}  job_id={item.get('job_id') or '-'}"
        )


def _print_run_detail(detail: dict[str, object]) -> None:
    run = detail["run"]
    print("Basic Status")
    print(f"  run_id: {run['run_id']}")
    print(f"  status: {run['status']}")
    print(f"  software: {run['software']}")
    print(f"  target: {run['target']}")
    print(f"  queue: {run.get('queue') or '-'}")
    print(f"  ppn: {run.get('ppn') or '-'}")
    print(f"  job_id: {run.get('job_id') or '-'}")
    print(f"  remote_dir: {run.get('remote_dir') or '-'}")
    print(f"  current_attempt: {run.get('current_attempt_index') if run.get('current_attempt_index') is not None else '-'}")
    retry_assessment = run.get("retry_assessment") or {}
    if retry_assessment:
        print("Retry Assessment")
        print(f"  重试原因: {retry_assessment.get('retry_reason') or '-'}")
        print(f"  恢复方式: {retry_assessment.get('retry_action_type') or '-'}")
        print(f"  轨迹拼接能力: {retry_assessment.get('stitch_capability') or '-'}")
    approvals = detail.get("approvals") or []
    pending = next((item for item in approvals if item.get("status") == "pending"), None)
    print(f"  approval: {pending['action'] if pending else '-'}")
    live = detail.get("live_monitor") or {}
    if live:
        print("Live Monitor")
        progress_current = live.get("progress_current")
        progress_total = live.get("progress_total")
        progress_current_text = "-" if progress_current in (None, "") else str(progress_current)
        progress_total_text = "-" if progress_total in (None, "") else str(progress_total)
        print(f"  monitor_kind: {live.get('monitor_kind') or '-'}")
        print(f"  task_family: {live.get('task_family') or '-'}")
        print(f"  scheduler_state: {live.get('scheduler_state') or '-'}")
        print(f"  phase: {live.get('phase_label') or live.get('phase') or '-'}")
        print(f"  health: {live.get('health_state') or '-'}")
        print(f"  health_message: {live.get('health_message') or '-'}")
        print(f"  progress_kind: {live.get('progress_kind') or '-'}")
        print(
            f"  progress: {progress_current_text} / {progress_total_text} "
            f"{live.get('progress_unit') or ''}".rstrip()
        )
        print(f"  progress_percent: {live.get('progress_percent') or '-'}")
        print(f"  ensemble: {live.get('ensemble') or '-'}")
        print(f"  current_step: {live.get('current_step') or '-'} / {live.get('target_steps') or '-'}")
        print(f"  last_step_time: {live.get('last_step_duration_seconds') or '-'}")
        print(f"  average_step_time: {live.get('average_step_duration_seconds') or '-'}")
        print(f"  last_progress_at: {live.get('last_progress_at') or '-'}")
        print(f"  eta_seconds: {live.get('estimated_remaining_seconds') or '-'}")
        print(f"  temperature_current_k: {live.get('temperature_current_k') or '-'}")
        print(f"  temperature_target_k: {live.get('temperature_target_k') or '-'}")
        print(f"  estimated_total_runtime_seconds: {live.get('estimated_total_runtime_seconds') or '-'}")
        print(f"  estimated_core_hours: {live.get('estimated_core_hours') or '-'}")
        artifacts = live.get("artifacts") or []
        if artifacts:
            print("  artifacts:")
            for item in artifacts:
                status = "ready" if item.get("ready") else ("optional" if item.get("optional") else "waiting")
                path = item.get("path") or "-"
                print(f"    - {item.get('label') or item.get('kind')}: {status} ({path})")
        key_metrics = live.get("key_metrics") or []
        if key_metrics:
            print("  key_metrics:")
            for item in key_metrics:
                suffix = f" {item.get('unit')}" if item.get("unit") else ""
                print(f"    - {item.get('label') or item.get('key')}: {item.get('value') or '-'}{suffix}")
    print("Decision Summary")
    print(f"  recommendation: {live.get('recommendation') or '-'}")
    reasons = live.get("reasons") or []
    if not reasons:
        print("  reasons: -")
    else:
        print("  reasons:")
        for reason in reasons:
            print(f"    - {reason}")
    print("Recent Ionic Steps")
    step_metrics = detail.get("step_metrics") or []
    if not step_metrics:
        print("  -")
    for item in step_metrics[:20]:
        print(
            f"  step={item['step_index']} duration={item.get('duration_seconds') or '-'} "
            f"energy={item.get('step_energy') or '-'} temp={item.get('step_temperature') or '-'} "
            f"at={item['observed_at']}"
        )


def _default_worker_interval(config) -> float:
    profiles = getattr(config, "monitoring_profiles", {}) or {}
    profile = profiles.get("cp2k_aimd_default")
    polling = getattr(profile, "polling", {}) if profile is not None else {}
    try:
        value = float(polling.get("interval_seconds", 30.0))
    except Exception:
        value = 30.0
    return value if value > 0 else 30.0
