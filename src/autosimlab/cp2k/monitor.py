from __future__ import annotations

import math
import re
import statistics
import time
from pathlib import Path
from typing import Any, Mapping

from .geoopt_eta import estimate_geo_opt_eta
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

        for metric in task_spec.monitoring.metrics:
            resolved_paths = self._resolve_source_files(metric.source_files, work_dir=work_path, context=payload)
            parser_values = parse_with_registry(
                metric.parser,
                resolved_paths,
                now_epoch_s=now_value,
                max_scf=_safe_int(payload.get("MAX_SCF")),
                eps_scf=_safe_float(payload.get("EPS_SCF")),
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

        metric_results.extend(
            self._task_specific_results(
                task_id,
                output_files=output_files,
                context=payload,
                base_metric_results=metric_results,
            )
        )

        stop_results: list[MetricEvaluation] = []
        warn_results: list[MetricEvaluation] = []
        failure_results: list[MetricEvaluation] = []
        for result in metric_results:
            if result.status == "stop":
                stop_results.append(result)
                if result.metric_id in {"fatal_markers", "scf_convergence"} or bool(result.values.get("failure")):
                    failure_results.append(result)
            elif result.status == "warn":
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
            step_total = _safe_int(context.get("MD_STEPS")) or _safe_int(context.get("MAX_GEO_ITER")) or _safe_int(context.get("MAX_CELL_ITER"))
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
            values["step_fraction"] = _fraction(
                parser_values.get("step_count"),
                _safe_int(context.get("MAX_GEO_ITER")) or _safe_int(context.get("MAX_CELL_ITER")),
            )
            window_steps = max(2, _safe_int((rule_hint or {}).get("window_steps")) or 2)
            force_series = [float(item) for item in parser_values.get("max_force_by_step") or []]
            if len(force_series) >= window_steps:
                window = force_series[-window_steps:]
                first = window[0]
                last = window[-1]
                if first:
                    values["relative_improvement"] = (first - last) / first
        if parser_values.get("latest_stress_norm_or_pressure") is not None:
            values["stress_or_pressure_current"] = parser_values.get("latest_stress_norm_or_pressure")
            window_steps = max(2, _safe_int((rule_hint or {}).get("window_steps")) or 2)
            stress_series = [
                abs(float(item))
                for item in (
                    row.get("stress_norm_or_pressure")
                    for row in parser_values.get("rows") or []
                )
                if item is not None
            ]
            if len(stress_series) >= window_steps:
                window = stress_series[-window_steps:]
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
        success_found = any(result.values.get("success_found") and not _safe_int(result.values.get("fatal_count")) for result in metric_results)
        ignorable_completion_warns = {"opt_step_progress", "cellopt_step_progress", "md_step_progress"}
        if success_found:
            ignorable_completion_warns = ignorable_completion_warns | {
                result.metric_id
                for result in warn_results
                if result.metric_id.endswith("freshness")
            }
        significant_warn_results = [result for result in warn_results if result.metric_id not in ignorable_completion_warns]
        freshness_stop_results = [result for result in stop_results if result.metric_id.endswith("freshness")]
        blocking_stop_results = [result for result in stop_results if not result.metric_id.endswith("freshness")]
        if failure_results:
            return "FAILED", [result.what for result in failure_results]
        if blocking_stop_results:
            return "STOP_RECOMMENDED", [result.what for result in blocking_stop_results]
        if freshness_stop_results:
            if success_found and not significant_warn_results:
                return "FINISHED_OK", ["Main output reports a clean PROGRAM ENDED marker."]
            if success_found:
                return "RUNNING_WARN", [result.what for result in significant_warn_results]
            return "STALLED_HARD", [result.what for result in freshness_stop_results]
        if success_found and not significant_warn_results:
            return "FINISHED_OK", ["Main output reports a clean PROGRAM ENDED marker."]
        if significant_warn_results:
            return "RUNNING_WARN", [result.what for result in significant_warn_results]
        return "RUNNING_HEALTHY", ["All monitored metrics are within continue thresholds."]

    def _task_specific_results(
        self,
        task_id: str,
        *,
        output_files: dict[str, list[Path]],
        context: Mapping[str, Any],
        base_metric_results: list[MetricEvaluation],
    ) -> list[MetricEvaluation]:
        results: list[MetricEvaluation] = []
        metric_map = {item.metric_id: item for item in base_metric_results}
        main_output = metric_map.get("fatal_markers") or metric_map.get("scf_convergence")
        main_values = dict(main_output.values) if main_output is not None else {}
        out_paths = self._matching_output_paths(output_files, suffix=".out")
        if not main_values and out_paths:
            main_values = parse_with_registry(
                "cp2k_main_out",
                out_paths,
                max_scf=_safe_int(context.get("MAX_SCF")),
                eps_scf=_safe_float(context.get("EPS_SCF")),
            )
        if main_values:
            results.append(self._shared_scf_result(main_values))
        if task_id.startswith("geo_opt_"):
            results.append(self._geo_opt_result(main_values, context=context))
        elif task_id.startswith("cell_opt_"):
            cell_paths = self._matching_output_paths(output_files, suffix="-cell.dat")
            stress_paths = self._matching_output_paths(output_files, suffix="-stress.dat")
            cell_values = parse_with_registry("cp2k_cell_table", cell_paths) if cell_paths else {}
            stress_values = parse_with_registry("cp2k_stress_table", stress_paths) if stress_paths else {}
            results.append(self._cell_opt_result(main_values, cell_values, stress_values, context=context))
        elif task_id.startswith("band_"):
            band_paths = self._matching_output_paths(output_files, suffix=".bs")
            if band_paths:
                band_values = parse_with_registry("cp2k_bandstructure_text", band_paths)
                results.append(self._band_result(band_values))
        elif task_id.startswith("pdos_"):
            dos_paths = self._matching_output_paths(output_files, contains="-DOS")
            pdos_paths = self._matching_output_paths(output_files, contains="-PDOS")
            dos_values = parse_with_registry("cp2k_dos_text", dos_paths) if dos_paths else {}
            pdos_values = parse_with_registry("cp2k_pdos_text", pdos_paths) if pdos_paths else {}
            results.append(self._dos_result(dos_values, pdos_values))
        elif task_id.startswith("vibrational_"):
            vib_paths = self._matching_output_paths(output_files, suffix=".out")
            eig_paths = self._matching_output_paths(output_files, suffix=".eig")
            molden_paths = self._matching_output_paths(output_files, suffix=".molden")
            vib_values = parse_with_registry(
                "cp2k_vibrational_text",
                vib_paths,
                max_scf=_safe_int(context.get("MAX_SCF")),
                eps_scf=_safe_float(context.get("EPS_SCF")),
            ) if vib_paths else {}
            eig_values = parse_with_registry("cp2k_cartesian_eigs", eig_paths) if eig_paths else {}
            molden_values = parse_with_registry("cp2k_molden_vib", molden_paths) if molden_paths else {}
            results.append(self._vibrational_result(vib_values, eig_values, molden_values, context=context))
        return [item for item in results if item is not None]

    def _shared_scf_result(self, values: Mapping[str, Any]) -> MetricEvaluation:
        reasons: list[str] = []
        status = "continue"
        not_converged_count = _safe_int(values.get("scf_not_converged_count"))
        outlier_count = _safe_int(values.get("scf_iteration_outlier_count"))
        last_mode = str(values.get("last_scf_mode") or "").strip()
        diagnostic_mode = str(values.get("last_scf_diagnostic_mode") or "").strip()
        method_conflict = bool(values.get("scf_method_conflict"))
        outer_scf_total = _safe_int(values.get("outer_scf_total"))
        smearing_enabled = bool(values.get("scf_smearing_enabled")) if values.get("scf_smearing_enabled") is not None else None
        electronic_temperature = _safe_float(values.get("scf_electronic_temperature_k"))
        added_mos = _safe_int(values.get("scf_added_mos"))
        late_rise_detected = bool(values.get("scf_late_rise_detected"))
        if not_converged_count > 0:
            status = "stop"
            reasons.append("Detected unconverged SCF cycles.")
        elif (
            method_conflict
            or diagnostic_mode in {
                "ot_energy_rise",
                "ot_density_oscillation",
                "ot_density_stagnation",
                "ot_slow",
                "diag_charge_sloshing",
                "diag_oscillatory_diverging",
                "diag_slow",
            }
            or late_rise_detected
            or last_mode in {"oscillatory_converged", "oscillatory_unconverged", "oscillatory_in_progress", "monotonic_slow"}
            or outlier_count > 0
            or outer_scf_total > 3
            or (values.get("scf_method") == "diag" and smearing_enabled is False)
            or (values.get("scf_method") == "diag" and electronic_temperature is not None and (electronic_temperature < 100.0 or electronic_temperature > 1000.0))
            or (values.get("scf_method") == "diag" and added_mos > 0 and added_mos < 10)
        ):
            status = "warn"
            reasons.append("SCF convergence quality shows method-specific warning signals, iteration outliers, or problematic parameter choices.")
        return MetricEvaluation(
            metric_id="shared_scf_diagnostics",
            what="SCF 收敛健康检查",
            parser="cp2k_main_out",
            status=status,
            source_files=[],
            values={
                **dict(values),
                "failure": not_converged_count > 0,
            },
            reasons=reasons,
        )

    def _geo_opt_result(self, main_values: Mapping[str, Any], *, context: Mapping[str, Any]) -> MetricEvaluation:
        steps = list(main_values.get("optimization_steps") or [])
        summary = _summarize_non_aimd_opt_steps(steps, include_stress=False)
        eta = estimate_geo_opt_eta(
            steps,
            max_iter=_safe_int(context.get("MAX_GEO_ITER")) or None,
            optimizer=str(context.get("OPTIMIZER") or summary.get("latest_opt_method") or "").strip() or None,
            max_f_per_iter=_safe_int(context.get("MAX_F_PER_ITER")) or None,
        )
        if eta.available:
            summary["remaining_steps_estimate"] = eta.remaining_steps
            summary["estimated_remaining_seconds"] = eta.estimated_remaining_seconds
            summary["estimated_total_runtime_seconds"] = eta.estimated_total_runtime_seconds
            summary["average_step_seconds"] = eta.average_step_seconds or summary.get("average_step_seconds")
            summary["elapsed_step_seconds"] = eta.elapsed_step_seconds
            summary["remaining_force_evals_estimate"] = eta.remaining_force_evals
            summary["remaining_scf_steps_estimate"] = eta.remaining_scf_steps
            summary["eta_model"] = eta.eta_model
            summary["eta_confidence"] = eta.eta_confidence
        status = "continue"
        reasons: list[str] = []
        target_steps = _safe_int(context.get("MAX_GEO_ITER"))
        if summary["latest_all_converged"] is False and target_steps > 0 and _safe_int(summary["current_step"]) >= target_steps:
            status = "stop"
            reasons.append("Optimization reached MAX_GEO_ITER without satisfying all ionic convergence checks.")
        elif summary["energy_pattern"] in {"oscillation", "spike", "slowdown", "too_many_steps"} or summary["stall_detected"]:
            status = "warn"
            reasons.append("Optimization trend shows oscillation, slowdown, or stalled convergence.")
        return MetricEvaluation(
            metric_id="geo_opt_diagnostics",
            what="GEO_OPT 收敛与能量趋势",
            parser="cp2k_main_out",
            status=status,
            source_files=[],
            values=summary,
            reasons=reasons,
        )

    def _cell_opt_result(
        self,
        main_values: Mapping[str, Any],
        cell_values: Mapping[str, Any],
        stress_values: Mapping[str, Any],
        *,
        context: Mapping[str, Any],
    ) -> MetricEvaluation:
        summary = _summarize_non_aimd_opt_steps(list(main_values.get("optimization_steps") or []), include_stress=True)
        cell_summary = _summarize_cell_opt(cell_values, stress_values, context=context)
        combined = {**summary, **cell_summary}
        status = "continue"
        reasons: list[str] = []
        target_steps = _safe_int(context.get("MAX_CELL_ITER"))
        if summary["latest_all_converged"] is False and target_steps > 0 and _safe_int(summary["current_step"]) >= target_steps:
            status = "stop"
            reasons.append("CELL_OPT reached MAX_CELL_ITER without fully converging ionic/cell criteria.")
        if cell_summary.get("pulay_risk") == "high":
            status = "stop"
            reasons.append("Volume trend and cutoff jointly indicate high Pulay-stress risk.")
        elif status != "stop" and (
            summary["energy_pattern"] in {"oscillation", "spike", "slowdown", "too_many_steps"}
            or summary["stall_detected"]
            or cell_summary.get("volume_pattern") in {"expanding", "shrinking", "oscillatory"}
            or cell_summary.get("symmetry_broken")
        ):
            status = "warn"
            reasons.append("CELL_OPT trend shows unstable volume/stress behavior or broken symmetry.")
        return MetricEvaluation(
            metric_id="cell_opt_diagnostics",
            what="CELL_OPT 收敛、应力与晶胞趋势",
            parser="cp2k_main_out+cell+stress",
            status=status,
            source_files=[],
            values=combined,
            reasons=reasons,
        )

    def _band_result(self, band_values: Mapping[str, Any]) -> MetricEvaluation:
        status = "continue"
        reasons: list[str] = []
        gap = _safe_float(band_values.get("band_gap"))
        flat_near_fermi = _safe_int(band_values.get("flat_band_near_fermi_count"))
        continuity = _safe_int(band_values.get("continuity_issue_count"))
        if gap is not None and gap < 0:
            status = "stop"
            reasons.append("Band gap is negative, which is physically suspicious for a finished band calculation.")
        elif flat_near_fermi > 0 or continuity > 0:
            status = "warn"
            reasons.append("Band result shows flat bands near the Fermi window or large band-to-band jumps.")
        return MetricEvaluation(
            metric_id="band_structure_diagnostics",
            what="Band 结果合理性检查",
            parser="cp2k_bandstructure_text",
            status=status,
            source_files=[],
            values=dict(band_values),
            reasons=reasons,
        )

    def _dos_result(self, dos_values: Mapping[str, Any], pdos_values: Mapping[str, Any]) -> MetricEvaluation:
        combined = {**dict(dos_values), **{"top_pdos_series_near_fermi": pdos_values.get("top_pdos_series_near_fermi") or []}}
        status = "continue"
        reasons: list[str] = []
        roughness = _safe_float(dos_values.get("roughness_ratio"))
        if roughness is not None and roughness > 0.2:
            status = "warn"
            reasons.append("DOS curve is too rough; k-point sampling may be insufficient.")
        return MetricEvaluation(
            metric_id="dos_diagnostics",
            what="DOS / PDOS 光滑度与费米位检查",
            parser="cp2k_dos_text+cp2k_pdos_text",
            status=status,
            source_files=[],
            values=combined,
            reasons=reasons,
        )

    def _vibrational_result(
        self,
        vib_values: Mapping[str, Any],
        eig_values: Mapping[str, Any],
        molden_values: Mapping[str, Any],
        *,
        context: Mapping[str, Any],
    ) -> MetricEvaluation:
        summary = _summarize_vibrational_monitor(vib_values, eig_values, molden_values, context=context)
        status = "continue"
        reasons: list[str] = []
        if summary.get("incomplete_after_success"):
            status = "stop"
            reasons.append("Vibrational analysis ended, but the displacement set or frequency list is incomplete.")
        elif summary.get("failed_displacement_count", 0) > 0:
            status = "stop"
            reasons.append("At least one displaced SCF did not converge, so the Hessian is not trustworthy.")
        elif summary.get("severe_energy_asymmetry_count", 0) > 0:
            status = "stop"
            reasons.append("At least one +/- displacement pair is strongly energy-asymmetric.")
        elif summary.get("transition_state_mismatch"):
            status = "stop"
            reasons.append("Imaginary-frequency count does not match the requested transition-state expectation.")
        elif summary.get("large_imaginary_mode_count", 0) > 0:
            status = "stop"
            reasons.append("Large imaginary frequencies indicate the structure is not at the intended stationary point.")
        elif (
            summary.get("structure_unoptimized_severity") in {"warning", "severe"}
            or summary.get("dx_severity") == "warning"
            or summary.get("mild_energy_asymmetry_count", 0) > 0
            or summary.get("small_imaginary_mode_count", 0) > 0
            or summary.get("zero_mode_count_warning")
            or summary.get("frequency_distribution_warning")
            or summary.get("zero_mode_intensity_warning")
            or summary.get("thermo_warning")
            or summary.get("scf_iteration_outlier_count", 0) > 0
        ):
            status = "warn"
            reasons.append("Vibrational analysis shows structural, numerical, or spectral warning signals.")
        return MetricEvaluation(
            metric_id="vibrational_diagnostics",
            what="振动分析完整性与物理合理性检查",
            parser="cp2k_vibrational_text+cp2k_cartesian_eigs+cp2k_molden_vib",
            status=status,
            source_files=[],
            values=dict(summary),
            reasons=reasons,
        )

    def _matching_output_paths(
        self,
        output_files: Mapping[str, list[Path]],
        *,
        suffix: str | None = None,
        contains: str | None = None,
    ) -> list[Path]:
        matched: list[Path] = []
        for logical_name, paths in output_files.items():
            lowered = logical_name.lower()
            if suffix and not lowered.endswith(suffix.lower()):
                continue
            if contains and contains.lower() not in lowered:
                continue
            matched.extend([path for path in paths if path.exists()])
        return matched


def _split_rule_key(key: str) -> tuple[str, str]:
    for operator in ("gte", "lte", "gt", "lt", "eq", "in"):
        needle = f"_{operator}_"
        if needle in key:
            left, right = key.rsplit(needle, 1)
            actual_key = f"{left}_{right}" if right else left
            return actual_key, operator
    for suffix in ("_gte", "_lte", "_gt", "_lt", "_eq", "_in"):
        if key.endswith(suffix):
            return key[: -len(suffix)], suffix[1:]
    return key, "eq"


def _summarize_non_aimd_opt_steps(steps: list[dict[str, Any]], *, include_stress: bool) -> dict[str, Any]:
    latest = steps[-1] if steps else {}
    energies = [float(item["total_energy"]) for item in steps if item.get("total_energy") is not None]
    energy_changes = [curr - prev for prev, curr in zip(energies, energies[1:])]
    current_step = _safe_int(latest.get("step_number"))
    latest_all_converged = _latest_all_converged(latest, include_stress=include_stress)
    unconverged_metrics = _latest_unconverged_metrics(latest, include_stress=include_stress)
    oscillation_ratio = _oscillation_ratio(energy_changes)
    max_increase = max(energy_changes) if energy_changes else None
    energy_pattern = None
    if oscillation_ratio > 0.4:
        energy_pattern = "oscillation"
    if max_increase is not None and max_increase > 0.01:
        energy_pattern = "spike"
    if len(energy_changes) > 20:
        early = [abs(item) for item in energy_changes[:10] if item is not None]
        recent = [abs(item) for item in energy_changes[-10:] if item is not None]
        if early and recent and statistics.mean(recent) < statistics.mean(early) * 0.01 and latest_all_converged is False:
            energy_pattern = "slowdown"
    if current_step > 100 and latest_all_converged is False:
        energy_pattern = "too_many_steps"
    convergence_series = [
        ("max_displacement", "max_displacement_limit"),
        ("rms_displacement", "rms_displacement_limit"),
        ("max_gradient", "max_gradient_limit"),
        ("rms_gradient", "rms_gradient_limit"),
    ]
    if include_stress:
        convergence_series.append(("stress_or_pressure", "stress_or_pressure_limit"))
    rate_summary: dict[str, Any] = {}
    remaining_candidates: list[float] = []
    for value_key, limit_key in convergence_series:
        series = [
            (float(item[value_key]), float(item[limit_key]))
            for item in steps
            if item.get(value_key) is not None and item.get(limit_key) not in {None, 0.0}
            and float(item[value_key]) > 0
            and float(item[limit_key]) > 0
        ]
        slope = _log_slope([item[0] for item in series])
        remaining_steps = None
        if series and slope is not None and slope < 0:
            current_value, threshold = series[-1]
            remaining_steps = max(0.0, math.log(current_value / threshold) / abs(slope)) if current_value > threshold else 0.0
            remaining_candidates.append(remaining_steps)
        elif series and slope is not None and slope >= 0:
            remaining_steps = math.inf
        rate_summary[f"{value_key}_slope"] = slope
        rate_summary[f"{value_key}_remaining_steps"] = remaining_steps
    wall_times = [float(item["wall_time"]) for item in steps if item.get("wall_time") is not None]
    average_step_seconds = statistics.mean(wall_times) if wall_times else None
    remaining_steps_estimate = max(remaining_candidates) if remaining_candidates else None
    estimated_remaining_seconds = (
        remaining_steps_estimate * average_step_seconds
        if remaining_steps_estimate not in {None, math.inf} and average_step_seconds is not None
        else None
    )
    stall_detected = any(
        slope is not None and slope >= -0.01
        for key, slope in rate_summary.items()
        if key.endswith("_slope")
    )
    return {
        "current_step": current_step or None,
        "latest_opt_method": latest.get("opt_method"),
        "latest_energy_au": latest.get("total_energy"),
        "latest_energy_change_au": latest.get("energy_change"),
        "latest_energy_decrease": latest.get("energy_decrease"),
        "latest_used_time_seconds": latest.get("used_time") if latest.get("used_time") is not None else latest.get("wall_time"),
        "latest_force_evals": _safe_int(latest.get("force_evals")) or None,
        "latest_scf_inner_steps": _safe_int(latest.get("scf_inner_steps")) or None,
        "latest_outer_scf_iters": _safe_int(latest.get("outer_scf_iters")) or None,
        "latest_max_displacement": latest.get("max_displacement"),
        "latest_rms_displacement": latest.get("rms_displacement"),
        "latest_max_gradient": latest.get("max_gradient"),
        "latest_rms_gradient": latest.get("rms_gradient"),
        "latest_max_displacement_limit": latest.get("max_displacement_limit"),
        "latest_rms_displacement_limit": latest.get("rms_displacement_limit"),
        "latest_max_gradient_limit": latest.get("max_gradient_limit"),
        "latest_rms_gradient_limit": latest.get("rms_gradient_limit"),
        "latest_stress_or_pressure": latest.get("stress_or_pressure"),
        "latest_stress_or_pressure_limit": latest.get("stress_or_pressure_limit"),
        "latest_all_converged": latest_all_converged,
        "latest_unconverged_metrics": unconverged_metrics,
        "latest_max_displacement_converged": latest.get("max_displacement_converged"),
        "latest_rms_displacement_converged": latest.get("rms_displacement_converged"),
        "latest_max_gradient_converged": latest.get("max_gradient_converged"),
        "latest_rms_gradient_converged": latest.get("rms_gradient_converged"),
        "latest_stress_or_pressure_converged": latest.get("stress_or_pressure_converged"),
        "latest_volume": latest.get("volume"),
        "latest_a": latest.get("lattice_a"),
        "latest_b": latest.get("lattice_b"),
        "latest_c": latest.get("lattice_c"),
        "energy_oscillation_ratio": oscillation_ratio,
        "energy_pattern": energy_pattern,
        "max_energy_increase_au": max_increase,
        "remaining_steps_estimate": remaining_steps_estimate,
        "estimated_remaining_seconds": estimated_remaining_seconds,
        "estimated_total_runtime_seconds": None,
        "elapsed_step_seconds": sum(wall_times) if wall_times else None,
        "average_step_seconds": average_step_seconds,
        "remaining_force_evals_estimate": None,
        "remaining_scf_steps_estimate": None,
        "eta_model": None,
        "eta_confidence": None,
        "stall_detected": stall_detected,
        **rate_summary,
    }


def _summarize_cell_opt(
    cell_values: Mapping[str, Any],
    stress_values: Mapping[str, Any],
    *,
    context: Mapping[str, Any],
) -> dict[str, Any]:
    cell_rows = list(cell_values.get("rows") or [])
    stress_rows = list(stress_values.get("rows") or [])
    volumes = [float(item["volume"]) for item in cell_rows if item.get("volume") is not None]
    dv = [curr - prev for prev, curr in zip(volumes, volumes[1:])]
    volume_pattern = None
    if dv:
        if sum(1 for item in dv if item > 0) > 0.8 * len(dv):
            volume_pattern = "expanding"
        elif sum(1 for item in dv if item < 0) > 0.8 * len(dv):
            volume_pattern = "shrinking"
        elif _oscillation_ratio(dv) > 0.4:
            volume_pattern = "oscillatory"
    total_volume_change_ratio = ((volumes[-1] - volumes[0]) / volumes[0]) if len(volumes) >= 2 and volumes[0] else None
    cutoff_ry = _safe_float(context.get("CUTOFF_RY") or context.get("CUTOFF"))
    pulay_risk = "low"
    if total_volume_change_ratio is not None and abs(total_volume_change_ratio) > 0.05:
        if cutoff_ry is not None and cutoff_ry < 800:
            pulay_risk = "high"
        elif cutoff_ry is not None and cutoff_ry < 1000:
            pulay_risk = "medium"
    latest_cell = cell_rows[-1] if cell_rows else {}
    symmetry_family = _infer_lattice_family(cell_rows[0] if cell_rows else {})
    symmetry_broken = _symmetry_broken(cell_rows, family=symmetry_family)
    stress_series = [
        abs(float(item.get("stress_norm_or_pressure")))
        for item in stress_rows
        if item.get("stress_norm_or_pressure") is not None
    ]
    stress_relative_improvement = None
    if len(stress_series) >= 2 and stress_series[0]:
        stress_relative_improvement = (stress_series[0] - stress_series[-1]) / stress_series[0]
    return {
        "current_step": _safe_int(cell_values.get("step")) or None,
        "latest_a": latest_cell.get("a"),
        "latest_b": latest_cell.get("b"),
        "latest_c": latest_cell.get("c"),
        "latest_alpha": latest_cell.get("alpha"),
        "latest_beta": latest_cell.get("beta"),
        "latest_gamma": latest_cell.get("gamma"),
        "latest_volume": latest_cell.get("volume"),
        "latest_stress_or_pressure": stress_values.get("latest_stress_norm_or_pressure"),
        "volume_pattern": volume_pattern,
        "total_volume_change_ratio": total_volume_change_ratio,
        "pulay_risk": pulay_risk,
        "cutoff_ry": cutoff_ry,
        "symmetry_family": symmetry_family,
        "symmetry_broken": symmetry_broken,
        "stress_relative_improvement": stress_relative_improvement,
    }


def _summarize_vibrational_monitor(
    vib_values: Mapping[str, Any],
    eig_values: Mapping[str, Any],
    molden_values: Mapping[str, Any],
    *,
    context: Mapping[str, Any],
) -> dict[str, Any]:
    atom_count = _coord_atom_count(context)
    is_transition_state = _boolish(context.get("IS_TRANSITION_STATE"))
    periodicity = str(context.get("PERIODICITY") or "NONE").strip().upper() or "NONE"
    is_linear = _is_linear_structure(context)
    expected_zero_modes = _expected_vibrational_zero_modes(periodicity=periodicity, atom_count=atom_count, is_linear=is_linear)
    displacement_rows = list(vib_values.get("displacement_rows") or [])
    completed_displacements = _safe_int(vib_values.get("completed_displacements"))
    expected_displacements = _expected_vibrational_displacements(atom_count, displacement_rows)
    frequency_rows = list(eig_values.get("rows") or vib_values.get("frequency_rows") or [])
    frequency_count = len(frequency_rows)
    expected_frequency_count = atom_count * 3 if atom_count > 0 else None
    initial_max_force = _safe_float(vib_values.get("initial_max_force"))
    dx = _safe_float(vib_values.get("dx_bohr_representative"))
    structure_unoptimized_severity = None
    if initial_max_force is not None:
        if initial_max_force > 1.0e-3:
            structure_unoptimized_severity = "severe"
        elif initial_max_force > 4.5e-4:
            structure_unoptimized_severity = "warning"
        else:
            structure_unoptimized_severity = "healthy"
    dx_severity = None
    if dx is not None:
        if dx < 0.005 or dx > 0.02:
            dx_severity = "warning"
        else:
            dx_severity = "healthy"
    freqs = [float(item["frequency_cm-1"]) for item in frequency_rows if _safe_float(item.get("frequency_cm-1")) is not None]
    large_imaginary = [item for item in freqs if item < -150.0]
    small_imaginary = [item for item in freqs if -150.0 <= item < -50.0]
    quasi_zero = [item for item in freqs if abs(item) <= 50.0]
    transition_state_mismatch = False
    if is_transition_state:
        transition_state_mismatch = len([item for item in freqs if item < -50.0]) != 1
    frequency_distribution_warning = False
    max_frequency = max(freqs) if freqs else None
    if max_frequency is not None:
        if max_frequency > 4000.0 and not _contains_hydrogen(context):
            frequency_distribution_warning = True
        if max_frequency < 100.0 and atom_count > 1:
            frequency_distribution_warning = True
    zero_mode_intensity_warning = any(
        abs(_safe_float(item.get("frequency_cm-1")) or 0.0) <= 50.0
        and (_safe_float(item.get("ir_intensity_km_mol")) or 0.0) > 1.0
        for item in frequency_rows
    )
    thermo_warning = False
    zpe = _safe_float(vib_values.get("zero_point_energy_kj_mol"))
    entropy = _safe_float(vib_values.get("entropy_j_mol_k"))
    if zpe is not None and zpe <= 0.0:
        thermo_warning = True
    if entropy is not None and entropy <= 0.0:
        thermo_warning = True
    if entropy is not None and atom_count > 0 and atom_count <= 5 and entropy > 1000.0:
        thermo_warning = True
    incomplete_after_success = bool(vib_values.get("success_found")) and (
        (expected_displacements is not None and completed_displacements < expected_displacements)
        or (expected_frequency_count is not None and frequency_count not in {0, expected_frequency_count})
    )
    asymmetry_rows = list(vib_values.get("energy_asymmetry_rows") or [])
    scf_outliers = list(vib_values.get("scf_iteration_outliers") or [])
    return {
        "current_step": completed_displacements or None,
        "target_steps": expected_displacements,
        "progress_fraction": _fraction(completed_displacements, expected_displacements),
        "periodicity": periodicity,
        "is_transition_state": is_transition_state,
        "is_linear": is_linear,
        "atom_count": atom_count or None,
        "expected_zero_modes": expected_zero_modes,
        "expected_frequency_count": expected_frequency_count,
        "completed_displacements": completed_displacements,
        "expected_displacements": expected_displacements,
        "displacement_rows": displacement_rows,
        "failed_displacement_count": _safe_int(vib_values.get("failed_displacement_count")),
        "failed_displacements": list(vib_values.get("failed_displacements") or []),
        "scf_iteration_mean": _safe_float(vib_values.get("scf_iteration_mean")),
        "scf_iteration_std": _safe_float(vib_values.get("scf_iteration_std")),
        "scf_iteration_outliers": scf_outliers,
        "scf_iteration_outlier_count": len(scf_outliers),
        "initial_max_force": initial_max_force,
        "structure_unoptimized_severity": structure_unoptimized_severity,
        "dx_bohr": dx,
        "dx_severity": dx_severity,
        "reference_energy_au": _safe_float(vib_values.get("reference_energy_au")),
        "energy_asymmetry_rows": asymmetry_rows,
        "severe_energy_asymmetry_count": _safe_int(vib_values.get("severe_energy_asymmetry_count")),
        "mild_energy_asymmetry_count": _safe_int(vib_values.get("mild_energy_asymmetry_count")),
        "frequency_count": frequency_count,
        "imaginary_mode_count": _safe_int(vib_values.get("imaginary_mode_count")) if vib_values.get("imaginary_mode_count") is not None else sum(1 for item in freqs if item < -10.0),
        "quasi_zero_mode_count": sum(1 for item in quasi_zero),
        "zero_mode_count_warning": bool(expected_zero_modes is not None and len(quasi_zero) > expected_zero_modes),
        "large_imaginary_mode_count": len(large_imaginary),
        "small_imaginary_mode_count": len(small_imaginary),
        "max_frequency_cm-1": max_frequency,
        "min_frequency_cm-1": min(freqs) if freqs else None,
        "frequency_rows": frequency_rows,
        "frequency_distribution_warning": frequency_distribution_warning,
        "zero_mode_intensity_warning": zero_mode_intensity_warning or bool(vib_values.get("zero_mode_nonzero_ir_count")),
        "all_ir_zero": bool(vib_values.get("all_ir_zero")),
        "all_raman_zero": bool(vib_values.get("all_raman_zero")),
        "negative_intensity_count": _safe_int(vib_values.get("negative_intensity_count")),
        "transition_state_mismatch": transition_state_mismatch,
        "molden_mode_count": _safe_int(molden_values.get("mode_count")) or None,
        "zero_point_energy_kj_mol": zpe,
        "entropy_j_mol_k": entropy,
        "enthalpy_kj_mol": _safe_float(vib_values.get("enthalpy_kj_mol")),
        "gibbs_free_energy_kj_mol": _safe_float(vib_values.get("gibbs_free_energy_kj_mol")),
        "thermo_warning": thermo_warning or (len(large_imaginary) + len(small_imaginary) > 0),
        "incomplete_after_success": incomplete_after_success,
    }


def _latest_all_converged(step: Mapping[str, Any], *, include_stress: bool) -> bool | None:
    if not step:
        return None
    flags = [
        step.get("max_displacement_converged"),
        step.get("rms_displacement_converged"),
        step.get("max_gradient_converged"),
        step.get("rms_gradient_converged"),
    ]
    if include_stress:
        flags.append(step.get("stress_or_pressure_converged"))
    finite = [item for item in flags if item is not None]
    return all(bool(item) for item in finite) if finite else None


def _latest_unconverged_metrics(step: Mapping[str, Any], *, include_stress: bool) -> list[str]:
    mapping = [
        ("max_displacement_converged", "max_displacement"),
        ("rms_displacement_converged", "rms_displacement"),
        ("max_gradient_converged", "max_gradient"),
        ("rms_gradient_converged", "rms_gradient"),
    ]
    if include_stress:
        mapping.append(("stress_or_pressure_converged", "stress_or_pressure"))
    items: list[str] = []
    for flag_key, name in mapping:
        if step.get(flag_key) is False:
            items.append(name)
    return items


def _oscillation_ratio(changes: list[float]) -> float:
    signs = [1 if item > 0 else (-1 if item < 0 else 0) for item in changes if item is not None]
    filtered = [item for item in signs if item != 0]
    if len(filtered) < 2:
        return 0.0
    sign_changes = sum(1 for prev, curr in zip(filtered, filtered[1:]) if prev != curr)
    return sign_changes / len(filtered)


def _log_slope(series: list[float]) -> float | None:
    positives = [float(item) for item in series if item is not None and float(item) > 0]
    if len(positives) < 2:
        return None
    xs = list(range(len(positives)))
    ys = [math.log(item) for item in positives]
    return _linear_slope(xs, ys)


def _linear_slope(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) != len(ys) or len(xs) < 2:
        return None
    mean_x = statistics.mean(xs)
    mean_y = statistics.mean(ys)
    denom = sum((item - mean_x) ** 2 for item in xs)
    if denom == 0:
        return None
    numer = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    return numer / denom


def _infer_lattice_family(cell: Mapping[str, Any]) -> str | None:
    a = _safe_float(cell.get("a"))
    b = _safe_float(cell.get("b"))
    c = _safe_float(cell.get("c"))
    alpha = _safe_float(cell.get("alpha"))
    beta = _safe_float(cell.get("beta"))
    gamma = _safe_float(cell.get("gamma"))
    if None in {a, b, c, alpha, beta, gamma}:
        return None
    if _rel_close(a, b, 0.01) and _rel_close(a, c, 0.01) and all(abs(angle - 90.0) <= 1.0 for angle in (alpha, beta, gamma)):
        return "cubic_like"
    if _rel_close(a, b, 0.01) and all(abs(angle - 90.0) <= 1.0 for angle in (alpha, beta, gamma)):
        return "tetragonal_like"
    if _rel_close(a, b, 0.01) and abs(alpha - 90.0) <= 1.0 and abs(beta - 90.0) <= 1.0 and abs(gamma - 120.0) <= 1.0:
        return "hexagonal_like"
    return None


def _symmetry_broken(rows: list[dict[str, Any]], *, family: str | None) -> bool:
    if not rows or family is None:
        return False
    latest = rows[-1]
    a = _safe_float(latest.get("a"))
    b = _safe_float(latest.get("b"))
    c = _safe_float(latest.get("c"))
    alpha = _safe_float(latest.get("alpha"))
    beta = _safe_float(latest.get("beta"))
    gamma = _safe_float(latest.get("gamma"))
    if None in {a, b, c, alpha, beta, gamma}:
        return False
    if family == "cubic_like":
        return (not _rel_close(a, b, 0.01)) or (not _rel_close(a, c, 0.01)) or any(abs(angle - 90.0) > 1.0 for angle in (alpha, beta, gamma))
    if family == "tetragonal_like":
        return (not _rel_close(a, b, 0.01)) or any(abs(angle - 90.0) > 1.0 for angle in (alpha, beta, gamma))
    if family == "hexagonal_like":
        return (not _rel_close(a, b, 0.01)) or abs(alpha - 90.0) > 1.0 or abs(beta - 90.0) > 1.0 or abs(gamma - 120.0) > 1.0
    return False


def _rel_close(left: float, right: float, threshold: float) -> bool:
    baseline = max(abs(left), abs(right), 1.0e-12)
    return abs(left - right) / baseline <= threshold


def _coord_atom_count(context: Mapping[str, Any]) -> int:
    block = str(
        context.get("COORD_BLOCK_FROM_CIF_OR_XYZ")
        or context.get("COORD_BLOCK_FROM_CIF")
        or context.get("COORD_BLOCK_SUPERCELL")
        or ""
    )
    count = 0
    for raw_line in block.splitlines():
        parts = raw_line.split()
        if len(parts) >= 4 and re_match_symbol(parts[0]):
            count += 1
    return count


def _contains_hydrogen(context: Mapping[str, Any]) -> bool:
    block = str(
        context.get("COORD_BLOCK_FROM_CIF_OR_XYZ")
        or context.get("COORD_BLOCK_FROM_CIF")
        or context.get("COORD_BLOCK_SUPERCELL")
        or ""
    )
    for raw_line in block.splitlines():
        parts = raw_line.split()
        if len(parts) >= 4 and str(parts[0]).strip().upper() == "H":
            return True
    kinds = str(context.get("KIND_BLOCKS") or "")
    return "KIND H" in kinds.upper()


def _is_linear_structure(context: Mapping[str, Any]) -> bool | None:
    coords: list[tuple[float, float, float]] = []
    block = str(
        context.get("COORD_BLOCK_FROM_CIF_OR_XYZ")
        or context.get("COORD_BLOCK_FROM_CIF")
        or context.get("COORD_BLOCK_SUPERCELL")
        or ""
    )
    for raw_line in block.splitlines():
        parts = raw_line.split()
        if len(parts) < 4 or not re_match_symbol(parts[0]):
            continue
        x = _safe_float(parts[1])
        y = _safe_float(parts[2])
        z = _safe_float(parts[3])
        if None in {x, y, z}:
            continue
        coords.append((float(x), float(y), float(z)))
    if len(coords) < 2:
        return None
    if len(coords) == 2:
        return True
    first = coords[0]
    second = next((item for item in coords[1:] if _distance_sq(first, item) > 1.0e-12), None)
    if second is None:
        return None
    base = (second[0] - first[0], second[1] - first[1], second[2] - first[2])
    for point in coords[2:]:
        vec = (point[0] - first[0], point[1] - first[1], point[2] - first[2])
        cross = (
            base[1] * vec[2] - base[2] * vec[1],
            base[2] * vec[0] - base[0] * vec[2],
            base[0] * vec[1] - base[1] * vec[0],
        )
        if _distance_sq((0.0, 0.0, 0.0), cross) > 1.0e-8:
            return False
    return True


def _expected_vibrational_zero_modes(*, periodicity: str, atom_count: int, is_linear: bool | None) -> int | None:
    if atom_count <= 0:
        return None
    if periodicity and periodicity != "NONE":
        return 3
    if atom_count == 1:
        return 3
    return 5 if is_linear else 6


def _expected_vibrational_displacements(atom_count: int, displacement_rows: list[dict[str, Any]]) -> int | None:
    if atom_count <= 0:
        return None
    signs = {str(item.get("displacement_sign") or "").strip() for item in displacement_rows if item.get("displacement_sign")}
    per_direction = 2 if {"-", "+"}.issubset(signs) else 1
    return atom_count * 3 * per_direction


def _boolish(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value or "").strip().lower()
    return text in {"1", "true", "t", "yes", "y", "on"}


def _distance_sq(left: tuple[float, float, float], right: tuple[float, float, float]) -> float:
    return sum((a - b) ** 2 for a, b in zip(left, right))


def re_match_symbol(text: str) -> bool:
    return bool(text) and text[0].isalpha()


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
