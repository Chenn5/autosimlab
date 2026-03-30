from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from .models import MonitorArtifactSpec, MonitorMetricSpec, MonitorSchema, Target
from .system import ensure_parent, migrated_app_support_file


MONITOR_SCHEMA_VERSION = 1
DEFAULT_MONITOR_SCHEMAS_PATH = migrated_app_support_file("monitor_schemas.json")


def default_monitor_schemas_path() -> Path:
    if os.environ.get("AUTOSIMLAB_DATA_ROOT") or os.environ.get("AUTOSIMLAB_APP_SUPPORT_ROOT"):
        return migrated_app_support_file("monitor_schemas.json")
    return DEFAULT_MONITOR_SCHEMAS_PATH


_GENERIC_SCHEMA = MonitorSchema(
    kind="generic",
    software="generic",
    task_family="generic",
    title="Generic Run Monitor",
    progress_kind="none",
    progress_label="Progress",
    running_phase="running",
    running_phase_label="Running",
    key_metrics=[],
    artifacts=[
        MonitorArtifactSpec(kind="main_output", label="Main Output"),
        MonitorArtifactSpec(kind="stdout", label="Stdout"),
    ],
)

_BUILTIN_MONITOR_SCHEMAS: dict[str, MonitorSchema] = {
    "generic": _GENERIC_SCHEMA,
    "cp2k_aimd": MonitorSchema(
        kind="cp2k_aimd",
        software="cp2k",
        task_family="aimd",
        title="CP2K AIMD",
        priority=100,
        input_matchers={"requires_aimd": True},
        extraction={"mode": "builtin_aimd"},
        health_rules={},
        progress_kind="steps",
        progress_label="Ionic Step Progress",
        progress_unit="step",
        running_phase="sampling",
        running_phase_label="Sampling trajectory",
        key_metrics=[
            MonitorMetricSpec("ensemble", "Ensemble"),
            MonitorMetricSpec("simulated_time", "Simulated Time"),
            MonitorMetricSpec("temperature", "Temperature", unit="K"),
            MonitorMetricSpec("energy", "Energy", unit="a.u."),
            MonitorMetricSpec("estimated_core_hours", "Estimated Core Hours"),
        ],
        artifacts=[
            MonitorArtifactSpec(kind="main_output", label="Main Output"),
            MonitorArtifactSpec(kind="stdout", label="Stdout"),
            MonitorArtifactSpec(kind="energy_summary", label="Energy Summary"),
            MonitorArtifactSpec(kind="restart", label="Restart File", optional=True),
        ],
        supports_live_curves=True,
        supports_step_metrics=True,
    ),
    "cp2k_geometry_optimization": MonitorSchema(
        kind="cp2k_geometry_optimization",
        software="cp2k",
        task_family="geometry_optimization",
        title="CP2K Geometry Optimization",
        priority=70,
        input_matchers={
            "run_types": ["GEO_OPT", "CELL_OPT"],
            "forbidden_sections": ["BAND_STRUCTURE", "DOS", "PDOS"],
        },
        extraction={
            "artifacts": [
                {"kind": "main_output", "path_patterns": ["*.out"]},
                {"kind": "stdout", "path_patterns": ["*.o*", "*.e*"]},
                {"kind": "optimized_structure", "path_patterns": ["*pos*.xyz", "*opt*.xyz"]},
                {"kind": "trajectory", "path_patterns": ["*.xyz"]},
            ],
            "metrics": [
                {
                    "key": "energy_current_au",
                    "label": "Energy",
                    "source": "main_output",
                    "mode": "regex_last",
                    "pattern": r"ENERGY\|\s+Total FORCE_EVAL.*?([+-]?\d+(?:\.\d+)?)",
                },
                {
                    "key": "scf_warning_count_recent",
                    "label": "SCF Warnings",
                    "source": "main_output",
                    "mode": "count_matches",
                    "pattern": r"SCF run NOT converged",
                },
            ],
        },
        health_rules={
            "rules": [
                {
                    "when": {"metric": "scf_warning_count_recent", "op": ">", "value": 0},
                    "health_state": "watch",
                    "recommendation": "continue_watch",
                    "reason": "Optimization output contains SCF convergence warnings.",
                }
            ],
            "default": {
                "health_state": "healthy",
                "recommendation": "continue",
                "reason": "Optimization outputs look normal.",
            },
        },
        progress_kind="steps",
        progress_label="Optimization Progress",
        progress_unit="step",
        running_phase="optimization",
        running_phase_label="Optimizing structure",
        key_metrics=[
            MonitorMetricSpec("run_type", "Run Type"),
            MonitorMetricSpec("opt_step", "Optimization Step"),
            MonitorMetricSpec("max_force", "Max Force"),
            MonitorMetricSpec("energy", "Energy", unit="a.u."),
            MonitorMetricSpec("scf_warning_count_recent", "SCF Warnings"),
        ],
        artifacts=[
            MonitorArtifactSpec(kind="main_output", label="Main Output"),
            MonitorArtifactSpec(kind="stdout", label="Stdout"),
            MonitorArtifactSpec(kind="optimized_structure", label="Optimized Structure", previewable=True),
            MonitorArtifactSpec(kind="trajectory", label="Optimization Trajectory", optional=True, previewable=True),
        ],
        supports_live_curves=True,
        supports_step_metrics=False,
    ),
    "cp2k_single_point": MonitorSchema(
        kind="cp2k_single_point",
        software="cp2k",
        task_family="single_point",
        title="CP2K Single Point",
        priority=40,
        input_matchers={
            "run_types": ["ENERGY", "ENERGY_FORCE"],
            "forbidden_sections": ["BAND_STRUCTURE", "DOS", "PDOS"],
        },
        extraction={
            "artifacts": [
                {"kind": "main_output", "path_patterns": ["*.out"]},
                {"kind": "stdout", "path_patterns": ["*.o*", "*.e*"]},
                {"kind": "wavefunction", "path_patterns": ["*.wfn"]},
            ],
            "metrics": [
                {
                    "key": "energy_current_au",
                    "label": "Energy",
                    "source": "main_output",
                    "mode": "regex_last",
                    "pattern": r"ENERGY\|\s+Total FORCE_EVAL.*?([+-]?\d+(?:\.\d+)?)",
                },
                {
                    "key": "scf_warning_count_recent",
                    "label": "SCF Warnings",
                    "source": "main_output",
                    "mode": "count_matches",
                    "pattern": r"SCF run NOT converged",
                },
            ],
        },
        health_rules={
            "rules": [
                {
                    "when": {"metric": "scf_warning_count_recent", "op": ">", "value": 0},
                    "health_state": "watch",
                    "recommendation": "continue_watch",
                    "reason": "Single-point output contains SCF convergence warnings.",
                }
            ],
            "default": {
                "health_state": "healthy",
                "recommendation": "continue",
                "reason": "Single-point outputs look normal.",
            },
        },
        progress_kind="iterations",
        progress_label="SCF Progress",
        progress_unit="iter",
        running_phase="scf",
        running_phase_label="SCF convergence",
        key_metrics=[
            MonitorMetricSpec("run_type", "Run Type"),
            MonitorMetricSpec("scf_iteration", "SCF Iteration"),
            MonitorMetricSpec("energy", "Energy", unit="a.u."),
            MonitorMetricSpec("scf_warning_count_recent", "SCF Warnings"),
        ],
        artifacts=[
            MonitorArtifactSpec(kind="main_output", label="Main Output"),
            MonitorArtifactSpec(kind="stdout", label="Stdout"),
            MonitorArtifactSpec(kind="wavefunction", label="Wavefunction", optional=True),
        ],
        supports_live_curves=True,
        supports_step_metrics=False,
    ),
    "cp2k_dos": MonitorSchema(
        kind="cp2k_dos",
        software="cp2k",
        task_family="dos",
        title="CP2K DOS",
        priority=60,
        input_matchers={
            "required_sections": ["DOS"],
        },
        extraction={
            "artifacts": [
                {"kind": "main_output", "path_patterns": ["*.out"]},
                {"kind": "stdout", "path_patterns": ["*.o*", "*.e*"]},
                {"kind": "dos_data", "path_patterns": ["*dos*", "*.dos", "*.pdos", "*.dat"]},
                {"kind": "pdos_data", "path_patterns": ["*pdos*"]},
            ],
            "metrics": [
                {
                    "key": "fermi_energy_ev",
                    "label": "Fermi Energy",
                    "source": "main_output",
                    "mode": "regex_last",
                    "pattern": r"Fermi.*?([+-]?\d+(?:\.\d+)?)",
                },
            ],
        },
        health_rules={
            "default": {
                "health_state": "healthy",
                "recommendation": "continue",
                "reason": "DOS artifacts are ready to inspect.",
            },
        },
        progress_kind="artifacts",
        progress_label="Artifacts Ready",
        progress_unit="file",
        running_phase="dos_postprocess",
        running_phase_label="Building DOS outputs",
        key_metrics=[
            MonitorMetricSpec("run_type", "Run Type"),
            MonitorMetricSpec("artifact_readiness", "Artifacts Ready"),
            MonitorMetricSpec("fermi_energy", "Fermi Energy", unit="eV"),
        ],
        artifacts=[
            MonitorArtifactSpec(kind="main_output", label="Main Output"),
            MonitorArtifactSpec(kind="stdout", label="Stdout"),
            MonitorArtifactSpec(kind="dos_data", label="DOS Data", previewable=True),
            MonitorArtifactSpec(kind="pdos_data", label="PDOS Data", optional=True, previewable=True),
        ],
        supports_live_curves=False,
        supports_step_metrics=False,
    ),
    "cp2k_band_structure": MonitorSchema(
        kind="cp2k_band_structure",
        software="cp2k",
        task_family="band_structure",
        title="CP2K Band Structure",
        priority=80,
        input_matchers={
            "required_sections": ["BAND_STRUCTURE"],
        },
        extraction={
            "artifacts": [
                {"kind": "main_output", "path_patterns": ["*.out"]},
                {"kind": "stdout", "path_patterns": ["*.o*", "*.e*"]},
                {"kind": "band_data", "path_patterns": ["*band*", "*.bs", "*.bands", "*.dat"]},
                {"kind": "band_plot", "path_patterns": ["*band*.png", "*band*.svg", "*band*.pdf"]},
            ],
            "metrics": [
                {
                    "key": "band_gap_ev",
                    "label": "Band Gap",
                    "source": "main_output",
                    "mode": "regex_last",
                    "pattern": r"band gap.*?([+-]?\d+(?:\.\d+)?)",
                },
            ],
        },
        health_rules={
            "default": {
                "health_state": "healthy",
                "recommendation": "continue",
                "reason": "Band-structure artifacts are ready to inspect.",
            },
        },
        progress_kind="artifacts",
        progress_label="Artifacts Ready",
        progress_unit="file",
        running_phase="nscf_band",
        running_phase_label="Building band outputs",
        key_metrics=[
            MonitorMetricSpec("run_type", "Run Type"),
            MonitorMetricSpec("artifact_readiness", "Artifacts Ready"),
            MonitorMetricSpec("band_gap", "Band Gap", unit="eV"),
        ],
        artifacts=[
            MonitorArtifactSpec(kind="main_output", label="Main Output"),
            MonitorArtifactSpec(kind="stdout", label="Stdout"),
            MonitorArtifactSpec(kind="band_data", label="Band Data", previewable=True),
            MonitorArtifactSpec(kind="band_plot", label="Band Plot", optional=True, previewable=True),
        ],
        supports_live_curves=False,
        supports_step_metrics=False,
    ),
    "cp2k_vibrational_analysis": MonitorSchema(
        kind="cp2k_vibrational_analysis",
        software="cp2k",
        task_family="vibrational_analysis",
        title="CP2K Vibrational Analysis",
        priority=75,
        input_matchers={
            "run_types": ["VIBRATIONAL_ANALYSIS"],
        },
        extraction={
            "artifacts": [
                {"kind": "main_output", "path_patterns": ["*.out"]},
                {"kind": "stdout", "path_patterns": ["*.o*", "*.e*"]},
                {"kind": "eig_data", "path_patterns": ["*.eig"]},
                {"kind": "molden_vib", "path_patterns": ["*.molden"]},
                {"kind": "hessian_data", "path_patterns": ["*.hessian", "*.Hessian"]},
            ],
            "metrics": [],
        },
        health_rules={
            "default": {
                "health_state": "healthy",
                "recommendation": "continue",
                "reason": "Vibrational-analysis outputs are progressing normally.",
            },
        },
        progress_kind="steps",
        progress_label="Displacement Progress",
        progress_unit="disp",
        running_phase="finite_difference",
        running_phase_label="Sampling displaced single points",
        key_metrics=[
            MonitorMetricSpec("run_type", "Run Type"),
            MonitorMetricSpec("artifact_readiness", "Artifacts Ready"),
            MonitorMetricSpec("scf_iteration", "SCF Iteration"),
            MonitorMetricSpec("imaginary_mode_count", "Imaginary Modes"),
            MonitorMetricSpec("zero_point_energy_kj_mol", "ZPE", unit="kJ/mol"),
        ],
        artifacts=[
            MonitorArtifactSpec(kind="main_output", label="Main Output"),
            MonitorArtifactSpec(kind="stdout", label="Stdout"),
            MonitorArtifactSpec(kind="eig_data", label="Cartesian Eigs", previewable=True),
            MonitorArtifactSpec(kind="molden_vib", label="Molden Vib", optional=True, previewable=True),
            MonitorArtifactSpec(kind="hessian_data", label="Hessian", optional=True),
        ],
        supports_live_curves=False,
        supports_step_metrics=False,
    ),
}


