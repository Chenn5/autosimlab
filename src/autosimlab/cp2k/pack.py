from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import yaml

from .errors import Cp2kPackError, Cp2kPackValidationError
from .models import (
    Cp2kPack,
    DecisionRules,
    MonitoringMetricSpec,
    ParserDefinition,
    PlotSpec,
    RestartRenderSpec,
    TaskFileRoleSpec,
    TaskFileRoles,
    TaskApplicability,
    TaskCatalogEntry,
    TaskMonitoringSpec,
    TaskOutputFileSpec,
    TaskOutputs,
    TaskPostAnalysisSpec,
    TaskRestartSpec,
    TaskSpec,
)
from .validation import validate_pack_payload


def discover_cp2k_pack_root() -> Path:
    env_value = os.environ.get("AUTOSIMLAB_CP2K_PACK_ROOT", "").strip()
    candidates: list[Path] = []
    if env_value:
        candidates.append(Path(env_value).expanduser())
    repo_root = Path(__file__).resolve().parents[3]
    # Preferred layout: the CP2K pack lives inside this repository so a fresh clone
    # already contains the task contracts needed by the dashboard and worker.
    candidates.extend(
        [
            repo_root / "autosimlab_cp2k_codex_pack",
            # Legacy fallback for older local checkouts that still keep the pack
            # as a sibling directory. Keep this for compatibility, but treat it
            # as second priority behind the in-repo copy.
            repo_root.parent / "autosimlab_cp2k_codex_pack",
        ]
    )
    for candidate in candidates:
        if (candidate / "README.md").exists() and (candidate / "catalog" / "task_catalog.yaml").exists():
            return candidate.resolve()
    attempted = ", ".join(str(item) for item in candidates) or "<none>"
    raise Cp2kPackError(f"Could not locate autosimlab_cp2k_codex_pack. Tried: {attempted}")


def load_cp2k_pack(pack_root: str | Path | None = None, *, validate: bool = True) -> Cp2kPack:
    root = Path(pack_root).expanduser().resolve() if pack_root else discover_cp2k_pack_root()
    (
        task_catalog_raw,
        parser_catalog_raw,
        decision_rules_raw,
        task_spec_schema,
        task_specs_raw,
    ) = _load_pack_payload(root)

    if validate:
        issues = collect_pack_validation_issues(root)
        if issues:
            raise Cp2kPackValidationError(issues)

    task_catalog = {
        entry.task_id: entry
        for entry in (_task_catalog_entry_from_dict(raw) for raw in task_catalog_raw.get("tasks") or [])
    }
    parser_catalog = {
        parser_id: _parser_definition_from_dict(parser_id, raw)
        for parser_id, raw in sorted((parser_catalog_raw.get("parsers") or {}).items())
    }
    task_specs = {
        task_id: _task_spec_from_dict(root, file_name=f"{task_id}.yaml", raw=raw_spec)
        for task_id, raw_spec in sorted(task_specs_raw.items())
    }
    decision_rules = _decision_rules_from_dict(decision_rules_raw)
    return Cp2kPack(
        root=root,
        task_catalog=task_catalog,
        task_specs=task_specs,
        parser_catalog=parser_catalog,
        decision_rules=decision_rules,
        task_spec_schema=task_spec_schema,
    )


def collect_pack_validation_issues(pack_root: str | Path | None = None) -> list:
    root = Path(pack_root).expanduser().resolve() if pack_root else discover_cp2k_pack_root()
    (
        task_catalog_raw,
        parser_catalog_raw,
        decision_rules_raw,
        task_spec_schema,
        task_specs_raw,
    ) = _load_pack_payload(root)
    return validate_pack_payload(
        pack_root=root,
        task_catalog_raw=task_catalog_raw,
        task_specs_raw=task_specs_raw,
        parser_catalog_raw=parser_catalog_raw,
        decision_rules_raw=decision_rules_raw,
        task_spec_schema=task_spec_schema,
    )


