from __future__ import annotations

import datetime as dt
import json
import os
import re
import shlex
import shutil
import sqlite3
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .job_templates import (
    render_generated_script,
    supported_templates,
    template_defaults,
    validate_generated_inputs,
)
from .models import SubmissionResult
from .orchestrator import NetBroker
from .scheduler import infer_scheduler
from .system import ensure_parent


DEFAULT_RUNS_DB_PATH = Path.home() / "Library" / "Application Support" / "netbroker" / "runs.sqlite3"
RUN_STATUS_VALUES = frozenset(
    {
        "draft",
        "awaiting_submit_approval",
        "submitting",
        "queued",
        "running",
        "postprocessing",
        "awaiting_report_approval",
        "completed",
        "submit_failed",
        "stalled",
        "download_failed",
        "analysis_failed",
        "awaiting_retry_approval",
        "cancelled",
    }
)
APPROVAL_ACTION_VALUES = frozenset({"submit", "retry", "finalize-report"})
APPROVAL_STATUS_VALUES = frozenset({"pending", "approved", "rejected"})
REMOTE_STATUS_MARKER = "__NETBROKER_JOB_STATE__:"


@dataclass
class RunSpec:
    software: str
    target: str
    input_dir: str
    task_profile: str
    analysis_recipe: str = "default"
    report_mode: str = "markdown"
    input_file: str | None = None
    job_name: str | None = None
    account: str = "default"


@dataclass
class RunRecord:
    run_id: str
    software: str
    target: str
    scheduler: str
    task_profile: str
    analysis_recipe: str
    report_mode: str
    status: str
    job_name: str
    account: str
    input_dir: str
    run_dir: str
    inputs_dir: str
    submit_dir: str
    raw_results_dir: str
    parsed_dir: str
    figures_dir: str
    report_dir: str
    input_file: str | None = None
    recommended_queue: str | None = None
    recommended_ppn: int | None = None
    recommended_walltime: str | None = None
    queue: str | None = None
    ppn: int | None = None
    walltime: str | None = None
    job_id: str | None = None
    remote_dir: str | None = None
    submit_command: str | None = None
    manifest: dict[str, Any] = field(default_factory=dict)
    analysis: dict[str, Any] = field(default_factory=dict)
    live_monitor: dict[str, Any] = field(default_factory=dict)
    last_error: str | None = None
    created_at: str = ""
    updated_at: str = ""


@dataclass
class RunEvent:
    event_id: int
    run_id: str
    event_type: str
    status: str
    message: str
    payload: dict[str, Any]
    created_at: str


@dataclass
class ArtifactRecord:
    artifact_id: int
    run_id: str
    kind: str
    path: str
    label: str
    metadata: dict[str, Any]
    created_at: str


@dataclass
class ApprovalRequest:
    approval_id: int
    run_id: str
    action: str
    status: str
    note: str
    resolved_note: str | None
    created_at: str
    resolved_at: str | None


@dataclass
class RunStepMetric:
    metric_id: int
    run_id: str
    step_index: int
    observed_at: str
    duration_seconds: float | None
    source: str
    step_energy: float | None
    step_temperature: float | None


@dataclass
class SchedulerJobStatus:
    job_id: str
    state: str
    raw_state: str
    found: bool = True
    detail: str | None = None


@dataclass
class AnalysisResult:
    recipe: str
    success: bool
    output_file: str | None
    program_ended: bool
    final_energy: float | None
    energy_series: list[float]
    warnings: list[str]
    summary: str
    figure_paths: list[str] = field(default_factory=list)