def monitor_schema(kind: str | None) -> MonitorSchema:
    key = str(kind or "").strip().lower()
    return _monitor_schema_registry().get(key, ("built_in", _GENERIC_SCHEMA))[1]


def monitor_schemas(*, software: str | None = None) -> list[MonitorSchema]:
    items = [item[1] for item in _monitor_schema_registry().values()]
    if software:
        return [item for item in items if item.software == software]
    return items


def monitor_schema_records(*, software: str | None = None) -> list[dict[str, Any]]:
    records = [
        _schema_payload(schema, target_name="", source=source, editable=True)
        for source, schema in _monitor_schema_registry().values()
    ]
    if software:
        return [item for item in records if item["software"] == software]
    return records


def upsert_monitor_schema(payload: dict[str, Any], *, path: Path | None = None) -> MonitorSchema:
    schema = _schema_from_payload(payload)
    overrides = load_monitor_schema_overrides(path=path)
    overrides[schema.kind] = schema
    save_monitor_schema_overrides(overrides, path=path)
    return schema


def delete_monitor_schema(kind: str, *, path: Path | None = None) -> None:
    normalized = _normalize_kind(kind)
    if not normalized:
        raise ValueError("Schema kind is required")
    overrides = load_monitor_schema_overrides(path=path)
    if normalized in overrides:
        del overrides[normalized]
        save_monitor_schema_overrides(overrides, path=path)