def _load_pack_payload(root: Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any], dict[str, dict[str, Any]]]:
    task_catalog_raw = _load_yaml(root / "catalog" / "task_catalog.yaml")
    parser_catalog_raw = _load_yaml(root / "catalog" / "parser_catalog.yaml")
    decision_rules_raw = _load_yaml(root / "catalog" / "decision_rules.yaml")
    task_spec_schema = _load_json(root / "schemas" / "task_spec.schema.json")
    task_specs_raw = {
        path.stem: _load_yaml(path)
        for path in sorted((root / "task_specs").glob("*.yaml"))
    }
    return task_catalog_raw, parser_catalog_raw, decision_rules_raw, task_spec_schema, task_specs_raw


def _load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        payload = yaml.safe_load(handle) or {}
    if not isinstance(payload, dict):
        raise Cp2kPackError(f"Expected a mapping in {path}")
    return payload


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise Cp2kPackError(f"Expected a JSON object in {path}")
    return payload


def _task_catalog_entry_from_dict(raw: dict[str, Any]) -> TaskCatalogEntry:
    return TaskCatalogEntry(
        task_id=str(raw["task_id"]),
        display_name=str(raw["display_name"]),
        template=str(raw["template"]),
        summary=str(raw["summary"]),
        applicability=_task_applicability_from_dict(raw["applicability"]),
    )


def _parser_definition_from_dict(parser_id: str, raw: dict[str, Any]) -> ParserDefinition:
    return ParserDefinition(
        parser_id=parser_id,
        kind=str(raw.get("kind") or ""),
        description=str(raw.get("description") or ""),
        outputs=[str(item) for item in raw.get("outputs") or []],
        recommended_regex_hints=dict(raw.get("recommended_regex_hints") or {}),
        notes=[str(item) for item in raw.get("notes") or []],
    )


def _decision_rules_from_dict(raw: dict[str, Any]) -> DecisionRules:
    return DecisionRules(
        schema_version=int(raw.get("schema_version") or 0),
        status_priority=[str(item) for item in raw.get("status_priority") or []],
        aggregation_logic=[str(item) for item in raw.get("aggregation_logic") or []],
        implementation_notes=[str(item) for item in raw.get("implementation_notes") or []],
    )


def _task_spec_from_dict(root: Path, *, file_name: str, raw: dict[str, Any]) -> TaskSpec:
    outputs = _task_outputs_from_dict(raw["outputs"])
    monitoring = _task_monitoring_from_dict(raw["monitoring"])
    restart = _task_restart_from_dict(raw.get("restart") or {})
    post_analysis = _task_post_analysis_from_dict(raw["post_analysis"])
    return TaskSpec(
        schema_version=int(raw["schema_version"]),
        task_id=str(raw["task_id"]),
        display_name=str(raw["display_name"]),
        summary=str(raw["summary"]),
        template=str(raw["template"]),
        applicability=_task_applicability_from_dict(raw["applicability"]),
        required_human_confirmation=[str(item) for item in raw.get("required_human_confirmation") or []],
        outputs=outputs,
        monitoring=monitoring,
        restart=restart,
        file_roles=_task_file_roles_from_dict(
            raw.get("file_roles") or {},
            task_id=str(raw["task_id"]),
            outputs=outputs,
            restart=restart,
            post_analysis=post_analysis,
        ),
        post_analysis=post_analysis,
        input_file_settings_that_enable_outputs=[
            str(item) for item in raw.get("input_file_settings_that_enable_outputs") or []
        ],
        source_path=root / "task_specs" / file_name,
    )


def _task_applicability_from_dict(raw: dict[str, Any]) -> TaskApplicability:
    return TaskApplicability(
        periodicity=str(raw["periodicity"]),
        gamma_only=bool(raw["gamma_only"]),
        metal_ok=bool(raw["metal_ok"]),
        charged_periodic_ok=bool(raw["charged_periodic_ok"]),
        default_spin_assumption=str(raw["default_spin_assumption"]),
        not_suitable_for=[str(item) for item in raw.get("not_suitable_for") or []],
    )