class RunRepository:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or DEFAULT_RUNS_DB_PATH
        ensure_parent(self.path)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS runs (
                  run_id TEXT PRIMARY KEY,
                  software TEXT NOT NULL,
                  target TEXT NOT NULL,
                  scheduler TEXT NOT NULL,
                  task_profile TEXT NOT NULL,
                  analysis_recipe TEXT NOT NULL,
                  report_mode TEXT NOT NULL,
                  status TEXT NOT NULL,
                  job_name TEXT NOT NULL,
                  account TEXT NOT NULL,
                  input_dir TEXT NOT NULL,
                  run_dir TEXT NOT NULL,
                  inputs_dir TEXT NOT NULL,
                  submit_dir TEXT NOT NULL,
                  raw_results_dir TEXT NOT NULL,
                  parsed_dir TEXT NOT NULL,
                  figures_dir TEXT NOT NULL,
                  report_dir TEXT NOT NULL,
                  input_file TEXT,
                  recommended_queue TEXT,
                  recommended_ppn INTEGER,
                  recommended_walltime TEXT,
                  queue TEXT,
                  ppn INTEGER,
                  walltime TEXT,
                  job_id TEXT,
                  remote_dir TEXT,
                  submit_command TEXT,
                  manifest_json TEXT NOT NULL,
                  analysis_json TEXT NOT NULL,
                  live_monitor_json TEXT NOT NULL DEFAULT '{}',
                  last_error TEXT,
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS run_events (
                  event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                  run_id TEXT NOT NULL,
                  event_type TEXT NOT NULL,
                  status TEXT NOT NULL,
                  message TEXT NOT NULL,
                  payload_json TEXT NOT NULL,
                  created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS approval_requests (
                  approval_id INTEGER PRIMARY KEY AUTOINCREMENT,
                  run_id TEXT NOT NULL,
                  action TEXT NOT NULL,
                  status TEXT NOT NULL,
                  note TEXT NOT NULL,
                  resolved_note TEXT,
                  created_at TEXT NOT NULL,
                  resolved_at TEXT
                );
                CREATE TABLE IF NOT EXISTS artifacts (
                  artifact_id INTEGER PRIMARY KEY AUTOINCREMENT,
                  run_id TEXT NOT NULL,
                  kind TEXT NOT NULL,
                  path TEXT NOT NULL,
                  label TEXT NOT NULL,
                  metadata_json TEXT NOT NULL,
                  created_at TEXT NOT NULL,
                  UNIQUE(run_id, path)
                );
                CREATE TABLE IF NOT EXISTS analysis_jobs (
                  analysis_id INTEGER PRIMARY KEY AUTOINCREMENT,
                  run_id TEXT NOT NULL,
                  status TEXT NOT NULL,
                  error TEXT,
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS report_drafts (
                  report_id INTEGER PRIMARY KEY AUTOINCREMENT,
                  run_id TEXT NOT NULL,
                  status TEXT NOT NULL,
                  path TEXT NOT NULL,
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS worker_leases (
                  lease_name TEXT PRIMARY KEY,
                  owner_id TEXT NOT NULL,
                  acquired_at TEXT NOT NULL,
                  heartbeat_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS run_step_metrics (
                  metric_id INTEGER PRIMARY KEY AUTOINCREMENT,
                  run_id TEXT NOT NULL,
                  step_index INTEGER NOT NULL,
                  observed_at TEXT NOT NULL,
                  duration_seconds REAL,
                  source TEXT NOT NULL,
                  step_energy REAL,
                  step_temperature REAL,
                  UNIQUE(run_id, step_index)
                );
                """
            )
            self._ensure_runs_column(conn, "live_monitor_json", "TEXT NOT NULL DEFAULT '{}'")

    def _ensure_runs_column(self, conn: sqlite3.Connection, name: str, declaration: str) -> None:
        columns = {str(row["name"]) for row in conn.execute("PRAGMA table_info(runs)").fetchall()}
        if name not in columns:
            conn.execute(f"ALTER TABLE runs ADD COLUMN {name} {declaration}")

    def insert_run(self, run: RunRecord) -> RunRecord:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO runs (
                  run_id, software, target, scheduler, task_profile, analysis_recipe, report_mode,
                  status, job_name, account, input_dir, run_dir, inputs_dir, submit_dir, raw_results_dir,
                  parsed_dir, figures_dir, report_dir, input_file, recommended_queue, recommended_ppn,
                  recommended_walltime, queue, ppn, walltime, job_id, remote_dir, submit_command,
                  manifest_json, analysis_json, live_monitor_json, last_error, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run.run_id,
                    run.software,
                    run.target,
                    run.scheduler,
                    run.task_profile,
                    run.analysis_recipe,
                    run.report_mode,
                    run.status,
                    run.job_name,
                    run.account,
                    run.input_dir,
                    run.run_dir,
                    run.inputs_dir,
                    run.submit_dir,
                    run.raw_results_dir,
                    run.parsed_dir,
                    run.figures_dir,
                    run.report_dir,
                    run.input_file,
                    run.recommended_queue,
                    run.recommended_ppn,
                    run.recommended_walltime,
                    run.queue,
                    run.ppn,
                    run.walltime,
                    run.job_id,
                    run.remote_dir,
                    run.submit_command,
                    _dump_json(run.manifest),
                    _dump_json(run.analysis),
                    _dump_json(run.live_monitor),
                    run.last_error,
                    run.created_at,
                    run.updated_at,
                ),
            )
        return run

    def update_run(self, run: RunRecord) -> RunRecord:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE runs SET
                  software = ?, target = ?, scheduler = ?, task_profile = ?, analysis_recipe = ?, report_mode = ?,
                  status = ?, job_name = ?, account = ?, input_dir = ?, run_dir = ?, inputs_dir = ?, submit_dir = ?,
                  raw_results_dir = ?, parsed_dir = ?, figures_dir = ?, report_dir = ?, input_file = ?,
                  recommended_queue = ?, recommended_ppn = ?, recommended_walltime = ?, queue = ?, ppn = ?, walltime = ?,
                  job_id = ?, remote_dir = ?, submit_command = ?, manifest_json = ?, analysis_json = ?, live_monitor_json = ?, last_error = ?,
                  created_at = ?, updated_at = ?
                WHERE run_id = ?
                """,
                (
                    run.software,
                    run.target,
                    run.scheduler,
                    run.task_profile,
                    run.analysis_recipe,
                    run.report_mode,
                    run.status,
                    run.job_name,
                    run.account,
                    run.input_dir,
                    run.run_dir,
                    run.inputs_dir,
                    run.submit_dir,
                    run.raw_results_dir,
                    run.parsed_dir,
                    run.figures_dir,
                    run.report_dir,
                    run.input_file,
                    run.recommended_queue,
                    run.recommended_ppn,
                    run.recommended_walltime,
                    run.queue,
                    run.ppn,
                    run.walltime,
                    run.job_id,
                    run.remote_dir,
                    run.submit_command,
                    _dump_json(run.manifest),
                    _dump_json(run.analysis),
                    _dump_json(run.live_monitor),
                    run.last_error,
                    run.created_at,
                    run.updated_at,
                    run.run_id,
                ),
            )
        return run

    def get_run(self, run_id: str) -> RunRecord:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        if row is None:
            raise RuntimeError(f"Unknown run: {run_id}")
        return _run_from_row(row)

    def list_runs(
        self,
        *,
        statuses: list[str] | None = None,
        software: str | None = None,
    ) -> list[RunRecord]:
        clauses: list[str] = []
        params: list[Any] = []
        if statuses:
            placeholders = ", ".join("?" for _ in statuses)
            clauses.append(f"status IN ({placeholders})")
            params.extend(statuses)
        if software:
            clauses.append("software = ?")
            params.append(software)
        query = "SELECT * FROM runs"
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY created_at DESC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [_run_from_row(row) for row in rows]

    def add_event(
        self,
        run_id: str,
        *,
        event_type: str,
        status: str,
        message: str,
        payload: dict[str, Any] | None = None,
    ) -> RunEvent:
        created_at = _utcnow()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO run_events (run_id, event_type, status, message, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (run_id, event_type, status, message, _dump_json(payload or {}), created_at),
            )
            event_id = int(cursor.lastrowid)
        return RunEvent(
            event_id=event_id,
            run_id=run_id,
            event_type=event_type,
            status=status,
            message=message,
            payload=payload or {},
            created_at=created_at,
        )

    def list_events(self, run_id: str) -> list[RunEvent]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM run_events WHERE run_id = ? ORDER BY event_id ASC",
                (run_id,),
            ).fetchall()
        return [
            RunEvent(
                event_id=int(row["event_id"]),
                run_id=str(row["run_id"]),
                event_type=str(row["event_type"]),
                status=str(row["status"]),
                message=str(row["message"]),
                payload=_load_json(row["payload_json"]),
                created_at=str(row["created_at"]),
            )
            for row in rows
        ]

    def create_approval_request(self, run_id: str, *, action: str, note: str) -> ApprovalRequest:
        if action not in APPROVAL_ACTION_VALUES:
            raise RuntimeError(f"Unsupported approval action: {action}")
        created_at = _utcnow()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO approval_requests (run_id, action, status, note, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (run_id, action, "pending", note, created_at),
            )
            approval_id = int(cursor.lastrowid)
        return ApprovalRequest(
            approval_id=approval_id,
            run_id=run_id,
            action=action,
            status="pending",
            note=note,
            resolved_note=None,
            created_at=created_at,
            resolved_at=None,
        )

    def get_latest_approval(self, run_id: str, action: str) -> ApprovalRequest | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM approval_requests
                WHERE run_id = ? AND action = ?
                ORDER BY approval_id DESC
                LIMIT 1
                """,
                (run_id, action),
            ).fetchone()
        return _approval_from_row(row) if row else None

    def resolve_approval(self, approval_id: int, *, status: str, resolved_note: str | None) -> ApprovalRequest:
        if status not in {"approved", "rejected"}:
            raise RuntimeError(f"Unsupported approval resolution: {status}")
        resolved_at = _utcnow()
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE approval_requests
                SET status = ?, resolved_note = ?, resolved_at = ?
                WHERE approval_id = ?
                """,
                (status, resolved_note, resolved_at, approval_id),
            )
            row = conn.execute(
                "SELECT * FROM approval_requests WHERE approval_id = ?",
                (approval_id,),
            ).fetchone()
        if row is None:
            raise RuntimeError(f"Unknown approval request: {approval_id}")
        return _approval_from_row(row)

    def list_approvals(self, run_id: str) -> list[ApprovalRequest]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM approval_requests WHERE run_id = ? ORDER BY approval_id DESC",
                (run_id,),
            ).fetchall()
        return [_approval_from_row(row) for row in rows]

    def upsert_artifact(
        self,
        run_id: str,
        *,
        kind: str,
        path: str,
        label: str,
        metadata: dict[str, Any] | None = None,
    ) -> ArtifactRecord:
        created_at = _utcnow()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO artifacts (run_id, kind, path, label, metadata_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id, path) DO UPDATE SET
                  kind = excluded.kind,
                  label = excluded.label,
                  metadata_json = excluded.metadata_json
                """,
                (run_id, kind, path, label, _dump_json(metadata or {}), created_at),
            )
            row = conn.execute(
                "SELECT * FROM artifacts WHERE run_id = ? AND path = ?",
                (run_id, path),
            ).fetchone()
        if row is None:
            raise RuntimeError(f"Could not load artifact {path!r} for run {run_id}")
        return _artifact_from_row(row)

    def list_artifacts(self, run_id: str) -> list[ArtifactRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM artifacts WHERE run_id = ? ORDER BY artifact_id ASC",
                (run_id,),
            ).fetchall()
        return [_artifact_from_row(row) for row in rows]

    def upsert_step_metric(
        self,
        run_id: str,
        *,
        step_index: int,
        observed_at: str,
        duration_seconds: float | None,
        source: str,
        step_energy: float | None,
        step_temperature: float | None,
    ) -> RunStepMetric:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO run_step_metrics (
                  run_id, step_index, observed_at, duration_seconds, source, step_energy, step_temperature
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id, step_index) DO UPDATE SET
                  observed_at = excluded.observed_at,
                  duration_seconds = excluded.duration_seconds,
                  source = excluded.source,
                  step_energy = COALESCE(excluded.step_energy, run_step_metrics.step_energy),
                  step_temperature = COALESCE(excluded.step_temperature, run_step_metrics.step_temperature)
                """,
                (run_id, step_index, observed_at, duration_seconds, source, step_energy, step_temperature),
            )
            row = conn.execute(
                """
                SELECT * FROM run_step_metrics
                WHERE run_id = ? AND step_index = ?
                """,
                (run_id, step_index),
            ).fetchone()
        if row is None:
            raise RuntimeError(f"Could not load step metric {step_index} for run {run_id}")
        return _step_metric_from_row(row)

    def list_step_metrics(self, run_id: str, *, limit: int | None = None, descending: bool = False) -> list[RunStepMetric]:
        direction = "DESC" if descending else "ASC"
        query = f"SELECT * FROM run_step_metrics WHERE run_id = ? ORDER BY step_index {direction}"
        params: list[Any] = [run_id]
        if limit is not None:
            query += " LIMIT ?"
            params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        metrics = [_step_metric_from_row(row) for row in rows]
        if descending:
            return metrics
        return metrics

    def upsert_analysis_job(self, run_id: str, *, status: str, error: str | None = None) -> None:
        now = _utcnow()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT analysis_id FROM analysis_jobs WHERE run_id = ? ORDER BY analysis_id DESC LIMIT 1",
                (run_id,),
            ).fetchone()
            if row is None:
                conn.execute(
                    """
                    INSERT INTO analysis_jobs (run_id, status, error, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (run_id, status, error, now, now),
                )
            else:
                conn.execute(
                    """
                    UPDATE analysis_jobs SET status = ?, error = ?, updated_at = ?
                    WHERE analysis_id = ?
                    """,
                    (status, error, now, int(row["analysis_id"])),
                )

    def upsert_report_draft(self, run_id: str, *, status: str, path: str) -> None:
        now = _utcnow()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT report_id FROM report_drafts WHERE run_id = ? ORDER BY report_id DESC LIMIT 1",
                (run_id,),
            ).fetchone()
            if row is None:
                conn.execute(
                    """
                    INSERT INTO report_drafts (run_id, status, path, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (run_id, status, path, now, now),
                )
            else:
                conn.execute(
                    """
                    UPDATE report_drafts SET status = ?, path = ?, updated_at = ?
                    WHERE report_id = ?
                    """,
                    (status, path, now, int(row["report_id"])),
                )

    def acquire_worker_lease(self, *, lease_name: str, owner_id: str, ttl_seconds: int) -> bool:
        now = _utcnow()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT owner_id, heartbeat_at FROM worker_leases WHERE lease_name = ?",
                (lease_name,),
            ).fetchone()
            if row is None:
                conn.execute(
                    """
                    INSERT INTO worker_leases (lease_name, owner_id, acquired_at, heartbeat_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (lease_name, owner_id, now, now),
                )
                conn.commit()
                return True
            heartbeat = _parse_timestamp(str(row["heartbeat_at"]))
            if (dt.datetime.now(dt.timezone.utc) - heartbeat).total_seconds() <= ttl_seconds and str(row["owner_id"]) != owner_id:
                conn.rollback()
                return False
            conn.execute(
                """
                UPDATE worker_leases SET owner_id = ?, acquired_at = ?, heartbeat_at = ?
                WHERE lease_name = ?
                """,
                (owner_id, now, now, lease_name),
            )
            conn.commit()
        return True

    def heartbeat_worker_lease(self, *, lease_name: str, owner_id: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE worker_leases SET heartbeat_at = ?
                WHERE lease_name = ? AND owner_id = ?
                """,
                (_utcnow(), lease_name, owner_id),
            )

    def release_worker_lease(self, *, lease_name: str, owner_id: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM worker_leases WHERE lease_name = ? AND owner_id = ?",
                (lease_name, owner_id),
            )