def load_monitor_schema_overrides(*, path: Path | None = None) -> dict[str, MonitorSchema]:
    source = path or default_monitor_schemas_path()
    if not source.exists():
        return {}
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    items = payload.get("schemas", payload) if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        return {}
    overrides: dict[str, MonitorSchema] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        schema = _schema_from_payload(item)
        overrides[schema.kind] = schema
    return overrides


def save_monitor_schema_overrides(overrides: dict[str, MonitorSchema], *, path: Path | None = None) -> None:
    destination = path or default_monitor_schemas_path()
    ensure_parent(destination)
    payload = {
        "schemas": [_schema_payload(schema, target_name="", source="user", editable=True) for schema in sorted(overrides.values(), key=lambda item: item.kind)]
    }
    destination.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def monitor_library_payload(
    targets: list[Target],
    *,
    selected_target_name: str,
) -> dict[str, Any]:
    visible_targets = sorted((target for target in targets if target.kind == "hpc"), key=lambda item: item.name)
    target_cards: list[dict[str, Any]] = []
    current_registered: list[dict[str, Any]] = []
    current_missing: list[dict[str, Any]] = []
    current_software_coverage: list[dict[str, Any]] = []
    registered_total = sum(1 for key in _monitor_schema_registry().keys() if key != "generic")
    targets_with_registered = 0
    missing_total = 0

    for target in visible_targets:
        coverage = target_monitor_coverage(target)
        if coverage["registered_count"] > 0:
            targets_with_registered += 1
        missing_total += coverage["missing_count"]
        target_cards.append(
            {
                "target": target.name,
                "scheduler": target.scheduler,
                "registered_count": coverage["registered_count"],
                "missing_count": coverage["missing_count"],
                "registered_softwares": [item["software"] for item in coverage["software_coverage"] if item["registered_schemas"]],
                "missing_softwares": [item["software"] for item in coverage["software_coverage"] if not item["registered_schemas"]],
            }
        )
        if target.name == selected_target_name:
            current_registered = coverage["registered"]
            current_missing = coverage["missing"]
            current_software_coverage = coverage["software_coverage"]

    return {
        "summary": {
            "registered_schemas": registered_total,
            "targets_with_registered": targets_with_registered,
            "missing_candidates": missing_total,
            "hpc_targets": len(visible_targets),
        },
        "targets": target_cards,
        "current_target": {
            "target": selected_target_name,
            "registered_count": len(current_registered),
            "missing_count": len(current_missing),
            "registered": current_registered,
            "missing": current_missing,
            "software_coverage": current_software_coverage,
        },
    }


