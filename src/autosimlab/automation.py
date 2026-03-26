from __future__ import annotations

import copy
import datetime as dt
import json
import math
import os
import re
import shlex
import shutil
import sqlite3
import statistics
import time
import uuid
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from .cp2k import (
    Cp2kAnalysisService,
    Cp2kLaunchService,
    Cp2kMonitorService,
    Cp2kRestartService,
    Cp2kTaskRepository,
)
from .cp2k.launcher import render_pack_string
from .cp2k.parsers import (
    parse_cp2k_cell_table,
    parse_cp2k_ener_table,
    parse_cp2k_main_out,
    parse_cp2k_stress_table,
    parse_cp2k_xyz_forces,
)
from .job_templates import (
    normalize_walltime_for_scheduler,
    render_generated_script,
    supported_templates,
    template_defaults,
    validate_generated_inputs,
)
from .monitoring import (
    MONITOR_SCHEMA_VERSION,
    detect_cp2k_monitor_context,
    evaluate_task_definition_health,
    monitor_schema,
)
from .models import SubmissionResult
from .orchestrator import AutoSimLabBroker
from .scheduler import infer_scheduler
from .system import dumps_json, ensure_parent, migrated_app_support_file


DEFAULT_RUNS_DB_PATH = migrated_app_support_file("runs.sqlite3")
RUN_STATUS_VALUES = frozenset(
    {
        "draft",
        "awaiting_submit_approval",
        "submitting",
        "queued",
        "running",
        "cancelling",
        "completed",
        "submit_failed",
        "stalled",
        "awaiting_retry_approval",
        "cancelled",
    }
)
APPROVAL_ACTION_VALUES = frozenset({"submit", "retry"})
APPROVAL_STATUS_VALUES = frozenset({"pending", "approved", "rejected"})
REMOTE_STATUS_MARKER = "__AUTOSIMLAB_JOB_STATE__:"
SCHEDULER_UNKNOWN_GRACE_POLLS = 1
SCHEDULER_MISSING_RETRY_ATTEMPTS = 1
SCHEDULER_MISSING_RETRY_DELAY_SECONDS = 1.0
FINAL_SYNC_REMOTE_STABILITY_ATTEMPTS = 3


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
    queue: str | None = None
    ppn: int | None = None
    walltime: str | None = None
    project_id: str | None = None
    project_name: str | None = None
    project_source: str | None = None
    input_source: str | None = None


@dataclass
class ImportedRunSpec:
    software: str
    target: str
    job_id: str
    remote_dir: str
    task_profile: str | None = None
    input_file: str | None = None
    job_name: str | None = None
    account: str = "default"
    queue: str | None = None
    ppn: int | None = None
    walltime: str | None = None
    project_id: str | None = None
    project_name: str | None = None
    project_source: str | None = None
    input_source: str | None = None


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
class ApprovalRequest:
    approval_id: int
    run_id: str
    attempt_index: int
    action: str
    status: str
    note: str
    resolved_note: str | None
    created_at: str
    resolved_at: str | None
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass
class RunStepMetric:
    metric_id: int
    run_id: str
    attempt_index: int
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


class DuplicateRunError(RuntimeError):
    def __init__(self, existing_run: RunRecord) -> None:
        self.existing_run = existing_run
        super().__init__(f"Run for job {existing_run.job_id or '-'} on {existing_run.target} is already registered")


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
                  attempt_index INTEGER NOT NULL DEFAULT 0,
                  action TEXT NOT NULL,
                  status TEXT NOT NULL,
                  note TEXT NOT NULL,
                  payload_json TEXT NOT NULL DEFAULT '{}',
                  resolved_note TEXT,
                  created_at TEXT NOT NULL,
                  resolved_at TEXT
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
                  attempt_index INTEGER NOT NULL DEFAULT 0,
                  step_index INTEGER NOT NULL,
                  observed_at TEXT NOT NULL,
                  duration_seconds REAL,
                  source TEXT NOT NULL,
                  step_energy REAL,
                  step_temperature REAL,
                  UNIQUE(run_id, attempt_index, step_index)
                );
                """
            )
            self._ensure_runs_column(conn, "live_monitor_json", "TEXT NOT NULL DEFAULT '{}'")
            self._ensure_approval_requests_column(conn, "payload_json", "TEXT NOT NULL DEFAULT '{}'")
            self._ensure_approval_requests_column(conn, "attempt_index", "INTEGER NOT NULL DEFAULT 0")
            self._migrate_run_step_metrics_table(conn)

    def _ensure_runs_column(self, conn: sqlite3.Connection, name: str, declaration: str) -> None:
        columns = {str(row["name"]) for row in conn.execute("PRAGMA table_info(runs)").fetchall()}
        if name not in columns:
            conn.execute(f"ALTER TABLE runs ADD COLUMN {name} {declaration}")

    def _ensure_approval_requests_column(self, conn: sqlite3.Connection, name: str, declaration: str) -> None:
        columns = {str(row["name"]) for row in conn.execute("PRAGMA table_info(approval_requests)").fetchall()}
        if name not in columns:
            conn.execute(f"ALTER TABLE approval_requests ADD COLUMN {name} {declaration}")

    def _migrate_run_step_metrics_table(self, conn: sqlite3.Connection) -> None:
        columns = {str(row["name"]) for row in conn.execute("PRAGMA table_info(run_step_metrics)").fetchall()}
        if "attempt_index" in columns:
            return
        conn.executescript(
            """
            ALTER TABLE run_step_metrics RENAME TO run_step_metrics_legacy;
            CREATE TABLE run_step_metrics (
              metric_id INTEGER PRIMARY KEY AUTOINCREMENT,
              run_id TEXT NOT NULL,
              attempt_index INTEGER NOT NULL DEFAULT 0,
              step_index INTEGER NOT NULL,
              observed_at TEXT NOT NULL,
              duration_seconds REAL,
              source TEXT NOT NULL,
              step_energy REAL,
              step_temperature REAL,
              UNIQUE(run_id, attempt_index, step_index)
            );
            INSERT INTO run_step_metrics (
              metric_id, run_id, attempt_index, step_index, observed_at, duration_seconds, source, step_energy, step_temperature
            )
            SELECT metric_id, run_id, 0, step_index, observed_at, duration_seconds, source, step_energy, step_temperature
            FROM run_step_metrics_legacy;
            DROP TABLE run_step_metrics_legacy;
            """
        )

    def insert_run(self, run: RunRecord) -> RunRecord:
        _sync_current_attempt_entry(run)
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
        _sync_current_attempt_entry(run)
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

    def get_run_by_target_job_id(self, target: str, job_id: str) -> RunRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM runs
                WHERE target = ? AND job_id = ?
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (target, job_id),
            ).fetchone()
        return _run_from_row(row) if row is not None else None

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

    def delete_run(self, run_id: str) -> RunRecord:
        return self.delete_runs([run_id])[0]

    def delete_runs(self, run_ids: list[str]) -> list[RunRecord]:
        ordered_ids: list[str] = []
        seen: set[str] = set()
        for run_id in run_ids:
            if run_id in seen:
                continue
            seen.add(run_id)
            ordered_ids.append(run_id)
        if not ordered_ids:
            return []
        placeholders = ", ".join("?" for _ in ordered_ids)
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            rows = conn.execute(
                f"SELECT * FROM runs WHERE run_id IN ({placeholders})",
                ordered_ids,
            ).fetchall()
            deleted_by_id = {str(row["run_id"]): _run_from_row(row) for row in rows}
            missing = [run_id for run_id in ordered_ids if run_id not in deleted_by_id]
            if missing:
                conn.rollback()
                raise RuntimeError(f"Unknown run: {missing[0]}")
            conn.execute(f"DELETE FROM run_step_metrics WHERE run_id IN ({placeholders})", ordered_ids)
            conn.execute(f"DELETE FROM approval_requests WHERE run_id IN ({placeholders})", ordered_ids)
            conn.execute(f"DELETE FROM run_events WHERE run_id IN ({placeholders})", ordered_ids)
            conn.execute(f"DELETE FROM runs WHERE run_id IN ({placeholders})", ordered_ids)
            conn.commit()
        return [deleted_by_id[run_id] for run_id in ordered_ids]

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

    def create_approval_request(
        self,
        run_id: str,
        *,
        attempt_index: int = 0,
        action: str,
        note: str,
        payload: dict[str, Any] | None = None,
    ) -> ApprovalRequest:
        if action not in APPROVAL_ACTION_VALUES:
            raise RuntimeError(f"Unsupported approval action: {action}")
        created_at = _utcnow()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO approval_requests (run_id, attempt_index, action, status, note, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (run_id, attempt_index, action, "pending", note, _dump_json(payload or {}), created_at),
            )
            approval_id = int(cursor.lastrowid)
        return ApprovalRequest(
            approval_id=approval_id,
            run_id=run_id,
            attempt_index=attempt_index,
            action=action,
            status="pending",
            note=note,
            payload=payload or {},
            resolved_note=None,
            created_at=created_at,
            resolved_at=None,
        )

    def get_latest_approval(self, run_id: str, action: str, *, attempt_index: int | None = None) -> ApprovalRequest | None:
        with self._connect() as conn:
            if attempt_index is None:
                row = conn.execute(
                    """
                    SELECT * FROM approval_requests
                    WHERE run_id = ? AND action = ?
                    ORDER BY approval_id DESC
                    LIMIT 1
                    """,
                    (run_id, action),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT * FROM approval_requests
                    WHERE run_id = ? AND action = ? AND attempt_index = ?
                    ORDER BY approval_id DESC
                    LIMIT 1
                    """,
                    (run_id, action, attempt_index),
                ).fetchone()
        return _approval_from_row(row) if row else None

    def get_latest_pending_approval(self, run_id: str, action: str) -> ApprovalRequest | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM approval_requests
                WHERE run_id = ? AND action = ? AND status = 'pending'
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

    def update_approval_payload(self, approval_id: int, *, payload: dict[str, Any]) -> ApprovalRequest:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE approval_requests
                SET payload_json = ?
                WHERE approval_id = ?
                """,
                (_dump_json(payload), approval_id),
            )
            row = conn.execute(
                "SELECT * FROM approval_requests WHERE approval_id = ?",
                (approval_id,),
            ).fetchone()
        if row is None:
            raise RuntimeError(f"Unknown approval request: {approval_id}")
        return _approval_from_row(row)

    def list_approvals(self, run_id: str, *, attempt_index: int | None = None) -> list[ApprovalRequest]:
        with self._connect() as conn:
            if attempt_index is None:
                rows = conn.execute(
                    "SELECT * FROM approval_requests WHERE run_id = ? ORDER BY approval_id DESC",
                    (run_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM approval_requests WHERE run_id = ? AND attempt_index = ? ORDER BY approval_id DESC",
                    (run_id, attempt_index),
                ).fetchall()
        return [_approval_from_row(row) for row in rows]

    def upsert_step_metric(
        self,
        run_id: str,
        *,
        attempt_index: int = 0,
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
                  run_id, attempt_index, step_index, observed_at, duration_seconds, source, step_energy, step_temperature
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id, attempt_index, step_index) DO UPDATE SET
                  observed_at = excluded.observed_at,
                  duration_seconds = excluded.duration_seconds,
                  source = excluded.source,
                  step_energy = COALESCE(excluded.step_energy, run_step_metrics.step_energy),
                  step_temperature = COALESCE(excluded.step_temperature, run_step_metrics.step_temperature)
                """,
                (run_id, attempt_index, step_index, observed_at, duration_seconds, source, step_energy, step_temperature),
            )
            row = conn.execute(
                """
                SELECT * FROM run_step_metrics
                WHERE run_id = ? AND attempt_index = ? AND step_index = ?
                """,
                (run_id, attempt_index, step_index),
            ).fetchone()
        if row is None:
            raise RuntimeError(f"Could not load step metric {step_index} for run {run_id}")
        return _step_metric_from_row(row)

    def list_step_metrics(
        self,
        run_id: str,
        *,
        attempt_index: int | None = None,
        limit: int | None = None,
        descending: bool = False,
    ) -> list[RunStepMetric]:
        direction = "DESC" if descending else "ASC"
        query = "SELECT * FROM run_step_metrics WHERE run_id = ?"
        params: list[Any] = [run_id]
        if attempt_index is not None:
            query += " AND attempt_index = ?"
            params.append(attempt_index)
        query += f" ORDER BY step_index {direction}"
        if limit is not None:
            query += " LIMIT ?"
            params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        metrics = [_step_metric_from_row(row) for row in rows]
        if descending:
            return metrics
        return metrics

    def step_metrics_summary(self, run_id: str, *, attempt_index: int | None = None) -> tuple[float | None, RunStepMetric | None]:
        clauses = ["run_id = ?"]
        params: list[Any] = [run_id]
        if attempt_index is not None:
            clauses.append("attempt_index = ?")
            params.append(attempt_index)
        where_clause = " AND ".join(clauses)
        with self._connect() as conn:
            average_row = conn.execute(
                f"""
                SELECT AVG(duration_seconds) AS average_duration_seconds
                FROM run_step_metrics
                WHERE {where_clause} AND duration_seconds IS NOT NULL
                """,
                params,
            ).fetchone()
            latest_row = conn.execute(
                f"""
                SELECT * FROM run_step_metrics
                WHERE {where_clause}
                ORDER BY step_index DESC
                LIMIT 1
                """,
                params,
            ).fetchone()
        average = None if average_row is None else _safe_float(average_row["average_duration_seconds"])
        latest = _step_metric_from_row(latest_row) if latest_row is not None else None
        return average, latest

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
        "*.dos",
        "*.pdos",
        "*.bs",
        "*.bands",
        "*.dat",
        "*.csv",
        "*.cube",
        "*.json",
        "*.xml",
        "*.yaml",
        "*.png",
        "*.svg",
        "*.pdf",
    ]

    def create_run(
        self,
        broker: AutoSimLabBroker,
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
        snapshot = _scheduler_snapshot_for_run(broker, spec.target, account=spec.account)
        defaults = {item["software"]: item for item in template_defaults(target, snapshot)}[self.name]
        recommended_queue = defaults.get("recommended_queue")
        if not recommended_queue:
            raise RuntimeError(f"No queue recommendation is available for {self.name} on {spec.target}")
        recommended_ppn = int(defaults.get("recommended_ppn") or defaults["default_ppn"])
        recommended_walltime = defaults.get("recommended_walltime")
        selected_queue = spec.queue or recommended_queue
        selected_ppn = spec.ppn or recommended_ppn
        scheduler = infer_scheduler(target.submit_command, target.scheduler)
        selected_walltime = normalize_walltime_for_scheduler(scheduler, spec.walltime or recommended_walltime)

        run_id = _build_run_id()
        workspace_root = _local_runs_root(repo)
        run_dir = workspace_root / run_id
        current_attempt_index = 0
        layout = _ensure_attempt_layout(run_dir, current_attempt_index)
        inputs_dir = layout["inputs_dir"]
        submit_dir = layout["submit_dir"]
        raw_results_dir = layout["raw_results_dir"]
        parsed_dir = layout["parsed_dir"]
        figures_dir = layout["figures_dir"]
        report_dir = layout["report_dir"]

        _copy_tree_contents(input_dir, inputs_dir)
        copied_input = selected_input.replace("\\", "/")
        validate_generated_inputs(spec.target, software=self.name, local_dir=inputs_dir, input_file=copied_input)
        input_text = (inputs_dir / copied_input).read_text(encoding="utf-8", errors="replace")
        cp2k_metadata = _cp2k_metadata_from_inputs(inputs_dir, copied_input)
        monitor_context = detect_cp2k_monitor_context(input_text)
        monitor_profile = "cp2k_aimd_default" if monitor_context["monitor_kind"] == "cp2k_aimd" else None
        input_source = _normalize_source_label(spec.input_source or str(input_dir)) or str(input_dir)
        project = _resolve_project_identity(
            repo,
            requested_project_id=spec.project_id,
            requested_project_name=spec.project_name,
            default_project_name=input_dir.name,
            project_source=spec.project_source or input_source,
        )
        manifest = {
            "input_source": input_source,
            "project_id": project["project_id"],
            "project_name": project["project_name"],
            "project_source": project["project_source"],
            "current_attempt_index": current_attempt_index,
            "inputs": sorted(_relative_files(inputs_dir)),
            "submission_history": [],
            "attempts": [],
        }
        _upsert_attempt_entry(
            manifest,
            run_dir,
            current_attempt_index,
            updates={
                "action": "submit",
                "queue": selected_queue,
                "ppn": selected_ppn,
                "walltime": selected_walltime,
            },
        )
        if cp2k_metadata:
            manifest["cp2k"] = cp2k_metadata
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
            queue=selected_queue,
            ppn=selected_ppn,
            walltime=selected_walltime,
            manifest=manifest,
            live_monitor=_initial_live_monitor(
                scheduler_state="not_submitted",
                is_aimd=monitor_context["is_aimd"],
                target_steps=monitor_context["target_steps"],
                health_state="queued",
                health_message="Waiting for submission approval.",
                monitor_profile=monitor_profile,
                ensemble=str(monitor_context.get("ensemble") or "unknown"),
                temperature_target_k=_safe_float(monitor_context.get("temperature_target_k")),
                pressure_target_bar=_safe_float(monitor_context.get("pressure_target_bar")),
                timestep_fs=_safe_float(monitor_context.get("timestep_fs")),
                thermo_timecon_fs=_safe_float(monitor_context.get("thermo_timecon_fs")),
                baro_timecon_fs=_safe_float(monitor_context.get("baro_timecon_fs")),
                max_scf=_safe_int(monitor_context.get("max_scf")) or None,
                atom_count=_safe_int(monitor_context.get("atom_count")) or None,
                monitor_kind=str(monitor_context.get("monitor_kind") or "generic"),
                task_family=str(monitor_context.get("task_family") or "generic"),
                run_type=str(monitor_context.get("run_type") or ""),
            ),
            created_at=created_at,
            updated_at=created_at,
        )
        run.live_monitor = _refresh_monitor_contract(run, run.live_monitor)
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
        repo.create_approval_request(
            run.run_id,
            attempt_index=_current_attempt_index(run),
            action="submit",
            note="Run is ready to submit.",
        )
        repo.add_event(
            run.run_id,
            event_type="approval.requested",
            status=run.status,
            message="Submission approval requested",
            payload={"action": "submit"},
        )
        return run

    def import_run(
        self,
        broker: AutoSimLabBroker,
        repo: RunRepository,
        spec: ImportedRunSpec,
    ) -> RunRecord:
        target = broker.config.target(spec.target)
        if target.kind != "hpc":
            raise RuntimeError(f"Target {spec.target} is not an HPC target")
        if self.name not in supported_templates(spec.target):
            raise RuntimeError(f"Software {self.name!r} is not supported for target {spec.target}")

        existing = repo.get_run_by_target_job_id(spec.target, spec.job_id)
        if existing is not None:
            raise DuplicateRunError(existing)

        ensured = broker.ensure(spec.target)
        if not ensured.ok:
            raise RuntimeError(ensured.message or f"Could not prepare {spec.target}")
        snapshot = _scheduler_snapshot_for_run(broker, spec.target, account=spec.account)
        defaults = {item["software"]: item for item in template_defaults(target, snapshot)}[self.name]
        recommended_queue = defaults.get("recommended_queue")
        recommended_ppn = int(defaults.get("recommended_ppn") or defaults["default_ppn"])
        recommended_walltime = defaults.get("recommended_walltime")
        scheduler = infer_scheduler(target.submit_command, target.scheduler)

        run_id = _build_run_id()
        run_root = _imported_runs_root(repo) / run_id
        current_attempt_index = 0
        layout = _ensure_attempt_layout(run_root, current_attempt_index)
        inputs_dir = layout["inputs_dir"]
        submit_dir = layout["submit_dir"]
        raw_results_dir = layout["raw_results_dir"]
        parsed_dir = layout["parsed_dir"]
        figures_dir = layout["figures_dir"]
        report_dir = layout["report_dir"]

        fetch_command = broker.build_fetch_command(
            spec.target,
            remote_path=f"{spec.remote_dir.rstrip('/')}/",
            local_path=f"{inputs_dir}/",
            account=spec.account,
            includes=self._import_fetch_patterns(target),
        )
        result = broker.runner.run(fetch_command, timeout=60)
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip() or f"exit {result.returncode}"
            raise RuntimeError(f"Could not import remote inputs from {spec.remote_dir}: {detail}")

        imported_input = self._resolve_input_file(inputs_dir, spec.input_file)
        parsed_submit = _parse_imported_submit_settings(target, inputs_dir)
        job_name = spec.job_name or parsed_submit.get("job_name") or Path(spec.remote_dir.rstrip("/")).name
        queue = spec.queue or parsed_submit.get("queue") or recommended_queue
        ppn = spec.ppn or parsed_submit.get("ppn") or recommended_ppn
        walltime = normalize_walltime_for_scheduler(
            scheduler,
            spec.walltime or parsed_submit.get("walltime") or recommended_walltime,
        )
        input_text = (inputs_dir / imported_input).read_text(encoding="utf-8", errors="replace")
        cp2k_metadata = _cp2k_metadata_from_inputs(inputs_dir, imported_input)
        monitor_context = detect_cp2k_monitor_context(input_text)
        monitor_profile = "cp2k_aimd_default" if monitor_context["monitor_kind"] == "cp2k_aimd" else None
        input_source = _normalize_source_label(spec.input_source or f"remote:{spec.remote_dir}") or f"remote:{spec.remote_dir}"
        project = _resolve_project_identity(
            repo,
            requested_project_id=spec.project_id,
            requested_project_name=spec.project_name,
            default_project_name=Path(spec.remote_dir.rstrip("/")).name,
            project_source=spec.project_source or input_source,
        )
        manifest = {
            "input_source": input_source,
            "project_id": project["project_id"],
            "project_name": project["project_name"],
            "project_source": project["project_source"],
            "current_attempt_index": current_attempt_index,
            "inputs": sorted(_relative_files(inputs_dir)),
            "imported_remote_dir": spec.remote_dir,
            "imported_job_id": spec.job_id,
            "submission_history": [],
            "attempts": [],
        }
        _upsert_attempt_entry(
            manifest,
            run_root,
            current_attempt_index,
            updates={
                "action": "import",
                "job_id": spec.job_id,
                "remote_dir": spec.remote_dir,
                "queue": queue,
                "ppn": ppn,
                "walltime": walltime,
            },
        )
        if cp2k_metadata:
            manifest["cp2k"] = cp2k_metadata
        created_at = _utcnow()
        run = RunRecord(
            run_id=run_id,
            software=self.name,
            target=spec.target,
            scheduler=scheduler,
            task_profile=spec.task_profile or self.name,
            analysis_recipe="default",
            report_mode="markdown",
            status="queued",
            job_name=_normalize_job_name(job_name),
            account=spec.account,
            input_dir=str(inputs_dir),
            run_dir=str(run_root),
            inputs_dir=str(inputs_dir),
            submit_dir=str(submit_dir),
            raw_results_dir=str(raw_results_dir),
            parsed_dir=str(parsed_dir),
            figures_dir=str(figures_dir),
            report_dir=str(report_dir),
            input_file=imported_input,
            recommended_queue=recommended_queue,
            recommended_ppn=recommended_ppn,
            recommended_walltime=recommended_walltime,
            queue=queue,
            ppn=ppn,
            walltime=walltime,
            job_id=spec.job_id,
            remote_dir=spec.remote_dir,
            submit_command=None,
            manifest=manifest,
            live_monitor=_initial_live_monitor(
                scheduler_state="queued",
                is_aimd=monitor_context["is_aimd"],
                target_steps=monitor_context["target_steps"],
                health_state="queued",
                health_message="Imported remote run; waiting for scheduler refresh.",
                monitor_profile=monitor_profile,
                ensemble=str(monitor_context.get("ensemble") or "unknown"),
                temperature_target_k=_safe_float(monitor_context.get("temperature_target_k")),
                pressure_target_bar=_safe_float(monitor_context.get("pressure_target_bar")),
                timestep_fs=_safe_float(monitor_context.get("timestep_fs")),
                thermo_timecon_fs=_safe_float(monitor_context.get("thermo_timecon_fs")),
                baro_timecon_fs=_safe_float(monitor_context.get("baro_timecon_fs")),
                max_scf=_safe_int(monitor_context.get("max_scf")) or None,
                atom_count=_safe_int(monitor_context.get("atom_count")) or None,
                monitor_kind=str(monitor_context.get("monitor_kind") or "generic"),
                task_family=str(monitor_context.get("task_family") or "generic"),
                run_type=str(monitor_context.get("run_type") or ""),
            ),
            created_at=created_at,
            updated_at=created_at,
        )
        run.live_monitor = _refresh_monitor_contract(run, run.live_monitor)
        repo.insert_run(run)
        repo.add_event(
            run.run_id,
            event_type="run.imported",
            status=run.status,
            message="Imported existing remote scheduler job",
            payload={
                "job_id": run.job_id,
                "remote_dir": run.remote_dir,
            },
        )
        return run

    def prepare_retry(self, run: RunRecord, repo: RunRepository) -> RunRecord:
        task_id = _cp2k_task_id_for_run(run)
        context = _cp2k_context_for_run(run)
        if not task_id or not context:
            return run
        source_attempt_index = _current_attempt_index(run)
        source_raw_results_dir = Path(run.raw_results_dir)
        manifest = dict(run.manifest or {})
        latest_retry = repo.get_latest_approval(run.run_id, "retry", attempt_index=source_attempt_index)
        retry_payload = dict(latest_retry.payload) if latest_retry else {}
        retry_reason = str(retry_payload.get("retry_reason") or "").strip() or None
        edited_input_text = _normalize_cp2k_retry_input_text(retry_payload.get("edited_input_text"))
        source_entry = _attempt_entry(manifest, source_attempt_index) or {}
        source_restore_status = str(
            retry_payload.get("restore_status")
            or source_entry.get("restore_status")
            or retry_payload.get("requested_from_status")
            or ""
        ).strip()
        _upsert_attempt_entry(
            manifest,
            run.run_dir,
            source_attempt_index,
            updates={
                "status": source_restore_status or source_entry.get("status"),
                "restore_status": source_restore_status or source_entry.get("restore_status"),
                "input_file": run.input_file,
                "last_error": run.last_error,
                "live_monitor": copy.deepcopy(run.live_monitor or {}),
            },
        )
        run.manifest = manifest
        restart_selection = {
            "retry_action_type": retry_payload.get("retry_action_type"),
            "selected_restart_file": retry_payload.get("selected_restart_file"),
            "selected_resume_step": retry_payload.get("selected_resume_step"),
            "selected_wfn_file": retry_payload.get("selected_wfn_file"),
            "selected_trajectory_file": retry_payload.get("selected_trajectory_file"),
        }
        plan = _cp2k_restart_service().plan_resume(
            task_id,
            work_dir=source_raw_results_dir,
            context=context,
            selection=restart_selection,
        )
        resumed_context = _cp2k_restart_service().build_resume_context(
            task_id,
            base_context=context,
            work_dir=source_raw_results_dir,
            selection=restart_selection,
        )
        next_attempt_index = _next_attempt_index(manifest)
        attempt_root = _attempt_dir(run.run_dir, next_attempt_index)
        _cp2k_launch_service().prepare_run_dir(
            task_id,
            resumed_context,
            run_dir=attempt_root,
            rendered_input_text=edited_input_text,
        )
        _set_current_attempt(run, next_attempt_index)
        run.job_id = None
        run.input_file = "input.inp"
        run.remote_dir = None
        run.submit_command = None
        run.last_error = None
        run.live_monitor = _reset_live_monitor_for_current_attempt(
            run,
            scheduler_state="not_submitted",
            health_state="queued",
            health_message="Retry input prepared; waiting to submit.",
        )
        staged_resume_files = _stage_cp2k_resume_files(
            source_raw_results_dir,
            Path(run.inputs_dir),
            plan.files_used,
        )
        manifest = dict(run.manifest or {})
        cp2k_manifest = dict(manifest.get("cp2k") or {})
        cp2k_manifest.update(_cp2k_metadata_from_inputs(Path(run.inputs_dir), "input.inp"))
        generation = _safe_int(cp2k_manifest.get("restart_generation")) + 1
        cp2k_manifest.update(
            {
                "task_id": task_id,
                "context_file": "context.json",
                "task_spec_snapshot_file": "task_spec_snapshot.json",
                "restart_generation": generation,
                "resume_level": plan.resume_level,
                "resume_mode": plan.resume_mode,
                "resume_files": list(plan.files_used),
                "resume_notes": [
                    *list(plan.notes),
                    *(["Using manually confirmed retry input overrides."] if edited_input_text else []),
                ],
                "startup_capability": plan.startup_capability,
                "stitch_capability": plan.stitch_capability,
                "analysis_capability": plan.analysis_capability,
                "diagnostic_capability": plan.diagnostic_capability,
                "file_availability": dict(plan.file_availability),
                "missing_required_files": dict(plan.missing_required_files),
                "missing_preferred_files": dict(plan.missing_preferred_files),
                "staged_resume_files": list(staged_resume_files),
                "manual_input_override": bool(edited_input_text),
                "selected_restart_file": plan.selected_restart_file,
                "selected_resume_step": plan.selected_resume_step,
                "selected_wfn_file": plan.selected_wfn_file,
            }
        )
        manifest["cp2k"] = cp2k_manifest
        retry_action_type = str(retry_payload.get("retry_action_type") or "").strip() or plan.startup_capability
        _upsert_attempt_entry(
            manifest,
            run.run_dir,
            next_attempt_index,
            updates={
                "action": "retry",
                "source_attempt_index": source_attempt_index,
                "retry_reason": retry_reason,
                "retry_action_type": retry_action_type,
                "resume_mode": plan.resume_mode,
                "resume_files": list(plan.files_used),
                "resume_notes": [
                    *list(plan.notes),
                    *(["Using manually confirmed retry input overrides."] if edited_input_text else []),
                ],
                "file_availability": dict(plan.file_availability),
                "startup_capability": plan.startup_capability,
                "stitch_capability": plan.stitch_capability,
                "analysis_capability": plan.analysis_capability,
                "diagnostic_capability": plan.diagnostic_capability,
                "staged_resume_files": list(staged_resume_files),
                "manual_input_override": bool(edited_input_text),
                "queue": run.queue,
                "ppn": run.ppn,
                "walltime": run.walltime,
                "input_file": run.input_file,
                "source_remote_dir": source_entry.get("remote_dir"),
                "previous_remote_dir": source_entry.get("remote_dir"),
                "selected_restart_file": plan.selected_restart_file,
                "selected_resume_step": plan.selected_resume_step,
                "selected_wfn_file": plan.selected_wfn_file,
            },
        )
        manifest["current_attempt_index"] = next_attempt_index
        manifest["inputs"] = sorted(_relative_files(Path(run.inputs_dir)))
        manifest["current_retry_reason"] = retry_reason
        manifest["current_retry_action_type"] = retry_action_type
        run.manifest = manifest
        run.updated_at = _utcnow()
        repo.update_run(run)
        if latest_retry is not None:
            updated_payload = dict(retry_payload)
            updated_payload["prepared_attempt_index"] = next_attempt_index
            updated_payload["source_attempt_index"] = source_attempt_index
            updated_payload["resume_preview"] = {
                "resume_mode": plan.resume_mode,
                "resume_files": list(plan.files_used),
                "resume_notes": list(plan.notes),
                "startup_capability": plan.startup_capability,
                "stitch_capability": plan.stitch_capability,
                "selected_restart_file": plan.selected_restart_file,
                "selected_resume_step": plan.selected_resume_step,
                "candidate_restart_points": list(plan.candidate_restart_points),
                "selected_wfn_file": plan.selected_wfn_file,
                "candidate_restart_files": list(plan.candidate_restart_files),
                "candidate_wfn_files": list(plan.candidate_wfn_files),
            }
            repo.update_approval_payload(latest_retry.approval_id, payload=updated_payload)
        repo.add_event(
            run.run_id,
            event_type="run.retry_prepared",
            status=run.status,
            message=f"Prepared CP2K retry using {plan.resume_mode}",
            payload={
                "attempt_index": next_attempt_index,
                "source_attempt_index": source_attempt_index,
                "cp2k_task_id": task_id,
                "resume_level": plan.resume_level,
                "resume_mode": plan.resume_mode,
                "resume_files": plan.files_used,
                "staged_resume_files": staged_resume_files,
                "resume_notes": [
                    *list(plan.notes),
                    *(["Using manually confirmed retry input overrides."] if edited_input_text else []),
                ],
                "manual_input_override": bool(edited_input_text),
                "startup_capability": plan.startup_capability,
                "stitch_capability": plan.stitch_capability,
            },
        )
        return run

    def analyze_run(self, run: RunRecord, repo: RunRepository) -> RunRecord:
        task_id = _cp2k_task_id_for_run(run)
        context = _cp2k_context_for_run(run)
        if not task_id or not context:
            raise RuntimeError("CP2K analysis requires task_id metadata and context.json")
        bundle = _cp2k_analysis_service().analyze(
            task_id,
            work_dir=Path(run.raw_results_dir),
            context=context,
            parsed_dir=Path(run.parsed_dir),
            figures_dir=Path(run.figures_dir),
            report_dir=Path(run.report_dir),
        )
        attempt_index = _current_attempt_index(run)
        attempt_payload = {
            "task_id": task_id,
            "attempt_index": attempt_index,
            "summary_path": str(bundle.summary_path),
            "table_paths": {key: str(path) for key, path in bundle.table_paths.items()},
            "plot_paths": {key: str(path) for key, path in bundle.plot_paths.items()},
            "summary": bundle.summary,
        }
        analysis = dict(run.analysis or {})
        analysis_attempts = dict(analysis.get("attempts") or {})
        analysis_attempts[str(attempt_index)] = attempt_payload
        run.analysis = {
            **attempt_payload,
            "attempts": analysis_attempts,
        }
        run.updated_at = _utcnow()
        repo.update_run(run)
        repo.add_event(
            run.run_id,
            event_type="run.analysis_completed",
            status=run.status,
            message=f"Generated CP2K analysis outputs for {task_id}",
            payload={
                "task_id": task_id,
                "summary_path": str(bundle.summary_path),
                "plot_paths": {key: str(path) for key, path in bundle.plot_paths.items()},
            },
        )
        return run

    def monitor_live_progress(self, run: RunRecord, repo: RunRepository, broker: AutoSimLabBroker) -> RunRecord:
        live = _normalize_live_monitor(run.live_monitor)
        live["scheduler_state"] = run.status
        live["monitor_profile"] = live.get("monitor_profile") or ("cp2k_aimd_default" if live.get("is_aimd") else None)
        cp2k_task_id = _cp2k_task_id_for_run(run)
        cp2k_context = _cp2k_context_for_run(run)
        if cp2k_task_id:
            live["cp2k_task_id"] = cp2k_task_id
        self._seed_live_monitor_from_input(run, live)

        remote_files = _probe_remote_monitor_files(broker, run, self.download_patterns)
        previous_files = live.get("remote_files") or {}
        changed = _remote_file_stats_changed(previous_files, remote_files)
        if changed:
            raw_dir = Path(run.raw_results_dir)
            raw_dir.mkdir(parents=True, exist_ok=True)
            monitor_patterns = self._monitor_fetch_patterns(run, remote_files, live)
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
                    recommendation="inspect_or_stop",
                    reasons=[f"Could not refresh live outputs: {detail}"],
                    remote_files=remote_files,
                )

        if cp2k_task_id and cp2k_context:
            return self._apply_spec_monitor_update(
                run,
                repo,
                broker,
                live,
                remote_files,
                task_id=cp2k_task_id,
                context=cp2k_context,
                changed=changed,
            )

        if not live.get("is_aimd"):
            return self._apply_generic_monitor_update(run, repo, live, remote_files)

        rules = _resolve_cp2k_aimd_monitoring_rules(broker.config, str(live.get("monitor_profile") or "cp2k_aimd_default"))
        snapshot = _parse_cp2k_live_snapshot(
            Path(run.raw_results_dir),
            ensemble=str(live.get("ensemble") or "unknown"),
            temperature_target_k=_safe_float(live.get("temperature_target_k")),
            pressure_target_bar=_safe_float(live.get("pressure_target_bar")),
            timestep_fs=_safe_float(live.get("timestep_fs")),
            atom_count=_safe_int(live.get("atom_count")) or None,
            scf_warn_window_steps=_safe_int(rules["physics"].get("scf_warn_count_window")),
            scf_severe_window_steps=_safe_int(rules["physics"].get("scf_severe_count_window")),
            fatal_patterns=[str(item) for item in rules.get("fatal_patterns", [])],
        )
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
                    attempt_index=_current_attempt_index(run),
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

        average_duration, latest_metric = repo.step_metrics_summary(run.run_id, attempt_index=_current_attempt_index(run))
        recent_metrics = repo.list_step_metrics(run.run_id, attempt_index=_current_attempt_index(run), limit=20, descending=True)
        if changed or _load_cached_live_curves(run) is None:
            _write_live_curves_cache(
                run,
                _load_cp2k_live_curves(
                    run,
                    energy_path=str(snapshot.get("energy_file_path") or "") or None,
                ),
            )
        live["remote_files"] = remote_files
        live["progress_source"] = snapshot["progress_source"]
        live["current_step"] = current_step or previous_step or None
        live["progress_percent"] = _progress_percent(live.get("current_step"), live.get("target_steps"))
        timestep_fs = _safe_float(live.get("timestep_fs"))
        current_step_value = _safe_int(live.get("current_step"))
        target_steps_value = _safe_int(live.get("target_steps"))
        live["simulated_time_current_fs"] = (current_step_value * timestep_fs) if current_step_value > 0 and timestep_fs else None
        live["simulated_time_target_fs"] = (target_steps_value * timestep_fs) if target_steps_value > 0 and timestep_fs else None
        live["average_step_duration_seconds"] = average_duration
        live["last_output_update_at"] = _remote_files_last_update(remote_files)
        live["energy_file_path"] = snapshot["energy_file_path"]
        live["main_output_path"] = snapshot["main_output_path"]
        live["stdout_path"] = snapshot["stdout_path"]
        live["trajectory_path"] = snapshot.get("trajectory_path")
        live["temperature_current_k"] = snapshot["temperature_current_k"]
        live["energy_current_au"] = snapshot["energy_current_au"]
        live["total_energy_drift_recent"] = snapshot["total_energy_drift_recent"]
        live["cpu_time_per_step"] = snapshot.get("cpu_time_per_step")
        live["cpu_time_per_step_median_recent"] = snapshot.get("cpu_time_per_step_median_recent")
        live["scf_warning_count_recent"] = snapshot["scf_warning_count_recent"]
        live["latest_volume"] = snapshot.get("latest_volume")
        live["latest_stress_norm_or_pressure"] = snapshot.get("latest_stress_norm_or_pressure")
        live["aimd_diagnostics"] = dict(snapshot.get("diagnostics") or {})
        if not live.get("atom_count"):
            live["atom_count"] = _safe_int((snapshot.get("diagnostics") or {}).get("atom_count")) or None
        if latest_metric and live.get("last_step_duration_seconds") is None:
            live["last_step_duration_seconds"] = latest_metric.duration_seconds
        previous_health = str(live.get("health_state") or "")
        previous_message = str(live.get("health_message") or "")
        previous_recommendation = str(live.get("recommendation") or "")
        previous_reasons = list(live.get("reasons") or [])

        snapshot["scheduler_state"] = run.status
        snapshot["ppn"] = int(run.ppn or 0)
        decision = evaluate_cp2k_aimd_health(live, recent_metrics, snapshot, rules, now_iso=now)
        live["health_state"] = decision["health_state"]
        live["recommendation"] = decision["recommendation"]
        live["reasons"] = decision["reasons"]
        live["why_items"] = list(decision.get("why_items") or [])
        live["health_message"] = decision["health_message"]
        live["estimated_remaining_seconds"] = decision["estimated_remaining_seconds"]
        live["estimated_total_runtime_seconds"] = decision["estimated_total_runtime_seconds"]
        live["estimated_core_hours"] = decision["estimated_core_hours"]
        live["temperature_current_k"] = decision["temperature_current_k"]
        live["energy_current_au"] = decision["energy_current_au"]
        live["total_energy_drift_recent"] = decision["total_energy_drift_recent"]
        live["scf_warning_count_recent"] = decision["scf_warning_count_recent"]
        live["aimd_diagnostics"] = dict(decision.get("diagnostics") or {})
        run.live_monitor = _refresh_monitor_contract(run, live)
        run.updated_at = now
        repo.update_run(run)
        if run.live_monitor["health_state"] in {"warning", "stalled", "failed"} and (
            run.live_monitor["health_state"] != previous_health
            or run.live_monitor["health_message"] != previous_message
            or str(run.live_monitor.get("recommendation") or "") != previous_recommendation
            or list(run.live_monitor.get("reasons") or []) != previous_reasons
        ):
            repo.add_event(
                run.run_id,
                event_type="run.monitor_warning",
                status=run.status,
                message=run.live_monitor["health_message"],
                payload={
                    "health_state": run.live_monitor["health_state"],
                    "recommendation": run.live_monitor.get("recommendation"),
                    "reasons": run.live_monitor.get("reasons") or [],
                },
            )
        elif step_advanced:
            # progress event already emitted above
            pass
        return run

    def backfill_local_detail_monitor(self, run: RunRecord, repo: RunRepository, config: Any) -> RunRecord:
        live = _normalize_live_monitor(run.live_monitor)
        live["scheduler_state"] = run.status
        live["monitor_profile"] = live.get("monitor_profile") or ("cp2k_aimd_default" if live.get("is_aimd") else None)
        cp2k_task_id = _cp2k_task_id_for_run(run)
        cp2k_context = _cp2k_context_for_run(run)
        if cp2k_task_id:
            live["cp2k_task_id"] = cp2k_task_id
        self._seed_live_monitor_from_input(run, live)
        remote_files = live.get("remote_files") if isinstance(live.get("remote_files"), dict) else {}
        now = _utcnow()

        if cp2k_task_id and cp2k_context:
            report = _cp2k_monitor_service().evaluate(
                cp2k_task_id,
                work_dir=Path(run.raw_results_dir),
                context=cp2k_context,
            )
            live["remote_files"] = remote_files
            live["cp2k_task_id"] = cp2k_task_id
            live["cp2k_monitor_status"] = report.status
            live["cp2k_metric_results"] = [
                {
                    "metric_id": item.metric_id,
                    "what": item.what,
                    "parser": item.parser,
                    "status": item.status,
                    "source_files": list(item.source_files),
                    "values": dict(item.values),
                    "reasons": list(item.reasons),
                }
                for item in report.metric_results
            ]
            self._apply_spec_output_paths(live, report)
            metric_map = {item.metric_id: item for item in report.metric_results}
            self._update_spec_live_monitor_fields(
                run,
                repo,
                live,
                task_id=cp2k_task_id,
                context=cp2k_context,
                metric_map=metric_map,
                changed=False,
                now=now,
                persist_step_metrics=False,
            )
            if cp2k_task_id.startswith("aimd_"):
                rules = _resolve_cp2k_aimd_monitoring_rules(
                    config,
                    str(live.get("monitor_profile") or "cp2k_aimd_default"),
                )
                snapshot = _parse_cp2k_live_snapshot(
                    Path(run.raw_results_dir),
                    ensemble=str(live.get("ensemble") or "unknown"),
                    temperature_target_k=_safe_float(live.get("temperature_target_k")),
                    pressure_target_bar=_safe_float(live.get("pressure_target_bar")),
                    timestep_fs=_safe_float(live.get("timestep_fs")),
                    atom_count=_safe_int(live.get("atom_count")) or None,
                    scf_warn_window_steps=_safe_int(rules["physics"].get("scf_warn_count_window")),
                    scf_severe_window_steps=_safe_int(rules["physics"].get("scf_severe_count_window")),
                    fatal_patterns=[str(item) for item in rules.get("fatal_patterns", [])],
                )
                live["temperature_current_k"] = snapshot.get("temperature_current_k")
                live["energy_current_au"] = snapshot.get("energy_current_au")
                live["total_energy_drift_recent"] = snapshot.get("total_energy_drift_recent")
                live["latest_volume"] = snapshot.get("latest_volume")
                live["latest_stress_norm_or_pressure"] = snapshot.get("latest_stress_norm_or_pressure")
                live["trajectory_path"] = snapshot.get("trajectory_path")
                live["aimd_diagnostics"] = dict(snapshot.get("diagnostics") or {})
                snapshot["scheduler_state"] = run.status
                snapshot["ppn"] = int(run.ppn or 0)
                decision = evaluate_cp2k_aimd_health(
                    live,
                    repo.list_step_metrics(run.run_id, attempt_index=_current_attempt_index(run), limit=20, descending=True),
                    snapshot,
                    rules,
                    now_iso=now,
                )
                merged = _merge_spec_and_aimd_health(decision, report_status=report.status, report_reasons=report.reasons)
                live["health_state"] = merged["health_state"]
                live["recommendation"] = merged["recommendation"]
                live["reasons"] = list(merged["reasons"])
                live["why_items"] = list(merged.get("why_items") or [])
                live["health_message"] = merged["health_message"]
                live["scf_warning_count_recent"] = _safe_int(merged.get("scf_warning_count_recent"))
                live["aimd_diagnostics"] = dict(merged.get("diagnostics") or live.get("aimd_diagnostics") or {})
            else:
                decision = _evaluate_non_aimd_spec_health(cp2k_task_id, report, metric_map, run_status=run.status)
                live["health_state"] = decision["health_state"]
                live["recommendation"] = decision["recommendation"]
                live["reasons"] = list(decision["reasons"])
                live["why_items"] = list(decision.get("why_items") or [])
                live["health_message"] = decision["health_message"]
                live["non_aimd_diagnostics"] = dict(decision.get("diagnostics") or {})
                live["non_aimd_diagnostics"] = dict(decision.get("diagnostics") or {})
            run.live_monitor = _refresh_monitor_contract(run, live)
            run.updated_at = now
            repo.update_run(run)
            return run

        if live.get("is_aimd"):
            rules = _resolve_cp2k_aimd_monitoring_rules(config, str(live.get("monitor_profile") or "cp2k_aimd_default"))
            snapshot = _parse_cp2k_live_snapshot(
                Path(run.raw_results_dir),
                ensemble=str(live.get("ensemble") or "unknown"),
                temperature_target_k=_safe_float(live.get("temperature_target_k")),
                pressure_target_bar=_safe_float(live.get("pressure_target_bar")),
                timestep_fs=_safe_float(live.get("timestep_fs")),
                atom_count=_safe_int(live.get("atom_count")) or None,
                scf_warn_window_steps=_safe_int(rules["physics"].get("scf_warn_count_window")),
                scf_severe_window_steps=_safe_int(rules["physics"].get("scf_severe_count_window")),
                fatal_patterns=[str(item) for item in rules.get("fatal_patterns", [])],
            )
            average_duration, latest_metric = repo.step_metrics_summary(run.run_id, attempt_index=_current_attempt_index(run))
            if _load_cached_live_curves(run) is None:
                _write_live_curves_cache(
                    run,
                    _load_cp2k_live_curves(
                        run,
                        energy_path=str(snapshot.get("energy_file_path") or "") or None,
                    ),
                )
            live["remote_files"] = remote_files
            live["progress_source"] = snapshot.get("progress_source")
            live["current_step"] = snapshot.get("current_step") or live.get("current_step")
            live["progress_percent"] = _progress_percent(live.get("current_step"), live.get("target_steps"))
            timestep_fs = _safe_float(live.get("timestep_fs"))
            current_step_value = _safe_int(live.get("current_step"))
            target_steps_value = _safe_int(live.get("target_steps"))
            live["simulated_time_current_fs"] = (current_step_value * timestep_fs) if current_step_value > 0 and timestep_fs else None
            live["simulated_time_target_fs"] = (target_steps_value * timestep_fs) if target_steps_value > 0 and timestep_fs else None
            live["average_step_duration_seconds"] = average_duration
            live["energy_file_path"] = snapshot.get("energy_file_path")
            live["main_output_path"] = snapshot.get("main_output_path")
            live["stdout_path"] = snapshot.get("stdout_path")
            live["trajectory_path"] = snapshot.get("trajectory_path")
            live["temperature_current_k"] = snapshot.get("temperature_current_k")
            live["energy_current_au"] = snapshot.get("energy_current_au")
            live["total_energy_drift_recent"] = snapshot.get("total_energy_drift_recent")
            live["cpu_time_per_step"] = snapshot.get("cpu_time_per_step")
            live["cpu_time_per_step_median_recent"] = snapshot.get("cpu_time_per_step_median_recent")
            live["scf_warning_count_recent"] = snapshot.get("scf_warning_count_recent")
            live["latest_volume"] = snapshot.get("latest_volume")
            live["latest_stress_norm_or_pressure"] = snapshot.get("latest_stress_norm_or_pressure")
            live["aimd_diagnostics"] = dict(snapshot.get("diagnostics") or {})
            if latest_metric and live.get("last_step_duration_seconds") is None:
                live["last_step_duration_seconds"] = latest_metric.duration_seconds
            snapshot["scheduler_state"] = run.status
            snapshot["ppn"] = int(run.ppn or 0)
            decision = evaluate_cp2k_aimd_health(
                live,
                repo.list_step_metrics(run.run_id, attempt_index=_current_attempt_index(run), limit=20, descending=True),
                snapshot,
                rules,
                now_iso=now,
            )
            live["health_state"] = decision["health_state"]
            live["recommendation"] = decision["recommendation"]
            live["reasons"] = decision["reasons"]
            live["why_items"] = list(decision.get("why_items") or [])
            live["health_message"] = decision["health_message"]
            live["estimated_remaining_seconds"] = decision["estimated_remaining_seconds"]
            live["estimated_total_runtime_seconds"] = decision["estimated_total_runtime_seconds"]
            live["estimated_core_hours"] = decision["estimated_core_hours"]
            live["aimd_diagnostics"] = dict(decision.get("diagnostics") or {})
            run.live_monitor = _refresh_monitor_contract(run, live)
            run.updated_at = now
            repo.update_run(run)
            return run

        run.live_monitor = _refresh_monitor_contract(run, live)
        run.updated_at = now
        repo.update_run(run)
        return run

    def _seed_live_monitor_from_input(self, run: RunRecord, live: dict[str, Any]) -> None:
        if not run.input_file:
            self._seed_live_monitor_from_output(run, live)
            return
        input_path = Path(run.inputs_dir) / run.input_file
        if not input_path.exists():
            self._seed_live_monitor_from_output(run, live)
            return
        monitor_context = detect_cp2k_monitor_context(input_path.read_text(encoding="utf-8", errors="replace"))
        live["monitor_kind"] = str(monitor_context.get("monitor_kind") or live.get("monitor_kind") or "generic")
        live["task_family"] = str(monitor_context.get("task_family") or live.get("task_family") or "generic")
        if monitor_context.get("run_type"):
            live["run_type"] = str(monitor_context["run_type"])
        if monitor_context.get("target_steps") is not None and live.get("target_steps") is None:
            live["target_steps"] = monitor_context["target_steps"]
        if monitor_context.get("max_scf") is not None and not live.get("max_scf"):
            live["max_scf"] = monitor_context["max_scf"]
        if monitor_context.get("atom_count") is not None and not live.get("atom_count"):
            live["atom_count"] = monitor_context["atom_count"]
        if not monitor_context.get("is_aimd"):
            return
        live["is_aimd"] = True
        live["monitor_profile"] = "cp2k_aimd_default"
        if monitor_context.get("temperature_target_k") is not None and live.get("temperature_target_k") is None:
            live["temperature_target_k"] = monitor_context["temperature_target_k"]
        if monitor_context.get("pressure_target_bar") is not None and live.get("pressure_target_bar") is None:
            live["pressure_target_bar"] = monitor_context["pressure_target_bar"]
        if monitor_context.get("timestep_fs") is not None and live.get("timestep_fs") is None:
            live["timestep_fs"] = monitor_context["timestep_fs"]
        if monitor_context.get("thermo_timecon_fs") is not None and live.get("thermo_timecon_fs") is None:
            live["thermo_timecon_fs"] = monitor_context["thermo_timecon_fs"]
        if monitor_context.get("baro_timecon_fs") is not None and live.get("baro_timecon_fs") is None:
            live["baro_timecon_fs"] = monitor_context["baro_timecon_fs"]
        if monitor_context.get("ensemble") and monitor_context["ensemble"] != "unknown":
            live["ensemble"] = monitor_context["ensemble"]

    def _seed_live_monitor_from_output(self, run: RunRecord, live: dict[str, Any]) -> None:
        if str(run.software or "").lower() != "cp2k":
            return
        main_outputs = _cp2k_main_output_files(Path(run.raw_results_dir))
        if not main_outputs:
            return
        monitor_context = _parse_cp2k_output_monitor_context(
            main_outputs[0].read_text(encoding="utf-8", errors="replace")
        )
        if monitor_context.get("run_type"):
            live["run_type"] = str(monitor_context["run_type"])
        if monitor_context.get("temperature_target_k") is not None and live.get("temperature_target_k") is None:
            live["temperature_target_k"] = monitor_context["temperature_target_k"]
        if monitor_context.get("timestep_fs") is not None and live.get("timestep_fs") is None:
            live["timestep_fs"] = monitor_context["timestep_fs"]
        if monitor_context.get("ensemble") and monitor_context["ensemble"] != "unknown":
            live["ensemble"] = monitor_context["ensemble"]

    def _apply_spec_monitor_update(
        self,
        run: RunRecord,
        repo: RunRepository,
        broker: AutoSimLabBroker,
        live: dict[str, Any],
        remote_files: dict[str, dict[str, Any]],
        *,
        task_id: str,
        context: dict[str, Any],
        changed: bool,
    ) -> RunRecord:
        report = _cp2k_monitor_service().evaluate(
            task_id,
            work_dir=Path(run.raw_results_dir),
            context=context,
        )
        previous_spec_status = str(live.get("cp2k_monitor_status") or "")
        previous_progress_marker = _spec_progress_marker(live)
        live["remote_files"] = remote_files
        live["last_output_update_at"] = _remote_files_last_update(remote_files)
        live["cp2k_task_id"] = task_id
        live["cp2k_monitor_status"] = report.status
        live["cp2k_metric_results"] = [
            {
                "metric_id": item.metric_id,
                "what": item.what,
                "parser": item.parser,
                "status": item.status,
                "source_files": list(item.source_files),
                "values": dict(item.values),
                "reasons": list(item.reasons),
            }
            for item in report.metric_results
        ]
        self._apply_spec_output_paths(live, report)
        metric_map = {item.metric_id: item for item in report.metric_results}
        now = _utcnow()
        self._update_spec_live_monitor_fields(run, repo, live, task_id=task_id, context=context, metric_map=metric_map, changed=changed, now=now)

        previous_health = str(live.get("health_state") or "")
        previous_message = str(live.get("health_message") or "")
        previous_recommendation = str(live.get("recommendation") or "")
        previous_reasons = list(live.get("reasons") or [])
        if task_id.startswith("aimd_"):
            rules = _resolve_cp2k_aimd_monitoring_rules(
                broker.config,
                str(live.get("monitor_profile") or "cp2k_aimd_default"),
            )
            snapshot = _parse_cp2k_live_snapshot(
                Path(run.raw_results_dir),
                ensemble=str(live.get("ensemble") or "unknown"),
                temperature_target_k=_safe_float(live.get("temperature_target_k")),
                pressure_target_bar=_safe_float(live.get("pressure_target_bar")),
                timestep_fs=_safe_float(live.get("timestep_fs")),
                atom_count=_safe_int(live.get("atom_count")) or None,
                scf_warn_window_steps=_safe_int(rules["physics"].get("scf_warn_count_window")),
                scf_severe_window_steps=_safe_int(rules["physics"].get("scf_severe_count_window")),
                fatal_patterns=[str(item) for item in rules.get("fatal_patterns", [])],
            )
            live["temperature_current_k"] = snapshot.get("temperature_current_k")
            live["energy_current_au"] = snapshot.get("energy_current_au")
            live["total_energy_drift_recent"] = snapshot.get("total_energy_drift_recent")
            live["latest_volume"] = snapshot.get("latest_volume")
            live["latest_stress_norm_or_pressure"] = snapshot.get("latest_stress_norm_or_pressure")
            live["trajectory_path"] = snapshot.get("trajectory_path")
            live["aimd_diagnostics"] = dict(snapshot.get("diagnostics") or {})
            if not live.get("atom_count"):
                live["atom_count"] = _safe_int((snapshot.get("diagnostics") or {}).get("atom_count")) or None
            snapshot["scheduler_state"] = run.status
            snapshot["ppn"] = int(run.ppn or 0)
            decision = evaluate_cp2k_aimd_health(
                live,
                repo.list_step_metrics(run.run_id, attempt_index=_current_attempt_index(run), limit=20, descending=True),
                snapshot,
                rules,
                now_iso=now,
            )
            merged = _merge_spec_and_aimd_health(decision, report_status=report.status, report_reasons=report.reasons)
            live["health_state"] = merged["health_state"]
            live["recommendation"] = merged["recommendation"]
            live["reasons"] = list(merged["reasons"])
            live["why_items"] = list(merged.get("why_items") or [])
            live["health_message"] = merged["health_message"]
            live["scf_warning_count_recent"] = _safe_int(merged.get("scf_warning_count_recent"))
            live["aimd_diagnostics"] = dict(merged.get("diagnostics") or live.get("aimd_diagnostics") or {})
        else:
            decision = _evaluate_non_aimd_spec_health(task_id, report, metric_map, run_status=run.status)
            live["health_state"] = decision["health_state"]
            live["recommendation"] = decision["recommendation"]
            live["reasons"] = list(decision["reasons"])
            live["why_items"] = list(decision.get("why_items") or [])
            live["health_message"] = decision["health_message"]
            live["non_aimd_diagnostics"] = dict(decision.get("diagnostics") or {})
        run.live_monitor = _refresh_monitor_contract(run, live)
        run.updated_at = now
        repo.update_run(run)
        current_progress_marker = _spec_progress_marker(run.live_monitor)
        if current_progress_marker > previous_progress_marker:
            repo.add_event(
                run.run_id,
                event_type="run.monitor_progress",
                status=run.status,
                message=f"Observed structured progress for {task_id}",
                payload={
                    "cp2k_task_id": task_id,
                    "cp2k_monitor_status": report.status,
                    "progress_current": current_progress_marker,
                    "progress_total": run.live_monitor.get("progress_total"),
                    "progress_source": run.live_monitor.get("progress_source"),
                },
            )
        if report.status != previous_spec_status:
            repo.add_event(
                run.run_id,
                event_type="run.monitor_status",
                status=run.status,
                message=run.live_monitor["health_message"],
                payload={
                    "cp2k_task_id": task_id,
                    "cp2k_monitor_status": report.status,
                    "health_state": run.live_monitor.get("health_state"),
                    "recommendation": run.live_monitor.get("recommendation"),
                    "reasons": run.live_monitor.get("reasons") or [],
                },
            )
        if run.live_monitor["health_state"] in {"warning", "stalled", "failed", "watch"} and (
            run.live_monitor["health_state"] != previous_health
            or run.live_monitor["health_message"] != previous_message
            or str(run.live_monitor.get("recommendation") or "") != previous_recommendation
            or list(run.live_monitor.get("reasons") or []) != previous_reasons
        ):
            repo.add_event(
                run.run_id,
                event_type="run.monitor_warning",
                status=run.status,
                message=run.live_monitor["health_message"],
                payload={
                    "health_state": run.live_monitor["health_state"],
                    "recommendation": run.live_monitor.get("recommendation"),
                    "reasons": run.live_monitor.get("reasons") or [],
                    "cp2k_task_id": task_id,
                },
            )
        return run

    def _update_spec_live_monitor_fields(
        self,
        run: RunRecord,
        repo: RunRepository,
        live: dict[str, Any],
        *,
        task_id: str,
        context: dict[str, Any],
        metric_map: dict[str, Any],
        changed: bool,
        now: str,
        persist_step_metrics: bool = True,
    ) -> None:
        self._update_spec_scf_fields(live, metric_map, context)
        if task_id.startswith("aimd_"):
            self._update_spec_aimd_live_monitor(
                run,
                repo,
                live,
                metric_map,
                changed=changed,
                now=now,
                persist_step_metrics=persist_step_metrics,
            )
            return
        if task_id.startswith("geo_opt_") or task_id.startswith("cell_opt_"):
            diag_values = metric_map.get("cell_opt_diagnostics") or metric_map.get("geo_opt_diagnostics")
            progress_values = metric_map.get("opt_step_progress")
            if progress_values is None:
                progress_values = metric_map.get("cellopt_step_progress")
            shared_values = metric_map.get("shared_scf_diagnostics") or metric_map.get("fatal_markers")
            if progress_values is not None:
                step_candidates: list[tuple[int, str]] = []
                frame_count = _safe_int(progress_values.values.get("frame_count"))
                if frame_count > 0:
                    step_candidates.append((frame_count, f"{progress_values.metric_id}.frame_count"))
                step_count = _safe_int(progress_values.values.get("step_count"))
                if step_count > 0:
                    step_candidates.append((step_count, f"{progress_values.metric_id}.step_count"))
                if diag_values is not None:
                    diag_step = _safe_int(diag_values.values.get("current_step"))
                    if diag_step > 0:
                        step_candidates.append((diag_step, f"{diag_values.metric_id}.current_step"))
                if shared_values is not None:
                    scf_cycle_count = _safe_int(shared_values.values.get("scf_cycle_count"))
                    if scf_cycle_count > 0:
                        # For GEO_OPT/CELL_OPT each SCF cycle corresponds to one ionic step, including the current in-progress step.
                        step_candidates.append((scf_cycle_count, f"{shared_values.metric_id}.scf_cycle_count"))
                    header_key = "cell_opt_step_if_detectable" if task_id.startswith("cell_opt_") else "geo_step_if_detectable"
                    header_step = _safe_int(shared_values.values.get(header_key))
                    if header_step > 0:
                        step_candidates.append((header_step, f"{shared_values.metric_id}.{header_key}"))
                current_step = max((value for value, _ in step_candidates), default=0)
                current_step_source = next((source for value, source in step_candidates if value == current_step), None)
                previous_step = _safe_int(live.get("current_step") or live.get("opt_step"))
                if current_step > previous_step:
                    live["last_progress_at"] = now
                live["opt_step"] = current_step or None
                live["current_step"] = current_step or None
                total_steps = _safe_int(context.get("MAX_GEO_ITER") or context.get("MAX_CELL_ITER"))
                live["target_steps"] = total_steps or live.get("target_steps")
                live["target_optimization_steps"] = total_steps or live.get("target_optimization_steps")
                live["progress_source"] = current_step_source or progress_values.metric_id
            if diag_values is not None:
                live["opt_method"] = diag_values.values.get("latest_opt_method")
                live["energy_current_au"] = _safe_float(diag_values.values.get("latest_energy_au"))
                live["latest_energy_change_au"] = _safe_float(diag_values.values.get("latest_energy_change_au"))
                live["energy_decrease"] = diag_values.values.get("latest_energy_decrease")
                live["used_time_seconds"] = _safe_float(diag_values.values.get("latest_used_time_seconds"))
                live["latest_force_evals"] = _safe_int(diag_values.values.get("latest_force_evals")) or None
                live["latest_scf_inner_steps"] = _safe_int(diag_values.values.get("latest_scf_inner_steps")) or None
                live["latest_outer_scf_iters"] = _safe_int(diag_values.values.get("latest_outer_scf_iters")) or None
                live["max_displacement"] = _safe_float(diag_values.values.get("latest_max_displacement"))
                live["rms_displacement"] = _safe_float(diag_values.values.get("latest_rms_displacement"))
                live["max_gradient"] = _safe_float(diag_values.values.get("latest_max_gradient"))
                live["rms_gradient"] = _safe_float(diag_values.values.get("latest_rms_gradient"))
                live["max_displacement_limit"] = _safe_float(diag_values.values.get("latest_max_displacement_limit"))
                live["rms_displacement_limit"] = _safe_float(diag_values.values.get("latest_rms_displacement_limit"))
                live["max_gradient_limit"] = _safe_float(diag_values.values.get("latest_max_gradient_limit"))
                live["rms_gradient_limit"] = _safe_float(diag_values.values.get("latest_rms_gradient_limit"))
                live["max_displacement_converged"] = diag_values.values.get("latest_max_displacement_converged")
                live["rms_displacement_converged"] = diag_values.values.get("latest_rms_displacement_converged")
                live["max_gradient_converged"] = diag_values.values.get("latest_max_gradient_converged")
                live["rms_gradient_converged"] = diag_values.values.get("latest_rms_gradient_converged")
                live["optimization_unconverged_metrics"] = list(diag_values.values.get("latest_unconverged_metrics") or [])
                live["remaining_steps_estimate"] = _safe_float(diag_values.values.get("remaining_steps_estimate"))
                live["estimated_remaining_seconds"] = _safe_float(diag_values.values.get("estimated_remaining_seconds"))
                live["remaining_force_evals_estimate"] = _safe_float(diag_values.values.get("remaining_force_evals_estimate"))
                live["remaining_scf_steps_estimate"] = _safe_float(diag_values.values.get("remaining_scf_steps_estimate"))
                live["eta_model"] = diag_values.values.get("eta_model")
                live["eta_confidence"] = diag_values.values.get("eta_confidence")
                live["average_step_duration_seconds"] = _safe_float(diag_values.values.get("average_step_seconds"))
                live["latest_all_converged"] = diag_values.values.get("latest_all_converged")
                live["all_converged"] = diag_values.values.get("latest_all_converged")
                live["current_volume"] = _safe_float(
                    _coalesce_present(diag_values.values.get("latest_volume"), live.get("current_volume"), live.get("latest_volume"))
                )
                live["latest_volume"] = _safe_float(
                    _coalesce_present(diag_values.values.get("latest_volume"), live.get("latest_volume"))
                )
                live["lattice_a"] = _safe_float(_coalesce_present(diag_values.values.get("latest_a"), live.get("lattice_a")))
                live["lattice_b"] = _safe_float(_coalesce_present(diag_values.values.get("latest_b"), live.get("lattice_b")))
                live["lattice_c"] = _safe_float(_coalesce_present(diag_values.values.get("latest_c"), live.get("lattice_c")))
                total_runtime = _safe_float(diag_values.values.get("estimated_total_runtime_seconds"))
                avg_seconds = _safe_float(live.get("average_step_duration_seconds"))
                remaining_steps = _safe_float(live.get("remaining_steps_estimate"))
                current_step_value = _safe_float(live.get("current_step"))
                if total_runtime is None and avg_seconds is not None and remaining_steps is not None and current_step_value is not None:
                    total_runtime = avg_seconds * (current_step_value + remaining_steps)
                live["estimated_total_runtime_seconds"] = total_runtime
                live["estimated_core_hours"] = (
                    total_runtime * max(0, _safe_int(run.ppn)) / 3600.0
                    if total_runtime is not None and _safe_int(run.ppn) > 0
                    else None
                )
            if changed or _load_cached_live_curves(run) is None:
                _write_live_curves_cache(run, _load_cp2k_live_curves(run))
            if task_id.startswith("cell_opt_"):
                cell_diag = metric_map.get("cell_opt_diagnostics")
                if cell_diag is not None:
                    live["stress_or_pressure_current"] = _safe_float(cell_diag.values.get("latest_stress_or_pressure"))
                    live["latest_stress_norm_or_pressure"] = _safe_float(cell_diag.values.get("latest_stress_or_pressure"))
                    live["stress_or_pressure_limit"] = _safe_float(cell_diag.values.get("latest_stress_or_pressure_limit"))
                    live["stress_or_pressure_converged"] = cell_diag.values.get("latest_stress_or_pressure_converged")
                    live["current_volume"] = _safe_float(cell_diag.values.get("latest_volume"))
                    live["latest_volume"] = _safe_float(cell_diag.values.get("latest_volume"))
                    live["lattice_a"] = _safe_float(cell_diag.values.get("latest_a"))
                    live["lattice_b"] = _safe_float(cell_diag.values.get("latest_b"))
                    live["lattice_c"] = _safe_float(cell_diag.values.get("latest_c"))
                    live["lattice_alpha"] = _safe_float(cell_diag.values.get("latest_alpha"))
                    live["lattice_beta"] = _safe_float(cell_diag.values.get("latest_beta"))
                    live["lattice_gamma"] = _safe_float(cell_diag.values.get("latest_gamma"))
                    live["volume_pattern"] = cell_diag.values.get("volume_pattern")
                    live["pulay_risk"] = cell_diag.values.get("pulay_risk")
                    live["symmetry_broken"] = bool(cell_diag.values.get("symmetry_broken"))
            return
        if task_id.startswith("vibrational_"):
            vib_values = metric_map.get("vibrational_diagnostics")
            if vib_values is not None:
                current_step = _safe_int(vib_values.values.get("completed_displacements"))
                previous_step = _safe_int(live.get("current_step"))
                duration = None
                if current_step > previous_step:
                    delta = current_step - previous_step
                    if live.get("last_progress_at"):
                        elapsed = (_parse_timestamp(now) - _parse_timestamp(str(live["last_progress_at"]))).total_seconds()
                        if elapsed >= 0 and delta > 0:
                            duration = elapsed / delta
                    if persist_step_metrics:
                        for step_index in range(previous_step + 1, current_step + 1):
                            repo.upsert_step_metric(
                                run.run_id,
                                attempt_index=_current_attempt_index(run),
                                step_index=step_index,
                                observed_at=now,
                                duration_seconds=duration,
                                source="cp2k_task_spec_vibrational",
                                step_energy=_safe_float(vib_values.values.get("reference_energy_au")),
                                step_temperature=None,
                            )
                    live["last_progress_at"] = now
                    live["last_step_duration_seconds"] = duration
                average_duration, latest_metric = repo.step_metrics_summary(run.run_id, attempt_index=_current_attempt_index(run))
                live["current_step"] = current_step or None
                live["target_steps"] = _safe_int(vib_values.values.get("expected_displacements")) or live.get("target_steps")
                live["progress_source"] = "vibrational_diagnostics"
                live["average_step_duration_seconds"] = average_duration
                live["remaining_steps_estimate"] = _safe_float(vib_values.values.get("expected_displacements")) - _safe_float(current_step) if _safe_float(vib_values.values.get("expected_displacements")) is not None else None
                live["estimated_remaining_seconds"] = (
                    max(_safe_float(vib_values.values.get("expected_displacements")) - float(current_step), 0.0) * average_duration
                    if average_duration is not None and _safe_float(vib_values.values.get("expected_displacements")) is not None
                    else None
                )
                live["estimated_total_runtime_seconds"] = (
                    _safe_float(vib_values.values.get("expected_displacements")) * average_duration
                    if average_duration is not None and _safe_float(vib_values.values.get("expected_displacements")) is not None
                    else None
                )
                if latest_metric and live.get("last_step_duration_seconds") is None:
                    live["last_step_duration_seconds"] = latest_metric.duration_seconds
                live["initial_max_force"] = _safe_float(vib_values.values.get("initial_max_force"))
                live["dx_bohr"] = _safe_float(vib_values.values.get("dx_bohr"))
                live["imaginary_mode_count"] = _safe_int(vib_values.values.get("imaginary_mode_count")) or None
                live["quasi_zero_mode_count"] = _safe_int(vib_values.values.get("quasi_zero_mode_count")) or None
                live["expected_zero_modes"] = _safe_int(vib_values.values.get("expected_zero_modes")) or None
                live["zero_point_energy_kj_mol"] = _safe_float(vib_values.values.get("zero_point_energy_kj_mol"))
                live["entropy_j_mol_k"] = _safe_float(vib_values.values.get("entropy_j_mol_k"))
                live["enthalpy_kj_mol"] = _safe_float(vib_values.values.get("enthalpy_kj_mol"))
                live["gibbs_free_energy_kj_mol"] = _safe_float(vib_values.values.get("gibbs_free_energy_kj_mol"))
                live["molden_mode_count"] = _safe_int(vib_values.values.get("molden_mode_count")) or None
                live["frequency_count"] = _safe_int(vib_values.values.get("frequency_count")) or None
                live["expected_frequency_count"] = _safe_int(vib_values.values.get("expected_frequency_count")) or None
                live["structure_unoptimized_severity"] = vib_values.values.get("structure_unoptimized_severity")
                live["dx_severity"] = vib_values.values.get("dx_severity")
                live["failed_displacement_count"] = _safe_int(vib_values.values.get("failed_displacement_count")) or None
                live["failed_displacements"] = list(vib_values.values.get("failed_displacements") or [])
                live["zero_mode_count_warning"] = bool(vib_values.values.get("zero_mode_count_warning"))
                live["frequency_distribution_warning"] = bool(vib_values.values.get("frequency_distribution_warning"))
                live["zero_mode_intensity_warning"] = bool(vib_values.values.get("zero_mode_intensity_warning"))
                live["thermo_warning"] = bool(vib_values.values.get("thermo_warning"))
                live["transition_state_mismatch"] = bool(vib_values.values.get("transition_state_mismatch"))
                live["energy_asymmetry_rows"] = list(vib_values.values.get("energy_asymmetry_rows") or [])
                live["scf_iteration_mean"] = _safe_float(vib_values.values.get("scf_iteration_mean")) or live.get("scf_iteration_mean")
                live["scf_iteration_std"] = _safe_float(vib_values.values.get("scf_iteration_std")) or live.get("scf_iteration_std")
                live["scf_iteration_outlier_count"] = _safe_int(vib_values.values.get("scf_iteration_outlier_count")) or live.get("scf_iteration_outlier_count")
                live["energy_current_au"] = _safe_float(vib_values.values.get("reference_energy_au")) or live.get("energy_current_au")
            return
        if task_id.startswith("band_") or task_id.startswith("pdos_"):
            live["progress_source"] = "artifacts"
            if task_id.startswith("band_"):
                band_values = metric_map.get("band_structure_diagnostics")
                if band_values is not None:
                    live["band_gap_ev"] = _safe_float(band_values.values.get("band_gap"))
                    live["band_gap_kind"] = band_values.values.get("gap_kind")
                    live["flat_band_near_fermi_count"] = _safe_int(band_values.values.get("flat_band_near_fermi_count")) or None
                    live["band_continuity_issue_count"] = _safe_int(band_values.values.get("continuity_issue_count")) or None
            if task_id.startswith("pdos_"):
                dos_values = metric_map.get("dos_diagnostics")
                if dos_values is not None:
                    live["dos_roughness_ratio"] = _safe_float(dos_values.values.get("roughness_ratio"))
                    live["dos_at_fermi"] = _safe_float(dos_values.values.get("dos_at_fermi"))
                    live["top_pdos_series_near_fermi"] = list(dos_values.values.get("top_pdos_series_near_fermi") or [])
            return
        if task_id.startswith("sp_"):
            live["progress_source"] = "scf_convergence"
            if changed or _load_cached_live_curves(run) is None:
                _write_live_curves_cache(run, _load_cp2k_live_curves(run))

    def _apply_spec_output_paths(self, live: dict[str, Any], report: Any) -> None:
        for logical_name, paths in (report.output_files or {}).items():
            path = _first_path_str(paths)
            if not path:
                continue
            lowered = str(logical_name).lower()
            if lowered.endswith(".out"):
                live["main_output_path"] = path
            elif lowered.endswith(".ener"):
                live["energy_file_path"] = path
            elif lowered.endswith(".restart"):
                live["restart_path"] = path
            elif lowered.endswith(".wfn"):
                live["wavefunction_path"] = path
            elif lowered.endswith(".bs"):
                live["band_path"] = path
            elif lowered.endswith(".eig"):
                live["eig_path"] = path
            elif lowered.endswith(".molden"):
                live["molden_path"] = path
            elif lowered.endswith(".hessian"):
                live["hessian_path"] = path
            elif "-dos" in lowered:
                live["dos_path"] = path
            elif "-pdos" in lowered:
                live["pdos_path"] = path
            elif lowered.endswith("-cell.dat"):
                live["cell_path"] = path
            elif lowered.endswith("-stress.dat"):
                live["stress_path"] = path
            elif lowered.endswith(".extxyz") or lowered.endswith(".xyz"):
                if "force" in lowered:
                    live["force_path"] = path
                    continue
                live.setdefault("trajectory_path", path)
                if any(token in lowered for token in ("pos", "geo", "cellopt", "opt")):
                    live["optimized_structure_path"] = path

    def _update_spec_aimd_live_monitor(
        self,
        run: RunRecord,
        repo: RunRepository,
        live: dict[str, Any],
        metric_map: dict[str, Any],
        *,
        changed: bool,
        now: str,
        persist_step_metrics: bool = True,
    ) -> None:
        md_progress = metric_map.get("md_step_progress")
        temperature_metric = metric_map.get("temperature_control")
        if md_progress is None:
            return
        rows = list(md_progress.values.get("rows") or [])
        current_step = _safe_int(md_progress.values.get("latest_md_step"))
        previous_step = _safe_int(live.get("current_step"))
        if current_step > previous_step:
            delta = current_step - previous_step
            duration = None
            if live.get("last_progress_at"):
                elapsed = (_parse_timestamp(now) - _parse_timestamp(str(live["last_progress_at"]))).total_seconds()
                if elapsed >= 0 and delta > 0:
                    duration = elapsed / delta
            latest_row = rows[-1] if rows else {}
            if persist_step_metrics:
                for step_index in range(previous_step + 1, current_step + 1):
                    repo.upsert_step_metric(
                        run.run_id,
                        attempt_index=_current_attempt_index(run),
                        step_index=step_index,
                        observed_at=now,
                        duration_seconds=duration,
                        source="cp2k_task_spec",
                        step_energy=_safe_float(latest_row.get("total_or_conserved_energy")),
                        step_temperature=_safe_float(latest_row.get("temperature_K")),
                    )
                live["last_progress_at"] = now
                live["last_step_duration_seconds"] = duration
        average_duration, latest_metric = repo.step_metrics_summary(run.run_id, attempt_index=_current_attempt_index(run))
        if changed or _load_cached_live_curves(run) is None:
            _write_live_curves_cache(run, _load_cp2k_live_curves(run))
        live["current_step"] = current_step or None
        live["progress_source"] = md_progress.metric_id
        live["progress_percent"] = _progress_percent(live.get("current_step"), live.get("target_steps"))
        timestep_fs = _safe_float(live.get("timestep_fs"))
        current_step_value = _safe_int(live.get("current_step"))
        target_steps_value = _safe_int(live.get("target_steps"))
        live["simulated_time_current_fs"] = (current_step_value * timestep_fs) if current_step_value > 0 and timestep_fs else None
        live["simulated_time_target_fs"] = (target_steps_value * timestep_fs) if target_steps_value > 0 and timestep_fs else None
        live["average_step_duration_seconds"] = average_duration
        latest_row = rows[-1] if rows else {}
        recent_program_step_seconds = _median_numeric_from_rows(rows, "cpu_time_per_step", window=20)
        live["temperature_current_k"] = (
            temperature_metric.values.get("latest_temperature_K")
            if temperature_metric is not None
            else md_progress.values.get("latest_temperature_K")
        )
        live["energy_current_au"] = _safe_float(latest_row.get("total_or_conserved_energy"))
        live["cpu_time_per_step"] = _safe_float(latest_row.get("cpu_time_per_step"))
        live["cpu_time_per_step_median_recent"] = recent_program_step_seconds
        eta = _estimate_program_eta_values(
            live.get("target_steps"),
            live.get("current_step"),
            recent_program_step_seconds if recent_program_step_seconds is not None else live.get("cpu_time_per_step"),
            ppn=max(0, _safe_int(run.ppn)),
            fallback_step_seconds=average_duration,
        )
        live["estimated_remaining_seconds"] = eta["estimated_remaining_seconds"]
        live["estimated_total_runtime_seconds"] = eta["estimated_total_runtime_seconds"]
        live["estimated_core_hours"] = eta["estimated_core_hours"]
        if latest_metric and live.get("last_step_duration_seconds") is None:
            live["last_step_duration_seconds"] = latest_metric.duration_seconds

    def _update_spec_scf_fields(
        self,
        live: dict[str, Any],
        metric_map: dict[str, Any],
        context: dict[str, Any],
    ) -> None:
        scf_values = metric_map.get("scf_convergence") or metric_map.get("fatal_markers")
        if scf_values is None:
            return
        last_scf_steps = _safe_int(scf_values.values.get("last_scf_steps"))
        if last_scf_steps > 0:
            live["scf_iteration"] = last_scf_steps
        max_scf = _safe_int(context.get("MAX_SCF"))
        if max_scf > 0:
            live["scf_iteration_limit"] = max_scf
        if scf_values.values.get("last_scf_status"):
            live["last_scf_status"] = scf_values.values.get("last_scf_status")
        if scf_values.values.get("inner_loop_max_hit_count") is not None:
            live["inner_scf_max_hit_count"] = _safe_int(scf_values.values.get("inner_loop_max_hit_count"))
        if scf_values.values.get("last_inner_loop_max_steps") is not None:
            live["last_inner_loop_max_steps"] = _safe_int(scf_values.values.get("last_inner_loop_max_steps")) or None
        if scf_values.values.get("scf_cycle_count") is not None:
            live["scf_cycle_count"] = _safe_int(scf_values.values.get("scf_cycle_count")) or None
        if scf_values.values.get("scf_not_converged_count") is not None:
            live["scf_not_converged_count"] = _safe_int(scf_values.values.get("scf_not_converged_count")) or None
        if isinstance(scf_values.values.get("scf_not_converged_steps"), list):
            live["scf_not_converged_steps"] = [
                _safe_int(item)
                for item in scf_values.values.get("scf_not_converged_steps") or []
                if _safe_int(item) > 0
            ]
        if scf_values.values.get("scf_iteration_mean") is not None:
            live["scf_iteration_mean"] = _safe_float(scf_values.values.get("scf_iteration_mean"))
        if scf_values.values.get("scf_iteration_std") is not None:
            live["scf_iteration_std"] = _safe_float(scf_values.values.get("scf_iteration_std"))
        if scf_values.values.get("scf_iteration_outlier_count") is not None:
            live["scf_iteration_outlier_count"] = _safe_int(scf_values.values.get("scf_iteration_outlier_count")) or None
        if isinstance(scf_values.values.get("scf_iteration_outlier_steps"), list):
            live["scf_iteration_outlier_steps"] = [
                _safe_int(item)
                for item in scf_values.values.get("scf_iteration_outlier_steps") or []
                if _safe_int(item) > 0
            ]
        if isinstance(scf_values.values.get("scf_mode_counts"), dict):
            live["scf_mode_counts"] = {
                str(key): _safe_int(value)
                for key, value in dict(scf_values.values.get("scf_mode_counts") or {}).items()
                if str(key).strip() and _safe_int(value) > 0
            }
        if isinstance(scf_values.values.get("scf_diagnostic_mode_counts"), dict):
            live["scf_diagnostic_mode_counts"] = {
                str(key): _safe_int(value)
                for key, value in dict(scf_values.values.get("scf_diagnostic_mode_counts") or {}).items()
                if str(key).strip() and _safe_int(value) > 0
            }
        if isinstance(scf_values.values.get("scf_method_counts"), dict):
            live["scf_method_counts"] = {
                str(key): _safe_int(value)
                for key, value in dict(scf_values.values.get("scf_method_counts") or {}).items()
                if str(key).strip() and _safe_int(value) > 0
            }
        if scf_values.values.get("scf_method"):
            live["scf_method"] = scf_values.values.get("scf_method")
        if scf_values.values.get("scf_method_conflict") is not None:
            live["scf_method_conflict"] = bool(scf_values.values.get("scf_method_conflict"))
        if scf_values.values.get("scf_smearing_enabled") is not None:
            live["scf_smearing_enabled"] = bool(scf_values.values.get("scf_smearing_enabled"))
        if scf_values.values.get("scf_electronic_temperature_k") is not None:
            live["scf_electronic_temperature_k"] = _safe_float(scf_values.values.get("scf_electronic_temperature_k"))
        if scf_values.values.get("scf_added_mos") is not None:
            live["scf_added_mos"] = _safe_int(scf_values.values.get("scf_added_mos")) or None
        if scf_values.values.get("ot_minimizer"):
            live["ot_minimizer"] = scf_values.values.get("ot_minimizer")
        if scf_values.values.get("ot_preconditioner"):
            live["ot_preconditioner"] = scf_values.values.get("ot_preconditioner")
        if scf_values.values.get("ot_linesearch"):
            live["ot_linesearch"] = scf_values.values.get("ot_linesearch")
        if scf_values.values.get("ot_energy_gap") is not None:
            live["ot_energy_gap"] = _safe_float(scf_values.values.get("ot_energy_gap"))
        if scf_values.values.get("diag_mixing_method"):
            live["diag_mixing_method"] = scf_values.values.get("diag_mixing_method")
        if scf_values.values.get("diag_alpha") is not None:
            live["diag_alpha"] = _safe_float(scf_values.values.get("diag_alpha"))
        if scf_values.values.get("diag_nbuffer") is not None:
            live["diag_nbuffer"] = _safe_int(scf_values.values.get("diag_nbuffer")) or None
        if scf_values.values.get("last_scf_method"):
            live["last_scf_method"] = scf_values.values.get("last_scf_method")
        if scf_values.values.get("last_scf_mode"):
            live["last_scf_mode"] = scf_values.values.get("last_scf_mode")
        if scf_values.values.get("last_scf_diagnostic_mode"):
            live["last_scf_diagnostic_mode"] = scf_values.values.get("last_scf_diagnostic_mode")
        if scf_values.values.get("last_scf_density_change") is not None:
            live["last_scf_density_change"] = _safe_float(scf_values.values.get("last_scf_density_change"))
        if scf_values.values.get("last_scf_energy_delta") is not None:
            live["last_scf_energy_delta"] = _safe_float(scf_values.values.get("last_scf_energy_delta"))
        if scf_values.values.get("outer_scf_total") is not None:
            live["outer_scf_total"] = _safe_int(scf_values.values.get("outer_scf_total")) or None
        if scf_values.values.get("outer_scf_iteration_total") is not None:
            live["outer_scf_iteration_total"] = _safe_int(scf_values.values.get("outer_scf_iteration_total")) or None
        if scf_values.values.get("outer_scf_fraction") is not None:
            live["outer_scf_fraction"] = _safe_float(scf_values.values.get("outer_scf_fraction"))
        if scf_values.values.get("scf_late_rise_detected") is not None:
            live["scf_late_rise_detected"] = bool(scf_values.values.get("scf_late_rise_detected"))
        if scf_values.values.get("scf_late_rise_start_step") is not None:
            live["scf_late_rise_start_step"] = _safe_int(scf_values.values.get("scf_late_rise_start_step")) or None
        if scf_values.values.get("scf_late_rise_baseline_mean") is not None:
            live["scf_late_rise_baseline_mean"] = _safe_float(scf_values.values.get("scf_late_rise_baseline_mean"))
        if scf_values.values.get("scf_late_rise_late_mean") is not None:
            live["scf_late_rise_late_mean"] = _safe_float(scf_values.values.get("scf_late_rise_late_mean"))
        if scf_values.values.get("scf_late_iteration_slope") is not None:
            live["scf_late_iteration_slope"] = _safe_float(scf_values.values.get("scf_late_iteration_slope"))
        near_ratio = _safe_float(scf_values.values.get("near_max_scf_ratio"))
        if near_ratio is not None:
            live["near_max_scf_ratio"] = near_ratio

    def _apply_monitor_warning(
        self,
        run: RunRecord,
        repo: RunRepository,
        live: dict[str, Any],
        *,
        health_state: str,
        health_message: str,
        recommendation: str | None = None,
        reasons: list[str] | None = None,
        remote_files: dict[str, dict[str, Any]],
    ) -> RunRecord:
        previous_health = str(live.get("health_state") or "")
        previous_message = str(live.get("health_message") or "")
        previous_recommendation = str(live.get("recommendation") or "")
        previous_reasons = list(live.get("reasons") or [])
        live["remote_files"] = remote_files
        live["health_state"] = health_state
        live["health_message"] = health_message
        live["recommendation"] = recommendation or ("inspect_or_stop" if health_state in {"warning", "stalled"} else "continue")
        live["reasons"] = reasons or [health_message]
        run.live_monitor = _refresh_monitor_contract(run, live)
        run.updated_at = _utcnow()
        repo.update_run(run)
        if (
            run.live_monitor["health_state"] != previous_health
            or run.live_monitor["health_message"] != previous_message
            or str(run.live_monitor.get("recommendation") or "") != previous_recommendation
            or list(run.live_monitor.get("reasons") or []) != previous_reasons
        ):
            repo.add_event(
                run.run_id,
                event_type="run.monitor_warning",
                status=run.status,
                message=run.live_monitor["health_message"],
                payload={
                    "health_state": run.live_monitor["health_state"],
                    "recommendation": run.live_monitor.get("recommendation"),
                    "reasons": run.live_monitor.get("reasons") or [],
                },
            )
        return run

    def _apply_generic_monitor_update(
        self,
        run: RunRecord,
        repo: RunRepository,
        live: dict[str, Any],
        remote_files: dict[str, dict[str, Any]],
    ) -> RunRecord:
        definition = monitor_schema(live.get("monitor_kind"))
        snapshot = _parse_generic_cp2k_task_snapshot(Path(run.raw_results_dir), remote_files, definition)
        live["remote_files"] = remote_files
        live["last_output_update_at"] = _remote_files_last_update(remote_files)
        live["main_output_path"] = snapshot.get("main_output_path")
        live["stdout_path"] = snapshot.get("stdout_path")
        for key, value in snapshot.get("values", {}).items():
            live[key] = value

        previous_health = str(live.get("health_state") or "")
        previous_message = str(live.get("health_message") or "")
        previous_recommendation = str(live.get("recommendation") or "")
        previous_reasons = list(live.get("reasons") or [])

        fatal_reasons = snapshot.get("fatal_reasons") or []
        if fatal_reasons:
            live["health_state"] = "failed"
            live["recommendation"] = "stop_and_debug"
            live["reasons"] = [str(item) for item in fatal_reasons]
            live["why_items"] = []
            live["health_message"] = _derive_health_message(live["recommendation"], live["reasons"])
        elif snapshot.get("has_parseable_output"):
            preview_artifacts = _monitor_artifacts_for_run(run, live, definition)
            health = evaluate_task_definition_health(
                definition,
                snapshot.get("values", {}),
                preview_artifacts,
                has_parseable_output=True,
                run_status=run.status,
            )
            live["health_state"] = health["health_state"]
            live["recommendation"] = health.get("recommendation")
            live["reasons"] = health.get("reasons") or []
            live["why_items"] = []
            live["health_message"] = health["health_message"]
        else:
            if str(run.status or "").lower() == "running":
                health = evaluate_task_definition_health(
                    definition,
                    snapshot.get("values", {}),
                    _monitor_artifacts_for_run(run, live, definition),
                    has_parseable_output=False,
                    run_status=run.status,
                )
                live["health_state"] = health["health_state"]
                live["recommendation"] = health.get("recommendation")
                live["reasons"] = health.get("reasons") or []
                live["why_items"] = []
                live["health_message"] = health["health_message"]

        run.live_monitor = _refresh_monitor_contract(run, live)
        run.updated_at = _utcnow()
        repo.update_run(run)
        if run.live_monitor["health_state"] in {"warning", "stalled", "failed", "watch"} and (
            run.live_monitor["health_state"] != previous_health
            or run.live_monitor["health_message"] != previous_message
            or str(run.live_monitor.get("recommendation") or "") != previous_recommendation
            or list(run.live_monitor.get("reasons") or []) != previous_reasons
        ):
            repo.add_event(
                run.run_id,
                event_type="run.monitor_warning",
                status=run.status,
                message=run.live_monitor["health_message"],
                payload={
                    "health_state": run.live_monitor["health_state"],
                    "recommendation": run.live_monitor.get("recommendation"),
                    "reasons": run.live_monitor.get("reasons") or [],
                },
            )
        return run

    def render_submission_bundle(self, run: RunRecord) -> tuple[str, str]:
        submit_dir = Path(run.submit_dir)
        _reset_directory(submit_dir)
        _copy_tree_contents(Path(run.inputs_dir), submit_dir)
        normalized_input = validate_generated_inputs(
            run.target,
            software=self.name,
            local_dir=submit_dir,
            input_file=run.input_file,
        )
        return render_generated_script(
            run.target,
            software=self.name,
            job_name=run.job_name,
            queue=run.queue or "",
            ppn=int(run.ppn or 0),
            walltime=run.walltime,
            input_file=normalized_input,
            output_file=_cp2k_output_file_from_submit_dir(submit_dir),
            local_dir=submit_dir,
        )

    def _monitor_fetch_patterns(
        self,
        run: RunRecord,
        remote_files: dict[str, dict[str, Any]],
        live: dict[str, Any] | None = None,
    ) -> list[str]:
        task_id = _cp2k_task_id_for_run(run)
        context = _cp2k_context_for_run(run)
        if task_id and context:
            try:
                return _cp2k_launch_service().monitor_fetch_patterns(task_id, context)
            except Exception:
                pass
        names = set(remote_files.keys())
        patterns = ["*.o*", "*.e*"]
        if any(name.endswith(".ener") for name in names):
            patterns.insert(0, "*.ener")
        if any(name.endswith(".out") for name in names):
            patterns.insert(0, "*.out")
        definition = monitor_schema((live or {}).get("monitor_kind"))
        for item in definition.extraction.get("artifacts", []):
            for pattern in item.get("path_patterns", []):
                text = str(pattern or "").strip()
                if text and text not in patterns:
                    patterns.append(text)
        return patterns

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

    def _import_fetch_patterns(self, target: Any) -> list[str]:
        scheduler = infer_scheduler(target.submit_command, target.scheduler)
        script_name = "job.pbs" if scheduler == "pbs" else "job.slurm"
        return [
            script_name,
            "*.inp",
            "*.xyz",
            "*.cif",
            "*.cell",
            "*.pdb",
            "*.psf",
            "*.top",
            "*.itp",
            "*.inc",
            "*.dat",
            "*.json",
        ]


class AutomationService:
    def __init__(
        self,
        broker: AutoSimLabBroker,
        *,
        repo: RunRepository | None = None,
    ) -> None:
        self.broker = broker
        self.repo = repo or RunRepository()
        self._worker_owner = f"{os.getpid()}-{uuid.uuid4().hex[:8]}"

    def create_run(self, spec: RunSpec) -> RunRecord:
        workflow = self._workflow_for(spec.software)
        return workflow.create_run(self.broker, self.repo, spec)

    def supports_workflow(self, software: str) -> bool:
        try:
            self._workflow_for(software)
        except RuntimeError:
            return False
        return True

    def supports_import(self, software: str) -> bool:
        try:
            workflow = self._workflow_for(software)
        except RuntimeError:
            return False
        return hasattr(workflow, "import_run")

    def import_remote_run(self, spec: ImportedRunSpec) -> RunRecord:
        workflow = self._workflow_for(spec.software)
        if not hasattr(workflow, "import_run"):
            raise RuntimeError(f"Automation import is not implemented for {spec.software!r}")
        run = workflow.import_run(self.broker, self.repo, spec)
        refreshed = self.poll_runs(run.run_id)
        if refreshed:
            run = refreshed[0]
        return run

    def resolve_project_identity(
        self,
        *,
        project_id: str | None = None,
        project_name: str | None = None,
        project_source: str | None = None,
        default_name: str,
    ) -> dict[str, str]:
        return _resolve_project_identity(
            self.repo,
            requested_project_id=project_id,
            requested_project_name=project_name,
            default_project_name=default_name,
            project_source=project_source,
        )

    def list_runs(
        self,
        *,
        statuses: list[str] | None = None,
        software: str | None = None,
    ) -> list[dict[str, Any]]:
        runs = self.repo.list_runs(statuses=statuses, software=software)
        return [self._serialize_run(run) for run in runs]

    def serialize_run(self, run: RunRecord) -> dict[str, Any]:
        return self._serialize_run(run)

    def _ensure_terminal_attempt_frozen(self, run: RunRecord) -> RunRecord:
        entry = _current_attempt_entry(run)
        if entry is None:
            return run
        if str(run.status or "").lower() == "submit_failed":
            return run
        if not _attempt_is_terminal_status(run.status):
            return run
        effective_state = _attempt_effective_final_sync_state(entry, status=run.status)
        if effective_state in {"succeeded", "legacy_unverified"}:
            return run
        if not str(entry.get("remote_dir") or run.remote_dir or "").strip():
            return run
        return self.ensure_frozen_raw_results(run.run_id, attempt_index=_current_attempt_index(run))

    def get_run_detail(self, run_id: str, *, attempt_index: int | None = None) -> dict[str, Any]:
        run = self.repo.get_run(run_id)
        requested_attempt_index = _current_attempt_index(run) if attempt_index is None else attempt_index
        if requested_attempt_index != _current_attempt_index(run):
            run = _run_for_attempt(run, requested_attempt_index)
        run = self._ensure_terminal_attempt_frozen(run)
        if _needs_cp2k_detail_backfill(run):
            workflow = self._workflow_for(run.software)
            backfill = getattr(workflow, "backfill_local_detail_monitor", None)
            if callable(backfill):
                run = backfill(run, self.repo, self.broker.config)
        run.live_monitor = _refresh_monitor_contract(run, run.live_monitor)
        live_curves = _load_cached_live_curves(run)
        if live_curves is None:
            live_curves = _load_cp2k_live_curves(run)
            _write_live_curves_cache(run, live_curves)
        current_attempt_index = _current_attempt_index(run)
        run_payload = self.serialize_run(run)
        run_payload["retry_assessment"] = self._retry_assessment_for_detail(run)
        return {
            "run": run_payload,
            "approvals": [asdict(item) for item in self.repo.list_approvals(run_id, attempt_index=current_attempt_index)],
            "live_monitor": run.live_monitor,
            "step_metrics": [
                asdict(item)
                for item in self.repo.list_step_metrics(
                    run_id,
                    attempt_index=current_attempt_index,
                    limit=20,
                    descending=True,
                )
            ],
            "live_curves": live_curves,
            "attempts": [_attempt_api_entry(item) for item in _active_attempt_entries(run.manifest or {})],
            "deleted_attempts": [_attempt_api_entry(item) for item in _deleted_attempt_entries(run.manifest or {})],
            "current_attempt_index": current_attempt_index,
        }

    def analyze_run(self, run_id: str, *, attempt_index: int | None = None) -> RunRecord:
        run = self.repo.get_run(run_id)
        if attempt_index is not None and attempt_index != _current_attempt_index(run):
            run = _run_for_attempt(run, attempt_index)
        run = self.ensure_frozen_raw_results(run.run_id, attempt_index=_current_attempt_index(run))
        workflow = self._workflow_for(run.software)
        analyze = getattr(workflow, "analyze_run", None)
        if not callable(analyze):
            raise RuntimeError(f"Analysis is not implemented for {run.software!r}")
        return analyze(run, self.repo)

    def auto_analyze_completed_runs(self, run_id: str | None = None) -> list[RunRecord]:
        runs = [self.repo.get_run(run_id)] if run_id else self.repo.list_runs(statuses=["completed"])
        analyzed: list[RunRecord] = []
        for run in runs:
            if not self._should_auto_analyze(run):
                continue
            try:
                analyzed.append(self.analyze_run(run.run_id, attempt_index=_current_attempt_index(run)))
            except Exception as exc:
                run = self.repo.get_run(run.run_id)
                run.analysis = {
                    **dict(run.analysis or {}),
                    "error": str(exc),
                }
                run.updated_at = _utcnow()
                self.repo.update_run(run)
                self.repo.add_event(
                    run.run_id,
                    event_type="run.analysis_failed",
                    status=run.status,
                    message=str(exc),
                    payload={"error": str(exc)},
                )
        return analyzed

    def approve(self, run_id: str, *, action: str, note: str | None = None, attempt_index: int | None = None) -> RunRecord:
        run = self.repo.get_run(run_id)
        selected_attempt_index = _current_attempt_index(run) if attempt_index is None else attempt_index
        approval = self.repo.get_latest_approval(run_id, action, attempt_index=selected_attempt_index if action == "retry" else selected_attempt_index)
        if approval is None or approval.status != "pending":
            raise RuntimeError(f"No pending {action!r} approval exists for run {run_id}")
        if action == "submit":
            self.repo.resolve_approval(approval.approval_id, status="approved", resolved_note=note)
            self.repo.add_event(
                run_id,
                event_type="approval.approved",
                status=run.status,
                message=f"Approved action {action}",
                payload={"action": action, "note": note or ""},
            )
            run.status = "draft"
            run.updated_at = _utcnow()
            run.last_error = None
            self.repo.update_run(run)
            return self.process_submit(run_id, action=action)
        if action == "retry":
            payload = dict(approval.payload or {})
            try:
                run = self.repo.get_run(run_id)
                source_attempt_index = _safe_int(payload.get("source_attempt_index"))
                if source_attempt_index != _current_attempt_index(run):
                    run = _run_for_attempt(run, source_attempt_index)
                run = self._ensure_terminal_attempt_frozen(run)
                run = _apply_retry_overrides(run, payload)
                workflow = self._workflow_for(run.software)
                prepare_retry = getattr(workflow, "prepare_retry", None)
                if callable(prepare_retry):
                    run = prepare_retry(run, self.repo)
                run.status = "draft"
                run.updated_at = _utcnow()
                run.last_error = None
                self.repo.update_run(run)
                submitted = self.process_submit(run_id, action=action)
            except Exception as exc:
                failed_run = self.repo.get_run(run_id)
                failed_run.status = "awaiting_retry_approval"
                failed_run.updated_at = _utcnow()
                failed_run.last_error = str(exc)
                failed_run.live_monitor = _refresh_monitor_contract(failed_run, failed_run.live_monitor)
                self.repo.update_run(failed_run)
                self.repo.add_event(
                    run_id,
                    event_type="run.retry_failed",
                    status=failed_run.status,
                    message=str(exc),
                    payload={"action": action, "note": note or "", "error": str(exc)},
                )
                raise
            self.repo.resolve_approval(approval.approval_id, status="approved", resolved_note=note)
            self.repo.add_event(
                run_id,
                event_type="approval.approved",
                status=submitted.status,
                message=f"Approved action {action}",
                payload={"action": action, "note": note or "", "payload": payload},
            )
            return submitted
        raise RuntimeError(f"Unsupported approval action: {action}")

    def cancel(self, run_id: str, *, note: str | None = None) -> RunRecord:
        run = self.repo.get_run(run_id)
        if run.status in {"completed", "cancelled", "cancelling"}:
            return run
        if run.job_id:
            self._cancel_remote_job(run)
            run.status = "cancelling"
            live = _normalize_live_monitor(run.live_monitor)
            live["scheduler_state"] = "cancelling"
            live["health_state"] = "watch"
            live["health_message"] = "Cancel requested; waiting for scheduler confirmation."
            live["recommendation"] = None
            live["reasons"] = []
            run.live_monitor = _refresh_monitor_contract(run, live)
            run.updated_at = _utcnow()
            self.repo.update_run(run)
            self.repo.add_event(
                run_id,
                event_type="run.cancel_requested",
                status=run.status,
                message="Cancel requested; waiting for scheduler confirmation",
                payload={"note": note or "", "job_id": run.job_id or ""},
            )
            refreshed = self.poll_runs(run.run_id)
            return refreshed[0] if refreshed else self.repo.get_run(run.run_id)
        run.status = "cancelled"
        live = _normalize_live_monitor(run.live_monitor)
        live["scheduler_state"] = "cancelled"
        live["health_state"] = "cancelled"
        live["health_message"] = "Run was cancelled."
        live["recommendation"] = None
        live["reasons"] = []
        run.live_monitor = _refresh_monitor_contract(run, live)
        _maybe_mark_current_attempt_pending_final_sync(run, reason="Attempt was cancelled; syncing final outputs before any retry or analysis.")
        run.updated_at = _utcnow()
        self.repo.update_run(run)
        self.repo.add_event(
            run_id,
            event_type="run.cancelled",
            status=run.status,
            message="Cancelled run",
            payload={"note": note or "", "job_id": run.job_id or ""},
        )
        return run

    def delete_run(self, run_id: str) -> dict[str, Any]:
        deleted = self._delete_runs([run_id])
        return {"deleted_run_ids": [run.run_id for run in deleted]}

    def delete_run_attempt(self, run_id: str, *, attempt_index: int) -> dict[str, Any]:
        run = self.repo.get_run(run_id)
        manifest = dict(run.manifest or {})
        entry = _attempt_entry(manifest, attempt_index)
        if entry is None or _attempt_is_deleted(entry):
            raise RuntimeError(f"Unknown attempt {attempt_index} for run {run_id}")
        active_attempts = _active_attempt_entries(manifest)
        if len(active_attempts) <= 1:
            raise RuntimeError("The last remaining attempt cannot be deleted from attempt view; delete the whole run/project instead.")
        is_current_attempt = attempt_index == _current_attempt_index(manifest)
        if is_current_attempt:
            attempt_status = str(run.status or "").strip().lower()
            if attempt_status in {"queued", "running", "submitting", "cancelling", "awaiting_submit_approval", "awaiting_retry_approval"}:
                raise RuntimeError(f"Attempt {attempt_index} is still active and cannot be deleted locally yet.")

        deleted_at = _utcnow()
        trashed_attempt_dir = _trash_attempt_workspace(run.run_dir, attempt_index, deleted_at=deleted_at)
        _upsert_attempt_entry(
            manifest,
            run.run_dir,
            attempt_index,
            updates={
                "deleted_at": deleted_at,
                "trashed_attempt_dir": str(trashed_attempt_dir) if trashed_attempt_dir is not None else None,
            },
        )

        selected_deleted_current = is_current_attempt
        if selected_deleted_current:
            replacement_index = _latest_active_attempt_index(manifest, exclude={attempt_index})
            if replacement_index is None:
                raise RuntimeError(f"Run {run_id} has no remaining attempt after deleting {attempt_index}")
            manifest["current_attempt_index"] = replacement_index
            run.manifest = manifest
            _load_attempt_into_run(run, replacement_index)
        else:
            run.manifest = manifest
        run.updated_at = deleted_at
        self.repo.update_run(run)
        self.repo.add_event(
            run_id,
            event_type="run.attempt_deleted",
            status=run.status,
            message=f"Deleted local attempt {attempt_index}",
            payload={
                "attempt_index": attempt_index,
                "deleted_at": deleted_at,
                "replacement_attempt_index": _current_attempt_index(run) if selected_deleted_current else None,
            },
        )
        return {
            "run": self._serialize_run(run),
            "deleted_attempt_index": attempt_index,
            "current_attempt_index": _current_attempt_index(run),
        }

    def restore_run_attempt(self, run_id: str, *, attempt_index: int) -> dict[str, Any]:
        run = self.repo.get_run(run_id)
        manifest = dict(run.manifest or {})
        entry = _attempt_entry(manifest, attempt_index)
        if entry is None or not _attempt_is_deleted(entry):
            raise RuntimeError(f"Attempt {attempt_index} is not deleted for run {run_id}")
        _restore_trashed_attempt_workspace(entry, run.run_dir, attempt_index)
        _upsert_attempt_entry(
            manifest,
            run.run_dir,
            attempt_index,
            updates={
                "deleted_at": None,
                "trashed_attempt_dir": None,
            },
        )
        run.manifest = manifest
        run.updated_at = _utcnow()
        self.repo.update_run(run)
        self.repo.add_event(
            run_id,
            event_type="run.attempt_restored",
            status=run.status,
            message=f"Restored local attempt {attempt_index}",
            payload={"attempt_index": attempt_index},
        )
        return {
            "run": self._serialize_run(run),
            "restored_attempt_index": attempt_index,
            "current_attempt_index": _current_attempt_index(run),
        }

    def delete_task_group(self, group_id: str) -> dict[str, Any]:
        requested_group_id = group_id
        members = [run for run in self.repo.list_runs() if _project_metadata(run)["project_id"] == group_id]
        if not members:
            legacy_matches = [run for run in self.repo.list_runs() if _task_group_metadata(run)["task_group_id"] == group_id]
            if legacy_matches:
                project_id = _project_metadata(legacy_matches[0])["project_id"]
                members = [run for run in self.repo.list_runs() if _project_metadata(run)["project_id"] == project_id]
                group_id = project_id
        if not members:
            raise RuntimeError(f"Unknown task group: {group_id}")
        deleted = self._delete_runs([run.run_id for run in members])
        return {
            "deleted_run_ids": [run.run_id for run in deleted],
            "deleted_group_id": requested_group_id,
        }

    def refresh_runs(self, run_id: str | None = None) -> dict[str, list[str]]:
        polled = [run.run_id for run in self.poll_runs(run_id)]
        monitored = [run.run_id for run in self.monitor_live_runs(run_id)]
        finalized = [run.run_id for run in self.finalize_terminal_attempts(run_id)]
        return {"polled": polled, "monitored": monitored, "finalized": finalized}

    def finalize_terminal_attempts(self, run_id: str | None = None) -> list[RunRecord]:
        runs = [self.repo.get_run(run_id)] if run_id else self.repo.list_runs()
        finalized: list[RunRecord] = []
        for run in runs:
            entry = _current_attempt_entry(run)
            if entry is None:
                continue
            status = _attempt_status_value(entry, current=True, current_status=run.status)
            state = _attempt_effective_final_sync_state(entry, status=status)
            if not _attempt_is_terminal_status(status):
                continue
            if state in {"succeeded", "legacy_unverified"}:
                continue
            try:
                finalized.append(self.ensure_frozen_raw_results(run.run_id, attempt_index=_current_attempt_index(run)))
            except Exception:
                continue
        return finalized

    def ensure_frozen_raw_results(self, run_id: str, *, attempt_index: int | None = None) -> RunRecord:
        run = self.repo.get_run(run_id)
        if attempt_index is not None and attempt_index != _current_attempt_index(run):
            run = _run_for_attempt(run, attempt_index)
        entry = _current_attempt_entry(run)
        if entry is None:
            raise RuntimeError(f"Unknown current attempt for run {run_id}")
        effective_status = _attempt_status_value(entry, current=True, current_status=run.status)
        if not _attempt_is_terminal_status(effective_status):
            return run
        effective_state = _attempt_effective_final_sync_state(entry, status=effective_status)
        if effective_state in {"succeeded", "legacy_unverified"}:
            return run

        manifest = dict(run.manifest or {})
        current_attempt_index = _current_attempt_index(run)
        started_at = _utcnow()
        _mark_attempt_final_sync_state(
            manifest,
            run.run_dir,
            current_attempt_index,
            state="running",
            reason="Syncing final remote outputs into the attempt raw_results directory.",
            started_at=started_at,
            finished_at=None,
            error=None,
        )
        run.manifest = manifest
        run.updated_at = started_at
        self.repo.update_run(run)

        stage_dir = _attempt_final_sync_stage_dir(run)
        final_dir = Path(run.raw_results_dir).expanduser().resolve()
        if stage_dir.exists():
            shutil.rmtree(stage_dir)

        try:
            freeze_manifest: dict[str, Any] | None = None
            for sync_attempt in range(FINAL_SYNC_REMOTE_STABILITY_ATTEMPTS if run.remote_dir else 1):
                if stage_dir.exists():
                    shutil.rmtree(stage_dir)
                stage_dir.mkdir(parents=True, exist_ok=True)

                remote_manifest_before = _probe_remote_final_sync_files(self.broker, run) if run.remote_dir else {}
                if run.remote_dir:
                    command = self.broker.build_fetch_command(
                        run.target,
                        remote_path=f"{str(run.remote_dir).rstrip('/')}/",
                        local_path=f"{stage_dir}/",
                        account=run.account,
                    )
                    result = self.broker.runner.run(command, timeout=120)
                    if result.returncode != 0:
                        detail = (result.stderr or result.stdout).strip() or f"exit {result.returncode}"
                        raise RuntimeError(f"Could not fetch final remote outputs: {detail}")
                elif final_dir.exists():
                    _copy_tree_contents(final_dir, stage_dir)

                staged_run = copy.deepcopy(run)
                staged_run.raw_results_dir = str(stage_dir)
                allow_incomplete_terminal_snapshot = str(run.status or "").lower() in {"cancelled", "stalled"}
                cancelled_without_execution_outputs = (
                    str(run.status or "").lower() == "cancelled"
                    and not _raw_results_has_execution_outputs(Path(staged_run.raw_results_dir))
                )
                missing_outputs = [] if cancelled_without_execution_outputs else _validate_attempt_raw_results_complete(staged_run)
                if missing_outputs and not allow_incomplete_terminal_snapshot:
                    raise RuntimeError("Final raw results are incomplete: missing " + ", ".join(missing_outputs))

                remote_manifest_after = _probe_remote_final_sync_files(self.broker, run) if run.remote_dir else {}
                if run.remote_dir and _remote_file_stats_changed(remote_manifest_before, remote_manifest_after):
                    if sync_attempt + 1 >= FINAL_SYNC_REMOTE_STABILITY_ATTEMPTS:
                        raise RuntimeError(
                            "Remote outputs kept changing during final sync; retried until the stability limit was reached."
                        )
                    continue
                reference_manifest = remote_manifest_after or remote_manifest_before
                if run.remote_dir and reference_manifest and not _local_tree_matches_remote_manifest(stage_dir, reference_manifest):
                    if sync_attempt + 1 >= FINAL_SYNC_REMOTE_STABILITY_ATTEMPTS:
                        raise RuntimeError(
                            "Fetched final outputs do not match the latest remote snapshot after repeated retries."
                        )
                    continue

                freeze_manifest = _build_raw_results_freeze_manifest(staged_run, synced_at=_utcnow())
                freeze_path = stage_dir / ".autosimlab-freeze.json"
                freeze_path.write_text(_dump_json(freeze_manifest, pretty=True), encoding="utf-8")
                break

            if freeze_manifest is None:
                raise RuntimeError("Could not assemble a stable final raw_results snapshot.")

            _replace_directory_from_stage(final_dir, stage_dir)
            finished_at = _utcnow()
            final_run = copy.deepcopy(run)
            final_run.raw_results_dir = str(final_dir)
            freeze_manifest = _build_raw_results_freeze_manifest(final_run, synced_at=finished_at)
            _attempt_freeze_manifest_path(final_run).write_text(_dump_json(freeze_manifest, pretty=True), encoding="utf-8")

            manifest = dict(run.manifest or {})
            _mark_attempt_final_sync_state(
                manifest,
                run.run_dir,
                current_attempt_index,
                state="succeeded",
                reason="Final remote outputs synced successfully.",
                started_at=started_at,
                finished_at=finished_at,
                error=None,
                frozen_at=finished_at,
                freeze_manifest=freeze_manifest,
            )
            run.manifest = manifest
            live = _normalize_live_monitor(run.live_monitor)
            live["raw_results_frozen_at"] = finished_at
            live["final_sync_state"] = "succeeded"
            run.live_monitor = _refresh_monitor_contract(run, live)
            run.updated_at = finished_at
            self.repo.update_run(run)
            self.repo.add_event(
                run.run_id,
                event_type="run.final_sync_succeeded",
                status=run.status,
                message="Final raw results synced and frozen for this attempt",
                payload={
                    "attempt_index": current_attempt_index,
                    "raw_results_dir": run.raw_results_dir,
                    "file_count": freeze_manifest.get("file_count"),
                    "total_bytes": freeze_manifest.get("total_bytes"),
                },
            )
            _write_live_curves_cache(run, _load_cp2k_live_curves(run))
            return run
        except Exception as exc:
            finished_at = _utcnow()
            if stage_dir.exists():
                shutil.rmtree(stage_dir)
            manifest = dict(run.manifest or {})
            _mark_attempt_final_sync_state(
                manifest,
                run.run_dir,
                current_attempt_index,
                state="failed",
                reason="Final outputs sync failed.",
                started_at=started_at,
                finished_at=finished_at,
                error=str(exc),
            )
            run.manifest = manifest
            live = _normalize_live_monitor(run.live_monitor)
            live["final_sync_state"] = "failed"
            live["final_sync_error"] = str(exc)
            run.live_monitor = _refresh_monitor_contract(run, live)
            run.updated_at = finished_at
            self.repo.update_run(run)
            self.repo.add_event(
                run.run_id,
                event_type="run.final_sync_failed",
                status=run.status,
                message=str(exc),
                payload={"attempt_index": current_attempt_index, "error": str(exc)},
            )
            raise

    def _retry_assessment_for_detail(self, run: RunRecord) -> dict[str, Any]:
        assessment = dict(_retry_assessment_for_run(run))
        latest_pending = self.repo.get_latest_pending_approval(run.run_id, "retry")
        current_attempt_index = _current_attempt_index(run)
        if latest_pending is not None and latest_pending.attempt_index != current_attempt_index:
            assessment.update(
                {
                    "retry_policy": "blocked",
                    "user_message": f"Attempt A{latest_pending.attempt_index} already has a pending retry approval.",
                    "blocked_by_attempt_index": latest_pending.attempt_index,
                }
            )
        return assessment

    def preview_retry_request(
        self,
        run_id: str,
        *,
        attempt_index: int | None = None,
        queue: str | None = None,
        ppn: int | None = None,
        walltime: str | None = None,
        retry_action_type: str | None = None,
        selected_restart_file: str | None = None,
        selected_resume_step: int | None = None,
        selected_wfn_file: str | None = None,
        rebuild_input: bool = False,
    ) -> dict[str, Any]:
        run = self.repo.get_run(run_id)
        if attempt_index is not None and attempt_index != _current_attempt_index(run):
            run = _run_for_attempt(run, attempt_index)
        run = self._ensure_terminal_attempt_frozen(run)
        selected_attempt_index = _current_attempt_index(run)
        latest = self.repo.get_latest_approval(run_id, "retry", attempt_index=selected_attempt_index)
        latest_payload = dict(latest.payload or {}) if latest is not None else {}
        latest_pending = self.repo.get_latest_pending_approval(run_id, "retry")
        if latest_pending is not None and latest_pending.attempt_index != selected_attempt_index:
            raise RuntimeError(f"Attempt A{latest_pending.attempt_index} already has a pending retry approval.")
        approval_payload = (
            latest_payload
            if latest is not None and latest.status == "pending"
            else dict(_retry_assessment_for_run(run))
        )
        if approval_payload.get("retry_policy") == "blocked":
            raise RuntimeError(str(approval_payload.get("user_message") or f"Run {run_id} is not in a retryable state"))
        approval_payload["source_attempt_index"] = selected_attempt_index
        if queue is not None:
            approval_payload["queue"] = queue
        if ppn is not None:
            approval_payload["ppn"] = ppn
        if walltime is not None:
            approval_payload["walltime"] = walltime
        if retry_action_type is not None:
            approval_payload["retry_action_type"] = retry_action_type
        normalized_action = str(approval_payload.get("retry_action_type") or "").strip()
        if normalized_action not in {"resume_exact", "resume_warm", "rerun_fresh"}:
            approval_payload["retry_action_type"] = "rerun_fresh"
        if selected_restart_file is not None:
            approval_payload["selected_restart_file"] = selected_restart_file
        if selected_resume_step is not None:
            approval_payload["selected_resume_step"] = selected_resume_step
        if selected_wfn_file is not None:
            approval_payload["selected_wfn_file"] = selected_wfn_file
        _validate_retry_override_payload(approval_payload)

        preview = dict(approval_payload.get("resume_preview") or {})
        result = {
            "run_id": run_id,
            "source_attempt_index": selected_attempt_index,
            "software": run.software,
            "queue": approval_payload.get("queue") or run.queue,
            "ppn": approval_payload.get("ppn") or run.ppn,
            "walltime": approval_payload.get("walltime") or run.walltime,
            "retry_reason": approval_payload.get("retry_reason"),
            "retry_policy": approval_payload.get("retry_policy"),
            "retry_action_type": approval_payload.get("retry_action_type"),
            "recommended_retry_action_type": preview.get("startup_capability") or approval_payload.get("retry_action_type"),
            "user_message": approval_payload.get("user_message"),
            "candidate_restart_files": list(preview.get("candidate_restart_files") or []),
            "candidate_restart_points": list(preview.get("candidate_restart_points") or []),
            "candidate_wfn_files": list(preview.get("candidate_wfn_files") or []),
            "selected_restart_file": approval_payload.get("selected_restart_file") or preview.get("selected_restart_file"),
            "selected_resume_step": approval_payload.get("selected_resume_step") or preview.get("selected_resume_step"),
            "selected_wfn_file": approval_payload.get("selected_wfn_file") or preview.get("selected_wfn_file"),
            "resume_files": list(preview.get("resume_files") or []),
            "resume_notes": list(preview.get("resume_notes") or []),
        }

        task_id = _cp2k_task_id_for_run(run)
        context = _cp2k_context_for_run(run)
        if task_id and context:
            selection = {
                "retry_action_type": approval_payload.get("retry_action_type"),
                "selected_restart_file": approval_payload.get("selected_restart_file"),
                "selected_resume_step": approval_payload.get("selected_resume_step"),
                "selected_wfn_file": approval_payload.get("selected_wfn_file"),
            }
            plan = _cp2k_restart_service().plan_resume(
                task_id,
                work_dir=Path(run.raw_results_dir),
                context=context,
                selection=selection,
            )
            resumed_context = _cp2k_restart_service().build_resume_context(
                task_id,
                base_context=context,
                work_dir=Path(run.raw_results_dir),
                selection=selection,
            )
            rendered_input = _cp2k_launch_service().renderer.render(task_id, resumed_context)
            saved_input = None if rebuild_input else _normalize_cp2k_retry_input_text(approval_payload.get("edited_input_text"))
            result.update(
                {
                    "task_id": task_id,
                    "retry_action_type": approval_payload.get("retry_action_type"),
                    "candidate_restart_files": list(plan.candidate_restart_files),
                    "candidate_restart_points": list(plan.candidate_restart_points),
                    "candidate_wfn_files": list(plan.candidate_wfn_files),
                    "selected_restart_file": plan.selected_restart_file,
                    "selected_resume_step": plan.selected_resume_step,
                    "selected_wfn_file": plan.selected_wfn_file,
                    "resume_files": list(plan.files_used),
                    "resume_notes": list(plan.notes),
                    "input_text": saved_input or rendered_input,
                }
            )
        return result

    def request_retry(
        self,
        run_id: str,
        *,
        attempt_index: int | None = None,
        note: str | None = None,
        queue: str | None = None,
        ppn: int | None = None,
        walltime: str | None = None,
        retry_action_type: str | None = None,
        selected_restart_file: str | None = None,
        selected_resume_step: int | None = None,
        selected_wfn_file: str | None = None,
        edited_input_text: str | None = None,
    ) -> RunRecord:
        run = self.repo.get_run(run_id)
        if attempt_index is not None and attempt_index != _current_attempt_index(run):
            run = _run_for_attempt(run, attempt_index)
        run = self._ensure_terminal_attempt_frozen(run)
        selected_attempt_index = _current_attempt_index(run)
        latest = self.repo.get_latest_approval(run_id, "retry", attempt_index=selected_attempt_index)
        latest_payload = dict(latest.payload or {}) if latest is not None else {}
        latest_pending = self.repo.get_latest_pending_approval(run_id, "retry")
        if latest_pending is not None and latest_pending.attempt_index != selected_attempt_index:
            raise RuntimeError(f"Attempt A{latest_pending.attempt_index} already has a pending retry approval.")
        editing_pending = bool(latest is not None and latest.status == "pending")
        if editing_pending:
            approval_payload = latest_payload
        else:
            assessment = _retry_assessment_for_run(run)
            if assessment["retry_policy"] == "blocked":
                raise RuntimeError(str(assessment["user_message"] or f"Run {run_id} is not in a retryable state"))
            approval_payload = dict(assessment)
            approval_payload.setdefault("requested_from_status", run.status)
            approval_payload.setdefault(
                "restore_status",
                "stalled" if assessment["retry_policy"] == "cancel_then_retry" and run.status == "running" else run.status,
            )
            approval_payload.setdefault("previous_queue", run.queue)
            approval_payload.setdefault("previous_ppn", run.ppn)
            approval_payload.setdefault("previous_walltime", run.walltime)
            if assessment["retry_policy"] == "cancel_then_retry" and run.job_id:
                cancelled_job_id = run.job_id
                self._cancel_remote_job(run)
                approval_payload["cancelled_job_id"] = cancelled_job_id
                self.repo.add_event(
                    run_id,
                    event_type="run.cancelled_for_retry",
                    status=run.status,
                    message="Cancelled current scheduler job before retry approval",
                    payload={"job_id": cancelled_job_id},
                )
        if queue is not None:
            approval_payload["queue"] = queue
        if ppn is not None:
            approval_payload["ppn"] = ppn
        if walltime is not None:
            approval_payload["walltime"] = walltime
        if retry_action_type is not None:
            approval_payload["retry_action_type"] = retry_action_type
        if str(approval_payload.get("retry_action_type") or "").strip() not in {"resume_exact", "resume_warm", "rerun_fresh"}:
            approval_payload["retry_action_type"] = "rerun_fresh"
        if selected_restart_file is not None:
            approval_payload["selected_restart_file"] = selected_restart_file
        if selected_resume_step is not None:
            approval_payload["selected_resume_step"] = selected_resume_step
        if selected_wfn_file is not None:
            approval_payload["selected_wfn_file"] = selected_wfn_file
        if edited_input_text is not None:
            approval_payload["edited_input_text"] = _normalize_cp2k_retry_input_text(edited_input_text)
        approval_payload["source_attempt_index"] = selected_attempt_index
        _validate_retry_override_payload(approval_payload)
        if latest is None or latest.status != "pending":
            latest = self.repo.create_approval_request(
                run_id,
                attempt_index=selected_attempt_index,
                action="retry",
                note=note or "Retry requested.",
                payload=approval_payload,
            )
        else:
            latest = self.repo.update_approval_payload(latest.approval_id, payload=approval_payload)
        run.status = "awaiting_retry_approval"
        run.updated_at = _utcnow()
        run = _apply_retry_overrides(run, approval_payload, persist_attempt_only=True)
        manifest = dict(run.manifest or {})
        manifest["current_retry_reason"] = approval_payload.get("retry_reason")
        manifest["current_retry_action_type"] = approval_payload.get("retry_action_type")
        _upsert_attempt_entry(
            manifest,
            run.run_dir,
            _current_attempt_index(manifest),
            updates={
                "restore_status": approval_payload.get("restore_status"),
                "retry_reason": approval_payload.get("retry_reason"),
                "retry_action_type": approval_payload.get("retry_action_type"),
                "queue": run.queue,
                "ppn": run.ppn,
                "walltime": run.walltime,
                "file_availability": dict(approval_payload.get("file_availability") or {}),
                "startup_capability": approval_payload.get("startup_capability"),
                "stitch_capability": approval_payload.get("stitch_capability"),
                "analysis_capability": approval_payload.get("analysis_capability"),
                "diagnostic_capability": approval_payload.get("diagnostic_capability"),
                "selected_restart_file": approval_payload.get("selected_restart_file"),
                "selected_resume_step": approval_payload.get("selected_resume_step"),
                "selected_wfn_file": approval_payload.get("selected_wfn_file"),
                "manual_input_override": bool(_normalize_cp2k_retry_input_text(approval_payload.get("edited_input_text"))),
            },
        )
        run.manifest = manifest
        run.live_monitor = _refresh_monitor_contract(run, run.live_monitor)
        self.repo.update_run(run)
        self.repo.add_event(
            run_id,
            event_type="approval.requested",
            status=run.status,
            message="Retry approval updated" if editing_pending else "Retry approval requested",
            payload={"action": "retry", "note": note or "", "payload": approval_payload, "editing": editing_pending},
        )
        return run

    def withdraw_retry_request(self, run_id: str, *, note: str | None = None, attempt_index: int | None = None) -> RunRecord:
        run = self.repo.get_run(run_id)
        selected_attempt_index = _current_attempt_index(run) if attempt_index is None else attempt_index
        approval = self.repo.get_latest_approval(run_id, "retry", attempt_index=selected_attempt_index)
        if approval is None or approval.status != "pending":
            raise RuntimeError(f"No pending 'retry' approval exists for run {run_id}")
        payload = dict(approval.payload or {})
        source_attempt_index = _safe_int(payload.get("source_attempt_index"))
        if source_attempt_index != _current_attempt_index(run):
            run = _run_for_attempt(run, source_attempt_index)
        restore_status = str(payload.get("restore_status") or payload.get("requested_from_status") or "").strip() or "stalled"
        run.status = restore_status
        if "previous_queue" in payload:
            run.queue = payload.get("previous_queue")
        if "previous_ppn" in payload and payload.get("previous_ppn") is not None:
            run.ppn = _safe_int(payload.get("previous_ppn")) or run.ppn
        if "previous_walltime" in payload:
            run.walltime = payload.get("previous_walltime")
        manifest = dict(run.manifest or {})
        manifest["current_retry_reason"] = None
        manifest["current_retry_action_type"] = None
        _upsert_attempt_entry(
            manifest,
            run.run_dir,
            _current_attempt_index(manifest),
            updates={
                "retry_reason": None,
                "retry_action_type": None,
                "selected_restart_file": None,
                "selected_resume_step": None,
                "selected_wfn_file": None,
                "queue": run.queue,
                "ppn": run.ppn,
                "walltime": run.walltime,
            },
        )
        run.manifest = manifest
        live = _normalize_live_monitor(run.live_monitor)
        live["scheduler_state"] = restore_status
        if restore_status == "completed":
            live["health_state"] = live.get("health_state") or "healthy"
        elif restore_status == "stalled":
            live["health_state"] = "stalled"
        elif restore_status == "submit_failed":
            live["health_state"] = "failed"
        run.live_monitor = _refresh_monitor_contract(run, live)
        run.updated_at = _utcnow()
        self.repo.update_run(run)
        self.repo.resolve_approval(approval.approval_id, status="rejected", resolved_note=note or "Retry request withdrawn.")
        self.repo.add_event(
            run_id,
            event_type="approval.withdrawn",
            status=run.status,
            message="Retry approval withdrawn",
            payload={"action": "retry", "note": note or "", "restored_status": restore_status},
        )
        return run

    def process_submit(self, run_id: str, *, action: str = "submit") -> RunRecord:
        run = self.repo.get_run(run_id)
        if run.status not in {"draft", "awaiting_retry_approval", "awaiting_submit_approval"}:
            raise RuntimeError(f"Run {run_id} cannot be submitted from status {run.status}")
        workflow = self._workflow_for(run.software)
        run.status = "submitting"
        run.updated_at = _utcnow()
        run.live_monitor = _refresh_monitor_contract(run, run.live_monitor)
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
        run = self._apply_submission_result(run, result, action=action)
        self.repo.add_event(
            run_id,
            event_type="run.submitted",
            status=run.status,
            message="Scheduler accepted the job",
            payload={"job_id": run.job_id, "remote_dir": run.remote_dir},
        )
        return run

    def poll_runs(self, run_id: str | None = None) -> list[RunRecord]:
        runs = [self.repo.get_run(run_id)] if run_id else self.repo.list_runs(statuses=["queued", "running", "submitting", "cancelling"])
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
            scheduler_unknown_count = _safe_int(live.get("scheduler_unknown_count"))
            if status.state == "queued":
                next_status = "cancelling" if previous_status == "cancelling" else "queued"
                run.last_error = None
                live["scheduler_unknown_count"] = 0
                live["running_started_at"] = None
                live["health_state"] = "watch" if previous_status == "cancelling" else "queued"
                live["health_message"] = (
                    "Cancel requested; scheduler still shows the job queued."
                    if previous_status == "cancelling"
                    else "Job is queued in the scheduler."
                )
                live["recommendation"] = None
                live["reasons"] = []
            elif status.state == "running":
                next_status = "cancelling" if previous_status == "cancelling" else "running"
                run.last_error = None
                live["scheduler_unknown_count"] = 0
                # Track the scheduler start time so no-output grace can be evaluated reliably.
                live["running_started_at"] = live.get("running_started_at") or _utcnow()
                if previous_status == "cancelling":
                    live["health_state"] = "watch"
                    live["health_message"] = "Cancel requested; scheduler still shows the job running."
                    live["recommendation"] = None
                    live["reasons"] = []
                elif live.get("health_state") in {"queued", "running", "", None}:
                    live["health_state"] = "running"
                    live["health_message"] = "Job is running; waiting for parseable AIMD progress."
                    live["recommendation"] = None
                    live["reasons"] = []
            elif status.state == "completed":
                next_status = "cancelled" if previous_status == "cancelling" else "completed"
                run.last_error = None
                live["scheduler_unknown_count"] = 0
                if previous_status == "cancelling":
                    live["scheduler_state"] = "cancelled"
                    live["health_state"] = "cancelled"
                    live["health_message"] = "Scheduler confirmed the cancellation."
                    live["recommendation"] = None
                    live["reasons"] = []
                else:
                    live["health_message"] = "Scheduler marked the job completed."
                    live["recommendation"] = "continue"
                    live["reasons"] = ["Scheduler marked the job completed."]
            elif status.state == "failed":
                next_status = "cancelled" if previous_status == "cancelling" else "stalled"
                run.last_error = None if previous_status == "cancelling" else (status.detail or f"Scheduler reported {status.raw_state or status.state}")
                live["scheduler_unknown_count"] = 0
                if previous_status == "cancelling":
                    live["scheduler_state"] = "cancelled"
                    live["health_state"] = "cancelled"
                    live["recommendation"] = None
                    live["reasons"] = []
                    live["health_message"] = "Scheduler confirmed the cancellation."
                else:
                    live["health_state"] = "failed"
                    live["recommendation"] = "stop_and_debug"
                    live["reasons"] = [run.last_error]
                    live["health_message"] = _derive_health_message(live.get("recommendation"), live["reasons"])
            elif status.state == "unknown":
                scheduler_unknown_count += 1
                live["scheduler_unknown_count"] = scheduler_unknown_count
                run.last_error = status.detail or f"Scheduler reported {status.raw_state or status.state}"
                if previous_status == "cancelling":
                    if scheduler_unknown_count <= SCHEDULER_UNKNOWN_GRACE_POLLS:
                        next_status = "cancelling"
                        live["health_state"] = "watch"
                        live["recommendation"] = None
                        live["reasons"] = []
                        live["health_message"] = "Cancel requested; waiting for scheduler confirmation."
                    else:
                        next_status = "cancelled"
                        run.last_error = None
                        live["scheduler_state"] = "cancelled"
                        live["health_state"] = "cancelled"
                        live["recommendation"] = None
                        live["reasons"] = []
                        live["health_message"] = "Scheduler visibility disappeared after the cancel request; treating the job as cancelled."
                    if next_status != run.status:
                        run.status = next_status
                    run.live_monitor = _refresh_monitor_contract(run, live)
                    if _attempt_is_terminal_status(run.status):
                        _maybe_mark_current_attempt_pending_final_sync(run)
                    if next_status != previous_status:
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
                    if next_status != previous_status and _attempt_is_terminal_status(run.status):
                        try:
                            run = self.ensure_frozen_raw_results(run.run_id, attempt_index=_current_attempt_index(run))
                        except Exception:
                            pass
                    updated.append(run)
                    continue
                if previous_status in {"queued", "running", "submitting"} and scheduler_unknown_count <= SCHEDULER_UNKNOWN_GRACE_POLLS:
                    next_status = previous_status
                    live["health_state"] = "watch"
                    live["recommendation"] = "continue_watch"
                    live["reasons"] = [f"Scheduler visibility temporarily lost: {run.last_error}"]
                    live["health_message"] = _derive_health_message(live.get("recommendation"), live["reasons"])
                else:
                    next_status = "stalled"
                    live["health_state"] = "stalled"
                    live["recommendation"] = "inspect_or_stop"
                    live["reasons"] = [run.last_error]
                    live["health_message"] = _derive_health_message(live.get("recommendation"), live["reasons"])
            if next_status != run.status:
                run.status = next_status
            run.live_monitor = _refresh_monitor_contract(run, live)
            if _attempt_is_terminal_status(run.status):
                _maybe_mark_current_attempt_pending_final_sync(run)
            if next_status != previous_status:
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
            if next_status != previous_status and _attempt_is_terminal_status(run.status):
                try:
                    run = self.ensure_frozen_raw_results(run.run_id, attempt_index=_current_attempt_index(run))
                except Exception:
                    pass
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
                previous_recommendation = str(live.get("recommendation") or "")
                previous_reasons = list(live.get("reasons") or [])
                live["scheduler_state"] = run.status
                live["health_state"] = "warning"
                live["recommendation"] = "inspect_or_stop"
                live["reasons"] = [f"Live monitor failed: {exc}"]
                live["health_message"] = _derive_health_message(live["recommendation"], live["reasons"])
                run.live_monitor = _refresh_monitor_contract(run, live)
                run.updated_at = _utcnow()
                self.repo.update_run(run)
                if (
                    live["health_state"] != previous_health
                    or live["health_message"] != previous_message
                    or str(live.get("recommendation") or "") != previous_recommendation
                    or list(live.get("reasons") or []) != previous_reasons
                ):
                    self.repo.add_event(
                        run.run_id,
                        event_type="run.monitor_warning",
                        status=run.status,
                        message=live["health_message"],
                        payload={
                            "health_state": "warning",
                            "recommendation": live.get("recommendation"),
                            "reasons": live.get("reasons") or [],
                        },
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
            _ = self.finalize_terminal_attempts()
            _ = self.auto_analyze_completed_runs()
            self.repo.heartbeat_worker_lease(lease_name=lease_name, owner_id=self._worker_owner)
            return {
                "submitted": submitted,
                "polled": polled,
                "monitored": monitored,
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

    def _apply_submission_result(self, run: RunRecord, result: SubmissionResult, *, action: str = "submit") -> RunRecord:
        manifest = dict(run.manifest or {})
        current_attempt = _attempt_entry(manifest, _current_attempt_index(manifest)) or {}
        previous_remote_dir = str(current_attempt.get("source_remote_dir") or current_attempt.get("previous_remote_dir") or run.remote_dir or "").strip() or None
        run.job_id = result.job_id
        run.remote_dir = result.remote_dir
        run.submit_command = result.submit_command
        run.queue = result.queue
        run.scheduler = result.scheduler
        run.status = "queued"
        run.updated_at = _utcnow()
        run.last_error = None
        _upsert_attempt_entry(
            manifest,
            run.run_dir,
            _current_attempt_index(manifest),
            updates={
                "action": action,
                "job_id": result.job_id,
                "remote_dir": result.remote_dir,
                "submitted_at": run.updated_at,
                "queue": run.queue,
                "ppn": run.ppn,
                "walltime": run.walltime,
            },
        )
        run.manifest = manifest
        _append_submission_history(
            run,
            action=action,
            job_id=result.job_id,
            remote_dir=result.remote_dir,
            submitted_at=run.updated_at,
            source_remote_dir=previous_remote_dir if action == "retry" else None,
        )
        live = _normalize_live_monitor(run.live_monitor)
        live["scheduler_state"] = "queued"
        live["running_started_at"] = None
        live["health_state"] = "queued"
        live["health_message"] = "Job is queued in the scheduler."
        live["recommendation"] = None
        live["reasons"] = []
        run.live_monitor = _refresh_monitor_contract(run, live)
        self.repo.update_run(run)
        return run

    def _should_auto_analyze(self, run: RunRecord) -> bool:
        if run.status != "completed":
            return False
        entry = _current_attempt_entry(run)
        if entry is None or _attempt_effective_final_sync_state(entry, status=run.status) not in {"succeeded", "legacy_unverified"}:
            return False
        if run.software != "cp2k":
            return False
        task_id = _cp2k_task_id_for_run(run)
        if task_id not in {
            "aimd_nvt_gamma",
            "aimd_npt_i_gamma",
            "aimd_nve_gamma",
            "geo_opt_periodic_gamma_ot",
            "geo_opt_crystal_kpoints",
            "geo_opt_slab_xy",
            "cell_opt_crystal_kpoints",
            "band_structure_kpath",
            "pdos_gamma_supercell",
            "vibrational_analysis_molecule",
        }:
            return False
        summary_path = str((run.analysis or {}).get("summary_path") or "").strip()
        if summary_path and Path(summary_path).exists():
            return False
        return True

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
        attempts = max(1, SCHEDULER_MISSING_RETRY_ATTEMPTS + 1)
        latest_status: SchedulerJobStatus | None = None
        for attempt in range(attempts):
            result = self.broker.runner.run(command, timeout=30)
            if result.returncode != 0 and not result.stdout.strip() and not result.stderr.strip():
                latest_status = SchedulerJobStatus(job_id=run.job_id, state="unknown", raw_state="", found=False, detail=f"exit {result.returncode}")
            else:
                latest_status = parse_remote_job_status(scheduler, run.job_id, result.stdout or result.stderr)
            if latest_status.state != "unknown" or latest_status.detail != "Job no longer appears in scheduler output":
                return latest_status
            if attempt + 1 < attempts:
                time.sleep(SCHEDULER_MISSING_RETRY_DELAY_SECONDS)
        return latest_status or SchedulerJobStatus(job_id=run.job_id, state="unknown", raw_state="", found=False, detail="Scheduler status unavailable")

    def _workflow_for(self, software: str) -> CP2KWorkflowAdapter:
        if software == "cp2k":
            return CP2KWorkflowAdapter()
        raise RuntimeError(f"Automation workflow is not implemented for {software!r}")

    def _cancel_remote_job(self, run: RunRecord) -> None:
        target = self.broker.config.target(run.target)
        scheduler = run.scheduler or infer_scheduler(target.submit_command, target.scheduler)
        if not run.job_id:
            return
        command = self.broker.build_login_command(
            run.target,
            account=run.account,
            extra=[build_remote_job_cancel_command(scheduler, run.job_id)],
        )
        result = self.broker.runner.run(command, timeout=30)
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip() or f"exit {result.returncode}"
            raise RuntimeError(f"Could not cancel remote job {run.job_id} on {run.target}: {detail}")

    def _delete_runs(self, run_ids: list[str]) -> list[RunRecord]:
        deleted = self.repo.delete_runs(run_ids)
        cleanup_errors: list[str] = []
        for run in deleted:
            try:
                _delete_local_run_workspace(run)
            except OSError as exc:
                cleanup_errors.append(f"{run.run_id}: {exc}")
        if cleanup_errors:
            raise RuntimeError("Deleted run records, but failed to remove local workspaces: " + "; ".join(cleanup_errors))
        return deleted

    def _serialize_run(self, run: RunRecord) -> dict[str, Any]:
        payload = asdict(run)
        manifest = dict(run.manifest or {})
        current_attempt_index = _current_attempt_index(manifest)
        attempts = []
        for item in _active_attempt_entries(manifest):
            entry = _attempt_api_entry(item)
            entry["status"] = _attempt_status_value(
                item,
                current=_safe_int(item.get("attempt_index")) == current_attempt_index,
                current_status=run.status,
            )
            attempts.append(entry)
        deleted_attempts = [_attempt_api_entry(item) for item in _deleted_attempt_entries(manifest)]
        current_attempt = next(
            (dict(item) for item in attempts if _safe_int(item.get("attempt_index")) == current_attempt_index),
            {},
        )
        payload.update(
            {
                "current_attempt_index": current_attempt_index,
                "attempts": attempts,
                "deleted_attempts": deleted_attempts,
                "current_attempt": current_attempt,
                "final_sync_state": current_attempt.get("final_sync_state"),
                "final_sync_reason": current_attempt.get("final_sync_reason"),
                "final_sync_started_at": current_attempt.get("final_sync_started_at"),
                "final_sync_finished_at": current_attempt.get("final_sync_finished_at"),
                "final_sync_error": current_attempt.get("final_sync_error"),
                "raw_results_frozen_at": current_attempt.get("raw_results_frozen_at"),
                "raw_results_freeze_manifest": current_attempt.get("raw_results_freeze_manifest") or {},
                "current_retry_reason": manifest.get("current_retry_reason"),
                "current_retry_action_type": manifest.get("current_retry_action_type"),
                "retry_assessment": _retry_assessment_for_run(run),
            }
        )
        payload.update(_project_metadata(run))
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
        script = "\n".join(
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
        return "/bin/bash -lc " + shlex.quote(script)
    raise RuntimeError(f"Unsupported scheduler: {scheduler}")


def build_remote_job_cancel_command(scheduler: str, job_id: str) -> str:
    if scheduler == "pbs":
        script = "\n".join(
            [
                "set -e",
                f"job_id={shlex.quote(job_id)}",
                'qdel "$job_id"',
            ]
        )
        return "/bin/bash -lc " + shlex.quote(script)
    if scheduler == "slurm":
        script = "\n".join(
            [
                "set -e",
                f"job_id={job_id!r}",
                'scancel "$job_id"',
            ]
        )
        return "/bin/bash -lc " + shlex.quote(script)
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


def _approval_from_row(row: sqlite3.Row) -> ApprovalRequest:
    return ApprovalRequest(
        approval_id=int(row["approval_id"]),
        run_id=str(row["run_id"]),
        attempt_index=int(row["attempt_index"]) if row["attempt_index"] is not None else 0,
        action=str(row["action"]),
        status=str(row["status"]),
        note=str(row["note"]),
        resolved_note=str(row["resolved_note"]) if row["resolved_note"] is not None else None,
        created_at=str(row["created_at"]),
        resolved_at=str(row["resolved_at"]) if row["resolved_at"] is not None else None,
        payload=_load_json(row["payload_json"]) if "payload_json" in row.keys() else {},
    )


def _step_metric_from_row(row: sqlite3.Row) -> RunStepMetric:
    return RunStepMetric(
        metric_id=int(row["metric_id"]),
        run_id=str(row["run_id"]),
        attempt_index=int(row["attempt_index"]) if row["attempt_index"] is not None else 0,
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
    return dumps_json(payload, pretty=pretty, sort_keys=not pretty)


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


def _build_project_id() -> str:
    return f"proj_{uuid.uuid4().hex[:12]}"


def _normalize_project_name(value: Any) -> str:
    return str(value or "").strip()


def _normalize_source_label(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if text.startswith("remote:"):
        return "remote:" + _trim_path_separators(text[len("remote:") :].strip())
    return _trim_path_separators(text)


def _project_lookup_value(run: RunRecord) -> dict[str, str]:
    manifest = run.manifest if isinstance(run.manifest, dict) else {}
    return {
        "project_id": str(manifest.get("project_id") or "").strip(),
        "project_name": _normalize_project_name(manifest.get("project_name")),
        "project_source": _normalize_source_label(manifest.get("project_source")),
    }


def _resolve_project_identity(
    repo: RunRepository,
    *,
    requested_project_id: str | None,
    requested_project_name: str | None,
    default_project_name: str,
    project_source: str | None,
) -> dict[str, str]:
    normalized_source = _normalize_source_label(project_source)
    normalized_name = _normalize_project_name(requested_project_name) or _normalize_project_name(default_project_name)
    explicit_project_id = str(requested_project_id or "").strip()
    if explicit_project_id:
        return {
            "project_id": explicit_project_id,
            "project_name": normalized_name or explicit_project_id,
            "project_source": normalized_source or "-",
        }

    by_name: dict[str, str] | None = None
    by_source: dict[str, str] | None = None
    for run in repo.list_runs():
        lookup = _project_lookup_value(run)
        if not by_name and normalized_name and lookup["project_name"] == normalized_name and lookup["project_id"]:
            by_name = lookup
        if not by_source and normalized_source and lookup["project_source"] == normalized_source and lookup["project_id"]:
            by_source = lookup
        if by_name and by_source:
            break

    matched = by_name or by_source
    if matched is not None:
        return {
            "project_id": matched["project_id"],
            "project_name": normalized_name or matched["project_name"] or default_project_name,
            "project_source": normalized_source or matched["project_source"] or "-",
        }

    fallback_name = normalized_name or Path(normalized_source.removeprefix("remote:")).name or "project"
    return {
        "project_id": _build_project_id(),
        "project_name": fallback_name,
        "project_source": normalized_source or "-",
    }


def _scheduler_snapshot_for_run(broker: AutoSimLabBroker, target_name: str, *, account: str) -> Any:
    try:
        return broker.scheduler_snapshot(target_name, account=account)
    except TypeError:
        return broker.scheduler_snapshot(target_name)


def _imported_runs_root(repo: RunRepository | None = None) -> Path:
    base = Path(repo.path).expanduser().resolve().parent if repo is not None else DEFAULT_RUNS_DB_PATH.parent
    root = base / "imported_runs"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _local_runs_root(repo: RunRepository | None = None) -> Path:
    base = Path(repo.path).expanduser().resolve().parent if repo is not None else DEFAULT_RUNS_DB_PATH.parent
    root = base / "runs"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _attempt_dir(run_dir: str | Path, attempt_index: int) -> Path:
    return Path(run_dir).expanduser().resolve() / "attempts" / f"{attempt_index:04d}"


def _attempt_layout(run_dir: str | Path, attempt_index: int) -> dict[str, Path]:
    attempt_root = _attempt_dir(run_dir, attempt_index)
    return {
        "attempt_dir": attempt_root,
        "inputs_dir": attempt_root / "inputs",
        "submit_dir": attempt_root / "submit",
        "raw_results_dir": attempt_root / "raw_results",
        "parsed_dir": attempt_root / "parsed",
        "figures_dir": attempt_root / "figures",
        "report_dir": attempt_root / "report",
    }


def _ensure_attempt_layout(run_dir: str | Path, attempt_index: int) -> dict[str, Path]:
    layout = _attempt_layout(run_dir, attempt_index)
    for path in layout.values():
        path.mkdir(parents=True, exist_ok=True)
    return layout


def _current_attempt_index(run_or_manifest: RunRecord | dict[str, Any] | None) -> int:
    manifest = run_or_manifest.manifest if isinstance(run_or_manifest, RunRecord) else (run_or_manifest or {})
    return max(0, _safe_int((manifest or {}).get("current_attempt_index")))


def _attempt_entries(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    raw = manifest.get("attempts") or []
    if not isinstance(raw, list):
        return []
    return [dict(item) for item in raw if isinstance(item, dict)]


def _attempt_is_deleted(entry: dict[str, Any]) -> bool:
    return bool(str(entry.get("deleted_at") or "").strip())


def _active_attempt_entries(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    return [dict(item) for item in _attempt_entries(manifest) if not _attempt_is_deleted(item)]


def _deleted_attempt_entries(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    return [dict(item) for item in _attempt_entries(manifest) if _attempt_is_deleted(item)]


def _attempt_entry(manifest: dict[str, Any], attempt_index: int) -> dict[str, Any] | None:
    for item in _attempt_entries(manifest):
        if _safe_int(item.get("attempt_index")) == attempt_index:
            return item
    return None


def _attempt_status_value(entry: dict[str, Any], *, current: bool, current_status: str) -> str:
    if current:
        return current_status
    status = str(entry.get("status") or "").strip()
    if status == "awaiting_retry_approval":
        restored = str(entry.get("restore_status") or "").strip()
        if restored:
            status = restored
        else:
            status = "stalled" if str(entry.get("last_error") or "").strip() else "completed"
    return status or "completed"


def _attempt_is_terminal_status(status: str | None) -> bool:
    normalized = str(status or "").strip().lower()
    return normalized in {"completed", "cancelled", "stalled", "submit_failed"}


def _attempt_has_local_results(entry: dict[str, Any]) -> bool:
    raw_results_dir = str(entry.get("raw_results_dir") or "").strip()
    if not raw_results_dir:
        return False
    root = Path(raw_results_dir).expanduser()
    if not root.exists():
        return False
    try:
        return any(path.is_file() for path in root.rglob("*"))
    except OSError:
        return False


def _attempt_has_frozen_raw_results(entry: dict[str, Any]) -> bool:
    raw_results_dir = str(entry.get("raw_results_dir") or "").strip()
    if not raw_results_dir:
        return False
    try:
        return (Path(raw_results_dir).expanduser() / ".autosimlab-freeze.json").is_file()
    except OSError:
        return False


def _raw_results_has_execution_outputs(root: Path) -> bool:
    ignored_names = {
        ".autosimlab-freeze.json",
        "context.json",
        "task_spec_snapshot.json",
        "job.pbs",
        "job.slurm",
        "run.sh",
        "input.inp",
    }
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if path.name in ignored_names:
            continue
        if path.suffix == ".inp":
            continue
        return True
    return False


def _cancelled_before_runtime_outputs(run: RunRecord) -> bool:
    if str(run.status or "").strip().lower() != "cancelled":
        return False
    raw_root = Path(run.raw_results_dir).expanduser().resolve()
    if raw_root.exists() and _raw_results_has_execution_outputs(raw_root):
        return False
    live = _normalize_live_monitor(run.live_monitor)
    if _safe_int(live.get("current_step")) > 0:
        return False
    ionic = live.get("ionic_progress") if isinstance(live.get("ionic_progress"), dict) else {}
    if _safe_int(ionic.get("current_step")) > 0:
        return False
    if str(live.get("main_output_path") or "").strip():
        return False
    if str(live.get("energy_file_path") or "").strip():
        return False
    if str(live.get("trajectory_path") or "").strip():
        return False
    return True


def _cancelled_fresh_rerun_allowed(run: RunRecord) -> bool:
    if str(run.status or "").strip().lower() != "cancelled":
        return False
    entry = _current_attempt_entry(run) or {}
    final_sync_state = _attempt_effective_final_sync_state(entry, status=run.status)
    if final_sync_state == "failed":
        return True
    return _cancelled_before_runtime_outputs(run)


def _attempt_effective_final_sync_state(entry: dict[str, Any], *, status: str | None = None) -> str:
    explicit = str(entry.get("final_sync_state") or "").strip()
    if explicit:
        return explicit
    effective_status = str(status if status is not None else entry.get("status") or "").strip()
    if not _attempt_is_terminal_status(effective_status):
        return "not_started"
    if effective_status == "submit_failed":
        return "succeeded"
    if _attempt_has_frozen_raw_results(entry):
        return "succeeded"
    if not str(entry.get("remote_dir") or "").strip() and _attempt_has_local_results(entry):
        return "legacy_unverified"
    return "pending"


def _attempt_health_defaults(status: str) -> tuple[str, str, str | None, list[str]]:
    normalized = str(status or "").strip().lower()
    if normalized == "completed":
        return "completed", "Showing a completed attempt snapshot.", "continue", ["This attempt completed before a newer retry attempt was created."]
    if normalized == "cancelled":
        return "cancelled", "Showing a cancelled attempt snapshot.", None, []
    if normalized == "stalled":
        return "stalled", "Showing a stalled attempt snapshot.", "inspect_or_stop", ["This attempt stalled before a newer retry attempt was created."]
    if normalized == "submit_failed":
        return "failed", "Showing an attempt that failed during submission.", "inspect_or_stop", ["This attempt failed during scheduler submission."]
    if normalized in {"awaiting_submit_approval", "awaiting_retry_approval"}:
        return "queued", "This attempt is waiting for approval.", None, []
    if normalized == "draft":
        return "queued", "This attempt is ready to submit.", None, []
    if normalized == "submitting":
        return "queued", "This attempt is being submitted.", None, []
    if normalized == "queued":
        return "queued", "This attempt is queued in the scheduler.", None, []
    if normalized == "running":
        return "running", "This attempt is running.", None, []
    return "watch", "Showing a previous attempt snapshot.", "continue_watch", []


def _attempt_live_monitor_fallback(run: RunRecord, *, status: str) -> dict[str, Any]:
    health_state, health_message, recommendation, reasons = _attempt_health_defaults(status)
    input_path = Path(run.inputs_dir) / str(run.input_file or "")
    if str(run.software or "").lower() == "cp2k" and run.input_file and input_path.exists():
        monitor_context = detect_cp2k_monitor_context(input_path.read_text(encoding="utf-8", errors="replace"))
        live = _initial_live_monitor(
            scheduler_state=status,
            is_aimd=bool(monitor_context.get("is_aimd")),
            target_steps=monitor_context.get("target_steps"),
            health_state=health_state,
            health_message=health_message,
            monitor_profile="cp2k_aimd_default" if monitor_context.get("monitor_kind") == "cp2k_aimd" else None,
            ensemble=str(monitor_context.get("ensemble") or "unknown"),
            temperature_target_k=_safe_float(monitor_context.get("temperature_target_k")),
            pressure_target_bar=_safe_float(monitor_context.get("pressure_target_bar")),
            timestep_fs=_safe_float(monitor_context.get("timestep_fs")),
            thermo_timecon_fs=_safe_float(monitor_context.get("thermo_timecon_fs")),
            baro_timecon_fs=_safe_float(monitor_context.get("baro_timecon_fs")),
            max_scf=_safe_int(monitor_context.get("max_scf")) or None,
            atom_count=_safe_int(monitor_context.get("atom_count")) or None,
            monitor_kind=str(monitor_context.get("monitor_kind") or "generic"),
            task_family=str(monitor_context.get("task_family") or "generic"),
            run_type=str(monitor_context.get("run_type") or ""),
        )
    else:
        live = _normalize_live_monitor({})
        live["scheduler_state"] = status
        live["health_state"] = health_state
        live["health_message"] = health_message
    live["recommendation"] = recommendation
    live["reasons"] = list(reasons)
    return _refresh_monitor_contract(run, live)


def _attempt_api_entry(entry: dict[str, Any]) -> dict[str, Any]:
    payload = dict(entry)
    payload.pop("live_monitor", None)
    payload["final_sync_state"] = _attempt_effective_final_sync_state(entry)
    return payload


def _base_attempt_entry(run_dir: str | Path, attempt_index: int) -> dict[str, Any]:
    layout = _attempt_layout(run_dir, attempt_index)
    return {
        "attempt_index": attempt_index,
        "attempt_dir": str(layout["attempt_dir"]),
        "inputs_dir": str(layout["inputs_dir"]),
        "submit_dir": str(layout["submit_dir"]),
        "raw_results_dir": str(layout["raw_results_dir"]),
        "parsed_dir": str(layout["parsed_dir"]),
        "figures_dir": str(layout["figures_dir"]),
        "report_dir": str(layout["report_dir"]),
        "job_id": None,
        "remote_dir": None,
        "submitted_at": None,
        "queue": None,
        "ppn": None,
        "walltime": None,
        "input_file": None,
        "action": None,
        "status": None,
        "restore_status": None,
        "last_error": None,
        "source_attempt_index": None,
        "source_remote_dir": None,
        "previous_remote_dir": None,
        "retry_reason": None,
        "retry_action_type": None,
        "resume_mode": None,
        "resume_files": [],
        "staged_resume_files": [],
        "selected_resume_step": None,
        "manual_input_override": False,
        "resume_notes": [],
        "file_availability": {},
        "startup_capability": None,
        "stitch_capability": None,
        "analysis_capability": None,
        "diagnostic_capability": None,
        "deleted_at": None,
        "trashed_attempt_dir": None,
        "final_sync_state": None,
        "final_sync_reason": None,
        "final_sync_started_at": None,
        "final_sync_finished_at": None,
        "final_sync_error": None,
        "raw_results_frozen_at": None,
        "raw_results_freeze_manifest": {},
        "live_monitor": {},
    }


def _upsert_attempt_entry(
    manifest: dict[str, Any],
    run_dir: str | Path,
    attempt_index: int,
    *,
    updates: dict[str, Any] | None = None,
) -> dict[str, Any]:
    attempts = _attempt_entries(manifest)
    target = _attempt_entry(manifest, attempt_index) or _base_attempt_entry(run_dir, attempt_index)
    if updates:
        for key, value in updates.items():
            target[key] = value
    replaced = False
    normalized: list[dict[str, Any]] = []
    for item in attempts:
        if _safe_int(item.get("attempt_index")) == attempt_index:
            normalized.append(target)
            replaced = True
        else:
            normalized.append(item)
    if not replaced:
        normalized.append(target)
    normalized.sort(key=lambda item: _safe_int(item.get("attempt_index")))
    manifest["attempts"] = normalized
    return target


def _current_attempt_entry(run_or_manifest: RunRecord | dict[str, Any] | None) -> dict[str, Any] | None:
    manifest = run_or_manifest.manifest if isinstance(run_or_manifest, RunRecord) else (run_or_manifest or {})
    return _attempt_entry(manifest, _current_attempt_index(manifest))


def _mark_attempt_final_sync_state(
    manifest: dict[str, Any],
    run_dir: str | Path,
    attempt_index: int,
    *,
    state: str,
    reason: str | None = None,
    started_at: str | None = None,
    finished_at: str | None = None,
    error: str | None = None,
    frozen_at: str | None = None,
    freeze_manifest: dict[str, Any] | None = None,
) -> dict[str, Any]:
    updates: dict[str, Any] = {
        "final_sync_state": state,
        "final_sync_reason": reason,
    }
    if started_at is not None:
        updates["final_sync_started_at"] = started_at
    if finished_at is not None:
        updates["final_sync_finished_at"] = finished_at
    if error is not None:
        updates["final_sync_error"] = error
    if frozen_at is not None:
        updates["raw_results_frozen_at"] = frozen_at
    if freeze_manifest is not None:
        updates["raw_results_freeze_manifest"] = dict(freeze_manifest)
    return _upsert_attempt_entry(manifest, run_dir, attempt_index, updates=updates)


def _maybe_mark_current_attempt_pending_final_sync(run: RunRecord, *, reason: str | None = None) -> None:
    manifest = dict(run.manifest or {})
    attempt_index = _current_attempt_index(manifest)
    entry = _attempt_entry(manifest, attempt_index) or {}
    effective_status = _attempt_status_value(entry, current=True, current_status=run.status)
    state = _attempt_effective_final_sync_state(entry, status=effective_status)
    if not _attempt_is_terminal_status(effective_status):
        return
    if state in {"running", "succeeded", "legacy_unverified"}:
        return
    _mark_attempt_final_sync_state(
        manifest,
        run.run_dir,
        attempt_index,
        state="pending",
        reason=reason or str(entry.get("final_sync_reason") or "Attempt reached a terminal state; final results sync is pending."),
        error=None,
    )
    run.manifest = manifest


def _attempt_final_sync_stage_dir(run: RunRecord) -> Path:
    raw_dir = Path(run.raw_results_dir).expanduser().resolve()
    return raw_dir.parent / f"{raw_dir.name}.__finalizing__"


def _attempt_freeze_manifest_path(run: RunRecord) -> Path:
    return Path(run.raw_results_dir).expanduser().resolve() / ".autosimlab-freeze.json"


def _replace_directory_from_stage(target_dir: Path, stage_dir: Path) -> None:
    backup_dir = target_dir.parent / f"{target_dir.name}.__previous__"
    if backup_dir.exists():
        shutil.rmtree(backup_dir)
    if target_dir.exists():
        target_dir.rename(backup_dir)
    try:
        stage_dir.rename(target_dir)
    except Exception:
        if target_dir.exists():
            shutil.rmtree(target_dir)
        if backup_dir.exists():
            backup_dir.rename(target_dir)
        raise
    if backup_dir.exists():
        shutil.rmtree(backup_dir)


def _build_raw_results_freeze_manifest(run: RunRecord, *, synced_at: str) -> dict[str, Any]:
    root = Path(run.raw_results_dir).expanduser().resolve()
    files: list[dict[str, Any]] = []
    total_bytes = 0
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        stat_result = path.stat()
        total_bytes += int(stat_result.st_size)
        files.append(
            {
                "path": str(path.relative_to(root)),
                "size": int(stat_result.st_size),
                "mtime": int(stat_result.st_mtime),
            }
        )
    return {
        "path": str(_attempt_freeze_manifest_path(run)),
        "run_id": run.run_id,
        "attempt_index": _current_attempt_index(run),
        "job_id": run.job_id,
        "remote_dir": run.remote_dir,
        "synced_at": synced_at,
        "file_count": len(files),
        "total_bytes": total_bytes,
        "files": files,
    }


def _validate_attempt_raw_results_complete(run: RunRecord) -> list[str]:
    root = Path(run.raw_results_dir).expanduser().resolve()
    if not root.exists():
        return ["raw_results directory is missing"]
    task_id = _cp2k_task_id_for_run(run)
    context = _cp2k_context_for_run(run)
    if task_id and context:
        task_spec = _cp2k_task_repository().get_task_spec(task_id)
        missing: list[str] = []
        for item in task_spec.outputs.files:
            if not item.required:
                continue
            rendered = render_pack_string(item.path, context)
            if item.glob:
                matches = [path for path in root.rglob(rendered) if path.is_file()]
                if not matches:
                    missing.append(rendered)
            else:
                if not (root / rendered).is_file():
                    missing.append(rendered)
        return missing
    if not any(path.is_file() for path in root.rglob("*")):
        return ["raw_results directory is empty"]
    return []


def _set_current_attempt(run: RunRecord, attempt_index: int) -> dict[str, Path]:
    layout = _attempt_layout(run.run_dir, attempt_index)
    run.inputs_dir = str(layout["inputs_dir"])
    run.submit_dir = str(layout["submit_dir"])
    run.raw_results_dir = str(layout["raw_results_dir"])
    run.parsed_dir = str(layout["parsed_dir"])
    run.figures_dir = str(layout["figures_dir"])
    run.report_dir = str(layout["report_dir"])
    manifest = dict(run.manifest or {})
    manifest["current_attempt_index"] = attempt_index
    _upsert_attempt_entry(manifest, run.run_dir, attempt_index)
    run.manifest = manifest
    return layout


def _run_for_attempt(run: RunRecord, attempt_index: int) -> RunRecord:
    manifest = dict(run.manifest or {})
    entry = _attempt_entry(manifest, attempt_index)
    if entry is None:
        raise RuntimeError(f"Unknown attempt {attempt_index} for run {run.run_id}")
    if _attempt_is_deleted(entry):
        raise RuntimeError(f"Attempt {attempt_index} has been deleted for run {run.run_id}")
    cloned = copy.deepcopy(run)
    layout = _attempt_layout(run.run_dir, attempt_index)
    cloned.inputs_dir = str(entry.get("inputs_dir") or layout["inputs_dir"])
    cloned.submit_dir = str(entry.get("submit_dir") or layout["submit_dir"])
    cloned.raw_results_dir = str(entry.get("raw_results_dir") or layout["raw_results_dir"])
    cloned.parsed_dir = str(entry.get("parsed_dir") or layout["parsed_dir"])
    cloned.figures_dir = str(entry.get("figures_dir") or layout["figures_dir"])
    cloned.report_dir = str(entry.get("report_dir") or layout["report_dir"])
    cloned.job_id = entry.get("job_id")
    cloned.remote_dir = entry.get("remote_dir")
    if entry.get("input_file") is not None:
        cloned.input_file = entry.get("input_file")
    if entry.get("queue") is not None:
        cloned.queue = entry.get("queue")
    if entry.get("ppn") is not None:
        cloned.ppn = _safe_int(entry.get("ppn")) or cloned.ppn
    if entry.get("walltime") is not None:
        cloned.walltime = entry.get("walltime")
    if entry.get("last_error") is not None:
        cloned.last_error = entry.get("last_error")
    manifest["current_attempt_index"] = attempt_index
    manifest["current_retry_reason"] = entry.get("retry_reason")
    manifest["current_retry_action_type"] = entry.get("retry_action_type")
    cloned.manifest = manifest
    snapshot = entry.get("live_monitor")
    selected_status = _attempt_status_value(
        entry,
        current=attempt_index == _current_attempt_index(run),
        current_status=run.status,
    )
    if attempt_index != _current_attempt_index(run):
        cloned.status = selected_status
    if isinstance(snapshot, dict) and snapshot:
        cloned.live_monitor = _refresh_monitor_contract(cloned, copy.deepcopy(snapshot))
    elif attempt_index != _current_attempt_index(run):
        cloned.live_monitor = _attempt_live_monitor_fallback(cloned, status=selected_status)
    analysis = dict(cloned.analysis or {})
    attempt_analysis = dict((analysis.get("attempts") or {}).get(str(attempt_index)) or {})
    if attempt_analysis:
        cloned.analysis = {**attempt_analysis, "attempts": dict(analysis.get("attempts") or {})}
    return cloned


def _load_attempt_into_run(run: RunRecord, attempt_index: int) -> RunRecord:
    restored = _run_for_attempt(run, attempt_index)
    run.inputs_dir = restored.inputs_dir
    run.submit_dir = restored.submit_dir
    run.raw_results_dir = restored.raw_results_dir
    run.parsed_dir = restored.parsed_dir
    run.figures_dir = restored.figures_dir
    run.report_dir = restored.report_dir
    run.job_id = restored.job_id
    run.remote_dir = restored.remote_dir
    run.queue = restored.queue
    run.ppn = restored.ppn
    run.walltime = restored.walltime
    run.input_file = restored.input_file
    run.status = restored.status
    run.last_error = restored.last_error
    run.manifest = restored.manifest
    run.analysis = restored.analysis
    run.live_monitor = restored.live_monitor
    return run


def _next_attempt_index(run_or_manifest: RunRecord | dict[str, Any] | None) -> int:
    manifest = run_or_manifest.manifest if isinstance(run_or_manifest, RunRecord) else (run_or_manifest or {})
    indices = [_safe_int(item.get("attempt_index")) for item in _attempt_entries(manifest)]
    return (max(indices) + 1) if indices else 0


def _latest_active_attempt_index(manifest: dict[str, Any], *, exclude: set[int] | None = None) -> int | None:
    blocked = exclude or set()
    candidates = [
        _safe_int(item.get("attempt_index"))
        for item in _active_attempt_entries(manifest)
        if _safe_int(item.get("attempt_index")) not in blocked
    ]
    return max(candidates) if candidates else None


def _sync_current_attempt_entry(run: RunRecord) -> None:
    manifest = dict(run.manifest or {})
    attempt_index = _current_attempt_index(manifest)
    _upsert_attempt_entry(
        manifest,
        run.run_dir,
        attempt_index,
        updates={
            "status": run.status,
            "last_error": run.last_error,
            "job_id": run.job_id,
            "remote_dir": run.remote_dir,
            "queue": run.queue,
            "ppn": run.ppn,
            "walltime": run.walltime,
            "input_file": run.input_file,
            "live_monitor": copy.deepcopy(run.live_monitor or {}),
        },
    )
    run.manifest = manifest


def _stage_cp2k_resume_files(source_root: Path, destination_root: Path, files_used: list[str]) -> list[str]:
    staged: list[str] = []
    if not files_used:
        return staged
    destination_root.mkdir(parents=True, exist_ok=True)
    for raw_name in files_used:
        file_name = str(raw_name or "").strip()
        if not file_name:
            continue
        source_path = _locate_resume_file(source_root, file_name)
        if source_path is None:
            raise RuntimeError(f"Could not stage restart asset {file_name}: not found under {source_root}")
        shutil.copy2(source_path, destination_root / source_path.name)
        staged.append(source_path.name)
    return staged


def _locate_resume_file(source_root: Path, file_name: str) -> Path | None:
    direct = source_root / file_name
    if direct.is_file():
        return direct
    candidates = sorted(
        (
            path
            for path in source_root.rglob(file_name)
            if path.is_file()
        ),
        key=lambda item: (item.stat().st_mtime, str(item)),
    )
    return candidates[-1] if candidates else None


def _normalize_cp2k_retry_input_text(value: Any) -> str | None:
    text = str(value or "")
    if not text.strip():
        return None
    return text if text.endswith("\n") else text + "\n"


def _reset_live_monitor_for_current_attempt(
    run: RunRecord,
    *,
    scheduler_state: str,
    health_state: str,
    health_message: str,
) -> dict[str, Any]:
    input_path = Path(run.inputs_dir) / str(run.input_file or "")
    if str(run.software or "").lower() == "cp2k" and run.input_file and input_path.exists():
        monitor_context = detect_cp2k_monitor_context(input_path.read_text(encoding="utf-8", errors="replace"))
        live = _initial_live_monitor(
            scheduler_state=scheduler_state,
            is_aimd=bool(monitor_context.get("is_aimd")),
            target_steps=monitor_context.get("target_steps"),
            health_state=health_state,
            health_message=health_message,
            monitor_profile="cp2k_aimd_default" if monitor_context.get("monitor_kind") == "cp2k_aimd" else None,
            ensemble=str(monitor_context.get("ensemble") or "unknown"),
            temperature_target_k=_safe_float(monitor_context.get("temperature_target_k")),
            pressure_target_bar=_safe_float(monitor_context.get("pressure_target_bar")),
            timestep_fs=_safe_float(monitor_context.get("timestep_fs")),
            thermo_timecon_fs=_safe_float(monitor_context.get("thermo_timecon_fs")),
            baro_timecon_fs=_safe_float(monitor_context.get("baro_timecon_fs")),
            max_scf=_safe_int(monitor_context.get("max_scf")) or None,
            atom_count=_safe_int(monitor_context.get("atom_count")) or None,
            monitor_kind=str(monitor_context.get("monitor_kind") or "generic"),
            task_family=str(monitor_context.get("task_family") or "generic"),
            run_type=str(monitor_context.get("run_type") or ""),
        )
        return _refresh_monitor_contract(run, live)
    live = _normalize_live_monitor({})
    live["scheduler_state"] = scheduler_state
    live["health_state"] = health_state
    live["health_message"] = health_message
    live["recommendation"] = None
    live["reasons"] = []
    live["why_items"] = []
    return _refresh_monitor_contract(run, live)


def _trash_attempt_workspace(run_dir: str | Path, attempt_index: int, *, deleted_at: str) -> Path | None:
    attempt_root = _attempt_dir(run_dir, attempt_index)
    if not attempt_root.exists():
        return None
    stamp = re.sub(r"[^0-9]", "", deleted_at)[:14] or dt.datetime.now().strftime("%Y%m%d%H%M%S")
    trash_root = Path(run_dir).expanduser().resolve() / ".trash" / "attempts"
    trash_root.mkdir(parents=True, exist_ok=True)
    destination = trash_root / f"{attempt_index:04d}-{stamp}"
    counter = 1
    while destination.exists():
        destination = trash_root / f"{attempt_index:04d}-{stamp}-{counter}"
        counter += 1
    shutil.move(str(attempt_root), str(destination))
    return destination


def _restore_trashed_attempt_workspace(entry: dict[str, Any], run_dir: str | Path, attempt_index: int) -> None:
    attempt_root = _attempt_dir(run_dir, attempt_index)
    if attempt_root.exists():
        raise RuntimeError(f"Attempt workspace already exists for {attempt_index}: {attempt_root}")
    trashed = str(entry.get("trashed_attempt_dir") or "").strip()
    if not trashed:
        raise RuntimeError(f"Attempt {attempt_index} has no recorded trash location")
    trash_path = Path(trashed).expanduser().resolve()
    if not trash_path.exists():
        raise RuntimeError(f"Deleted attempt workspace is missing: {trash_path}")
    attempt_root.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(trash_path), str(attempt_root))


def _minimal_live_monitor_for_attempt_switch(run: RunRecord) -> dict[str, Any]:
    live = _normalize_live_monitor(run.live_monitor)
    live["scheduler_state"] = run.status
    if run.status == "completed":
        live["health_state"] = "completed"
        live["health_message"] = "Showing the most recent remaining local attempt."
        live["recommendation"] = "continue"
        live["reasons"] = ["Selected attempt was removed locally; switched to the latest remaining attempt."]
    elif run.status == "cancelled":
        live["health_state"] = "cancelled"
        live["health_message"] = "Showing a cancelled local attempt."
        live["recommendation"] = None
        live["reasons"] = []
    else:
        live["health_state"] = "watch"
        live["health_message"] = "Switched to a remaining local attempt after deleting another attempt."
        live["recommendation"] = "continue_watch"
        live["reasons"] = ["Selected attempt was removed locally; switched to the latest remaining attempt."]
    return _refresh_monitor_contract(run, live)


def _parse_imported_submit_settings(target: Any, inputs_dir: Path) -> dict[str, Any]:
    scheduler = infer_scheduler(target.submit_command, target.scheduler)
    script = inputs_dir / ("job.pbs" if scheduler == "pbs" else "job.slurm")
    if not script.exists():
        return {}
    text = script.read_text(encoding="utf-8", errors="replace")
    if scheduler == "pbs":
        return {
            "job_name": _find_first_match(text, r"^#PBS -N\s+(.+)$"),
            "queue": _find_first_match(text, r"^#PBS -q\s+(.+)$"),
            "walltime": _find_first_match(text, r"^#PBS -l walltime=(.+)$"),
            "ppn": _safe_int(_find_first_match(text, r"^#PBS -l nodes=\d+:ppn=(\d+)$")),
        }
    return {
        "job_name": _find_first_match(text, r"^#SBATCH --job-name=(.+)$"),
        "queue": _find_first_match(text, r"^#SBATCH --partition=(.+)$"),
        "walltime": _find_first_match(text, r"^#SBATCH --time=(.+)$"),
        "ppn": _safe_int(_find_first_match(text, r"^#SBATCH --ntasks-per-node=(\d+)$")),
    }


def _find_first_match(text: str, pattern: str) -> str | None:
    match = re.search(pattern, text, flags=re.MULTILINE)
    if not match:
        return None
    value = match.group(1).strip()
    return value or None


def _normalize_job_name(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", value.strip())
    cleaned = cleaned.strip(".-")
    return cleaned or "job"


def _project_metadata(run: RunRecord) -> dict[str, Any]:
    manifest = run.manifest if isinstance(run.manifest, dict) else {}
    project_source = _normalize_source_label(manifest.get("project_source")) or _task_group_source(run)
    project_name = _normalize_project_name(manifest.get("project_name")) or _task_group_label(run, project_source)
    project_id = str(manifest.get("project_id") or "").strip() or _legacy_group_id(run)
    legacy_source = _task_group_source(run)
    legacy_label = _task_group_label(run, legacy_source)
    payload = {
        "project_id": project_id,
        "project_name": project_name,
        "project_source": project_source,
        "is_imported": bool(manifest.get("imported_remote_dir")),
    }
    payload.update(
        {
            # Backward-compatible aliases for older UI and tests.
            "task_group_id": _legacy_group_id(run),
            "task_group_label": legacy_label,
            "task_group_source": legacy_source,
        }
    )
    return payload


def _task_group_metadata(run: RunRecord) -> dict[str, Any]:
    return _project_metadata(run)


def _task_group_source(run: RunRecord) -> str:
    manifest = run.manifest if isinstance(run.manifest, dict) else {}
    candidates = [
        manifest.get("imported_remote_dir"),
        manifest.get("input_source"),
        run.remote_dir,
        run.input_dir,
    ]
    for candidate in candidates:
        normalized = _normalize_source_label(candidate)
        if normalized:
            return normalized
    return "-"


def _task_group_label(run: RunRecord, source: str) -> str:
    if run.job_name:
        return run.job_name
    source_label = source.removeprefix("remote:").rstrip("/")
    parts = [part for part in source_label.split("/") if part and part != "~"]
    return parts[-1] if parts else run.run_id


def _normalize_task_group_source(value: Any) -> str:
    return _normalize_source_label(value)


def _legacy_group_id(run: RunRecord) -> str:
    source = _task_group_source(run)
    job_name = _normalize_job_name(run.job_name or "")
    return f"{run.target}::{run.software}::{job_name}::{source}"


def _trim_path_separators(value: str) -> str:
    normalized = value.replace("\\", "/")
    if normalized in {"/", "~"}:
        return normalized
    trimmed = normalized.rstrip("/")
    return trimmed or normalized


def _delete_local_run_workspace(run: RunRecord) -> None:
    run_dir = Path(run.run_dir)
    if run_dir.exists():
        shutil.rmtree(run_dir)


def _initial_live_monitor(
    *,
    scheduler_state: str,
    is_aimd: bool,
    target_steps: int | None,
    health_state: str,
    health_message: str,
    monitor_profile: str | None = None,
    ensemble: str = "unknown",
    temperature_target_k: float | None = None,
    pressure_target_bar: float | None = None,
    timestep_fs: float | None = None,
    thermo_timecon_fs: float | None = None,
    baro_timecon_fs: float | None = None,
    max_scf: int | None = None,
    atom_count: int | None = None,
    monitor_kind: str = "generic",
    task_family: str = "generic",
    run_type: str = "",
) -> dict[str, Any]:
    return {
        "monitor_schema_version": MONITOR_SCHEMA_VERSION,
        "monitor_kind": monitor_kind,
        "task_family": task_family,
        "monitor_title": monitor_schema(monitor_kind).title,
        "scheduler_state": scheduler_state,
        "health_state": health_state,
        "health_message": health_message,
        "recommendation": None,
        "reasons": [],
        "phase": None,
        "phase_label": None,
        "progress_source": None,
        "progress_kind": "none",
        "progress_label": monitor_schema(monitor_kind).progress_label,
        "progress_current": None,
        "progress_total": target_steps,
        "progress_unit": monitor_schema(monitor_kind).progress_unit,
        "target_steps": target_steps,
        "current_step": None,
        "progress_percent": 0.0 if target_steps else None,
        "timestep_fs": timestep_fs,
        "simulated_time_current_fs": None,
        "simulated_time_target_fs": (target_steps * timestep_fs) if target_steps and timestep_fs else None,
        "last_step_duration_seconds": None,
        "average_step_duration_seconds": None,
        "cpu_time_per_step": None,
        "cpu_time_per_step_median_recent": None,
        "last_progress_at": None,
        "last_output_update_at": None,
        "running_started_at": None,
        "estimated_remaining_seconds": None,
        "estimated_total_runtime_seconds": None,
        "estimated_core_hours": None,
        "why_items": [],
        "stdout_path": None,
        "main_output_path": None,
        "energy_file_path": None,
        "is_aimd": bool(is_aimd),
        "ensemble": ensemble,
        "temperature_target_k": temperature_target_k,
        "pressure_target_bar": pressure_target_bar,
        "thermo_timecon_fs": thermo_timecon_fs,
        "baro_timecon_fs": baro_timecon_fs,
        "max_scf": max_scf,
        "atom_count": atom_count,
        "temperature_current_k": None,
        "energy_current_au": None,
        "total_energy_drift_recent": None,
        "scf_warning_count_recent": 0,
        "aimd_diagnostics": {},
        "non_aimd_diagnostics": {},
        "monitor_profile": monitor_profile,
        "run_type": run_type,
        "remote_files": {},
        "key_metrics": [],
        "artifacts": [],
        "electronic_progress": {},
        "ionic_progress": {},
        "artifact_readiness": {},
        "health_decision": {},
        "task_signals": {},
        "supports_live_curves": monitor_schema(monitor_kind).supports_live_curves,
        "supports_step_metrics": monitor_schema(monitor_kind).supports_step_metrics,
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
    if not isinstance(base.get("reasons"), list):
        base["reasons"] = []
    if not isinstance(base.get("key_metrics"), list):
        base["key_metrics"] = []
    if not isinstance(base.get("artifacts"), list):
        base["artifacts"] = []
    if not isinstance(base.get("electronic_progress"), dict):
        base["electronic_progress"] = {}
    if not isinstance(base.get("ionic_progress"), dict):
        base["ionic_progress"] = {}
    if not isinstance(base.get("artifact_readiness"), dict):
        base["artifact_readiness"] = {}
    if not isinstance(base.get("health_decision"), dict):
        base["health_decision"] = {}
    if not isinstance(base.get("why_items"), list):
        base["why_items"] = []
    if not isinstance(base.get("task_signals"), dict):
        base["task_signals"] = {}
    if not isinstance(base.get("aimd_diagnostics"), dict):
        base["aimd_diagnostics"] = {}
    if not isinstance(base.get("non_aimd_diagnostics"), dict):
        base["non_aimd_diagnostics"] = {}
    return base


def _parse_cp2k_aimd_metadata(text: str) -> dict[str, Any]:
    context = detect_cp2k_monitor_context(text)
    return {
        "is_aimd": bool(context.get("is_aimd")),
        "target_steps": context.get("target_steps"),
        "temperature_target_k": context.get("temperature_target_k"),
        "pressure_target_bar": context.get("pressure_target_bar"),
        "timestep_fs": context.get("timestep_fs"),
        "atom_count": context.get("atom_count"),
        "ensemble": context.get("ensemble"),
    }


def _refresh_monitor_contract(run: RunRecord, payload: dict[str, Any] | None) -> dict[str, Any]:
    live = _normalize_live_monitor(payload)
    schema = monitor_schema(live.get("monitor_kind"))
    live["monitor_schema_version"] = MONITOR_SCHEMA_VERSION
    live["monitor_kind"] = schema.kind
    live["task_family"] = schema.task_family
    live["monitor_title"] = schema.title
    live["supports_live_curves"] = schema.supports_live_curves
    live["supports_step_metrics"] = schema.supports_step_metrics
    live["scheduler_state"] = str(live.get("scheduler_state") or run.status)
    phase, phase_label = _monitor_phase_for_run(run, live, schema)
    live["phase"] = phase
    live["phase_label"] = phase_label
    artifacts = _monitor_artifacts_for_run(run, live, schema)
    live["artifacts"] = artifacts
    live["electronic_progress"] = _monitor_electronic_progress(live)
    live["ionic_progress"] = _monitor_ionic_progress(live)
    live["artifact_readiness"] = _monitor_artifact_readiness(live, artifacts)
    live["health_decision"] = _monitor_health_decision(live)
    progress = _monitor_progress_for_run(live, schema, artifacts)
    live["progress_kind"] = progress["kind"]
    live["progress_label"] = progress["label"]
    live["progress_current"] = progress["current"]
    live["progress_total"] = progress["total"]
    live["progress_unit"] = progress["unit"]
    live["progress_percent"] = progress["percent"]
    live["key_metrics"] = _monitor_key_metrics_for_run(live, schema, artifacts)
    live["task_signals"] = _monitor_task_signals(live, schema, artifacts)
    return live


def _monitor_phase_for_run(run: RunRecord, live: dict[str, Any], schema: Any) -> tuple[str, str]:
    status = str(run.status or live.get("scheduler_state") or "").lower()
    if status == "draft":
        return "draft", "Draft"
    if status in {"awaiting_submit_approval", "awaiting_retry_approval"}:
        return "awaiting_approval", "Awaiting Approval"
    if status == "submitting":
        return "submitting", "Submitting"
    if status == "cancelling":
        return "cancelling", "Cancelling"
    if status == "queued":
        return "queued", "Queued"
    if status == "cancelled":
        return "cancelled", "Cancelled"
    if status == "completed":
        return "completed", "Completed"
    if status == "submit_failed":
        return "failed", "Submit Failed"
    if status == "stalled":
        return "stalled", "Stalled"
    if status == "running":
        if str(live.get("cp2k_monitor_status") or "") == "FINISHED_OK":
            return "finishing", "Waiting for scheduler completion"
        if schema.kind == "cp2k_aimd":
            current_step = _safe_int(live.get("current_step"))
            if current_step > 0:
                return schema.running_phase, schema.running_phase_label
            return "warmup", "Waiting for first ionic step"
        return schema.running_phase, schema.running_phase_label
    fallback = str(live.get("phase") or schema.running_phase or "running")
    label = str(live.get("phase_label") or schema.running_phase_label or fallback.replace("_", " ").title())
    return fallback, label


def _monitor_progress_for_run(live: dict[str, Any], schema: Any, artifacts: list[dict[str, Any]]) -> dict[str, Any]:
    ionic = _monitor_interface_dict(live.get("ionic_progress"))
    electronic = _monitor_interface_dict(live.get("electronic_progress"))
    readiness = _monitor_interface_dict(live.get("artifact_readiness"))

    def progress_label_and_unit(kind: str) -> tuple[str, str]:
        normalized = str(kind or "").strip().lower()
        if normalized == "steps":
            if str(schema.progress_kind or "").strip().lower() == "steps":
                return schema.progress_label, schema.progress_unit
            return "Step Progress", "step"
        if normalized == "iterations":
            if str(schema.progress_kind or "").strip().lower() == "iterations":
                return schema.progress_label, schema.progress_unit
            return "SCF Progress", "iter"
        if normalized == "artifacts":
            if str(schema.progress_kind or "").strip().lower() == "artifacts":
                return schema.progress_label, schema.progress_unit
            return "Artifact Readiness", "file"
        return schema.progress_label, schema.progress_unit

    def ionic_progress_payload() -> dict[str, Any] | None:
        current = _safe_int(_coalesce_present(ionic.get("current_step"), live.get("current_step")))
        total = _safe_int(_coalesce_present(ionic.get("target_steps"), live.get("target_steps"), live.get("target_optimization_steps")))
        if current <= 0 and total <= 0:
            return None
        label, unit = progress_label_and_unit("steps")
        return {
            "kind": "steps",
            "label": label,
            "current": current if current > 0 else None,
            "total": total if total > 0 else None,
            "unit": unit,
            "percent": _progress_percent(current, total),
        }

    def electronic_progress_payload() -> dict[str, Any] | None:
        current = _safe_int(_coalesce_present(electronic.get("scf_iteration"), live.get("scf_iteration")))
        total = _safe_int(_coalesce_present(electronic.get("scf_iteration_limit"), live.get("scf_iteration_limit")))
        if current <= 0 and total <= 0:
            return None
        label, unit = progress_label_and_unit("iterations")
        return {
            "kind": "iterations",
            "label": label,
            "current": current if current > 0 else None,
            "total": total if total > 0 else None,
            "unit": unit,
            "percent": _progress_percent(current, total),
        }

    def artifact_progress_payload() -> dict[str, Any] | None:
        ready_count = _safe_int(
            _coalesce_present(
                readiness.get("required_ready_count"),
                readiness.get("ready_count"),
                live.get("progress_current") if str(live.get("progress_kind") or "") == "artifacts" else None,
            )
        )
        required_count = _safe_int(
            _coalesce_present(
                readiness.get("required_count"),
                live.get("progress_total") if str(live.get("progress_kind") or "") == "artifacts" else None,
            )
        )
        if required_count <= 0:
            ready_count, required_count = _artifact_ready_counts(artifacts)
        if required_count <= 0:
            return None
        label, unit = progress_label_and_unit("artifacts")
        return {
            "kind": "artifacts",
            "label": label,
            "current": ready_count,
            "total": required_count,
            "unit": unit,
            "percent": round((ready_count / required_count) * 100.0, 2) if required_count > 0 else None,
        }

    preferred_kind = str(schema.progress_kind or "").strip().lower()
    ordered_builders = {
        "steps": [ionic_progress_payload, electronic_progress_payload, artifact_progress_payload],
        "iterations": [electronic_progress_payload, ionic_progress_payload, artifact_progress_payload],
        "artifacts": [artifact_progress_payload, electronic_progress_payload, ionic_progress_payload],
    }.get(preferred_kind, [ionic_progress_payload, electronic_progress_payload, artifact_progress_payload])
    for builder in ordered_builders:
        payload = builder()
        if payload is not None:
            return payload
    return {
        "kind": "none",
        "label": schema.progress_label,
        "current": None,
        "total": None,
        "unit": schema.progress_unit,
        "percent": None,
    }


def _monitor_artifacts_for_run(run: RunRecord, live: dict[str, Any], schema: Any) -> list[dict[str, Any]]:
    remote_files = live.get("remote_files") if isinstance(live.get("remote_files"), dict) else {}
    fallback_lookup = {
        "main_output": _monitor_known_path(live.get("main_output_path"), remote_files, [r"\.out$"]),
        "stdout": _monitor_known_path(live.get("stdout_path"), remote_files, [r"\.o\d+$", r"\.e\d+$"]),
        "energy_summary": _monitor_known_path(live.get("energy_file_path"), remote_files, [r"\.ener$"]),
        "restart": _monitor_known_path(live.get("restart_path"), remote_files, [r"\.restart$", r"\.wfn$"]),
        "trajectory": _monitor_known_path(
            live.get("trajectory_path"),
            remote_files,
            [r"(?:pos|geo|cellopt|slab-geo).*\.(?:extxyz|xyz)$"],
        ),
        "optimized_structure": _monitor_known_path(
            live.get("optimized_structure_path"),
            remote_files,
            [r"(?:pos|geo|cellopt|slab-geo).*\.(?:extxyz|xyz)$"],
        ),
        "wavefunction": _monitor_known_path(live.get("wavefunction_path"), remote_files, [r"\.wfn$"]),
        "dos_data": _monitor_known_path(live.get("dos_path"), remote_files, [r"dos", r"\.dos$"]),
        "pdos_data": _monitor_known_path(live.get("pdos_path"), remote_files, [r"pdos"]),
        "band_data": _monitor_known_path(live.get("band_path"), remote_files, [r"band"]),
        "band_plot": _monitor_known_path(live.get("band_plot_path"), remote_files, [r"band.*\.(png|svg|pdf)$"]),
        "eig_data": _monitor_known_path(live.get("eig_path"), remote_files, [r"\.eig$"]),
        "molden_vib": _monitor_known_path(live.get("molden_path"), remote_files, [r"\.molden$"]),
        "hessian_data": _monitor_known_path(live.get("hessian_path"), remote_files, [r"\.hessian$"]),
    }
    artifacts: list[dict[str, Any]] = []
    extraction_artifacts = {
        str(item.get("kind") or "").strip(): list(item.get("path_patterns") or [])
        for item in (schema.extraction or {}).get("artifacts", [])
        if isinstance(item, dict)
    }
    for spec in schema.artifacts:
        configured_patterns = [str(item) for item in extraction_artifacts.get(spec.kind, []) if str(item).strip()]
        path = _monitor_known_path(None, remote_files, [_glob_to_regex(item) for item in configured_patterns]) if configured_patterns else None
        if not path:
            path = fallback_lookup.get(spec.kind)
        artifacts.append(
            {
                "kind": spec.kind,
                "label": spec.label,
                "path": path,
                "ready": bool(path),
                "previewable": bool(spec.previewable and path),
                "optional": bool(spec.optional),
            }
        )
    return artifacts


def _monitor_known_path(value: Any, remote_files: dict[str, Any], patterns: list[str]) -> str | None:
    text = str(value or "").strip()
    if text:
        return text
    for rel_name, item in remote_files.items():
        lowered = str(rel_name).lower()
        if any(re.search(pattern, lowered) for pattern in patterns):
            remote_path = str((item or {}).get("remote_path") or "").strip()
            return remote_path or rel_name
    return None


def _glob_to_regex(pattern: str) -> str:
    escaped = re.escape(pattern).replace(r"\*", ".*").replace(r"\?", ".")
    return rf"^{escaped}$"


def _artifact_ready_counts(artifacts: list[dict[str, Any]]) -> tuple[int, int]:
    required = [item for item in artifacts if not bool(item.get("optional"))]
    return sum(1 for item in required if item.get("ready")), len(required)


def _monitor_interface_dict(value: Any) -> dict[str, Any]:
    return dict(value) if isinstance(value, dict) else {}


def _coalesce_present(*values: Any) -> Any:
    for value in values:
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            continue
        return value
    return None


def _monitor_electronic_progress(live: dict[str, Any]) -> dict[str, Any]:
    existing = _monitor_interface_dict(live.get("electronic_progress"))
    scf_iteration = _safe_int(_coalesce_present(live.get("scf_iteration"), existing.get("scf_iteration")))
    scf_iteration_limit = _safe_int(_coalesce_present(live.get("scf_iteration_limit"), existing.get("scf_iteration_limit")))
    last_scf_status = str(_coalesce_present(live.get("last_scf_status"), existing.get("last_scf_status")) or "").strip() or None
    inner_scf_max_hit_count = _safe_int(
        _coalesce_present(live.get("inner_scf_max_hit_count"), existing.get("inner_scf_max_hit_count"))
    )
    last_inner_loop_max_steps = _safe_int(
        _coalesce_present(live.get("last_inner_loop_max_steps"), existing.get("last_inner_loop_max_steps"))
    )
    near_max_scf_ratio = _safe_float(_coalesce_present(live.get("near_max_scf_ratio"), existing.get("near_max_scf_ratio")))
    energy_current_au = _safe_float(_coalesce_present(live.get("energy_current_au"), existing.get("energy_current_au")))
    scf_cycle_count = _safe_int(_coalesce_present(live.get("scf_cycle_count"), existing.get("scf_cycle_count")))
    scf_not_converged_count = _safe_int(_coalesce_present(live.get("scf_not_converged_count"), existing.get("scf_not_converged_count")))
    scf_iteration_mean = _safe_float(_coalesce_present(live.get("scf_iteration_mean"), existing.get("scf_iteration_mean")))
    scf_iteration_std = _safe_float(_coalesce_present(live.get("scf_iteration_std"), existing.get("scf_iteration_std")))
    scf_iteration_outlier_count = _safe_int(
        _coalesce_present(live.get("scf_iteration_outlier_count"), existing.get("scf_iteration_outlier_count"))
    )
    scf_not_converged_steps = [
        _safe_int(item)
        for item in (_coalesce_present(live.get("scf_not_converged_steps"), existing.get("scf_not_converged_steps")) or [])
        if _safe_int(item) > 0
    ]
    scf_iteration_outlier_steps = [
        _safe_int(item)
        for item in (_coalesce_present(live.get("scf_iteration_outlier_steps"), existing.get("scf_iteration_outlier_steps")) or [])
        if _safe_int(item) > 0
    ]
    scf_mode_counts_source = _coalesce_present(live.get("scf_mode_counts"), existing.get("scf_mode_counts"))
    scf_mode_counts = (
        {
            str(key): _safe_int(value)
            for key, value in dict(scf_mode_counts_source or {}).items()
            if str(key).strip() and _safe_int(value) > 0
        }
        if isinstance(scf_mode_counts_source, dict)
        else {}
    )
    scf_diagnostic_mode_counts_source = _coalesce_present(live.get("scf_diagnostic_mode_counts"), existing.get("scf_diagnostic_mode_counts"))
    scf_diagnostic_mode_counts = (
        {
            str(key): _safe_int(value)
            for key, value in dict(scf_diagnostic_mode_counts_source or {}).items()
            if str(key).strip() and _safe_int(value) > 0
        }
        if isinstance(scf_diagnostic_mode_counts_source, dict)
        else {}
    )
    scf_method_counts_source = _coalesce_present(live.get("scf_method_counts"), existing.get("scf_method_counts"))
    scf_method_counts = (
        {
            str(key): _safe_int(value)
            for key, value in dict(scf_method_counts_source or {}).items()
            if str(key).strip() and _safe_int(value) > 0
        }
        if isinstance(scf_method_counts_source, dict)
        else {}
    )
    scf_method = str(_coalesce_present(live.get("scf_method"), existing.get("scf_method")) or "").strip() or None
    scf_method_conflict = _coalesce_present(live.get("scf_method_conflict"), existing.get("scf_method_conflict"))
    scf_smearing_enabled = _coalesce_present(live.get("scf_smearing_enabled"), existing.get("scf_smearing_enabled"))
    scf_electronic_temperature_k = _safe_float(
        _coalesce_present(live.get("scf_electronic_temperature_k"), existing.get("scf_electronic_temperature_k"))
    )
    scf_added_mos = _safe_int(_coalesce_present(live.get("scf_added_mos"), existing.get("scf_added_mos")))
    ot_minimizer = str(_coalesce_present(live.get("ot_minimizer"), existing.get("ot_minimizer")) or "").strip() or None
    ot_preconditioner = str(_coalesce_present(live.get("ot_preconditioner"), existing.get("ot_preconditioner")) or "").strip() or None
    ot_linesearch = str(_coalesce_present(live.get("ot_linesearch"), existing.get("ot_linesearch")) or "").strip() or None
    ot_energy_gap = _safe_float(_coalesce_present(live.get("ot_energy_gap"), existing.get("ot_energy_gap")))
    diag_mixing_method = str(_coalesce_present(live.get("diag_mixing_method"), existing.get("diag_mixing_method")) or "").strip() or None
    diag_alpha = _safe_float(_coalesce_present(live.get("diag_alpha"), existing.get("diag_alpha")))
    diag_nbuffer = _safe_int(_coalesce_present(live.get("diag_nbuffer"), existing.get("diag_nbuffer")))
    last_scf_method = str(_coalesce_present(live.get("last_scf_method"), existing.get("last_scf_method")) or "").strip() or None
    last_scf_mode = str(_coalesce_present(live.get("last_scf_mode"), existing.get("last_scf_mode")) or "").strip() or None
    last_scf_diagnostic_mode = str(_coalesce_present(live.get("last_scf_diagnostic_mode"), existing.get("last_scf_diagnostic_mode")) or "").strip() or None
    last_scf_density_change = _safe_float(
        _coalesce_present(live.get("last_scf_density_change"), existing.get("last_scf_density_change"))
    )
    last_scf_energy_delta = _safe_float(
        _coalesce_present(live.get("last_scf_energy_delta"), existing.get("last_scf_energy_delta"))
    )
    outer_scf_total = _safe_int(_coalesce_present(live.get("outer_scf_total"), existing.get("outer_scf_total")))
    outer_scf_iteration_total = _safe_int(
        _coalesce_present(live.get("outer_scf_iteration_total"), existing.get("outer_scf_iteration_total"))
    )
    outer_scf_fraction = _safe_float(_coalesce_present(live.get("outer_scf_fraction"), existing.get("outer_scf_fraction")))
    scf_late_rise_detected = _coalesce_present(
        live.get("scf_late_rise_detected"),
        existing.get("scf_late_rise_detected"),
    )
    scf_late_rise_start_step = _safe_int(
        _coalesce_present(live.get("scf_late_rise_start_step"), existing.get("scf_late_rise_start_step"))
    )
    scf_late_rise_baseline_mean = _safe_float(
        _coalesce_present(live.get("scf_late_rise_baseline_mean"), existing.get("scf_late_rise_baseline_mean"))
    )
    scf_late_rise_late_mean = _safe_float(
        _coalesce_present(live.get("scf_late_rise_late_mean"), existing.get("scf_late_rise_late_mean"))
    )
    scf_late_iteration_slope = _safe_float(
        _coalesce_present(live.get("scf_late_iteration_slope"), existing.get("scf_late_iteration_slope"))
    )
    remaining_scf_steps_estimate = _safe_float(
        _coalesce_present(live.get("remaining_scf_steps_estimate"), existing.get("remaining_scf_steps_estimate"))
    )
    latest_scf_inner_steps = _safe_int(
        _coalesce_present(live.get("latest_scf_inner_steps"), existing.get("latest_scf_inner_steps"))
    )
    progress_percent = _progress_percent(scf_iteration, scf_iteration_limit) if scf_iteration > 0 or scf_iteration_limit > 0 else None
    available = any(
        value is not None
        for value in (
            scf_iteration if scf_iteration > 0 else None,
            scf_iteration_limit if scf_iteration_limit > 0 else None,
            last_scf_status,
            inner_scf_max_hit_count if inner_scf_max_hit_count > 0 else None,
            near_max_scf_ratio,
            energy_current_au,
            scf_cycle_count if scf_cycle_count > 0 else None,
            scf_not_converged_count if scf_not_converged_count > 0 else None,
            scf_iteration_mean,
            scf_iteration_std,
            scf_iteration_outlier_count if scf_iteration_outlier_count > 0 else None,
            scf_not_converged_steps,
            scf_iteration_outlier_steps,
            scf_mode_counts,
            scf_diagnostic_mode_counts,
            scf_method_counts,
            scf_method,
            bool(scf_method_conflict) if scf_method_conflict is not None else None,
            bool(scf_smearing_enabled) if scf_smearing_enabled is not None else None,
            scf_electronic_temperature_k,
            scf_added_mos if scf_added_mos > 0 else None,
            ot_minimizer,
            ot_preconditioner,
            ot_linesearch,
            ot_energy_gap,
            diag_mixing_method,
            diag_alpha,
            diag_nbuffer if diag_nbuffer > 0 else None,
            last_scf_method,
            last_scf_mode,
            last_scf_diagnostic_mode,
            last_scf_density_change,
            last_scf_energy_delta,
            outer_scf_total if outer_scf_total > 0 else None,
            outer_scf_iteration_total if outer_scf_iteration_total > 0 else None,
            outer_scf_fraction,
            scf_late_rise_detected,
            scf_late_rise_start_step if scf_late_rise_start_step > 0 else None,
            scf_late_rise_baseline_mean,
            scf_late_rise_late_mean,
            scf_late_iteration_slope,
            latest_scf_inner_steps if latest_scf_inner_steps > 0 else None,
            remaining_scf_steps_estimate,
        )
    )
    return {
        "available": available,
        "scf_iteration": scf_iteration if scf_iteration > 0 else None,
        "scf_iteration_limit": scf_iteration_limit if scf_iteration_limit > 0 else None,
        "last_scf_status": last_scf_status,
        "inner_scf_max_hit_count": inner_scf_max_hit_count if inner_scf_max_hit_count > 0 else None,
        "last_inner_loop_max_steps": last_inner_loop_max_steps if last_inner_loop_max_steps > 0 else None,
        "near_max_scf_ratio": near_max_scf_ratio,
        "energy_current_au": energy_current_au,
        "scf_cycle_count": scf_cycle_count if scf_cycle_count > 0 else None,
        "scf_not_converged_count": scf_not_converged_count if scf_not_converged_count > 0 else None,
        "scf_not_converged_steps": scf_not_converged_steps,
        "scf_iteration_mean": scf_iteration_mean,
        "scf_iteration_std": scf_iteration_std,
        "scf_iteration_outlier_count": scf_iteration_outlier_count if scf_iteration_outlier_count > 0 else None,
        "scf_iteration_outlier_steps": scf_iteration_outlier_steps,
        "scf_mode_counts": scf_mode_counts,
        "scf_diagnostic_mode_counts": scf_diagnostic_mode_counts,
        "scf_method_counts": scf_method_counts,
        "scf_method": scf_method,
        "scf_method_conflict": bool(scf_method_conflict) if scf_method_conflict is not None else None,
        "scf_smearing_enabled": bool(scf_smearing_enabled) if scf_smearing_enabled is not None else None,
        "scf_electronic_temperature_k": scf_electronic_temperature_k,
        "scf_added_mos": scf_added_mos if scf_added_mos > 0 else None,
        "ot_minimizer": ot_minimizer,
        "ot_preconditioner": ot_preconditioner,
        "ot_linesearch": ot_linesearch,
        "ot_energy_gap": ot_energy_gap,
        "diag_mixing_method": diag_mixing_method,
        "diag_alpha": diag_alpha,
        "diag_nbuffer": diag_nbuffer if diag_nbuffer > 0 else None,
        "last_scf_method": last_scf_method,
        "last_scf_mode": last_scf_mode,
        "last_scf_diagnostic_mode": last_scf_diagnostic_mode,
        "last_scf_density_change": last_scf_density_change,
        "last_scf_energy_delta": last_scf_energy_delta,
        "outer_scf_total": outer_scf_total if outer_scf_total > 0 else None,
        "outer_scf_iteration_total": outer_scf_iteration_total if outer_scf_iteration_total > 0 else None,
        "outer_scf_fraction": outer_scf_fraction,
        "scf_late_rise_detected": bool(scf_late_rise_detected) if scf_late_rise_detected is not None else None,
        "scf_late_rise_start_step": scf_late_rise_start_step if scf_late_rise_start_step > 0 else None,
        "scf_late_rise_baseline_mean": scf_late_rise_baseline_mean,
        "scf_late_rise_late_mean": scf_late_rise_late_mean,
        "scf_late_iteration_slope": scf_late_iteration_slope,
        "latest_scf_inner_steps": latest_scf_inner_steps if latest_scf_inner_steps > 0 else None,
        "remaining_scf_steps_estimate": remaining_scf_steps_estimate,
        "progress_percent": progress_percent,
    }


def _monitor_ionic_progress(live: dict[str, Any]) -> dict[str, Any]:
    existing = _monitor_interface_dict(live.get("ionic_progress"))
    task_family = str(live.get("task_family") or existing.get("task_family") or "").strip().lower()
    is_vibrational = task_family == "vibrational_analysis"
    current_step = _safe_int(_coalesce_present(live.get("current_step"), live.get("opt_step"), existing.get("current_step")))
    target_steps = _safe_int(
        _coalesce_present(
            live.get("target_steps"),
            live.get("target_optimization_steps"),
            existing.get("target_steps"),
        )
    )
    last_step_duration_seconds = _safe_float(
        _coalesce_present(live.get("last_step_duration_seconds"), existing.get("last_step_duration_seconds"))
    )
    average_step_duration_seconds = _safe_float(
        _coalesce_present(live.get("average_step_duration_seconds"), existing.get("average_step_duration_seconds"))
    )
    timestep_fs = _safe_float(_coalesce_present(live.get("timestep_fs"), existing.get("timestep_fs")))
    simulated_time_current_fs = _safe_float(
        _coalesce_present(live.get("simulated_time_current_fs"), existing.get("simulated_time_current_fs"))
    )
    simulated_time_target_fs = _safe_float(
        _coalesce_present(live.get("simulated_time_target_fs"), existing.get("simulated_time_target_fs"))
    )
    temperature_current_k = _safe_float(
        _coalesce_present(live.get("temperature_current_k"), existing.get("temperature_current_k"))
    )
    temperature_target_k = _safe_float(
        _coalesce_present(live.get("temperature_target_k"), existing.get("temperature_target_k"))
    )
    energy_current_au = _safe_float(_coalesce_present(live.get("energy_current_au"), existing.get("energy_current_au")))
    opt_method = str(_coalesce_present(live.get("opt_method"), existing.get("opt_method")) or "").strip() or None
    energy_decrease = _coalesce_present(live.get("energy_decrease"), existing.get("energy_decrease"))
    used_time_seconds = _safe_float(_coalesce_present(live.get("used_time_seconds"), existing.get("used_time_seconds")))
    initial_max_force = _safe_float(_coalesce_present(live.get("initial_max_force"), existing.get("initial_max_force")))
    max_displacement = _safe_float(_coalesce_present(live.get("max_displacement"), existing.get("max_displacement")))
    rms_displacement = _safe_float(_coalesce_present(live.get("rms_displacement"), existing.get("rms_displacement")))
    max_gradient = _safe_float(_coalesce_present(live.get("max_gradient"), existing.get("max_gradient")))
    rms_gradient = _safe_float(_coalesce_present(live.get("rms_gradient"), existing.get("rms_gradient")))
    max_displacement_limit = _safe_float(_coalesce_present(live.get("max_displacement_limit"), existing.get("max_displacement_limit")))
    rms_displacement_limit = _safe_float(_coalesce_present(live.get("rms_displacement_limit"), existing.get("rms_displacement_limit")))
    max_gradient_limit = _safe_float(_coalesce_present(live.get("max_gradient_limit"), existing.get("max_gradient_limit")))
    rms_gradient_limit = _safe_float(_coalesce_present(live.get("rms_gradient_limit"), existing.get("rms_gradient_limit")))
    max_displacement_converged = _coalesce_present(live.get("max_displacement_converged"), existing.get("max_displacement_converged"))
    rms_displacement_converged = _coalesce_present(live.get("rms_displacement_converged"), existing.get("rms_displacement_converged"))
    max_gradient_converged = _coalesce_present(live.get("max_gradient_converged"), existing.get("max_gradient_converged"))
    rms_gradient_converged = _coalesce_present(live.get("rms_gradient_converged"), existing.get("rms_gradient_converged"))
    latest_energy_change_au = _safe_float(
        _coalesce_present(live.get("latest_energy_change_au"), existing.get("latest_energy_change_au"))
    )
    dx_bohr = _safe_float(_coalesce_present(live.get("dx_bohr"), existing.get("dx_bohr")))
    imaginary_mode_count = _safe_int(_coalesce_present(live.get("imaginary_mode_count"), existing.get("imaginary_mode_count")))
    quasi_zero_mode_count = _safe_int(_coalesce_present(live.get("quasi_zero_mode_count"), existing.get("quasi_zero_mode_count")))
    expected_zero_modes = _safe_int(_coalesce_present(live.get("expected_zero_modes"), existing.get("expected_zero_modes")))
    frequency_count = _safe_int(_coalesce_present(live.get("frequency_count"), existing.get("frequency_count")))
    expected_frequency_count = _safe_int(_coalesce_present(live.get("expected_frequency_count"), existing.get("expected_frequency_count")))
    remaining_steps_estimate = _safe_float(
        _coalesce_present(live.get("remaining_steps_estimate"), existing.get("remaining_steps_estimate"))
    )
    remaining_force_evals_estimate = _safe_float(
        _coalesce_present(live.get("remaining_force_evals_estimate"), existing.get("remaining_force_evals_estimate"))
    )
    remaining_scf_steps_estimate = _safe_float(
        _coalesce_present(live.get("remaining_scf_steps_estimate"), existing.get("remaining_scf_steps_estimate"))
    )
    eta_model = str(_coalesce_present(live.get("eta_model"), existing.get("eta_model")) or "").strip() or None
    eta_confidence = str(_coalesce_present(live.get("eta_confidence"), existing.get("eta_confidence")) or "").strip() or None
    stress_or_pressure_current = _safe_float(
        _coalesce_present(
            live.get("stress_or_pressure_current"),
            live.get("latest_stress_norm_or_pressure"),
            live.get("pressure_current"),
            existing.get("stress_or_pressure_current"),
        )
    )
    stress_or_pressure_limit = _safe_float(
        _coalesce_present(live.get("stress_or_pressure_limit"), existing.get("stress_or_pressure_limit"))
    )
    stress_or_pressure_converged = _coalesce_present(
        live.get("stress_or_pressure_converged"),
        existing.get("stress_or_pressure_converged"),
    )
    volume_current = _safe_float(
        _coalesce_present(
            live.get("volume_current"),
            live.get("current_volume"),
            live.get("latest_volume"),
            existing.get("volume_current"),
        )
    )
    lattice_a = _safe_float(_coalesce_present(live.get("lattice_a"), existing.get("lattice_a")))
    lattice_b = _safe_float(_coalesce_present(live.get("lattice_b"), existing.get("lattice_b")))
    lattice_c = _safe_float(_coalesce_present(live.get("lattice_c"), existing.get("lattice_c")))
    lattice_alpha = _safe_float(_coalesce_present(live.get("lattice_alpha"), existing.get("lattice_alpha")))
    lattice_beta = _safe_float(_coalesce_present(live.get("lattice_beta"), existing.get("lattice_beta")))
    lattice_gamma = _safe_float(_coalesce_present(live.get("lattice_gamma"), existing.get("lattice_gamma")))
    all_converged = _coalesce_present(
        live.get("all_converged"),
        live.get("latest_all_converged"),
        existing.get("all_converged"),
    )
    convergence_checks: list[dict[str, Any]] = []
    for metric_id, label, value, limit, converged in (
        ("max_step", "Maximum step size", max_displacement, max_displacement_limit, max_displacement_converged),
        ("rms_step", "RMS step size", rms_displacement, rms_displacement_limit, rms_displacement_converged),
        ("max_grad", "Maximum gradient", max_gradient, max_gradient_limit, max_gradient_converged),
        ("rms_grad", "RMS gradient", rms_gradient, rms_gradient_limit, rms_gradient_converged),
    ):
        if any(item is not None for item in (value, limit, converged)):
            convergence_checks.append(
                {
                    "metric_id": metric_id,
                    "label": label,
                    "value": value,
                    "limit": limit,
                    "converged": converged,
                }
            )
    pressure_check = None
    if any(item is not None for item in (stress_or_pressure_current, stress_or_pressure_limit, stress_or_pressure_converged)):
        pressure_check = {
            "metric_id": "pressure",
            "label": "Pressure deviation",
            "value": stress_or_pressure_current,
            "limit": stress_or_pressure_limit,
            "converged": stress_or_pressure_converged,
            "unit": "GPa",
        }
    progress_percent = _progress_percent(current_step, target_steps) if current_step > 0 or target_steps > 0 else None
    max_iter_reached = bool(target_steps > 0 and current_step >= target_steps and all_converged is False)
    available = any(
        value is not None
        for value in (
            current_step if current_step > 0 else None,
            target_steps if target_steps > 0 else None,
            last_step_duration_seconds,
            average_step_duration_seconds,
            temperature_current_k,
            temperature_target_k,
            energy_current_au,
            opt_method,
            energy_decrease,
            used_time_seconds,
            initial_max_force,
            max_displacement,
            rms_displacement,
            max_gradient,
            rms_gradient,
            max_displacement_limit,
            rms_displacement_limit,
            max_gradient_limit,
            rms_gradient_limit,
            max_displacement_converged,
            rms_displacement_converged,
            max_gradient_converged,
            rms_gradient_converged,
            latest_energy_change_au,
            dx_bohr,
            imaginary_mode_count if imaginary_mode_count > 0 else None,
            quasi_zero_mode_count if quasi_zero_mode_count > 0 else None,
            expected_zero_modes if expected_zero_modes > 0 else None,
            frequency_count if frequency_count > 0 else None,
            expected_frequency_count if expected_frequency_count > 0 else None,
            remaining_steps_estimate,
            remaining_force_evals_estimate,
            remaining_scf_steps_estimate,
            eta_model,
            eta_confidence,
            stress_or_pressure_current,
            stress_or_pressure_limit,
            stress_or_pressure_converged,
            all_converged,
            volume_current,
            lattice_a,
            lattice_b,
            lattice_c,
        )
    )
    return {
        "available": available,
        "current_step": current_step if current_step > 0 else None,
        "target_steps": target_steps if target_steps > 0 else None,
        "last_step_duration_seconds": last_step_duration_seconds,
        "average_step_duration_seconds": average_step_duration_seconds,
        "progress_percent": progress_percent,
        "timestep_fs": timestep_fs,
        "simulated_time_current_fs": simulated_time_current_fs,
        "simulated_time_target_fs": simulated_time_target_fs,
        "temperature_current_k": temperature_current_k,
        "temperature_target_k": temperature_target_k,
        "energy_current_au": energy_current_au,
        "opt_method": opt_method,
        "energy_decrease": energy_decrease,
        "used_time_seconds": used_time_seconds,
        "initial_max_force": initial_max_force,
        "max_displacement": max_displacement,
        "rms_displacement": rms_displacement,
        "max_gradient": max_gradient,
        "rms_gradient": rms_gradient,
        "max_displacement_limit": max_displacement_limit,
        "rms_displacement_limit": rms_displacement_limit,
        "max_gradient_limit": max_gradient_limit,
        "rms_gradient_limit": rms_gradient_limit,
        "max_displacement_converged": max_displacement_converged,
        "rms_displacement_converged": rms_displacement_converged,
        "max_gradient_converged": max_gradient_converged,
        "rms_gradient_converged": rms_gradient_converged,
        "latest_energy_change_au": latest_energy_change_au,
        "dx_bohr": dx_bohr,
        "imaginary_mode_count": imaginary_mode_count if imaginary_mode_count > 0 else None,
        "quasi_zero_mode_count": quasi_zero_mode_count if quasi_zero_mode_count > 0 else None,
        "expected_zero_modes": expected_zero_modes if expected_zero_modes > 0 else None,
        "frequency_count": frequency_count if frequency_count > 0 else None,
        "expected_frequency_count": expected_frequency_count if expected_frequency_count > 0 else None,
        "remaining_steps_estimate": remaining_steps_estimate,
        "remaining_force_evals_estimate": remaining_force_evals_estimate,
        "remaining_scf_steps_estimate": remaining_scf_steps_estimate,
        "eta_model": eta_model,
        "eta_confidence": eta_confidence,
        "all_converged": all_converged,
        "max_iter_reached": max_iter_reached,
        "convergence_checks": convergence_checks,
        "pressure_check": pressure_check,
        "stress_or_pressure_current": stress_or_pressure_current,
        "stress_or_pressure_limit": stress_or_pressure_limit,
        "stress_or_pressure_converged": stress_or_pressure_converged,
        "volume_current": volume_current,
        "lattice_a": lattice_a,
        "lattice_b": lattice_b,
        "lattice_c": lattice_c,
        "lattice_alpha": lattice_alpha,
        "lattice_beta": lattice_beta,
        "lattice_gamma": lattice_gamma,
        "task_family": task_family or None,
    }


def _monitor_artifact_readiness(live: dict[str, Any], artifacts: list[dict[str, Any]]) -> dict[str, Any]:
    existing = _monitor_interface_dict(live.get("artifact_readiness"))
    ready_count, required_count = _artifact_ready_counts(artifacts)
    if required_count <= 0:
        ready_count = _safe_int(
            _coalesce_present(existing.get("required_ready_count"), existing.get("ready_count"), live.get("progress_current"))
        )
        required_count = _safe_int(_coalesce_present(existing.get("required_count"), live.get("progress_total")))
    preview_ready_count = sum(1 for item in artifacts if item.get("ready") and item.get("previewable"))
    previewable_required_count = sum(1 for item in artifacts if item.get("previewable") and not item.get("optional"))
    progress_percent = round((ready_count / required_count) * 100.0, 2) if required_count > 0 else None
    available = bool(artifacts) or required_count > 0 or bool(existing.get("available"))
    return {
        "available": available,
        "ready_count": ready_count if available else None,
        "required_ready_count": ready_count if available else None,
        "required_count": required_count if available else None,
        "preview_ready_count": preview_ready_count if available else None,
        "previewable_required_count": previewable_required_count if available and previewable_required_count > 0 else None,
        "all_required_ready": (ready_count == required_count) if required_count > 0 else None,
        "progress_percent": progress_percent,
    }


def _monitor_health_decision(live: dict[str, Any]) -> dict[str, Any]:
    existing = _monitor_interface_dict(live.get("health_decision"))
    health_state = str(_coalesce_present(live.get("health_state"), existing.get("health_state")) or "").strip() or None
    recommendation = str(_coalesce_present(live.get("recommendation"), existing.get("recommendation")) or "").strip() or None
    health_message = str(_coalesce_present(live.get("health_message"), existing.get("health_message")) or "").strip() or None
    reasons_source = live.get("reasons")
    if not isinstance(reasons_source, list):
        reasons_source = existing.get("reasons")
    reasons = [str(item) for item in (reasons_source or []) if str(item).strip()]
    why_source = live.get("why_items")
    if not isinstance(why_source, list):
        why_source = existing.get("why_items")
    why_items = [
        dict(item)
        for item in (why_source or [])
        if isinstance(item, dict) and any(item.get(key) not in (None, "", []) for key in ("title", "measured", "thresholds", "detail"))
    ]
    return {
        "available": bool(health_state or recommendation or health_message or reasons or why_items),
        "health_state": health_state,
        "recommendation": recommendation,
        "health_message": health_message,
        "reasons": reasons,
        "why_items": why_items,
    }


def _monitor_key_metrics_for_run(live: dict[str, Any], schema: Any, artifacts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    metrics: list[dict[str, Any]] = []
    emitted_keys: set[str] = set()
    ready_count, required_count = _artifact_ready_counts(artifacts)
    electronic = _monitor_interface_dict(live.get("electronic_progress"))
    ionic = _monitor_interface_dict(live.get("ionic_progress"))
    readiness = _monitor_interface_dict(live.get("artifact_readiness"))
    monitor_status = str(live.get("cp2k_monitor_status") or "").strip()
    if monitor_status:
        metrics.append(_metric_payload("cp2k_monitor_status", "Monitor Status", monitor_status))
        emitted_keys.add("cp2k_monitor_status")
    run_type = str(live.get("run_type") or "").strip()
    if run_type:
        metrics.append(_metric_payload("run_type", "Run Type", run_type))
        emitted_keys.add("run_type")
    if schema.kind == "cp2k_aimd":
        ensemble = str(live.get("ensemble") or "").strip().upper()
        if ensemble and ensemble != "UNKNOWN":
            metrics.append(_metric_payload("ensemble", "Ensemble", ensemble))
            emitted_keys.add("ensemble")
        simulated = _format_simulated_time(ionic.get("simulated_time_current_fs"), ionic.get("simulated_time_target_fs"))
        if simulated:
            metrics.append(_metric_payload("simulated_time", "Simulated Time", simulated))
            emitted_keys.add("simulated_time")
        temp_text = _format_temperature_pair(ionic.get("temperature_current_k"), ionic.get("temperature_target_k"))
        if temp_text:
            metrics.append(_metric_payload("temperature", "Temperature", temp_text))
            emitted_keys.add("temperature")
        energy_text = _format_float_text(electronic.get("energy_current_au"), digits=6)
        if energy_text:
            metrics.append(_metric_payload("energy", "Energy", energy_text, unit="a.u."))
            emitted_keys.add("energy")
        core_hours = _format_float_text(live.get("estimated_core_hours"), digits=1)
        if core_hours:
            metrics.append(_metric_payload("estimated_core_hours", "Estimated Core Hours", core_hours))
            emitted_keys.add("estimated_core_hours")
        pressure_text = _format_float_text(ionic.get("stress_or_pressure_current"), digits=3)
        if pressure_text:
            metrics.append(_metric_payload("stress_or_pressure_current", "Pressure / Stress", pressure_text))
            emitted_keys.add("stress_or_pressure_current")
        volume_text = _format_float_text(ionic.get("volume_current"), digits=3)
        if volume_text:
            metrics.append(_metric_payload("volume_current", "Volume", volume_text))
            emitted_keys.add("volume_current")
        scf_warns = _safe_int(live.get("scf_warning_count_recent"))
        if scf_warns > 0:
            metrics.append(_metric_payload("scf_warning_count_recent", "SCF Warnings", str(scf_warns), status="warn"))
            emitted_keys.add("scf_warning_count_recent")
    if schema.kind == "cp2k_geometry_optimization":
        opt_step = _safe_int(_coalesce_present(ionic.get("current_step"), live.get("opt_step"), live.get("current_step")))
        if opt_step > 0:
            metrics.append(_metric_payload("opt_step", "Optimization Step", str(opt_step)))
            emitted_keys.add("opt_step")
        energy_text = _format_float_text(electronic.get("energy_current_au"), digits=6)
        if energy_text:
            metrics.append(_metric_payload("energy", "Energy", energy_text, unit="a.u."))
            emitted_keys.add("energy")
        max_grad = _format_float_text(ionic.get("max_gradient"), digits=6)
        if max_grad:
            metrics.append(_metric_payload("max_gradient", "Max Gradient", max_grad))
            emitted_keys.add("max_gradient")
        remaining_steps = _format_float_text(ionic.get("remaining_steps_estimate"), digits=1)
        if remaining_steps:
            metrics.append(_metric_payload("remaining_steps_estimate", "Est. Remaining Steps", remaining_steps))
            emitted_keys.add("remaining_steps_estimate")
        volume_text = _format_float_text(ionic.get("volume_current"), digits=3)
        if volume_text:
            metrics.append(_metric_payload("volume_current", "Volume", volume_text))
            emitted_keys.add("volume_current")
    if schema.kind == "cp2k_single_point":
        scf_iter = _safe_int(_coalesce_present(electronic.get("scf_iteration"), live.get("scf_iteration")))
        if scf_iter > 0:
            metrics.append(_metric_payload("scf_iteration", "SCF Iteration", str(scf_iter)))
            emitted_keys.add("scf_iteration")
        energy_text = _format_float_text(electronic.get("energy_current_au"), digits=6)
        if energy_text:
            metrics.append(_metric_payload("energy", "Energy", energy_text, unit="a.u."))
            emitted_keys.add("energy")
        scf_mode = str(electronic.get("last_scf_mode") or "").strip()
        if scf_mode:
            metrics.append(_metric_payload("last_scf_mode", "SCF Pattern", scf_mode))
            emitted_keys.add("last_scf_mode")
    if schema.kind == "cp2k_vibrational_analysis":
        disp_current = _safe_int(_coalesce_present(ionic.get("current_step"), live.get("current_step")))
        disp_total = _safe_int(_coalesce_present(ionic.get("target_steps"), live.get("target_steps")))
        if disp_total > 0:
            metrics.append(_metric_payload("displacement_progress", "Displacements", f"{disp_current} / {disp_total}"))
            emitted_keys.add("displacement_progress")
        imag_count = _safe_int(_coalesce_present(ionic.get("imaginary_mode_count"), live.get("imaginary_mode_count")))
        if imag_count > 0 or live.get("imaginary_mode_count") is not None:
            metrics.append(_metric_payload("imaginary_mode_count", "Imaginary Modes", str(imag_count)))
            emitted_keys.add("imaginary_mode_count")
        zpe = _format_float_text(live.get("zero_point_energy_kj_mol"), digits=3)
        if zpe:
            metrics.append(_metric_payload("zero_point_energy_kj_mol", "ZPE", zpe, unit="kJ/mol"))
            emitted_keys.add("zero_point_energy_kj_mol")
        structure_severity = str(live.get("structure_unoptimized_severity") or "").strip()
        if structure_severity in {"warning", "severe"}:
            metrics.append(_metric_payload("structure_unoptimized", "Initial Force Check", structure_severity, status="warn"))
            emitted_keys.add("structure_unoptimized")
    readiness_ready = _safe_int(_coalesce_present(readiness.get("required_ready_count"), readiness.get("ready_count"), ready_count))
    readiness_total = _safe_int(_coalesce_present(readiness.get("required_count"), required_count))
    if schema.kind in {"cp2k_dos", "cp2k_band_structure", "cp2k_vibrational_analysis"} and readiness_total > 0:
        metrics.append(_metric_payload("artifact_readiness", "Artifacts Ready", f"{readiness_ready} / {readiness_total}"))
        emitted_keys.add("artifact_readiness")
    if schema.kind == "cp2k_dos":
        fermi = _format_float_text(live.get("fermi_energy_ev"), digits=3)
        if fermi:
            metrics.append(_metric_payload("fermi_energy", "Fermi Energy", fermi, unit="eV"))
            emitted_keys.add("fermi_energy")
        roughness = _format_float_text(live.get("dos_roughness_ratio"), digits=3)
        if roughness:
            metrics.append(_metric_payload("dos_roughness_ratio", "DOS Roughness", roughness))
            emitted_keys.add("dos_roughness_ratio")
    if schema.kind == "cp2k_band_structure":
        gap = _format_float_text(live.get("band_gap_ev"), digits=3)
        if gap:
            metrics.append(_metric_payload("band_gap", "Band Gap", gap, unit="eV"))
            emitted_keys.add("band_gap")
        gap_kind = str(live.get("band_gap_kind") or "").strip()
        if gap_kind:
            metrics.append(_metric_payload("band_gap_kind", "Gap Kind", gap_kind))
            emitted_keys.add("band_gap_kind")
        flat_count = _safe_int(live.get("flat_band_near_fermi_count"))
        if flat_count > 0:
            metrics.append(_metric_payload("flat_band_near_fermi_count", "Flat Bands Near Fermi", str(flat_count), status="warn"))
            emitted_keys.add("flat_band_near_fermi_count")
        continuity_count = _safe_int(live.get("band_continuity_issue_count"))
        if continuity_count > 0:
            metrics.append(_metric_payload("band_continuity_issue_count", "Band Jumps", str(continuity_count), status="warn"))
            emitted_keys.add("band_continuity_issue_count")
    updated = _format_timestamp_text(live.get("last_output_update_at"))
    if updated:
        metrics.append(_metric_payload("last_output_update_at", "Output Updated", updated))
        emitted_keys.add("last_output_update_at")
    scf_warns = _safe_int(live.get("scf_warning_count_recent"))
    if scf_warns > 0 and schema.kind != "cp2k_aimd":
        metrics.append(_metric_payload("scf_warning_count_recent", "SCF Warnings", str(scf_warns), status="warn"))
        emitted_keys.add("scf_warning_count_recent")
    for spec in schema.key_metrics:
        if spec.key in emitted_keys:
            continue
        value = _generic_metric_value(spec.key, live, ready_count, required_count)
        if value is None:
            continue
        metrics.append(_metric_payload(spec.key, spec.label, value, unit=spec.unit))
        emitted_keys.add(spec.key)
    return metrics


def _monitor_task_signals(live: dict[str, Any], schema: Any, artifacts: list[dict[str, Any]]) -> dict[str, Any]:
    health_decision = _monitor_interface_dict(live.get("health_decision"))
    electronic = _monitor_interface_dict(live.get("electronic_progress"))
    ionic = _monitor_interface_dict(live.get("ionic_progress"))
    readiness = _monitor_interface_dict(live.get("artifact_readiness"))
    signals = {
        "monitor_kind": schema.kind,
        "task_family": schema.task_family,
        "scheduler_state": live.get("scheduler_state"),
        "phase": live.get("phase"),
        "run_type": live.get("run_type"),
        "monitor_profile": live.get("monitor_profile"),
        "cp2k_task_id": live.get("cp2k_task_id"),
        "cp2k_monitor_status": live.get("cp2k_monitor_status"),
    }
    if health_decision.get("available"):
        signals["health_decision"] = health_decision
    if electronic.get("available"):
        signals["electronic_progress"] = electronic
    if ionic.get("available"):
        signals.update(
            {
                "ionic_progress": ionic,
                "current_step": ionic.get("current_step"),
                "target_steps": ionic.get("target_steps"),
                "ensemble": live.get("ensemble"),
                "temperature_target_k": ionic.get("temperature_target_k"),
                "temperature_current_k": ionic.get("temperature_current_k"),
                "energy_current_au": electronic.get("energy_current_au"),
                "total_energy_drift_recent": live.get("total_energy_drift_recent"),
                "scf_warning_count_recent": live.get("scf_warning_count_recent"),
            }
        )
    if readiness.get("available"):
        signals["artifact_readiness"] = readiness
    if isinstance(live.get("aimd_diagnostics"), dict) and live.get("aimd_diagnostics"):
        signals["aimd_diagnostics"] = dict(live.get("aimd_diagnostics") or {})
    if isinstance(live.get("non_aimd_diagnostics"), dict) and live.get("non_aimd_diagnostics"):
        signals["non_aimd_diagnostics"] = dict(live.get("non_aimd_diagnostics") or {})
    if isinstance(live.get("top_pdos_series_near_fermi"), list) and live.get("top_pdos_series_near_fermi"):
        signals["top_pdos_series_near_fermi"] = list(live.get("top_pdos_series_near_fermi") or [])
    if live.get("pulay_risk"):
        signals["pulay_risk"] = live.get("pulay_risk")
    if live.get("volume_pattern"):
        signals["volume_pattern"] = live.get("volume_pattern")
    if live.get("imaginary_mode_count") is not None:
        signals["imaginary_mode_count"] = live.get("imaginary_mode_count")
    if live.get("quasi_zero_mode_count") is not None:
        signals["quasi_zero_mode_count"] = live.get("quasi_zero_mode_count")
    if live.get("zero_point_energy_kj_mol") is not None:
        signals["zero_point_energy_kj_mol"] = live.get("zero_point_energy_kj_mol")
    if live.get("failed_displacements"):
        signals["failed_displacements"] = list(live.get("failed_displacements") or [])
    ready_count, required_count = _artifact_ready_counts(artifacts)
    if required_count > 0:
        signals["artifact_ready_count"] = ready_count
        signals["artifact_required_count"] = required_count
    return {
        key: value
        for key, value in signals.items()
        if value is not None and value != "" and value != []
    }


def _metric_payload(
    key: str,
    label: str,
    value: str,
    *,
    unit: str | None = None,
    status: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {"key": key, "label": label, "value": value}
    if unit:
        payload["unit"] = unit
    if status:
        payload["status"] = status
    return payload


def _generic_metric_value(key: str, live: dict[str, Any], ready_count: int, required_count: int) -> str | None:
    if key == "artifact_readiness":
        return f"{ready_count} / {required_count}" if required_count > 0 else None
    if key == "energy":
        return _format_float_text(live.get("energy_current_au"), digits=6)
    if key == "temperature":
        return _format_temperature_pair(live.get("temperature_current_k"), live.get("temperature_target_k"))
    if key == "simulated_time":
        return _format_simulated_time(live.get("simulated_time_current_fs"), live.get("simulated_time_target_fs"))
    value = live.get(key)
    if value is None or value == "":
        return None
    return str(value)


def _format_float_text(value: Any, *, digits: int) -> str | None:
    numeric = _safe_float(value)
    if numeric is None:
        return None
    return f"{numeric:.{digits}f}"


def _format_simulated_time(current_fs: Any, target_fs: Any) -> str | None:
    current_text = _format_fs_value(current_fs)
    target_text = _format_fs_value(target_fs)
    if not current_text and not target_text:
        return None
    return f"{current_text or '-'} / {target_text or '-'}"


def _format_fs_value(value: Any) -> str | None:
    numeric = _safe_float(value)
    if numeric is None:
        return None
    if numeric >= 1000:
        return f"{numeric / 1000.0:.2f} ps"
    return f"{numeric:.1f} fs"


def _format_temperature_pair(current_k: Any, target_k: Any) -> str | None:
    current_text = _format_float_text(current_k, digits=1)
    target_text = _format_float_text(target_k, digits=1)
    if not current_text and not target_text:
        return None
    return f"{current_text or '-'} / {target_text or '-'}"


def _format_timestamp_text(value: Any) -> str | None:
    text = str(value or "").strip()
    if not text:
        return None
    normalized = text.replace("T", " ").replace("Z", "")
    return normalized[:19] or normalized


def _default_cp2k_aimd_monitoring_rules() -> dict[str, Any]:
    return {
        "polling": {
            "interval_seconds": 60,
            "no_output_grace_seconds": 600,
            "stalled_min_seconds": 1800,
            "stalled_vs_avg_step_multiplier": 10.0,
        },
        "progress": {
            "step_slow_warn_ratio": 2.0,
            "step_slow_severe_ratio": 4.0,
        },
        "physics": {
            "temperature_target_from_input": True,
            "production_skip_fraction": 0.1,
            "temperature_warn_fraction": 0.1,
            "temperature_warn_abs_floor_k": 25.0,
            "temperature_severe_fraction": 0.2,
            "temperature_severe_abs_floor_k": 50.0,
            "temperature_watch_sigma_multiplier": 2.0,
            "temperature_warning_sigma_multiplier": 3.0,
            "temperature_fluctuation_watch_multiplier": 2.0,
            "temperature_fluctuation_warning_multiplier": 3.0,
            "temperature_spike_watch_sigma_multiplier": 6.0,
            "temperature_spike_warning_sigma_multiplier": 10.0,
            "temperature_drift_watch_k_per_ps": 5.0,
            "temperature_drift_warning_k_per_ps": 10.0,
            "scf_warn_count_window": 10,
            "scf_warn_count_threshold": 2,
            "scf_severe_count_window": 10,
            "scf_severe_count_threshold": 5,
            "scf_iteration_outlier_sigma_multiplier": 3.0,
            "scf_iteration_trend_watch_per_step": 0.05,
            "scf_iteration_trend_warning_per_step": 0.2,
            "inner_scf_max_hit_watch_fraction": 0.05,
            "inner_scf_max_hit_warning_fraction": 0.2,
            "outer_scf_watch_fraction": 0.1,
            "outer_scf_warning_fraction": 0.25,
            "use_total_energy_drift_for_alerts_when": "nve_only",
            "total_energy_drift_warn_per_1000_steps": 0.01,
            "total_energy_drift_severe_per_1000_steps": 0.05,
            "conserved_energy_drift_watch_au": 0.005,
            "conserved_energy_drift_warning_au": 0.01,
            "nve_energy_drift_watch_mev_atom_ps": 0.5,
            "nve_energy_drift_warning_mev_atom_ps": 2.0,
            "potential_spike_watch_sigma_multiplier": 6.0,
            "potential_spike_warning_sigma_multiplier": 10.0,
            "potential_relaxation_watch_sigma_multiplier": 3.0,
            "potential_relaxation_warning_sigma_multiplier": 5.0,
            "walltime_outlier_sigma_multiplier": 5.0,
            "walltime_trend_watch_s_per_step": 0.05,
            "walltime_trend_warning_s_per_step": 0.1,
            "distance_hard_floor_factor": 0.5,
            "distance_adaptive_sigma": 5.0,
            "distance_adaptive_min_frames": 50,
            "distance_adaptive_calibration_fraction": 0.1,
            "distance_adaptive_calibration_max_frames": 100,
            "distance_recent_window_min_frames": 60,
            "distance_recent_window_interval_multiplier": 5,
            "min_distance_watch_angstrom": 1.2,
            "min_distance_warning_angstrom": 1.0,
            "max_displacement_watch_angstrom": 0.3,
            "max_displacement_warning_angstrom": 0.5,
            "npt_volume_drift_watch_percent_per_ps": 0.05,
            "npt_volume_drift_warning_percent_per_ps": 0.1,
            "npt_volume_spike_watch_sigma_multiplier": 6.0,
            "npt_volume_spike_warning_sigma_multiplier": 10.0,
            "npt_pressure_block_watch_sigma_multiplier": 2.0,
            "npt_pressure_block_warning_sigma_multiplier": 3.0,
            "npt_lattice_watch_relative": 0.01,
            "npt_lattice_warning_relative": 0.02,
            "npt_lattice_watch_angle_deg": 1.0,
            "npt_lattice_warning_angle_deg": 2.0,
        },
        "cost": {
            "eta_warn_hours": 24.0,
            "eta_severe_hours": 72.0,
            "total_walltime_warn_hours": 48.0,
            "total_walltime_severe_hours": 120.0,
            "core_hours_warn": 3000.0,
            "core_hours_severe": 10000.0,
        },
        "fatal_patterns": [
            "abort",
            "error while loading shared libraries",
            "mpi_abort",
            "mpirun noticed that process rank",
            "pbs: job killed",
            "slurmstepd: error",
        ],
    }


def _resolve_cp2k_aimd_monitoring_rules(config: Any, profile_name: str = "cp2k_aimd_default") -> dict[str, Any]:
    rules = _default_cp2k_aimd_monitoring_rules()
    profiles = getattr(config, "monitoring_profiles", {}) or {}
    profile = profiles.get(profile_name)
    if profile is None:
        return rules
    rules["polling"].update(getattr(profile, "polling", {}) or {})
    rules["progress"].update(getattr(profile, "progress", {}) or {})
    rules["physics"].update(getattr(profile, "physics", {}) or {})
    rules["cost"].update(getattr(profile, "cost", {}) or {})
    fatal_patterns = getattr(profile, "fatal_patterns", None)
    if fatal_patterns:
        rules["fatal_patterns"] = [str(item) for item in fatal_patterns]
    return rules


def _probe_remote_final_sync_files(
    broker: AutoSimLabBroker,
    run: RunRecord,
) -> dict[str, dict[str, Any]]:
    if not run.remote_dir:
        return {}
    command = broker.build_login_command(
        run.target,
        account=run.account,
        extra=[build_remote_tree_manifest_command(run.remote_dir)],
    )
    result = broker.runner.run(command, timeout=60)
    if result.returncode != 0 and not (result.stdout or result.stderr).strip():
        return {}
    payload = result.stdout or result.stderr
    stats: dict[str, dict[str, Any]] = {}
    for line in payload.splitlines():
        stripped = line.strip()
        if not stripped:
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


def _probe_remote_monitor_files(
    broker: AutoSimLabBroker,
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
        if not stripped or stripped.startswith("__AUTOSIMLAB_MONITOR__"):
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


def build_remote_tree_manifest_command(remote_dir: str) -> str:
    script = "\n".join(
        [
            "import os",
            "import sys",
            "base = os.path.expanduser(sys.argv[1])",
            "if not os.path.isdir(base):",
            "    raise SystemExit(0)",
            "for root, _, files in os.walk(base):",
            "    for name in sorted(files):",
            "        path = os.path.join(root, name)",
            "        rel = os.path.relpath(path, base)",
            "        stat_result = os.stat(path)",
            "        print(f\"{rel}|{stat_result.st_size}|{int(stat_result.st_mtime)}\")",
        ]
    )
    return "python3 -c " + shlex.quote(script) + " " + shlex.quote(remote_dir)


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


def _file_tree_stats(root: Path) -> dict[str, dict[str, Any]]:
    if not root.exists():
        return {}
    stats: dict[str, dict[str, Any]] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel_path = str(path.relative_to(root))
        stat_result = path.stat()
        stats[rel_path] = {
            "size": int(stat_result.st_size),
            "mtime": int(stat_result.st_mtime),
        }
    return stats


def _local_tree_matches_remote_manifest(local_root: Path, remote_manifest: dict[str, dict[str, Any]]) -> bool:
    local_stats = _file_tree_stats(local_root)
    for rel_path, remote_stat in remote_manifest.items():
        local_stat = local_stats.get(rel_path)
        if not local_stat:
            return False
        if int(local_stat.get("size") or 0) != int(remote_stat.get("size") or 0):
            return False
    return True


def _remote_files_last_update(remote_files: dict[str, dict[str, Any]]) -> str | None:
    if not remote_files:
        return None
    last_epoch = max(int(item.get("mtime") or 0) for item in remote_files.values())
    if last_epoch <= 0:
        return None
    return dt.datetime.fromtimestamp(last_epoch, tz=dt.timezone.utc).isoformat()


def _parse_cp2k_live_snapshot(
    raw_dir: Path,
    *,
    ensemble: str = "unknown",
    temperature_target_k: float | None = None,
    pressure_target_bar: float | None = None,
    timestep_fs: float | None = None,
    atom_count: int | None = None,
    scf_warn_window_steps: int,
    scf_severe_window_steps: int,
    fatal_patterns: list[str],
) -> dict[str, Any]:
    ener_files = sorted(path for path in raw_dir.rglob("*.ener") if path.is_file() and path.stat().st_size > 0)
    main_outputs = _cp2k_main_output_files(raw_dir)
    stdout_files = _cp2k_stdout_files(raw_dir)
    trajectory_path = _cp2k_first_match_file(raw_dir, [r"-pos\.extxyz$", r"pos.*\.xyz$", r"\.extxyz$", r"\.xyz$"])
    cell_path = _cp2k_first_match_file(raw_dir, [r"-cell\.dat$"])
    stress_path = _cp2k_first_match_file(raw_dir, [r"-stress\.dat$"])
    text_paths = list(dict.fromkeys([*main_outputs, *stdout_files]))
    primary_output = main_outputs[0] if main_outputs else (stdout_files[0] if stdout_files else None)
    current_step: int | None = None
    progress_source: str | None = None
    temperature_current_k: float | None = None
    energy_current_au: float | None = None
    total_energy_drift_recent: float | None = None
    energy_path: str | None = None
    primary_text = primary_output.read_text(encoding="utf-8", errors="replace") if primary_output is not None else ""
    cell_summary = _analyze_cp2k_cell_summary(cell_path, timestep_fs=timestep_fs)
    pressure_summary = (
        _analyze_cp2k_pressure_summary(stress_path, target_pressure_bar=pressure_target_bar)
        if str(ensemble or "").strip().lower() == "npt"
        else {}
    )
    trajectory_summary = _analyze_cp2k_trajectory_summary(
        trajectory_path,
        cell_rows=cell_summary.get("rows"),
        atom_count_hint=atom_count,
    )
    inferred_atom_count = _safe_int(atom_count) or _safe_int(trajectory_summary.get("atom_count")) or None
    ener_summary: dict[str, Any] = {
        "current_step": None,
        "temperature_current_k": None,
        "energy_current_au": None,
        "cpu_time_per_step": None,
        "cpu_time_per_step_median_recent": None,
        "total_energy_drift_recent": None,
        "total_energy_drift_window_steps": None,
        "diagnostics": {},
    }
    scf_summary = _analyze_cp2k_scf_output(primary_text)

    if ener_files:
        ener_summary = _parse_cp2k_ener_summary(
            ener_files[0],
            ensemble=ensemble,
            temperature_target_k=temperature_target_k,
            atom_count=inferred_atom_count,
            timestep_fs=timestep_fs,
        )
        current_step = ener_summary["current_step"]
        temperature_current_k = ener_summary["temperature_current_k"]
        energy_current_au = ener_summary["energy_current_au"]
        total_energy_drift_recent = ener_summary["total_energy_drift_recent"]
        energy_path = str(ener_files[0])
        progress_source = "ener"
    elif primary_output is not None:
        current_step = _parse_cp2k_output_step(primary_text)
        progress_source = "main_output" if primary_output.suffix == ".out" else "stdout"

    warn_window = max(1, int(scf_warn_window_steps or 1))
    severe_window = max(1, int(scf_severe_window_steps or 1))
    recent_window = max(warn_window, severe_window)
    diagnostics = {
        "atom_count": inferred_atom_count,
        "ensemble": ensemble,
        "temperature": dict(ener_summary.get("diagnostics", {}).get("temperature") or {}),
        "energy": dict(ener_summary.get("diagnostics", {}).get("energy") or {}),
        "walltime": dict(ener_summary.get("diagnostics", {}).get("walltime") or {}),
        "scf": scf_summary,
        "pressure": pressure_summary,
        "cell": {key: value for key, value in cell_summary.items() if key != "rows"},
        "trajectory": trajectory_summary,
    }

    return {
        "progress_source": progress_source,
        "current_step": current_step,
        "step_energy": energy_current_au,
        "step_temperature": temperature_current_k,
        "temperature_current_k": temperature_current_k,
        "energy_current_au": energy_current_au,
        "cpu_time_per_step": ener_summary["cpu_time_per_step"] if ener_files else None,
        "cpu_time_per_step_median_recent": ener_summary["cpu_time_per_step_median_recent"] if ener_files else None,
        "total_energy_drift_recent": total_energy_drift_recent,
        "total_energy_drift_window_steps": ener_summary["total_energy_drift_window_steps"] if ener_files else None,
        "energy_file_path": energy_path,
        "main_output_path": str(main_outputs[0]) if main_outputs else None,
        "stdout_path": str(stdout_files[0]) if stdout_files else None,
        "trajectory_path": str(trajectory_path) if trajectory_path is not None else None,
        "cell_file_path": str(cell_path) if cell_path is not None else None,
        "stress_file_path": str(stress_path) if stress_path is not None and str(ensemble or "").strip().lower() == "npt" else None,
        "latest_volume": cell_summary.get("latest_volume"),
        "latest_stress_norm_or_pressure": pressure_summary.get("pressure_current") if pressure_summary else None,
        "fatal_reasons": _collect_fatal_messages(text_paths, fatal_patterns),
        "scf_warning_count_warn_window": _count_recent_scf_warnings(primary_text, warn_window),
        "scf_warning_count_severe_window": _count_recent_scf_warnings(primary_text, severe_window),
        "scf_warning_count_recent": _count_recent_scf_warnings(primary_text, recent_window),
        "diagnostics": diagnostics,
        "has_parseable_output": bool(ener_files or text_paths),
    }


def _parse_generic_cp2k_task_snapshot(
    raw_dir: Path,
    remote_files: dict[str, dict[str, Any]],
    definition: Any,
) -> dict[str, Any]:
    main_outputs = _cp2k_main_output_files(raw_dir)
    stdout_files = _cp2k_stdout_files(raw_dir)
    text_sources: dict[str, str] = {}
    if main_outputs:
        text_sources["main_output"] = main_outputs[0].read_text(encoding="utf-8", errors="replace")
    if stdout_files:
        text_sources["stdout"] = stdout_files[0].read_text(encoding="utf-8", errors="replace")
    combined = "\n".join(part for part in [text_sources.get("main_output", ""), text_sources.get("stdout", "")] if part)
    if combined:
        text_sources["combined"] = combined

    values: dict[str, Any] = {}
    extraction = definition.extraction or {}
    for rule in extraction.get("metrics", []):
        if not isinstance(rule, dict):
            continue
        key = str(rule.get("key") or "").strip()
        if not key:
            continue
        extracted = _extract_text_rule(text_sources, rule)
        if extracted is None:
            continue
        values[key] = extracted
    progress_rule = extraction.get("progress")
    if isinstance(progress_rule, dict):
        current_value = _extract_text_rule(text_sources, progress_rule, pattern_key="current_pattern")
        total_value = _extract_text_rule(text_sources, progress_rule, pattern_key="total_pattern")
        current_key = str(progress_rule.get("current_key") or "progress_current").strip()
        total_key = str(progress_rule.get("total_key") or "progress_total").strip()
        if current_value is not None:
            values[current_key] = current_value
        if total_value is not None:
            values[total_key] = total_value

    text_paths = list(dict.fromkeys([*main_outputs, *stdout_files]))
    fatal_patterns = [str(item) for item in _default_cp2k_aimd_monitoring_rules().get("fatal_patterns", [])]
    main_output_path = str(main_outputs[0]) if main_outputs else _monitor_known_remote_path(remote_files, [r"\.out$"])
    stdout_path = str(stdout_files[0]) if stdout_files else _monitor_known_remote_path(remote_files, [r"\.o\d+$", r"\.e\d+$"])
    return {
        "values": values,
        "fatal_reasons": _collect_fatal_messages(text_paths, fatal_patterns),
        "has_parseable_output": bool(text_sources),
        "main_output_path": main_output_path,
        "stdout_path": stdout_path,
    }


def _extract_text_rule(
    text_sources: dict[str, str],
    rule: dict[str, Any],
    *,
    pattern_key: str = "pattern",
) -> Any:
    source = str(rule.get("source") or "combined").strip().lower()
    text = text_sources.get(source) or text_sources.get("combined") or ""
    if not text:
        return None
    mode = str(rule.get("mode") or "regex_last").strip().lower()
    pattern = str(rule.get(pattern_key) or "").strip()
    if not pattern:
        return None
    if mode == "count_matches":
        return len(re.findall(pattern, text, flags=re.IGNORECASE | re.MULTILINE))
    flags = re.IGNORECASE | re.MULTILINE
    matches = list(re.finditer(pattern, text, flags=flags))
    if not matches:
        return None
    match = matches[0] if mode == "regex_first" else matches[-1]
    raw = match.group(1) if match.groups() else match.group(0)
    return _coerce_rule_value(raw, cast=str(rule.get("cast") or "").strip().lower())


def _coerce_rule_value(value: Any, *, cast: str) -> Any:
    text = str(value or "").strip()
    if not text:
        return None
    if cast == "int":
        return _safe_int(text)
    if cast == "float":
        return _safe_float(text)
    if re.fullmatch(r"[+-]?\d+", text):
        return _safe_int(text)
    if re.fullmatch(r"[+-]?\d+(?:\.\d+)?(?:[EeDd][+-]?\d+)?", text):
        return _safe_float(text.replace("D", "E").replace("d", "e"))
    return text


def _monitor_known_remote_path(remote_files: dict[str, dict[str, Any]], patterns: list[str]) -> str | None:
    for rel_name, item in remote_files.items():
        lowered = str(rel_name).lower()
        if any(re.search(pattern, lowered) for pattern in patterns):
            remote_path = str((item or {}).get("remote_path") or "").strip()
            return remote_path or rel_name
    return None


def _cp2k_main_output_files(raw_dir: Path) -> list[Path]:
    return sorted(path for path in raw_dir.rglob("*.out") if path.is_file() and path.stat().st_size > 0)


def _cp2k_stdout_files(raw_dir: Path) -> list[Path]:
    return sorted(
        path
        for path in raw_dir.rglob("*")
        if path.is_file() and path.stat().st_size > 0 and re.search(r"\.o\d+$", path.name)
    )


def _cp2k_first_match_file(raw_dir: Path, patterns: list[str]) -> Path | None:
    for path in sorted(path for path in raw_dir.rglob("*") if path.is_file() and path.stat().st_size > 0):
        lowered = path.name.lower()
        if any(re.search(pattern, lowered) for pattern in patterns):
            return path
    return None


def _parse_cp2k_ener_summary(
    path: Path,
    *,
    ensemble: str = "unknown",
    temperature_target_k: float | None = None,
    atom_count: int | None = None,
    timestep_fs: float | None = None,
) -> dict[str, Any]:
    series = _parse_cp2k_ener_series(path)
    if not series:
        return {
            "current_step": None,
            "temperature_current_k": None,
            "energy_current_au": None,
            "cpu_time_per_step": None,
            "cpu_time_per_step_median_recent": None,
            "total_energy_drift_recent": None,
            "total_energy_drift_window_steps": None,
            "diagnostics": {},
        }
    current_step = int(series[-1]["step_index"])
    temperature_current_k = _last_non_nan(series, "temperature")
    energy_current_au = _last_non_nan(series, "energy")
    cpu_time_per_step = _last_non_nan(series, "cpu_time_per_step")
    cpu_time_per_step_median_recent = _median_non_nan(series, "cpu_time_per_step", window=20)
    production = _production_rows(series, skip_fraction=0.1)
    energy_window = [item for item in production[-1000:] if item["energy"] == item["energy"]]
    total_energy_drift_recent: float | None = None
    total_energy_drift_window_steps: int | None = None
    if len(energy_window) >= 2:
        first = energy_window[0]
        last = energy_window[-1]
        span = last["step_index"] - first["step_index"]
        if span > 0:
            total_energy_drift_window_steps = int(span)
            total_energy_drift_recent = (last["energy"] - first["energy"]) / span * 1000.0
    temperature_rows = [item for item in production if item["temperature"] == item["temperature"]]
    potential_rows = [item for item in production if item["potential_energy"] == item["potential_energy"]]
    total_rows = [item for item in production if item["total_energy"] == item["total_energy"]]
    walltime_rows = [item for item in series if item["cpu_time_per_step"] == item["cpu_time_per_step"]]
    current_atom_count = max(0, _safe_int(atom_count))
    temp_reference_k = None
    if str(ensemble or "").lower() == "nve":
        temp_reference_k = statistics.mean([float(item["temperature"]) for item in temperature_rows]) if temperature_rows else None
    elif temperature_target_k is not None:
        temp_reference_k = float(temperature_target_k)
    theoretical_sigma_k = None
    if temp_reference_k is not None and current_atom_count > 0:
        theoretical_sigma_k = temp_reference_k * math.sqrt(2.0 / (3.0 * current_atom_count))
    average_temperature_k = statistics.mean([float(item["temperature"]) for item in temperature_rows]) if temperature_rows else None
    temperature_std_k = _stable_pstdev([float(item["temperature"]) for item in temperature_rows])
    temperature_average_delta_k = (
        abs(average_temperature_k - float(temperature_target_k))
        if average_temperature_k is not None and temperature_target_k is not None and str(ensemble or "").lower() != "nve"
        else None
    )
    temperature_drift_k_per_ps = _series_slope_per_ps(temperature_rows, value_key="temperature")
    temperature_spike_k, temperature_spike_step = _series_max_delta(temperature_rows, value_key="temperature")
    potential_sigma_au = _stable_pstdev([float(item["potential_energy"]) for item in potential_rows])
    potential_spike_au, potential_spike_step = _series_max_delta(potential_rows, value_key="potential_energy")
    potential_early_late_delta_au = _window_mean_delta(
        potential_rows,
        value_key="potential_energy",
        window_fraction=0.2,
    )
    conserved_energy_total_drift_au = _fit_total_drift(total_rows, value_key="total_energy")
    nve_energy_drift_mev_atom_ps = None
    if str(ensemble or "").lower() == "nve" and current_atom_count > 0 and timestep_fs and timestep_fs > 0:
        slope_au_per_step = _linear_fit_slope(
            [float(item["step_index"]) for item in total_rows],
            [float(item["total_energy"]) for item in total_rows],
        )
        if slope_au_per_step is not None:
            nve_energy_drift_mev_atom_ps = abs(slope_au_per_step) * (27211.386 / current_atom_count) * (1000.0 / timestep_fs)
    walltime_mean_s = statistics.mean([float(item["cpu_time_per_step"]) for item in walltime_rows]) if walltime_rows else None
    walltime_std_s = _stable_pstdev([float(item["cpu_time_per_step"]) for item in walltime_rows])
    walltime_slow_step, walltime_slow_value = _find_slowest_step(walltime_rows)
    walltime_trend_s_per_step = _linear_fit_slope(
        [float(item["step_index"]) for item in walltime_rows],
        [float(item["cpu_time_per_step"]) for item in walltime_rows],
    )
    return {
        "current_step": current_step,
        "temperature_current_k": temperature_current_k,
        "energy_current_au": energy_current_au,
        "cpu_time_per_step": cpu_time_per_step,
        "cpu_time_per_step_median_recent": cpu_time_per_step_median_recent,
        "total_energy_drift_recent": total_energy_drift_recent,
        "total_energy_drift_window_steps": total_energy_drift_window_steps,
        "diagnostics": {
            "temperature": {
                "reference_k": temp_reference_k,
                "theoretical_sigma_k": theoretical_sigma_k,
                "average_k": average_temperature_k,
                "std_k": temperature_std_k,
                "average_delta_k": temperature_average_delta_k,
                "drift_k_per_ps": temperature_drift_k_per_ps,
                "spike_k": temperature_spike_k,
                "spike_step": temperature_spike_step,
                "production_points": len(temperature_rows),
            },
            "energy": {
                "potential_sigma_au": potential_sigma_au,
                "potential_spike_au": potential_spike_au,
                "potential_spike_step": potential_spike_step,
                "potential_early_late_delta_au": potential_early_late_delta_au,
                "conserved_energy_total_drift_au": conserved_energy_total_drift_au,
                "nve_energy_drift_mev_atom_ps": nve_energy_drift_mev_atom_ps,
                "production_points": len(total_rows),
            },
            "walltime": {
                "mean_s": walltime_mean_s,
                "std_s": walltime_std_s,
                "max_s": walltime_slow_value,
                "max_step": walltime_slow_step,
                "trend_s_per_step": walltime_trend_s_per_step,
                "series_kind": series[-1].get("cpu_time_series_kind"),
                "points": len(walltime_rows),
            },
        },
    }


def _parse_cp2k_ener_series(path: Path) -> list[dict[str, float]]:
    payload = parse_cp2k_ener_table([path])
    series: list[dict[str, float]] = []
    for row in payload.get("rows") or []:
        step_index = _safe_int(row.get("md_step"))
        time_fs = _safe_float(row.get("time_fs"))
        kinetic_energy = _safe_float(row.get("kinetic_energy"))
        potential_energy = _safe_float(row.get("potential_energy"))
        total_energy = _safe_float(row.get("total_or_conserved_energy"))
        temperature = _safe_float(row.get("temperature_K"))
        cpu_time_per_step = _safe_float(row.get("cpu_time_per_step"))
        series.append(
            {
                "step_index": float(step_index),
                "time_fs": time_fs if time_fs is not None else float("nan"),
                "kinetic_energy": kinetic_energy if kinetic_energy is not None else float("nan"),
                "potential_energy": potential_energy if potential_energy is not None else float("nan"),
                "total_energy": total_energy if total_energy is not None else float("nan"),
                "temperature": temperature if temperature is not None else float("nan"),
                "energy": potential_energy if potential_energy is not None else float("nan"),
                "cpu_time_per_step": cpu_time_per_step if cpu_time_per_step is not None else float("nan"),
                "cpu_time_series_kind": str(payload.get("cpu_time_series_kind") or "") or None,
            }
        )
    return series


def _production_rows(rows: list[dict[str, float]], *, skip_fraction: float) -> list[dict[str, float]]:
    if not rows:
        return []
    start = max(0, int(len(rows) * max(0.0, skip_fraction)))
    return rows[start:] if start < len(rows) else rows[-1:]


def _stable_pstdev(values: list[float]) -> float | None:
    finite = [float(item) for item in values if math.isfinite(item)]
    if len(finite) < 2:
        return 0.0 if finite else None
    return float(statistics.pstdev(finite))


def _series_slope_per_ps(rows: list[dict[str, float]], *, value_key: str) -> float | None:
    points = [
        (float(row["time_fs"]) / 1000.0, float(row[value_key]))
        for row in rows
        if row.get("time_fs") == row.get("time_fs") and row.get(value_key) == row.get(value_key)
    ]
    if len(points) < 2:
        return None
    xs = [item[0] for item in points]
    ys = [item[1] for item in points]
    return _linear_fit_slope(xs, ys)


def _series_max_delta(rows: list[dict[str, float]], *, value_key: str) -> tuple[float | None, int | None]:
    best_delta = None
    best_step = None
    previous = None
    for row in rows:
        value = row.get(value_key)
        if value is None or value != value:
            continue
        if previous is not None:
            delta = abs(float(value) - previous[0])
            if best_delta is None or delta > best_delta:
                best_delta = delta
                best_step = _safe_int(row.get("step_index"))
        previous = (float(value), _safe_int(row.get("step_index")))
    return best_delta, best_step


def _window_mean_delta(rows: list[dict[str, float]], *, value_key: str, window_fraction: float) -> float | None:
    values = [float(row[value_key]) for row in rows if row.get(value_key) == row.get(value_key)]
    if len(values) < 4:
        return None
    count = max(1, int(len(values) * max(0.0, window_fraction)))
    early = values[:count]
    late = values[-count:]
    if not early or not late:
        return None
    return statistics.mean(late) - statistics.mean(early)


def _fit_total_drift(rows: list[dict[str, float]], *, value_key: str) -> float | None:
    points = [
        (float(row["step_index"]), float(row[value_key]))
        for row in rows
        if row.get(value_key) == row.get(value_key)
    ]
    if len(points) < 2:
        return None
    slope = _linear_fit_slope([item[0] for item in points], [item[1] for item in points])
    if slope is None:
        return None
    return slope * (points[-1][0] - points[0][0])


def _find_slowest_step(rows: list[dict[str, float]]) -> tuple[int | None, float | None]:
    best_step = None
    best_value = None
    for row in rows:
        value = row.get("cpu_time_per_step")
        if value is None or value != value:
            continue
        if best_value is None or float(value) > best_value:
            best_value = float(value)
            best_step = _safe_int(row.get("step_index"))
    return best_step, best_value


def _linear_fit_slope(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) != len(ys) or len(xs) < 2:
        return None
    x_mean = statistics.mean(xs)
    y_mean = statistics.mean(ys)
    numerator = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys))
    denominator = sum((x - x_mean) ** 2 for x in xs)
    if denominator <= 0:
        return None
    return numerator / denominator


def _analyze_cp2k_scf_output(text: str) -> dict[str, Any]:
    if not text:
        return {
            "points": 0,
            "not_converged_count": 0,
            "not_converged_steps": [],
            "inner_max_hit_count": 0,
            "inner_max_hit_steps": [],
            "inner_max_hit_fraction": None,
            "iteration_mean": None,
            "iteration_std": None,
            "iteration_trend_per_step": None,
            "iteration_outlier_steps": [],
            "outer_scf_total": 0,
            "outer_scf_iteration_total": 0,
            "outer_scf_fraction": None,
            "last_scf_iterations": None,
        }
    markers = _find_cp2k_step_markers(text)
    if not markers:
        converged_steps = [int(item) for item in re.findall(r"SCF run converged in\s+(\d+)\s+steps", text, flags=re.IGNORECASE)]
        not_converged_steps = [int(item) for item in re.findall(r"SCF run NOT converged(?: after)?\s+(\d+)\s+steps", text, flags=re.IGNORECASE)]
        inner_hits = [
            int(item)
            for item in re.findall(
                r"Leaving inner SCF loop after reaching\s+(\d+)\s+steps",
                text,
                flags=re.IGNORECASE,
            )
        ]
        outer_iter_count = len(re.findall(r"outer\s+SCF\s+iter\s*=\s*\d+", text, flags=re.IGNORECASE))
        outer_loop_summary = re.search(
            r"outer\s+SCF\s+loop\s+converged\s+in\s+(\d+)\s+iterations\s+or\s+(\d+)\s+steps",
            text,
            flags=re.IGNORECASE,
        )
        last_scf = None
        if outer_loop_summary:
            last_scf = int(outer_loop_summary.group(2))
        elif converged_steps:
            last_scf = converged_steps[-1]
        elif not_converged_steps:
            last_scf = not_converged_steps[-1]
        elif inner_hits:
            last_scf = inner_hits[-1]
        return {
            "points": 1 if (last_scf is not None or inner_hits or outer_iter_count > 0) else 0,
            "not_converged_count": len(not_converged_steps),
            "not_converged_steps": [],
            "inner_max_hit_count": len(inner_hits),
            "inner_max_hit_steps": [1] if inner_hits else [],
            "inner_max_hit_fraction": 1.0 if inner_hits else None,
            "iteration_mean": float(last_scf) if last_scf is not None else None,
            "iteration_std": 0.0 if last_scf is not None else None,
            "iteration_trend_per_step": None,
            "iteration_outlier_steps": [],
            "outer_scf_total": 1 if (outer_iter_count > 0 or outer_loop_summary) else 0,
            "outer_scf_iteration_total": int(outer_loop_summary.group(1)) if outer_loop_summary else outer_iter_count,
            "outer_scf_fraction": 1.0 if (outer_iter_count > 0 or outer_loop_summary) else None,
            "last_scf_iterations": last_scf,
        }
    events: list[dict[str, Any]] = []
    for index, (step_index, start) in enumerate(markers):
        end = markers[index + 1][1] if index + 1 < len(markers) else len(text)
        block = text[start:end]
        converged_steps = [int(item) for item in re.findall(r"SCF run converged in\s+(\d+)\s+steps", block, flags=re.IGNORECASE)]
        not_converged_steps = [int(item) for item in re.findall(r"SCF run NOT converged(?: after)?\s+(\d+)\s+steps", block, flags=re.IGNORECASE)]
        inner_max_hits = [
            int(item)
            for item in re.findall(
                r"Leaving inner SCF loop after reaching\s+(\d+)\s+steps",
                block,
                flags=re.IGNORECASE,
            )
        ]
        outer_iter_count = len(re.findall(r"outer\s+SCF\s+iter\s*=\s*\d+", block, flags=re.IGNORECASE))
        outer_loop_summary = re.search(
            r"outer\s+SCF\s+loop\s+converged\s+in\s+(\d+)\s+iterations\s+or\s+(\d+)\s+steps",
            block,
            flags=re.IGNORECASE,
        )
        total_iterations = None
        if outer_loop_summary:
            total_iterations = int(outer_loop_summary.group(2))
        elif converged_steps or not_converged_steps:
            total_iterations = sum(converged_steps) + sum(not_converged_steps)
        elif inner_max_hits:
            total_iterations = max(inner_max_hits)
        outer_scf = bool(outer_iter_count > 0 or outer_loop_summary)
        outer_scf_iterations = int(outer_loop_summary.group(1)) if outer_loop_summary else outer_iter_count
        not_converged = bool(not_converged_steps)
        events.append(
            {
                "step_index": step_index,
                "iterations": total_iterations,
                "not_converged": not_converged,
                "inner_max_hit": bool(inner_max_hits),
                "outer_scf": outer_scf,
                "outer_scf_iterations": outer_scf_iterations,
            }
        )
    iteration_pairs = [
        (float(item["step_index"]), float(item["iterations"]))
        for item in events
        if item.get("iterations") is not None
    ]
    iteration_values = [item[1] for item in iteration_pairs]
    iteration_mean = statistics.mean(iteration_values) if iteration_values else None
    iteration_std = _stable_pstdev(iteration_values)
    outlier_steps: list[int] = []
    if iteration_mean is not None and iteration_std is not None:
        limit = iteration_mean + 3.0 * iteration_std
        outlier_steps = [int(step) for step, value in iteration_pairs if value > limit]
    outer_total = sum(int(item.get("outer_scf") or 0) for item in events)
    return {
        "points": len(events),
        "not_converged_count": sum(1 for item in events if item.get("not_converged")),
        "not_converged_steps": [int(item["step_index"]) for item in events if item.get("not_converged")],
        "inner_max_hit_count": sum(1 for item in events if item.get("inner_max_hit")),
        "inner_max_hit_steps": [int(item["step_index"]) for item in events if item.get("inner_max_hit")],
        "inner_max_hit_fraction": (
            sum(1 for item in events if item.get("inner_max_hit")) / len(events)
            if events
            else None
        ),
        "iteration_mean": iteration_mean,
        "iteration_std": iteration_std,
        "iteration_trend_per_step": _linear_fit_slope(
            [item[0] for item in iteration_pairs],
            [item[1] for item in iteration_pairs],
        ),
        "iteration_outlier_steps": outlier_steps,
        "outer_scf_total": sum(1 for item in events if item.get("outer_scf")),
        "outer_scf_iteration_total": sum(int(item.get("outer_scf_iterations") or 0) for item in events),
        "outer_scf_fraction": (
            sum(1 for item in events if item.get("outer_scf")) / len(events)
            if events
            else None
        ),
        "last_scf_iterations": int(iteration_pairs[-1][1]) if iteration_pairs else None,
    }


def _analyze_cp2k_cell_summary(path: Path | None, *, timestep_fs: float | None) -> dict[str, Any]:
    if path is None:
        return {
            "rows": [],
            "latest_volume": None,
            "volume_drift_percent_per_ps": None,
            "volume_sigma": None,
            "volume_spike": None,
            "volume_spike_step": None,
            "cubic_reference": False,
            "max_length_asymmetry_rel": None,
            "max_length_asymmetry_step": None,
            "max_angle_deviation_deg": None,
            "max_angle_deviation_step": None,
        }
    payload = parse_cp2k_cell_table([path])
    rows = list(payload.get("rows") or [])
    production = _production_rows(
        [
            {
                "step_index": float(_safe_int(row.get("step"))),
                "volume": _safe_float(row.get("volume")) or float("nan"),
                "a": _safe_float(row.get("a")) or float("nan"),
                "b": _safe_float(row.get("b")) or float("nan"),
                "c": _safe_float(row.get("c")) or float("nan"),
                "alpha": _safe_float(row.get("alpha")) or float("nan"),
                "beta": _safe_float(row.get("beta")) or float("nan"),
                "gamma": _safe_float(row.get("gamma")) or float("nan"),
            }
            for row in rows
        ],
        skip_fraction=0.1,
    )
    volumes = [float(item["volume"]) for item in production if item.get("volume") == item.get("volume")]
    volume_mean = statistics.mean(volumes) if volumes else None
    volume_sigma = _stable_pstdev(volumes)
    volume_spike, volume_spike_step = _series_max_delta(production, value_key="volume")
    volume_drift_percent_per_ps = None
    if volumes and volume_mean not in {None, 0.0} and timestep_fs and timestep_fs > 0:
        slope_per_step = _linear_fit_slope(
            [float(item["step_index"]) for item in production if item.get("volume") == item.get("volume")],
            [float(item["volume"]) for item in production if item.get("volume") == item.get("volume")],
        )
        if slope_per_step is not None:
            volume_drift_percent_per_ps = abs(slope_per_step) / abs(volume_mean) * 100.0 * (1000.0 / timestep_fs)
    cubic_reference = False
    max_length_asymmetry_rel = None
    max_length_asymmetry_step = None
    max_angle_deviation_deg = None
    max_angle_deviation_step = None
    if production:
        reference = production[0]
        ref_lengths = [reference["a"], reference["b"], reference["c"]]
        ref_angles = [reference["alpha"], reference["beta"], reference["gamma"]]
        if all(item == item for item in ref_lengths + ref_angles):
            mean_length = statistics.mean(ref_lengths)
            ref_asym = max(abs(ref_lengths[0] - ref_lengths[1]), abs(ref_lengths[1] - ref_lengths[2]), abs(ref_lengths[0] - ref_lengths[2])) / mean_length if mean_length else 0.0
            ref_angle_dev = max(abs(angle - 90.0) for angle in ref_angles)
            cubic_reference = ref_asym <= 0.02 and ref_angle_dev <= 2.0
        if cubic_reference:
            for item in production:
                lengths = [item["a"], item["b"], item["c"]]
                angles = [item["alpha"], item["beta"], item["gamma"]]
                if not all(value == value for value in lengths + angles):
                    continue
                mean_length = statistics.mean(lengths)
                asym = max(abs(lengths[0] - lengths[1]), abs(lengths[1] - lengths[2]), abs(lengths[0] - lengths[2])) / mean_length if mean_length else None
                angle_dev = max(abs(angle - 90.0) for angle in angles)
                if asym is not None and (max_length_asymmetry_rel is None or asym > max_length_asymmetry_rel):
                    max_length_asymmetry_rel = asym
                    max_length_asymmetry_step = _safe_int(item.get("step_index"))
                if max_angle_deviation_deg is None or angle_dev > max_angle_deviation_deg:
                    max_angle_deviation_deg = angle_dev
                    max_angle_deviation_step = _safe_int(item.get("step_index"))
    return {
        "rows": rows,
        "latest_volume": payload.get("latest_volume"),
        "volume_drift_percent_per_ps": volume_drift_percent_per_ps,
        "volume_sigma": volume_sigma,
        "volume_spike": volume_spike,
        "volume_spike_step": volume_spike_step,
        "cubic_reference": cubic_reference,
        "max_length_asymmetry_rel": max_length_asymmetry_rel,
        "max_length_asymmetry_step": max_length_asymmetry_step,
        "max_angle_deviation_deg": max_angle_deviation_deg,
        "max_angle_deviation_step": max_angle_deviation_step,
    }


def _analyze_cp2k_pressure_summary(path: Path | None, *, target_pressure_bar: float | None) -> dict[str, Any]:
    if path is None:
        return {
            "pressure_current": None,
            "block_size": None,
            "block_mean": None,
            "block_std": None,
            "target_delta": None,
            "block_count": 0,
            "unit_hint": None,
            "comparison_ready": False,
        }
    payload = parse_cp2k_stress_table([path])
    rows = list(payload.get("rows") or [])
    unit_hint = str(payload.get("unit_hint") or "").strip().lower() or None
    unit_scale_to_bar = {"bar": 1.0, "mpa": 10.0, "gpa": 10000.0}.get(unit_hint or "", None)
    production = [
        row
        for row in _production_rows(
            [
                {
                    "step_index": float(_safe_int(item.get("step"))),
                    "pressure": (
                        (_safe_float(item.get("stress_norm_or_pressure")) or float("nan")) * unit_scale_to_bar
                        if unit_scale_to_bar is not None
                        else float("nan")
                    ),
                }
                for item in rows
            ],
            skip_fraction=0.1,
        )
        if row.get("pressure") == row.get("pressure")
    ]
    values = [float(item["pressure"]) for item in production]
    if len(values) < 4:
        return {
            "pressure_current": payload.get("latest_stress_norm_or_pressure"),
            "block_size": None,
            "block_mean": None,
            "block_std": None,
            "target_delta": None,
            "block_count": 0,
            "unit_hint": unit_hint,
            "comparison_ready": False,
        }
    block_size = 100 if len(values) >= 100 else max(4, len(values) // 4)
    block_averages = [
        statistics.mean(values[start : start + block_size])
        for start in range(0, len(values), block_size)
        if len(values[start : start + block_size]) >= max(3, block_size // 2)
    ]
    block_mean = statistics.mean(block_averages) if block_averages else None
    block_std = _stable_pstdev([float(item) for item in block_averages])
    return {
        "pressure_current": payload.get("latest_stress_norm_or_pressure"),
        "block_size": block_size,
        "block_mean": block_mean,
        "block_std": block_std,
        "target_delta": (abs(block_mean - target_pressure_bar) if block_mean is not None and target_pressure_bar is not None else None),
        "block_count": len(block_averages),
        "unit_hint": unit_hint,
        "comparison_ready": bool(unit_scale_to_bar is not None),
    }


def _analyze_cp2k_trajectory_summary(
    path: Path | None,
    *,
    cell_rows: list[dict[str, Any]],
    atom_count_hint: int | None,
    rules: dict[str, Any] | None = None,
) -> dict[str, Any]:
    physics = dict((rules or {}).get("physics") or {})
    if path is None:
        return {
            "frame_count": 0,
            "window_frame_count": 0,
            "atom_count": atom_count_hint,
            "check_interval": None,
            "calibration_frame_count": 0,
            "adaptive_threshold_count": 0,
            "hard_floor_threshold_count": 0,
            "threshold_source_summary": {},
            "distance_anomaly_count": 0,
            "distance_anomaly_frame_count": 0,
            "worst_distance_pair": None,
            "worst_distance_anomaly_angstrom": None,
            "worst_distance_threshold_angstrom": None,
            "worst_distance_hard_floor_angstrom": None,
            "worst_distance_step": None,
            "worst_distance_atoms": None,
            "min_distance_angstrom": None,
            "min_distance_step": None,
            "max_displacement_angstrom": None,
            "max_displacement_step": None,
        }
    frames = _parse_cp2k_extxyz_frames(path)
    if not frames:
        return {
            "frame_count": 0,
            "window_frame_count": 0,
            "atom_count": atom_count_hint,
            "check_interval": None,
            "calibration_frame_count": 0,
            "adaptive_threshold_count": 0,
            "hard_floor_threshold_count": 0,
            "threshold_source_summary": {},
            "distance_anomaly_count": 0,
            "distance_anomaly_frame_count": 0,
            "worst_distance_pair": None,
            "worst_distance_anomaly_angstrom": None,
            "worst_distance_threshold_angstrom": None,
            "worst_distance_hard_floor_angstrom": None,
            "worst_distance_step": None,
            "worst_distance_atoms": None,
            "min_distance_angstrom": None,
            "min_distance_step": None,
            "max_displacement_angstrom": None,
            "max_displacement_step": None,
        }
    first_elements = list(frames[0].get("elements") or [])
    thresholds_payload = _build_distance_thresholds(
        frames,
        cell_rows=cell_rows,
        atom_count_hint=atom_count_hint,
        rules=rules,
    )
    thresholds = dict(thresholds_payload.get("thresholds") or {})
    threshold_meta = dict(thresholds_payload.get("meta") or {})
    total_frames = len(frames)
    check_interval = _trajectory_check_interval(total_frames)
    recent_window = min(
        total_frames,
        max(
            _safe_int(physics.get("distance_recent_window_min_frames")) or 60,
            check_interval * max(1, _safe_int(physics.get("distance_recent_window_interval_multiplier")) or 5),
        ),
    )
    window_start = max(0, total_frames - recent_window)
    window = frames[window_start:]
    scan_indices = _trajectory_scan_indices(total_frames, recent_window=recent_window)
    min_distance = None
    min_distance_step = None
    max_displacement = None
    max_displacement_step = None
    distance_anomalies: list[dict[str, Any]] = []
    previous = None
    for local_index, frame in enumerate(window):
        frame_index = window_start + local_index
        matrix = frame.get("cell_matrix") or _cell_matrix_for_step(cell_rows, frame.get("frame_index"))
        positions = list(frame.get("positions") or [])
        should_check_distances = frame_index in scan_indices
        if len(positions) >= 2 and should_check_distances:
            max_threshold = max([float(item) for item in thresholds.values()], default=0.0)
            neighbor_cutoff = max_threshold * 1.2 if max_threshold > 0 else None
            for i, j, distance in _neighbor_pairs_for_frame(
                frame,
                cell_matrix=matrix,
                cutoff=neighbor_cutoff,
            ):
                if min_distance is None or distance < min_distance:
                    min_distance = distance
                    min_distance_step = _safe_int(frame.get("step_index"))
                pair = _pair_key((frame.get("elements") or [])[i], (frame.get("elements") or [])[j])
                threshold = _safe_float(thresholds.get(pair))
                if threshold is None or distance >= threshold:
                    continue
                meta = threshold_meta.get(pair) or {}
                distance_anomalies.append(
                    {
                        "frame_idx": frame_index,
                        "step_index": _safe_int(frame.get("step_index")),
                        "pair": pair,
                        "distance": distance,
                        "threshold": threshold,
                        "hard_floor": _safe_float(meta.get("hard_floor")),
                        "source": str(meta.get("source") or "hard_floor"),
                        "atom_i": i,
                        "atom_j": j,
                    }
                )
        if previous and len(previous.get("positions") or []) == len(positions):
            current_max = 0.0
            for current_pos, previous_pos in zip(positions, previous.get("positions") or []):
                diff = _minimum_image_delta(_vector_delta(current_pos, previous_pos), matrix)
                current_max = max(current_max, math.sqrt(sum(component * component for component in diff)))
            if max_displacement is None or current_max > max_displacement:
                max_displacement = current_max
                max_displacement_step = _safe_int(frame.get("step_index"))
        previous = frame
    worst_anomaly = None
    if distance_anomalies:
        worst_anomaly = max(
            distance_anomalies,
            key=lambda item: (
                ((_safe_float(item.get("threshold")) or 0.0) - (_safe_float(item.get("distance")) or 0.0)),
                -(_safe_float(item.get("distance")) or 0.0),
            ),
        )
    threshold_sources = [str((threshold_meta.get(pair) or {}).get("source") or "hard_floor") for pair in thresholds]
    source_summary = {
        "adaptive": threshold_sources.count("adaptive"),
        "hard_floor": threshold_sources.count("hard_floor"),
        "user": threshold_sources.count("user"),
        "default_user": threshold_sources.count("default_user"),
    }
    return {
        "frame_count": len(frames),
        "window_frame_count": len(window),
        "atom_count": _safe_int(window[-1].get("atom_count")) or atom_count_hint,
        "check_interval": check_interval,
        "calibration_frame_count": _safe_int(thresholds_payload.get("calibration_frame_count")),
        "adaptive_threshold_count": _safe_int(source_summary.get("adaptive")),
        "hard_floor_threshold_count": _safe_int(source_summary.get("hard_floor")),
        "threshold_source_summary": source_summary,
        "distance_anomaly_count": len(distance_anomalies),
        "distance_anomaly_frame_count": len({int(item["frame_idx"]) for item in distance_anomalies}),
        "worst_distance_pair": "-".join(worst_anomaly["pair"]) if worst_anomaly else None,
        "worst_distance_anomaly_angstrom": _safe_float(worst_anomaly.get("distance")) if worst_anomaly else None,
        "worst_distance_threshold_angstrom": _safe_float(worst_anomaly.get("threshold")) if worst_anomaly else None,
        "worst_distance_hard_floor_angstrom": _safe_float(worst_anomaly.get("hard_floor")) if worst_anomaly else None,
        "worst_distance_step": _safe_int(worst_anomaly.get("step_index")) if worst_anomaly else None,
        "worst_distance_atoms": (
            [_safe_int(worst_anomaly.get("atom_i")), _safe_int(worst_anomaly.get("atom_j"))]
            if worst_anomaly
            else None
        ),
        "min_distance_angstrom": min_distance,
        "min_distance_step": min_distance_step,
        "max_displacement_angstrom": max_displacement,
        "max_displacement_step": max_displacement_step,
        "distance_thresholds": {
            "-".join(pair): {
                "threshold": _safe_float(value),
                "source": str((threshold_meta.get(pair) or {}).get("source") or "hard_floor"),
                "hard_floor": _safe_float((threshold_meta.get(pair) or {}).get("hard_floor")),
            }
            for pair, value in sorted(thresholds.items())
        },
    }


def _parse_cp2k_extxyz_frames(path: Path) -> list[dict[str, Any]]:
    frames: list[dict[str, Any]] = []
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    index = 0
    frame_index = 0
    while index < len(lines):
        line = lines[index].strip()
        if not line:
            index += 1
            continue
        if not line.lstrip("+-").isdigit():
            break
        atom_count = int(line)
        if index + 1 >= len(lines):
            break
        comment = lines[index + 1]
        atom_lines = lines[index + 2 : index + 2 + atom_count]
        positions: list[tuple[float, float, float]] = []
        elements: list[str] = []
        for atom_line in atom_lines:
            parts = atom_line.split()
            if len(parts) < 4:
                continue
            x = _safe_float(parts[1])
            y = _safe_float(parts[2])
            z = _safe_float(parts[3])
            if x is None or y is None or z is None:
                continue
            elements.append(parts[0])
            positions.append((x, y, z))
        frame_index += 1
        frames.append(
            {
                "frame_index": frame_index,
                "step_index": _extract_cp2k_extxyz_step(comment, fallback=frame_index),
                "atom_count": atom_count,
                "elements": elements,
                "positions": positions,
                "cell_matrix": _extract_lattice_from_comment(comment),
            }
        )
        index += atom_count + 2
    return frames


@lru_cache(maxsize=1)
def _covalent_radii_map() -> dict[str, float]:
    try:
        from ase.data import chemical_symbols, covalent_radii

        return {
            str(chemical_symbols[index]): float(covalent_radii[index])
            for index in range(1, min(len(chemical_symbols), 87))
            if index < len(covalent_radii) and chemical_symbols[index]
        }
    except Exception:
        return {
            "H": 0.31,
            "Li": 1.28,
            "B": 0.84,
            "C": 0.76,
            "N": 0.71,
            "O": 0.66,
            "F": 0.57,
            "Na": 1.66,
            "Mg": 1.41,
            "Al": 1.21,
            "Si": 1.11,
            "P": 1.07,
            "S": 1.05,
            "Cl": 1.02,
            "K": 2.03,
            "Ca": 1.76,
            "Ti": 1.60,
            "Zr": 1.75,
            "La": 2.07,
            "Ta": 1.70,
        }


def _pair_key(left: Any, right: Any) -> tuple[str, str]:
    return tuple(sorted((str(left or "").strip(), str(right or "").strip())))


def _covalent_radius(symbol: str) -> float:
    return float(_covalent_radii_map().get(str(symbol or "").strip(), 1.0))


def _hard_floor_distance(pair: tuple[str, str], *, factor: float) -> float:
    return (_covalent_radius(pair[0]) + _covalent_radius(pair[1])) * factor


def _resolve_distance_threshold_overrides(raw: Any) -> tuple[dict[tuple[str, str], float], float | None]:
    if not raw:
        return {}, None
    pair_overrides: dict[tuple[str, str], float] = {}
    default_override = None
    items = raw.items() if isinstance(raw, dict) else []
    for key, value in items:
        threshold = _safe_float(value)
        if threshold is None or threshold <= 0:
            continue
        key_text = str(key or "").strip()
        if not key_text:
            continue
        if key_text.lower() == "default":
            default_override = threshold
            continue
        if "-" in key_text:
            left, right = [part.strip() for part in key_text.split("-", 1)]
        elif ":" in key_text:
            left, right = [part.strip() for part in key_text.split(":", 1)]
        else:
            continue
        pair = _pair_key(left, right)
        if all(pair):
            pair_overrides[pair] = threshold
    return pair_overrides, default_override


def _trajectory_check_interval(total_frames: int) -> int:
    if total_frames < 200:
        return 1
    if total_frames < 2000:
        return 5
    if total_frames < 20000:
        return 20
    return 50


def _trajectory_scan_indices(total_frames: int, *, recent_window: int) -> set[int]:
    if total_frames <= 0:
        return set()
    interval = _trajectory_check_interval(total_frames)
    start = max(0, total_frames - max(1, recent_window))
    return set(range(start, total_frames, max(1, interval))) | {total_frames - 1}


def _neighbor_pairs_for_frame(
    frame: dict[str, Any],
    *,
    cell_matrix: list[list[float]] | None,
    cutoff: float | None,
) -> list[tuple[int, int, float]]:
    positions = list(frame.get("positions") or [])
    elements = list(frame.get("elements") or [])
    if cutoff is None or cutoff <= 0 or len(positions) < 2 or len(elements) != len(positions):
        return []
    try:
        from ase import Atoms
        from ase.neighborlist import neighbor_list

        atoms = Atoms(
            symbols=elements,
            positions=positions,
            cell=cell_matrix if cell_matrix is not None else None,
            pbc=bool(cell_matrix is not None),
        )
        i_idx, j_idx, distances = neighbor_list("ijd", atoms, cutoff)
        pairs: list[tuple[int, int, float]] = []
        seen: set[tuple[int, int]] = set()
        for i, j, distance in zip(i_idx.tolist(), j_idx.tolist(), distances.tolist()):
            if i == j:
                continue
            pair_index = (i, j) if i < j else (j, i)
            if pair_index in seen:
                continue
            seen.add(pair_index)
            pairs.append((pair_index[0], pair_index[1], float(distance)))
        return pairs
    except Exception:
        pairs = []
        for i in range(len(positions)):
            for j in range(i + 1, len(positions)):
                diff = _minimum_image_delta(_vector_delta(positions[j], positions[i]), cell_matrix)
                distance = math.sqrt(sum(component * component for component in diff))
                if distance <= cutoff:
                    pairs.append((i, j, distance))
        return pairs


def _frame_pair_min_distances(
    frame: dict[str, Any],
    *,
    cell_matrix: list[list[float]] | None,
    cutoff: float,
) -> dict[tuple[str, str], float]:
    minima: dict[tuple[str, str], float] = {}
    for i, j, distance in _neighbor_pairs_for_frame(frame, cell_matrix=cell_matrix, cutoff=cutoff):
        pair = _pair_key((frame.get("elements") or [])[i], (frame.get("elements") or [])[j])
        if not all(pair):
            continue
        if pair not in minima or distance < minima[pair]:
            minima[pair] = distance
    return minima


def _compute_adaptive_distance_thresholds(
    frames: list[dict[str, Any]],
    *,
    cell_rows: list[dict[str, Any]],
    atom_count_hint: int | None,
    rules: dict[str, Any] | None,
) -> dict[str, Any]:
    physics = dict((rules or {}).get("physics") or {})
    min_samples = max(1, _safe_int(physics.get("distance_adaptive_min_frames")) or 50)
    if len(frames) < min_samples or not frames:
        return {"thresholds": {}, "calibration_frame_count": 0}
    first_elements = list(frames[0].get("elements") or [])
    unique_elements = sorted({str(item).strip() for item in first_elements if str(item).strip()})
    if not unique_elements:
        return {"thresholds": {}, "calibration_frame_count": 0}
    floor_factor = _safe_float(physics.get("distance_hard_floor_factor")) or 0.5
    sigma_factor = _safe_float(physics.get("distance_adaptive_sigma")) or 5.0
    calibration_fraction = min(1.0, max(0.0, _safe_float(physics.get("distance_adaptive_calibration_fraction")) or 0.1))
    calibration_max = max(1, _safe_int(physics.get("distance_adaptive_calibration_max_frames")) or 100)
    calibration_frame_count = min(len(frames), calibration_max, max(1, int(len(frames) * calibration_fraction)))
    calibration_frames = frames[:calibration_frame_count]
    max_cov_sum = 0.0
    hard_floors: dict[tuple[str, str], float] = {}
    for index, left in enumerate(unique_elements):
        for right in unique_elements[index:]:
            pair = _pair_key(left, right)
            floor = _hard_floor_distance(pair, factor=floor_factor)
            hard_floors[pair] = floor
            max_cov_sum = max(max_cov_sum, _covalent_radius(left) + _covalent_radius(right))
    cutoff = max_cov_sum * 1.5 if max_cov_sum > 0 else 0.0
    pair_samples: dict[tuple[str, str], list[float]] = {}
    for frame in calibration_frames:
        matrix = frame.get("cell_matrix") or _cell_matrix_for_step(cell_rows, frame.get("frame_index"))
        minima = _frame_pair_min_distances(frame, cell_matrix=matrix, cutoff=cutoff)
        for pair, distance in minima.items():
            pair_samples.setdefault(pair, []).append(distance)
    thresholds: dict[tuple[str, str], float] = {}
    for pair, samples in pair_samples.items():
        if not samples:
            continue
        mu = statistics.mean(samples)
        sigma = statistics.pstdev(samples) if len(samples) >= 2 else 0.0
        stat_threshold = mu * 0.8 if sigma < 1.0e-6 else mu - sigma_factor * sigma
        thresholds[pair] = max(stat_threshold, hard_floors[pair])
    return {"thresholds": thresholds, "calibration_frame_count": calibration_frame_count}


def _build_distance_thresholds(
    frames: list[dict[str, Any]],
    *,
    cell_rows: list[dict[str, Any]],
    atom_count_hint: int | None,
    rules: dict[str, Any] | None,
) -> dict[str, Any]:
    physics = dict((rules or {}).get("physics") or {})
    first_elements = list(frames[0].get("elements") or []) if frames else []
    unique_elements = sorted({str(item).strip() for item in first_elements if str(item).strip()})
    floor_factor = _safe_float(physics.get("distance_hard_floor_factor")) or 0.5
    thresholds: dict[tuple[str, str], float] = {}
    meta: dict[tuple[str, str], dict[str, Any]] = {}
    for index, left in enumerate(unique_elements):
        for right in unique_elements[index:]:
            pair = _pair_key(left, right)
            floor = _hard_floor_distance(pair, factor=floor_factor)
            thresholds[pair] = floor
            meta[pair] = {"source": "hard_floor", "hard_floor": floor}
    adaptive = _compute_adaptive_distance_thresholds(
        frames,
        cell_rows=cell_rows,
        atom_count_hint=atom_count_hint,
        rules=rules,
    )
    for pair, threshold in (adaptive.get("thresholds") or {}).items():
        floor = _hard_floor_distance(pair, factor=floor_factor)
        thresholds[pair] = max(threshold, floor)
        meta[pair] = {"source": "adaptive", "hard_floor": floor}
    pair_overrides, default_override = _resolve_distance_threshold_overrides(physics.get("distance_threshold_overrides"))
    if default_override is not None:
        for pair in list(thresholds.keys()):
            if pair in pair_overrides:
                continue
            thresholds[pair] = default_override
            meta[pair] = {"source": "default_user", "hard_floor": meta.get(pair, {}).get("hard_floor")}
    for pair, threshold in pair_overrides.items():
        floor = _hard_floor_distance(pair, factor=floor_factor)
        thresholds[pair] = threshold
        meta[pair] = {"source": "user", "hard_floor": floor}
    return {
        "thresholds": thresholds,
        "meta": meta,
        "calibration_frame_count": adaptive.get("calibration_frame_count"),
    }


def _extract_cp2k_extxyz_step(comment: str, *, fallback: int) -> int:
    patterns = [
        r"\bstep(?:_index)?[=: ]+(\d+)",
        r"\bmd_step[=: ]+(\d+)",
        r"\bi\s*=\s*(\d+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, comment, flags=re.IGNORECASE)
        if match:
            return int(match.group(1))
    return fallback


def _extract_lattice_from_comment(comment: str) -> list[list[float]] | None:
    match = re.search(r'Lattice="([^"]+)"', comment)
    if not match:
        match = re.search(r"Lattice='([^']+)'", comment)
    if not match:
        return None
    values = [_safe_float(item) for item in match.group(1).split()]
    if len(values) != 9 or any(item is None for item in values):
        return None
    numbers = [float(item) for item in values if item is not None]
    return [numbers[0:3], numbers[3:6], numbers[6:9]]


def _cell_matrix_for_step(rows: list[dict[str, Any]], frame_index: Any) -> list[list[float]] | None:
    if not rows:
        return None
    index = min(max(_safe_int(frame_index) - 1, 0), len(rows) - 1)
    return _cell_row_to_matrix(rows[index])


def _cell_row_to_matrix(row: dict[str, Any]) -> list[list[float]] | None:
    a = _safe_float(row.get("a"))
    b = _safe_float(row.get("b"))
    c = _safe_float(row.get("c"))
    alpha = _safe_float(row.get("alpha"))
    beta = _safe_float(row.get("beta"))
    gamma = _safe_float(row.get("gamma"))
    if None in {a, b, c, alpha, beta, gamma}:
        return None
    return _lattice_from_lengths_angles(a or 0.0, b or 0.0, c or 0.0, alpha or 0.0, beta or 0.0, gamma or 0.0)


def _lattice_from_lengths_angles(
    a: float,
    b: float,
    c: float,
    alpha_deg: float,
    beta_deg: float,
    gamma_deg: float,
) -> list[list[float]] | None:
    alpha = math.radians(alpha_deg)
    beta = math.radians(beta_deg)
    gamma = math.radians(gamma_deg)
    sin_gamma = math.sin(gamma)
    if abs(sin_gamma) < 1.0e-8:
        return None
    ax, ay, az = a, 0.0, 0.0
    bx, by, bz = b * math.cos(gamma), b * sin_gamma, 0.0
    cx = c * math.cos(beta)
    cy = c * (math.cos(alpha) - math.cos(beta) * math.cos(gamma)) / sin_gamma
    cz_sq = c * c - cx * cx - cy * cy
    cz = math.sqrt(max(cz_sq, 0.0))
    return [[ax, ay, az], [bx, by, bz], [cx, cy, cz]]


def _vector_delta(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _minimum_image_delta(delta: tuple[float, float, float], matrix: list[list[float]] | None) -> tuple[float, float, float]:
    if matrix is None:
        return delta
    inverse = _invert_3x3(matrix)
    if inverse is None:
        return delta
    fractional = [
        delta[0] * inverse[0][0] + delta[1] * inverse[1][0] + delta[2] * inverse[2][0],
        delta[0] * inverse[0][1] + delta[1] * inverse[1][1] + delta[2] * inverse[2][1],
        delta[0] * inverse[0][2] + delta[1] * inverse[1][2] + delta[2] * inverse[2][2],
    ]
    fractional = [value - round(value) for value in fractional]
    return (
        fractional[0] * matrix[0][0] + fractional[1] * matrix[1][0] + fractional[2] * matrix[2][0],
        fractional[0] * matrix[0][1] + fractional[1] * matrix[1][1] + fractional[2] * matrix[2][1],
        fractional[0] * matrix[0][2] + fractional[1] * matrix[1][2] + fractional[2] * matrix[2][2],
    )


def _invert_3x3(matrix: list[list[float]]) -> list[list[float]] | None:
    a = matrix
    det = (
        a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1])
        - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
        + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0])
    )
    if abs(det) < 1.0e-12:
        return None
    return [
        [
            (a[1][1] * a[2][2] - a[1][2] * a[2][1]) / det,
            (a[0][2] * a[2][1] - a[0][1] * a[2][2]) / det,
            (a[0][1] * a[1][2] - a[0][2] * a[1][1]) / det,
        ],
        [
            (a[1][2] * a[2][0] - a[1][0] * a[2][2]) / det,
            (a[0][0] * a[2][2] - a[0][2] * a[2][0]) / det,
            (a[0][2] * a[1][0] - a[0][0] * a[1][2]) / det,
        ],
        [
            (a[1][0] * a[2][1] - a[1][1] * a[2][0]) / det,
            (a[0][1] * a[2][0] - a[0][0] * a[2][1]) / det,
            (a[0][0] * a[1][1] - a[0][1] * a[1][0]) / det,
        ],
    ]


def _last_non_nan(series: list[dict[str, float]], key: str) -> float | None:
    for point in reversed(series):
        value = point.get(key)
        if value is not None and value == value:
            return float(value)
    return None


def _median_non_nan(series: list[dict[str, float]], key: str, *, window: int) -> float | None:
    values = [
        float(point[key])
        for point in series[-max(1, int(window)) :]
        if point.get(key) is not None and point.get(key) == point.get(key)
    ]
    if not values:
        return None
    return float(statistics.median(values))


def _median_numeric_from_rows(rows: list[dict[str, Any]], key: str, *, window: int) -> float | None:
    values = [
        numeric
        for numeric in (_safe_float((row or {}).get(key)) for row in rows[-max(1, int(window)) :])
        if numeric is not None
    ]
    if not values:
        return None
    return float(statistics.median(values))


def _live_curves_cache_path(run: RunRecord) -> Path:
    return Path(run.parsed_dir) / "live_curves.json"


def _load_cached_live_curves(run: RunRecord) -> dict[str, Any] | None:
    path = _live_curves_cache_path(run)
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    if not isinstance(payload, dict):
        return None
    source_files = payload.get("source_files")
    if isinstance(source_files, list) and source_files:
        if not _live_curve_sources_valid(source_files):
            return None
        return payload
    source_path = str(payload.get("source_path") or "").strip()
    if not source_path:
        return payload
    source = Path(source_path)
    if not source.exists():
        return None
    stat_result = source.stat()
    cached_size = _safe_int(payload.get("source_size"))
    cached_mtime = _safe_int(payload.get("source_mtime"))
    if cached_size and cached_size != int(stat_result.st_size):
        return None
    if cached_mtime and cached_mtime != int(stat_result.st_mtime):
        return None
    return payload


def _write_live_curves_cache(run: RunRecord, live_curves: dict[str, Any]) -> dict[str, Any]:
    payload = dict(live_curves)
    source_files = payload.get("source_files")
    if isinstance(source_files, list) and source_files:
        normalized_sources = []
        for item in source_files:
            if not isinstance(item, dict):
                continue
            source_path = str(item.get("path") or "").strip()
            if not source_path:
                continue
            source = Path(source_path)
            if not source.exists():
                continue
            normalized_sources.append(_live_curve_source_record(source))
        payload["source_files"] = normalized_sources
        if normalized_sources and not payload.get("source_path"):
            payload["source_path"] = normalized_sources[0]["path"]
    source_path = str(payload.get("source_path") or "").strip()
    if source_path:
        source = Path(source_path)
        if source.exists():
            stat_result = source.stat()
            payload["source_size"] = int(stat_result.st_size)
            payload["source_mtime"] = int(stat_result.st_mtime)
    payload["cached_at"] = _utcnow()
    path = _live_curves_cache_path(run)
    ensure_parent(path)
    path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return payload


def _load_cp2k_live_curves(run: RunRecord, *, max_points: int = 400, energy_path: str | None = None) -> dict[str, Any]:
    if run.software != "cp2k":
        return {"energy_points": [], "temperature_points": []}
    monitor_kind = str((run.live_monitor or {}).get("monitor_kind") or "").strip().lower()
    if monitor_kind == "cp2k_geometry_optimization":
        return _load_cp2k_geometry_live_curves(run, max_points=max_points)
    if monitor_kind == "cp2k_single_point":
        return _load_cp2k_single_point_live_curves(run, max_points=max_points)
    return _load_cp2k_aimd_live_curves(run, max_points=max_points, energy_path=energy_path)


def _live_curve_source_record(path: Path) -> dict[str, Any]:
    stat_result = path.stat()
    return {
        "path": str(path),
        "size": int(stat_result.st_size),
        "mtime": int(stat_result.st_mtime),
    }


def _live_curve_sources_valid(source_files: list[Any]) -> bool:
    for item in source_files:
        if not isinstance(item, dict):
            continue
        source_path = str(item.get("path") or "").strip()
        if not source_path:
            continue
        path = Path(source_path)
        if not path.exists():
            return False
        stat_result = path.stat()
        cached_size = _safe_int(item.get("size"))
        cached_mtime = _safe_int(item.get("mtime"))
        if cached_size and cached_size != int(stat_result.st_size):
            return False
        if cached_mtime and cached_mtime != int(stat_result.st_mtime):
            return False
    return True


def _sample_curve_rows(rows: list[Any], *, max_points: int) -> list[Any]:
    if len(rows) <= max_points:
        return list(rows)
    stride = max(1, len(rows) // max_points)
    sampled = list(rows[::stride])
    if sampled[-1] is not rows[-1]:
        sampled.append(rows[-1])
    return sampled


def _curve_points_from_series(
    rows: list[dict[str, Any]],
    *,
    x_key: str,
    y_key: str,
    max_points: int,
) -> list[dict[str, Any]]:
    points = []
    for row in _sample_curve_rows(rows, max_points=max_points):
        x_value = _safe_float((row or {}).get(x_key))
        y_value = _safe_float((row or {}).get(y_key))
        if x_value is None or y_value is None:
            continue
        points.append({"step_index": int(round(x_value)), "value": y_value})
    return points


def _curve_points_from_values(values: list[Any], *, max_points: int, start_index: int = 1) -> list[dict[str, Any]]:
    rows = [
        {"step_index": index, "value": _safe_float(value)}
        for index, value in enumerate(values, start=start_index)
    ]
    return _curve_points_from_series(rows, x_key="step_index", y_key="value", max_points=max_points)


def _existing_cp2k_curve_path(run: RunRecord, *candidate_values: Any, patterns: list[str] | None = None) -> Path | None:
    for candidate in candidate_values:
        text = str(candidate or "").strip()
        if not text:
            continue
        path = Path(text)
        if path.exists():
            return path
    if patterns:
        return _cp2k_first_match_file(Path(run.raw_results_dir), patterns)
    return None


def _load_cp2k_aimd_live_curves(run: RunRecord, *, max_points: int = 400, energy_path: str | None = None) -> dict[str, Any]:
    preferred_energy_path = str(energy_path or (run.live_monitor or {}).get("energy_file_path") or "").strip()
    path = Path(preferred_energy_path) if preferred_energy_path else None
    if not path or not path.exists():
        candidates = sorted(Path(run.raw_results_dir).rglob("*.ener"))
        path = candidates[0] if candidates else None
    if path is None or not path.exists():
        return {"energy_points": [], "temperature_points": []}
    series = _parse_cp2k_ener_series(path)
    if not series:
        return {"energy_points": [], "temperature_points": []}
    sampled = _sample_curve_rows(series, max_points=max_points)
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
        "source_files": [_live_curve_source_record(path)],
        "sample_size": len(sampled),
        "total_points": len(series),
    }


def _load_cp2k_single_point_live_curves(run: RunRecord, *, max_points: int = 400) -> dict[str, Any]:
    main_output = _existing_cp2k_curve_path(
        run,
        (run.live_monitor or {}).get("main_output_path"),
        patterns=[r"\.out$"],
    )
    if main_output is None:
        return {
            "scf_iteration_points": [],
            "latest_scf_energy_points": [],
            "latest_scf_density_change_points": [],
        }
    payload = parse_cp2k_main_out([main_output])
    scf_cycles = list(payload.get("scf_cycles") or [])
    latest_cycle = scf_cycles[-1] if scf_cycles else {}
    latest_rows = list(latest_cycle.get("iteration_rows") or [])
    return {
        "scf_iteration_points": _curve_points_from_series(
            scf_cycles,
            x_key="step_index",
            y_key="iterations_count",
            max_points=max_points,
        ),
        "latest_scf_energy_points": _curve_points_from_series(
            latest_rows,
            x_key="iteration",
            y_key="energy",
            max_points=max_points,
        ),
        "latest_scf_density_change_points": _curve_points_from_series(
            latest_rows,
            x_key="iteration",
            y_key="density_change",
            max_points=max_points,
        ),
        "source_path": str(main_output),
        "source_files": [_live_curve_source_record(main_output)],
    }


def _merge_cp2k_opt_steps_with_aux_tables(
    optimization_steps: list[dict[str, Any]],
    cell_values: dict[str, Any],
    stress_values: dict[str, Any],
) -> list[dict[str, Any]]:
    cell_by_step = {
        _safe_int(row.get("step")): row
        for row in list(cell_values.get("rows") or [])
        if _safe_int(row.get("step")) > 0
    }
    stress_by_step = {
        _safe_int(row.get("step")): row
        for row in list(stress_values.get("rows") or [])
        if _safe_int(row.get("step")) > 0
    }
    merged: list[dict[str, Any]] = []
    for step in optimization_steps:
        payload = dict(step)
        step_number = _safe_int(step.get("step_number"))
        cell_row = cell_by_step.get(step_number) if step_number > 0 else None
        stress_row = stress_by_step.get(step_number) if step_number > 0 else None
        if cell_row:
            payload.setdefault("lattice_a", cell_row.get("a"))
            payload.setdefault("lattice_b", cell_row.get("b"))
            payload.setdefault("lattice_c", cell_row.get("c"))
            payload.setdefault("lattice_alpha", cell_row.get("alpha"))
            payload.setdefault("lattice_beta", cell_row.get("beta"))
            payload.setdefault("lattice_gamma", cell_row.get("gamma"))
            payload.setdefault("volume", cell_row.get("volume"))
        if stress_row:
            payload.setdefault("stress_or_pressure", stress_row.get("stress_norm_or_pressure"))
        merged.append(payload)
    return merged


def _serialize_cp2k_opt_step(step: dict[str, Any]) -> dict[str, Any]:
    convergence: dict[str, Any] = {}
    for key, value_key, limit_key, converged_key in (
        ("max_step", "max_displacement", "max_displacement_limit", "max_displacement_converged"),
        ("rms_step", "rms_displacement", "rms_displacement_limit", "rms_displacement_converged"),
        ("max_grad", "max_gradient", "max_gradient_limit", "max_gradient_converged"),
        ("rms_grad", "rms_gradient", "rms_gradient_limit", "rms_gradient_converged"),
    ):
        if any(step.get(name) is not None for name in (value_key, limit_key, converged_key)):
            convergence[key] = {
                "value": step.get(value_key),
                "limit": step.get(limit_key),
                "converged": step.get(converged_key),
            }
    if any(step.get(name) is not None for name in ("stress_or_pressure", "stress_or_pressure_limit", "stress_or_pressure_converged")):
        convergence["pressure"] = {
            "value": step.get("pressure_deviation_gpa", step.get("stress_or_pressure")),
            "limit": step.get("pressure_tolerance_gpa", step.get("stress_or_pressure_limit")),
            "converged": step.get("stress_or_pressure_converged"),
        }
    flags = [
        item.get("converged")
        for item in convergence.values()
        if isinstance(item, dict) and item.get("converged") is not None
    ]
    return {
        "step_number": _safe_int(step.get("step_number")) or None,
        "opt_method": step.get("opt_method"),
        "total_energy": _safe_float(step.get("total_energy")),
        "energy_change": _safe_float(step.get("energy_change")),
        "energy_decrease": step.get("energy_decrease"),
        "used_time": _safe_float(step.get("used_time") if step.get("used_time") is not None else step.get("wall_time")),
        "convergence": convergence,
        "all_converged": step.get("all_converged") if step.get("all_converged") is not None else (all(bool(item) for item in flags) if flags else None),
        "lattice_a": _safe_float(step.get("lattice_a")),
        "lattice_b": _safe_float(step.get("lattice_b")),
        "lattice_c": _safe_float(step.get("lattice_c")),
        "lattice_alpha": _safe_float(step.get("lattice_alpha")),
        "lattice_beta": _safe_float(step.get("lattice_beta")),
        "lattice_gamma": _safe_float(step.get("lattice_gamma")),
        "volume": _safe_float(step.get("volume")),
    }


def _load_cp2k_geometry_live_curves(run: RunRecord, *, max_points: int = 400) -> dict[str, Any]:
    main_output = _existing_cp2k_curve_path(
        run,
        (run.live_monitor or {}).get("main_output_path"),
        patterns=[r"\.out$"],
    )
    force_path = _existing_cp2k_curve_path(
        run,
        (run.live_monitor or {}).get("force_path"),
        patterns=[r"-forces\.xyz$"],
    )
    cell_path = _existing_cp2k_curve_path(
        run,
        (run.live_monitor or {}).get("cell_path"),
        patterns=[r"-cell\.dat$"],
    )
    stress_path = _existing_cp2k_curve_path(
        run,
        (run.live_monitor or {}).get("stress_path"),
        patterns=[r"-stress\.dat$"],
    )
    main_values = parse_cp2k_main_out([main_output]) if main_output is not None else {}
    cell_values = parse_cp2k_cell_table([cell_path]) if cell_path is not None else {}
    stress_values = parse_cp2k_stress_table([stress_path]) if stress_path is not None else {}
    optimization_steps = _merge_cp2k_opt_steps_with_aux_tables(
        list(main_values.get("optimization_steps") or []),
        cell_values,
        stress_values,
    )
    opt_steps = [_serialize_cp2k_opt_step(step) for step in optimization_steps]
    scf_cycles = list(main_values.get("scf_cycles") or [])
    latest_cycle_rows = list((scf_cycles[-1] if scf_cycles else {}).get("iteration_rows") or [])
    source_paths = [
        path
        for path in (main_output, force_path, cell_path, stress_path)
        if path is not None and path.exists()
    ]
    payload = {
        "opt_steps": opt_steps,
        "latest_step": _safe_int(opt_steps[-1].get("step_number")) if opt_steps else None,
        "all_converged": opt_steps[-1].get("all_converged") if opt_steps else None,
        "energy_points": _curve_points_from_series(
            optimization_steps,
            x_key="step_number",
            y_key="total_energy",
            max_points=max_points,
        ),
        "max_displacement_points": _curve_points_from_series(
            optimization_steps,
            x_key="step_number",
            y_key="max_displacement",
            max_points=max_points,
        ),
        "rms_displacement_points": _curve_points_from_series(
            optimization_steps,
            x_key="step_number",
            y_key="rms_displacement",
            max_points=max_points,
        ),
        "max_gradient_points": _curve_points_from_series(
            optimization_steps,
            x_key="step_number",
            y_key="max_gradient",
            max_points=max_points,
        ),
        "rms_gradient_points": _curve_points_from_series(
            optimization_steps,
            x_key="step_number",
            y_key="rms_gradient",
            max_points=max_points,
        ),
        "volume_points": _curve_points_from_series(
            optimization_steps,
            x_key="step_number",
            y_key="volume",
            max_points=max_points,
        ),
        "stress_or_pressure_points": _curve_points_from_series(
            optimization_steps,
            x_key="step_number",
            y_key="stress_or_pressure",
            max_points=max_points,
        ),
        "scf_iteration_points": _curve_points_from_series(
            scf_cycles,
            x_key="step_index",
            y_key="iterations_count",
            max_points=max_points,
        ),
        "latest_scf_energy_points": _curve_points_from_series(
            latest_cycle_rows,
            x_key="iteration",
            y_key="energy",
            max_points=max_points,
        ),
        "latest_scf_density_change_points": _curve_points_from_series(
            latest_cycle_rows,
            x_key="iteration",
            y_key="density_change",
            max_points=max_points,
        ),
    }
    if source_paths:
        payload["source_path"] = str(source_paths[0])
        payload["source_files"] = [_live_curve_source_record(path) for path in source_paths]
    return payload


def _parse_cp2k_output_step(text: str) -> int | None:
    patterns = [
        r"^\s*OPT\|\s+Step number\s+(\d+)\b",
        r"^\s*STEP NUMBER\s+(\d+)\b",
        r"^\s*MD\|\s+Step number\s+(\d+)\b",
        r"^\s*STEP NO\.\s+(\d+)\b",
        r"^\s*Informations at step\s+(\d+)\b",
    ]
    matches: list[int] = []
    for pattern in patterns:
        matches.extend(int(item) for item in re.findall(pattern, text, flags=re.IGNORECASE | re.MULTILINE))
    return max(matches) if matches else None


def _count_recent_scf_warnings(text: str, window_steps: int) -> int:
    if not text:
        return 0
    markers = _find_cp2k_step_markers(text)
    if markers:
        blocks: list[str] = []
        for index, (_, start) in enumerate(markers):
            end = markers[index + 1][1] if index + 1 < len(markers) else len(text)
            blocks.append(text[start:end])
        return sum(block.count("SCF run NOT converged") for block in blocks[-window_steps:])
    tail = "\n".join(text.splitlines()[-4000:])
    return tail.count("SCF run NOT converged")


def _find_cp2k_step_markers(text: str) -> list[tuple[int, int]]:
    patterns = [
        r"^\s*STEP NUMBER\s+(\d+)\b",
        r"^\s*MD\|\s+Step number\s+(\d+)\b",
        r"^\s*STEP NO\.\s+(\d+)\b",
        r"^\s*Informations at step\s+(\d+)\b",
    ]
    found: dict[int, tuple[int, int]] = {}
    for pattern in patterns:
        for match in re.finditer(pattern, text, flags=re.IGNORECASE | re.MULTILINE):
            found[match.start()] = (int(match.group(1)), match.start())
    return [found[key] for key in sorted(found)]


def _collect_fatal_messages(paths: list[Path], fatal_patterns: list[str]) -> list[str]:
    reasons: list[str] = []
    seen = set()
    for path in paths:
        text = path.read_text(encoding="utf-8", errors="replace")
        lowered = text.lower()
        for pattern in fatal_patterns:
            needle = str(pattern).strip().lower()
            if not needle or needle not in lowered:
                continue
            message = _fatal_pattern_reason(needle)
            if message not in seen:
                reasons.append(message)
                seen.add(message)
    return reasons


def _parse_cp2k_output_monitor_context(text: str) -> dict[str, Any]:
    ensemble_raw = _find_first_match(text, r"^\s*MD_PAR\|\s+Ensemble type\s+([A-Za-z0-9_]+)\s*$")
    ensemble = "unknown"
    if ensemble_raw:
        upper = ensemble_raw.strip().upper()
        if "NPT" in upper:
            ensemble = "npt"
        elif "NVT" in upper:
            ensemble = "nvt"
        elif "NVE" in upper:
            ensemble = "nve"
    temperature_target_k = _safe_float(
        _find_first_match(text, r"^\s*MD_PAR\|\s+Temperature\s+\[K\]\s+([+-]?\d+(?:\.\d+)?)\s*$")
    )
    timestep_fs = _safe_float(
        _find_first_match(text, r"^\s*MD_PAR\|\s+(?:Time step|Timestep)\s+\[fs\]\s+([+-]?\d+(?:\.\d+)?)\s*$")
    )
    return {
        "run_type": "MD" if ensemble != "unknown" else "",
        "ensemble": ensemble,
        "temperature_target_k": temperature_target_k,
        "timestep_fs": timestep_fs,
    }


def _fatal_pattern_reason(pattern: str) -> str:
    if "shared librar" in pattern:
        return "CP2K binary failed to load required shared libraries."
    if "mpi" in pattern:
        return "MPI runtime reported a fatal error."
    if "slurm" in pattern or "pbs" in pattern or "scheduler" in pattern:
        return "Scheduler output reports a fatal job failure."
    if "abort" in pattern:
        return "CP2K reported an abort."
    return f"Matched fatal pattern: {pattern}"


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


def _estimate_program_eta_values(
    target_steps: Any,
    current_step: Any,
    program_step_seconds: Any,
    *,
    ppn: int,
    fallback_step_seconds: float | None = None,
) -> dict[str, float | None]:
    total = _safe_int(target_steps)
    current = _safe_int(current_step)
    step_seconds = _safe_float(program_step_seconds)
    if step_seconds is None or step_seconds <= 0:
        step_seconds = fallback_step_seconds
    if step_seconds is None or step_seconds <= 0 or total <= 0:
        return {
            "estimated_remaining_seconds": None,
            "estimated_total_runtime_seconds": None,
            "estimated_core_hours": None,
        }
    estimated_total_runtime_seconds = step_seconds * total
    estimated_remaining_seconds = max(total - max(current, 0), 0) * step_seconds
    estimated_core_hours = estimated_total_runtime_seconds * ppn / 3600.0 if ppn > 0 else None
    return {
        "estimated_remaining_seconds": estimated_remaining_seconds,
        "estimated_total_runtime_seconds": estimated_total_runtime_seconds,
        "estimated_core_hours": estimated_core_hours,
    }


def _why_item(
    title: str,
    *,
    measured: str | None = None,
    thresholds: str | None = None,
    detail: str | None = None,
    suggestion: str | None = None,
    status: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {"title": title}
    if measured:
        payload["measured"] = measured
    if thresholds:
        payload["thresholds"] = thresholds
    if detail:
        payload["detail"] = detail
    if suggestion:
        payload["suggestion"] = suggestion
    if status:
        payload["status"] = status
    return payload


def _priority_suggestion(*steps: str | None) -> str | None:
    lines = [f"Priority {index}: {text}" for index, text in enumerate((step for step in steps if step), start=1)]
    return "\n".join(lines) if lines else None


def _format_non_aimd_scf_pattern(mode: str | None) -> str:
    value = str(mode or "").strip()
    labels = {
        "monotonic": "monotonic decay",
        "monotonic_slow": "slow monotonic decay",
        "oscillatory_converged": "oscillatory but converged",
        "oscillatory_unconverged": "oscillatory and not converged",
        "oscillatory_in_progress": "oscillatory (current cycle still running)",
        "flat": "flat / no clear descent",
    }
    return labels.get(value, value or "-")


def _non_aimd_scf_pattern_detail(task_id: str, last_scf_status: str) -> str:
    is_optimization = task_id.startswith("geo_opt_") or task_id.startswith("cell_opt_")
    if is_optimization and last_scf_status == "running":
        return "For GEO_OPT/CELL_OPT this is the electronic solve for the current optimization step, not a final non-convergence verdict."
    if is_optimization:
        return "For GEO_OPT/CELL_OPT this is the electronic-side early warning behind the current structural path."
    return "This is the shared electronic early-warning signal across single-point, optimization, band, and DOS tasks."


_NON_AIMD_DIAGNOSTIC_REGISTRY: dict[str, dict[str, str]] = {
    "scf_method_conflict": {"title": "SCF Method Conflict", "section": "scf"},
    "ot_normal": {"title": "OT Normal", "section": "scf"},
    "ot_slow": {"title": "OT Slow Convergence", "section": "scf"},
    "ot_energy_rise": {"title": "OT Energy Rise", "section": "scf"},
    "ot_density_stagnation": {"title": "OT Density Stagnation", "section": "scf"},
    "ot_density_oscillation": {"title": "OT Density Oscillation", "section": "scf"},
    "outer_scf_frequent": {"title": "OUTER_SCF Activity", "section": "scf"},
    "outer_scf_not_converged": {"title": "OUTER_SCF Failure", "section": "scf"},
    "diag_direct_converged": {"title": "DIAG Direct Convergence", "section": "scf"},
    "diag_oscillatory_converging": {"title": "DIAG Oscillatory Convergence", "section": "scf"},
    "diag_oscillatory_diverging": {"title": "DIAG Oscillation Growth", "section": "scf"},
    "diag_slow": {"title": "DIAG Slow Convergence", "section": "scf"},
    "diag_charge_sloshing": {"title": "Charge Sloshing", "section": "scf"},
    "diag_not_converged": {"title": "DIAG Not Converged", "section": "scf"},
    "smearing_missing": {"title": "SMEARING Setup", "section": "scf"},
    "smearing_temp_low": {"title": "SMEARING Temperature", "section": "scf"},
    "smearing_temp_high": {"title": "SMEARING Temperature", "section": "scf"},
    "smearing_temp_extreme": {"title": "SMEARING Temperature", "section": "scf"},
    "added_mos_low": {"title": "ADDED_MOS Buffer", "section": "scf"},
    "added_mos_high": {"title": "ADDED_MOS Buffer", "section": "scf"},
    "method_switch_to_diag": {"title": "Method Suitability", "section": "scf"},
    "method_switch_to_ot": {"title": "Method Suitability", "section": "scf"},
    "geo_success": {"title": "Optimization Converged", "section": "geometry"},
    "geo_only_max_gradient": {"title": "Optimization Not Converged", "section": "geometry"},
    "geo_only_max_displacement": {"title": "Optimization Not Converged", "section": "geometry"},
    "geo_all_unconverged": {"title": "Optimization Not Converged", "section": "geometry"},
    "geo_energy_oscillation_scf": {"title": "Energy Oscillation", "section": "geometry"},
    "geo_energy_oscillation_step": {"title": "Energy Oscillation", "section": "geometry"},
    "geo_energy_spike_scf": {"title": "Energy Spike", "section": "geometry"},
    "geo_energy_spike_step": {"title": "Energy Spike", "section": "geometry"},
    "geo_energy_slowdown": {"title": "Convergence Stall", "section": "geometry"},
    "geo_too_many_steps": {"title": "Too Many Ionic Steps", "section": "geometry"},
    "geo_stall_or_diverge": {"title": "Convergence Stall", "section": "geometry"},
    "cell_pulay_risk": {"title": "Pulay Stress Risk", "section": "cell"},
    "cell_volume_trend": {"title": "Volume Trend", "section": "cell"},
    "cell_symmetry_drift": {"title": "Symmetry Drift", "section": "cell"},
}


def _non_aimd_diag_entry(
    diag_id: str,
    *,
    status: str,
    summary: str,
    evidence: str | None = None,
    conclusion: str | None = None,
    suggestion: str | None = None,
) -> dict[str, Any]:
    meta = _NON_AIMD_DIAGNOSTIC_REGISTRY.get(diag_id, {})
    return {
        "id": diag_id,
        "title": meta.get("title") or diag_id,
        "section": meta.get("section") or "other",
        "status": status,
        "summary": summary,
        "evidence": evidence,
        "conclusion": conclusion,
        "suggestion": suggestion,
    }


def _build_non_aimd_diagnostics(entries: list[dict[str, Any]]) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for entry in entries:
        section = str(entry.get("section") or "other")
        grouped.setdefault(section, []).append(dict(entry))
    return {
        "registry": [
            {"id": key, "title": value["title"], "section": value["section"]}
            for key, value in _NON_AIMD_DIAGNOSTIC_REGISTRY.items()
        ],
        "entries": entries,
        "sections": grouped,
    }


def _non_aimd_diagnostic_id_for_why_item(
    title: str,
    *,
    scf_method: str | None,
    scf_diag_mode: str | None,
    unconverged_metrics: list[str] | None = None,
    energy_pattern: str | None = None,
) -> str | None:
    if title == "SCF Method Conflict":
        return "scf_method_conflict"
    if title == "SCF Not Converged":
        if scf_diag_mode in {
            "ot_energy_rise",
            "ot_density_oscillation",
            "ot_density_stagnation",
            "diag_charge_sloshing",
            "diag_oscillatory_diverging",
            "diag_not_converged",
        }:
            return scf_diag_mode
        if scf_method == "ot":
            return "ot_not_converged"
        if scf_method == "diag":
            return "diag_not_converged"
        return "diag_not_converged"
    if title == "OT Energy Rise":
        return "ot_energy_rise"
    if title == "OT Density Oscillation":
        return "ot_density_oscillation"
    if title == "OT Density Stagnation":
        return "ot_density_stagnation"
    if title == "OT Slow Convergence":
        return "ot_slow"
    if title == "Charge Sloshing":
        return "diag_charge_sloshing"
    if title == "DIAG Oscillation Growth":
        return "diag_oscillatory_diverging"
    if title == "DIAG Oscillatory Convergence":
        return "diag_oscillatory_converging"
    if title == "DIAG Slow Convergence":
        return "diag_slow"
    if title == "SMEARING Setup":
        return "smearing_missing"
    if title == "SMEARING Temperature":
        return "smearing_temp_high"
    if title == "ADDED_MOS Buffer":
        return "added_mos_low"
    if title == "OUTER_SCF Activity":
        return "outer_scf_frequent"
    if title == "Late SCF Re-Hardening":
        return "outer_scf_frequent"
    if title == "Optimization Not Converged":
        metrics = set(unconverged_metrics or [])
        if metrics == {"max_gradient"}:
            return "geo_only_max_gradient"
        if metrics == {"max_displacement"}:
            return "geo_only_max_displacement"
        return "geo_all_unconverged"
    if title == "Energy Oscillation":
        if scf_diag_mode in {"ot_energy_rise", "ot_density_oscillation", "ot_density_stagnation", "diag_charge_sloshing", "diag_oscillatory_diverging"}:
            return "geo_energy_oscillation_scf"
        return "geo_energy_oscillation_step"
    if title == "Energy Spike":
        if scf_diag_mode in {"ot_energy_rise", "ot_density_oscillation", "ot_density_stagnation", "diag_charge_sloshing", "diag_oscillatory_diverging"}:
            return "geo_energy_spike_scf"
        return "geo_energy_spike_step"
    if title == "Convergence Stall":
        return "geo_energy_slowdown" if energy_pattern == "slowdown" else "geo_stall_or_diverge"
    if title == "Too Many Ionic Steps":
        return "geo_too_many_steps"
    if title == "Pulay Stress Risk":
        return "cell_pulay_risk"
    if title == "Volume Trend":
        return "cell_volume_trend"
    if title == "Symmetry Drift":
        return "cell_symmetry_drift"
    return None


def _sort_aimd_why_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    order = {
        "SCF Not Converged": 0,
        "Inner SCF hit MAX_SCF": 1,
        "SCF Iterations": 2,
        "OUTER_SCF Activity": 3,
        "Walltime Outlier": 4,
        "Walltime Trend": 5,
        "Step Duration": 6,
        "Minimum Distance": 6,
        "Single-Step Displacement": 7,
        "Potential Energy Spike": 8,
        "NVE Energy Drift": 9,
        "Conserved Quantity Drift": 10,
        "Temperature Mean": 11,
        "Temperature Fluctuation": 12,
        "Temperature Drift": 13,
        "Temperature Spike": 14,
        "Pressure Block Average": 15,
        "Volume Drift": 16,
        "Volume Spike": 17,
        "Lattice Distortion": 18,
        "Potential Relaxation": 19,
        "Energy Drift": 20,
        "Program ETA": 30,
    }
    severity = {"warning": 0, "watch": 1, "healthy": 2}
    return sorted(
        items,
        key=lambda item: (
            order.get(str(item.get("title") or ""), 100),
            severity.get(str(item.get("status") or "healthy"), 3),
            str(item.get("title") or ""),
        ),
    )


def evaluate_cp2k_aimd_health(
    live_monitor: dict[str, Any],
    recent_steps: list[RunStepMetric],
    output_snapshot: dict[str, Any],
    rules: dict[str, Any],
    *,
    now_iso: str,
) -> dict[str, Any]:
    polling = rules.get("polling", {})
    progress_rules = rules.get("progress", {})
    physics = rules.get("physics", {})
    cost = rules.get("cost", {})
    live = _normalize_live_monitor(live_monitor)
    diagnostics = dict(output_snapshot.get("diagnostics") or {})
    temperature_diag = dict(diagnostics.get("temperature") or {})
    energy_diag = dict(diagnostics.get("energy") or {})
    walltime_diag = dict(diagnostics.get("walltime") or {})
    scf_diag = dict(diagnostics.get("scf") or {})
    pressure_diag = dict(diagnostics.get("pressure") or {})
    cell_diag = dict(diagnostics.get("cell") or {})
    trajectory_diag = dict(diagnostics.get("trajectory") or {})

    current_step = _safe_int(output_snapshot.get("current_step") or live.get("current_step"))
    average_step_duration = _safe_float(live.get("average_step_duration_seconds"))
    last_step_duration = _safe_float(live.get("last_step_duration_seconds"))
    target_steps = _safe_int(live.get("target_steps"))
    timestep_fs = _safe_float(live.get("timestep_fs"))
    thermo_timecon_fs = _safe_float(live.get("thermo_timecon_fs"))
    baro_timecon_fs = _safe_float(live.get("baro_timecon_fs"))
    max_scf = _safe_int(live.get("max_scf"))
    ppn = max(0, _safe_int(output_snapshot.get("ppn")))
    eta = _estimate_program_eta_values(
        target_steps,
        current_step,
        _coalesce_present(
            output_snapshot.get("cpu_time_per_step_median_recent"),
            output_snapshot.get("cpu_time_per_step"),
            live.get("cpu_time_per_step_median_recent"),
            live.get("cpu_time_per_step"),
        ),
        ppn=ppn,
        fallback_step_seconds=average_step_duration,
    )
    estimated_remaining_seconds = eta["estimated_remaining_seconds"]
    estimated_total_runtime_seconds = eta["estimated_total_runtime_seconds"]
    estimated_core_hours = eta["estimated_core_hours"]

    reasons: list[str] = []
    issue_levels: list[str] = []
    issue_categories: set[str] = set()
    why_items: list[dict[str, Any]] = []
    signal_levels: dict[str, str] = {}

    def mark_signal(name: str, level: str) -> None:
        ranking = {"healthy": 0, "watch": 1, "warning": 2}
        current = signal_levels.get(name, "healthy")
        if ranking.get(level, 0) >= ranking.get(current, 0):
            signal_levels[name] = level

    def add_issue(level: str, reason: str, *, category: str) -> None:
        if reason in reasons:
            return
        reasons.append(reason)
        issue_levels.append(level)
        issue_categories.add(category)

    scheduler_state = str(output_snapshot.get("scheduler_state") or live.get("scheduler_state") or "").lower()
    scheduler_detail = str(output_snapshot.get("scheduler_detail") or "").strip()
    if scheduler_state == "failed":
        add_issue("warning", scheduler_detail or "Scheduler reported a fatal job failure.", category="output")
        decision = "failed"
    else:
        decision = "healthy"

    fatal_reasons = [str(item) for item in output_snapshot.get("fatal_reasons", []) if str(item).strip()]
    if fatal_reasons:
        for reason in fatal_reasons:
            add_issue("warning", reason, category="output")
        decision = "failed"

    running_started_at = str(live.get("running_started_at") or now_iso)
    has_parseable_output = bool(output_snapshot.get("has_parseable_output"))
    if decision != "failed" and current_step > 0:
        stalled_threshold = max(
            _safe_float(polling.get("stalled_min_seconds")) or 0.0,
            (average_step_duration or 0.0) * (_safe_float(polling.get("stalled_vs_avg_step_multiplier")) or 0.0),
        )
        last_progress_at = live.get("last_progress_at")
        if last_progress_at and stalled_threshold > 0:
            elapsed_since_last_progress = (_parse_timestamp(now_iso) - _parse_timestamp(str(last_progress_at))).total_seconds()
            if elapsed_since_last_progress > stalled_threshold:
                add_issue("warning", "No new ionic step has been observed for longer than the stall threshold.", category="output")
                decision = "stalled"

    if decision == "healthy" and current_step <= 0:
        no_output_elapsed = (_parse_timestamp(now_iso) - _parse_timestamp(running_started_at)).total_seconds()
        no_output_grace = _safe_float(polling.get("no_output_grace_seconds")) or 0.0
        if no_output_elapsed > no_output_grace:
            message = (
                "Live output files exist but no ionic step has been parsed within the output grace window."
                if has_parseable_output
                else "Scheduler is running but no parseable AIMD output has appeared within the output grace window."
            )
            add_issue("warning", message, category="output")
            decision = "warning"
        else:
            message = (
                "Live output files exist but no ionic step has been parsed yet."
                if has_parseable_output
                else "Scheduler is running but no parseable AIMD output has appeared yet."
            )
            reasons.append(message)
            decision = "no_output_yet"

    if decision == "healthy":
        warn_ratio = _safe_float(progress_rules.get("step_slow_warn_ratio")) or 0.0
        severe_ratio = _safe_float(progress_rules.get("step_slow_severe_ratio")) or 0.0
        if (
            last_step_duration is not None
            and average_step_duration is not None
            and average_step_duration > 0
            and last_step_duration > 0
        ):
            ratio = last_step_duration / average_step_duration
            why_items.append(
                _why_item(
                    "Step Duration",
                    measured=f"{ratio:.2f}x recent average",
                    thresholds=(
                        f"watch >= {warn_ratio:.2f}x"
                        + (f" · severe >= {severe_ratio:.2f}x" if severe_ratio > 0 else "")
                    ),
                    detail=f"latest {last_step_duration:.1f} s vs recent average {average_step_duration:.1f} s",
                    suggestion=_priority_suggestion(
                        (
                            f"Reduce TIMESTEP_FS {timestep_fs:.2f} -> {max(timestep_fs / 2.0, 0.1):.2f} fs."
                            if timestep_fs is not None and timestep_fs > 0.1
                            else None
                        ),
                        (
                            f"Increase MAX_SCF {max_scf} -> {max(max_scf + 40, 120)}."
                            if max_scf > 0
                            else None
                        ),
                        "If slow steps keep appearing, inspect SCF and trajectory together before continuing.",
                    ),
                    status="warning" if severe_ratio > 0 and ratio >= severe_ratio else ("watch" if warn_ratio > 0 and ratio >= warn_ratio else "healthy"),
                )
            )
            if severe_ratio > 0 and ratio >= severe_ratio:
                add_issue("warning", "The latest ionic step is much slower than the recent average.", category="progress")
            elif warn_ratio > 0 and ratio >= warn_ratio:
                add_issue("watch", "The latest ionic step is slower than the recent average.", category="progress")

        ensemble = str(live.get("ensemble") or diagnostics.get("ensemble") or "unknown").lower()
        temperature_target_k = _safe_float(live.get("temperature_target_k"))
        temperature_current_k = _safe_float(output_snapshot.get("temperature_current_k"))
        temperature_reference_k = _safe_float(temperature_diag.get("reference_k"))
        temperature_sigma_k = _safe_float(temperature_diag.get("theoretical_sigma_k"))
        temperature_average_delta_k = _safe_float(temperature_diag.get("average_delta_k"))
        temperature_std_k = _safe_float(temperature_diag.get("std_k"))
        temperature_drift_k_per_ps = _safe_float(temperature_diag.get("drift_k_per_ps"))
        temperature_spike_k = _safe_float(temperature_diag.get("spike_k"))
        temperature_spike_step = _safe_int(temperature_diag.get("spike_step"))
        temperature_watch_limit = (_safe_float(physics.get("temperature_watch_sigma_multiplier")) or 2.0) * (temperature_sigma_k or 0.0)
        temperature_warning_limit = (_safe_float(physics.get("temperature_warning_sigma_multiplier")) or 3.0) * (temperature_sigma_k or 0.0)
        temperature_fluctuation_watch = (_safe_float(physics.get("temperature_fluctuation_watch_multiplier")) or 2.0) * (temperature_sigma_k or 0.0)
        temperature_fluctuation_warning = (_safe_float(physics.get("temperature_fluctuation_warning_multiplier")) or 3.0) * (temperature_sigma_k or 0.0)
        temperature_spike_watch = (_safe_float(physics.get("temperature_spike_watch_sigma_multiplier")) or 6.0) * (temperature_sigma_k or 0.0)
        temperature_spike_warning = (_safe_float(physics.get("temperature_spike_warning_sigma_multiplier")) or 10.0) * (temperature_sigma_k or 0.0)
        temperature_mean_status = "healthy"
        if ensemble in {"nvt", "npt"} and temperature_average_delta_k is not None and temperature_sigma_k not in {None, 0.0}:
            if temperature_average_delta_k >= temperature_warning_limit > 0:
                temperature_mean_status = "warning"
            elif temperature_average_delta_k >= temperature_watch_limit > 0:
                temperature_mean_status = "watch"
            mark_signal("temperature_mean", temperature_mean_status)
            if temperature_mean_status != "healthy":
                why_items.append(
                    _why_item(
                        "Temperature Mean",
                        measured=f"{temperature_current_k:.1f} K current; production mean delta {temperature_average_delta_k:.1f} K",
                        thresholds=f"watch >= {temperature_watch_limit:.1f} K · severe >= {temperature_warning_limit:.1f} K",
                        detail="Compared against the target temperature using the theoretical sigma from 3N kinetic degrees of freedom.",
                        suggestion=_priority_suggestion(
                            (
                                f"Set THERMO_TIMECON_FS {thermo_timecon_fs:.1f} -> {max(thermo_timecon_fs / 2.0, 20.0):.1f} fs and rerun."
                                if thermo_timecon_fs is not None
                                else "Retune the thermostat coupling."
                            ),
                            (
                                f"Reduce TIMESTEP_FS {timestep_fs:.2f} -> {max((timestep_fs or 0.5) / 2.0, 0.1):.2f} fs."
                                if timestep_fs is not None
                                else None
                            ),
                            "If the offset persists, inspect SCF and walltime at the same time before trusting production statistics.",
                        ),
                        status=temperature_mean_status,
                    )
                )
        temperature_fluctuation_status = "healthy"
        if temperature_std_k is not None and temperature_sigma_k not in {None, 0.0} and temperature_reference_k is not None:
            if temperature_std_k >= temperature_fluctuation_warning > 0:
                temperature_fluctuation_status = "warning"
            elif temperature_std_k >= temperature_fluctuation_watch > 0:
                temperature_fluctuation_status = "watch"
            mark_signal("temperature_fluctuation", temperature_fluctuation_status)
            if temperature_fluctuation_status != "healthy":
                why_items.append(
                    _why_item(
                        "Temperature Fluctuation",
                        measured=f"observed sigma {temperature_std_k:.1f} K around {temperature_reference_k:.1f} K",
                        thresholds=f"watch >= {temperature_fluctuation_watch:.1f} K · severe >= {temperature_fluctuation_warning:.1f} K",
                        detail="Production-window fluctuations are compared against the canonical 3N result.",
                        suggestion=_priority_suggestion(
                            (
                                f"Reduce TIMESTEP_FS {timestep_fs:.2f} -> {max((timestep_fs or 0.5) / 2.0, 0.1):.2f} fs."
                                if timestep_fs is not None
                                else "Reduce the MD time step."
                            ),
                            "Check whether SCF iterations, inner MAX_SCF hits, or walltime are also rising.",
                        ),
                        status=temperature_fluctuation_status,
                    )
                )
        temperature_drift_status = "healthy"
        if temperature_drift_k_per_ps is not None and ensemble in {"nvt", "npt"}:
            if abs(temperature_drift_k_per_ps) >= (_safe_float(physics.get("temperature_drift_warning_k_per_ps")) or 10.0):
                temperature_drift_status = "warning"
            elif abs(temperature_drift_k_per_ps) >= (_safe_float(physics.get("temperature_drift_watch_k_per_ps")) or 5.0):
                temperature_drift_status = "watch"
            mark_signal("temperature_drift", temperature_drift_status)
            if temperature_drift_status != "healthy":
                why_items.append(
                    _why_item(
                        "Temperature Drift",
                        measured=f"{temperature_drift_k_per_ps:.2f} K/ps",
                        thresholds=(
                            f"watch >= {_safe_float(physics.get('temperature_drift_watch_k_per_ps')) or 5.0:.2f} K/ps"
                            f" · severe >= {_safe_float(physics.get('temperature_drift_warning_k_per_ps')) or 10.0:.2f} K/ps"
                        ),
                        detail="A non-zero production-stage slope suggests the run is not yet stationary.",
                        suggestion=_priority_suggestion(
                            (
                                f"Reduce THERMO_TIMECON_FS {thermo_timecon_fs:.1f} fs."
                                if thermo_timecon_fs is not None
                                else "Retune the thermostat coupling."
                            ),
                            "Extend equilibration before collecting statistics.",
                            (
                                f"If drift remains, reduce TIMESTEP_FS {timestep_fs:.2f} -> {max((timestep_fs or 0.5) / 2.0, 0.1):.2f} fs."
                                if timestep_fs is not None
                                else None
                            ),
                        ),
                        status=temperature_drift_status,
                    )
                )
        temperature_spike_status = "healthy"
        if temperature_spike_k is not None and temperature_sigma_k not in {None, 0.0}:
            if temperature_spike_k >= temperature_spike_warning > 0:
                temperature_spike_status = "warning"
            elif temperature_spike_k >= temperature_spike_watch > 0:
                temperature_spike_status = "watch"
            mark_signal("temperature_spike", temperature_spike_status)
            if temperature_spike_status != "healthy":
                why_items.append(
                    _why_item(
                        "Temperature Spike",
                        measured=f"max ΔT {temperature_spike_k:.1f} K at step {temperature_spike_step or '-'}",
                        thresholds=f"watch >= {temperature_spike_watch:.1f} K · severe >= {temperature_spike_warning:.1f} K",
                        detail="Single-step temperature jumps usually follow a bad force evaluation.",
                        suggestion=_priority_suggestion(
                            "Check the matching MD step in the CP2K main output first.",
                            "Inspect whether the same step also shows a potential-energy spike or abnormal displacement.",
                            (
                                f"If spikes persist, reduce TIMESTEP_FS {timestep_fs:.2f} -> {max((timestep_fs or 0.5) / 2.0, 0.1):.2f} fs."
                                if timestep_fs is not None
                                else "If spikes persist, reduce the MD time step."
                            ),
                        ),
                        status=temperature_spike_status,
                    )
                )

        scf_warn_count = _safe_int(output_snapshot.get("scf_warning_count_warn_window"))
        scf_severe_count = _safe_int(output_snapshot.get("scf_warning_count_severe_window"))
        scf_warn_threshold = _safe_int(physics.get("scf_warn_count_threshold"))
        scf_severe_threshold = _safe_int(physics.get("scf_severe_count_threshold"))
        scf_not_converged_count = _safe_int(scf_diag.get("not_converged_count"))
        inner_max_hit_count = _safe_int(scf_diag.get("inner_max_hit_count"))
        inner_max_hit_steps = [int(item) for item in scf_diag.get("inner_max_hit_steps") or []]
        inner_max_hit_fraction = _safe_float(scf_diag.get("inner_max_hit_fraction"))
        scf_outlier_steps = [int(item) for item in scf_diag.get("iteration_outlier_steps") or []]
        scf_iteration_trend = _safe_float(scf_diag.get("iteration_trend_per_step"))
        scf_iteration_mean = _safe_float(scf_diag.get("iteration_mean"))
        scf_iteration_std = _safe_float(scf_diag.get("iteration_std"))
        outer_scf_fraction = _safe_float(scf_diag.get("outer_scf_fraction"))
        if scf_not_converged_count > 0:
            mark_signal("scf_not_converged", "warning")
            why_items.append(
                _why_item(
                    "SCF Not Converged",
                    measured=f"{scf_not_converged_count} unconverged MD step(s)",
                    thresholds="any occurrence is severe",
                    detail="Once an AIMD step fails SCF, the forces from that step are no longer trustworthy.",
                    suggestion=_priority_suggestion(
                        "Inspect the offending structure and the matching MD step first.",
                        "Tighten OT / PRECONDITIONER settings.",
                        (
                            f"Reduce TIMESTEP_FS {timestep_fs:.2f} -> {max((timestep_fs or 0.5) / 2.0, 0.1):.2f} fs before retrying."
                            if timestep_fs is not None
                            else "Reduce the MD time step before retrying."
                        ),
                    ),
                    status="warning",
                )
            )
        inner_max_hit_status = "healthy"
        if inner_max_hit_fraction is not None:
            if inner_max_hit_fraction >= (_safe_float(physics.get("inner_scf_max_hit_warning_fraction")) or 0.2):
                inner_max_hit_status = "warning"
            elif inner_max_hit_fraction >= (_safe_float(physics.get("inner_scf_max_hit_watch_fraction")) or 0.05):
                inner_max_hit_status = "watch"
        elif inner_max_hit_count > 0:
            inner_max_hit_status = "watch"
        mark_signal("inner_scf_max_hit", inner_max_hit_status)
        if inner_max_hit_status != "healthy":
            why_items.append(
                _why_item(
                    "Inner SCF hit MAX_SCF",
                    measured=(
                        f"{inner_max_hit_count} MD step(s)"
                        + (f" · steps {', '.join(str(item) for item in inner_max_hit_steps[:6])}" if inner_max_hit_steps else "")
                    ),
                    thresholds=(
                        f"watch >= {((_safe_float(physics.get('inner_scf_max_hit_watch_fraction')) or 0.05) * 100.0):.1f}%"
                        f" · severe >= {((_safe_float(physics.get('inner_scf_max_hit_warning_fraction')) or 0.2) * 100.0):.1f}%"
                    ),
                    detail="The inner SCF loop reached MAX_SCF and had to fall back to OUTER_SCF recovery. This is not a hard failure by itself, but it is a strong early warning.",
                    suggestion=_priority_suggestion(
                        (
                            f"Increase MAX_SCF {max_scf} -> {max(max_scf + 40, 120)}."
                            if max_scf > 0
                            else "Increase MAX_SCF."
                        ),
                        "Check whether the same steps also show walltime growth or trajectory degradation.",
                        "If inner-loop MAX_SCF hits remain frequent, retune OT / PRECONDITIONER.",
                    ),
                    status=inner_max_hit_status,
                )
            )
        scf_iteration_status = "healthy"
        if scf_outlier_steps:
            scf_iteration_status = "warning"
        elif scf_warn_count >= scf_warn_threshold > 0 or scf_severe_count >= scf_severe_threshold > 0:
            scf_iteration_status = "watch"
        if scf_iteration_trend is not None:
            if scf_iteration_trend >= (_safe_float(physics.get("scf_iteration_trend_warning_per_step")) or 0.2):
                scf_iteration_status = "warning"
            elif scf_iteration_trend >= (_safe_float(physics.get("scf_iteration_trend_watch_per_step")) or 0.05):
                scf_iteration_status = "watch"
        mark_signal("scf_iterations", scf_iteration_status)
        if scf_iteration_status != "healthy":
            why_items.append(
                _why_item(
                    "SCF Iterations",
                    measured=(
                        f"mean {scf_iteration_mean:.1f}, sigma {scf_iteration_std or 0.0:.1f}, "
                        f"trend {scf_iteration_trend or 0.0:.3f} iter/step"
                    ),
                    thresholds="outlier > μ+3σ; positive trend means the solve is getting harder",
                    detail="SCF deterioration is usually the earliest live warning that the ionic trajectory is heading toward bad geometries.",
                    suggestion=_priority_suggestion(
                        (
                            f"Increase MAX_SCF {max_scf} -> {max(max_scf + 40, 120)}."
                            if max_scf > 0
                            else "Tighten the SCF setup."
                        ),
                        (
                            f"Reduce TIMESTEP_FS {timestep_fs:.2f} -> {max((timestep_fs or 0.5) / 2.0, 0.1):.2f} fs."
                            if timestep_fs is not None
                            else "Consider a smaller MD time step."
                        ),
                        "If the trend is still rising, inspect the trajectory before continuing.",
                    ),
                    status=scf_iteration_status,
                )
            )
        outer_scf_status = "healthy"
        if outer_scf_fraction is not None:
            if outer_scf_fraction >= (_safe_float(physics.get("outer_scf_warning_fraction")) or 0.25):
                outer_scf_status = "warning"
            elif outer_scf_fraction >= (_safe_float(physics.get("outer_scf_watch_fraction")) or 0.1):
                outer_scf_status = "watch"
            mark_signal("outer_scf", outer_scf_status)
            if outer_scf_status != "healthy":
                why_items.append(
                    _why_item(
                        "OUTER_SCF Activity",
                        measured=f"{outer_scf_fraction * 100.0:.1f}% of parsed MD steps",
                        thresholds=(
                            f"watch >= {((_safe_float(physics.get('outer_scf_watch_fraction')) or 0.1) * 100.0):.1f}%"
                            f" · severe >= {((_safe_float(physics.get('outer_scf_warning_fraction')) or 0.25) * 100.0):.1f}%"
                        ),
                        detail="Frequent OUTER_SCF use usually means the inner OT configuration is no longer sufficient.",
                        suggestion=_priority_suggestion(
                            "Retune OT / PRECONDITIONER first.",
                            (
                                f"Increase MAX_SCF {max_scf} -> {max(max_scf + 40, 120)}."
                                if max_scf > 0
                                else "Increase MAX_SCF if it is too tight."
                            ),
                            "If OUTER_SCF remains frequent, inspect whether walltime and trajectory are degrading as well.",
                        ),
                        status=outer_scf_status,
                    )
                )

        walltime_mean_s = _safe_float(walltime_diag.get("mean_s"))
        walltime_std_s = _safe_float(walltime_diag.get("std_s"))
        walltime_max_s = _safe_float(walltime_diag.get("max_s"))
        walltime_max_step = _safe_int(walltime_diag.get("max_step"))
        walltime_trend_s_per_step = _safe_float(walltime_diag.get("trend_s_per_step"))
        walltime_outlier_status = "healthy"
        if walltime_max_s is not None and walltime_mean_s is not None and walltime_std_s is not None:
            outlier_limit = walltime_mean_s + (_safe_float(physics.get("walltime_outlier_sigma_multiplier")) or 5.0) * walltime_std_s
            if walltime_max_s > outlier_limit and walltime_std_s > 0:
                walltime_outlier_status = "warning"
                mark_signal("walltime_outlier", walltime_outlier_status)
                why_items.append(
                    _why_item(
                        "Walltime Outlier",
                        measured=f"step {walltime_max_step or '-'} took {walltime_max_s:.2f} s",
                        thresholds=f"severe > μ + {(_safe_float(physics.get('walltime_outlier_sigma_multiplier')) or 5.0):.1f}σ",
                        detail="Walltime spikes usually mirror difficult SCF steps or transient node issues.",
                        suggestion=_priority_suggestion(
                            "Inspect the matching SCF block for that MD step.",
                            "Check the nearby trajectory frames for unusual displacements or short contacts.",
                            "If the same pattern repeats, treat it as an early divergence signal rather than a one-off node hiccup.",
                        ),
                        status=walltime_outlier_status,
                    )
                )
        walltime_trend_status = "healthy"
        if walltime_trend_s_per_step is not None:
            if walltime_trend_s_per_step >= (_safe_float(physics.get("walltime_trend_warning_s_per_step")) or 0.1):
                walltime_trend_status = "warning"
            elif walltime_trend_s_per_step >= (_safe_float(physics.get("walltime_trend_watch_s_per_step")) or 0.05):
                walltime_trend_status = "watch"
            mark_signal("walltime_trend", walltime_trend_status)
            if walltime_trend_status != "healthy":
                why_items.append(
                    _why_item(
                        "Walltime Trend",
                        measured=f"{walltime_trend_s_per_step:.3f} s/step",
                        thresholds=(
                            f"watch >= {_safe_float(physics.get('walltime_trend_watch_s_per_step')) or 0.05:.3f} s/step"
                            f" · severe >= {_safe_float(physics.get('walltime_trend_warning_s_per_step')) or 0.1:.3f} s/step"
                        ),
                        detail="A steadily rising per-step walltime is usually an early divergence signal.",
                        suggestion=_priority_suggestion(
                            "Check whether SCF iterations or inner MAX_SCF hits are rising at the same time.",
                            "Inspect the recent trajectory before the run collapses further.",
                            "If both SCF and walltime trends are rising, stop early rather than waiting for a thermodynamic blow-up.",
                        ),
                        status=walltime_trend_status,
                    )
                )

        potential_sigma_au = _safe_float(energy_diag.get("potential_sigma_au"))
        potential_spike_au = _safe_float(energy_diag.get("potential_spike_au"))
        potential_spike_step = _safe_int(energy_diag.get("potential_spike_step"))
        potential_early_late_delta_au = _safe_float(energy_diag.get("potential_early_late_delta_au"))
        conserved_energy_total_drift_au = _safe_float(energy_diag.get("conserved_energy_total_drift_au"))
        nve_energy_drift_mev_atom_ps = _safe_float(energy_diag.get("nve_energy_drift_mev_atom_ps"))
        potential_spike_status = "healthy"
        if potential_spike_au is not None and potential_sigma_au not in {None, 0.0}:
            potential_spike_watch = (_safe_float(physics.get("potential_spike_watch_sigma_multiplier")) or 6.0) * potential_sigma_au
            potential_spike_warning = (_safe_float(physics.get("potential_spike_warning_sigma_multiplier")) or 10.0) * potential_sigma_au
            if potential_spike_au >= potential_spike_warning > 0:
                potential_spike_status = "warning"
            elif potential_spike_au >= potential_spike_watch > 0:
                potential_spike_status = "watch"
            mark_signal("potential_spike", potential_spike_status)
            if potential_spike_status != "healthy":
                why_items.append(
                    _why_item(
                        "Potential Energy Spike",
                        measured=f"max ΔE_pot {potential_spike_au:.6f} a.u. at step {potential_spike_step or '-'}",
                        thresholds=f"watch >= {potential_spike_watch:.6f} a.u. · severe >= {potential_spike_warning:.6f} a.u.",
                        detail="Large one-step potential jumps usually coincide with unstable structures or bad SCF forces.",
                        suggestion=_priority_suggestion(
                            "Check the same MD step in the main output first.",
                            "Inspect the neighboring structures in the trajectory.",
                            "If the spike lines up with SCF stress or temperature spikes, roll back to the last stable structure before retrying.",
                        ),
                        status=potential_spike_status,
                    )
                )
        conserved_drift_status = "healthy"
        if ensemble == "nve" and nve_energy_drift_mev_atom_ps is not None:
            if nve_energy_drift_mev_atom_ps >= (_safe_float(physics.get("nve_energy_drift_warning_mev_atom_ps")) or 2.0):
                conserved_drift_status = "warning"
            elif nve_energy_drift_mev_atom_ps >= (_safe_float(physics.get("nve_energy_drift_watch_mev_atom_ps")) or 0.5):
                conserved_drift_status = "watch"
            mark_signal("nve_energy_drift", conserved_drift_status)
            if conserved_drift_status != "healthy":
                why_items.append(
                    _why_item(
                        "NVE Energy Drift",
                        measured=f"{nve_energy_drift_mev_atom_ps:.3f} meV/atom/ps",
                        thresholds=(
                            f"watch >= {_safe_float(physics.get('nve_energy_drift_watch_mev_atom_ps')) or 0.5:.3f}"
                            f" · severe >= {_safe_float(physics.get('nve_energy_drift_warning_mev_atom_ps')) or 2.0:.3f}"
                        ),
                        detail="This is the gold-standard NVE quality metric.",
                        suggestion=_priority_suggestion(
                            "Tighten EPS_SCF first.",
                            "Then increase CUTOFF.",
                            (
                                f"If drift remains high, reduce TIMESTEP_FS {timestep_fs:.2f} -> {max((timestep_fs or 0.5) / 2.0, 0.1):.2f} fs."
                                if timestep_fs is not None
                                else "If drift remains high, reduce the MD time step."
                            ),
                        ),
                        status=conserved_drift_status,
                    )
                )
                if temperature_drift_k_per_ps is not None:
                    why_items.append(
                        _why_item(
                            "Temperature Drift",
                            measured=f"{temperature_drift_k_per_ps:.2f} K/ps",
                            thresholds="auxiliary evidence only in NVE",
                            detail="In NVE, temperature drift is shown only as supporting evidence for total-energy drift.",
                            suggestion=_priority_suggestion(
                                "Use the NVE energy-drift metric as the primary criterion.",
                                "Treat temperature drift only as supporting evidence in NVE.",
                            ),
                            status=conserved_drift_status,
                        )
                    )
        elif ensemble in {"nvt", "npt"} and conserved_energy_total_drift_au is not None:
            if abs(conserved_energy_total_drift_au) >= (_safe_float(physics.get("conserved_energy_drift_warning_au")) or 0.01):
                conserved_drift_status = "warning"
            elif abs(conserved_energy_total_drift_au) >= (_safe_float(physics.get("conserved_energy_drift_watch_au")) or 0.005):
                conserved_drift_status = "watch"
            mark_signal("conserved_energy_drift", conserved_drift_status)
            if conserved_drift_status != "healthy":
                why_items.append(
                    _why_item(
                        "Conserved Quantity Drift",
                        measured=f"{conserved_energy_total_drift_au:.6f} a.u. total drift",
                        thresholds=(
                            f"watch >= {_safe_float(physics.get('conserved_energy_drift_watch_au')) or 0.005:.6f} a.u."
                            f" · severe >= {_safe_float(physics.get('conserved_energy_drift_warning_au')) or 0.01:.6f} a.u."
                        ),
                        detail="For thermostat/barostat runs the extended-system conserved quantity should remain nearly constant.",
                        suggestion=_priority_suggestion(
                            "Tighten EPS_SCF.",
                            "Increase CUTOFF.",
                            "Only then consider reducing the MD time step.",
                        ),
                        status=conserved_drift_status,
                    )
                )
        potential_relaxation_status = "healthy"
        if potential_early_late_delta_au is not None and potential_sigma_au not in {None, 0.0}:
            relaxation_watch = (_safe_float(physics.get("potential_relaxation_watch_sigma_multiplier")) or 3.0) * potential_sigma_au
            relaxation_warning = (_safe_float(physics.get("potential_relaxation_warning_sigma_multiplier")) or 5.0) * potential_sigma_au
            if abs(potential_early_late_delta_au) >= relaxation_warning > 0:
                potential_relaxation_status = "warning"
            elif abs(potential_early_late_delta_au) >= relaxation_watch > 0:
                potential_relaxation_status = "watch"
            mark_signal("potential_relaxation", potential_relaxation_status)
            if potential_relaxation_status != "healthy":
                why_items.append(
                    _why_item(
                        "Potential Relaxation",
                        measured=f"early/late mean shift {potential_early_late_delta_au:.6f} a.u.",
                        thresholds=f"watch >= {relaxation_watch:.6f} a.u. · severe >= {relaxation_warning:.6f} a.u.",
                        detail="A long-lived shift between early and late production windows means the run is still equilibrating.",
                        suggestion=_priority_suggestion(
                            "Treat this segment as equilibration.",
                            "Do not use it for production statistics yet.",
                            "Extend the run before drawing thermodynamic conclusions.",
                        ),
                        status=potential_relaxation_status,
                    )
                )

        if ensemble == "npt":
            pressure_block_mean = _safe_float(pressure_diag.get("block_mean"))
            pressure_block_std = _safe_float(pressure_diag.get("block_std"))
            pressure_target_delta = _safe_float(pressure_diag.get("target_delta"))
            pressure_status = "healthy"
            if pressure_target_delta is not None and pressure_block_std not in {None, 0.0} and _safe_int(pressure_diag.get("block_count")) >= 2:
                if pressure_target_delta >= (_safe_float(physics.get("npt_pressure_block_warning_sigma_multiplier")) or 3.0) * pressure_block_std:
                    pressure_status = "warning"
                elif pressure_target_delta >= (_safe_float(physics.get("npt_pressure_block_watch_sigma_multiplier")) or 2.0) * pressure_block_std:
                    pressure_status = "watch"
                mark_signal("pressure_block", pressure_status)
                if pressure_status != "healthy":
                    why_items.append(
                        _why_item(
                            "Pressure Block Average",
                            measured=f"block mean {pressure_block_mean:.3f}, target delta {pressure_target_delta:.3f}",
                            thresholds=(
                                f"watch >= {(_safe_float(physics.get('npt_pressure_block_watch_sigma_multiplier')) or 2.0):.1f}σ_block"
                                f" · severe >= {(_safe_float(physics.get('npt_pressure_block_warning_sigma_multiplier')) or 3.0):.1f}σ_block"
                            ),
                            detail="Instantaneous pressure is noisy in NPT, so only block averages are compared to the target.",
                            suggestion=_priority_suggestion(
                                "Revisit the initial density or starting cell first.",
                                (
                                    f"Then increase BARO_TIMECON_FS {baro_timecon_fs:.1f} fs."
                                    if baro_timecon_fs is not None
                                    else "Then use a gentler barostat."
                                ),
                                "Only treat it as a serious pressure-control issue if the bias persists over multiple blocks.",
                            ),
                            status=pressure_status,
                        )
                    )
            volume_drift_percent_per_ps = _safe_float(cell_diag.get("volume_drift_percent_per_ps"))
            volume_sigma = _safe_float(cell_diag.get("volume_sigma"))
            volume_spike = _safe_float(cell_diag.get("volume_spike"))
            volume_spike_step = _safe_int(cell_diag.get("volume_spike_step"))
            volume_drift_status = "healthy"
            if volume_drift_percent_per_ps is not None:
                if volume_drift_percent_per_ps >= (_safe_float(physics.get("npt_volume_drift_warning_percent_per_ps")) or 0.1):
                    volume_drift_status = "warning"
                elif volume_drift_percent_per_ps >= (_safe_float(physics.get("npt_volume_drift_watch_percent_per_ps")) or 0.05):
                    volume_drift_status = "watch"
                mark_signal("volume_drift", volume_drift_status)
                if volume_drift_status != "healthy":
                    why_items.append(
                        _why_item(
                            "Volume Drift",
                            measured=f"{volume_drift_percent_per_ps:.3f}%/ps",
                            thresholds=(
                                f"watch >= {_safe_float(physics.get('npt_volume_drift_watch_percent_per_ps')) or 0.05:.3f}%/ps"
                                f" · severe >= {_safe_float(physics.get('npt_volume_drift_warning_percent_per_ps')) or 0.1:.3f}%/ps"
                            ),
                            detail="A persistent NPT volume slope usually means the cell is still equilibrating.",
                            suggestion=_priority_suggestion(
                                "Keep running until the cell stabilizes.",
                                "If the slope persists, revisit the initial cell volume or density.",
                                (
                                    f"Then increase BARO_TIMECON_FS {baro_timecon_fs:.1f} fs."
                                    if baro_timecon_fs is not None
                                    else "Then soften the barostat response."
                                ),
                            ),
                            status=volume_drift_status,
                        )
                    )
            volume_spike_status = "healthy"
            if volume_spike is not None and volume_sigma not in {None, 0.0}:
                volume_spike_watch = (_safe_float(physics.get("npt_volume_spike_watch_sigma_multiplier")) or 6.0) * volume_sigma
                volume_spike_warning = (_safe_float(physics.get("npt_volume_spike_warning_sigma_multiplier")) or 10.0) * volume_sigma
                if volume_spike >= volume_spike_warning > 0:
                    volume_spike_status = "warning"
                elif volume_spike >= volume_spike_watch > 0:
                    volume_spike_status = "watch"
                mark_signal("volume_spike", volume_spike_status)
                if volume_spike_status != "healthy":
                    why_items.append(
                        _why_item(
                            "Volume Spike",
                            measured=f"max ΔV {volume_spike:.6f} at step {volume_spike_step or '-'}",
                            thresholds=f"watch >= {volume_spike_watch:.6f} · severe >= {volume_spike_warning:.6f}",
                            detail="Large one-step volume jumps usually point to over-aggressive barostat settings or noisy stress.",
                            suggestion=_priority_suggestion(
                                (
                                    f"Increase BARO_TIMECON_FS {baro_timecon_fs:.1f} fs."
                                    if baro_timecon_fs is not None
                                    else "Use a gentler barostat."
                                ),
                                "Inspect the matching stress / SCF step.",
                            ),
                            status=volume_spike_status,
                        )
                    )
            lattice_status = "healthy"
            max_length_asymmetry_rel = _safe_float(cell_diag.get("max_length_asymmetry_rel"))
            max_angle_deviation_deg = _safe_float(cell_diag.get("max_angle_deviation_deg"))
            if cell_diag.get("cubic_reference"):
                if (
                    max_length_asymmetry_rel is not None
                    and max_length_asymmetry_rel >= (_safe_float(physics.get("npt_lattice_warning_relative")) or 0.02)
                ) or (
                    max_angle_deviation_deg is not None
                    and max_angle_deviation_deg >= (_safe_float(physics.get("npt_lattice_warning_angle_deg")) or 2.0)
                ):
                    lattice_status = "warning"
                elif (
                    max_length_asymmetry_rel is not None
                    and max_length_asymmetry_rel >= (_safe_float(physics.get("npt_lattice_watch_relative")) or 0.01)
                ) or (
                    max_angle_deviation_deg is not None
                    and max_angle_deviation_deg >= (_safe_float(physics.get("npt_lattice_watch_angle_deg")) or 1.0)
                ):
                    lattice_status = "watch"
                mark_signal("lattice_distortion", lattice_status)
                if lattice_status != "healthy":
                    why_items.append(
                        _why_item(
                            "Lattice Distortion",
                            measured=(
                                f"max length asymmetry {((max_length_asymmetry_rel or 0.0) * 100.0):.2f}%"
                                f"; max angle deviation {max_angle_deviation_deg or 0.0:.2f}°"
                            ),
                            thresholds=(
                                f"watch >= {((_safe_float(physics.get('npt_lattice_watch_relative')) or 0.01) * 100.0):.2f}% / "
                                f"{_safe_float(physics.get('npt_lattice_watch_angle_deg')) or 1.0:.2f}°"
                                f" · severe >= {((_safe_float(physics.get('npt_lattice_warning_relative')) or 0.02) * 100.0):.2f}% / "
                                f"{_safe_float(physics.get('npt_lattice_warning_angle_deg')) or 2.0:.2f}°"
                            ),
                            detail="The initial cell looked near-cubic, so large anisotropic distortion is suspicious.",
                            suggestion=_priority_suggestion(
                                "If the system should stay isotropic, prefer NPT_I.",
                                "If anisotropic stress is physical, use a larger supercell before retrying.",
                                "Inspect whether the distortion began together with SCF or pressure-control anomalies.",
                            ),
                            status=lattice_status,
                        )
                    )

        min_distance = _safe_float(trajectory_diag.get("min_distance_angstrom"))
        min_distance_step = _safe_int(trajectory_diag.get("min_distance_step"))
        distance_anomaly_count = _safe_int(trajectory_diag.get("distance_anomaly_count"))
        worst_distance_pair = str(trajectory_diag.get("worst_distance_pair") or "").strip() or None
        worst_distance = _safe_float(trajectory_diag.get("worst_distance_anomaly_angstrom"))
        worst_distance_threshold = _safe_float(trajectory_diag.get("worst_distance_threshold_angstrom"))
        worst_distance_hard_floor = _safe_float(trajectory_diag.get("worst_distance_hard_floor_angstrom"))
        worst_distance_atoms = list(trajectory_diag.get("worst_distance_atoms") or []) if trajectory_diag.get("worst_distance_atoms") is not None else None
        check_interval = _safe_int(trajectory_diag.get("check_interval"))
        scanned_frames = _safe_int(trajectory_diag.get("window_frame_count"))
        displacement = _safe_float(trajectory_diag.get("max_displacement_angstrom"))
        displacement_step = _safe_int(trajectory_diag.get("max_displacement_step"))
        structure_status = "healthy"
        if distance_anomaly_count > 0:
            if worst_distance_hard_floor is not None and worst_distance is not None and worst_distance < worst_distance_hard_floor:
                structure_status = "warning"
            else:
                structure_status = "watch"
            mark_signal("min_distance", structure_status)
            if structure_status != "healthy":
                why_items.append(
                    _why_item(
                        "Minimum Distance",
                        measured=(
                            f"{worst_distance_pair or 'pair'} {worst_distance:.3f} Å < {worst_distance_threshold:.3f} Å"
                            f" at step {trajectory_diag.get('worst_distance_step') or '-'}"
                        ),
                        thresholds="adaptive/user threshold with hard-floor fallback",
                        detail=(
                            f"Recent-window scan over {scanned_frames} frame(s)"
                            + (f", sampled every {check_interval} frame(s)" if check_interval > 1 else "")
                            + (f". Worst atoms: {worst_distance_atoms[0]}-{worst_distance_atoms[1]}." if isinstance(worst_distance_atoms, list) and len(worst_distance_atoms) == 2 else ".")
                        ),
                        suggestion=_priority_suggestion(
                            "Inspect the offending frame and the neighboring trajectory frames immediately.",
                            "If the pair is genuinely colliding, roll back to the last stable structure.",
                            (
                                f"Then reduce TIMESTEP_FS {timestep_fs:.2f} -> {max((timestep_fs or 0.5) / 2.0, 0.1):.2f} fs."
                                if timestep_fs is not None
                                else "Then reduce the MD time step."
                            ),
                        ),
                        status=structure_status,
                    )
                )
        displacement_status = "healthy"
        if displacement is not None:
            if displacement >= (_safe_float(physics.get("max_displacement_warning_angstrom")) or 0.5):
                displacement_status = "warning"
            elif displacement >= (_safe_float(physics.get("max_displacement_watch_angstrom")) or 0.3):
                displacement_status = "watch"
            mark_signal("max_displacement", displacement_status)
            if displacement_status != "healthy":
                why_items.append(
                    _why_item(
                        "Single-Step Displacement",
                        measured=f"{displacement:.3f} Å at step {displacement_step or '-'}",
                        thresholds=(
                            f"watch >= {_safe_float(physics.get('max_displacement_watch_angstrom')) or 0.3:.3f} Å"
                            f" · severe >= {_safe_float(physics.get('max_displacement_warning_angstrom')) or 0.5:.3f} Å"
                        ),
                        detail="Large one-step displacements usually mean the time step is too large or the force was wrong.",
                        suggestion=_priority_suggestion(
                            (
                                f"Reduce TIMESTEP_FS {timestep_fs:.2f} -> {max((timestep_fs or 0.5) / 2.0, 0.1):.2f} fs."
                                if timestep_fs is not None
                                else "Reduce the MD time step."
                            ),
                            "Inspect the corresponding SCF / energy-spike step before retrying.",
                        ),
                        status=displacement_status,
                    )
                )

        scf_and_walltime_bad = signal_levels.get("walltime_trend") in {"watch", "warning"} and (
            signal_levels.get("scf_iterations") in {"watch", "warning"}
            or signal_levels.get("outer_scf") in {"watch", "warning"}
        )
        coupled_spike = (
            signal_levels.get("potential_spike") in {"watch", "warning"}
            and signal_levels.get("temperature_spike") in {"watch", "warning"}
            and potential_spike_step > 0
            and temperature_spike_step > 0
            and abs(potential_spike_step - temperature_spike_step) <= 1
        )
        only_precision_drift = (
            ensemble == "nve"
            and signal_levels.get("nve_energy_drift") in {"watch", "warning"}
            and signal_levels.get("potential_spike") == "healthy"
            and signal_levels.get("temperature_spike") == "healthy"
        )
        only_conserved_drift = (
            ensemble in {"nvt", "npt"}
            and signal_levels.get("conserved_energy_drift") in {"watch", "warning"}
            and signal_levels.get("potential_spike") == "healthy"
            and signal_levels.get("temperature_spike") == "healthy"
        )
        only_relaxation = (
            signal_levels.get("potential_relaxation") in {"watch", "warning"}
            and all(
                signal_levels.get(name, "healthy") == "healthy"
                for name in (
                    "scf_not_converged",
                    "scf_iterations",
                    "outer_scf",
                    "walltime_trend",
                    "temperature_spike",
                    "potential_spike",
                    "nve_energy_drift",
                    "conserved_energy_drift",
                )
            )
        )
        only_volume_drift = (
            ensemble == "npt"
            and signal_levels.get("volume_drift") in {"watch", "warning"}
            and all(
                signal_levels.get(name, "healthy") == "healthy"
                for name in (
                    "temperature_mean",
                    "temperature_fluctuation",
                    "temperature_spike",
                    "potential_spike",
                    "conserved_energy_drift",
                    "nve_energy_drift",
                    "lattice_distortion",
                )
            )
        )

        if signal_levels.get("scf_not_converged") == "warning":
            add_issue("warning", "At least one AIMD step has unconverged SCF; the corresponding forces are unreliable.", category="physics")
        if signal_levels.get("inner_scf_max_hit") in {"watch", "warning"}:
            add_issue(
                signal_levels.get("inner_scf_max_hit") or "watch",
                "Some MD steps hit MAX_SCF inside the inner SCF loop before OUTER_SCF recovery, which is an early warning that the electronic solve is under stress.",
                category="physics",
            )
        if scf_and_walltime_bad:
            add_issue("warning", "SCF iterations and walltime are both worsening, which is an early sign that the trajectory is drifting toward unstable structures.", category="physics")
        elif signal_levels.get("scf_iterations") in {"watch", "warning"} or signal_levels.get("outer_scf") in {"watch", "warning"}:
            add_issue("watch", "SCF iterations are becoming irregular before thermodynamic observables fully fail, so the electronic solve is already under stress.", category="physics")
        if signal_levels.get("min_distance") in {"watch", "warning"} or signal_levels.get("max_displacement") in {"watch", "warning"}:
            add_issue("warning" if "warning" in {signal_levels.get("min_distance"), signal_levels.get("max_displacement")} else "watch", "Recent trajectory frames show atoms moving too close or too far in a single step, which is consistent with an unstable geometry or bad forces.", category="physics")
        if coupled_spike:
            add_issue("warning", "Potential-energy and temperature spikes coincide, which usually means one MD step received a badly converged force.", category="physics")
        elif signal_levels.get("potential_spike") in {"watch", "warning"}:
            add_issue(signal_levels.get("potential_spike") or "watch", "Potential energy contains an abnormal one-step jump, so the trajectory should be checked around that MD step.", category="physics")
        if only_precision_drift:
            add_issue(signal_levels.get("nve_energy_drift") or "watch", "NVE total-energy drift is too large without a matching spike, pointing to systematic numerical precision error.", category="precision")
        elif only_conserved_drift:
            add_issue(signal_levels.get("conserved_energy_drift") or "watch", "The conserved quantity is drifting even without a dominant spike, which points to insufficient numerical precision.", category="precision")
        if only_relaxation:
            add_issue("watch", "Potential energy is still relaxing between early and late windows, so this segment is not yet equilibrated.", category="equilibration")
        if only_volume_drift:
            add_issue("watch", "Cell volume is still drifting under NPT, so the cell has likely not equilibrated yet.", category="equilibration")
        if signal_levels.get("lattice_distortion") in {"watch", "warning"}:
            add_issue(signal_levels.get("lattice_distortion") or "watch", "The cell shape is distorting away from the initial near-cubic reference under NPT.", category="physics")
        if (
            ensemble in {"nvt", "npt"}
            and any(signal_levels.get(name) in {"watch", "warning"} for name in ("temperature_mean", "temperature_fluctuation", "temperature_drift", "temperature_spike"))
            and not coupled_spike
        ):
            add_issue(
                "warning" if any(signal_levels.get(name) == "warning" for name in ("temperature_mean", "temperature_fluctuation", "temperature_drift", "temperature_spike")) else "watch",
                "Temperature statistics are outside ensemble expectations for this run.",
                category="physics",
            )
        if ensemble == "npt" and signal_levels.get("pressure_block") in {"watch", "warning"} and not only_volume_drift:
            add_issue(signal_levels.get("pressure_block") or "watch", "Block-averaged pressure remains far from the target pressure.", category="physics")

        legacy_temperature_current_k = _safe_float(output_snapshot.get("temperature_current_k"))
        if (
            bool(physics.get("temperature_target_from_input", True))
            and temperature_target_k is not None
            and legacy_temperature_current_k is not None
            and not any(item.get("title") == "Temperature Drift" for item in why_items)
        ):
            delta = abs(legacy_temperature_current_k - temperature_target_k)
            warn_limit = max(
                temperature_target_k * (_safe_float(physics.get("temperature_warn_fraction")) or 0.0),
                _safe_float(physics.get("temperature_warn_abs_floor_k")) or 0.0,
            )
            severe_limit = max(
                temperature_target_k * (_safe_float(physics.get("temperature_severe_fraction")) or 0.0),
                _safe_float(physics.get("temperature_severe_abs_floor_k")) or 0.0,
            )
            legacy_status = "healthy"
            if severe_limit > 0 and delta >= severe_limit:
                legacy_status = "warning"
            elif warn_limit > 0 and delta >= warn_limit:
                legacy_status = "watch"
            if legacy_status != "healthy":
                why_items.append(
                    _why_item(
                        "Temperature Drift",
                        measured=f"{legacy_temperature_current_k:.1f} K vs {temperature_target_k:.1f} K target (delta {delta:.1f} K)",
                        thresholds=f"watch >= {warn_limit:.1f} K · severe >= {severe_limit:.1f} K",
                        detail="Compared against target temperature from input.",
                        suggestion=_priority_suggestion(
                            (
                                f"Set THERMO_TIMECON_FS {thermo_timecon_fs:.1f} -> {max(thermo_timecon_fs / 2.0, 20.0):.1f} fs."
                                if thermo_timecon_fs is not None and thermo_timecon_fs > 20.0
                                else "Set THERMO_TIMECON_FS to 50.0 fs."
                            ),
                            (
                                f"If drift remains, reduce TIMESTEP_FS {timestep_fs:.2f} -> {max((timestep_fs or 0.5) / 2.0, 0.1):.2f} fs."
                                if timestep_fs is not None
                                else None
                            ),
                            "If the same run also shows SCF or walltime stress, fix those first before trusting thermostat tuning alone.",
                        ),
                        status=legacy_status,
                    )
                )
                add_issue(
                    legacy_status,
                    "The current temperature deviates strongly from the target temperature." if legacy_status == "warning" else "The current temperature is drifting away from the target temperature.",
                    category="physics",
                )

        energy_drift_recent = _safe_float(output_snapshot.get("total_energy_drift_recent"))
        energy_drift_window_steps = _safe_int(output_snapshot.get("total_energy_drift_window_steps"))
        drift_mode = str(physics.get("use_total_energy_drift_for_alerts_when") or "nve_only").lower()
        drift_enabled = drift_mode == "always" or (drift_mode == "nve_only" and ensemble == "nve")
        drift_warn = _safe_float(physics.get("total_energy_drift_warn_per_1000_steps"))
        drift_severe = _safe_float(physics.get("total_energy_drift_severe_per_1000_steps"))
        if (
            drift_enabled
            and energy_drift_recent is not None
            and energy_drift_window_steps >= 10
            and signal_levels.get("nve_energy_drift", "healthy") == "healthy"
            and signal_levels.get("conserved_energy_drift", "healthy") == "healthy"
        ):
            drift_abs = abs(energy_drift_recent)
            legacy_drift_status = "healthy"
            if drift_abs >= (drift_severe or float("inf")):
                legacy_drift_status = "warning"
            elif drift_abs >= (drift_warn or float("inf")):
                legacy_drift_status = "watch"
            if legacy_drift_status != "healthy":
                why_items.append(
                    _why_item(
                        "Energy Drift",
                        measured=f"{drift_abs:.6f} a.u./1000 steps",
                        thresholds=f"watch >= {drift_warn:.6f} · severe >= {drift_severe:.6f}",
                        detail=f"{ensemble.upper()} mode, window {energy_drift_window_steps} steps",
                        suggestion=_priority_suggestion(
                            (
                                f"Reduce TIMESTEP_FS {timestep_fs:.2f} -> {max((timestep_fs or 0.5) / 2.0, 0.1):.2f} fs."
                                if timestep_fs is not None
                                else "Reduce TIMESTEP_FS to 0.25 fs."
                            ),
                            "Restart from the last stable structure rather than from the unstable tail.",
                            "If drift remains systematic, tighten electronic precision as well.",
                        ),
                        status=legacy_drift_status,
                    )
                )
                add_issue(
                    legacy_drift_status,
                    "Recent total energy drift is too large for this run." if legacy_drift_status == "warning" else "Recent total energy drift is increasing.",
                    category="physics",
                )

        eta_hours = (estimated_remaining_seconds / 3600.0) if estimated_remaining_seconds is not None else None
        total_runtime_hours = (estimated_total_runtime_seconds / 3600.0) if estimated_total_runtime_seconds is not None else None
        eta_warn_hours = _safe_float(cost.get("eta_warn_hours"))
        eta_severe_hours = _safe_float(cost.get("eta_severe_hours"))
        if eta_hours is not None:
            why_items.append(
                _why_item(
                    "Program ETA",
                    measured=f"{eta_hours:.2f} h remaining",
                    thresholds=f"watch >= {eta_warn_hours:.2f} h · severe >= {eta_severe_hours:.2f} h",
                    detail="Computed from recent median program cpu_time_per_step.",
                    status="warning" if eta_hours >= (eta_severe_hours or float('inf')) else ("watch" if eta_hours >= (eta_warn_hours or float('inf')) else "healthy"),
                )
            )
        if eta_hours is not None:
            if eta_hours >= (eta_severe_hours or float("inf")):
                add_issue("warning", "The remaining ETA is in the severe cost range.", category="cost")
            elif eta_hours >= (eta_warn_hours or float("inf")):
                add_issue("watch", "The remaining ETA is in the warning cost range.", category="cost")
        if total_runtime_hours is not None:
            if total_runtime_hours >= (_safe_float(cost.get("total_walltime_severe_hours")) or float("inf")):
                add_issue("warning", "The predicted total runtime is in the severe cost range.", category="cost")
            elif total_runtime_hours >= (_safe_float(cost.get("total_walltime_warn_hours")) or float("inf")):
                add_issue("watch", "The predicted total runtime is in the warning cost range.", category="cost")
        if estimated_core_hours is not None:
            if estimated_core_hours >= (_safe_float(cost.get("core_hours_severe")) or float("inf")):
                add_issue("warning", "The predicted core-hours are in the severe cost range.", category="cost")
            elif estimated_core_hours >= (_safe_float(cost.get("core_hours_warn")) or float("inf")):
                add_issue("watch", "The predicted core-hours are in the warning cost range.", category="cost")

        if issue_levels:
            decision = "warning" if "warning" in issue_levels else "watch"
        else:
            reasons.append("AIMD ionic steps are progressing normally.")
            decision = "healthy"

    recommendation = _recommendation_for_health_state(decision, issue_categories)
    return {
        "health_state": decision,
        "recommendation": recommendation,
        "reasons": reasons,
        "temperature_current_k": _safe_float(output_snapshot.get("temperature_current_k")),
        "energy_current_au": _safe_float(output_snapshot.get("energy_current_au")),
        "total_energy_drift_recent": _safe_float(output_snapshot.get("total_energy_drift_recent")),
        "scf_warning_count_recent": _safe_int(output_snapshot.get("scf_warning_count_recent")),
        "estimated_remaining_seconds": estimated_remaining_seconds,
        "estimated_total_runtime_seconds": estimated_total_runtime_seconds,
        "estimated_core_hours": estimated_core_hours,
        "why_items": _sort_aimd_why_items(why_items),
        "diagnostics": diagnostics,
        "health_message": _derive_health_message(recommendation, reasons),
    }


def _merge_spec_and_aimd_health(
    decision: dict[str, Any],
    *,
    report_status: str,
    report_reasons: list[str],
) -> dict[str, Any]:
    merged = dict(decision)
    reasons = [str(item) for item in merged.get("reasons") or [] if str(item).strip()]
    reasons.extend(str(item) for item in report_reasons if str(item).strip())
    deduped_reasons: list[str] = []
    for item in reasons:
        if item not in deduped_reasons:
            deduped_reasons.append(item)
    merged["reasons"] = deduped_reasons
    status = str(report_status or "").strip().upper()
    if status == "FAILED":
        merged["health_state"] = "failed"
        merged["recommendation"] = "stop_and_debug"
    elif status == "STALLED_HARD":
        merged["health_state"] = "stalled"
        merged["recommendation"] = "inspect_or_stop"
    elif status == "STOP_RECOMMENDED":
        if str(merged.get("health_state") or "") not in {"failed", "stalled", "warning"}:
            merged["health_state"] = "warning"
        merged["recommendation"] = "inspect_or_stop"
    elif status == "RUNNING_WARN":
        if str(merged.get("health_state") or "") == "healthy":
            merged["health_state"] = "watch"
        merged["recommendation"] = merged.get("recommendation") or "continue_watch"
    merged["health_message"] = _derive_health_message(merged.get("recommendation"), merged.get("reasons") or [])
    return merged


def _recommendation_for_health_state(health_state: str, issue_categories: set[str]) -> str:
    if health_state == "failed":
        return "stop_and_debug"
    if health_state == "stalled":
        return "inspect_or_stop"
    if health_state == "warning":
        return "consider_adjust" if issue_categories and issue_categories <= {"cost"} else "inspect_or_stop"
    if health_state == "watch":
        return "continue_watch"
    if health_state == "no_output_yet":
        return "continue_watch"
    return "continue"


def _derive_health_message(recommendation: str | None, reasons: list[str]) -> str:
    if not reasons:
        return "No live progress yet."
    if not recommendation:
        return reasons[0]
    return f"{recommendation.replace('_', ' ')} · {reasons[0]}"


def _first_path_str(items) -> str | None:
    for item in items:
        return str(item)
    return None


def _safe_int(value: Any) -> int:
    try:
        return int(float(str(value).strip()))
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


def _cp2k_output_file_from_submit_dir(submit_dir: Path) -> str | None:
    context_path = submit_dir / "context.json"
    if not context_path.exists():
        return None
    try:
        payload = json.loads(context_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    project = str((payload or {}).get("PROJECT") or "").strip()
    if not project:
        return None
    return f"{project}.out"


@lru_cache(maxsize=1)
def _cp2k_task_repository() -> Cp2kTaskRepository:
    return Cp2kTaskRepository()


@lru_cache(maxsize=1)
def _cp2k_launch_service() -> Cp2kLaunchService:
    return Cp2kLaunchService(_cp2k_task_repository())


@lru_cache(maxsize=1)
def _cp2k_monitor_service() -> Cp2kMonitorService:
    return Cp2kMonitorService(_cp2k_task_repository())


@lru_cache(maxsize=1)
def _cp2k_restart_service() -> Cp2kRestartService:
    return Cp2kRestartService(_cp2k_task_repository())


@lru_cache(maxsize=1)
def _cp2k_analysis_service() -> Cp2kAnalysisService:
    return Cp2kAnalysisService(_cp2k_task_repository())


def _cp2k_metadata_from_inputs(inputs_dir: Path, input_file: str | None) -> dict[str, Any]:
    context_path = inputs_dir / "context.json"
    snapshot_path = inputs_dir / "task_spec_snapshot.json"
    context_payload = _load_json_mapping(context_path)
    snapshot_payload = _load_json_mapping(snapshot_path)
    task_id = str(snapshot_payload.get("task_id") or "").strip()
    if task_id:
        task_spec = _cp2k_task_repository().get_task_spec(task_id)
    else:
        task_spec = None
    metadata: dict[str, Any] = {}
    if task_id:
        metadata["task_id"] = task_id
    if context_payload:
        metadata["context_file"] = "context.json"
        metadata["context_payload"] = context_payload
        project = str(context_payload.get("PROJECT") or "").strip()
        if project:
            metadata["project"] = project
    if snapshot_payload:
        metadata["task_spec_snapshot_file"] = "task_spec_snapshot.json"
        template = str(snapshot_payload.get("template") or "").strip()
        if template:
            metadata["template"] = template
    if metadata:
        metadata["pack_root"] = str(_cp2k_task_repository().root)
        if input_file:
            metadata["input_file"] = input_file
    if task_spec is not None:
        metadata["file_roles"] = {
            "startup_files": {
                "required": list(task_spec.file_roles.startup_files.required),
                "preferred": list(task_spec.file_roles.startup_files.preferred),
            },
            "continuity_files": {
                "required": list(task_spec.file_roles.continuity_files.required),
                "preferred": list(task_spec.file_roles.continuity_files.preferred),
            },
            "analysis_files": {
                "required": list(task_spec.file_roles.analysis_files.required),
                "preferred": list(task_spec.file_roles.analysis_files.preferred),
            },
            "diagnostic_files": {
                "required": list(task_spec.file_roles.diagnostic_files.required),
                "preferred": list(task_spec.file_roles.diagnostic_files.preferred),
            },
        }
    return metadata


def _append_submission_history(
    run: RunRecord,
    *,
    action: str,
    job_id: str | None,
    remote_dir: str | None,
    submitted_at: str,
    source_remote_dir: str | None = None,
) -> None:
    manifest = dict(run.manifest or {})
    cp2k = dict(manifest.get("cp2k") or {})
    history = list(manifest.get("submission_history") or [])
    current_attempt = _attempt_entry(manifest, _current_attempt_index(manifest)) or {}
    resume_mode = str(cp2k.get("resume_mode") or "").strip()
    if not resume_mode:
        resume_mode = "fresh_submit" if action == "submit" else ""
    history.append(
        {
            "attempt_index": _safe_int(current_attempt.get("attempt_index")),
            "generation": _safe_int(cp2k.get("restart_generation")),
            "action": action,
            "job_id": job_id,
            "remote_dir": remote_dir,
            "submitted_at": submitted_at,
            "resume_mode": resume_mode or None,
            "resume_files": list(current_attempt.get("resume_files") or cp2k.get("resume_files") or []),
            "selected_resume_step": _safe_int(current_attempt.get("selected_resume_step")),
            "source_remote_dir": source_remote_dir,
            "retry_reason": current_attempt.get("retry_reason"),
            "retry_action_type": current_attempt.get("retry_action_type"),
            "queue": run.queue,
            "ppn": run.ppn,
            "walltime": run.walltime,
        }
    )
    manifest["submission_history"] = history
    run.manifest = manifest


def _cp2k_task_id_for_run(run: RunRecord) -> str | None:
    cp2k = ((run.manifest or {}).get("cp2k") or {})
    task_id = str(cp2k.get("task_id") or "").strip()
    return task_id or None


def _cp2k_context_for_run(run: RunRecord) -> dict[str, Any] | None:
    cp2k = ((run.manifest or {}).get("cp2k") or {})
    embedded_payload = cp2k.get("context_payload")
    if isinstance(embedded_payload, dict) and embedded_payload:
        return embedded_payload
    context_file = str(cp2k.get("context_file") or "").strip()
    if context_file:
        context_path = Path(run.inputs_dir) / context_file
        payload = _load_json_mapping(context_path)
        if payload:
            return payload
    project = str(cp2k.get("project") or "").strip()
    task_id = str(cp2k.get("task_id") or "").strip()
    if project and task_id:
        return {"PROJECT": project}
    return None


def _cp2k_resume_plan_for_run(run: RunRecord) -> Any | None:
    task_id = _cp2k_task_id_for_run(run)
    context = _cp2k_context_for_run(run)
    if not task_id or not context:
        return None
    try:
        return _cp2k_restart_service().plan_resume(task_id, work_dir=Path(run.raw_results_dir), context=context)
    except Exception:
        return None


def _retry_assessment_for_run(run: RunRecord) -> dict[str, Any]:
    text_fragments = [
        str(run.last_error or ""),
        str(run.live_monitor.get("health_message") or ""),
        " ".join(str(item) for item in (run.live_monitor.get("reasons") or [])),
    ]
    combined = " ".join(fragment for fragment in text_fragments if fragment).lower()
    plan = _cp2k_resume_plan_for_run(run)
    live_health = str((run.live_monitor or {}).get("health_state") or "").lower()
    recommendation = str((run.live_monitor or {}).get("recommendation") or "").lower()
    completed_retry_reason = _completed_retry_reason(run)
    entry = _current_attempt_entry(run) or {}
    final_sync_state = _attempt_effective_final_sync_state(entry, status=run.status)
    has_remote_final_sync_source = bool(str(entry.get("remote_dir") or run.remote_dir or "").strip())
    cancelled_fresh_rerun = _cancelled_fresh_rerun_allowed(run)

    if cancelled_fresh_rerun:
        return {
            "retry_reason": "operator_cancelled",
            "retry_policy": "direct_retry",
            "retry_action_type": "rerun_fresh",
            "user_message": "该 attempt 取消时没有可用的完整最终结果，可直接按 fresh rerun 重新提交。",
            "final_sync_state": final_sync_state,
            "startup_capability": getattr(plan, "startup_capability", None),
            "stitch_capability": getattr(plan, "stitch_capability", None),
            "analysis_capability": getattr(plan, "analysis_capability", None),
            "diagnostic_capability": getattr(plan, "diagnostic_capability", None),
            "file_availability": dict(getattr(plan, "file_availability", {}) or {}),
            "missing_required_files": dict(getattr(plan, "missing_required_files", {}) or {}),
            "missing_preferred_files": dict(getattr(plan, "missing_preferred_files", {}) or {}),
            "resume_preview": {},
            "requires_cancel": False,
        }

    if (
        has_remote_final_sync_source
        and str(run.status or "").lower() in {"completed", "cancelled", "stalled"}
        and final_sync_state in {"pending", "running"}
    ):
        return {
            "retry_reason": "final_sync_pending",
            "retry_policy": "blocked",
            "retry_action_type": "rerun_fresh",
            "user_message": "该 attempt 还在执行最终结果同步，请等 raw_results 封版完成后再重试。",
            "startup_capability": getattr(plan, "startup_capability", None),
            "stitch_capability": getattr(plan, "stitch_capability", None),
            "analysis_capability": getattr(plan, "analysis_capability", None),
            "diagnostic_capability": getattr(plan, "diagnostic_capability", None),
            "file_availability": dict(getattr(plan, "file_availability", {}) or {}),
            "missing_required_files": dict(getattr(plan, "missing_required_files", {}) or {}),
            "missing_preferred_files": dict(getattr(plan, "missing_preferred_files", {}) or {}),
            "resume_preview": {},
            "requires_cancel": False,
            "final_sync_state": final_sync_state,
        }
    if (
        has_remote_final_sync_source
        and str(run.status or "").lower() in {"completed", "cancelled", "stalled"}
        and final_sync_state == "failed"
    ):
        return {
            "retry_reason": "final_sync_failed",
            "retry_policy": "blocked",
            "retry_action_type": "rerun_fresh",
            "user_message": "该 attempt 的最终结果同步失败，先修复 Final Sync Failed 再重试。",
            "startup_capability": getattr(plan, "startup_capability", None),
            "stitch_capability": getattr(plan, "stitch_capability", None),
            "analysis_capability": getattr(plan, "analysis_capability", None),
            "diagnostic_capability": getattr(plan, "diagnostic_capability", None),
            "file_availability": dict(getattr(plan, "file_availability", {}) or {}),
            "missing_required_files": dict(getattr(plan, "missing_required_files", {}) or {}),
            "missing_preferred_files": dict(getattr(plan, "missing_preferred_files", {}) or {}),
            "resume_preview": {},
            "requires_cancel": False,
            "final_sync_state": final_sync_state,
        }

    if run.status == "submit_failed":
        retry_reason = "submit_failed"
        retry_policy = "direct_retry"
    elif run.status == "cancelled":
        retry_reason = "operator_cancelled"
        retry_policy = "direct_retry"
    elif run.status == "completed" and str(run.software or "").lower() == "cp2k" and final_sync_state == "succeeded":
        retry_reason = completed_retry_reason or "operator_requested_retry"
        retry_policy = "direct_retry"
    elif completed_retry_reason:
        retry_reason = completed_retry_reason
        retry_policy = "direct_retry"
    elif any(token in combined for token in ("walltime", "time limit", "timeout", "time-limit")):
        retry_reason = "walltime_exhausted"
        retry_policy = "cancel_then_retry" if run.status == "running" else "direct_retry"
    elif any(token in combined for token in ("preempt", "node fail", "node_failure", "boot_fail", "scheduler visibility temporarily lost")):
        retry_reason = "scheduler_preempted_or_node_failure"
        retry_policy = "cancel_then_retry" if run.status == "running" else "direct_retry"
    elif any(token in combined for token in ("diverg", "oscillat", "unstable", "nan", "not converg", "fatal")):
        retry_reason = "electronic_divergence_or_trajectory_unstable"
        retry_policy = "manual_rebuild"
    elif run.status == "stalled" and plan is not None:
        retry_reason = "benign_no_progress_stall"
        retry_policy = "direct_retry"
    elif run.status in {"stalled", "running"} and live_health in {"stalled", "failed"}:
        retry_reason = "benign_no_progress_stall"
        retry_policy = "cancel_then_retry" if run.status == "running" else "direct_retry"
    else:
        retry_reason = "unknown"
        retry_policy = "blocked"

    retry_action_type = "rerun_fresh"
    user_message = "当前状态不支持直接重试。"
    if retry_policy == "manual_rebuild":
        retry_action_type = "stop_and_debug"
        user_message = "当前任务更适合先停止并诊断，不建议直接重试。"
    else:
        if plan is not None:
            retry_action_type = str(plan.startup_capability or "rerun_fresh")
            if plan.resume_level == "rerun_only":
                retry_reason = "task_requires_rerun"
                retry_action_type = "rerun_fresh"
        if retry_action_type == "resume_exact":
            user_message = "检测到可用 .restart，将按精确续接重试。"
        elif retry_action_type == "resume_warm":
            user_message = "仅检测到暖启动所需文件，将按暖启动重试。"
        else:
            user_message = "将按重新提交方式发起新一代尝试。"
    if run.status == "running" and live_health in {"failed", "stalled"} and recommendation in {"inspect_or_stop", "stop_and_debug"}:
        retry_policy = "cancel_then_retry" if retry_policy != "manual_rebuild" else retry_policy
    payload = {
        "retry_reason": retry_reason,
        "retry_policy": retry_policy,
        "retry_action_type": retry_action_type,
        "user_message": user_message,
        "final_sync_state": final_sync_state,
        "startup_capability": getattr(plan, "startup_capability", None),
        "stitch_capability": getattr(plan, "stitch_capability", None),
        "analysis_capability": getattr(plan, "analysis_capability", None),
        "diagnostic_capability": getattr(plan, "diagnostic_capability", None),
        "file_availability": dict(getattr(plan, "file_availability", {}) or {}),
        "missing_required_files": dict(getattr(plan, "missing_required_files", {}) or {}),
        "missing_preferred_files": dict(getattr(plan, "missing_preferred_files", {}) or {}),
        "resume_preview": (
            {
                "resume_mode": plan.resume_mode,
                "resume_files": list(plan.files_used),
                "resume_notes": list(plan.notes),
                "selected_restart_file": plan.selected_restart_file,
                "selected_resume_step": plan.selected_resume_step,
                "selected_wfn_file": plan.selected_wfn_file,
                "candidate_restart_files": list(getattr(plan, "candidate_restart_files", []) or []),
                "candidate_restart_points": list(getattr(plan, "candidate_restart_points", []) or []),
                "candidate_wfn_files": list(getattr(plan, "candidate_wfn_files", []) or []),
                "candidate_trajectory_files": list(getattr(plan, "candidate_trajectory_files", []) or []),
            }
            if plan is not None
            else {}
        ),
        "requires_cancel": retry_policy == "cancel_then_retry",
    }
    return payload


def _completed_retry_reason(run: RunRecord) -> str | None:
    if str(run.status or "").lower() != "completed":
        return None
    live = run.live_monitor if isinstance(run.live_monitor, dict) else {}
    task_family = str(live.get("task_family") or "").strip().lower()
    all_converged = _coalesce_present(
        live.get("all_converged"),
        (live.get("ionic_progress") or {}).get("all_converged") if isinstance(live.get("ionic_progress"), dict) else None,
    )
    max_iter_reached = _coalesce_present(
        live.get("max_iter_reached"),
        (live.get("ionic_progress") or {}).get("max_iter_reached") if isinstance(live.get("ionic_progress"), dict) else None,
    )
    current_step = _safe_int(
        _coalesce_present(
            live.get("current_step"),
            (live.get("ionic_progress") or {}).get("current_step") if isinstance(live.get("ionic_progress"), dict) else None,
        )
    )
    target_steps = _safe_int(
        _coalesce_present(
            live.get("target_steps"),
            live.get("target_optimization_steps"),
            (live.get("ionic_progress") or {}).get("target_steps") if isinstance(live.get("ionic_progress"), dict) else None,
        )
    )
    if task_family == "geometry_optimization" and (
        all_converged is False
        or bool(max_iter_reached)
        or (target_steps > 0 and current_step >= target_steps and all_converged is not True)
    ):
        return "ionic_step_budget_exhausted"
    return None


def _apply_retry_overrides(
    run: RunRecord,
    payload: dict[str, Any],
    *,
    persist_attempt_only: bool = False,
) -> RunRecord:
    queue = str(payload.get("queue") or "").strip() or None
    ppn = _safe_int(payload.get("ppn")) or None
    walltime = str(payload.get("walltime") or "").strip() or None
    if queue is not None:
        run.queue = queue
    if ppn is not None:
        run.ppn = ppn
    if walltime is not None:
        run.walltime = walltime
    manifest = dict(run.manifest or {})
    _upsert_attempt_entry(
        manifest,
        run.run_dir,
        _current_attempt_index(manifest),
        updates={
            "queue": run.queue,
            "ppn": run.ppn,
            "walltime": run.walltime,
            "retry_reason": payload.get("retry_reason"),
            "retry_action_type": payload.get("retry_action_type"),
            "selected_restart_file": payload.get("selected_restart_file"),
            "selected_resume_step": payload.get("selected_resume_step"),
            "selected_wfn_file": payload.get("selected_wfn_file"),
        },
    )
    run.manifest = manifest
    if not persist_attempt_only:
        run.updated_at = _utcnow()
    return run


def _validate_retry_override_payload(payload: dict[str, Any]) -> None:
    action_type = str(payload.get("retry_action_type") or "").strip()
    if action_type and action_type not in {"resume_exact", "resume_warm", "rerun_fresh", "stop_and_debug"}:
        raise RuntimeError(f"Unsupported retry_action_type: {action_type}")
    preview = dict(payload.get("resume_preview") or {})
    candidate_restart_files = [str(item) for item in preview.get("candidate_restart_files") or []]
    candidate_restart_points = [
        dict(item)
        for item in preview.get("candidate_restart_points") or []
        if isinstance(item, dict)
    ]
    candidate_wfn_files = [str(item) for item in preview.get("candidate_wfn_files") or []]
    selected_restart_file = str(payload.get("selected_restart_file") or "").strip()
    raw_selected_resume_step = payload.get("selected_resume_step")
    selected_resume_step = (
        _safe_int(raw_selected_resume_step)
        if str(raw_selected_resume_step or "").strip()
        else None
    )
    selected_wfn_file = str(payload.get("selected_wfn_file") or "").strip()
    if payload.get("selected_resume_step") is not None and selected_resume_step is None:
        raise RuntimeError("selected_resume_step must be a positive integer.")
    if selected_resume_step is not None and selected_resume_step <= 0:
        raise RuntimeError("selected_resume_step must be a positive integer.")
    if selected_restart_file and candidate_restart_files and selected_restart_file not in candidate_restart_files:
        raise RuntimeError(f"Selected restart file is not available: {selected_restart_file}")
    if selected_resume_step is not None:
        available_steps = sorted(
            {
                _safe_int(item.get("step"))
                for item in candidate_restart_points
                if _safe_int(item.get("step")) is not None
            }
        )
        if not available_steps:
            raise RuntimeError("This retry does not expose step-addressable restart backups.")
        if selected_resume_step not in available_steps:
            steps_text = ", ".join(str(item) for item in available_steps)
            raise RuntimeError(f"Selected resume step is not available: {selected_resume_step}. Available steps: {steps_text}")
    if selected_wfn_file and candidate_wfn_files and selected_wfn_file not in candidate_wfn_files:
        raise RuntimeError(f"Selected wfn file is not available: {selected_wfn_file}")
    if action_type == "resume_exact" and not (
        selected_restart_file or selected_resume_step or preview.get("selected_restart_file") or candidate_restart_files
    ):
        raise RuntimeError("Exact resume requires an available .restart file.")
    if action_type == "resume_warm" and not (
        selected_wfn_file or preview.get("selected_wfn_file") or candidate_wfn_files
    ):
        raise RuntimeError("Warm restart requires an available .wfn file.")


def _needs_cp2k_detail_backfill(run: RunRecord) -> bool:
    if str(run.software or "").lower() != "cp2k":
        return False
    status = str(run.status or "").lower()
    if status not in {"completed", "cancelled"}:
        return False
    if status == "cancelled":
        return False
    live = _normalize_live_monitor(run.live_monitor)
    health_decision = live.get("health_decision") if isinstance(live.get("health_decision"), dict) else {}
    task_id = _cp2k_task_id_for_run(run)
    is_aimd = bool(live.get("is_aimd")) or bool(task_id and task_id.startswith("aimd_"))
    if is_aimd:
        if live.get("temperature_target_k") is None:
            return True
        if not isinstance(live.get("aimd_diagnostics"), dict) or not live.get("aimd_diagnostics"):
            return True
        scf_diag = (live.get("aimd_diagnostics") or {}).get("scf") if isinstance(live.get("aimd_diagnostics"), dict) else {}
        if isinstance(scf_diag, dict) and _safe_int(scf_diag.get("points")) > 0 and scf_diag.get("iteration_mean") is None:
            return True
    return not bool(health_decision)


def _load_json_mapping(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _evaluate_non_aimd_spec_health(
    task_id: str,
    report: Any,
    metric_map: dict[str, Any],
    *,
    run_status: str,
) -> dict[str, Any]:
    mapped = _spec_report_to_live_health(report.status)
    reasons: list[str] = []
    why_items: list[dict[str, Any]] = []
    scf_method: str | None = None
    scf_diag_mode: str | None = None
    latest_unconverged_metrics: list[str] = []
    latest_energy_pattern: str | None = None

    shared = metric_map.get("shared_scf_diagnostics")
    if shared is not None:
        scf_values = shared.values
        scf_status = str(scf_values.get("last_scf_status") or "").strip().lower()
        scf_not_converged = _safe_int(scf_values.get("scf_not_converged_count"))
        scf_outliers = _safe_int(scf_values.get("scf_iteration_outlier_count"))
        scf_mode = str(scf_values.get("last_scf_mode") or "").strip()
        scf_diag_mode = str(scf_values.get("last_scf_diagnostic_mode") or "").strip() or None
        scf_method = str(scf_values.get("scf_method") or "").strip().lower() or None
        scf_method_conflict = bool(scf_values.get("scf_method_conflict"))
        scf_mean = _safe_float(scf_values.get("scf_iteration_mean"))
        scf_std = _safe_float(scf_values.get("scf_iteration_std"))
        scf_last_steps = _safe_int(scf_values.get("last_scf_steps"))
        outer_scf_total = _safe_int(scf_values.get("outer_scf_total"))
        outer_scf_fraction = _safe_float(scf_values.get("outer_scf_fraction"))
        smearing_enabled = (
            bool(scf_values.get("scf_smearing_enabled"))
            if scf_values.get("scf_smearing_enabled") is not None
            else None
        )
        electronic_temperature = _safe_float(scf_values.get("scf_electronic_temperature_k"))
        added_mos = _safe_int(scf_values.get("scf_added_mos"))
        ot_minimizer = str(scf_values.get("ot_minimizer") or "").strip() or None
        ot_preconditioner = str(scf_values.get("ot_preconditioner") or "").strip() or None
        ot_linesearch = str(scf_values.get("ot_linesearch") or "").strip() or None
        ot_energy_gap = _safe_float(scf_values.get("ot_energy_gap"))
        diag_alpha = _safe_float(scf_values.get("diag_alpha"))
        diag_mixing_method = str(scf_values.get("diag_mixing_method") or "").strip() or None
        diag_nbuffer = _safe_int(scf_values.get("diag_nbuffer"))
        scf_late_rise = bool(scf_values.get("scf_late_rise_detected"))
        if scf_method_conflict:
            reasons.append("SCF method markers conflict between OT and diagonalization, so the solver identity should be cleaned up before trusting method-specific advice.")
            why_items.append(
                _why_item(
                    "SCF Method Conflict",
                    measured="OT and DIAG markers both detected",
                    detail="The current output exposes conflicting SCF method markers, which usually means the setup or echoed input should be checked before tuning parameters.",
                    suggestion=_priority_suggestion(
                        "If the system needs partial occupations, keep DIAG + SMEARING and remove OT-specific assumptions.",
                        "If it is a wide-gap insulator, keep OT and strip DIAG-only mixing settings.",
                    ),
                    status="warning",
                )
            )
        if scf_not_converged > 0:
            reason = "At least one SCF cycle did not converge, so the downstream forces and energies are not trustworthy."
            if scf_method == "ot" and scf_diag_mode == "ot_energy_rise":
                reason = "OT SCF is explicitly raising energy while also failing to converge, which is a severe instability for direct minimization."
            elif scf_method == "ot" and scf_diag_mode == "ot_density_oscillation":
                reason = "OT SCF is not converging and the density sequence is oscillating, which is consistent with DIIS instability."
            elif scf_method == "ot" and scf_diag_mode == "ot_density_stagnation":
                reason = "OT SCF is not converging and the density change has stalled above EPS_SCF."
            elif scf_method == "diag" and scf_diag_mode == "diag_charge_sloshing":
                reason = "Diagonalization SCF is not converging and the oscillation pattern looks like charge sloshing."
            elif scf_method == "diag" and scf_diag_mode == "diag_oscillatory_diverging":
                reason = "Diagonalization SCF is not converging and the oscillation amplitude is still growing."
            reasons.append(reason)
            why_items.append(
                _why_item(
                    "SCF Not Converged",
                    measured=f"{scf_not_converged} unconverged cycle(s)",
                    thresholds="any occurrence is severe",
                    detail=reason,
                    suggestion=_priority_suggestion(
                        (
                            f"Switch OT MINIMIZER {ot_minimizer or 'DIIS'} -> CG or retune PRECONDITIONER {ot_preconditioner or '-'}."
                            if scf_method == "ot"
                            else (
                                f"Reduce ALPHA from {diag_alpha:.3f} and use {diag_mixing_method or 'BROYDEN_MIXING'} with a larger buffer."
                                if scf_method == "diag" and diag_alpha is not None
                                else "Reduce mixing aggressiveness and recheck SMEARING / ADDED_MOS."
                            )
                        ),
                        (
                            f"Retune LINESEARCH {ot_linesearch or '-'} or add ENERGY_GAP {max(ot_energy_gap or 0.05, 0.05):.2f} if this is a small-gap OT case."
                            if scf_method == "ot"
                            else (
                                f"Increase ADDED_MOS beyond {added_mos} and keep SMEARING in a reasonable range."
                                if scf_method == "diag" and added_mos > 0
                                else "Recheck spin, charge, and starting guess together."
                            )
                        ),
                    ),
                    status="warning",
                )
            )
        elif scf_diag_mode or scf_mode in {"oscillatory_converged", "oscillatory_unconverged", "oscillatory_in_progress", "monotonic_slow"} or scf_outliers > 0 or scf_late_rise:
            reason = None
            title = None
            suggestion = None
            if scf_method == "ot":
                if scf_diag_mode == "ot_energy_rise":
                    title = "OT Energy Rise"
                    reason = "OT SCF energy is rising, which should not happen for a healthy direct-minimization solve."
                    suggestion = _priority_suggestion(
                        f"Reduce LINESEARCH / STEPSIZE first{f' (current {ot_linesearch})' if ot_linesearch else ''}.",
                        "If that is insufficient, tighten EPS_DEFAULT.",
                        "If the system actually needs partial occupations, switch to diagonalization.",
                    )
                elif scf_diag_mode == "ot_density_oscillation":
                    title = "OT Density Oscillation"
                    reason = "OT density changes are oscillating, which is consistent with DIIS subspace instability."
                    suggestion = _priority_suggestion(
                        f"Switch OT MINIMIZER {ot_minimizer or 'DIIS'} -> CG.",
                        f"Retune PRECONDITIONER {ot_preconditioner or '-'} before spending more walltime.",
                        "If this is a small-gap case, add a modest ENERGY_GAP.",
                    )
                elif scf_diag_mode == "ot_density_stagnation":
                    title = "OT Density Stagnation"
                    reason = "OT density changes have stopped decaying above EPS_SCF, so the solve is trapped in a stagnant regime."
                    suggestion = _priority_suggestion(
                        f"Switch OT MINIMIZER {ot_minimizer or 'DIIS'} -> CG.",
                        "Rebuild a better starting guess or restart from the last stable structure.",
                        "If this is a small-gap case, add or increase ENERGY_GAP.",
                    )
                elif scf_diag_mode == "ot_slow" or scf_outliers > 0:
                    title = "OT Slow Convergence"
                    reason = "OT SCF is converging, but the iteration count is already in the slow-convergence regime."
                    suggestion = _priority_suggestion(
                        f"Retune PRECONDITIONER {ot_preconditioner or '-'} first.",
                        f"If OT MINIMIZER is {ot_minimizer or 'DIIS'}, try CG for robustness.",
                        "Only keep spending walltime if the ionic trajectory is otherwise healthy.",
                    )
            elif scf_method == "diag":
                if scf_diag_mode == "diag_charge_sloshing":
                    title = "Charge Sloshing"
                    reason = "Diagonalization SCF shows classic charge sloshing: near-two-step oscillation without meaningful amplitude decay."
                    suggestion = _priority_suggestion(
                        f"Reduce ALPHA from {diag_alpha:.3f}." if diag_alpha is not None else "Reduce ALPHA first.",
                        f"Use {diag_mixing_method or 'BROYDEN_MIXING'} with a larger buffer ({diag_nbuffer or 8} -> {max(diag_nbuffer or 8, 15)}).",
                        "Raise SMEARING temperature moderately and increase ADDED_MOS if the system is metallic or near-metallic.",
                    )
                elif scf_diag_mode == "diag_oscillatory_diverging":
                    title = "DIAG Oscillation Growth"
                    reason = "Diagonalization SCF oscillations are growing instead of damping out."
                    suggestion = _priority_suggestion(
                        f"Reduce ALPHA from {diag_alpha:.3f}." if diag_alpha is not None else "Reduce ALPHA first.",
                        f"Switch to {diag_mixing_method or 'BROYDEN_MIXING'} and increase the history buffer.",
                        "Recheck SMEARING and ADDED_MOS before retrying.",
                    )
                elif scf_diag_mode == "diag_oscillatory_converging":
                    title = "DIAG Oscillatory Convergence"
                    reason = "Diagonalization SCF is oscillatory but still damping toward convergence."
                    suggestion = _priority_suggestion(
                        "This is often acceptable, but reduce ALPHA if the oscillation amplitude stays large.",
                        "Keep watching whether walltime and ionic stability also degrade.",
                    )
                elif scf_diag_mode == "diag_slow" or scf_outliers > 0:
                    title = "DIAG Slow Convergence"
                    reason = "Diagonalization SCF is converging too slowly for the current setup."
                    suggestion = _priority_suggestion(
                        f"If ALPHA is very small ({diag_alpha:.3f}), increase it slightly." if diag_alpha is not None and diag_alpha < 0.2 else "Retune ALPHA first.",
                        "If ADDED_MOS is tight, increase it before rerunning.",
                        "If this is a wide-gap insulator, consider switching to OT.",
                    )
            if title is None:
                title = "SCF Convergence Pattern"
                reason = (
                    "The current ionic step is still inside SCF, so keep watching until this step finishes."
                    if (task_id.startswith("geo_opt_") or task_id.startswith("cell_opt_")) and scf_status == "running"
                    else "SCF is technically proceeding, but the iteration pattern already shows oscillation, slow decay, or outlier cycles."
                )
                suggestion = None if (task_id.startswith("geo_opt_") or task_id.startswith("cell_opt_")) and scf_status == "running" else _priority_suggestion(
                    "Keep watching this step before changing the SCF setup.",
                    "If the same pattern repeats over later ionic steps, then tune the electronic solver.",
                )
            reasons.append(reason)
            why_items.append(
                _why_item(
                    title,
                    measured=(
                        (f"method={scf_method}" if scf_method else f"pattern={_format_non_aimd_scf_pattern(scf_mode)}")
                        + (f" · diagnostic={scf_diag_mode}" if scf_diag_mode else "")
                        + (
                            f" · current={scf_last_steps} iter"
                            if scf_status == "running" and scf_last_steps > 0
                            else (
                                f" · μ={scf_mean:.1f} ± {scf_std:.1f} iter"
                                if scf_mean is not None and scf_std is not None
                                else ""
                            )
                        )
                        + (f" · outliers={scf_outliers}" if scf_outliers > 0 else "")
                    ),
                    detail=reason,
                    suggestion=suggestion,
                    status="watch" if shared.status == "warn" else "healthy",
                )
            )
        if scf_method == "diag":
            if smearing_enabled is False:
                reasons.append("Diagonalization is running without an explicit SMEARING setup, which is a poor default for metallic or near-metallic cases.")
                why_items.append(
                    _why_item(
                        "SMEARING Setup",
                        measured="SMEARING missing",
                        detail="For diagonalization workflows, missing SMEARING is a common cause of unstable or misleading convergence on metallic-risk systems.",
                        suggestion=_priority_suggestion(
                            "Enable SMEARING before rerunning.",
                            "Start with a moderate electronic temperature rather than an extreme value.",
                        ),
                        status="warning",
                    )
                )
            elif electronic_temperature is not None and (electronic_temperature < 100.0 or electronic_temperature > 1000.0):
                reasons.append("The current SMEARING temperature is outside the usual stable range for diagonalization-based SCF.")
                why_items.append(
                    _why_item(
                        "SMEARING Temperature",
                        measured=f"{electronic_temperature:.1f} K",
                        detail="Very low SMEARING temperatures under-smooth the Fermi surface, while very high values can distort occupations.",
                        suggestion=_priority_suggestion(
                            "Keep ELECTRONIC_TEMPERATURE roughly in the 100-1000 K range unless you have a specific reason not to.",
                            "If charge sloshing is present, increase it moderately rather than jumping to extreme values.",
                        ),
                        status="watch",
                    )
                )
            if added_mos > 0 and added_mos < 10:
                reasons.append("ADDED_MOS looks small for a diagonalization-based workflow, so the unoccupied-state buffer may be too tight.")
                why_items.append(
                    _why_item(
                        "ADDED_MOS Buffer",
                        measured=f"ADDED_MOS={added_mos}",
                        detail="When DIAG convergence is slow or oscillatory, too-small ADDED_MOS is a common bottleneck.",
                        suggestion=_priority_suggestion(
                            f"Increase ADDED_MOS beyond {added_mos}.",
                            "Re-evaluate convergence before changing more expensive settings.",
                        ),
                        status="watch",
                    )
                )
        if outer_scf_total > 3:
            reasons.append("OUTER_SCF is being triggered repeatedly, which means the inner SCF setup is no longer sufficient.")
            why_items.append(
                _why_item(
                    "OUTER_SCF Activity",
                    measured=(
                        f"{outer_scf_total} trigger(s)"
                        + (f" · {outer_scf_fraction * 100.0:.1f}% of cycles" if outer_scf_fraction is not None else "")
                    ),
                    detail="Occasional OUTER_SCF use can be acceptable, but repeated triggering means the inner solve is under-configured for the current structures.",
                    suggestion=_priority_suggestion(
                        "Increase inner MAX_SCF first.",
                        "Then retune OT / mixing parameters before letting walltime grow further.",
                    ),
                    status="watch",
                )
            )
        if scf_late_rise and (task_id.startswith("geo_opt_") or task_id.startswith("cell_opt_")):
            reasons.append("Late optimization steps are demanding more SCF work again, so the ionic path may be moving into a harder electronic region.")
            why_items.append(
                _why_item(
                    "Late SCF Re-Hardening",
                    measured=(
                        f"baseline μ={(_safe_float(scf_values.get('scf_late_rise_baseline_mean')) or 0.0):.1f}"
                        + f" → late μ={(_safe_float(scf_values.get('scf_late_rise_late_mean')) or 0.0):.1f} iter"
                        + (
                            f" · from step {int(_safe_int(scf_values.get('scf_late_rise_start_step')))}"
                            if _safe_int(scf_values.get("scf_late_rise_start_step")) > 0
                            else ""
                        )
                    ),
                    thresholds="late-window SCF mean rises above the stabilized baseline with a positive late slope",
                    detail="Early GEO_OPT steps can be electronically harder. The warning here is specifically that SCF effort rises again after the optimization should already be settling.",
                    suggestion=_priority_suggestion(
                        "Inspect the late-step structures and forces before spending more walltime.",
                        "If the geometry is bouncing, reduce TRUST_RADIUS / MAX_STEP_SIZE or switch the optimizer.",
                        "If only SCF gets harder, retune the electronic setup from the last stable structure.",
                    ),
                    status="watch",
                )
            )

    geo = metric_map.get("geo_opt_diagnostics")
    if geo is not None:
        geo_values = geo.values
        current_step = _safe_int(geo_values.get("current_step"))
        unconverged = list(geo_values.get("latest_unconverged_metrics") or [])
        energy_pattern = str(geo_values.get("energy_pattern") or "").strip()
        latest_unconverged_metrics = list(unconverged)
        latest_energy_pattern = energy_pattern or None
        if geo_values.get("latest_all_converged") is False and report.status in {"STOP_RECOMMENDED", "FAILED"}:
            reasons.append("Geometry optimization hit its step budget without satisfying all ionic convergence criteria.")
            suggestion = _priority_suggestion(
                "Try a different optimizer order, for example BFGS -> LBFGS -> CG.",
                "If the starting structure is far from equilibrium, do a coarse pre-relaxation before the tight run.",
            )
            if unconverged == ["max_gradient"]:
                suggestion = _priority_suggestion(
                    "Inspect the highest-force atom first and manually nudge the local geometry if needed.",
                    "If the force remains localized, rebuild a better initial structure before retrying.",
                )
            elif unconverged == ["max_displacement"]:
                suggestion = _priority_suggestion(
                    "Reduce TRUST_RADIUS or MAX_STEP_SIZE before retrying.",
                    "The forces are already small; step control is the more likely bottleneck here.",
                )
            why_items.append(
                _why_item(
                    "Optimization Not Converged",
                    measured=f"step {current_step or '-'} · unconverged metrics: {', '.join(unconverged) or '-'}",
                    thresholds="all displacement / gradient checks must be YES",
                    detail="For GEO_OPT the ionic convergence criteria are the primary stop condition, not just whether the program ended normally.",
                    suggestion=suggestion,
                    status="warning",
                )
            )
        if energy_pattern == "oscillation":
            reasons.append("The optimization energy is oscillating, which usually means the step is too aggressive or the SCF quality is not stable enough.")
            why_items.append(
                _why_item(
                    "Energy Oscillation",
                    measured=f"oscillation ratio {(_safe_float(geo_values.get('energy_oscillation_ratio')) or 0.0):.2f}",
                    thresholds="sign-change ratio > 0.4",
                    detail="Alternating positive/negative ionic energy changes usually means the optimizer is bouncing around the local basin.",
                    suggestion=_priority_suggestion(
                        "If SCF also looks stressed, tighten the electronic solve first.",
                        "Otherwise reduce TRUST_RADIUS / MAX_STEP_SIZE and rerun from the last stable structure.",
                    ),
                    status="watch",
                )
            )
        elif energy_pattern == "spike":
            reasons.append("A large positive ionic energy jump was detected, so this step should be checked before trusting the run.")
            why_items.append(
                _why_item(
                    "Energy Spike",
                    measured=f"max ΔE {(_safe_float(geo_values.get('max_energy_increase_au')) or 0.0):.6f} a.u.",
                    thresholds="positive jump > 0.01 a.u.",
                    detail="This can come from an unconverged SCF step or from an optimizer step that jumped across the local basin.",
                    suggestion=_priority_suggestion(
                        "Check the matching SCF cycle first.",
                        "If SCF is fine, reduce the ionic step size before retrying.",
                    ),
                    status="warning",
                )
            )
        elif energy_pattern == "slowdown" or bool(geo_values.get("stall_detected")):
            reasons.append("The ionic convergence rate is flattening out, so the optimization is approaching a stalled regime.")
            why_items.append(
                _why_item(
                    "Convergence Stall",
                    measured=(
                        f"remaining ~ {(_safe_float(geo_values.get('remaining_steps_estimate')) or math.inf):.1f} step(s)"
                        if _safe_float(geo_values.get("remaining_steps_estimate")) is not None
                        else "rate near zero"
                    ),
                    thresholds="log-slope close to 0 or positive",
                    detail="When the convergence indicators stop decaying on a log scale, the optimizer is no longer making useful progress.",
                    suggestion=_priority_suggestion(
                        "Switch optimizer or restart from the current structure with a small random perturbation.",
                        "If this is a rough initial structure, relax once with looser thresholds before the final tight run.",
                    ),
                    status="watch",
                )
            )
        elif energy_pattern == "too_many_steps":
            reasons.append("The optimization is still descending, but it is taking unusually many ionic steps.")
            why_items.append(
                _why_item(
                    "Too Many Ionic Steps",
                    measured=f"step {current_step or '-'}",
                    thresholds="> 100 steps without convergence",
                    detail="This usually means the starting structure is still too far from the basin of attraction for a tight optimization.",
                    suggestion=_priority_suggestion(
                        "Do a coarse pre-relaxation first.",
                        "Then restart the tighter optimization from that pre-relaxed structure.",
                    ),
                    status="watch",
                )
            )

    cell = metric_map.get("cell_opt_diagnostics")
    if cell is not None:
        cell_values = cell.values
        volume_pattern = str(cell_values.get("volume_pattern") or "").strip()
        total_volume_change = _safe_float(cell_values.get("total_volume_change_ratio"))
        cutoff_ry = _safe_float(cell_values.get("cutoff_ry"))
        pulay_risk = str(cell_values.get("pulay_risk") or "").strip()
        if pulay_risk == "high":
            reasons.append("The CELL_OPT volume trend is strongly consistent with Pulay-stress risk at the current cutoff.")
            why_items.append(
                _why_item(
                    "Pulay Stress Risk",
                    measured=(
                        f"ΔV/V ≈ {((total_volume_change or 0.0) * 100.0):.2f}%"
                        + (f" · CUTOFF={cutoff_ry:.0f} Ry" if cutoff_ry is not None else "")
                    ),
                    thresholds="|ΔV/V| > 5% with CUTOFF < 800 Ry",
                    detail="A persistent one-direction cell drift at insufficient cutoff is the classic GPW Pulay-stress warning.",
                    suggestion=_priority_suggestion(
                        "Raise CUTOFF to at least 800 Ry before rerunning CELL_OPT.",
                        "If available for the task, prefer STRESS_TENSOR ANALYTICAL to reduce basis-set stress noise.",
                    ),
                    status="warning",
                )
            )
        elif volume_pattern in {"expanding", "shrinking", "oscillatory"}:
            reasons.append("The cell volume trend is still not behaving like a settled CELL_OPT trajectory.")
            why_items.append(
                _why_item(
                    "Volume Trend",
                    measured=(
                        f"pattern={volume_pattern}"
                        + (
                            f" · ΔV/V ≈ {((total_volume_change or 0.0) * 100.0):.2f}%"
                            if total_volume_change is not None
                            else ""
                        )
                    ),
                    thresholds="persistent one-direction drift or strong oscillation",
                    detail="Volume should gradually flatten toward zero drift in a healthy cell optimization.",
                    suggestion=_priority_suggestion(
                        (
                            "If cutoff is low, treat this as possible Pulay stress first."
                            if cutoff_ry is not None and cutoff_ry < 800
                            else "If cutoff already looks safe, the starting cell may simply be far from equilibrium."
                        ),
                        "If the cell is oscillating, reduce the cell-optimizer step size or use a gentler optimizer.",
                    ),
                    status="watch",
                )
            )
        if bool(cell_values.get("symmetry_broken")):
            reasons.append("The optimized cell is drifting away from the initial lattice symmetry class.")
            why_items.append(
                _why_item(
                    "Symmetry Drift",
                    measured=f"family={cell_values.get('symmetry_family') or '-'}",
                    thresholds="> 1% lattice mismatch or > 1° angular drift for a near-symmetric starting cell",
                    detail="This can be physical, but it is also a common sign of too-small supercells, biased starting disorder, or anisotropic stress handling.",
                    suggestion=_priority_suggestion(
                        "Inspect whether the initial structure or supercell size already biases the symmetry.",
                        "If symmetry should be preserved, consider KEEP_SYMMETRY or a larger supercell before retrying.",
                    ),
                    status="watch",
                )
            )

    band = metric_map.get("band_structure_diagnostics")
    if band is not None:
        band_values = band.values
        flat_near_fermi = _safe_int(band_values.get("flat_band_near_fermi_count"))
        continuity = _safe_int(band_values.get("continuity_issue_count"))
        band_gap = _safe_float(band_values.get("band_gap"))
        if flat_near_fermi > 0:
            reasons.append("The band structure contains unusually flat states close to the Fermi window.")
            why_items.append(
                _why_item(
                    "Flat Bands Near Fermi",
                    measured=f"{flat_near_fermi} near-flat band(s)",
                    thresholds="bandwidth < 0.001 eV within the near-Fermi window",
                    detail="A few flat deep-core bands are fine; many flat states near the Fermi level usually deserve a basis / pseudopotential sanity check.",
                    suggestion=_priority_suggestion(
                        "Check whether the basis and pseudopotential match the intended valence setup.",
                        "If needed, rerun a comparison with a larger basis before trusting the near-gap physics.",
                    ),
                    status="watch",
                )
            )
        if continuity > 0:
            reasons.append("Neighboring k-points show large band-energy jumps along the chosen path.")
            why_items.append(
                _why_item(
                    "Band Continuity Jumps",
                    measured=f"{continuity} jump(s) > 0.5 eV",
                    thresholds="neighbor jump > 0.5 eV",
                    detail="This is often a path-labeling or band-crossing issue rather than a fatal computation error, but it should be checked before plotting.",
                    suggestion=_priority_suggestion(
                        "Inspect the affected k-path segment before using the plot.",
                        "If the path crosses a Brillouin-zone boundary, verify the path construction and band indexing.",
                    ),
                    status="watch",
                )
            )
        if band_gap is not None:
            reasons.append(f"Extracted band gap is {band_gap:.3f} eV ({band_values.get('gap_kind') or 'unclassified'}).")

    dos = metric_map.get("dos_diagnostics")
    if dos is not None:
        dos_values = dos.values
        roughness = _safe_float(dos_values.get("roughness_ratio"))
        if roughness is not None and roughness > 0.2:
            reasons.append("The DOS curve is too jagged to trust as a converged spectral shape.")
            why_items.append(
                _why_item(
                    "DOS Roughness",
                    measured=f"roughness ratio {roughness:.2f}",
                    thresholds="jump ratio > 2 or < 0.5 for > 20% of comparable adjacent points",
                    detail="This is a practical online proxy for insufficient k-point sampling or too coarse spectral resolution.",
                    suggestion=_priority_suggestion(
                        "Increase the k-point density before using this DOS for interpretation.",
                        "If the DOS file is already dense, check whether the issue is really the Brillouin-zone sampling rather than the broadening grid.",
                    ),
                    status="watch",
                )
            )
        top_pdos = list(dos_values.get("top_pdos_series_near_fermi") or [])
        if top_pdos:
            dominant = ", ".join(str(item.get("series_label") or "-") for item in top_pdos[:3])
            reasons.append(f"Top PDOS contributors near Fermi: {dominant}.")

    vib = metric_map.get("vibrational_diagnostics")
    if vib is not None:
        vib_values = vib.values
        completed = _safe_int(vib_values.get("completed_displacements"))
        expected = _safe_int(vib_values.get("expected_displacements"))
        failed_disp = list(vib_values.get("failed_displacements") or [])
        if vib_values.get("incomplete_after_success"):
            reasons.append("The vibrational job ended, but the finite-difference displacement set or final frequency list is incomplete.")
            why_items.append(
                _why_item(
                    "Incomplete Vibrational Run",
                    measured=f"{completed} / {expected or '-'} displacement(s) completed",
                    thresholds="all expected displacements and 3N frequencies must be present after completion",
                    detail="Finite-difference frequencies need a complete Hessian build. A clean program end does not help if the displacement set is incomplete.",
                    suggestion=_priority_suggestion(
                        "Increase walltime and rerun the full vibrational job.",
                        "If the run repeatedly stops at similar progress, check memory and replica parallelism as well.",
                    ),
                    status="warning",
                )
            )
        if failed_disp:
            preview = ", ".join(
                f"atom {item.get('atom_index')} {item.get('direction_index')}{item.get('displacement_sign')}"
                for item in failed_disp[:4]
            )
            reasons.append("At least one displaced single-point SCF failed, so the Hessian is contaminated.")
            why_items.append(
                _why_item(
                    "Displacement SCF Failure",
                    measured=f"{len(failed_disp)} failed displacement(s){' · ' + preview if preview else ''}",
                    thresholds="any failed displaced SCF is severe",
                    detail="Unlike AIMD sampling, each displaced force directly enters the Hessian. One failed displacement can corrupt multiple vibrational modes.",
                    suggestion=_priority_suggestion(
                        "Fix the SCF setup before trusting any frequency from this run.",
                        "After retuning SCF, rerun the full finite-difference job rather than mixing partial Hessians.",
                    ),
                    status="warning",
                )
            )
        structure_severity = str(vib_values.get("structure_unoptimized_severity") or "").strip()
        initial_max_force = _safe_float(vib_values.get("initial_max_force"))
        if structure_severity in {"warning", "severe"}:
            reasons.append("The starting structure still carries residual force, so the vibrational result may not represent a true stationary point.")
            why_items.append(
                _why_item(
                    "Structure Not Fully Optimized",
                    measured=f"max force {initial_max_force:.6e} Ha/Bohr" if initial_max_force is not None else "-",
                    thresholds="warning > 4.5E-4 · severe > 1.0E-3 Ha/Bohr",
                    detail="Vibrational analysis assumes a stationary point. Residual force biases the Hessian and is a classic cause of spurious small imaginary modes.",
                    suggestion=_priority_suggestion(
                        "Re-run GEO_OPT with tighter force convergence before recomputing frequencies.",
                        "If the structure is already close, displace along the suspicious low mode and optimize again.",
                    ),
                    status="warning" if structure_severity == "severe" else "watch",
                )
            )
        dx_bohr = _safe_float(vib_values.get("dx_bohr"))
        if str(vib_values.get("dx_severity") or "") == "warning":
            reasons.append("The finite-difference displacement size is outside the usual stable window.")
            why_items.append(
                _why_item(
                    "Displacement Step Size",
                    measured=f"DX ≈ {dx_bohr:.4f} bohr" if dx_bohr is not None else "-",
                    thresholds="recommended 0.005 to 0.02 bohr",
                    detail="Too small a displacement amplifies numerical noise; too large a displacement pushes the calculation into the anharmonic region.",
                    suggestion=_priority_suggestion(
                        "Use a displacement around 0.01 bohr unless you have a system-specific reason not to.",
                        "If energies are asymmetric as well, treat the current DX as untrustworthy.",
                    ),
                    status="watch",
                )
            )
        severe_asym = _safe_int(vib_values.get("severe_energy_asymmetry_count"))
        mild_asym = _safe_int(vib_values.get("mild_energy_asymmetry_count"))
        if severe_asym > 0 or mild_asym > 0:
            severity = "warning" if severe_asym > 0 else "watch"
            reasons.append("Some +/- displacement pairs are energetically asymmetric, which weakens the finite-difference Hessian quality.")
            why_items.append(
                _why_item(
                    "Displacement Energy Asymmetry",
                    measured=f"severe={severe_asym} · mild={mild_asym}",
                    thresholds="mild > 0.1 · severe > 0.3 asymmetry ratio",
                    detail="Strong +dx / -dx asymmetry usually means the structure is not centered on a minimum, DX is too large, or the displaced SCFs land in different electronic states.",
                    suggestion=_priority_suggestion(
                        "If the structure still has residual force, optimize it first.",
                        "Otherwise reduce DX and tighten SCF so the +/- branches stay on the same electronic surface.",
                    ),
                    status=severity,
                )
            )
        large_imag = _safe_int(vib_values.get("large_imaginary_mode_count"))
        small_imag = _safe_int(vib_values.get("small_imaginary_mode_count"))
        imag_count = _safe_int(vib_values.get("imaginary_mode_count"))
        if imag_count > 0 or bool(vib_values.get("transition_state_mismatch")):
            reasons.append(f"Detected {imag_count} imaginary mode(s) in the vibrational spectrum.")
            suggestion = _priority_suggestion(
                "If this should be a minimum, displace along the imaginary mode and re-optimize.",
                "If this should be a transition state, verify that exactly one imaginary mode remains.",
            )
            status = "watch"
            if bool(vib_values.get("transition_state_mismatch")) or large_imag > 0 or imag_count > 1:
                status = "warning"
            why_items.append(
                _why_item(
                    "Imaginary Frequencies",
                    measured=f"imaginary={imag_count} · small={small_imag} · large={large_imag}",
                    thresholds="minimum: 0 real imaginary modes beyond numerical zero; transition state: exactly 1",
                    detail="Small imaginary modes often come from incomplete optimization; large or multiple imaginary modes usually mean the structure is not at the intended stationary point.",
                    suggestion=suggestion,
                    status=status,
                )
            )
        if bool(vib_values.get("zero_mode_count_warning")):
            reasons.append("The number of quasi-zero modes is larger than expected for this molecular geometry.")
            why_items.append(
                _why_item(
                    "Zero-Mode Count",
                    measured=f"quasi-zero={_safe_int(vib_values.get('quasi_zero_mode_count'))} · expected ≤ {_safe_int(vib_values.get('expected_zero_modes'))}",
                    thresholds="periodic systems expect <=3 quasi-zero modes; molecules expect <=5/6 depending on linearity",
                    detail="Excess quasi-zero modes are usually another sign that the structure is not properly optimized or the Hessian quality is poor.",
                    suggestion=_priority_suggestion(
                        "Tighten the geometry optimization and recompute the vibrational job.",
                        "If the molecule is nearly linear, verify that the linear/nonlinear classification itself is sensible.",
                    ),
                    status="watch",
                )
            )
        if bool(vib_values.get("frequency_distribution_warning")):
            reasons.append("The positive-frequency distribution looks physically suspicious for the current composition.")
            why_items.append(
                _why_item(
                    "Frequency Distribution",
                    measured=f"min={(_safe_float(vib_values.get('min_frequency_cm-1')) or 0.0):.1f} · max={(_safe_float(vib_values.get('max_frequency_cm-1')) or 0.0):.1f} cm^-1",
                    thresholds="non-H systems should not show extreme > 4000 cm^-1 stretches; nontrivial systems should not collapse below ~100 cm^-1",
                    detail="This is a coarse chemistry sanity check to catch obviously distorted structures or numerical setup problems.",
                    suggestion=_priority_suggestion(
                        "Inspect the shortest interatomic distances if an unexpectedly high frequency appears.",
                        "If every frequency is too soft, recheck DX, units, and the stationary-point quality.",
                    ),
                    status="watch",
                )
            )
        if bool(vib_values.get("zero_mode_intensity_warning")) or _safe_int(vib_values.get("negative_intensity_count")) > 0:
            reasons.append("IR/Raman intensity behavior near zero-frequency modes looks numerically suspicious.")
            why_items.append(
                _why_item(
                    "IR/Raman Intensity Check",
                    measured=(
                        f"zero-mode IR warnings={1 if vib_values.get('zero_mode_intensity_warning') else 0}"
                        + f" · negative intensities={_safe_int(vib_values.get('negative_intensity_count'))}"
                    ),
                    thresholds="zero-frequency translational/rotational modes should have near-zero intensity; intensities should never be negative",
                    detail="Non-zero intensity on translational/rotational modes is another common symptom of incomplete optimization or symmetry leakage.",
                    suggestion=_priority_suggestion(
                        "Fix the stationary-point quality before over-interpreting intensities.",
                        "If all intensities are exactly zero, also verify that intensity printing was requested as intended.",
                    ),
                    status="watch",
                )
            )
        if bool(vib_values.get("thermo_warning")):
            reasons.append("The harmonic thermodynamic quantities should be treated with caution for this vibrational result.")
            why_items.append(
                _why_item(
                    "Thermodynamic Consistency",
                    measured=(
                        f"ZPE={(_safe_float(vib_values.get('zero_point_energy_kj_mol')) or 0.0):.3f} kJ/mol"
                        + (
                            f" · S={(_safe_float(vib_values.get('entropy_j_mol_k')) or 0.0):.3f} J/mol/K"
                            if vib_values.get("entropy_j_mol_k") is not None
                            else ""
                        )
                    ),
                    thresholds="ZPE > 0 and entropy > 0; imaginary modes weaken harmonic thermodynamics",
                    detail="If imaginary modes remain, CP2K-style harmonic thermodynamics omit those unstable directions and can underestimate the true contribution.",
                    suggestion=_priority_suggestion(
                        "Use the thermodynamics only after removing spurious imaginary modes.",
                        "If the system is intentionally a transition state, treat these values as qualitative rather than final.",
                    ),
                    status="watch",
                )
            )

    if not reasons:
        reasons = [str(item) for item in report.reasons] or ["Structured non-AIMD checks look healthy."]
    if not why_items and report.status in {"STOP_RECOMMENDED", "FAILED"}:
        why_items.append(
            _why_item(
                "Structured Monitor Trigger",
                measured=report.status,
                detail="The task-specific structured monitor raised a stop-level condition even though no more specific evidence card was synthesized.",
                status="warning",
            )
        )
    why_items = _sort_non_aimd_why_items(why_items)
    diagnostic_entries = []
    for item in why_items:
        title = str(item.get("title") or "").strip()
        diag_id = _non_aimd_diagnostic_id_for_why_item(
            title,
            scf_method=scf_method,
            scf_diag_mode=scf_diag_mode,
            unconverged_metrics=latest_unconverged_metrics,
            energy_pattern=latest_energy_pattern,
        )
        if not diag_id:
            continue
        diagnostic_entries.append(
            _non_aimd_diag_entry(
                diag_id,
                status=str(item.get("status") or "watch"),
                summary=str(item.get("measured") or title),
                evidence=str(item.get("thresholds") or "").strip() or None,
                conclusion=str(item.get("detail") or "").strip() or None,
                suggestion=str(item.get("suggestion") or "").strip() or None,
            )
        )
    if report.status == "FINISHED_OK" and not diagnostic_entries and (task_id.startswith("geo_opt_") or task_id.startswith("cell_opt_")):
        diagnostic_entries.append(
            _non_aimd_diag_entry(
                "geo_success",
                status="healthy",
                summary="All ionic convergence checks are satisfied.",
                conclusion="The latest optimization step satisfies the available convergence criteria.",
            )
        )
    health_message = _spec_health_message(report.status, mapped["recommendation"], reasons, run_status=run_status)
    return {
        "health_state": mapped["health_state"],
        "recommendation": mapped["recommendation"],
        "reasons": reasons,
        "why_items": why_items,
        "diagnostics": _build_non_aimd_diagnostics(diagnostic_entries),
        "health_message": health_message,
    }


def _sort_non_aimd_why_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    order = {
        "SCF Not Converged": 0,
        "SCF Method Conflict": 1,
        "OT Energy Rise": 2,
        "OT Density Oscillation": 3,
        "OT Density Stagnation": 4,
        "OT Slow Convergence": 5,
        "Charge Sloshing": 6,
        "DIAG Oscillation Growth": 7,
        "DIAG Oscillatory Convergence": 8,
        "DIAG Slow Convergence": 9,
        "SMEARING Setup": 10,
        "SMEARING Temperature": 11,
        "ADDED_MOS Buffer": 12,
        "OUTER_SCF Activity": 13,
        "SCF Convergence Pattern": 14,
        "Late SCF Re-Hardening": 15,
        "Optimization Not Converged": 16,
        "Energy Spike": 17,
        "Energy Oscillation": 18,
        "Convergence Stall": 19,
        "Pulay Stress Risk": 20,
        "Volume Trend": 21,
        "Symmetry Drift": 22,
        "Flat Bands Near Fermi": 23,
        "Band Continuity Jumps": 24,
        "DOS Roughness": 25,
        "Too Many Ionic Steps": 26,
        "Incomplete Vibrational Run": 27,
        "Displacement SCF Failure": 28,
        "Structure Not Fully Optimized": 29,
        "Displacement Step Size": 30,
        "Displacement Energy Asymmetry": 31,
        "Imaginary Frequencies": 32,
        "Zero-Mode Count": 33,
        "Frequency Distribution": 34,
        "IR/Raman Intensity Check": 35,
        "Thermodynamic Consistency": 36,
        "Structured Monitor Trigger": 99,
    }
    return sorted(items, key=lambda item: order.get(str(item.get("title") or ""), 50))


def _spec_report_to_live_health(status: str) -> dict[str, str | None]:
    mapping = {
        "FINISHED_OK": {"health_state": "healthy", "recommendation": "continue"},
        "RUNNING_HEALTHY": {"health_state": "healthy", "recommendation": "continue"},
        "RUNNING_WARN": {"health_state": "watch", "recommendation": "continue_watch"},
        "STOP_RECOMMENDED": {"health_state": "warning", "recommendation": "inspect_or_stop"},
        "STALLED_HARD": {"health_state": "stalled", "recommendation": "inspect_or_stop"},
        "FAILED": {"health_state": "failed", "recommendation": "stop_and_debug"},
    }
    return mapping.get(status, {"health_state": "warning", "recommendation": "inspect_or_stop"})


def _spec_health_message(status: str, recommendation: str | None, reasons: list[str], *, run_status: str) -> str:
    if status == "FINISHED_OK" and str(run_status).lower() == "running":
        lead = "Task outputs satisfy FINISHED_OK criteria; waiting for scheduler completion."
        if reasons:
            return f"{lead} {reasons[0]}"
        return lead
    return _derive_health_message(recommendation, reasons)


def _spec_progress_marker(live: dict[str, Any]) -> int:
    for key in ("progress_current", "current_step", "opt_step", "scf_iteration"):
        value = _safe_int(live.get(key))
        if value > 0:
            return value
    return 0