class CP2KWorkflowAdapter:
    name = "cp2k"
    download_patterns = [
        "job.pbs",
        "*.inp",
        "*.out",
        "*.o*",
        "*.e*",
        "*.log",
        "*.restart",
        "*.wfn",
        "*.ener",
        "*.xyz",
    ]

    def create_run(
        self,
        broker: NetBroker,
        repo: RunRepository,
        spec: RunSpec,
    ) -> RunRecord:
        target = broker.config.target(spec.target)
        if target.kind != "hpc":
            raise RuntimeError(f"Target {spec.target} is not an HPC target")
        if self.name not in supported_templates(spec.target):
            raise RuntimeError(f"Software {self.name!r} is not supported for target {spec.target}")

        input_dir = Path(spec.input_dir).expanduser().resolve()
        if not input_dir.exists() or not input_dir.is_dir():
            raise RuntimeError(f"Input directory not found: {input_dir}")

        selected_input = self._resolve_input_file(input_dir, spec.input_file)
        ensured = broker.ensure(spec.target)
        if not ensured.ok:
            raise RuntimeError(ensured.message or f"Could not prepare {spec.target}")
        snapshot = broker.scheduler_snapshot(spec.target, account=spec.account)
        defaults = {item["software"]: item for item in template_defaults(target, snapshot)}[self.name]
        recommended_queue = defaults.get("recommended_queue")
        if not recommended_queue:
            raise RuntimeError(f"No queue recommendation is available for {self.name} on {spec.target}")
        recommended_ppn = int(defaults.get("recommended_ppn") or defaults["default_ppn"])
        recommended_walltime = defaults.get("recommended_walltime")
        scheduler = infer_scheduler(target.submit_command, target.scheduler)

        run_id = _build_run_id()
        workspace_root = input_dir.parent / "runs"
        run_dir = workspace_root / run_id
        inputs_dir = run_dir / "inputs"
        submit_dir = run_dir / "submit"
        raw_results_dir = run_dir / "raw_results"
        parsed_dir = run_dir / "parsed"
        figures_dir = run_dir / "figures"
        report_dir = run_dir / "report"
        for path in (inputs_dir, submit_dir, raw_results_dir, parsed_dir, figures_dir, report_dir):
            path.mkdir(parents=True, exist_ok=True)

        _copy_tree_contents(input_dir, inputs_dir)
        copied_input = selected_input.replace("\\", "/")
        validate_generated_inputs(spec.target, software=self.name, local_dir=inputs_dir, input_file=copied_input)
        input_text = (inputs_dir / copied_input).read_text(encoding="utf-8", errors="replace")
        aimd_metadata = _parse_cp2k_aimd_metadata(input_text)
        manifest = {
            "input_source": str(input_dir),
            "inputs": sorted(_relative_files(inputs_dir)),
        }
        created_at = _utcnow()
        run = RunRecord(
            run_id=run_id,
            software=self.name,
            target=spec.target,
            scheduler=scheduler,
            task_profile=spec.task_profile,
            analysis_recipe=spec.analysis_recipe,
            report_mode=spec.report_mode,
            status="awaiting_submit_approval",
            job_name=_normalize_job_name(spec.job_name or input_dir.name),
            account=spec.account,
            input_dir=str(input_dir),
            run_dir=str(run_dir),
            inputs_dir=str(inputs_dir),
            submit_dir=str(submit_dir),
            raw_results_dir=str(raw_results_dir),
            parsed_dir=str(parsed_dir),
            figures_dir=str(figures_dir),
            report_dir=str(report_dir),
            input_file=copied_input,
            recommended_queue=recommended_queue,
            recommended_ppn=recommended_ppn,
            recommended_walltime=recommended_walltime,
            queue=recommended_queue,
            ppn=recommended_ppn,
            walltime=recommended_walltime,
            manifest=manifest,
            live_monitor=_initial_live_monitor(
                scheduler_state="not_submitted",
                is_aimd=aimd_metadata["is_aimd"],
                target_steps=aimd_metadata["target_steps"],
                health_state="queued",
                health_message="Waiting for submission approval.",
            ),
            created_at=created_at,
            updated_at=created_at,
        )
        repo.insert_run(run)
        repo.add_event(
            run.run_id,
            event_type="run.created",
            status=run.status,
            message="Created automation run",
            payload={
                "software": run.software,
                "target": run.target,
                "queue": run.queue,
                "ppn": run.ppn,
            },
        )
        repo.create_approval_request(run.run_id, action="submit", note="Run is ready to submit.")
        repo.add_event(
            run.run_id,
            event_type="approval.requested",
            status=run.status,
            message="Submission approval requested",
            payload={"action": "submit"},
        )
        return run

    def monitor_live_progress(self, run: RunRecord, repo: RunRepository, broker: NetBroker) -> RunRecord:
        live = _normalize_live_monitor(run.live_monitor)
        live["scheduler_state"] = run.status
        if run.input_file:
            input_path = Path(run.inputs_dir) / run.input_file
            if input_path.exists():
                metadata = _parse_cp2k_aimd_metadata(input_path.read_text(encoding="utf-8", errors="replace"))
                if metadata["is_aimd"]:
                    live["is_aimd"] = True
                    if live.get("target_steps") is None:
                        live["target_steps"] = metadata["target_steps"]
        if not live.get("is_aimd"):
            live["health_message"] = "No live progress yet."
            run.live_monitor = live
            run.updated_at = _utcnow()
            repo.update_run(run)
            return run

        remote_files = _probe_remote_monitor_files(broker, run, self.download_patterns)
        previous_files = live.get("remote_files") or {}
        changed = _remote_file_stats_changed(previous_files, remote_files)
        if changed:
            raw_dir = Path(run.raw_results_dir)
            raw_dir.mkdir(parents=True, exist_ok=True)
            monitor_patterns = self._monitor_fetch_patterns(remote_files)
            command = broker.build_fetch_command(
                run.target,
                remote_path=f"{run.remote_dir}/",
                local_path=f"{raw_dir}/",
                account=run.account,
                includes=monitor_patterns,
            )
            result = broker.runner.run(command, timeout=30)
            if result.returncode != 0:
                detail = (result.stderr or result.stdout).strip() or f"exit {result.returncode}"
                return self._apply_monitor_warning(
                    run,
                    repo,
                    live,
                    health_state="warning",
                    health_message=f"Could not refresh live outputs: {detail}",
                    remote_files=remote_files,
                )

        snapshot = _parse_cp2k_live_snapshot(Path(run.raw_results_dir))
        now = _utcnow()
        step_advanced = False
        previous_step = int(live.get("current_step") or 0)
        current_step = snapshot["current_step"]
        if current_step is not None and current_step > previous_step:
            delta = current_step - previous_step
            duration = None
            if live.get("last_progress_at"):
                elapsed = (_parse_timestamp(now) - _parse_timestamp(str(live["last_progress_at"]))).total_seconds()
                if elapsed >= 0:
                    duration = elapsed / delta
            for step_index in range(previous_step + 1, current_step + 1):
                repo.upsert_step_metric(
                    run.run_id,
                    step_index=step_index,
                    observed_at=now,
                    duration_seconds=duration,
                    source=snapshot["progress_source"] or "unknown",
                    step_energy=snapshot["step_energy"] if step_index == current_step else None,
                    step_temperature=snapshot["step_temperature"] if step_index == current_step else None,
                )
            live["last_progress_at"] = now
            live["last_step_duration_seconds"] = duration
            step_advanced = True
            repo.add_event(
                run.run_id,
                event_type="run.monitor_progress",
                status=run.status,
                message=f"Observed ionic step {current_step}",
                payload={
                    "step_index": current_step,
                    "source": snapshot["progress_source"] or "unknown",
                },
            )

        metrics = repo.list_step_metrics(run.run_id)
        durations = [item.duration_seconds for item in metrics if item.duration_seconds is not None]
        average_duration = (sum(durations) / len(durations)) if durations else None
        latest_metric = metrics[-1] if metrics else None
        live["remote_files"] = remote_files
        live["progress_source"] = snapshot["progress_source"]
        live["current_step"] = current_step or previous_step or None
        live["progress_percent"] = _progress_percent(live.get("current_step"), live.get("target_steps"))
        live["average_step_duration_seconds"] = average_duration
        live["estimated_remaining_seconds"] = _estimate_remaining_seconds(
            live.get("target_steps"),
            live.get("current_step"),
            average_duration,
        )
        live["last_output_update_at"] = _remote_files_last_update(remote_files)
        live["energy_file_path"] = snapshot["energy_file_path"]
        live["main_output_path"] = snapshot["main_output_path"]
        live["stdout_path"] = snapshot["stdout_path"]
        if latest_metric and live.get("last_step_duration_seconds") is None:
            live["last_step_duration_seconds"] = latest_metric.duration_seconds
        observed_step = _safe_int(live.get("current_step"))

        warnings = snapshot["warnings"]
        if warnings:
            health_state = "warning"
            health_message = warnings[0]
        elif observed_step > 0:
            if _live_monitor_is_stalled(live, now):
                health_state = "stalled"
                health_message = "No new ionic step has been observed for longer than the monitoring threshold."
            else:
                health_state = "healthy"
                health_message = f"Observed ionic step {observed_step}."
        else:
            health_state = "no_output_yet"
            health_message = "Scheduler is running but no parseable AIMD progress has been observed yet."

        previous_health = str(live.get("health_state") or "")
        previous_message = str(live.get("health_message") or "")
        live["health_state"] = health_state
        live["health_message"] = health_message
        run.live_monitor = live
        run.updated_at = now
        repo.update_run(run)
        if health_state in {"warning", "stalled"} and (health_state != previous_health or health_message != previous_message):
            repo.add_event(
                run.run_id,
                event_type="run.monitor_warning",
                status=run.status,
                message=health_message,
                payload={"health_state": health_state},
            )
        elif step_advanced:
            # progress event already emitted above
            pass
        return run

    def _apply_monitor_warning(
        self,
        run: RunRecord,
        repo: RunRepository,
        live: dict[str, Any],
        *,
        health_state: str,
        health_message: str,
        remote_files: dict[str, dict[str, Any]],
    ) -> RunRecord:
        previous_health = str(live.get("health_state") or "")
        previous_message = str(live.get("health_message") or "")
        live["remote_files"] = remote_files
        live["health_state"] = health_state
        live["health_message"] = health_message
        run.live_monitor = live
        run.updated_at = _utcnow()
        repo.update_run(run)
        if health_state != previous_health or health_message != previous_message:
            repo.add_event(
                run.run_id,
                event_type="run.monitor_warning",
                status=run.status,
                message=health_message,
                payload={"health_state": health_state},
            )
        return run

    def render_submission_bundle(self, run: RunRecord) -> tuple[str, str]:
        submit_dir = Path(run.submit_dir)
        _reset_directory(submit_dir)
        _copy_tree_contents(Path(run.inputs_dir), submit_dir)
        validate_generated_inputs(run.target, software=self.name, local_dir=submit_dir, input_file=run.input_file)
        return render_generated_script(
            run.target,
            software=self.name,
            job_name=run.job_name,
            queue=run.queue or "",
            ppn=int(run.ppn or 0),
            walltime=run.walltime,
            input_file=run.input_file,
        )

    def analyze_outputs(self, run: RunRecord, repo: RunRepository) -> AnalysisResult:
        raw_dir = Path(run.raw_results_dir)
        outputs = sorted(path for path in raw_dir.rglob("*.out") if path.is_file() and path.stat().st_size > 0)
        if not outputs:
            outputs = sorted(path for path in raw_dir.rglob("*.o*") if path.is_file() and path.stat().st_size > 0)
        output_file = outputs[0] if outputs else None
        if output_file is None:
            raise RuntimeError("No CP2K output (*.out or PBS stdout) was downloaded")

        text = output_file.read_text(encoding="utf-8", errors="replace")
        energies = [
            float(match.group(1))
            for match in re.finditer(
                r"ENERGY\|.*?:\s+(-?\d+(?:\.\d+)?(?:[Ee][+-]?\d+)?)",
                text,
            )
        ]
        final_energy = energies[-1] if energies else None
        program_ended = "PROGRAM ENDED AT" in text or "PROGRAM STOPPED IN" in text
        warnings: list[str] = []
        if "SCF run NOT converged" in text:
            warnings.append("SCF did not converge")
        if "ABORT" in text:
            warnings.append("CP2K reported an abort")
        if "error while loading shared libraries" in text:
            warnings.append("CP2K binary failed to load required shared libraries")
        success = program_ended and not warnings
        summary = (
            "CP2K run completed and produced a parseable output."
            if success
            else "CP2K run finished with warnings or incomplete output."
        )

        parsed_path = Path(run.parsed_dir) / "analysis.json"
        figure_path = Path(run.figures_dir) / "energy-summary.svg"
        analysis = AnalysisResult(
            recipe=run.analysis_recipe,
            success=success,
            output_file=str(output_file),
            program_ended=program_ended,
            final_energy=final_energy,
            energy_series=energies,
            warnings=warnings,
            summary=summary,
            figure_paths=[str(figure_path)],
        )
        parsed_payload = asdict(analysis)
        ensure_parent(parsed_path)
        parsed_path.write_text(_dump_json(parsed_payload, pretty=True), encoding="utf-8")
        _write_energy_svg(figure_path, energies, final_energy)
        repo.upsert_artifact(run.run_id, kind="parsed", path=str(parsed_path), label="analysis.json")
        repo.upsert_artifact(run.run_id, kind="figure", path=str(figure_path), label="Energy Summary")
        return analysis

    def draft_report(self, run: RunRecord, analysis: AnalysisResult, repo: RunRepository) -> str:
        report_path = Path(run.report_dir) / "report.md"
        figure_refs = []
        for path in analysis.figure_paths:
            rel = os.path.relpath(path, run.report_dir)
            figure_refs.append(f"![{Path(path).stem}]({rel})")

        warnings_text = "\n".join(f"- {item}" for item in analysis.warnings) if analysis.warnings else "- None"
        final_energy = f"{analysis.final_energy:.12f}" if analysis.final_energy is not None else "N/A"
        content = "\n".join(
            [
                f"# Run Report: {run.job_name}",
                "",
                "## Run Summary",
                "",
                f"- Run ID: `{run.run_id}`",
                f"- Software: `{run.software}`",
                f"- Target: `{run.target}`",
                f"- Scheduler: `{run.scheduler}`",
                f"- Queue: `{run.queue or '-'}`",
                f"- PPN: `{run.ppn or '-'}`",
                f"- Job ID: `{run.job_id or '-'}`",
                f"- Remote Dir: `{run.remote_dir or '-'}`",
                f"- Success: `{analysis.success}`",
                "",
                "## Inputs",
                "",
                f"- Main input file: `{run.input_file or '-'}`",
                f"- Analysis recipe: `{run.analysis_recipe}`",
                "",
                "## Key Results",
                "",
                f"- Program ended cleanly: `{analysis.program_ended}`",
                f"- Final total energy: `{final_energy}`",
                f"- Number of energy points: `{len(analysis.energy_series)}`",
                "",
                "## Warnings",
                "",
                warnings_text,
                "",
                "## Figures",
                "",
                *(figure_refs or ["No figures were generated."]),
                "",
                "## Suggested Next Steps",
                "",
                "- Review warnings before trusting downstream interpretation.",
                "- If this run is acceptable, approve report finalization to mark it completed.",
            ]
        )
        ensure_parent(report_path)
        report_path.write_text(content, encoding="utf-8")
        repo.upsert_artifact(run.run_id, kind="report", path=str(report_path), label="Markdown Report")
        return str(report_path)

    def _monitor_fetch_patterns(self, remote_files: dict[str, dict[str, Any]]) -> list[str]:
        names = set(remote_files.keys())
        if any(name.endswith(".ener") for name in names):
            return ["*.ener", "*.o*", "*.e*"]
        if any(name.endswith(".out") for name in names):
            return ["*.out", "*.o*", "*.e*"]
        return ["*.o*", "*.e*"]

    def _resolve_input_file(self, input_dir: Path, requested: str | None) -> str:
        if requested and requested.strip():
            normalized = requested.strip()
            path = input_dir / normalized
            if not path.exists():
                raise RuntimeError(f"Selected CP2K input file does not exist: {normalized}")
            return normalized
        matches = sorted(str(path.relative_to(input_dir)) for path in input_dir.rglob("*.inp"))
        if not matches:
            raise RuntimeError("CP2K automation requires at least one .inp file")
        if len(matches) > 1:
            raise RuntimeError(
                "Multiple CP2K .inp files were found; pass --input-file to choose one explicitly"
            )
        return matches[0]