def target_monitor_coverage(target: Target) -> dict[str, Any]:
    profiles = [name for name in target.resolved_task_profiles() if name != "default"]
    software_coverage: list[dict[str, Any]] = []
    registered: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    records = monitor_schema_records()

    for software in sorted(set(profiles)):
        schemas = [{**item, "target": target.name} for item in records if item["software"] == software]
        software_coverage.append(
            {
                "software": software,
                "registered_schemas": [item["kind"] for item in schemas],
                "registered_count": len(schemas),
            }
        )
        registered.extend(schemas)
        if not schemas:
            missing.append(
                {
                    "software": software,
                    "reason": f"Task profile {software} exists on {target.name}, but no monitor schema is registered yet.",
                }
            )

    registered.sort(key=lambda item: (item["software"], item["task_family"], item["kind"]))
    return {
        "registered_count": len(registered),
        "missing_count": len(missing),
        "registered": registered,
        "missing": missing,
        "software_coverage": software_coverage,
    }


def _schema_payload(schema: MonitorSchema, target_name: str, *, source: str = "built_in", editable: bool = True) -> dict[str, Any]:
    return {
        "kind": schema.kind,
        "title": schema.title,
        "software": schema.software,
        "target": target_name,
        "source": source,
        "editable": editable,
        "task_family": schema.task_family,
        "priority": schema.priority,
        "input_matchers": schema.input_matchers,
        "extraction": schema.extraction,
        "health_rules": schema.health_rules,
        "progress_kind": schema.progress_kind,
        "progress_label": schema.progress_label,
        "progress_unit": schema.progress_unit,
        "running_phase": schema.running_phase,
        "running_phase_label": schema.running_phase_label,
        "supports_live_curves": schema.supports_live_curves,
        "supports_step_metrics": schema.supports_step_metrics,
        "key_metrics": [
            {"key": item.key, "label": item.label, "unit": item.unit}
            for item in schema.key_metrics
        ],
        "artifacts": [
            {
                "kind": item.kind,
                "label": item.label,
                "optional": item.optional,
                "previewable": item.previewable,
            }
            for item in schema.artifacts
        ],
    }


def _monitor_schema_registry(*, path: Path | None = None) -> dict[str, tuple[str, MonitorSchema]]:
    registry = {key: ("built_in", value) for key, value in _BUILTIN_MONITOR_SCHEMAS.items()}
    for key, value in load_monitor_schema_overrides(path=path).items():
        registry[key] = ("user", value)
    return registry


