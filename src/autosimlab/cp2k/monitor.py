from __future__ import annotations

import math
import statistics
import time
from pathlib import Path
from typing import Any, Mapping

from .launcher import render_pack_string
from .models import MetricEvaluation, MonitorReport, RenderContext
from .parsers import parse_with_registry
from .repository import Cp2kTaskRepository


class Cp2kMonitorService:
    def __init__(self, repository: Cp2kTaskRepository) -> None:
        self.repository = repository

    def evaluate(
        self,
        task_id: str,
        *,
        work_dir: str | Path,
        context: RenderContext | Mapping[str, Any],
        now_epoch_s: float | None = None,
    ) -> MonitorReport:
        task_spec = self.repository.get_task_spec(task_id)
        payload = context.as_template_context() if isinstance(context, RenderContext) else dict(context)
        work_path = Path(work_dir).expanduser().resolve()
        now_value = float(now_epoch_s) if now_epoch_s is not None else time.time()

        output_files = self.resolve_output_files(task_id, work_dir=work_path, context=payload)
        files_snapshot = {
            key: [str(item) for item in value]
            for key, value in output_files.items()
        }

        metric_results: list[MetricEvaluation] = []
        stop_results: list[MetricEvaluation] = []
        warn_results: list[MetricEvaluation] = []
        failure_results: list[MetricEvaluation] = []

        for metric in task_spec.monitoring.metrics:
            resolved_paths = self._resolve_source_files(metric.source_files, work_dir=work_path, context=payload)
            parser_values = parse_with_registry(
                metric.parser,
                resolved_paths,
                now_epoch_s=now_value,
                max_scf=_safe_int(payload.get("MAX_SCF")),
            )
            values = self._augment_values(metric.metric_id, parser_values, payload, metric.stop_if or metric.warn_if or metric.continue_if)
            status = "neutral"
            reasons: list[str] = []
            if self._rule_matches(metric.stop_if, values):
                status = "stop"
                reasons.append(f"{metric.metric_id} matched stop_if")
            elif self._rule_matches(metric.warn_if, values):
                status = "warn"
                reasons.append(f"{metric.metric_id} matched warn_if")
            elif self._rule_matches(metric.continue_if, values):
                status = "continue"
                reasons.append(f"{metric.metric_id} matched continue_if")
            result = MetricEvaluation(
                metric_id=metric.metric_id,
                what=metric.what,
                parser=metric.parser,
                status=status,
                source_files=[str(item) for item in resolved_paths],
                values=values,
                reasons=reasons,
            )
            metric_results.append(result)
            if status == "stop":
                stop_results.append(result)
                if metric.metric_id in {"fatal_markers", "scf_convergence"}:
                    failure_results.append(result)
            elif status == "warn":
                warn_results.append(result)

        status, reasons = self._aggregate_status(metric_results, failure_results, stop_results, warn_results)
        return MonitorReport(
            task_id=task_id,
            status=status,
            reasons=reasons,
            metric_results=metric_results,
            files_snapshot=files_snapshot,
            output_files=files_snapshot,
        )

    def resolve_output_files(
        self,
        task_id: str,
        *,
        work_dir: str | Path,
        context: Mapping[str, Any],
    ) -> dict[str, list[Path]]:
        task_spec = self.repository.get_task_spec(task_id)
        root = Path(work_dir)
        resolved: dict[str, list[Path]] = {}
        for item in task_spec.outputs.files:
            path_value = render_pack_string(item.path, dict(context))
            if item.glob:
                resolved[path_value] = sorted(root.glob(path_value))
            else:
                resolved[path_value] = [root / path_value]
        return resolved

    def _resolve_source_files(self, source_files: list[str], *, work_dir: Path, context: Mapping[str, Any]) -> list[Path]:
        resolved: list[Path] = []
        for item in source_files:
            rendered = render_pack_string(item, dict(context))
            if any(token in rendered for token in "*?["):
                resolved.extend(sorted(work_dir.glob(rendered)))
            else:
                resolved.append(work_dir / rendered)
        return resolved

    def _rule_matches(self, rule: dict[str, Any] | None, values: Mapping[str, Any]) -> bool:
        if not rule:
            return False
        for key, expected in rule.items():
            if key in {"ignore_first_steps", "reference_window_steps", "window_steps"}:
                continue
            if key == "max_age_s":
                actual = values.get("age_s")
                if actual is None or actual is math.inf or not float(actual) <= float(expected):
                    return False
                continue
            actual_key, operator = _split_rule_key(key)
            actual = values.get(actual_key)
            if not _compare_rule(actual, operator, expected):
                return False
        return True

    def _augment_values(
        self,
        metric_id: str,
        parser_values: dict[str, Any],
        context: Mapping[str, Any],
        rule_hint: dict[str, Any] | None,
    ) -> dict[str, Any]:
        values = dict(parser_values)
        rows = parser_values.get("rows")
        if isinstance(rows, list) and rows:
            latest_step = _safe_int(
                parser_values.get("latest_md_step")
                or parser_values.get("step")
                or rows[-1].get("md_step")
                or rows[-1].get("step")
            )
            step_total = _safe_int(context.get("MD_STEPS")) or _safe_int(context.get("MAX_GEO_ITER"))
            values["step_fraction"] = _fraction(latest_step, step_total)
            ignore_first = _safe_int((rule_hint or {}).get("ignore_first_steps"))
            reference_window = max(1, _safe_int((rule_hint or {}).get("reference_window_steps")) or 1)
            filtered_rows = [
                row
                for row in rows
                if _safe_int(row.get("md_step") or row.get("step")) > ignore_first
            ]
            temperatures = [float(row["temperature_K"]) for row in filtered_rows if row.get("temperature_K") is not None]
            cpu_series = [float(row["cpu_time_per_step"]) for row in rows if row.get("cpu_time_per_step") is not None]
            volumes = [float(row["volume"]) for row in filtered_rows if row.get("volume") is not None]
            target_temperature = _safe_float(context.get("TEMPERATURE_K"))
            if temperatures and target_temperature not in {None, 0.0}:
                deviations = [abs(item - target_temperature) / abs(target_temperature) for item in temperatures]
                values["rolling_rel_dev"] = statistics.median(deviations)
            if len(cpu_series) >= reference_window * 2:
                reference = cpu_series[:reference_window]
                recent = cpu_series[-reference_window:]
                ref_median = statistics.median(reference)
                recent_median = statistics.median(recent)
                values["rolling_median_growth"] = recent_median / ref_median if ref_median else math.inf
            if len(volumes) >= 2:
                mean_volume = statistics.mean(volumes)
                if mean_volume:
                    values["rolling_rel_fluctuation"] = statistics.pstdev(volumes) / mean_volume
        if "frame_count" in parser_values:
            values["step_fraction"] = _fraction(parser_values.get("frame_count"), _safe_int(context.get("MAX_GEO_ITER")))
        if "max_force_by_step" in parser_values:
            target_force = _safe_float(context.get("MAX_FORCE"))
            latest_max_force = _safe_float(parser_values.get("latest_max_force"))
            if target_force not in {None, 0.0} and latest_max_force is not None:
                values["max_force_ratio_to_target"] = latest_max_force / target_force
            values["step_fraction"] = _fraction(parser_values.get("step_count"), _safe_int(context.get("MAX_GEO_ITER")))
            window_steps = max(2, _safe_int((rule_hint or {}).get("window_steps")) or 2)
            force_series = [float(item) for item in parser_values.get("max_force_by_step") or []]
            if len(force_series) >= window_steps:
                window = force_series[-window_steps:]
                first = window[0]
                last = window[-1]
                if first:
                    values["relative_improvement"] = (first - last) / first
        if "last_scf_steps" in parser_values and values.get("near_max_scf_ratio") is None:
            max_scf = _safe_int(context.get("MAX_SCF"))
            last_scf_steps = _safe_int(parser_values.get("last_scf_steps"))
            if max_scf > 0 and last_scf_steps > 0:
                values["near_max_scf_ratio"] = float(last_scf_steps) / float(max_scf)
        if "exists" not in values:
            values["exists"] = bool(values.get("matched_count")) or bool(values.get("line_count")) or bool(values.get("step_count"))
        return values

    def _aggregate_status(
        self,
        metric_results: list[MetricEvaluation],
        failure_results: list[MetricEvaluation],
        stop_results: list[MetricEvaluation],
        warn_results: list[MetricEvaluation],
    ) -> tuple[str, list[str]]:
        if any(result.values.get("success_found") and not _safe_int(result.values.get("fatal_count")) for result in metric_results):
            return "FINISHED_OK", ["Main output reports a clean PROGRAM ENDED marker."]
        if failure_results:
            return "FAILED", [result.what for result in failure_results]
        if stop_results:
            if any(result.metric_id.endswith("freshness") for result in stop_results):
                return "STALLED_HARD", [result.what for result in stop_results]
            return "STOP_RECOMMENDED", [result.what for result in stop_results]
        if warn_results:
            return "RUNNING_WARN", [result.what for result in warn_results]
        return "RUNNING_HEALTHY", ["All monitored metrics are within continue thresholds."]


def _split_rule_key(key: str) -> tuple[str, str]:
    for suffix in ("_gte", "_lte", "_gt", "_lt", "_eq", "_in"):
        if key.endswith(suffix):
            return key[: -len(suffix)], suffix[1:]
    return key, "eq"


def _compare_rule(actual: Any, operator: str, expected: Any) -> bool:
    if operator == "eq":
        return actual == expected
    if operator == "gt":
        return actual is not None and float(actual) > float(expected)
    if operator == "gte":
        return actual is not None and float(actual) >= float(expected)
    if operator == "lt":
        return actual is not None and float(actual) < float(expected)
    if operator == "lte":
        return actual is not None and float(actual) <= float(expected)
    if operator == "in":
        return actual in expected
    return False


def _fraction(current: Any, total: Any) -> float | None:
    current_value = _safe_float(current)
    total_value = _safe_float(total)
    if current_value is None or total_value in {None, 0.0}:
        return None
    return current_value / total_value


def _safe_int(value: Any) -> int:
    try:
        return int(float(str(value)))
    except Exception:
        return 0


def _safe_float(value: Any) -> float | None:
    try:
        return float(str(value))
    except Exception:
        return None