class AutomationService:
    def __init__(
        self,
        broker: NetBroker,
        *,
        repo: RunRepository | None = None,
    ) -> None:
        self.broker = broker
        self.repo = repo or RunRepository()
        self._worker_owner = f"{os.getpid()}-{uuid.uuid4().hex[:8]}"

    def create_run(self, spec: RunSpec) -> RunRecord:
        workflow = self._workflow_for(spec.software)
        return workflow.create_run(self.broker, self.repo, spec)

    def list_runs(
        self,
        *,
        statuses: list[str] | None = None,
        software: str | None = None,
    ) -> list[dict[str, Any]]:
        runs = self.repo.list_runs(statuses=statuses, software=software)
        return [self._serialize_run(run) for run in runs]

    def get_run_detail(self, run_id: str) -> dict[str, Any]:
        run = self.repo.get_run(run_id)
        report_path = Path(run.report_dir) / "report.md"
        report_text = report_path.read_text(encoding="utf-8") if report_path.exists() else None
        live_curves = _load_cp2k_live_curves(run)
        artifacts = []
        for artifact in self.repo.list_artifacts(run_id):
            payload = asdict(artifact)
            payload["url"] = f"/api/runs/{run_id}/artifacts/{artifact.artifact_id}"
            artifacts.append(payload)
        return {
            "run": self._serialize_run(run),
            "events": [asdict(event) for event in self.repo.list_events(run_id)],
            "approvals": [asdict(item) for item in self.repo.list_approvals(run_id)],
            "artifacts": artifacts,
            "live_monitor": run.live_monitor,
            "step_metrics": [asdict(item) for item in self.repo.list_step_metrics(run_id, limit=20, descending=True)],
            "live_curves": live_curves,
            "report_text": report_text,
        }

    def open_artifact(self, run_id: str, artifact_id: int) -> ArtifactRecord:
        for artifact in self.repo.list_artifacts(run_id):
            if artifact.artifact_id == artifact_id:
                return artifact
        raise RuntimeError(f"Unknown artifact {artifact_id} for run {run_id}")

    def approve(self, run_id: str, *, action: str, note: str | None = None) -> RunRecord:
        run = self.repo.get_run(run_id)
        approval = self.repo.get_latest_approval(run_id, action)
        if approval is None or approval.status != "pending":
            raise RuntimeError(f"No pending {action!r} approval exists for run {run_id}")
        self.repo.resolve_approval(approval.approval_id, status="approved", resolved_note=note)
        self.repo.add_event(
            run_id,
            event_type="approval.approved",
            status=run.status,
            message=f"Approved action {action}",
            payload={"action": action, "note": note or ""},
        )
        if action in {"submit", "retry"}:
            run.status = "draft"
            run.updated_at = _utcnow()
            run.last_error = None
            self.repo.update_run(run)
            return self.process_submit(run_id)
        if action == "finalize-report":
            run.status = "completed"
            run.updated_at = _utcnow()
            self.repo.update_run(run)
            self.repo.add_event(
                run_id,
                event_type="report.finalized",
                status=run.status,
                message="Marked run completed after report approval",
                payload={},
            )
            self.repo.upsert_report_draft(run_id, status="finalized", path=str(Path(run.report_dir) / "report.md"))
            return run
        raise RuntimeError(f"Unsupported approval action: {action}")

    def cancel(self, run_id: str, *, note: str | None = None) -> RunRecord:
        run = self.repo.get_run(run_id)
        if run.status in {"completed", "cancelled"}:
            return run
        run.status = "cancelled"
        run.updated_at = _utcnow()
        self.repo.update_run(run)
        self.repo.add_event(
            run_id,
            event_type="run.cancelled",
            status=run.status,
            message="Cancelled run",
            payload={"note": note or ""},
        )
        return run

    def request_retry(self, run_id: str, *, note: str | None = None) -> RunRecord:
        run = self.repo.get_run(run_id)
        if run.status not in {"submit_failed", "stalled", "download_failed", "analysis_failed"}:
            raise RuntimeError(f"Run {run_id} is not in a retryable state")
        latest = self.repo.get_latest_approval(run_id, "retry")
        if latest is None or latest.status != "pending":
            self.repo.create_approval_request(run_id, action="retry", note=note or "Retry requested.")
        run.status = "awaiting_retry_approval"
        run.updated_at = _utcnow()
        self.repo.update_run(run)
        self.repo.add_event(
            run_id,
            event_type="approval.requested",
            status=run.status,
            message="Retry approval requested",
            payload={"action": "retry", "note": note or ""},
        )
        return run

    def process_submit(self, run_id: str) -> RunRecord:
        run = self.repo.get_run(run_id)
        if run.status not in {"draft", "awaiting_retry_approval", "awaiting_submit_approval"}:
            raise RuntimeError(f"Run {run_id} cannot be submitted from status {run.status}")
        workflow = self._workflow_for(run.software)
        run.status = "submitting"
        run.updated_at = _utcnow()
        self.repo.update_run(run)
        self.repo.add_event(
            run_id,
            event_type="run.submitting",
            status=run.status,
            message="Submitting run to remote scheduler",
            payload={"queue": run.queue, "ppn": run.ppn},
        )
        try:
            script_name, script_content = workflow.render_submission_bundle(run)
            submit_dir = Path(run.submit_dir)
            (submit_dir / script_name).write_text(script_content, encoding="utf-8")
            result = self.broker.submit_task_directory(
                run.target,
                submit_dir,
                queue=run.queue,
                job_name=run.job_name,
                account=run.account,
            )
        except Exception as exc:
            run.status = "submit_failed"
            run.last_error = str(exc)
            run.updated_at = _utcnow()
            self.repo.update_run(run)
            self.repo.add_event(
                run_id,
                event_type="run.submit_failed",
                status=run.status,
                message=str(exc),
                payload={},
            )
            raise
        run = self._apply_submission_result(run, result)
        self.repo.add_event(
            run_id,
            event_type="run.submitted",
            status=run.status,
            message="Scheduler accepted the job",
            payload={"job_id": run.job_id, "remote_dir": run.remote_dir},
        )
        return run

    def poll_runs(self, run_id: str | None = None) -> list[RunRecord]:
        runs = [self.repo.get_run(run_id)] if run_id else self.repo.list_runs(statuses=["queued", "running", "submitting"])
        updated: list[RunRecord] = []
        for run in runs:
            if not run.job_id:
                continue
            previous_status = run.status
            previous_last_error = run.last_error
            previous_live = _dump_json(run.live_monitor)
            status = self._fetch_job_status(run)
            next_status = previous_status
            live = _normalize_live_monitor(run.live_monitor)
            live["scheduler_state"] = status.state
            if status.state == "queued":
                next_status = "queued"
                run.last_error = None
                live["health_state"] = "queued"
                live["health_message"] = "Job is queued in the scheduler."
            elif status.state == "running":
                next_status = "running"
                run.last_error = None
                if live.get("health_state") in {"queued", "running", "", None}:
                    live["health_state"] = "running"
                    live["health_message"] = "Job is running; waiting for parseable AIMD progress."
            elif status.state == "completed":
                next_status = "postprocessing"
                run.last_error = None
                live["health_message"] = "Scheduler marked the job completed; waiting for postprocessing."
            elif status.state in {"failed", "unknown"}:
                next_status = "stalled"
                run.last_error = status.detail or f"Scheduler reported {status.raw_state or status.state}"
                live["health_state"] = "stalled"
                live["health_message"] = run.last_error
            run.live_monitor = live
            if next_status != run.status:
                run.status = next_status
                run.updated_at = _utcnow()
                self.repo.update_run(run)
                self.repo.add_event(
                    run.run_id,
                    event_type="run.polled",
                    status=run.status,
                    message=f"Scheduler state is {status.state}",
                    payload={"raw_state": status.raw_state, "detail": status.detail or ""},
                )
            elif previous_last_error != run.last_error or previous_live != _dump_json(run.live_monitor):
                run.updated_at = _utcnow()
                self.repo.update_run(run)
            updated.append(run)
        return updated

    def monitor_live_runs(self, run_id: str | None = None) -> list[RunRecord]:
        runs = [self.repo.get_run(run_id)] if run_id else self.repo.list_runs(statuses=["running"])
        updated: list[RunRecord] = []
        for run in runs:
            if run.status != "running":
                updated.append(run)
                continue
            try:
                monitored = self._workflow_for(run.software).monitor_live_progress(run, self.repo, self.broker)
                updated.append(monitored)
            except Exception as exc:
                live = _normalize_live_monitor(run.live_monitor)
                previous_health = str(live.get("health_state") or "")
                previous_message = str(live.get("health_message") or "")
                live["scheduler_state"] = run.status
                live["health_state"] = "warning"
                live["health_message"] = f"Live monitor failed: {exc}"
                run.live_monitor = live
                run.updated_at = _utcnow()
                self.repo.update_run(run)
                if live["health_state"] != previous_health or live["health_message"] != previous_message:
                    self.repo.add_event(
                        run.run_id,
                        event_type="run.monitor_warning",
                        status=run.status,
                        message=live["health_message"],
                        payload={"health_state": "warning"},
                    )
                updated.append(run)
        return updated

    def download_runs(self, run_id: str | None = None) -> list[RunRecord]:
        runs = [self.repo.get_run(run_id)] if run_id else self.repo.list_runs(statuses=["postprocessing"])
        updated: list[RunRecord] = []
        for run in runs:
            if not run.remote_dir:
                continue
            try:
                try:
                    ensured = self.broker.ensure(run.target)
                    if not ensured.ok:
                        self.repo.add_event(
                            run.run_id,
                            event_type="run.ensure_warning",
                            status=run.status,
                            message=ensured.message or f"Pre-download ensure was not ready for {run.target}",
                            payload={},
                        )
                except Exception as exc:
                    self.repo.add_event(
                        run.run_id,
                        event_type="run.ensure_warning",
                        status=run.status,
                        message=str(exc),
                        payload={},
                    )
                raw_dir = Path(run.raw_results_dir)
                raw_dir.mkdir(parents=True, exist_ok=True)
                command = self.broker.build_fetch_command(
                    run.target,
                    remote_path=f"{run.remote_dir}/",
                    local_path=f"{raw_dir}/",
                    account=run.account,
                    includes=self._workflow_for(run.software).download_patterns,
                )
                result = self.broker.runner.run(command)
                if result.returncode != 0:
                    detail = (result.stderr or result.stdout).strip() or f"exit {result.returncode}"
                    raise RuntimeError(detail)
                files = sorted(_relative_files(raw_dir))
                output_like = [path for path in files if path.endswith(".out") or re.search(r"\.o\d+$", path)]
                if not output_like:
                    raise RuntimeError("Downloaded result set does not contain any CP2K output-like file")
                run.manifest["raw_results"] = files
                run.updated_at = _utcnow()
                self.repo.update_run(run)
                for item in files:
                    self.repo.upsert_artifact(
                        run.run_id,
                        kind="raw",
                        path=str(raw_dir / item),
                        label=item,
                    )
                self.repo.add_event(
                    run.run_id,
                    event_type="run.downloaded",
                    status=run.status,
                    message="Downloaded remote result files",
                    payload={"count": len(files)},
                )
                updated.append(run)
            except Exception as exc:
                run.status = "download_failed"
                run.last_error = str(exc)
                run.updated_at = _utcnow()
                self.repo.update_run(run)
                self.repo.add_event(
                    run.run_id,
                    event_type="run.download_failed",
                    status=run.status,
                    message=str(exc),
                    payload={},
                )
                if run_id:
                    raise
        return updated

    def analyze_runs(self, run_id: str | None = None) -> list[RunRecord]:
        runs = [self.repo.get_run(run_id)] if run_id else self.repo.list_runs(statuses=["postprocessing"])
        updated: list[RunRecord] = []
        for run in runs:
            if run.analysis:
                updated.append(run)
                continue
            try:
                workflow = self._workflow_for(run.software)
                self.repo.upsert_analysis_job(run.run_id, status="running")
                analysis = workflow.analyze_outputs(run, self.repo)
                run.analysis = asdict(analysis)
                run.updated_at = _utcnow()
                self.repo.update_run(run)
                self.repo.upsert_analysis_job(run.run_id, status="completed")
                self.repo.add_event(
                    run.run_id,
                    event_type="run.analyzed",
                    status=run.status,
                    message="Completed automated analysis",
                    payload={"success": analysis.success},
                )
                updated.append(run)
            except Exception as exc:
                self.repo.upsert_analysis_job(run.run_id, status="failed", error=str(exc))
                run.status = "analysis_failed"
                run.last_error = str(exc)
                run.updated_at = _utcnow()
                self.repo.update_run(run)
                self.repo.add_event(
                    run.run_id,
                    event_type="run.analysis_failed",
                    status=run.status,
                    message=str(exc),
                    payload={},
                )
                if run_id:
                    raise
        return updated

    def draft_reports(self, run_id: str | None = None) -> list[RunRecord]:
        runs = [self.repo.get_run(run_id)] if run_id else self.repo.list_runs(statuses=["postprocessing"])
        updated: list[RunRecord] = []
        for run in runs:
            if not run.analysis:
                continue
            latest = self.repo.get_latest_approval(run.run_id, "finalize-report")
            if latest is not None and latest.status == "pending":
                updated.append(run)
                continue
            workflow = self._workflow_for(run.software)
            analysis = AnalysisResult(**run.analysis)
            report_path = workflow.draft_report(run, analysis, self.repo)
            self.repo.upsert_report_draft(run.run_id, status="pending", path=report_path)
            self.repo.create_approval_request(
                run.run_id,
                action="finalize-report",
                note="Report is ready for review and finalization.",
            )
            run.status = "awaiting_report_approval"
            run.updated_at = _utcnow()
            self.repo.update_run(run)
            self.repo.add_event(
                run.run_id,
                event_type="report.drafted",
                status=run.status,
                message="Generated report draft",
                payload={"path": report_path},
            )
            updated.append(run)
        return updated

    def worker_once(self) -> dict[str, Any]:
        lease_name = "default-worker"
        if not self.repo.acquire_worker_lease(lease_name=lease_name, owner_id=self._worker_owner, ttl_seconds=90):
            raise RuntimeError("Another worker instance already holds the automation lease")
        try:
            self.repo.heartbeat_worker_lease(lease_name=lease_name, owner_id=self._worker_owner)
            submitted: list[str] = []
            for run in self.repo.list_runs(statuses=["draft"]):
                try:
                    self.process_submit(run.run_id)
                    submitted.append(run.run_id)
                except Exception:
                    continue
            polled = [run.run_id for run in self.poll_runs()]
            monitored = [run.run_id for run in self.monitor_live_runs()]
            downloaded = [run.run_id for run in self.download_runs()]
            analyzed = [run.run_id for run in self.analyze_runs()]
            reported: list[str] = []
            for run in self.repo.list_runs(statuses=["postprocessing"]):
                if not run.analysis:
                    continue
                try:
                    reported.extend(item.run_id for item in self.draft_reports(run.run_id))
                except Exception:
                    continue
            self.repo.heartbeat_worker_lease(lease_name=lease_name, owner_id=self._worker_owner)
            return {
                "submitted": submitted,
                "polled": polled,
                "monitored": monitored,
                "downloaded": downloaded,
                "analyzed": analyzed,
                "reported": reported,
            }
        finally:
            self.repo.release_worker_lease(lease_name=lease_name, owner_id=self._worker_owner)

    def worker_loop(self, *, interval: float) -> None:
        while True:
            try:
                self.worker_once()
            except Exception:
                pass
            time.sleep(interval)

    def _apply_submission_result(self, run: RunRecord, result: SubmissionResult) -> RunRecord:
        run.job_id = result.job_id
        run.remote_dir = result.remote_dir
        run.submit_command = result.submit_command
        run.queue = result.queue
        run.scheduler = result.scheduler
        run.status = "queued"
        run.updated_at = _utcnow()
        run.last_error = None
        live = _normalize_live_monitor(run.live_monitor)
        live["scheduler_state"] = "queued"
        live["health_state"] = "queued"
        live["health_message"] = "Job is queued in the scheduler."
        run.live_monitor = live
        self.repo.update_run(run)
        return run

    def _fetch_job_status(self, run: RunRecord) -> SchedulerJobStatus:
        if not run.job_id:
            return SchedulerJobStatus(job_id="-", state="unknown", raw_state="", found=False, detail="Run has not been submitted")
        target = self.broker.config.target(run.target)
        scheduler = infer_scheduler(target.submit_command, target.scheduler)
        command = self.broker.build_login_command(
            run.target,
            account=run.account,
            extra=[build_remote_job_status_command(scheduler, run.job_id)],
        )
        result = self.broker.runner.run(command, timeout=30)
        if result.returncode != 0 and not result.stdout.strip() and not result.stderr.strip():
            return SchedulerJobStatus(job_id=run.job_id, state="unknown", raw_state="", found=False, detail=f"exit {result.returncode}")
        return parse_remote_job_status(scheduler, run.job_id, result.stdout or result.stderr)

    def _workflow_for(self, software: str) -> CP2KWorkflowAdapter:
        if software == "cp2k":
            return CP2KWorkflowAdapter()
        raise RuntimeError(f"Automation workflow is not implemented for {software!r}")

    def _serialize_run(self, run: RunRecord) -> dict[str, Any]:
        payload = asdict(run)
        payload["approvals"] = [asdict(item) for item in self.repo.list_approvals(run.run_id)]
        payload["artifacts"] = [asdict(item) for item in self.repo.list_artifacts(run.run_id)]
        payload["step_metrics"] = [asdict(item) for item in self.repo.list_step_metrics(run.run_id, limit=20, descending=True)]
        return payload