def _schema_from_payload(payload: dict[str, Any]) -> MonitorSchema:
    kind = _normalize_kind(payload.get("kind"))
    if not kind:
        raise ValueError("Schema kind is required")
    software = str(payload.get("software") or "").strip().lower()
    if not software:
        raise ValueError("Schema software is required")
    task_family = str(payload.get("task_family") or "generic").strip() or "generic"
    title = str(payload.get("title") or kind).strip() or kind
    priority = int(payload.get("priority", 0) or 0)
    input_matchers = dict(payload.get("input_matchers") or {})
    extraction = dict(payload.get("extraction") or {})
    health_rules = dict(payload.get("health_rules") or {})
    progress_kind = str(payload.get("progress_kind") or "none").strip() or "none"
    progress_label = str(payload.get("progress_label") or "Progress").strip() or "Progress"
    progress_unit = str(payload.get("progress_unit") or "").strip() or None
    running_phase = str(payload.get("running_phase") or "running").strip() or "running"
    running_phase_label = str(payload.get("running_phase_label") or running_phase.replace("_", " ").title()).strip()
    key_metrics = [
        MonitorMetricSpec(
            key=_normalize_kind(item.get("key")) or f"metric_{index + 1}",
            label=str(item.get("label") or item.get("key") or f"Metric {index + 1}").strip(),
            unit=(str(item.get("unit") or "").strip() or None),
        )
        for index, item in enumerate(payload.get("key_metrics", []))
        if isinstance(item, dict)
    ]
    artifacts = [
        MonitorArtifactSpec(
            kind=_normalize_kind(item.get("kind")) or f"artifact_{index + 1}",
            label=str(item.get("label") or item.get("kind") or f"Artifact {index + 1}").strip(),
            optional=bool(item.get("optional", False)),
            previewable=bool(item.get("previewable", False)),
        )
        for index, item in enumerate(payload.get("artifacts", []))
        if isinstance(item, dict)
    ]
    return MonitorSchema(
        kind=kind,
        software=software,
        task_family=task_family,
        title=title,
        priority=priority,
        input_matchers=input_matchers,
        extraction=extraction,
        health_rules=health_rules,
        progress_kind=progress_kind,
        progress_label=progress_label,
        progress_unit=progress_unit,
        running_phase=running_phase,
        running_phase_label=running_phase_label,
        key_metrics=key_metrics,
        artifacts=artifacts,
        supports_live_curves=bool(payload.get("supports_live_curves", False)),
        supports_step_metrics=bool(payload.get("supports_step_metrics", False)),
    )


def _normalize_kind(value: Any) -> str:
    text = re.sub(r"[^a-z0-9_]+", "_", str(value or "").strip().lower())
    text = re.sub(r"_+", "_", text).strip("_")
    return text


