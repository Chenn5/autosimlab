from __future__ import annotations

import copy
import fnmatch
import io
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import webbrowser
import zipfile
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime
from email.parser import BytesParser
from email.policy import default as email_policy
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from typing import Any, Callable
import errno
import urllib.error
import urllib.request
from urllib.parse import parse_qs, quote, unquote, urlparse

from .automation import AutomationService, DuplicateRunError, ImportedRunSpec, RunSpec, default_runs_db_path
from .cp2k import (
    Cp2kLaunchService,
    Cp2kTaskPreparationService,
    Cp2kTaskRepository,
    PreparedStructure,
    build_render_context,
    default_poisson_solver_for_periodicity,
)
from .job_templates import (
    normalize_walltime_for_scheduler,
    recommend_software_template,
    render_generated_script,
    supported_templates,
    template_defaults,
    template_library_payload,
    validate_generated_inputs,
)
from .models import AppConfig, EnsureResult, Target
from .monitoring import (
    delete_monitor_schema,
    monitor_library_payload,
    monitor_schema_records,
    preview_task_definition,
    upsert_monitor_schema,
)
from .orchestrator import AutoSimLabBroker
from .scheduler import infer_scheduler, task_profile_recommendation
from .system import app_data_root, dumps_json
from .cp2k.context import default_qs_extrapolation_settings
import yaml


EXCLUDED_UPLOAD_FILE_PATTERNS = (
    "*.out",
    "*.err",
    "slurm-*",
    "core*",
    ".DS_Store",
)
EXCLUDED_UPLOAD_DIR_NAMES = {
    "__pycache__",
    ".pytest_cache",
}