def build_remote_job_status_command(scheduler: str, job_id: str) -> str:
    if scheduler == "pbs":
        script = "\n".join(
            [
                "set +e",
                f"job_id={shlex.quote(job_id)}",
                "if payload=$(qstat -xf \"$job_id\" 2>/dev/null); then",
                f"  printf '%s\\n%s\\n' {shlex.quote(REMOTE_STATUS_MARKER + 'PBS_TEXT')} \"$payload\"",
                "  exit 0",
                "fi",
                "if payload=$(qstat \"$job_id\" 2>/dev/null); then",
                f"  printf '%s\\n%s\\n' {shlex.quote(REMOTE_STATUS_MARKER + 'PBS_TEXT')} \"$payload\"",
                "  exit 0",
                "fi",
                f"printf '%s\\n' {shlex.quote(REMOTE_STATUS_MARKER + 'MISSING')}",
            ]
        )
        return "/bin/bash -lc " + shlex.quote(script)
    if scheduler == "slurm":
        return (
            "/bin/bash -lc "
            + json.dumps(
                "\n".join(
                    [
                        "set +e",
                        f"job_id={job_id!r}",
                        "if payload=$(squeue -h -j \"$job_id\" -o '%T|%i' 2>/dev/null); then",
                        "  if [ -n \"$payload\" ]; then",
                        f"    printf '%s\\n%s\\n' {REMOTE_STATUS_MARKER + 'SLURM_QUEUE'!r} \"$payload\"",
                        "    exit 0",
                        "  fi",
                        "fi",
                        "if payload=$(sacct -n -P -j \"$job_id\" -o State,JobIDRaw 2>/dev/null | head -n 20); then",
                        "  if [ -n \"$payload\" ]; then",
                        f"    printf '%s\\n%s\\n' {REMOTE_STATUS_MARKER + 'SLURM_ACCT'!r} \"$payload\"",
                        "    exit 0",
                        "  fi",
                        "fi",
                        f"printf '%s\\n' {REMOTE_STATUS_MARKER + 'MISSING'!r}",
                    ]
                )
            )
        )
    raise RuntimeError(f"Unsupported scheduler: {scheduler}")