def _task_outputs_from_dict(raw: dict[str, Any]) -> TaskOutputs:
    return TaskOutputs(
        launcher_stdout=str(raw["launcher_stdout"]),
        files=[
            TaskOutputFileSpec(
                path=str(item["path"]),
                required=bool(item["required"]),
                glob=bool(item["glob"]),
                produced_by=str(item["produced_by"]),
                parser=str(item["parser"]),
                purpose=(str(item["purpose"]) if item.get("purpose") is not None else None),
            )
            for item in raw.get("files") or []
        ],
    )


def _task_monitoring_from_dict(raw: dict[str, Any]) -> TaskMonitoringSpec:
    return TaskMonitoringSpec(
        poll_interval_seconds=int(raw["poll_interval_seconds"]),
        sentinel_files=[str(item) for item in raw.get("sentinel_files") or []],
        metrics=[
            MonitoringMetricSpec(
                metric_id=str(item["id"]),
                what=str(item["what"]),
                source_files=[str(path) for path in item.get("source_files") or []],
                parser=str(item["parser"]),
                continue_if=dict(item.get("continue_if") or {}),
                warn_if=dict(item.get("warn_if") or {}),
                stop_if=dict(item.get("stop_if") or {}),
                notes=(str(item["notes"]) if item.get("notes") is not None else None),
            )
            for item in raw.get("metrics") or []
        ],
        continue_decision=[str(item) for item in raw.get("continue_decision") or []],
        cost_acceptability=dict(raw.get("cost_acceptability") or {}),
    )


def _task_restart_from_dict(raw: dict[str, Any]) -> TaskRestartSpec:
    how_to_render_raw = dict(raw.get("how_to_render") or {})
    how_to_render = RestartRenderSpec(
        set_top_level_ext_restart=bool(how_to_render_raw.get("set_top_level_ext_restart", False)),
        top_level_restart_file_name=_optional_text(how_to_render_raw.get("top_level_restart_file_name")),
        set_dft_wfn_restart_file_name=_optional_text(how_to_render_raw.get("set_dft_wfn_restart_file_name")),
        set_scf_guess=_optional_text(how_to_render_raw.get("set_scf_guess")),
        notes=_optional_text(how_to_render_raw.get("notes")),
        fallback_if_latest_missing=[
            str(item) for item in how_to_render_raw.get("fallback_if_latest_missing") or []
        ],
    )
    notes_raw = raw.get("notes")
    if isinstance(notes_raw, list):
        notes = [str(item) for item in notes_raw]
    elif notes_raw is None:
        notes = []
    else:
        notes = [str(notes_raw)]
    return TaskRestartSpec(
        resume_level=str(raw.get("resume_level") or ""),
        description=_optional_text(raw.get("description")),
        primary_files=[str(item) for item in raw.get("primary_files") or []],
        fallback_files=[str(item) for item in raw.get("fallback_files") or []],
        how_to_render=how_to_render,
        notes=notes,
    )


def _task_file_roles_from_dict(
    raw: dict[str, Any],
    *,
    task_id: str,
    outputs: TaskOutputs,
    restart: TaskRestartSpec,
    post_analysis: TaskPostAnalysisSpec,
) -> TaskFileRoles:
    if raw:
        return TaskFileRoles(
            startup_files=_task_file_role_spec_from_dict(raw.get("startup_files") or {}),
            continuity_files=_task_file_role_spec_from_dict(raw.get("continuity_files") or {}),
            analysis_files=_task_file_role_spec_from_dict(raw.get("analysis_files") or {}),
            diagnostic_files=_task_file_role_spec_from_dict(raw.get("diagnostic_files") or {}),
        )
    return _default_task_file_roles(
        task_id=task_id,
        outputs=outputs,
        restart=restart,
        post_analysis=post_analysis,
    )