class DashboardRequestError(RuntimeError):
    def __init__(self, message: str, *, status: HTTPStatus, payload: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.payload = payload or {}


def _log_terminal_exception(context: str, exc: BaseException) -> None:
    print(f"[autosimlab] {context}", file=sys.stderr)
    traceback.print_exception(type(exc), exc, exc.__traceback__, file=sys.stderr)
    sys.stderr.flush()


def _is_client_disconnect_error(exc: BaseException) -> bool:
    if isinstance(exc, (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
        return True
    return isinstance(exc, OSError) and exc.errno in {
        errno.EPIPE,
        errno.ECONNRESET,
        errno.ECONNABORTED,
    }


def _send_response_bytes(
    handler: BaseHTTPRequestHandler,
    *,
    body: bytes,
    status: HTTPStatus,
    content_type: str,
    cache_control: str,
    pragma: str | None = None,
) -> None:
    try:
        handler.send_response(status)
        handler.send_header("Content-Type", content_type)
        handler.send_header("Cache-Control", cache_control)
        if pragma is not None:
            handler.send_header("Pragma", pragma)
        handler.send_header("Content-Length", str(len(body)))
        handler.end_headers()
        handler.wfile.write(body)
    except OSError as exc:
        if _is_client_disconnect_error(exc):
            return
        raise


@dataclass
class DashboardSessionController:
    heartbeat_interval_seconds: float = 2.0
    heartbeat_timeout_seconds: float = 20.0
    disconnect_grace_seconds: float = 5.0
    startup_timeout_seconds: float = 60.0
    stop_server_on_timeout: bool = True
    started_at: float = field(default_factory=time.monotonic)
    last_heartbeat_at: float | None = None
    disconnect_requested_at: float | None = None
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _session_seen_heartbeat: bool = field(default=False, init=False, repr=False)
    _timeout_consumed: bool = field(default=False, init=False, repr=False)

    def record_heartbeat(self, *, now: float | None = None) -> None:
        stamp = time.monotonic() if now is None else now
        with self._lock:
            self.last_heartbeat_at = stamp
            self.disconnect_requested_at = None
            self._session_seen_heartbeat = True
            self._timeout_consumed = False

    def note_disconnect(self, *, now: float | None = None) -> None:
        stamp = time.monotonic() if now is None else now
        with self._lock:
            if self.last_heartbeat_at is not None:
                self.disconnect_requested_at = stamp

    def should_stop(self, *, now: float | None = None) -> bool:
        stamp = time.monotonic() if now is None else now
        with self._lock:
            if not self.stop_server_on_timeout:
                return False
            return self._timed_out_locked(stamp)

    def consume_timeout(self, *, now: float | None = None) -> bool:
        stamp = time.monotonic() if now is None else now
        with self._lock:
            if self._timeout_consumed:
                return False
            if not self.stop_server_on_timeout and not self._session_seen_heartbeat:
                return False
            if not self._timed_out_locked(stamp):
                return False
            self._timeout_consumed = True
            if not self.stop_server_on_timeout:
                self.started_at = stamp
                self.last_heartbeat_at = None
                self.disconnect_requested_at = None
                self._session_seen_heartbeat = False
            return True

    def bootstrap_script(self) -> str:
        heartbeat_ms = max(int(self.heartbeat_interval_seconds * 1000), 1000)
        return (
            "window.__AUTOSIMLAB_SESSION_ENABLED = true;"
            f"window.__AUTOSIMLAB_SESSION_HEARTBEAT_MS = {heartbeat_ms};"
        )

    def snapshot(self, *, now: float | None = None) -> dict[str, Any]:
        stamp = time.monotonic() if now is None else now
        with self._lock:
            return {
                "heartbeat_interval_seconds": self.heartbeat_interval_seconds,
                "heartbeat_timeout_seconds": self.heartbeat_timeout_seconds,
                "disconnect_grace_seconds": self.disconnect_grace_seconds,
                "startup_timeout_seconds": self.startup_timeout_seconds,
                "stop_server_on_timeout": self.stop_server_on_timeout,
                "seen_heartbeat": self._session_seen_heartbeat,
                "timeout_consumed": self._timeout_consumed,
                "timed_out": self._timed_out_locked(stamp),
                "started_age_seconds": max(0.0, stamp - self.started_at),
                "heartbeat_age_seconds": None if self.last_heartbeat_at is None else max(0.0, stamp - self.last_heartbeat_at),
                "disconnect_age_seconds": None
                if self.disconnect_requested_at is None
                else max(0.0, stamp - self.disconnect_requested_at),
            }

    def _timed_out_locked(self, stamp: float) -> bool:
        if self.last_heartbeat_at is None:
            return (stamp - self.started_at) >= self.startup_timeout_seconds
        if self.disconnect_requested_at is not None:
            return (stamp - self.disconnect_requested_at) >= self.disconnect_grace_seconds
        return (stamp - self.last_heartbeat_at) >= self.heartbeat_timeout_seconds


from .dashboard_ui import DASHBOARD_HTML


class DashboardService:
    def __init__(self, broker: AutoSimLabBroker) -> None:
        self.broker = broker
        self.config: AppConfig = broker.config
        self.automation = AutomationService(broker)
        self._cp2k_repo = Cp2kTaskRepository()
        self._cp2k_launch = Cp2kLaunchService(self._cp2k_repo)
        self._cp2k_prepare = Cp2kTaskPreparationService(self._cp2k_repo)
        self._cp2k_local_export_root = app_data_root() / "cp2k_local_exports"
        self._target_payload_cache: dict[str, dict[str, Any]] = {}
        self._target_payload_refreshing: set[str] = set()
        self._target_payload_lock = threading.Lock()
        self._target_payload_ttl_seconds = 15.0

    def list_targets(self) -> list[dict[str, Any]]:
        targets = [target for target in self.config.targets.values() if target.kind == "hpc"]
        for target in targets:
            self._schedule_target_payload_refresh(target.name)
        return [self._serialize_target(target) for target in sorted(targets, key=lambda item: item.name)]

    def target_payload(self, target_name: str, *, force_refresh: bool = False) -> dict[str, Any]:
        target = self.config.target(target_name)
        if target.kind != "hpc":
            raise RuntimeError(f"Target {target_name} is not an HPC target")
        if force_refresh:
            return self._refresh_target_payload(target_name)
        with self._target_payload_lock:
            cached = self._target_payload_cache.get(target_name)
            refreshing = target_name in self._target_payload_refreshing
        if cached is None:
            self._schedule_target_payload_refresh(target_name)
            with self._target_payload_lock:
                cached = self._target_payload_cache.get(target_name)
                refreshing = target_name in self._target_payload_refreshing
            if cached is None:
                return self._pending_target_payload(target_name, refreshing=refreshing)
        refreshed_at = float(cached.get("refreshed_at") or 0.0)
        age_seconds = max(0.0, time.time() - refreshed_at)
        stale = age_seconds >= self._target_payload_ttl_seconds
        if stale:
            self._schedule_target_payload_refresh(target_name)
            with self._target_payload_lock:
                refreshing = target_name in self._target_payload_refreshing
        payload = copy.deepcopy(cached["payload"])
        payload["snapshot_meta"] = {
            "cached": True,
            "stale": stale,
            "refreshing": refreshing,
            "pending": False,
            "age_seconds": round(age_seconds, 3),
            "refreshed_at_epoch": refreshed_at,
        }
        return payload

    def _base_target_payload(self, target_name: str) -> dict[str, Any]:
        target = self.config.target(target_name)
        if target.kind != "hpc":
            raise RuntimeError(f"Target {target_name} is not an HPC target")
        return {
            "target": self._serialize_target(target),
            "ensure": None,
            "resources": None,
            "submission_context": self._submission_context(target),
            "generated_templates": [],
            "cp2k_task_catalog": self._cp2k_task_catalog(target),
            "cp2k_input_builder": self._cp2k_input_builder(target),
            "monitor_library": monitor_library_payload(
                [item for item in self.config.targets.values() if item.kind == "hpc"],
                selected_target_name=target_name,
            ),
            "template_library": template_library_payload(
                [item for item in self.config.targets.values() if item.kind == "hpc"],
                selected_target_name=target_name,
                selected_snapshot=None,
            ),
        }

    def _build_target_payload(self, target_name: str) -> dict[str, Any]:
        target = self.config.target(target_name)
        if target.kind != "hpc":
            raise RuntimeError(f"Target {target_name} is not an HPC target")

        try:
            ensure = self.broker.ensure(target_name)
        except Exception as exc:
            ensure = EnsureResult(
                ok=False,
                target=target_name,
                profile=target.vpn_profile,
                actions=["ensure failed"],
                message=str(exc),
            )
        payload = self._base_target_payload(target_name)
        payload["ensure"] = asdict(ensure)
        if not ensure.ok:
            return payload

        resources = self.broker.scheduler_snapshot(target_name)
        payload["resources"] = asdict(resources)
        payload["submission_context"] = self._submission_context(target, resources)
        payload["generated_templates"] = template_defaults(target, resources)
        payload["cp2k_task_catalog"] = self._cp2k_task_catalog(target)
        payload["cp2k_input_builder"] = self._cp2k_input_builder(target)
        payload["template_library"] = template_library_payload(
            [item for item in self.config.targets.values() if item.kind == "hpc"],
            selected_target_name=target_name,
            selected_snapshot=resources,
        )
        return payload

    def _pending_target_payload(self, target_name: str, *, refreshing: bool) -> dict[str, Any]:
        target = self.config.target(target_name)
        payload = self._base_target_payload(target_name)
        payload["ensure"] = asdict(
            EnsureResult(
                ok=False,
                target=target_name,
                profile=target.vpn_profile,
                actions=["background refresh scheduled"],
                message="Cluster snapshot is loading in the background.",
            )
        )
        payload["snapshot_meta"] = {
            "cached": False,
            "stale": True,
            "refreshing": refreshing,
            "pending": True,
            "age_seconds": 0.0,
            "refreshed_at_epoch": 0.0,
        }
        return payload

    def monitor_library(self, target_name: str | None = None) -> dict[str, Any]:
        selected_target = target_name if target_name in self.config.targets else None
        if not selected_target:
            hpc_targets = [item.name for item in self.config.targets.values() if item.kind == "hpc"]
            selected_target = hpc_targets[0] if hpc_targets else ""
        return monitor_library_payload(
            [item for item in self.config.targets.values() if item.kind == "hpc"],
            selected_target_name=selected_target,
        )

    def save_monitor_schema(self, *, target_name: str | None, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            schema = upsert_monitor_schema(payload)
        except ValueError as exc:
            raise DashboardRequestError(str(exc), status=HTTPStatus.BAD_REQUEST) from exc
        selected = next((item for item in monitor_schema_records() if item["kind"] == schema.kind), None)
        return {
            "schema": selected,
            "monitor_library": self.monitor_library(target_name),
        }

    def delete_monitor_schema(self, *, target_name: str | None, kind: str | None) -> dict[str, Any]:
        try:
            delete_monitor_schema(str(kind or ""))
        except ValueError as exc:
            raise DashboardRequestError(str(exc), status=HTTPStatus.BAD_REQUEST) from exc
        return {"monitor_library": self.monitor_library(target_name)}

    def preview_monitor_schema(
        self,
        *,
        payload: dict[str, Any],
        sample_input_text: str | None,
        sample_main_output_text: str | None,
        sample_stdout_text: str | None,
        sample_artifact_names: list[str] | None,
        run_status: str | None,
    ) -> dict[str, Any]:
        try:
            preview = preview_task_definition(
                payload,
                sample_input_text=sample_input_text or "",
                sample_main_output_text=sample_main_output_text or "",
                sample_stdout_text=sample_stdout_text or "",
                sample_artifact_names=sample_artifact_names or [],
                run_status=run_status or "running",
            )
        except (ValueError, json.JSONDecodeError) as exc:
            raise DashboardRequestError(str(exc), status=HTTPStatus.BAD_REQUEST) from exc
        return {"preview": preview}

    def _refresh_target_payload(self, target_name: str) -> dict[str, Any]:
        payload = self._build_target_payload(target_name)
        refreshed_at = time.time()
        cached_payload = copy.deepcopy(payload)
        cached_payload["snapshot_meta"] = {
            "cached": False,
            "stale": False,
            "refreshing": False,
            "pending": False,
            "age_seconds": 0.0,
            "refreshed_at_epoch": refreshed_at,
        }
        with self._target_payload_lock:
            self._target_payload_cache[target_name] = {
                "payload": copy.deepcopy(cached_payload),
                "refreshed_at": refreshed_at,
            }
            self._target_payload_refreshing.discard(target_name)
        return cached_payload

    def _schedule_target_payload_refresh(self, target_name: str) -> bool:
        with self._target_payload_lock:
            cached = self._target_payload_cache.get(target_name)
            fresh_enough = False
            if cached is not None:
                refreshed_at = float(cached.get("refreshed_at") or 0.0)
                fresh_enough = (time.time() - refreshed_at) < self._target_payload_ttl_seconds
            if target_name in self._target_payload_refreshing or fresh_enough:
                return False
            self._target_payload_refreshing.add(target_name)
        thread = threading.Thread(
            target=self._refresh_target_payload_background,
            args=(target_name,),
            daemon=True,
            name=f"autosimlab-target-refresh-{target_name}",
        )
        thread.start()
        return True

    def _refresh_target_payload_background(self, target_name: str) -> None:
        try:
            self._refresh_target_payload(target_name)
        except Exception as exc:
            _log_terminal_exception(f"background target refresh failed for {target_name}", exc)
            with self._target_payload_lock:
                self._target_payload_refreshing.discard(target_name)

    def submit_task(
        self,
        target_name: str,
        uploads: list[dict[str, Any]],
        *,
        mode: str | None,
        software: str | None = None,
        queue: str | None = None,
        job_name: str | None = None,
        task_profile: str | None = None,
        ppn: str | None = None,
        walltime: str | None = None,
        input_file: str | None = None,
        project_name: str | None = None,
        batch_mode: str | None = None,
    ) -> dict[str, Any]:
        selected_mode = (mode or "auto").strip().lower()
        selected_batch_mode = (batch_mode or "").strip().lower() or None
        target = self._submission_target(target_name)
        if selected_batch_mode:
            if selected_batch_mode != "subdirectories":
                raise DashboardRequestError(
                    f"Unsupported batch mode {selected_batch_mode!r}",
                    status=HTTPStatus.BAD_REQUEST,
                )
            return self._submit_task_batch(
                target_name,
                target,
                uploads,
                mode=selected_mode,
                software=software,
                queue=queue,
                job_name=job_name,
                task_profile=task_profile,
                ppn=ppn,
                walltime=walltime,
                input_file=input_file,
                project_name=project_name,
            )
        with _materialize_uploaded_directory(uploads, temp_prefix="autosimlab-submit-") as (local_dir, folder_name):
            return self._submit_task_from_local_dir(
                target_name,
                target,
                local_dir,
                folder_name=folder_name,
                mode=selected_mode,
                software=software,
                queue=queue,
                job_name=job_name,
                task_profile=task_profile,
                ppn=ppn,
                walltime=walltime,
                input_file=input_file,
                project_name=project_name,
                project_source=f"upload/{folder_name}",
                input_source=f"upload/{folder_name}",
            )

    def _submit_task_from_local_dir(
        self,
        target_name: str,
        target: Target,
        local_dir: Path,
        *,
        folder_name: str,
        mode: str,
        software: str | None,
        queue: str | None,
        job_name: str | None,
        task_profile: str | None,
        ppn: str | None,
        walltime: str | None,
        input_file: str | None,
        project_id: str | None = None,
        project_name: str | None = None,
        project_source: str | None = None,
        input_source: str | None = None,
    ) -> dict[str, Any]:
        if mode == "auto":
            if _normalize_submit_script(target, local_dir):
                return self._submit_direct_from_local_dir(
                    target_name,
                    target,
                    local_dir,
                    folder_name=folder_name,
                    queue=queue,
                    job_name=job_name,
                    task_profile=task_profile,
                )
            return self._submit_generated_from_local_dir(
                target_name,
                target,
                local_dir,
                folder_name=folder_name,
                software=software,
                queue=queue,
                job_name=job_name,
                task_profile=task_profile,
                ppn=ppn,
                walltime=walltime,
                input_file=input_file,
                project_id=project_id,
                project_name=project_name,
                project_source=project_source,
                input_source=input_source,
            )
        if mode == "direct":
            return self._submit_direct_task(
                target_name,
                target,
                [],
                queue=queue,
                job_name=job_name,
                task_profile=task_profile,
                local_dir=local_dir,
                folder_name=folder_name,
            )
        if mode == "generated":
            return self._submit_generated_from_local_dir(
                target_name,
                target,
                local_dir,
                folder_name=folder_name,
                software=software,
                queue=queue,
                job_name=job_name,
                task_profile=task_profile,
                ppn=ppn,
                walltime=walltime,
                input_file=input_file,
                project_id=project_id,
                project_name=project_name,
                project_source=project_source,
                input_source=input_source,
            )
        raise DashboardRequestError(
            f"Unsupported submission mode {mode!r}",
            status=HTTPStatus.BAD_REQUEST,
        )

    def _submit_task_batch(
        self,
        target_name: str,
        target: Target,
        uploads: list[dict[str, Any]],
        *,
        mode: str,
        software: str | None,
        queue: str | None,
        job_name: str | None,
        task_profile: str | None,
        ppn: str | None,
        walltime: str | None,
        input_file: str | None,
        project_name: str | None,
    ) -> dict[str, Any]:
        with _materialize_uploaded_batches(uploads, temp_prefix="autosimlab-submit-batch-") as payload:
            normalized_project_name = (project_name or "").strip() or payload["folder_name"]
            resolved_project: dict[str, str] | None = None
            if mode in {"auto", "generated"}:
                resolved_project = self.automation.resolve_project_identity(
                    project_name=normalized_project_name,
                    project_source=f"upload/{payload['folder_name']}",
                    default_name=payload["folder_name"],
                )
            submitted: list[dict[str, Any]] = []
            skipped: list[dict[str, str]] = list(payload["skipped"])
            for batch in payload["batches"]:
                try:
                    result = self._submit_task_from_local_dir(
                        target_name,
                        target,
                        batch["local_dir"],
                        folder_name=batch["folder_name"],
                        mode=mode,
                        software=software,
                        queue=queue,
                        job_name=batch["folder_name"],
                        task_profile=task_profile,
                        ppn=ppn,
                        walltime=walltime,
                        input_file=input_file,
                        project_id=resolved_project["project_id"] if resolved_project else None,
                        project_name=resolved_project["project_name"] if resolved_project else normalized_project_name,
                        project_source=resolved_project["project_source"] if resolved_project else f"upload/{payload['folder_name']}",
                        input_source=batch["input_source"],
                    )
                    submitted.append(
                        {
                            "attempt_name": batch["folder_name"],
                            **result,
                        }
                    )
                except DashboardRequestError as exc:
                    skipped.append({"name": batch["folder_name"], "reason": str(exc)})
            if not submitted:
                raise DashboardRequestError(
                    "No subdirectories could be submitted",
                    status=HTTPStatus.BAD_REQUEST,
                    payload={"skipped": skipped},
                )
            response: dict[str, Any] = {
                "batch_mode": "subdirectories",
                "root_folder_name": payload["folder_name"],
                "project_name": normalized_project_name,
                "submitted": submitted,
                "submitted_count": len(submitted),
                "skipped": skipped,
            }
            if resolved_project is not None:
                response["project_id"] = resolved_project["project_id"]
                response["project_source"] = resolved_project["project_source"]
            return response

    def submit_uploaded_task(
        self,
        target_name: str,
        uploads: list[dict[str, Any]],
        *,
        queue: str | None,
        job_name: str | None,
        task_profile: str | None,
        project_name: str | None = None,
        batch_mode: str | None = None,
    ) -> dict[str, Any]:
        return self.submit_task(
            target_name,
            uploads,
            mode="direct",
            queue=queue,
            job_name=job_name,
            task_profile=task_profile,
            project_name=project_name,
            batch_mode=batch_mode,
        )

    def submit_generated_task(
        self,
        target_name: str,
        uploads: list[dict[str, Any]],
        *,
        software: str | None,
        queue: str | None,
        job_name: str | None,
        task_profile: str | None,
        ppn: str | None,
        walltime: str | None,
        input_file: str | None,
        project_name: str | None = None,
        batch_mode: str | None = None,
    ) -> dict[str, Any]:
        return self.submit_task(
            target_name,
            uploads,
            mode="generated",
            software=software,
            queue=queue,
            job_name=job_name,
            task_profile=task_profile,
            ppn=ppn,
            walltime=walltime,
            input_file=input_file,
            project_name=project_name,
            batch_mode=batch_mode,
        )

    def _submission_target(self, target_name: str) -> Target:
        target = self.config.target(target_name)
        if target.kind != "hpc":
            raise DashboardRequestError(f"Target {target_name} is not an HPC target", status=HTTPStatus.NOT_FOUND)
        if not target.submit_root:
            raise DashboardRequestError(
                f"Target {target_name} missing submit_root in config/net/targets.yaml",
                status=HTTPStatus.BAD_REQUEST,
            )
        return target

    def _cp2k_task_catalog(self, target: Target) -> list[dict[str, Any]]:
        if "cp2k" not in supported_templates(target.name):
            return []
        items: list[dict[str, Any]] = []
        for task_id in self._cp2k_repo.list_tasks():
            spec = self._cp2k_repo.get_task_spec(task_id)
            items.append(
                {
                    "task_id": spec.task_id,
                    "display_name": spec.display_name,
                    "summary": spec.summary,
                    "required_human_confirmation": list(spec.required_human_confirmation),
                    "applicability": {
                        "periodicity": spec.applicability.periodicity,
                        "gamma_only": spec.applicability.gamma_only,
                        "metal_ok": spec.applicability.metal_ok,
                        "charged_periodic_ok": spec.applicability.charged_periodic_ok,
                        "default_spin_assumption": spec.applicability.default_spin_assumption,
                        "not_suitable_for": list(spec.applicability.not_suitable_for),
                    },
                    "context_template": self._cp2k_context_template(task_id),
                }
            )
        return items

    def _cp2k_input_builder(self, target: Target) -> dict[str, Any]:
        if "cp2k" not in supported_templates(target.name):
            return {}
        return self._cp2k_prepare.builder_catalog()

    def preview_cp2k_spec_task(
        self,
        target_name: str,
        uploads: list[dict[str, Any]],
        *,
        task_id: str | None,
        task_intent: str | None = None,
        parameter_overrides: dict[str, Any] | None = None,
        queue: str | None,
        job_name: str | None,
        ppn: str | None,
        walltime: str | None,
        project_name: str | None,
        material_profile: str | None = None,
        system_profile: str | None = None,
        task_blueprint: str | None = None,
        patch_ids: list[str] | None = None,
        recipe_id: str | None = None,
        previous_task_blueprint: str | None = None,
        downstream_goal: str | None = None,
    ) -> dict[str, Any]:
        target = self._submission_target(target_name)
        if "cp2k" not in supported_templates(target_name):
            raise DashboardRequestError(
                f"Spec-driven CP2K submission is not supported for {target_name}",
                status=HTTPStatus.BAD_REQUEST,
            )
        selected_task_id = (task_id or "").strip()

        snapshot = self.broker.scheduler_snapshot(target_name)
        task_profiles = target.resolved_task_profiles()
        selected_queue = self._resolve_submission_queue(
            target_name=target_name,
            snapshot=snapshot,
            task_profiles=task_profiles,
            selected_profile="cp2k",
            queue=queue,
            subject=f"CP2K task {selected_task_id}",
        )
        generated = {item["software"]: item for item in template_defaults(target, snapshot)}
        template_info = generated.get("cp2k")
        if template_info is None:
            raise DashboardRequestError(f"CP2K templates are not configured for {target_name}", status=HTTPStatus.BAD_REQUEST)
        try:
            selected_ppn = (
                int(ppn.strip())
                if ppn and ppn.strip()
                else int(template_info.get("recommended_ppn") or template_info["default_ppn"])
            )
        except ValueError as exc:
            raise DashboardRequestError("PPN must be an integer", status=HTTPStatus.BAD_REQUEST) from exc
        if selected_ppn <= 0:
            raise DashboardRequestError("PPN must be greater than zero", status=HTTPStatus.BAD_REQUEST)
        try:
            selected_walltime = normalize_walltime_for_scheduler(
                template_info["scheduler"],
                walltime.strip() if walltime and walltime.strip() else template_info.get("recommended_walltime"),
            )
        except RuntimeError as exc:
            raise DashboardRequestError(str(exc), status=HTTPStatus.BAD_REQUEST) from exc

        with _materialize_uploaded_directory(uploads, temp_prefix="autosimlab-cp2k-preview-") as (local_dir, _folder_name):
            cif_path = _find_single_upload_with_suffix(local_dir, suffixes=(".cif",))
            try:
                builder_active = any(
                    str(value or "").strip()
                    for value in (system_profile, task_blueprint, recipe_id)
                ) or bool(patch_ids)
                if builder_active:
                    preview = self._cp2k_prepare.preview_from_builder(
                        cif_path=cif_path,
                        target_name=target_name,
                        queue=selected_queue,
                        ppn=selected_ppn,
                        walltime=selected_walltime,
                        project_name=project_name,
                        job_name=job_name,
                        material_profile_override=material_profile,
                        task_intent_override=task_intent,
                        parameter_overrides=parameter_overrides,
                        system_profile=system_profile,
                        task_blueprint=task_blueprint,
                        patch_ids=patch_ids or [],
                        recipe_id=recipe_id,
                        previous_task_blueprint=previous_task_blueprint,
                        downstream_goal=downstream_goal,
                    )
                else:
                    preview = self._cp2k_prepare.preview_from_cif(
                        selected_task_id,
                        cif_path=cif_path,
                        target_name=target_name,
                        queue=selected_queue,
                        ppn=selected_ppn,
                        walltime=selected_walltime,
                        project_name=project_name,
                        job_name=job_name,
                        material_profile_override=material_profile,
                        task_intent_override=task_intent,
                        parameter_overrides=parameter_overrides,
                        previous_task_blueprint=previous_task_blueprint,
                        downstream_goal=downstream_goal,
                    )
            except RuntimeError as exc:
                raise DashboardRequestError(str(exc), status=HTTPStatus.BAD_REQUEST) from exc
        try:
            task_spec = self._cp2k_repo.get_task_spec(preview.task_id)
        except RuntimeError as exc:
            raise DashboardRequestError(str(exc), status=HTTPStatus.BAD_REQUEST) from exc

        return {
            "task_id": preview.task_id,
            "task_selection": preview.task_selection,
            "display_name": task_spec.display_name,
            "summary": task_spec.summary,
            "project": preview.project,
            "job_name": preview.job_name,
            "queue": preview.queue,
            "ppn": preview.ppn,
            "walltime": preview.walltime,
            "context_text": preview.context_text,
            "rendered_input": preview.rendered_input,
            "script_name": preview.script_name,
            "script_content": preview.script_content,
            "parameter_values": preview.parameter_values,
            "warnings": preview.warnings,
            "structure_summary": preview.structure_summary,
            "periodicity_recommendation": preview.periodicity_recommendation,
            "material_profile": preview.material_profile,
            "precision_policy": preview.precision_policy,
            "task_advice": preview.task_advice,
            "required_confirmation": preview.required_confirmation,
            "applicability": preview.applicability,
            "parameter_references": preview.parameter_references,
            "assembly": preview.assembly,
            "parameter_provenance": preview.parameter_provenance,
            "derived_profile_summary": preview.derived_profile_summary,
            "workflow_plan": preview.workflow_plan,
            "output_bundles": preview.output_bundles,
            "recommended_params_summary": preview.recommended_params_summary,
        }

    def _cp2k_context_template(self, task_id: str) -> str:
        spec = self._cp2k_repo.get_task_spec(task_id)
        template_path = self._cp2k_repo.get_template_path(task_id)
        placeholders = sorted(set(re.findall(r"\{\{\s*([A-Z0-9_]+)\s*\}\}", template_path.read_text(encoding="utf-8"))))
        qs_extrapolation, qs_extrapolation_order = default_qs_extrapolation_settings(task_id)
        defaults = {
            "PROJECT": task_id,
            "PRINT_LEVEL": "LOW",
            "FLUSH_SHOULD_FLUSH": "T",
            "BASIS_SET_FILE_LINES": "BASIS_SET_FILE_NAME BASIS_MOLOPT",
            "POTENTIAL_FILE_LINES": "POTENTIAL_FILE_NAME GTH_POTENTIALS",
            "SCF_GUESS": "RESTART",
            "PERIODICITY": "XYZ",
            "POISSON_SOLVER": "PERIODIC",
            "WFN_RESTART_FILE_NAME": f"{task_id}.wfn",
            "OT_MINIMIZER": "DIIS",
            "OT_PRECONDITIONER": "FULL_ALL",
            "OT_LINESEARCH": "2PNT",
            "OPTIMIZER": "LBFGS",
            "SCF_SMEAR_METHOD": "FERMI_DIRAC",
            "MIXING_METHOD": "BROYDEN_MIXING",
            "MIXING_ALPHA": "0.20",
            "MIXING_BETA": "1.50",
            "MIXING_NBROYDEN": 8,
            "OUTER_EPS_SCF": "1.0E-6",
            "OUTER_MAX_SCF": 10,
            "THERMOSTAT_TYPE": "CSVR",
            "NOSE_LENGTH": 3,
            "NOSE_MTS": 2,
            "NOSE_YOSHIDA": 3,
            "EXT_RESTART_BLOCK_OPTIONAL": '""',
            "WFN_RESTART_LINE_OPTIONAL": f"WFN_RESTART_FILE_NAME {task_id}.wfn",
            "VDW_BLOCK_OPTIONAL": '""',
            "SURFACE_DIPOLE_BLOCK_OPTIONAL": '""',
            "MOTION_CONSTRAINT_BLOCK_OPTIONAL": '""',
        }
        if qs_extrapolation:
            defaults["QS_EXTRAPOLATION"] = qs_extrapolation
        if qs_extrapolation_order != "":
            defaults["QS_EXTRAPOLATION_ORDER"] = qs_extrapolation_order
        block_defaults = {
            "CELL_BLOCK_FROM_CIF": "|\n  ABC 10.0 10.0 10.0",
            "CELL_BLOCK_FROM_CIF_WITH_VACUUM": "|\n  ABC 10.0 10.0 25.0",
            "COORD_BLOCK_FROM_CIF": "|\n  H 0.0 0.0 0.0",
            "COORD_BLOCK_SUPERCELL": "|\n  H 0.0 0.0 0.0",
            "CELL_BLOCK_SUPERCELL": "|\n  ABC 20.0 20.0 20.0",
            "COORD_BLOCK_FROM_CIF_OR_XYZ": "|\n  H 0.0 0.0 0.0",
            "KIND_BLOCKS": "|\n  &KIND H\n    ELEMENT H\n    BASIS_SET DZVP-MOLOPT-SR-GTH\n    POTENTIAL GTH-PBE-q1\n  &END KIND",
            "BAND_PATH_BLOCK": "|\n  KPOINT_SET GAMMA",
        }
        lines: list[str] = []
        for name in placeholders:
            if name in {"QS_EXTRAPOLATION", "QS_EXTRAPOLATION_ORDER"} and name not in defaults:
                continue
            if name in defaults:
                lines.append(f"{name}: {defaults[name]}")
            elif name in block_defaults:
                lines.append(f"{name}: {block_defaults[name]}")
            elif name in spec.required_human_confirmation:
                lines.append(f"{name}: ")
            else:
                lines.append(f"{name}: ")
        return "\n".join(lines) + "\n"

    def _normalize_cp2k_submission_context(self, task_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        if any(key in payload for key in ("parameters", "structure", "restart")):
            structure_raw = dict(payload.get("structure") or {})
            parameters_raw = dict(payload.get("parameters") or {})
            restart_raw = dict(payload.get("restart") or {})
            structure = PreparedStructure(
                cell_block=structure_raw.get("cell_block"),
                coord_block=structure_raw.get("coord_block"),
                kind_blocks=structure_raw.get("kind_blocks"),
                periodicity=structure_raw.get("periodicity"),
                is_slab=bool(structure_raw.get("is_slab", False)),
                needs_kpoints=bool(structure_raw.get("needs_kpoints", False)),
                is_supercell=bool(structure_raw.get("is_supercell", False)),
                band_path_block=structure_raw.get("band_path_block"),
                cell_block_with_vacuum=structure_raw.get("cell_block_with_vacuum"),
                cell_block_supercell=structure_raw.get("cell_block_supercell"),
                coord_block_supercell=structure_raw.get("coord_block_supercell"),
                coord_block_or_xyz=structure_raw.get("coord_block_or_xyz"),
            )
            restart = None
            if restart_raw:
                from .cp2k import RestartRenderOptions

                restart = RestartRenderOptions(
                    scf_guess=str(restart_raw.get("scf_guess") or "RESTART"),
                    ext_restart_file_name=restart_raw.get("ext_restart_file_name"),
                    wfn_restart_file_name=restart_raw.get("wfn_restart_file_name"),
                )
            context = build_render_context(
                self._cp2k_repo.get_task_spec(task_id),
                structure,
                parameters_raw,
                restart=restart,
            )
            return context.as_template_context()
        normalized = dict(payload)
        qs_extrapolation, _ = default_qs_extrapolation_settings(task_id)
        project = str(normalized.get("PROJECT") or task_id).strip() or task_id
        periodicity = str(normalized.get("PERIODICITY") or "XYZ").strip().upper() or "XYZ"
        normalized.setdefault("PROJECT", project)
        normalized.setdefault("PRINT_LEVEL", "LOW")
        normalized.setdefault("BASIS_SET_FILE_LINES", "BASIS_SET_FILE_NAME BASIS_MOLOPT")
        normalized.setdefault("POTENTIAL_FILE_LINES", "POTENTIAL_FILE_NAME GTH_POTENTIALS")
        normalized.setdefault("PERIODICITY", periodicity)
        normalized.setdefault("POISSON_SOLVER", default_poisson_solver_for_periodicity(periodicity))
        normalized.setdefault("QS_EXTRAPOLATION", qs_extrapolation)
        normalized.setdefault(
            "QS_EXTRAPOLATION_ORDER",
            3 if str(normalized.get("QS_EXTRAPOLATION") or "").strip().upper() in {"ASPC", "PS"} else "",
        )
        normalized.setdefault("WFN_RESTART_FILE_NAME", f"{project}.wfn")
        if not str(normalized.get("WFN_RESTART_LINE_OPTIONAL") or "").strip():
            normalized["WFN_RESTART_LINE_OPTIONAL"] = f"WFN_RESTART_FILE_NAME {normalized['WFN_RESTART_FILE_NAME']}"
        normalized.setdefault("OT_MINIMIZER", "DIIS")
        normalized.setdefault("OT_PRECONDITIONER", "FULL_ALL")
        normalized.setdefault("OT_LINESEARCH", "2PNT")
        if task_id in {"aimd_nvt_gamma", "aimd_npt_i_gamma"}:
            normalized.setdefault("THERMOSTAT_TYPE", "CSVR")
            normalized.setdefault("NOSE_LENGTH", 3)
            normalized.setdefault("NOSE_MTS", 2)
            normalized.setdefault("NOSE_YOSHIDA", 3)
        return normalized

    def _resolve_submission_queue(
        self,
        *,
        target_name: str,
        snapshot: Any,
        task_profiles: dict[str, str],
        selected_profile: str,
        queue: str | None,
        subject: str,
    ) -> str:
        selected_queue = queue.strip() if queue and queue.strip() else None
        if not selected_queue:
            selected_queue = task_profile_recommendation(
                snapshot.queues,
                task_profiles,
                selected_profile,
            ).recommended_now.queue
        if not selected_queue:
            raise DashboardRequestError(
                f"No queue recommendation is available for {subject} on {target_name}",
                status=HTTPStatus.BAD_REQUEST,
            )
        return selected_queue

    def _submit_direct_task(
        self,
        target_name: str,
        target: Target,
        uploads: list[dict[str, Any]],
        *,
        queue: str | None,
        job_name: str | None,
        task_profile: str | None,
        local_dir: Path | None = None,
        folder_name: str | None = None,
    ) -> dict[str, Any]:
        if local_dir is not None and folder_name is not None:
            return self._submit_direct_from_local_dir(
                target_name,
                target,
                local_dir,
                folder_name=folder_name,
                queue=queue,
                job_name=job_name,
                task_profile=task_profile,
            )
        with _materialize_uploaded_directory(uploads, temp_prefix="autosimlab-upload-") as (materialized_dir, materialized_folder_name):
            return self._submit_direct_from_local_dir(
                target_name,
                target,
                materialized_dir,
                folder_name=materialized_folder_name,
                queue=queue,
                job_name=job_name,
                task_profile=task_profile,
            )

    def _submit_direct_from_local_dir(
        self,
        target_name: str,
        target: Target,
        local_dir: Path,
        *,
        folder_name: str,
        queue: str | None,
        job_name: str | None,
        task_profile: str | None,
    ) -> dict[str, Any]:
        task_profiles = target.resolved_task_profiles()
        selected_profile = _selected_task_profile_name(task_profiles, task_profile, default_name="default")
        snapshot = self.broker.scheduler_snapshot(target_name)
        selected_queue = self._resolve_submission_queue(
            target_name=target_name,
            snapshot=snapshot,
            task_profiles=task_profiles,
            selected_profile=selected_profile,
            queue=queue,
            subject=f"task profile {selected_profile}",
        )

        expected_script = _expected_script_for_target(target)
        if not _normalize_submit_script(target, local_dir):
            raise DashboardRequestError(
                f"Uploaded task directory must contain {expected_script} or another *{Path(expected_script).suffix} file at its root",
                status=HTTPStatus.BAD_REQUEST,
            )

        result = self.broker.submit_task_directory(
            target_name,
            local_dir,
            queue=selected_queue,
            job_name=job_name or folder_name,
        )
        return {
            **asdict(result),
            "task_profile": selected_profile,
        }

    def _submit_generated_task(
        self,
        target_name: str,
        target: Target,
        uploads: list[dict[str, Any]],
        *,
        software: str | None,
        queue: str | None,
        job_name: str | None,
        task_profile: str | None,
        ppn: str | None,
        walltime: str | None,
        input_file: str | None,
        project_name: str | None = None,
    ) -> dict[str, Any]:
        with _materialize_uploaded_directory(uploads, temp_prefix="autosimlab-generated-") as (local_dir, folder_name):
            return self._submit_generated_from_local_dir(
                target_name,
                target,
                local_dir,
                folder_name=folder_name,
                software=software,
                queue=queue,
                job_name=job_name,
                task_profile=task_profile,
                ppn=ppn,
                walltime=walltime,
                input_file=input_file,
                project_name=project_name,
                project_source=f"upload/{folder_name}",
                input_source=f"upload/{folder_name}",
            )

    def _submit_generated_from_local_dir(
        self,
        target_name: str,
        target: Target,
        local_dir: Path,
        *,
        folder_name: str,
        software: str | None,
        queue: str | None,
        job_name: str | None,
        task_profile: str | None,
        ppn: str | None,
        walltime: str | None,
        input_file: str | None,
        project_id: str | None = None,
        project_name: str | None = None,
        project_source: str | None = None,
        input_source: str | None = None,
    ) -> dict[str, Any]:
        selected_software = (software or "").strip().lower()
        if not selected_software:
            recommendation = recommend_software_template(target_name, local_dir)
            if not recommendation:
                raise DashboardRequestError(
                    "Software is required for template submission and could not be inferred from the uploaded files.",
                    status=HTTPStatus.BAD_REQUEST,
                )
            if not recommendation.get("software"):
                ambiguous = ", ".join(recommendation.get("ambiguous_matches", []))
                raise DashboardRequestError(
                    f"Software is required for template submission; uploaded files match multiple templates equally well: {ambiguous}",
                    status=HTTPStatus.BAD_REQUEST,
                )
            selected_software = str(recommendation["software"])
        if selected_software not in supported_templates(target_name):
            raise DashboardRequestError(
                f"Software {selected_software!r} is not supported for {target_name}",
                status=HTTPStatus.BAD_REQUEST,
            )

        snapshot = self.broker.scheduler_snapshot(target_name)
        generated = {item["software"]: item for item in template_defaults(target, snapshot)}
        template_info = generated.get(selected_software)
        if template_info is None:
            raise DashboardRequestError(
                f"Software {selected_software!r} is not available for {target_name}",
                status=HTTPStatus.BAD_REQUEST,
            )

        task_profiles = target.resolved_task_profiles()
        selected_profile = (
            _selected_task_profile_name(task_profiles, task_profile, default_name=template_info["task_profile"])
            if task_profile and task_profile.strip()
            else str(template_info["task_profile"])
        )
        selected_queue = self._resolve_submission_queue(
            target_name=target_name,
            snapshot=snapshot,
            task_profiles=task_profiles,
            selected_profile=selected_profile,
            queue=queue,
            subject=selected_software,
        )
        try:
            selected_ppn = (
                int(ppn.strip())
                if ppn and ppn.strip()
                else int(template_info.get("recommended_ppn") or template_info["default_ppn"])
            )
        except ValueError as exc:
            raise DashboardRequestError("PPN must be an integer", status=HTTPStatus.BAD_REQUEST) from exc
        if selected_ppn <= 0:
            raise DashboardRequestError("PPN must be greater than zero", status=HTTPStatus.BAD_REQUEST)
        raw_walltime = walltime.strip() if walltime and walltime.strip() else template_info.get("recommended_walltime")
        try:
            selected_walltime = normalize_walltime_for_scheduler(template_info["scheduler"], raw_walltime)
        except RuntimeError as exc:
            raise DashboardRequestError(str(exc), status=HTTPStatus.BAD_REQUEST) from exc

        normalized_input_file = input_file.strip() if input_file and input_file.strip() else None
        try:
            normalized_input_file = validate_generated_inputs(
                target_name,
                software=selected_software,
                local_dir=local_dir,
                input_file=normalized_input_file,
            )
            if self.automation.supports_workflow(selected_software):
                run = self.automation.create_run(
                    RunSpec(
                        software=selected_software,
                        target=target_name,
                        input_dir=str(local_dir),
                        task_profile=selected_profile,
                        input_file=normalized_input_file,
                        job_name=job_name or folder_name,
                        queue=selected_queue,
                        ppn=selected_ppn,
                        walltime=selected_walltime,
                        project_id=project_id,
                        project_name=project_name,
                        project_source=project_source,
                        input_source=input_source,
                    )
                )
                run = self.automation.approve(run.run_id, action="submit", note="Submitted from dashboard.")
                return {
                    "target": run.target,
                    "scheduler": run.scheduler,
                    "queue": run.queue,
                    "job_name": run.job_name,
                    "job_id": run.job_id,
                    "remote_dir": run.remote_dir,
                    "submit_command": run.submit_command,
                    "software": selected_software,
                    "task_profile": run.task_profile,
                    "ppn": run.ppn,
                    "walltime": run.walltime,
                    "generated_script_name": _expected_script_for_target(target),
                    "run_id": run.run_id,
                    "project_id": run.manifest.get("project_id"),
                    "project_name": run.manifest.get("project_name"),
                }
            script_name, script_content = render_generated_script(
                target_name,
                software=selected_software,
                job_name=job_name or folder_name,
                queue=selected_queue,
                ppn=selected_ppn,
                walltime=selected_walltime,
                input_file=normalized_input_file,
                local_dir=local_dir,
            )
        except RuntimeError as exc:
            raise DashboardRequestError(str(exc), status=HTTPStatus.BAD_REQUEST) from exc

        (local_dir / script_name).write_text(script_content, encoding="utf-8")
        result = self.broker.submit_task_directory(
            target_name,
            local_dir,
            queue=selected_queue,
            job_name=job_name or folder_name,
        )
        return {
            **asdict(result),
            "software": selected_software,
            "task_profile": selected_profile,
            "ppn": selected_ppn,
            "walltime": selected_walltime,
            "generated_script_name": script_name,
        }

    def submit_cp2k_spec_task(
        self,
        target_name: str,
        *,
        task_id: str | None,
        context_text: str | None,
        input_text: str | None,
        queue: str | None,
        job_name: str | None,
        task_profile: str | None,
        ppn: str | None,
        walltime: str | None,
        project_name: str | None = None,
    ) -> dict[str, Any]:
        target = self._submission_target(target_name)
        if "cp2k" not in supported_templates(target_name):
            raise DashboardRequestError(
                f"Spec-driven CP2K submission is not supported for {target_name}",
                status=HTTPStatus.BAD_REQUEST,
            )
        selected_task_id = (task_id or "").strip()
        if not selected_task_id:
            raise DashboardRequestError("task_id is required", status=HTTPStatus.BAD_REQUEST)
        try:
            self._cp2k_repo.get_task_spec(selected_task_id)
        except RuntimeError as exc:
            raise DashboardRequestError(str(exc), status=HTTPStatus.BAD_REQUEST) from exc
        context_blob = (context_text or "").strip()
        if not context_blob:
            raise DashboardRequestError("render_context is required", status=HTTPStatus.BAD_REQUEST)
        try:
            context_payload = yaml.safe_load(context_blob)
        except yaml.YAMLError as exc:
            raise DashboardRequestError(f"Invalid render_context YAML: {exc}", status=HTTPStatus.BAD_REQUEST) from exc
        if not isinstance(context_payload, dict):
            raise DashboardRequestError("render_context must decode to a mapping", status=HTTPStatus.BAD_REQUEST)
        context_payload = self._normalize_cp2k_submission_context(selected_task_id, context_payload)

        snapshot = self.broker.scheduler_snapshot(target_name)
        task_profiles = target.resolved_task_profiles()
        selected_profile = _selected_task_profile_name(task_profiles, task_profile, default_name="cp2k")
        selected_queue = self._resolve_submission_queue(
            target_name=target_name,
            snapshot=snapshot,
            task_profiles=task_profiles,
            selected_profile=selected_profile,
            queue=queue,
            subject=f"CP2K task {selected_task_id}",
        )
        generated = {item["software"]: item for item in template_defaults(target, snapshot)}
        template_info = generated.get("cp2k")
        if template_info is None:
            raise DashboardRequestError(f"CP2K templates are not configured for {target_name}", status=HTTPStatus.BAD_REQUEST)
        try:
            selected_ppn = (
                int(ppn.strip())
                if ppn and ppn.strip()
                else int(template_info.get("recommended_ppn") or template_info["default_ppn"])
            )
        except ValueError as exc:
            raise DashboardRequestError("PPN must be an integer", status=HTTPStatus.BAD_REQUEST) from exc
        if selected_ppn <= 0:
            raise DashboardRequestError("PPN must be greater than zero", status=HTTPStatus.BAD_REQUEST)
        try:
            selected_walltime = normalize_walltime_for_scheduler(
                template_info["scheduler"],
                walltime.strip() if walltime and walltime.strip() else template_info.get("recommended_walltime"),
            )
        except RuntimeError as exc:
            raise DashboardRequestError(str(exc), status=HTTPStatus.BAD_REQUEST) from exc

        with tempfile.TemporaryDirectory(prefix="autosimlab-cp2k-spec-") as temp_root:
            normalized_input_text = _normalize_cp2k_input_override(
                project=str(context_payload.get("PROJECT") or "").strip() or selected_task_id,
                input_text=input_text,
            )
            layout = self._cp2k_launch.prepare_run_dir(
                selected_task_id,
                context_payload,
                run_dir=Path(temp_root),
                rendered_input_text=normalized_input_text,
            )
            project_value = str(context_payload.get("PROJECT") or "").strip() or selected_task_id
            run = self.automation.create_run(
                RunSpec(
                    software="cp2k",
                    target=target_name,
                    input_dir=str(layout.inputs_dir),
                    task_profile=selected_profile,
                    input_file="input.inp",
                    job_name=(job_name or "").strip() or project_value,
                    queue=selected_queue,
                    ppn=selected_ppn,
                    walltime=selected_walltime,
                    project_name=(project_name or "").strip() or None,
                    project_source=f"dashboard/cp2k-spec/{selected_task_id}",
                    input_source=f"dashboard/cp2k-spec/{selected_task_id}",
                )
            )
            run = self.automation.approve(run.run_id, action="submit", note="Submitted from CP2K spec dashboard.")
        return {
            "target": run.target,
            "scheduler": run.scheduler,
            "queue": run.queue,
            "job_name": run.job_name,
            "job_id": run.job_id,
            "remote_dir": run.remote_dir,
            "submit_command": run.submit_command,
            "software": "cp2k",
            "task_profile": run.task_profile,
            "ppn": run.ppn,
            "walltime": run.walltime,
            "generated_script_name": _expected_script_for_target(target),
            "run_id": run.run_id,
            "project_id": run.manifest.get("project_id"),
            "project_name": run.manifest.get("project_name"),
            "task_id": selected_task_id,
        }

    def export_cp2k_spec_task_local(
        self,
        target_name: str,
        *,
        task_id: str | None,
        context_text: str | None,
        input_text: str | None,
        open_dir: bool = False,
    ) -> dict[str, Any]:
        if "cp2k" not in supported_templates(target_name):
            raise DashboardRequestError(
                f"Spec-driven CP2K submission is not supported for {target_name}",
                status=HTTPStatus.BAD_REQUEST,
            )
        selected_task_id = (task_id or "").strip()
        if not selected_task_id:
            raise DashboardRequestError("task_id is required", status=HTTPStatus.BAD_REQUEST)
        try:
            self._cp2k_repo.get_task_spec(selected_task_id)
        except RuntimeError as exc:
            raise DashboardRequestError(str(exc), status=HTTPStatus.BAD_REQUEST) from exc
        context_blob = (context_text or "").strip()
        if not context_blob:
            raise DashboardRequestError("render_context is required", status=HTTPStatus.BAD_REQUEST)
        try:
            context_payload = yaml.safe_load(context_blob)
        except yaml.YAMLError as exc:
            raise DashboardRequestError(f"Invalid render_context YAML: {exc}", status=HTTPStatus.BAD_REQUEST) from exc
        if not isinstance(context_payload, dict):
            raise DashboardRequestError("render_context must decode to a mapping", status=HTTPStatus.BAD_REQUEST)
        context_payload = self._normalize_cp2k_submission_context(selected_task_id, context_payload)
        project_value = str(context_payload.get("PROJECT") or "").strip() or selected_task_id
        normalized_input_text = _normalize_cp2k_input_override(
            project=project_value,
            input_text=input_text,
        )
        rendered_input = normalized_input_text or self._cp2k_launch.renderer.render(selected_task_id, context_payload)
        export_dir = _allocate_cp2k_local_export_dir(
            self._cp2k_local_export_root,
            task_id=selected_task_id,
            project=project_value,
        )
        export_dir.mkdir(parents=True, exist_ok=False)
        input_path = export_dir / "input.inp"
        context_path = export_dir / "render_context.yaml"
        input_path.write_text(rendered_input, encoding="utf-8")
        context_path.write_text(context_blob if context_blob.endswith("\n") else context_blob + "\n", encoding="utf-8")

        opened = False
        open_error: str | None = None
        if open_dir:
            try:
                _open_in_file_manager(export_dir)
                opened = True
            except Exception as exc:  # pragma: no cover - platform dependent
                open_error = str(exc)

        return {
            "task_id": selected_task_id,
            "project": project_value,
            "local_dir": str(export_dir),
            "input_path": str(input_path),
            "context_path": str(context_path),
            "opened": opened,
            "open_error": open_error,
        }

    def _serialize_target(self, target: Target) -> dict[str, Any]:
        return {
            "name": target.name,
            "description": target.description,
            "vpn_profile": target.vpn_profile,
            "scheduler": infer_scheduler(target.submit_command, target.scheduler),
            "submit_command": target.submit_command,
            "submit_root": target.submit_root,
            "sync_command": target.sync_command,
            "ssh_alias": target.ssh_alias,
        }

    def _submission_context(self, target: Target, resources: Any | None = None) -> dict[str, Any]:
        scheduler = infer_scheduler(target.submit_command, target.scheduler)
        context = {
            "target": target.name,
            "scheduler": scheduler,
            "submit_command": target.submit_command,
            "submit_root": target.submit_root,
            "vpn_profile": target.vpn_profile,
            "recommended_now": _empty_recommendation("any"),
            "fallback_when_full": _empty_recommendation("any"),
            "task_profiles": [],
        }
        task_profiles = target.resolved_task_profiles()
        if resources is None:
            context["task_profiles"] = [
                {
                    "name": name,
                    "policy": policy,
                    "recommended_now": _empty_recommendation(name),
                    "fallback_when_full": _empty_recommendation(name),
                    "recommended_ppn": None,
                }
                for name, policy in task_profiles.items()
            ]
            return context
        context["recommended_now"] = asdict(_recommendation_for(resources.recommendations, "any"))
        context["fallback_when_full"] = asdict(_recommendation_for(resources.fallbacks, "any"))
        context["task_profiles"] = [
            asdict(task_profile_recommendation(resources.queues, task_profiles, name))
            for name in task_profiles
        ]
        return context

    def list_runs(self, *, force_refresh: bool = False, target_name: str | None = None) -> dict[str, Any]:
        if force_refresh:
            self._refresh_automation_runs(target_name=target_name)
        return {
            "runs": self.automation.list_runs(target=target_name),
            **self._runs_local_data_payload(),
        }

    def run_detail(self, run_id: str, *, force_refresh: bool = False, attempt_index: int | None = None) -> dict[str, Any]:
        if force_refresh:
            self._refresh_automation_runs(run_id)
        try:
            return self.automation.get_run_detail(run_id, attempt_index=attempt_index)
        except RuntimeError as exc:
            raise DashboardRequestError(str(exc), status=HTTPStatus.NOT_FOUND) from exc

    def approve_run(self, run_id: str, *, action: str, note: str | None, attempt_index: int | None = None) -> dict[str, Any]:
        try:
            return {"run": self._serialize_run_payload(self.automation.approve(run_id, action=action, note=note, attempt_index=attempt_index))}
        except RuntimeError as exc:
            raise DashboardRequestError(str(exc), status=HTTPStatus.BAD_REQUEST) from exc

    def request_retry_run(
        self,
        run_id: str,
        *,
        attempt_index: int | None,
        note: str | None,
        queue: str | None,
        ppn: int | None,
        walltime: str | None,
        retry_action_type: str | None,
        selected_restart_file: str | None,
        selected_resume_step: int | None,
        selected_wfn_file: str | None,
        edited_input_text: str | None,
    ) -> dict[str, Any]:
        try:
            return {
                "run": self._serialize_run_payload(
                    self.automation.request_retry(
                        run_id,
                        attempt_index=attempt_index,
                        note=note,
                        queue=queue,
                        ppn=ppn,
                        walltime=walltime,
                        retry_action_type=retry_action_type,
                        selected_restart_file=selected_restart_file,
                        selected_resume_step=selected_resume_step,
                        selected_wfn_file=selected_wfn_file,
                        edited_input_text=edited_input_text,
                    )
                )
            }
        except RuntimeError as exc:
            raise DashboardRequestError(str(exc), status=HTTPStatus.BAD_REQUEST) from exc

    def preview_retry_run(
        self,
        run_id: str,
        *,
        attempt_index: int | None,
        queue: str | None,
        ppn: int | None,
        walltime: str | None,
        retry_action_type: str | None,
        selected_restart_file: str | None,
        selected_resume_step: int | None,
        selected_wfn_file: str | None,
        rebuild_input: bool,
    ) -> dict[str, Any]:
        try:
            return self.automation.preview_retry_request(
                run_id,
                attempt_index=attempt_index,
                queue=queue,
                ppn=ppn,
                walltime=walltime,
                retry_action_type=retry_action_type,
                selected_restart_file=selected_restart_file,
                selected_resume_step=selected_resume_step,
                selected_wfn_file=selected_wfn_file,
                rebuild_input=rebuild_input,
            )
        except RuntimeError as exc:
            raise DashboardRequestError(str(exc), status=HTTPStatus.BAD_REQUEST) from exc

    def withdraw_retry_run(self, run_id: str, *, note: str | None, attempt_index: int | None = None) -> dict[str, Any]:
        try:
            return {"run": self._serialize_run_payload(self.automation.withdraw_retry_request(run_id, note=note, attempt_index=attempt_index))}
        except RuntimeError as exc:
            raise DashboardRequestError(str(exc), status=HTTPStatus.BAD_REQUEST) from exc

    def analyze_run(self, run_id: str, *, attempt_index: int | None = None) -> dict[str, Any]:
        try:
            return {"run": self._serialize_run_payload(self.automation.analyze_run(run_id, attempt_index=attempt_index))}
        except RuntimeError as exc:
            raise DashboardRequestError(str(exc), status=HTTPStatus.BAD_REQUEST) from exc

    def cancel_run(self, run_id: str, *, note: str | None) -> dict[str, Any]:
        try:
            return {"run": self._serialize_run_payload(self.automation.cancel(run_id, note=note))}
        except RuntimeError as exc:
            raise DashboardRequestError(str(exc), status=HTTPStatus.BAD_REQUEST) from exc

    def analysis_file(self, run_id: str, *, kind: str, name: str | None = None) -> tuple[Path, str]:
        try:
            detail = self.automation.get_run_detail(run_id)
        except RuntimeError as exc:
            raise DashboardRequestError(str(exc), status=HTTPStatus.NOT_FOUND) from exc
        run = dict(detail.get("run") or {})
        analysis = dict(run.get("analysis") or {})
        run_dir_text = str(run.get("run_dir") or "").strip()
        if not analysis or not run_dir_text:
            raise DashboardRequestError("No analysis outputs are available for this run", status=HTTPStatus.NOT_FOUND)
        requested_kind = str(kind or "").strip().lower()
        requested_name = str(name or "").strip()
        if requested_kind == "summary":
            selected = str(analysis.get("summary_path") or "").strip()
        elif requested_kind == "table":
            selected = str((analysis.get("table_paths") or {}).get(requested_name) or "").strip()
        elif requested_kind == "plot":
            selected = str((analysis.get("plot_paths") or {}).get(requested_name) or "").strip()
        else:
            raise DashboardRequestError("Unsupported analysis file kind", status=HTTPStatus.BAD_REQUEST)
        if not selected:
            raise DashboardRequestError("Requested analysis file was not found", status=HTTPStatus.NOT_FOUND)
        run_dir = Path(run_dir_text).expanduser().resolve()
        path = Path(selected).expanduser().resolve()
        try:
            path.relative_to(run_dir)
        except ValueError as exc:
            raise DashboardRequestError("Analysis file is outside the run workspace", status=HTTPStatus.BAD_REQUEST) from exc
        if not path.exists() or not path.is_file():
            raise DashboardRequestError("Requested analysis file does not exist", status=HTTPStatus.NOT_FOUND)
        return path, (mimetypes.guess_type(str(path))[0] or "application/octet-stream")

    def import_remote_run(
        self,
        *,
        software: str | None,
        target: str | None,
        job_id: str | None,
        remote_dir: str | None,
        task_profile: str | None = None,
        input_file: str | None = None,
        job_name: str | None = None,
        queue: str | None = None,
        ppn: str | None = None,
        walltime: str | None = None,
        account: str | None = None,
    ) -> dict[str, Any]:
        target_name = (target or "").strip()
        software_name = (software or "").strip().lower()
        job_id_value = (job_id or "").strip()
        remote_dir_value = (remote_dir or "").strip()
        if not target_name:
            raise DashboardRequestError("Target is required for remote import", status=HTTPStatus.BAD_REQUEST)
        if not software_name:
            raise DashboardRequestError("Software is required for remote import", status=HTTPStatus.BAD_REQUEST)
        if not self.automation.supports_import(software_name):
            raise DashboardRequestError(
                f"Remote import is not available for {software_name!r}",
                status=HTTPStatus.BAD_REQUEST,
            )
        if not job_id_value:
            raise DashboardRequestError("job_id is required for remote import", status=HTTPStatus.BAD_REQUEST)
        if not remote_dir_value:
            raise DashboardRequestError("remote_dir is required for remote import", status=HTTPStatus.BAD_REQUEST)
        self._submission_target(target_name)
        selected_ppn: int | None = None
        if ppn and ppn.strip():
            try:
                selected_ppn = int(ppn.strip())
            except ValueError as exc:
                raise DashboardRequestError("PPN must be an integer", status=HTTPStatus.BAD_REQUEST) from exc
            if selected_ppn <= 0:
                raise DashboardRequestError("PPN must be greater than zero", status=HTTPStatus.BAD_REQUEST)
        try:
            run = self.automation.import_remote_run(
                ImportedRunSpec(
                    software=software_name,
                    target=target_name,
                    job_id=job_id_value,
                    remote_dir=remote_dir_value,
                    task_profile=(task_profile or "").strip() or software_name,
                    input_file=(input_file or "").strip() or None,
                    job_name=(job_name or "").strip() or None,
                    account=(account or "").strip() or "default",
                    queue=(queue or "").strip() or None,
                    ppn=selected_ppn,
                    walltime=(walltime or "").strip() or None,
                )
            )
        except DuplicateRunError as exc:
            raise DashboardRequestError(
                str(exc),
                status=HTTPStatus.CONFLICT,
                payload={"run": self._serialize_run_payload(exc.existing_run)},
            ) from exc
        except RuntimeError as exc:
            raise DashboardRequestError(str(exc), status=HTTPStatus.BAD_REQUEST) from exc
        return {"run": self._serialize_run_payload(run)}

    def delete_run(self, run_id: str) -> dict[str, Any]:
        try:
            return self.automation.delete_run(run_id)
        except RuntimeError as exc:
            message = str(exc)
            status = HTTPStatus.NOT_FOUND if message.startswith("Unknown run:") else HTTPStatus.BAD_REQUEST
            raise DashboardRequestError(message, status=status) from exc

    def delete_run_attempt(self, run_id: str, *, attempt_index: int) -> dict[str, Any]:
        if attempt_index < 0:
            raise DashboardRequestError("attempt_index must be >= 0", status=HTTPStatus.BAD_REQUEST)
        try:
            return self.automation.delete_run_attempt(run_id, attempt_index=attempt_index)
        except RuntimeError as exc:
            message = str(exc)
            status = HTTPStatus.NOT_FOUND if message.startswith("Unknown ") else HTTPStatus.BAD_REQUEST
            raise DashboardRequestError(message, status=status) from exc

    def restore_run_attempt(self, run_id: str, *, attempt_index: int) -> dict[str, Any]:
        if attempt_index < 0:
            raise DashboardRequestError("attempt_index must be >= 0", status=HTTPStatus.BAD_REQUEST)
        try:
            return self.automation.restore_run_attempt(run_id, attempt_index=attempt_index)
        except RuntimeError as exc:
            message = str(exc)
            status = HTTPStatus.NOT_FOUND if message.startswith("Unknown ") else HTTPStatus.BAD_REQUEST
            raise DashboardRequestError(message, status=status) from exc

    def delete_run_group(self, group_id: str) -> dict[str, Any]:
        if not group_id.strip():
            raise DashboardRequestError("group_id is required", status=HTTPStatus.BAD_REQUEST)
        try:
            return self.automation.delete_task_group(group_id.strip())
        except RuntimeError as exc:
            message = str(exc)
            status = HTTPStatus.NOT_FOUND if message.startswith("Unknown task group:") else HTTPStatus.BAD_REQUEST
            raise DashboardRequestError(message, status=status) from exc

    def open_runs_local_data_dir(self) -> dict[str, Any]:
        payload = self._runs_local_data_payload()
        local_data_dir = Path(payload["local_data_dir"])
        try:
            _open_in_file_manager(local_data_dir)
        except Exception as exc:
            raise DashboardRequestError(
                f"Could not open local runs data folder: {exc}",
                status=HTTPStatus.INTERNAL_SERVER_ERROR,
            ) from exc
        return {"ok": True, **payload}

    def _refresh_automation_runs(self, run_id: str | None = None, *, target_name: str | None = None) -> None:
        refresh = getattr(self.automation, "refresh_runs", None)
        if callable(refresh):
            try:
                refresh(run_id, target_name=target_name)
            except Exception as exc:
                if run_id:
                    label = f"run {run_id}"
                elif target_name:
                    label = f"runs for target {target_name}"
                else:
                    label = "runs"
                _log_terminal_exception(f"automation refresh failed for {label}", exc)
                return

    def _serialize_run_payload(self, run: Any) -> dict[str, Any]:
        serializer = getattr(self.automation, "serialize_run", None)
        if callable(serializer):
            payload = serializer(run)
            if isinstance(payload, dict):
                manifest = dict(payload.get("manifest") or {})
                attempts = list(payload.get("attempts") or manifest.get("attempts") or [])
                current_attempt_index = int(payload.get("current_attempt_index") or manifest.get("current_attempt_index") or 0)
                current_attempt = next(
                    (item for item in attempts if int(item.get("attempt_index") or -1) == current_attempt_index),
                    {},
                )
                payload.setdefault("current_attempt_index", current_attempt_index)
                payload.setdefault("current_attempt", current_attempt)
                payload.setdefault("current_retry_reason", manifest.get("current_retry_reason"))
                payload.setdefault("current_retry_action_type", manifest.get("current_retry_action_type"))
            return payload
        if hasattr(run, "__dataclass_fields__"):
            payload = asdict(run)
            manifest = dict(payload.get("manifest") or {})
            attempts = list(manifest.get("attempts") or [])
            current_attempt_index = int(manifest.get("current_attempt_index") or 0)
            current_attempt = next(
                (item for item in attempts if int(item.get("attempt_index") or -1) == current_attempt_index),
                {},
            )
            payload.setdefault("current_attempt_index", current_attempt_index)
            payload.setdefault("current_attempt", current_attempt)
            payload.setdefault("current_retry_reason", manifest.get("current_retry_reason"))
            payload.setdefault("current_retry_action_type", manifest.get("current_retry_action_type"))
            return payload
        return dict(run)

    def _runs_local_data_payload(self) -> dict[str, str]:
        repo = getattr(self.automation, "repo", None)
        repo_path = getattr(repo, "path", None) or default_runs_db_path()
        path = Path(repo_path)
        return {
            "local_data_dir": str(path.parent),
            "local_runs_db": str(path),
        }


def create_dashboard_handler(service: DashboardService, session_controller: DashboardSessionController | None = None):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            query = parse_qs(parsed.query)
            if path == "/api/session/state":
                if session_controller is None:
                    self._send_json({"error": "Session auto-stop is not enabled"}, status=HTTPStatus.NOT_FOUND)
                    return
                self._send_json(session_controller.snapshot())
                return
            if path in {"/", "/mobile", "/mobile/"}:
                requested_target = None
                requested_target = next(iter(query.get("target", [])), None)
                self._send_html(
                    render_dashboard_html(
                        service,
                        requested_target,
                        session_controller=session_controller,
                        mobile_mode=path in {"/mobile", "/mobile/"},
                    )
                )
                return

            if path == "/api/targets":
                try:
                    self._send_json({"targets": service.list_targets()})
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_internal_error(exc)
                return

            if path.startswith("/api/targets/") and path.endswith("/snapshot"):
                encoded_name = path[len("/api/targets/") : -len("/snapshot")].strip("/")
                target_name = unquote(encoded_name)
                force_refresh = next(iter(query.get("refresh", [])), "").strip().lower() in {"1", "true", "yes"}
                try:
                    self._send_json(service.target_payload(target_name, force_refresh=force_refresh))
                except KeyError:
                    self._send_json({"error": f"Unknown target: {target_name}"}, status=HTTPStatus.NOT_FOUND)
                except DashboardRequestError as exc:
                    self._send_dashboard_request_error(exc)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_internal_error(exc)
                return

            if path == "/api/runs":
                force_refresh = next(iter(query.get("refresh", [])), "").strip().lower() in {"1", "true", "yes"}
                target_name = next(iter(query.get("target", [])), "").strip() or None
                try:
                    self._send_json(service.list_runs(force_refresh=force_refresh, target_name=target_name))
                except DashboardRequestError as exc:
                    self._send_dashboard_request_error(exc, payload=exc.payload)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_internal_error(exc)
                return

            if path.startswith("/api/runs/") and path.endswith("/analysis-file"):
                run_id = unquote(path[len("/api/runs/") : -len("/analysis-file")].strip("/"))
                try:
                    file_path, content_type = service.analysis_file(
                        run_id,
                        kind=next(iter(query.get("kind", [])), ""),
                        name=next(iter(query.get("name", [])), "") or None,
                    )
                    self._send_file(file_path, content_type=content_type)
                except DashboardRequestError as exc:
                    self._send_dashboard_request_error(exc, payload=exc.payload)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_internal_error(exc)
                return

            if path.startswith("/api/runs/"):
                run_id = unquote(path[len("/api/runs/") :].strip("/"))
                force_refresh = next(iter(query.get("refresh", [])), "").strip().lower() in {"1", "true", "yes"}
                attempt_index_text = next(iter(query.get("attempt", [])), "").strip()
                try:
                    self._send_json(
                        service.run_detail(
                            run_id,
                            force_refresh=force_refresh,
                            attempt_index=int(attempt_index_text) if attempt_index_text else None,
                        )
                    )
                except DashboardRequestError as exc:
                    self._send_dashboard_request_error(exc, payload=exc.payload)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_internal_error(exc)
                return

            self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path == "/api/session/heartbeat":
                _ = self.rfile.read(int(self.headers.get("Content-Length", "0") or "0"))
                if session_controller is None:
                    self._send_json({"error": "Session auto-stop is not enabled"}, status=HTTPStatus.NOT_FOUND)
                    return
                session_controller.record_heartbeat()
                self._send_json({"ok": True})
                return

            if path == "/api/session/disconnect":
                _ = self.rfile.read(int(self.headers.get("Content-Length", "0") or "0"))
                if session_controller is None:
                    self._send_json({"error": "Session auto-stop is not enabled"}, status=HTTPStatus.NOT_FOUND)
                    return
                session_controller.note_disconnect()
                self._send_json({"ok": True})
                return

            if path.startswith("/api/targets/") and path.endswith("/submit"):
                encoded_name = path[len("/api/targets/") : -len("/submit")].strip("/")
                target_name = unquote(encoded_name)
                try:
                    content_length = int(self.headers.get("Content-Length", "0") or "0")
                    body = self.rfile.read(content_length)
                    fields, uploads = _parse_multipart_form(
                        content_type=self.headers.get("Content-Type", ""),
                        body=body,
                    )
                    result = service.submit_uploaded_task(
                        target_name,
                        uploads,
                        queue=_first_field(fields, "queue"),
                        job_name=_first_field(fields, "job_name"),
                        task_profile=_first_field(fields, "task_profile"),
                        project_name=_first_field(fields, "project_name"),
                        batch_mode=_first_field(fields, "batch_mode"),
                    )
                    self._send_json(result)
                except KeyError:
                    self._send_json({"error": f"Unknown target: {target_name}"}, status=HTTPStatus.NOT_FOUND)
                except DashboardRequestError as exc:
                    self._send_dashboard_request_error(exc)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_internal_error(exc)
                return

            if path.startswith("/api/targets/") and path.endswith("/submit-task"):
                encoded_name = path[len("/api/targets/") : -len("/submit-task")].strip("/")
                target_name = unquote(encoded_name)
                try:
                    content_length = int(self.headers.get("Content-Length", "0") or "0")
                    body = self.rfile.read(content_length)
                    fields, uploads = _parse_multipart_form(
                        content_type=self.headers.get("Content-Type", ""),
                        body=body,
                    )
                    result = service.submit_task(
                        target_name,
                        uploads,
                        mode=_first_field(fields, "mode"),
                        software=_first_field(fields, "software"),
                        queue=_first_field(fields, "queue"),
                        job_name=_first_field(fields, "job_name"),
                        task_profile=_first_field(fields, "task_profile"),
                        ppn=_first_field(fields, "ppn"),
                        walltime=_first_field(fields, "walltime"),
                        input_file=_first_field(fields, "input_file"),
                        project_name=_first_field(fields, "project_name"),
                        batch_mode=_first_field(fields, "batch_mode"),
                    )
                    self._send_json(result)
                except KeyError:
                    self._send_json({"error": f"Unknown target: {target_name}"}, status=HTTPStatus.NOT_FOUND)
                except DashboardRequestError as exc:
                    self._send_dashboard_request_error(exc)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_internal_error(exc)
                return

            if path.startswith("/api/targets/") and path.endswith("/submit-generated"):
                encoded_name = path[len("/api/targets/") : -len("/submit-generated")].strip("/")
                target_name = unquote(encoded_name)
                try:
                    content_length = int(self.headers.get("Content-Length", "0") or "0")
                    body = self.rfile.read(content_length)
                    fields, uploads = _parse_multipart_form(
                        content_type=self.headers.get("Content-Type", ""),
                        body=body,
                    )
                    result = service.submit_generated_task(
                        target_name,
                        uploads,
                        software=_first_field(fields, "software"),
                        queue=_first_field(fields, "queue"),
                        job_name=_first_field(fields, "job_name"),
                        task_profile=_first_field(fields, "task_profile"),
                        ppn=_first_field(fields, "ppn"),
                        walltime=_first_field(fields, "walltime"),
                        input_file=_first_field(fields, "input_file"),
                        project_name=_first_field(fields, "project_name"),
                        batch_mode=_first_field(fields, "batch_mode"),
                    )
                    self._send_json(result)
                except KeyError:
                    self._send_json({"error": f"Unknown target: {target_name}"}, status=HTTPStatus.NOT_FOUND)
                except DashboardRequestError as exc:
                    self._send_dashboard_request_error(exc)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_internal_error(exc)
                return

            if path.startswith("/api/targets/") and path.endswith("/preview-cp2k-spec"):
                encoded_name = path[len("/api/targets/") : -len("/preview-cp2k-spec")].strip("/")
                target_name = unquote(encoded_name)
                try:
                    content_length = int(self.headers.get("Content-Length", "0") or "0")
                    body = self.rfile.read(content_length)
                    fields, uploads = _parse_multipart_form(
                        content_type=self.headers.get("Content-Type", ""),
                        body=body,
                    )
                    result = service.preview_cp2k_spec_task(
                        target_name,
                        uploads,
                        task_id=_first_field(fields, "task_id"),
                        task_intent=_first_field(fields, "task_intent"),
                        parameter_overrides=_collect_cp2k_parameter_overrides(fields),
                        material_profile=_first_field(fields, "material_profile"),
                        system_profile=_first_field(fields, "system_profile"),
                        task_blueprint=_first_field(fields, "task_blueprint"),
                        patch_ids=list(fields.get("patch_id") or []),
                        recipe_id=_first_field(fields, "recipe_id"),
                        previous_task_blueprint=_first_field(fields, "previous_task_blueprint"),
                        downstream_goal=_first_field(fields, "downstream_goal"),
                        queue=_first_field(fields, "queue"),
                        job_name=_first_field(fields, "job_name"),
                        ppn=_first_field(fields, "ppn"),
                        walltime=_first_field(fields, "walltime"),
                        project_name=_first_field(fields, "project_name"),
                    )
                    self._send_json(result)
                except KeyError:
                    self._send_json({"error": f"Unknown target: {target_name}"}, status=HTTPStatus.NOT_FOUND)
                except DashboardRequestError as exc:
                    self._send_dashboard_request_error(exc, payload=exc.payload)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_internal_error(exc)
                return

            if path.startswith("/api/targets/") and path.endswith("/submit-cp2k-spec"):
                encoded_name = path[len("/api/targets/") : -len("/submit-cp2k-spec")].strip("/")
                target_name = unquote(encoded_name)
                try:
                    content_length = int(self.headers.get("Content-Length", "0") or "0")
                    payload = json.loads((self.rfile.read(content_length) or b"{}").decode("utf-8"))
                    self._send_json(
                        service.submit_cp2k_spec_task(
                            target_name,
                            task_id=payload.get("task_id"),
                            context_text=payload.get("context_text"),
                            input_text=payload.get("input_text"),
                            queue=payload.get("queue"),
                            job_name=payload.get("job_name"),
                            task_profile=payload.get("task_profile"),
                            ppn=payload.get("ppn"),
                            walltime=payload.get("walltime"),
                            project_name=payload.get("project_name"),
                        )
                    )
                except KeyError:
                    self._send_json({"error": f"Unknown target: {target_name}"}, status=HTTPStatus.NOT_FOUND)
                except DashboardRequestError as exc:
                    self._send_dashboard_request_error(exc, payload=exc.payload)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_internal_error(exc)
                return

            if path.startswith("/api/targets/") and path.endswith("/export-cp2k-spec-local"):
                encoded_name = path[len("/api/targets/") : -len("/export-cp2k-spec-local")].strip("/")
                target_name = unquote(encoded_name)
                try:
                    content_length = int(self.headers.get("Content-Length", "0") or "0")
                    payload = json.loads((self.rfile.read(content_length) or b"{}").decode("utf-8"))
                    self._send_json(
                        service.export_cp2k_spec_task_local(
                            target_name,
                            task_id=payload.get("task_id"),
                            context_text=payload.get("context_text"),
                            input_text=payload.get("input_text"),
                            open_dir=bool(payload.get("open_dir", False)),
                        )
                    )
                except KeyError:
                    self._send_json({"error": f"Unknown target: {target_name}"}, status=HTTPStatus.NOT_FOUND)
                except DashboardRequestError as exc:
                    self._send_dashboard_request_error(exc, payload=exc.payload)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_internal_error(exc)
                return

            if path == "/api/runs/import-remote":
                try:
                    content_length = int(self.headers.get("Content-Length", "0") or "0")
                    payload = json.loads((self.rfile.read(content_length) or b"{}").decode("utf-8"))
                    self._send_json(
                        service.import_remote_run(
                            software=payload.get("software"),
                            target=payload.get("target"),
                            job_id=payload.get("job_id"),
                            remote_dir=payload.get("remote_dir"),
                            task_profile=payload.get("task_profile"),
                            input_file=payload.get("input_file"),
                            job_name=payload.get("job_name"),
                            queue=payload.get("queue"),
                            ppn=payload.get("ppn"),
                            walltime=payload.get("walltime"),
                            account=payload.get("account"),
                        )
                    )
                except DashboardRequestError as exc:
                    self._send_dashboard_request_error(exc, payload=exc.payload)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_internal_error(exc)
                return

            if path == "/api/monitor-schemas/save":
                try:
                    content_length = int(self.headers.get("Content-Length", "0") or "0")
                    payload = json.loads((self.rfile.read(content_length) or b"{}").decode("utf-8"))
                    self._send_json(
                        service.save_monitor_schema(
                            target_name=payload.get("target"),
                            payload=dict(payload.get("schema") or {}),
                        )
                    )
                except DashboardRequestError as exc:
                    self._send_dashboard_request_error(exc, payload=exc.payload)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_internal_error(exc)
                return

            if path == "/api/monitor-schemas/delete":
                try:
                    content_length = int(self.headers.get("Content-Length", "0") or "0")
                    payload = json.loads((self.rfile.read(content_length) or b"{}").decode("utf-8"))
                    self._send_json(
                        service.delete_monitor_schema(
                            target_name=payload.get("target"),
                            kind=payload.get("kind"),
                        )
                    )
                except DashboardRequestError as exc:
                    self._send_dashboard_request_error(exc, payload=exc.payload)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_internal_error(exc)
                return

            if path == "/api/monitor-schemas/preview":
                try:
                    content_length = int(self.headers.get("Content-Length", "0") or "0")
                    payload = json.loads((self.rfile.read(content_length) or b"{}").decode("utf-8"))
                    self._send_json(
                        service.preview_monitor_schema(
                            payload=dict(payload.get("schema") or {}),
                            sample_input_text=payload.get("sample_input_text"),
                            sample_main_output_text=payload.get("sample_main_output_text"),
                            sample_stdout_text=payload.get("sample_stdout_text"),
                            sample_artifact_names=payload.get("sample_artifact_names"),
                            run_status=payload.get("run_status"),
                        )
                    )
                except DashboardRequestError as exc:
                    self._send_dashboard_request_error(exc, payload=exc.payload)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_internal_error(exc)
                return

            if path == "/api/runs/open-local-data":
                try:
                    _ = self.rfile.read(int(self.headers.get("Content-Length", "0") or "0"))
                    self._send_json(service.open_runs_local_data_dir())
                except DashboardRequestError as exc:
                    self._send_dashboard_request_error(exc, payload=exc.payload)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_internal_error(exc)
                return

            if path.startswith("/api/runs/") and path.endswith("/approve"):
                run_id = unquote(path[len("/api/runs/") : -len("/approve")].strip("/"))
                try:
                    content_length = int(self.headers.get("Content-Length", "0") or "0")
                    payload = json.loads((self.rfile.read(content_length) or b"{}").decode("utf-8"))
                    self._send_json(
                        service.approve_run(
                            run_id,
                            action=str(payload.get("action") or ""),
                            note=payload.get("note"),
                            attempt_index=int(payload.get("attempt_index")) if payload.get("attempt_index") is not None else None,
                        )
                    )
                except DashboardRequestError as exc:
                    self._send_dashboard_request_error(exc, payload=exc.payload)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_internal_error(exc)
                return

            if path.startswith("/api/runs/") and path.endswith("/retry"):
                run_id = unquote(path[len("/api/runs/") : -len("/retry")].strip("/"))
                try:
                    content_length = int(self.headers.get("Content-Length", "0") or "0")
                    payload = json.loads((self.rfile.read(content_length) or b"{}").decode("utf-8"))
                    self._send_json(
                        service.request_retry_run(
                            run_id,
                            attempt_index=int(payload.get("attempt_index")) if payload.get("attempt_index") is not None else None,
                            note=payload.get("note"),
                            queue=payload.get("queue"),
                            ppn=payload.get("ppn"),
                            walltime=payload.get("walltime"),
                            retry_action_type=payload.get("retry_action_type"),
                            selected_restart_file=payload.get("selected_restart_file"),
                            selected_resume_step=int(payload.get("selected_resume_step")) if payload.get("selected_resume_step") is not None else None,
                            selected_wfn_file=payload.get("selected_wfn_file"),
                            edited_input_text=payload.get("edited_input_text"),
                        )
                    )
                except DashboardRequestError as exc:
                    self._send_dashboard_request_error(exc, payload=exc.payload)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_internal_error(exc)
                return

            if path.startswith("/api/runs/") and path.endswith("/retry-preview"):
                run_id = unquote(path[len("/api/runs/") : -len("/retry-preview")].strip("/"))
                try:
                    content_length = int(self.headers.get("Content-Length", "0") or "0")
                    payload = json.loads((self.rfile.read(content_length) or b"{}").decode("utf-8"))
                    self._send_json(
                        service.preview_retry_run(
                            run_id,
                            attempt_index=int(payload.get("attempt_index")) if payload.get("attempt_index") is not None else None,
                            queue=payload.get("queue"),
                            ppn=payload.get("ppn"),
                            walltime=payload.get("walltime"),
                            retry_action_type=payload.get("retry_action_type"),
                            selected_restart_file=payload.get("selected_restart_file"),
                            selected_resume_step=int(payload.get("selected_resume_step")) if payload.get("selected_resume_step") is not None else None,
                            selected_wfn_file=payload.get("selected_wfn_file"),
                            rebuild_input=bool(payload.get("rebuild_input")),
                        )
                    )
                except DashboardRequestError as exc:
                    self._send_dashboard_request_error(exc, payload=exc.payload)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_internal_error(exc)
                return

            if path.startswith("/api/runs/") and path.endswith("/retry-withdraw"):
                run_id = unquote(path[len("/api/runs/") : -len("/retry-withdraw")].strip("/"))
                try:
                    content_length = int(self.headers.get("Content-Length", "0") or "0")
                    payload = json.loads((self.rfile.read(content_length) or b"{}").decode("utf-8"))
                    self._send_json(
                        service.withdraw_retry_run(
                            run_id,
                            note=payload.get("note"),
                            attempt_index=int(payload.get("attempt_index")) if payload.get("attempt_index") is not None else None,
                        )
                    )
                except DashboardRequestError as exc:
                    self._send_dashboard_request_error(exc, payload=exc.payload)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_internal_error(exc)
                return

            if path.startswith("/api/runs/") and path.endswith("/cancel"):
                run_id = unquote(path[len("/api/runs/") : -len("/cancel")].strip("/"))
                try:
                    content_length = int(self.headers.get("Content-Length", "0") or "0")
                    payload = json.loads((self.rfile.read(content_length) or b"{}").decode("utf-8"))
                    self._send_json(service.cancel_run(run_id, note=payload.get("note")))
                except DashboardRequestError as exc:
                    self._send_dashboard_request_error(exc, payload=exc.payload)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_internal_error(exc)
                return

            if path.startswith("/api/runs/") and path.endswith("/analyze"):
                run_id = unquote(path[len("/api/runs/") : -len("/analyze")].strip("/"))
                try:
                    content_length = int(self.headers.get("Content-Length", "0") or "0")
                    payload = json.loads((self.rfile.read(content_length) or b"{}").decode("utf-8"))
                    self._send_json(
                        service.analyze_run(
                            run_id,
                            attempt_index=int(payload.get("attempt_index")) if payload.get("attempt_index") is not None else None,
                        )
                    )
                except DashboardRequestError as exc:
                    self._send_dashboard_request_error(exc, payload=exc.payload)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_internal_error(exc)
                return

            if path.startswith("/api/runs/") and path.endswith("/delete"):
                run_id = unquote(path[len("/api/runs/") : -len("/delete")].strip("/"))
                try:
                    _ = self.rfile.read(int(self.headers.get("Content-Length", "0") or "0"))
                    self._send_json(service.delete_run(run_id))
                except DashboardRequestError as exc:
                    self._send_dashboard_request_error(exc, payload=exc.payload)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_internal_error(exc)
                return

            if path.startswith("/api/runs/") and path.endswith("/attempt-delete"):
                run_id = unquote(path[len("/api/runs/") : -len("/attempt-delete")].strip("/"))
                try:
                    content_length = int(self.headers.get("Content-Length", "0") or "0")
                    payload = json.loads((self.rfile.read(content_length) or b"{}").decode("utf-8"))
                    if payload.get("attempt_index") is None:
                        raise DashboardRequestError("attempt_index is required", status=HTTPStatus.BAD_REQUEST)
                    self._send_json(service.delete_run_attempt(run_id, attempt_index=int(payload.get("attempt_index"))))
                except DashboardRequestError as exc:
                    self._send_dashboard_request_error(exc, payload=exc.payload)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_internal_error(exc)
                return

            if path.startswith("/api/runs/") and path.endswith("/attempt-restore"):
                run_id = unquote(path[len("/api/runs/") : -len("/attempt-restore")].strip("/"))
                try:
                    content_length = int(self.headers.get("Content-Length", "0") or "0")
                    payload = json.loads((self.rfile.read(content_length) or b"{}").decode("utf-8"))
                    if payload.get("attempt_index") is None:
                        raise DashboardRequestError("attempt_index is required", status=HTTPStatus.BAD_REQUEST)
                    self._send_json(service.restore_run_attempt(run_id, attempt_index=int(payload.get("attempt_index"))))
                except DashboardRequestError as exc:
                    self._send_dashboard_request_error(exc, payload=exc.payload)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_internal_error(exc)
                return

            if path == "/api/run-groups/delete":
                try:
                    content_length = int(self.headers.get("Content-Length", "0") or "0")
                    payload = json.loads((self.rfile.read(content_length) or b"{}").decode("utf-8"))
                    self._send_json(service.delete_run_group(str(payload.get("group_id") or "")))
                except DashboardRequestError as exc:
                    self._send_dashboard_request_error(exc, payload=exc.payload)
                except Exception as exc:  # pragma: no cover - safety net
                    self._send_internal_error(exc)
                return

            self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

        def log_message(self, format: str, *args: object) -> None:  # noqa: A003
            return

        def _send_html(self, html: str, status: HTTPStatus = HTTPStatus.OK) -> None:
            encoded = html.encode("utf-8")
            _send_response_bytes(
                self,
                body=encoded,
                status=status,
                content_type="text/html; charset=utf-8",
                cache_control="no-store, max-age=0",
                pragma="no-cache",
            )

        def _send_json(self, payload: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
            encoded = dumps_json(payload).encode("utf-8")
            _send_response_bytes(
                self,
                body=encoded,
                status=status,
                content_type="application/json; charset=utf-8",
                cache_control="no-store",
            )

        def _send_file(self, path: Path, *, content_type: str, status: HTTPStatus = HTTPStatus.OK) -> None:
            encoded = path.read_bytes()
            _send_response_bytes(
                self,
                body=encoded,
                status=status,
                content_type=content_type,
                cache_control="no-store",
            )

        def _send_internal_error(self, exc: Exception) -> None:
            _log_terminal_exception(f"{self.command} {self.path}", exc)
            self._send_json({"error": str(exc)}, status=HTTPStatus.INTERNAL_SERVER_ERROR)

        def _send_dashboard_request_error(
            self,
            exc: DashboardRequestError,
            *,
            payload: dict[str, Any] | None = None,
        ) -> None:
            if exc.status >= HTTPStatus.INTERNAL_SERVER_ERROR:
                _log_terminal_exception(f"{self.command} {self.path}", exc.__cause__ or exc)
            self._send_json({"error": str(exc), **(payload or {})}, status=exc.status)

    return Handler


def render_dashboard_html(
    service: DashboardService,
    focus_target: str | None,
    *,
    session_controller: DashboardSessionController | None = None,
    mobile_mode: bool = False,
) -> str:
    targets = service.list_targets()
    target_name = focus_target if focus_target and any(item["name"] == focus_target for item in targets) else None
    if target_name is None and targets:
        target_name = targets[0]["name"]

    initial_status = "等待首次加载"
    initial_last_updated = "尚未加载任何数据。"
    overview_title = "选择一个集群"
    overview_meta = ""
    summary = ""
    buckets = ""
    recommendations = ""
    submission_bar = ""
    queue_table = ""
    target_rail = _render_target_rail(targets, target_name)

    if target_name:
        try:
            payload = service.target_payload(target_name)
            overview_title = payload["target"]["name"]
            overview_meta = f'{payload["target"]["scheduler"].upper()} · {payload["target"]["vpn_profile"]} · {payload["target"]["submit_command"] or "-"}'
            if payload["ensure"]["ok"] and payload["resources"]:
                initial_status = "快照已更新"
                initial_last_updated = "服务端首屏已预渲染。"
                summary = _render_initial_summary(payload)
                buckets = _render_initial_buckets(payload)
                recommendations = _render_initial_recommendations(payload)
                submission_bar = _render_initial_submission_bar(payload)
                queue_table = _render_initial_queue_table(payload)
            else:
                initial_status = "VPN 或可达性检查失败"
                initial_last_updated = payload["ensure"].get("message") or "当前无法获取快照。"
        except Exception as exc:
            _log_terminal_exception("dashboard initial render failed", exc)
            initial_status = "服务端首屏渲染失败"
            initial_last_updated = str(exc)

    html = DASHBOARD_HTML
    bootstrap_script = session_controller.bootstrap_script() if session_controller else "window.__AUTOSIMLAB_SESSION_ENABLED = false;"
    bootstrap_script += f"window.__AUTOSIMLAB_MOBILE_MODE = {'true' if mobile_mode else 'false'};"
    replacements = {
        "{{INITIAL_STATUS}}": _html_escape(initial_status),
        "{{INITIAL_LAST_UPDATED}}": _html_escape(initial_last_updated),
        "{{INITIAL_TARGET_RAIL}}": target_rail,
        "{{INITIAL_OVERVIEW_TITLE}}": _html_escape(overview_title),
        "{{INITIAL_OVERVIEW_META}}": _html_escape(overview_meta),
        "{{INITIAL_SUMMARY}}": summary,
        "{{INITIAL_BUCKETS}}": buckets,
        "{{INITIAL_RECOMMENDATIONS}}": recommendations,
        "{{INITIAL_SUBMISSION_BAR}}": submission_bar,
        "{{INITIAL_QUEUE_TABLE}}": queue_table,
        "{{SESSION_BOOTSTRAP}}": bootstrap_script,
    }
    for key, value in replacements.items():
        html = html.replace(key, value)
    return html


def _open_in_file_manager(path: Path) -> None:
    if sys.platform == "darwin":
        subprocess.run(["open", str(path)], check=True)
        return
    if sys.platform.startswith("win"):
        os.startfile(str(path))  # type: ignore[attr-defined]
        return
    subprocess.run(["xdg-open", str(path)], check=True)


def _allocate_cp2k_local_export_dir(root: Path, *, task_id: str, project: str) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    project_slug = _sanitize_local_export_slug(project or task_id)
    base = root / f"{stamp}-{project_slug}"
    candidate = base
    counter = 2
    while candidate.exists():
        candidate = root / f"{stamp}-{project_slug}-{counter}"
        counter += 1
    return candidate


def _sanitize_local_export_slug(value: str) -> str:
    normalized = re.sub(r"[^A-Za-z0-9._-]+", "-", str(value or "").strip()).strip("._-")
    return normalized or "cp2k-input"


def run_dashboard_server(
    *,
    broker: AutoSimLabBroker,
    host: str = "127.0.0.1",
    port: int = 8787,
    open_browser: bool = False,
    focus_target: str | None = None,
    session_controller: DashboardSessionController | None = None,
    session_stop_hook: Callable[[], None] | None = None,
    reuse_existing: bool = False,
) -> int:
    service = DashboardService(broker)
    try:
        server = ThreadingHTTPServer((host, port), create_dashboard_handler(service, session_controller=session_controller))
    except OSError as exc:
        if reuse_existing and exc.errno == errno.EADDRINUSE and dashboard_is_alive(host, port):
            url = dashboard_url(host, port)
            print(f"Dashboard already listening on {url}")
            if open_browser:
                webbrowser.open(dashboard_browser_url(host, port, focus_target=focus_target))
            return 0
        raise
    url = dashboard_url(host, server.server_address[1])
    print(f"Dashboard listening on {url}")
    if session_controller is not None:
        threading.Thread(
            target=_watch_dashboard_session,
            args=(server, session_controller, session_stop_hook),
            daemon=True,
        ).start()
    if open_browser:
        webbrowser.open(dashboard_browser_url(host, server.server_address[1], focus_target=focus_target))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nDashboard stopped.")
    finally:
        server.server_close()
    return 0


def dashboard_url(host: str = "127.0.0.1", port: int = 8787) -> str:
    return f"http://{host}:{port}"


def dashboard_browser_url(host: str = "127.0.0.1", port: int = 8787, *, focus_target: str | None = None) -> str:
    browser_host = "127.0.0.1" if host in {"0.0.0.0", "::"} else host
    base_url = dashboard_url(browser_host, port)
    if focus_target:
        return f"{base_url}/?target={quote(focus_target)}"
    return f"{base_url}/"


def dashboard_is_alive(host: str = "127.0.0.1", port: int = 8787, *, timeout: float = 1.0) -> bool:
    status_url = f"{dashboard_browser_url(host, port).rstrip('/')}/api/targets"
    request = urllib.request.Request(status_url, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return 200 <= response.status < 300
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return False


def _watch_dashboard_session(
    server: ThreadingHTTPServer,
    session_controller: DashboardSessionController,
    session_stop_hook: Callable[[], None] | None = None,
) -> None:
    interval = min(max(session_controller.heartbeat_interval_seconds, 1.0), 5.0)
    while True:
        time.sleep(interval)
        if session_controller.consume_timeout():
            if session_controller.stop_server_on_timeout:
                print("Dashboard session ended; stopping server.")
            else:
                print("Dashboard session ended; running idle cleanup while keeping server alive.")
            if session_stop_hook is not None:
                try:
                    session_stop_hook()
                except Exception as exc:  # pragma: no cover - defensive cleanup
                    _log_terminal_exception("Dashboard session stop hook failed.", exc)
            if session_controller.stop_server_on_timeout:
                server.shutdown()
                return


def _recommendation_for(items: list[dict[str, Any]] | list[Any], resource: str) -> Any:
    for item in items:
        current = item if isinstance(item, dict) else asdict(item)
        if current.get("resource") == resource:
            return item
    raise RuntimeError(f"Missing {resource} recommendation in scheduler snapshot")


def _empty_recommendation(resource: str) -> dict[str, Any]:
    return {"resource": resource, "queue": None, "reason": "No snapshot yet", "idle_nodes": 0, "queued_jobs": 0}


def _selected_task_profile_name(
    task_profiles: dict[str, str],
    requested_name: str | None,
    *,
    default_name: str,
) -> str:
    selected = requested_name.strip() if requested_name and requested_name.strip() else default_name
    if selected not in task_profiles:
        raise DashboardRequestError(
            f"Unknown task profile {selected!r}",
            status=HTTPStatus.BAD_REQUEST,
        )
    return selected


def _parse_multipart_form(*, content_type: str, body: bytes) -> tuple[dict[str, list[str]], list[dict[str, Any]]]:
    if "multipart/form-data" not in content_type:
        raise DashboardRequestError("Content-Type must be multipart/form-data", status=HTTPStatus.BAD_REQUEST)

    raw_message = (
        f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("utf-8") + body
    )
    message = BytesParser(policy=email_policy).parsebytes(raw_message)
    fields: dict[str, list[str]] = {}
    uploads: list[dict[str, Any]] = []

    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        filename = part.get_filename()
        payload = part.get_payload(decode=True) or b""
        if filename:
            uploads.append({"filename": filename, "file": io.BytesIO(payload)})
            continue
        fields.setdefault(name, []).append(payload.decode("utf-8"))

    return fields, uploads


def _first_field(fields: dict[str, list[str]], name: str) -> str | None:
    values = fields.get(name) or []
    return values[0] if values else None


@contextmanager
def _materialize_uploaded_directory(
    uploads: list[dict[str, Any]],
    *,
    temp_prefix: str,
):
    prepared = _prepare_uploaded_entries(uploads)
    with tempfile.TemporaryDirectory(prefix=temp_prefix) as temp_root:
        local_dir = Path(temp_root) / prepared["folder_name"]
        local_dir.mkdir(parents=True, exist_ok=True)
        written_count = 0
        for entry in prepared["entries"]:
            relative_path = Path(entry["relative_path"])
            if _should_exclude_upload(relative_path):
                continue
            destination = local_dir / relative_path
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("wb") as handle:
                shutil.copyfileobj(entry["file"], handle)
            written_count += 1

        if written_count == 0:
            raise DashboardRequestError(
                "All uploaded files were excluded; nothing remains to submit",
                status=HTTPStatus.BAD_REQUEST,
            )
        yield local_dir, prepared["folder_name"]


@contextmanager
def _materialize_uploaded_batches(
    uploads: list[dict[str, Any]],
    *,
    temp_prefix: str,
):
    prepared = _prepare_uploaded_entries(uploads)
    grouped: dict[str, list[dict[str, Any]]] = {}
    for entry in prepared["entries"]:
        relative_path = Path(entry["relative_path"])
        if _should_exclude_upload(relative_path):
            continue
        if len(relative_path.parts) < 2:
            # Root-level files are ignored in subdirectory batch mode; only child folders become attempts.
            continue
        group_name = relative_path.parts[0]
        grouped.setdefault(group_name, []).append(
            {
                "relative_path": str(Path(*relative_path.parts[1:])),
                "file": entry["file"],
            }
        )

    if len(grouped) < 2:
        raise DashboardRequestError(
            "Batch subdirectory upload requires at least two top-level subdirectories.",
            status=HTTPStatus.BAD_REQUEST,
        )

    skipped: list[dict[str, str]] = []
    with tempfile.TemporaryDirectory(prefix=temp_prefix) as temp_root:
        batches: list[dict[str, Any]] = []
        for folder_name, entries in sorted(grouped.items()):
            local_dir = Path(temp_root) / folder_name
            local_dir.mkdir(parents=True, exist_ok=True)
            written_count = 0
            for entry in entries:
                relative_path = Path(entry["relative_path"])
                if not relative_path.parts:
                    continue
                destination = local_dir / relative_path
                destination.parent.mkdir(parents=True, exist_ok=True)
                with destination.open("wb") as handle:
                    shutil.copyfileobj(entry["file"], handle)
                written_count += 1
            if written_count == 0:
                skipped.append({"name": folder_name, "reason": "All files under this subdirectory were excluded."})
                continue
            batches.append(
                {
                    "folder_name": folder_name,
                    "local_dir": local_dir,
                    "input_source": f"upload/{prepared['folder_name']}/{folder_name}",
                }
            )

        if not batches:
            raise DashboardRequestError(
                "All uploaded subdirectories were excluded; nothing remains to submit",
                status=HTTPStatus.BAD_REQUEST,
            )
        yield {
            "folder_name": prepared["folder_name"],
            "batches": batches,
            "skipped": skipped,
        }


def _prepare_uploaded_entries(uploads: list[dict[str, Any]]) -> dict[str, Any]:
    zip_uploads = [
        upload
        for upload in uploads
        if str(upload.get("filename") or "").lower().endswith(".zip")
    ]
    if zip_uploads:
        if len(zip_uploads) != len(uploads) or len(zip_uploads) != 1:
            raise DashboardRequestError(
                "Upload either one ZIP package or a folder selection, but do not mix them.",
                status=HTTPStatus.BAD_REQUEST,
            )
        return _prepare_zip_uploaded_entries(zip_uploads[0])

    parsed: list[dict[str, Any]] = []
    roots: list[str] = []
    for upload in uploads:
        relative = str(upload["filename"]).replace("\\", "/").lstrip("/")
        pure = PurePosixPath(relative)
        if not pure.parts:
            continue
        if any(part in {"..", ""} for part in pure.parts):
            raise DashboardRequestError("Uploaded paths must stay inside the selected folder", status=HTTPStatus.BAD_REQUEST)
        parsed.append({"path": pure, "file": upload["file"]})
        if len(pure.parts) > 1:
            roots.append(pure.parts[0])

    if not parsed:
        raise DashboardRequestError("No uploaded files were provided", status=HTTPStatus.BAD_REQUEST)

    common_root = roots[0] if roots and all(root == roots[0] for root in roots) else None
    folder_name = common_root or parsed[0]["path"].parts[0].rsplit(".", 1)[0] or "uploaded-task"
    entries: list[dict[str, Any]] = []
    for item in parsed:
        path = item["path"]
        if common_root and len(path.parts) > 1 and path.parts[0] == common_root:
            relative_parts = path.parts[1:]
        else:
            relative_parts = path.parts
        if not relative_parts:
            continue
        entries.append(
            {
                "relative_path": str(Path(*relative_parts)),
                "file": item["file"],
            }
        )
    return {"folder_name": folder_name, "entries": entries}


def _prepare_zip_uploaded_entries(upload: dict[str, Any]) -> dict[str, Any]:
    raw_name = str(upload.get("filename") or "").replace("\\", "/").strip("/")
    archive_name = PurePosixPath(raw_name).name or "uploaded-task.zip"
    archive_stem = archive_name.rsplit(".", 1)[0] or "uploaded-task"
    stream = upload.get("file")
    if stream is None:
        raise DashboardRequestError("Uploaded ZIP package is missing file content", status=HTTPStatus.BAD_REQUEST)

    try:
        if hasattr(stream, "seek"):
            stream.seek(0)
        with zipfile.ZipFile(stream) as archive:
            parsed: list[dict[str, Any]] = []
            roots: list[str] = []
            for member in archive.infolist():
                if member.is_dir():
                    continue
                relative = str(member.filename).replace("\\", "/").lstrip("/")
                pure = PurePosixPath(relative)
                if not pure.parts:
                    continue
                if any(part in {"..", ""} for part in pure.parts):
                    raise DashboardRequestError(
                        "Uploaded ZIP entries must stay inside the selected folder",
                        status=HTTPStatus.BAD_REQUEST,
                    )
                parsed.append(
                    {
                        "path": pure,
                        "file": io.BytesIO(archive.read(member)),
                    }
                )
                if len(pure.parts) > 1:
                    roots.append(pure.parts[0])
    except zipfile.BadZipFile as exc:
        raise DashboardRequestError("Uploaded ZIP package could not be read", status=HTTPStatus.BAD_REQUEST) from exc

    if not parsed:
        raise DashboardRequestError("Uploaded ZIP package is empty", status=HTTPStatus.BAD_REQUEST)

    common_root = roots[0] if roots and all(root == roots[0] for root in roots) else None
    folder_name = common_root or archive_stem or "uploaded-task"
    entries: list[dict[str, Any]] = []
    for item in parsed:
        path = item["path"]
        if common_root and len(path.parts) > 1 and path.parts[0] == common_root:
            relative_parts = path.parts[1:]
        else:
            relative_parts = path.parts
        if not relative_parts:
            continue
        entries.append(
            {
                "relative_path": str(Path(*relative_parts)),
                "file": item["file"],
            }
        )
    return {"folder_name": folder_name, "entries": entries}


def _find_single_upload_with_suffix(local_dir: Path, *, suffixes: tuple[str, ...]) -> Path:
    normalized_suffixes = tuple(item.lower() for item in suffixes)
    matches = sorted(
        path
        for path in local_dir.rglob("*")
        if path.is_file() and path.suffix.lower() in normalized_suffixes
    )
    if not matches:
        joined = ", ".join(normalized_suffixes)
        raise DashboardRequestError(
            f"Uploaded files do not contain any supported structure file ({joined})",
            status=HTTPStatus.BAD_REQUEST,
        )
    if len(matches) > 1:
        names = ", ".join(str(path.relative_to(local_dir)).replace("\\", "/") for path in matches)
        raise DashboardRequestError(
            f"Please upload exactly one structure file for preview; found multiple matches: {names}",
            status=HTTPStatus.BAD_REQUEST,
        )
    return matches[0]


def _normalize_cp2k_input_override(*, project: str, input_text: str | None) -> str | None:
    raw = str(input_text or "")
    if not raw.strip():
        return None
    match = re.search(r"^\s*PROJECT\s+([^\s]+)", raw, flags=re.IGNORECASE | re.MULTILINE)
    if match and match.group(1).strip() != project:
        raise DashboardRequestError(
            f"Edited input changes PROJECT from {project} to {match.group(1).strip()}. Keep PROJECT stable so the submit script and live monitor stay aligned.",
            status=HTTPStatus.BAD_REQUEST,
        )
    return raw if raw.endswith("\n") else raw + "\n"


def _collect_cp2k_parameter_overrides(fields: dict[str, list[str]]) -> dict[str, str]:
    overrides: dict[str, str] = {}
    for name, values in fields.items():
        if not str(name).startswith("param_"):
            continue
        key = str(name)[len("param_") :].strip().upper()
        if not key:
            continue
        value = _first_field(fields, name)
        if value is None or not str(value).strip():
            continue
        overrides[key] = str(value).strip()
    return overrides


def _should_exclude_upload(relative_path: Path) -> bool:
    if any(part in EXCLUDED_UPLOAD_DIR_NAMES for part in relative_path.parts[:-1]):
        return True
    filename = relative_path.name
    return any(fnmatch.fnmatch(filename, pattern) for pattern in EXCLUDED_UPLOAD_FILE_PATTERNS)


def _normalize_submit_script(target: Target, local_dir: Path) -> bool:
    expected_script = _expected_script_for_target(target)
    expected_path = local_dir / expected_script
    if expected_path.exists():
        return True

    suffix = Path(expected_script).suffix.lower()
    candidates = sorted(
        path
        for path in local_dir.iterdir()
        if path.is_file() and path.suffix.lower() == suffix
    )
    if not candidates:
        return False
    if len(candidates) > 1:
        names = ", ".join(path.name for path in candidates)
        raise DashboardRequestError(
            f"Found multiple submit scripts matching *{suffix} at the task root: {names}. Please keep only one, or rename the intended one to {expected_script}.",
            status=HTTPStatus.BAD_REQUEST,
        )
    shutil.copyfile(candidates[0], expected_path)
    return True


def _expected_script_for_target(target: Target) -> str:
    scheduler = infer_scheduler(target.submit_command, target.scheduler)
    if scheduler == "pbs":
        return "job.pbs"
    if scheduler == "slurm":
        return "job.slurm"
    raise DashboardRequestError(f"Unsupported scheduler for {target.name}", status=HTTPStatus.BAD_REQUEST)


def _render_target_rail(targets: list[dict[str, Any]], selected_name: str | None) -> str:
    cards: list[str] = []
    for target in targets:
        active = " active" if target["name"] == selected_name else ""
        cards.append(
            (
                f'<button type="button" class="target-card{active}">'
                f'<div class="target-name">{_html_escape(target["name"])}</div>'
                f'<div class="target-meta">{_html_escape(target.get("description") or "HPC 集群")}<br>'
                f'{_html_escape(target["scheduler"].upper())} · {_html_escape(target["vpn_profile"])} · {_html_escape(target.get("submit_command") or "-")}</div>'
                "</button>"
            )
        )
    return "".join(cards)


def _render_initial_summary(payload: dict[str, Any]) -> str:
    resources = payload["resources"]
    best_now = next((item for item in resources["recommendations"] if item["resource"] == "any"), None)
    nodes = resources["nodes"]
    gpu_nodes = [node for node in nodes if node["gpus_total"] > 0]
    idle_nodes = [node for node in nodes if node["idle"]]
    active_queues = [queue for queue in resources["queues"] if queue["idle_nodes"] + queue["mixed_nodes"] > 0]
    cards = [
        _metric_card_html("队列", str(len(resources["queues"])), "当前调度器可见的队列 / 分区"),
        _metric_card_html("节点", str(len(nodes)), "这个目标下当前识别到的全部节点"),
        _metric_card_html("空闲", str(len(idle_nodes)), "现在就能直接使用的节点"),
        _metric_card_html("GPU", str(len(gpu_nodes)), "带 GPU 资源的节点"),
        _metric_card_html("现在最优", best_now["queue"] if best_now and best_now.get("queue") else "-", f"当前有 {len(active_queues)} 个队列仍有可用空间"),
    ]
    return "".join(cards)


def _render_initial_buckets(payload: dict[str, Any]) -> str:
    resources = payload["resources"]
    return "".join(
        _bucket_card_html(f"{label} · {len(names)}", names) for label, names in _resource_bucket_specs(resources)
    )


def _render_initial_recommendations(payload: dict[str, Any]) -> str:
    resources = payload["resources"]
    best_now = next((item for item in resources["recommendations"] if item["resource"] == "any"), None)
    best_fallback = next((item for item in resources["fallbacks"] if item["resource"] == "any"), None)
    return "".join(
        [
            _recommendation_card_html("Current Recommendation", best_now, "#0f766e"),
            _recommendation_card_html("Fallback", best_fallback, "#c2551a"),
        ]
    )


def _render_initial_submission_bar(payload: dict[str, Any]) -> str:
    submission = payload["submission_context"]
    cards = [
        _submission_item_html("目标", submission["target"]),
        _submission_item_html("调度器", submission["scheduler"].upper()),
        _submission_item_html("提交命令", submission.get("submit_command") or "-"),
        _submission_item_html("建议队列", submission["recommended_now"].get("queue") or "-"),
    ]
    return "".join(cards)


def _render_initial_queue_table(payload: dict[str, Any]) -> str:
    resources = payload["resources"]
    rows: list[str] = []
    for queue in resources["queues"]:
        members = [
            node["name"]
            for node in resources["nodes"]
            if isinstance(node.get("queues"), list) and queue["name"] in node["queues"]
        ]
        jobs_text = f'运行 {queue["running_jobs"]} / 排队 {queue["queued_jobs"]}'
        nodes_text = f'{queue["total_nodes"]} total / {queue["idle_nodes"]} idle / {queue["mixed_nodes"]} mixed / {queue["busy_nodes"]} busy'
        rows.append(
            "<tr>"
            f"<td><strong>{_html_escape(queue['name'])}</strong></td>"
            f"<td><span class=\"queue-tag\">{_html_escape(_queue_type_label(queue))}</span></td>"
            f"<td>{_html_escape(jobs_text)}</td>"
            f"<td>{_html_escape(nodes_text)}</td>"
            f"<td>{_html_escape(_render_names(members))}</td>"
            "</tr>"
        )
    return "".join(rows)


def _metric_card_html(label: str, value: str, caption: str) -> str:
    return (
        '<article class="data-card metric-card">'
        f'<div class="data-label">{_html_escape(label)}</div>'
        f'<div class="metric-value">{_html_escape(value)}</div>'
        f'<div class="data-caption" style="margin-top:10px;">{_html_escape(caption)}</div>'
        "</article>"
    )


def _bucket_card_html(label: str, names: list[str]) -> str:
    return (
        '<article class="data-card bucket-card">'
        f'<div class="data-label">{_html_escape(label)}</div>'
        f'<div class="bucket-body">{_html_escape(_render_names(names))}</div>'
        "</article>"
    )


def _recommendation_card_html(title: str, recommendation: dict[str, Any] | None, tone: str) -> str:
    queue = recommendation.get("queue") if recommendation else "-"
    reason = recommendation.get("reason") if recommendation else "暂无建议"
    return (
        f'<article class="data-card rec-card" style="border-color:{tone}; box-shadow: inset 0 0 0 1px {tone}22;">'
        f'<div class="data-label">{_html_escape(title)}</div>'
        f'<div class="rec-queue">{_html_escape(queue or "-")}</div>'
        f'<div class="data-caption">{_html_escape(_humanize_reason(reason))}</div>'
        "</article>"
    )


def _submission_item_html(label: str, value: str) -> str:
    return (
        '<article class="data-card submission-item">'
        f'<div class="data-label">{_html_escape(label)}</div>'
        f'<div class="bucket-body" style="margin-top:8px;">{_html_escape(value)}</div>'
        "</article>"
    )


def _queue_type_label(queue: dict[str, Any]) -> str:
    if queue.get("supports_hybrid"):
        return "CPU+GPU"
    if queue.get("supports_gpu"):
        return "GPU"
    if queue.get("cpu_only_nodes", 0) > 0:
        return "CPU"
    if queue.get("supports_cpu"):
        return "CPU"
    return "未知"


def _render_names(names: list[str]) -> str:
    if not names:
        return "-"
    if len(names) <= 10:
        return ", ".join(names)
    return f"{', '.join(names[:10])}，...（另有 {len(names) - 10} 个）"


def _resource_bucket_specs(resources: dict[str, Any]) -> list[tuple[str, list[str]]]:
    nodes = resources["nodes"]
    return [
        ("CPU", [node["name"] for node in nodes if node["cpus_total"] > 0 and node["gpus_total"] == 0]),
        ("GPU", [node["name"] for node in nodes if node["gpus_total"] > 0]),
        ("Mixed", [node["name"] for node in nodes if node["mixed"]]),
    ]


def _humanize_reason(reason: str | None) -> str:
    if reason == "No snapshot yet":
        return "尚未拿到快照"
    if reason == "No matching queues were detected":
        return "当前没有识别到匹配的队列"
    if reason == "All matching queues look busy; this queue currently has the shortest pending backlog":
        return "匹配队列都比较忙，这个队列当前排队最短"
    if reason:
        match = re.match(r"^(\d+) node group\(s\) available now \(idle \+ mixed\)$", reason)
        if match:
            return f"当前还有 {match.group(1)} 组节点可用（idle + mixed）"
    return reason or "暂无建议"


def _html_escape(value: str) -> str:
    replacements = {
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;",
    }
    return str(value).translate(str.maketrans(replacements))