def parse_remote_job_status(scheduler: str, job_id: str, raw_output: str) -> SchedulerJobStatus:
    lines = raw_output.splitlines()
    marker = next((line for line in lines if line.startswith(REMOTE_STATUS_MARKER)), REMOTE_STATUS_MARKER + "MISSING")
    payload = "\n".join(line for line in lines if not line.startswith(REMOTE_STATUS_MARKER)).strip()
    if marker.endswith("MISSING"):
        return SchedulerJobStatus(job_id=job_id, state="unknown", raw_state="", found=False, detail="Job no longer appears in scheduler output")
    if scheduler == "pbs":
        if marker.endswith("PBS_JSON"):
            return _parse_pbs_job_status_json(job_id, payload)
        return _parse_pbs_job_status_text(job_id, payload)
    if scheduler == "slurm":
        if marker.endswith("SLURM_QUEUE"):
            return _parse_slurm_job_status_queue(job_id, payload)
        return _parse_slurm_job_status_acct(job_id, payload)
    raise RuntimeError(f"Unsupported scheduler: {scheduler}")


def _parse_pbs_job_status_json(job_id: str, payload: str) -> SchedulerJobStatus:
    try:
        data = json.loads(payload or "{}")
    except json.JSONDecodeError:
        return SchedulerJobStatus(job_id=job_id, state="unknown", raw_state="", detail="Invalid PBS JSON payload")
    jobs = data.get("Jobs") or data.get("Job") or data.get("jobs") or {}
    if isinstance(jobs, dict):
        attrs = next(iter(jobs.values()), {})
        raw_state = str(attrs.get("job_state") or "")
        return SchedulerJobStatus(job_id=job_id, state=_map_pbs_state(raw_state), raw_state=raw_state)
    return SchedulerJobStatus(job_id=job_id, state="unknown", raw_state="", detail="Missing PBS job payload")


def _parse_pbs_job_status_text(job_id: str, payload: str) -> SchedulerJobStatus:
    match = re.search(r"job_state\s*=\s*([A-Za-z])", payload)
    if not match:
        match = re.search(r"<job_state>([A-Za-z])</job_state>", payload)
    if not match:
        match = re.search(rf"^{re.escape(job_id)}\s+\S+\s+\S+\s+\S+\s+([A-Za-z])\s+\S+", payload, flags=re.MULTILINE)
    raw_state = match.group(1) if match else ""
    return SchedulerJobStatus(job_id=job_id, state=_map_pbs_state(raw_state), raw_state=raw_state)


def _parse_slurm_job_status_queue(job_id: str, payload: str) -> SchedulerJobStatus:
    first = payload.splitlines()[0] if payload.splitlines() else ""
    raw_state = first.split("|", 1)[0].strip()
    return SchedulerJobStatus(job_id=job_id, state=_map_slurm_state(raw_state), raw_state=raw_state)


def _parse_slurm_job_status_acct(job_id: str, payload: str) -> SchedulerJobStatus:
    for line in payload.splitlines():
        parts = [item.strip() for item in line.split("|", 1)]
        if len(parts) != 2:
            continue
        raw_state, raw_job_id = parts
        if raw_job_id == job_id:
            return SchedulerJobStatus(job_id=job_id, state=_map_slurm_state(raw_state), raw_state=raw_state)
    first = payload.splitlines()[0] if payload.splitlines() else ""
    raw_state = first.split("|", 1)[0].strip() if first else ""
    return SchedulerJobStatus(job_id=job_id, state=_map_slurm_state(raw_state), raw_state=raw_state)