def _task_file_role_spec_from_dict(raw: dict[str, Any]) -> TaskFileRoleSpec:
    return TaskFileRoleSpec(
        required=[str(item) for item in raw.get("required") or []],
        preferred=[str(item) for item in raw.get("preferred") or []],
    )


def _default_task_file_roles(
    *,
    task_id: str,
    outputs: TaskOutputs,
    restart: TaskRestartSpec,
    post_analysis: TaskPostAnalysisSpec,
) -> TaskFileRoles:
    startup_required: list[str] = []
    startup_preferred: list[str] = []
    if restart.resume_level == "exact_resume":
        if restart.primary_files:
            startup_required = [restart.primary_files[0]]
            startup_preferred = restart.primary_files[1:] + list(restart.fallback_files)
    elif restart.resume_level == "warm_restart_only":
        startup_required = list(restart.primary_files[:1])
        startup_preferred = list(restart.primary_files[1:]) + list(restart.fallback_files)
    elif restart.resume_level == "rerun_only":
        startup_required = []
        startup_preferred = list(restart.primary_files) + list(restart.fallback_files)
    continuity_required = _default_continuity_files(task_id, outputs)
    analysis_required = list(post_analysis.files_used)
    diagnostic_required = [outputs.launcher_stdout] if outputs.launcher_stdout else []
    return TaskFileRoles(
        startup_files=TaskFileRoleSpec(required=_dedupe(startup_required), preferred=_dedupe(startup_preferred)),
        continuity_files=TaskFileRoleSpec(required=_dedupe(continuity_required), preferred=[]),
        analysis_files=TaskFileRoleSpec(required=_dedupe(analysis_required), preferred=[]),
        diagnostic_files=TaskFileRoleSpec(required=_dedupe(diagnostic_required), preferred=[]),
    )


def _default_continuity_files(task_id: str, outputs: TaskOutputs) -> list[str]:
    available = [item.path for item in outputs.files]
    continuity: list[str] = []
    if task_id.startswith("aimd_"):
        continuity.extend(_pick_matching_paths(available, [".ener", ".extxyz"]))
        if "npt" in task_id:
            continuity.extend(_pick_matching_paths(available, ["-cell.dat", "-stress.dat"]))
        return _dedupe(continuity)
    if task_id.startswith("geo_opt_"):
        continuity.extend(_pick_matching_paths(available, [".extxyz", "-forces.xyz"]))
        return _dedupe(continuity)
    if task_id.startswith("cell_opt_"):
        continuity.extend(_pick_matching_paths(available, [".extxyz", "-forces.xyz", "-cell.dat"]))
        return _dedupe(continuity)
    return []


def _pick_matching_paths(paths: list[str], patterns: list[str]) -> list[str]:
    picked: list[str] = []
    for pattern in patterns:
        for path in paths:
            if pattern in path and path not in picked:
                picked.append(path)
                break
    return picked


def _dedupe(items: list[str]) -> list[str]:
    ordered: list[str] = []
    for item in items:
        text = str(item).strip()
        if text and text not in ordered:
            ordered.append(text)
    return ordered


def _task_post_analysis_from_dict(raw: dict[str, Any]) -> TaskPostAnalysisSpec:
    return TaskPostAnalysisSpec(
        files_used=[str(item) for item in raw.get("files_used") or []],
        derived_tables=[str(item) for item in raw.get("derived_tables") or []],
        plots=[
            PlotSpec(
                plot_id=str(item["id"]),
                title=str(item["title"]),
                kind=str(item["kind"]),
                sources=[str(value) for value in item.get("sources") or []],
                x=item.get("x"),
                y=item.get("y"),
                output_png=str(item["output_png"]),
                notes=_optional_text(item.get("notes")),
            )
            for item in raw.get("plots") or []
        ],
        analysis_notes=[str(item) for item in raw.get("analysis_notes") or []],
    )


def _optional_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value)
    return text if text.strip() else None