def detect_cp2k_monitor_context(text: str) -> dict[str, Any]:
    target_steps: int | None = None
    temperature_target_k: float | None = None
    pressure_target_bar: float | None = None
    timestep_fs: float | None = None
    thermo_timecon_fs: float | None = None
    baro_timecon_fs: float | None = None
    max_scf: int | None = None
    atom_count = 0
    explicit_ensemble: str | None = None
    thermostat_hint = False
    barostat_hint = False
    is_aimd = False
    run_type = ""
    section_stack: list[str] = []
    sections_seen: set[str] = set()

    for raw_line in text.splitlines():
        line = re.split(r"[!#]", raw_line, 1)[0].strip()
        if not line:
            continue
        upper = line.upper()
        if upper.startswith("&END"):
            parts = upper.split()
            end_section = parts[1] if len(parts) > 1 else ""
            if section_stack:
                if end_section and end_section in section_stack:
                    while section_stack:
                        item = section_stack.pop()
                        if item == end_section:
                            break
                else:
                    section_stack.pop()
            continue
        if upper.startswith("&"):
            section = upper[1:].split()[0]
            section_stack.append(section)
            sections_seen.add(section)
            if section == "MD" and "MOTION" in section_stack:
                is_aimd = True
            if "MD" in section_stack:
                if section in {"THERMOSTAT", "TEMP_CONTROL"}:
                    thermostat_hint = True
                if section in {"BAROSTAT", "BAROSTAT_THERMOSTAT", "FLEXIBLE_CELL", "CELL", "CELL_REF"}:
                    barostat_hint = True
            continue
        if "COORD" in section_stack:
            parts = line.split()
            if len(parts) >= 4 and re.match(r"^[A-Za-z][A-Za-z0-9_+-]*$", parts[0]):
                atom_count += 1
            continue
        if upper.startswith("RUN_TYPE") and "GLOBAL" in section_stack:
            run_type = upper.split(None, 1)[1] if " " in upper else ""
        if upper.startswith("MAX_SCF") and "SCF" in section_stack:
            match = re.search(r"\bMAX_SCF\s+([+-]?\d+)", upper)
            if match:
                max_scf = int(match.group(1))
        if upper.startswith("MAX_ITER") and any(section in section_stack for section in {"GEO_OPT", "CELL_OPT"}):
            match = re.search(r"\bMAX_ITER\s+([+-]?\d+)", upper)
            if match:
                target_steps = int(match.group(1))
        in_md = "MOTION" in section_stack and "MD" in section_stack
        if not in_md:
            continue
        is_aimd = True
        if upper.startswith("STEPS"):
            match = re.search(r"\bSTEPS\s+([+-]?\d+)", upper)
            if match:
                target_steps = int(match.group(1))
            continue
        if upper.startswith("TEMPERATURE"):
            match = re.search(r"\bTEMPERATURE(?:\s+\[([A-Z]+)\])?\s+([-+]?\d+(?:\.\d+)?(?:[ED][-+]?\d+)?)", upper)
            if match:
                temperature_target_k = _safe_float(match.group(2).replace("D", "E"))
            continue
        if upper.startswith("PRESSURE"):
            match = re.search(r"\bPRESSURE(?:\s+\[([A-Z]+)\])?\s+([-+]?\d+(?:\.\d+)?(?:[ED][-+]?\d+)?)", upper)
            if match:
                value = _safe_float(match.group(2).replace("D", "E"))
                unit = (match.group(1) or "BAR").strip().upper()
                if value is not None:
                    factors = {
                        "BAR": 1.0,
                        "BARS": 1.0,
                        "KBAR": 1000.0,
                        "MBAR": 0.001,
                        "PA": 1.0e-5,
                        "KPA": 0.01,
                        "MPA": 10.0,
                        "GPA": 10000.0,
                        "ATM": 1.01325,
                    }
                    pressure_target_bar = value * factors.get(unit, 1.0)
            continue
        if upper.startswith("TIMESTEP"):
            timestep_fs = _parse_cp2k_timestep_fs(upper)
            continue
        if upper.startswith("TIMECON"):
            match = re.search(r"\bTIMECON(?:\s+\[([A-Z]+)\])?\s+([-+]?\d+(?:\.\d+)?(?:[ED][-+]?\d+)?)", upper)
            if match:
                value = _safe_float(match.group(2).replace("D", "E"))
                unit = (match.group(1) or "FS").strip().upper()
                if value is not None:
                    scale = 1000.0 if unit in {"PS", "PICOSECONDS"} else 1.0
                    converted = value * scale
                    if any(section in section_stack for section in {"CSVR", "NOSE", "THERMOSTAT", "TEMP_CONTROL"}):
                        thermo_timecon_fs = converted
                    elif any(section in section_stack for section in {"BAROSTAT", "BAROSTAT_THERMOSTAT"}):
                        baro_timecon_fs = converted
            continue
        if upper.startswith("ENSEMBLE"):
            explicit_ensemble = upper.split(None, 1)[1] if " " in upper else ""
        if "THERMOSTAT" in upper or upper.startswith("TEMP_CONTROL"):
            thermostat_hint = True
        if upper.startswith("PRESSURE") or "BAROSTAT" in upper or "FLEXIBLE_CELL" in upper:
            barostat_hint = True

    ensemble = "unknown"
    explicit = explicit_ensemble or ""
    if is_aimd:
        if "NPT" in explicit or barostat_hint:
            ensemble = "npt"
        elif "NVT" in explicit or thermostat_hint:
            ensemble = "nvt"
        elif "NVE" in explicit or explicit == "" or not thermostat_hint:
            ensemble = "nve"

    run_type = run_type.strip().upper()
    facts = {
        "run_type": run_type,
        "sections": sorted(sections_seen),
        "is_aimd": is_aimd or bool(re.search(r"(?is)&MOTION\b.*&MD\b", text)),
        "target_steps": target_steps,
        "temperature_target_k": temperature_target_k,
        "pressure_target_bar": pressure_target_bar,
        "timestep_fs": timestep_fs,
        "thermo_timecon_fs": thermo_timecon_fs,
        "baro_timecon_fs": baro_timecon_fs,
        "max_scf": max_scf,
        "atom_count": atom_count or None,
        "ensemble": ensemble,
        "raw_text": text,
    }
    schema = _match_task_definition("cp2k", facts) or monitor_schema("cp2k_single_point")

    return {
        "monitor_kind": schema.kind,
        "task_family": schema.task_family,
        "title": schema.title,
        "run_type": facts["run_type"],
        "sections": facts["sections"],
        "is_aimd": facts["is_aimd"],
        "target_steps": target_steps,
        "temperature_target_k": temperature_target_k,
        "pressure_target_bar": pressure_target_bar,
        "timestep_fs": timestep_fs,
        "thermo_timecon_fs": thermo_timecon_fs,
        "baro_timecon_fs": baro_timecon_fs,
        "max_scf": max_scf,
        "atom_count": atom_count or None,
        "ensemble": ensemble,
    }