def _map_pbs_state(raw_state: str) -> str:
    state = raw_state.strip().upper()
    if state in {"Q", "H", "W", "T"}:
        return "queued"
    if state in {"R", "B", "E"}:
        return "running"
    if state in {"F", "C", "X"}:
        return "completed"
    return "unknown"


def _map_slurm_state(raw_state: str) -> str:
    state = raw_state.strip().upper()
    if not state:
        return "unknown"
    if state.startswith(("PENDING", "CONFIGURING")):
        return "queued"
    if state.startswith(("RUNNING", "COMPLETING")):
        return "running"
    if state.startswith("COMPLETED"):
        return "completed"
    if state.startswith(("FAILED", "CANCELLED", "TIMEOUT", "NODE_FAIL", "OUT_OF_MEMORY", "BOOT_FAIL")):
        return "failed"
    return "unknown"


def _artifact_from_row(row: sqlite3.Row) -> ArtifactRecord:
    return ArtifactRecord(
        artifact_id=int(row["artifact_id"]),
        run_id=str(row["run_id"]),
        kind=str(row["kind"]),
        path=str(row["path"]),
        label=str(row["label"]),
        metadata=_load_json(row["metadata_json"]),
        created_at=str(row["created_at"]),
    )


def _approval_from_row(row: sqlite3.Row) -> ApprovalRequest:
    return ApprovalRequest(
        approval_id=int(row["approval_id"]),
        run_id=str(row["run_id"]),
        action=str(row["action"]),
        status=str(row["status"]),
        note=str(row["note"]),
        resolved_note=str(row["resolved_note"]) if row["resolved_note"] is not None else None,
        created_at=str(row["created_at"]),
        resolved_at=str(row["resolved_at"]) if row["resolved_at"] is not None else None,
    )


def _step_metric_from_row(row: sqlite3.Row) -> RunStepMetric:
    return RunStepMetric(
        metric_id=int(row["metric_id"]),
        run_id=str(row["run_id"]),
        step_index=int(row["step_index"]),
        observed_at=str(row["observed_at"]),
        duration_seconds=float(row["duration_seconds"]) if row["duration_seconds"] is not None else None,
        source=str(row["source"]),
        step_energy=float(row["step_energy"]) if row["step_energy"] is not None else None,
        step_temperature=float(row["step_temperature"]) if row["step_temperature"] is not None else None,
    )


