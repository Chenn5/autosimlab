from __future__ import annotations

import re
from typing import Any

from .models import MonitorArtifactSpec, MonitorMetricSpec, MonitorSchema, Target


MONITOR_SCHEMA_VERSION = 1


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

_MONITOR_SCHEMAS: dict[str, MonitorSchema] = {
    "generic": _GENERIC_SCHEMA,
    "cp2k_aimd": MonitorSchema(
        kind="cp2k_aimd",
        software="cp2k",
        task_family="aimd",
        title="CP2K AIMD",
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
        supports_live_curves=False,
        supports_step_metrics=False,
    ),
    "cp2k_single_point": MonitorSchema(
        kind="cp2k_single_point",
        software="cp2k",
        task_family="single_point",
        title="CP2K Single Point",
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
        supports_live_curves=False,
        supports_step_metrics=False,
    ),
    "cp2k_dos": MonitorSchema(
        kind="cp2k_dos",
        software="cp2k",
        task_family="dos",
        title="CP2K DOS",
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
}


def monitor_schema(kind: str | None) -> MonitorSchema:
    key = str(kind or "").strip().lower()
    return _MONITOR_SCHEMAS.get(key, _GENERIC_SCHEMA)


def monitor_schemas(*, software: str | None = None) -> list[MonitorSchema]:
    items = list(_MONITOR_SCHEMAS.values())
    if software:
        return [item for item in items if item.software == software]
    return items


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
    registered_total = len(_MONITOR_SCHEMAS) - 1  # exclude generic fallback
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

    for software in sorted(set(profiles)):
        schemas = [_schema_payload(item, target.name) for item in monitor_schemas(software=software)]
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


def _schema_payload(schema: MonitorSchema, target_name: str) -> dict[str, Any]:
    return {
        "kind": schema.kind,
        "title": schema.title,
        "software": schema.software,
        "target": target_name,
        "task_family": schema.task_family,
        "progress_kind": schema.progress_kind,
        "progress_label": schema.progress_label,
        "progress_unit": schema.progress_unit,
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


def detect_cp2k_monitor_context(text: str) -> dict[str, Any]:
    target_steps: int | None = None
    temperature_target_k: float | None = None
    timestep_fs: float | None = None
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
        if upper.startswith("RUN_TYPE") and "GLOBAL" in section_stack:
            run_type = upper.split(None, 1)[1] if " " in upper else ""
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
            match = re.search(r"\bTEMPERATURE\s+([-+]?\d+(?:\.\d+)?(?:[ED][-+]?\d+)?)", upper)
            if match:
                temperature_target_k = _safe_float(match.group(1).replace("D", "E"))
            continue
        if upper.startswith("TIMESTEP"):
            timestep_fs = _parse_cp2k_timestep_fs(upper)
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
    is_band = "BAND_STRUCTURE" in sections_seen or "BANDS" in run_type or run_type in {"BAND", "BAND_STRUCTURE"}
    is_dos = any(section in sections_seen for section in {"DOS", "PDOS", "LDOS"})
    is_geoopt = run_type in {"GEO_OPT", "CELL_OPT"} or any(section in sections_seen for section in {"GEO_OPT", "CELL_OPT"})

    if is_aimd:
        schema = monitor_schema("cp2k_aimd")
    elif is_band:
        schema = monitor_schema("cp2k_band_structure")
    elif is_dos:
        schema = monitor_schema("cp2k_dos")
    elif is_geoopt:
        schema = monitor_schema("cp2k_geometry_optimization")
    else:
        schema = monitor_schema("cp2k_single_point")

    return {
        "monitor_kind": schema.kind,
        "task_family": schema.task_family,
        "title": schema.title,
        "run_type": run_type,
        "sections": sorted(sections_seen),
        "is_aimd": is_aimd or bool(re.search(r"(?is)&MOTION\b.*&MD\b", text)),
        "target_steps": target_steps,
        "temperature_target_k": temperature_target_k,
        "timestep_fs": timestep_fs,
        "ensemble": ensemble,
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


def _safe_float(value: Any) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result