def preview_task_definition(
    payload: dict[str, Any],
    *,
    sample_input_text: str,
    sample_main_output_text: str = "",
    sample_stdout_text: str = "",
    sample_artifact_names: list[str] | None = None,
    run_status: str = "running",
) -> dict[str, Any]:
    definition = _schema_from_payload(payload)
    facts = _build_cp2k_input_facts(sample_input_text)
    matched = _matches_input_matchers(definition.input_matchers, facts)
    artifact_names = [str(item).strip() for item in (sample_artifact_names or []) if str(item).strip()]
    artifacts = _preview_artifacts(definition, artifact_names)
    text_sources = {
        "main_output": str(sample_main_output_text or ""),
        "stdout": str(sample_stdout_text or ""),
    }
    combined = "\n".join(part for part in [text_sources["main_output"], text_sources["stdout"]] if part)
    if combined:
        text_sources["combined"] = combined
    values = _extract_definition_values(definition, text_sources)
    progress = _extract_definition_progress(definition, text_sources)
    values.update(progress)
    health = evaluate_task_definition_health(
        definition,
        values,
        artifacts,
        has_parseable_output=bool(combined),
        run_status=run_status,
    )
    return {
        "definition": _schema_payload(definition, target_name="", source="preview", editable=True),
        "matched": matched,
        "facts": {
            "run_type": facts.get("run_type"),
            "sections": facts.get("sections"),
            "is_aimd": facts.get("is_aimd"),
        },
        "values": values,
        "artifacts": artifacts,
        "health": health,
    }


def _parse_cp2k_timestep_fs(line: str) -> float | None:
    match = re.search(r"\bTIMESTEP(?:\s+\[([A-Z]+)\])?\s+([-+]?\d+(?:\.\d+)?(?:[ED][-+]?\d+)?)", line)
    if not match:
        return None
    unit = (match.group(1) or "FS").strip().upper()
    value = _safe_float(match.group(2).replace("D", "E"))
    if value is None:
        return None
    factors = {
        "FS": 1.0,
        "FEMTOSECONDS": 1.0,
        "PS": 1000.0,
        "PICOSECONDS": 1000.0,
        "AS": 0.001,
        "ATTOSECONDS": 0.001,
    }
    factor = factors.get(unit)
    if factor is None:
        return None
    return value * factor


def _match_task_definition(software: str, facts: dict[str, Any]) -> MonitorSchema | None:
    candidates = sorted(
        monitor_schemas(software=software),
        key=lambda item: (-int(item.priority or 0), item.kind),
    )
    for item in candidates:
        if _matches_input_matchers(item.input_matchers, facts):
            return item
    return None


def evaluate_task_definition_health(
    definition: MonitorSchema,
    values: dict[str, Any],
    artifacts: list[dict[str, Any]],
    *,
    has_parseable_output: bool,
    run_status: str,
) -> dict[str, Any]:
    ready_count = sum(1 for item in artifacts if item.get("ready") and not item.get("optional"))
    required_items = [item for item in artifacts if not item.get("optional")]
    required_count = len(required_items)
    derived = dict(values)
    derived["has_parseable_output"] = bool(has_parseable_output)
    derived["artifact_ready_count"] = ready_count
    derived["artifact_required_count"] = required_count
    derived["artifact_ready_ratio"] = (ready_count / required_count) if required_count else None
    derived["run_status"] = str(run_status or "").lower()
    for item in artifacts:
        derived[f"artifact_{item.get('kind')}_ready"] = bool(item.get("ready"))
    rules = (definition.health_rules or {}).get("rules", [])
    for rule in rules:
        if not isinstance(rule, dict):
            continue
        if _health_rule_matches(rule.get("when"), derived):
            health_state = str(rule.get("health_state") or "watch")
            recommendation = str(rule.get("recommendation") or "continue_watch")
            reason = str(rule.get("reason") or "Health rule matched.")
            return {
                "health_state": health_state,
                "recommendation": recommendation,
                "reasons": [reason],
                "health_message": _derive_health_message(recommendation, [reason]),
            }
    default = (definition.health_rules or {}).get("default", {})
    if default:
        reason = str(default.get("reason") or "Outputs look normal.")
        recommendation = str(default.get("recommendation") or "continue")
        return {
            "health_state": str(default.get("health_state") or "healthy"),
            "recommendation": recommendation,
            "reasons": [reason],
            "health_message": _derive_health_message(recommendation, [reason]),
        }
    if not has_parseable_output and str(run_status or "").lower() == "running":
        return {
            "health_state": "running",
            "recommendation": None,
            "reasons": [],
            "health_message": "Waiting for parseable task output.",
        }
    scf_warns = _safe_int(derived.get("scf_warning_count_recent"))
    if scf_warns > 0:
        return {
            "health_state": "watch",
            "recommendation": "continue_watch",
            "reasons": [f"{definition.title} output contains SCF convergence warnings."],
            "health_message": _derive_health_message("continue_watch", [f"{definition.title} output contains SCF convergence warnings."]),
        }
    return {
        "health_state": "healthy",
        "recommendation": "continue",
        "reasons": [f"{definition.title} outputs look normal."],
        "health_message": _derive_health_message("continue", [f"{definition.title} outputs look normal."]),
    }