def _run_from_row(row: sqlite3.Row) -> RunRecord:
    return RunRecord(
        run_id=str(row["run_id"]),
        software=str(row["software"]),
        target=str(row["target"]),
        scheduler=str(row["scheduler"]),
        task_profile=str(row["task_profile"]),
        analysis_recipe=str(row["analysis_recipe"]),
        report_mode=str(row["report_mode"]),
        status=str(row["status"]),
        job_name=str(row["job_name"]),
        account=str(row["account"]),
        input_dir=str(row["input_dir"]),
        run_dir=str(row["run_dir"]),
        inputs_dir=str(row["inputs_dir"]),
        submit_dir=str(row["submit_dir"]),
        raw_results_dir=str(row["raw_results_dir"]),
        parsed_dir=str(row["parsed_dir"]),
        figures_dir=str(row["figures_dir"]),
        report_dir=str(row["report_dir"]),
        input_file=str(row["input_file"]) if row["input_file"] is not None else None,
        recommended_queue=str(row["recommended_queue"]) if row["recommended_queue"] is not None else None,
        recommended_ppn=int(row["recommended_ppn"]) if row["recommended_ppn"] is not None else None,
        recommended_walltime=str(row["recommended_walltime"]) if row["recommended_walltime"] is not None else None,
        queue=str(row["queue"]) if row["queue"] is not None else None,
        ppn=int(row["ppn"]) if row["ppn"] is not None else None,
        walltime=str(row["walltime"]) if row["walltime"] is not None else None,
        job_id=str(row["job_id"]) if row["job_id"] is not None else None,
        remote_dir=str(row["remote_dir"]) if row["remote_dir"] is not None else None,
        submit_command=str(row["submit_command"]) if row["submit_command"] is not None else None,
        manifest=_load_json(row["manifest_json"]),
        analysis=_load_json(row["analysis_json"]),
        live_monitor=_load_json(row["live_monitor_json"]) if "live_monitor_json" in row.keys() else {},
        last_error=str(row["last_error"]) if row["last_error"] is not None else None,
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def _dump_json(payload: dict[str, Any], *, pretty: bool = False) -> str:
    if pretty:
        return json.dumps(payload, ensure_ascii=False, indent=2)
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


def _load_json(value: Any) -> dict[str, Any]:
    text = str(value or "").strip()
    if not text:
        return {}
    return json.loads(text)


def _utcnow() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def _parse_timestamp(value: str) -> dt.datetime:
    return dt.datetime.fromisoformat(value)


def _build_run_id() -> str:
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    return f"{stamp}-{uuid.uuid4().hex[:8]}"


def _normalize_job_name(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", value.strip())
    cleaned = cleaned.strip(".-")
    return cleaned or "job"


def _initial_live_monitor(
    *,
    scheduler_state: str,
    is_aimd: bool,
    target_steps: int | None,
    health_state: str,
    health_message: str,
) -> dict[str, Any]:
    return {
        "scheduler_state": scheduler_state,
        "health_state": health_state,
        "health_message": health_message,
        "progress_source": None,
        "target_steps": target_steps,
        "current_step": None,
        "progress_percent": 0.0 if target_steps else None,
        "last_step_duration_seconds": None,
        "average_step_duration_seconds": None,
        "last_progress_at": None,
        "last_output_update_at": None,
        "estimated_remaining_seconds": None,
        "stdout_path": None,
        "main_output_path": None,
        "energy_file_path": None,
        "is_aimd": bool(is_aimd),
        "remote_files": {},
    }


def _normalize_live_monitor(payload: dict[str, Any] | None) -> dict[str, Any]:
    base = _initial_live_monitor(
        scheduler_state="unknown",
        is_aimd=False,
        target_steps=None,
        health_state="queued",
        health_message="No live progress yet.",
    )
    for key, value in (payload or {}).items():
        base[key] = value
    return base


def _parse_cp2k_aimd_metadata(text: str) -> dict[str, Any]:
    in_motion = False
    in_md = False
    target_steps: int | None = None
    for raw_line in text.splitlines():
        line = re.split(r"[!#]", raw_line, 1)[0].strip()
        if not line:
            continue
        upper = line.upper()
        if upper.startswith("&MOTION"):
            in_motion = True
            continue
        if in_motion and upper.startswith("&END") and "MOTION" in upper:
            in_md = False
            in_motion = False
            continue
        if in_motion and upper.startswith("&MD"):
            in_md = True
            continue
        if in_md and upper.startswith("&END") and "MD" in upper:
            in_md = False
            continue
        if in_motion and in_md and upper.startswith("STEPS"):
            match = re.search(r"\bSTEPS\s+(\d+)", upper)
            if match:
                target_steps = int(match.group(1))
    return {"is_aimd": in_motion or in_md or bool(re.search(r"(?is)&MOTION\b.*&MD\b", text)), "target_steps": target_steps}


def _probe_remote_monitor_files(
    broker: NetBroker,
    run: RunRecord,
    patterns: list[str],
) -> dict[str, dict[str, Any]]:
    if not run.remote_dir:
        return {}
    command = broker.build_login_command(
        run.target,
        account=run.account,
        extra=[build_remote_monitor_probe_command(run.remote_dir, patterns)],
    )
    result = broker.runner.run(command, timeout=30)
    if result.returncode != 0 and not (result.stdout or result.stderr).strip():
        return {}
    payload = result.stdout or result.stderr
    stats: dict[str, dict[str, Any]] = {}
    for line in payload.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("__NETBROKER_MONITOR__"):
            continue
        parts = stripped.split("|", 2)
        if len(parts) != 3:
            continue
        rel_path, raw_size, raw_mtime = parts
        stats[rel_path] = {
            "size": _safe_int(raw_size),
            "mtime": _safe_int(raw_mtime),
            "remote_path": f"{run.remote_dir.rstrip('/')}/{rel_path}",
        }
    return stats


def build_remote_monitor_probe_command(remote_dir: str, patterns: list[str]) -> str:
    script = "\n".join(
        [
            "import glob",
            "import os",
            "import sys",
            "base = os.path.expanduser(sys.argv[1])",
            "patterns = sys.argv[2:]",
            "if not os.path.isdir(base):",
            "    raise SystemExit(0)",
            "seen = set()",
            "for pattern in patterns:",
            "    for path in sorted(glob.glob(os.path.join(base, pattern))):",
            "        if not os.path.isfile(path):",
            "            continue",
            "        rel = os.path.relpath(path, base)",
            "        if rel in seen:",
            "            continue",
            "        seen.add(rel)",
            "        stat_result = os.stat(path)",
            "        print(f\"{rel}|{stat_result.st_size}|{int(stat_result.st_mtime)}\")",
        ]
    )
    arguments = " ".join(shlex.quote(item) for item in [remote_dir, *patterns])
    return "python3 -c " + shlex.quote(script) + " " + arguments


def _remote_file_stats_changed(previous: dict[str, dict[str, Any]], current: dict[str, dict[str, Any]]) -> bool:
    if set(previous) != set(current):
        return True
    for key, value in current.items():
        old = previous.get(key) or {}
        if int(old.get("size") or 0) != int(value.get("size") or 0):
            return True
        if int(old.get("mtime") or 0) != int(value.get("mtime") or 0):
            return True
    return False


def _remote_files_last_update(remote_files: dict[str, dict[str, Any]]) -> str | None:
    if not remote_files:
        return None
    last_epoch = max(int(item.get("mtime") or 0) for item in remote_files.values())
    if last_epoch <= 0:
        return None
    return dt.datetime.fromtimestamp(last_epoch, tz=dt.timezone.utc).isoformat()


def _parse_cp2k_live_snapshot(raw_dir: Path) -> dict[str, Any]:
    ener_files = sorted(path for path in raw_dir.rglob("*.ener") if path.is_file() and path.stat().st_size > 0)
    if ener_files:
        step_index, step_energy, step_temperature = _parse_cp2k_ener_file(ener_files[0])
        warnings = _collect_warning_messages([ener_files[0], *_candidate_output_files(raw_dir)])
        return {
            "progress_source": "ener",
            "current_step": step_index,
            "step_energy": step_energy,
            "step_temperature": step_temperature,
            "energy_file_path": str(ener_files[0]),
            "main_output_path": _first_path_str(path for path in raw_dir.rglob("*.out") if path.is_file()),
            "stdout_path": _first_path_str(path for path in raw_dir.rglob("*.o*") if path.is_file()),
            "warnings": warnings,
        }
    outputs = _candidate_output_files(raw_dir)
    if outputs:
        text = outputs[0].read_text(encoding="utf-8", errors="replace")
        current_step = _parse_cp2k_output_step(text)
        warnings = _collect_warning_messages(outputs)
        is_stdout = bool(re.search(r"\.o\d+$", outputs[0].name))
        return {
            "progress_source": "stdout" if is_stdout else "main_output",
            "current_step": current_step,
            "step_energy": None,
            "step_temperature": None,
            "energy_file_path": None,
            "main_output_path": str(outputs[0]) if outputs[0].suffix == ".out" else None,
            "stdout_path": str(outputs[0]) if outputs[0].suffix != ".out" else None,
            "warnings": warnings,
        }
    return {
        "progress_source": None,
        "current_step": None,
        "step_energy": None,
        "step_temperature": None,
        "energy_file_path": None,
        "main_output_path": None,
        "stdout_path": None,
        "warnings": [],
    }


def _candidate_output_files(raw_dir: Path) -> list[Path]:
    outputs = sorted(path for path in raw_dir.rglob("*.out") if path.is_file() and path.stat().st_size > 0)
    if outputs:
        return outputs
    return sorted(path for path in raw_dir.rglob("*.o*") if path.is_file() and path.stat().st_size > 0)


def _parse_cp2k_ener_file(path: Path) -> tuple[int | None, float | None, float | None]:
    last_step: int | None = None
    last_energy: float | None = None
    last_temperature: float | None = None
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split()
        if not parts or not parts[0].lstrip("+-").isdigit():
            continue
        last_step = _safe_int(parts[0])
        if len(parts) > 3:
            last_temperature = _safe_float(parts[3])
        if len(parts) > 4:
            last_energy = _safe_float(parts[4])
    return last_step, last_energy, last_temperature


def _parse_cp2k_ener_series(path: Path) -> list[dict[str, float]]:
    series: list[dict[str, float]] = []
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split()
        if not parts or not parts[0].lstrip("+-").isdigit():
            continue
        step_index = _safe_int(parts[0])
        temperature = _safe_float(parts[3]) if len(parts) > 3 else None
        energy = _safe_float(parts[4]) if len(parts) > 4 else None
        series.append(
            {
                "step_index": float(step_index),
                "temperature": temperature if temperature is not None else float("nan"),
                "energy": energy if energy is not None else float("nan"),
            }
        )
    return series


def _load_cp2k_live_curves(run: RunRecord, *, max_points: int = 400) -> dict[str, Any]:
    if run.software != "cp2k":
        return {"energy_points": [], "temperature_points": []}
    energy_path = str((run.live_monitor or {}).get("energy_file_path") or "").strip()
    path = Path(energy_path) if energy_path else None
    if not path or not path.exists():
        candidates = sorted(Path(run.raw_results_dir).rglob("*.ener"))
        path = candidates[0] if candidates else None
    if path is None or not path.exists():
        return {"energy_points": [], "temperature_points": []}
    series = _parse_cp2k_ener_series(path)
    if not series:
        return {"energy_points": [], "temperature_points": []}
    stride = max(1, len(series) // max_points)
    sampled = series[::stride]
    if sampled[-1] is not series[-1]:
        sampled.append(series[-1])
    energy_points = [
        {"step_index": int(point["step_index"]), "value": point["energy"]}
        for point in sampled
        if point["energy"] == point["energy"]
    ]
    temperature_points = [
        {"step_index": int(point["step_index"]), "value": point["temperature"]}
        for point in sampled
        if point["temperature"] == point["temperature"]
    ]
    return {
        "energy_points": energy_points,
        "temperature_points": temperature_points,
        "source_path": str(path),
        "sample_size": len(sampled),
        "total_points": len(series),
    }


def _parse_cp2k_output_step(text: str) -> int | None:
    patterns = [
        r"\bSTEP NUMBER\s+(\d+)",
        r"\bMD\|\s+Step number\s+(\d+)",
        r"\bSTEP NO\.\s+(\d+)",
        r"\bInformations at step\s+(\d+)",
    ]
    matches: list[int] = []
    for pattern in patterns:
        matches.extend(int(item) for item in re.findall(pattern, text, flags=re.IGNORECASE))
    return max(matches) if matches else None


def _collect_warning_messages(paths: list[Path]) -> list[str]:
    warnings: list[str] = []
    for path in paths:
        text = path.read_text(encoding="utf-8", errors="replace")
        if "SCF run NOT converged" in text and "SCF did not converge" not in warnings:
            warnings.append("SCF did not converge")
        if "ABORT" in text and "CP2K reported an abort" not in warnings:
            warnings.append("CP2K reported an abort")
        if "error while loading shared libraries" in text and "CP2K binary failed to load required shared libraries" not in warnings:
            warnings.append("CP2K binary failed to load required shared libraries")
    return warnings


def _progress_percent(current_step: Any, target_steps: Any) -> float | None:
    current = _safe_int(current_step)
    total = _safe_int(target_steps)
    if total <= 0 or current <= 0:
        return None
    return round(min(100.0, current / total * 100.0), 2)


def _estimate_remaining_seconds(target_steps: Any, current_step: Any, average_step_duration: float | None) -> float | None:
    total = _safe_int(target_steps)
    current = _safe_int(current_step)
    if total <= 0 or current <= 0 or average_step_duration is None:
        return None
    remaining_steps = max(total - current, 0)
    return remaining_steps * average_step_duration


def _live_monitor_is_stalled(live: dict[str, Any], now_iso: str) -> bool:
    last_progress_at = live.get("last_progress_at")
    if not last_progress_at:
        return False
    average = _safe_float(live.get("average_step_duration_seconds"))
    threshold = max((10 * average) if average and average > 0 else 0, 1800.0)
    elapsed = (_parse_timestamp(now_iso) - _parse_timestamp(str(last_progress_at))).total_seconds()
    return elapsed > threshold


def _first_path_str(items) -> str | None:
    for item in items:
        return str(item)
    return None


def _safe_int(value: Any) -> int:
    try:
        return int(str(value).strip())
    except Exception:
        return 0


def _safe_float(value: Any) -> float | None:
    try:
        return float(str(value).strip())
    except Exception:
        return None


def _copy_tree_contents(source: Path, destination: Path) -> None:
    for item in source.iterdir():
        target = destination / item.name
        if item.is_dir():
            shutil.copytree(item, target, dirs_exist_ok=True)
        else:
            ensure_parent(target)
            shutil.copy2(item, target)


def _reset_directory(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)


def _relative_files(root: Path) -> list[str]:
    return [
        str(path.relative_to(root))
        for path in sorted(root.rglob("*"))
        if path.is_file()
    ]


def _write_energy_svg(path: Path, energies: list[float], final_energy: float | None) -> None:
    ensure_parent(path)
    width = 640
    height = 360
    if not energies:
        svg = "\n".join(
            [
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
                '<rect width="100%" height="100%" fill="#f7f4ea"/>',
                '<text x="40" y="80" font-family="Georgia, serif" font-size="24" fill="#2f241f">CP2K Energy Summary</text>',
                '<text x="40" y="130" font-family="Georgia, serif" font-size="18" fill="#5a4a42">No energy series was detected.</text>',
                "</svg>",
            ]
        )
        path.write_text(svg, encoding="utf-8")
        return

    padding_left = 70
    padding_top = 40
    chart_width = width - 110
    chart_height = height - 110
    minimum = min(energies)
    maximum = max(energies)
    span = maximum - minimum or 1.0
    points: list[str] = []
    for index, value in enumerate(energies):
        x = padding_left + (chart_width * index / max(len(energies) - 1, 1))
        y = padding_top + chart_height - ((value - minimum) / span * chart_height)
        points.append(f"{x:.2f},{y:.2f}")
    final_text = f"{final_energy:.12f}" if final_energy is not None else "N/A"
    svg = "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
            '<rect width="100%" height="100%" fill="#f7f4ea"/>',
            f'<text x="{padding_left}" y="24" font-family="Georgia, serif" font-size="20" fill="#2f241f">CP2K Energy Trajectory</text>',
            f'<line x1="{padding_left}" y1="{padding_top + chart_height}" x2="{padding_left + chart_width}" y2="{padding_top + chart_height}" stroke="#6b5a52" stroke-width="2"/>',
            f'<line x1="{padding_left}" y1="{padding_top}" x2="{padding_left}" y2="{padding_top + chart_height}" stroke="#6b5a52" stroke-width="2"/>',
            f'<polyline fill="none" stroke="#0f766e" stroke-width="3" points="{" ".join(points)}"/>',
            f'<text x="{padding_left}" y="{height - 32}" font-family="Georgia, serif" font-size="14" fill="#5a4a42">steps: {len(energies)}</text>',
            f'<text x="{padding_left + 180}" y="{height - 32}" font-family="Georgia, serif" font-size="14" fill="#5a4a42">final energy: {final_text}</text>',
            "</svg>",
        ]
    )
    path.write_text(svg, encoding="utf-8")