def _matches_input_matchers(matchers: dict[str, Any], facts: dict[str, Any]) -> bool:
    if not matchers:
        return False
    run_type = str(facts.get("run_type") or "").upper()
    sections = {str(item).upper() for item in facts.get("sections", [])}
    raw_text = str(facts.get("raw_text") or "")
    if matchers.get("requires_aimd") is True and not bool(facts.get("is_aimd")):
        return False
    required_sections = {str(item).upper() for item in matchers.get("required_sections", [])}
    if required_sections and not required_sections.issubset(sections):
        return False
    forbidden_sections = {str(item).upper() for item in matchers.get("forbidden_sections", [])}
    if forbidden_sections.intersection(sections):
        return False
    run_types = {str(item).upper() for item in matchers.get("run_types", [])}
    if run_types and run_type not in run_types:
        return False
    regexes = [str(item) for item in matchers.get("input_regexes", []) if str(item).strip()]
    if regexes and not all(re.search(pattern, raw_text, flags=re.IGNORECASE | re.MULTILINE) for pattern in regexes):
        return False
    return True


def _health_rule_matches(condition: Any, values: dict[str, Any]) -> bool:
    if not condition:
        return False
    if isinstance(condition, dict):
        if "all" in condition:
            return all(_health_rule_matches(item, values) for item in condition.get("all", []))
        if "any" in condition:
            return any(_health_rule_matches(item, values) for item in condition.get("any", []))
        key = str(condition.get("metric") or condition.get("field") or condition.get("lhs") or "").strip()
        op = str(condition.get("op") or "==").strip()
        expected = condition.get("value")
        actual = values.get(key)
        return _compare_rule_values(actual, op, expected)
    return False


def _compare_rule_values(actual: Any, op: str, expected: Any) -> bool:
    if op == "exists":
        return actual is not None and actual != "" and actual != []
    if op == "truthy":
        return bool(actual)
    if op == "falsy":
        return not bool(actual)
    left_num = _safe_float(actual)
    right_num = _safe_float(expected)
    if left_num is not None and right_num is not None:
        if op == ">":
            return left_num > right_num
        if op == ">=":
            return left_num >= right_num
        if op == "<":
            return left_num < right_num
        if op == "<=":
            return left_num <= right_num
    if op == "contains":
        return str(expected) in str(actual or "")
    if op == "!=":
        return actual != expected
    return actual == expected


def _extract_definition_values(definition: MonitorSchema, text_sources: dict[str, str]) -> dict[str, Any]:
    values: dict[str, Any] = {}
    for rule in (definition.extraction or {}).get("metrics", []):
        if not isinstance(rule, dict):
            continue
        key = str(rule.get("key") or "").strip()
        if not key:
            continue
        extracted = _extract_text_rule(text_sources, rule)
        if extracted is None:
            continue
        values[key] = extracted
    return values


def _extract_definition_progress(definition: MonitorSchema, text_sources: dict[str, str]) -> dict[str, Any]:
    progress_rule = (definition.extraction or {}).get("progress")
    if not isinstance(progress_rule, dict):
        return {}
    result: dict[str, Any] = {}
    current_value = _extract_text_rule(text_sources, progress_rule, pattern_key="current_pattern")
    total_value = _extract_text_rule(text_sources, progress_rule, pattern_key="total_pattern")
    current_key = str(progress_rule.get("current_key") or "progress_current").strip()
    total_key = str(progress_rule.get("total_key") or "progress_total").strip()
    if current_value is not None:
        result[current_key] = current_value
    if total_value is not None:
        result[total_key] = total_value
    return result


def _preview_artifacts(definition: MonitorSchema, artifact_names: list[str]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    extraction_lookup = {
        str(rule.get("kind") or "").strip(): [str(pattern) for pattern in rule.get("path_patterns", []) if str(pattern).strip()]
        for rule in (definition.extraction or {}).get("artifacts", [])
        if isinstance(rule, dict)
    }
    for spec in definition.artifacts:
        patterns = extraction_lookup.get(spec.kind, [])
        matched = next((name for name in artifact_names if any(re.search(_glob_to_regex(pattern), name, flags=re.IGNORECASE) for pattern in patterns)), None)
        items.append(
            {
                "kind": spec.kind,
                "label": spec.label,
                "optional": spec.optional,
                "previewable": spec.previewable,
                "ready": bool(matched),
                "path": matched,
            }
        )
    return items


def _glob_to_regex(pattern: str) -> str:
    escaped = re.escape(pattern).replace(r"\*", ".*").replace(r"\?", ".")
    return rf"^{escaped}$"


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


def _build_cp2k_input_facts(text: str) -> dict[str, Any]:
    context = detect_cp2k_monitor_context(text)
    return {
        "run_type": context.get("run_type"),
        "sections": context.get("sections", []),
        "is_aimd": context.get("is_aimd"),
        "target_steps": context.get("target_steps"),
        "temperature_target_k": context.get("temperature_target_k"),
        "timestep_fs": context.get("timestep_fs"),
        "ensemble": context.get("ensemble"),
        "raw_text": text,
    }


def _derive_health_message(recommendation: str | None, reasons: list[str]) -> str:
    if not reasons:
        return "No live progress yet."
    if not recommendation:
        return reasons[0]
    return f"{recommendation.replace('_', ' ')} · {reasons[0]}"


def _safe_int(value: Any) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


def _safe_float(value: Any) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result
