from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class TaskApplicability:
    periodicity: str
    gamma_only: bool
    metal_ok: bool
    charged_periodic_ok: bool
    default_spin_assumption: str
    not_suitable_for: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class TaskCatalogEntry:
    task_id: str
    display_name: str
    template: str
    summary: str
    applicability: TaskApplicability


@dataclass(frozen=True)
class ParserDefinition:
    parser_id: str
    kind: str
    description: str
    outputs: list[str] = field(default_factory=list)
    recommended_regex_hints: dict[str, Any] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class DecisionRules:
    schema_version: int
    status_priority: list[str]
    aggregation_logic: list[str]
    implementation_notes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class TaskOutputFileSpec:
    path: str
    required: bool
    glob: bool
    produced_by: str
    parser: str
    purpose: str | None = None


@dataclass(frozen=True)
class TaskOutputs:
    launcher_stdout: str
    files: list[TaskOutputFileSpec]


@dataclass(frozen=True)
class MonitoringMetricSpec:
    metric_id: str
    what: str
    source_files: list[str]
    parser: str
    continue_if: dict[str, Any] = field(default_factory=dict)
    warn_if: dict[str, Any] = field(default_factory=dict)
    stop_if: dict[str, Any] = field(default_factory=dict)
    notes: str | None = None


@dataclass(frozen=True)
class TaskMonitoringSpec:
    poll_interval_seconds: int
    sentinel_files: list[str]
    metrics: list[MonitoringMetricSpec]
    continue_decision: list[str]
    cost_acceptability: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RestartRenderSpec:
    set_top_level_ext_restart: bool = False
    top_level_restart_file_name: str | None = None
    set_dft_wfn_restart_file_name: str | None = None
    set_scf_guess: str | None = None
    notes: str | None = None
    fallback_if_latest_missing: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class TaskRestartSpec:
    resume_level: str
    description: str | None = None
    primary_files: list[str] = field(default_factory=list)
    fallback_files: list[str] = field(default_factory=list)
    how_to_render: RestartRenderSpec = field(default_factory=RestartRenderSpec)
    notes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class TaskFileRoleSpec:
    required: list[str] = field(default_factory=list)
    preferred: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class TaskFileRoles:
    startup_files: TaskFileRoleSpec = field(default_factory=TaskFileRoleSpec)
    continuity_files: TaskFileRoleSpec = field(default_factory=TaskFileRoleSpec)
    analysis_files: TaskFileRoleSpec = field(default_factory=TaskFileRoleSpec)
    diagnostic_files: TaskFileRoleSpec = field(default_factory=TaskFileRoleSpec)


@dataclass(frozen=True)
class PlotSpec:
    plot_id: str
    title: str
    kind: str
    sources: list[str]
    x: Any
    y: Any
    output_png: str
    notes: str | None = None


@dataclass(frozen=True)
class TaskPostAnalysisSpec:
    files_used: list[str]
    derived_tables: list[str]
    plots: list[PlotSpec]
    analysis_notes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class TaskSpec:
    schema_version: int
    task_id: str
    display_name: str
    summary: str
    template: str
    applicability: TaskApplicability
    required_human_confirmation: list[str]
    outputs: TaskOutputs
    monitoring: TaskMonitoringSpec
    restart: TaskRestartSpec
    file_roles: TaskFileRoles
    post_analysis: TaskPostAnalysisSpec
    input_file_settings_that_enable_outputs: list[str]
    source_path: Path


@dataclass(frozen=True)
class Cp2kPack:
    root: Path
    task_catalog: dict[str, TaskCatalogEntry]
    task_specs: dict[str, TaskSpec]
    parser_catalog: dict[str, ParserDefinition]
    decision_rules: DecisionRules
    task_spec_schema: dict[str, Any]

    def list_task_ids(self) -> list[str]:
        return sorted(self.task_specs)


@dataclass(frozen=True)
class RestartRenderOptions:
    scf_guess: str = "RESTART"
    ext_restart_file_name: str | None = None
    wfn_restart_file_name: str | None = None

    def as_template_context(self) -> dict[str, str]:
        ext_restart = ""
        if self.ext_restart_file_name:
            ext_restart = "\n".join(
                [
                    "&EXT_RESTART",
                    f"  RESTART_FILE_NAME {self.ext_restart_file_name}",
                    "&END EXT_RESTART",
                ]
            )
        wfn_restart = ""
        if self.wfn_restart_file_name:
            wfn_restart = f"WFN_RESTART_FILE_NAME {self.wfn_restart_file_name}"
        return {
            "SCF_GUESS": self.scf_guess,
            "EXT_RESTART_BLOCK_OPTIONAL": ext_restart,
            "WFN_RESTART_LINE_OPTIONAL": wfn_restart,
        }


@dataclass
class PreparedStructure:
    cell_block: str | None = None
    coord_block: str | None = None
    kind_blocks: str | None = None
    periodicity: str | None = None
    is_slab: bool = False
    needs_kpoints: bool = False
    is_supercell: bool = False
    band_path_block: str | None = None
    cell_block_with_vacuum: str | None = None
    cell_block_supercell: str | None = None
    coord_block_supercell: str | None = None
    coord_block_or_xyz: str | None = None
    extra_context: dict[str, Any] = field(default_factory=dict)

    def as_template_context(self) -> dict[str, Any]:
        context = {
            "CELL_BLOCK_FROM_CIF": self.cell_block,
            "COORD_BLOCK_FROM_CIF": self.coord_block,
            "KIND_BLOCKS": self.kind_blocks,
            "PERIODICITY": self.periodicity,
            "BAND_PATH_BLOCK": self.band_path_block,
            "CELL_BLOCK_FROM_CIF_WITH_VACUUM": self.cell_block_with_vacuum,
            "CELL_BLOCK_SUPERCELL": self.cell_block_supercell,
            "COORD_BLOCK_SUPERCELL": self.coord_block_supercell,
            "COORD_BLOCK_FROM_CIF_OR_XYZ": self.coord_block_or_xyz or self.coord_block,
        }
        context.update(self.extra_context)
        return {key: value for key, value in context.items() if value is not None}


@dataclass
class RenderContext:
    task_id: str
    structure: PreparedStructure
    parameters: dict[str, Any]
    restart: RestartRenderOptions = field(default_factory=RestartRenderOptions)
    extra_context: dict[str, Any] = field(default_factory=dict)

    def as_template_context(self) -> dict[str, Any]:
        context: dict[str, Any] = {}
        for key, value in self.structure.as_template_context().items():
            context[key] = _normalize_render_value(value)
        for key, value in self.parameters.items():
            context[key] = _normalize_render_value(value)
        for key, value in self.extra_context.items():
            context[key] = _normalize_render_value(value)
        for key, value in self.restart.as_template_context().items():
            context[key] = _normalize_render_value(value)
        return context


def _normalize_render_value(value: Any) -> Any:
    if isinstance(value, bool):
        return "T" if value else "F"
    return value


@dataclass(frozen=True)
class PreparedRunLayout:
    task_id: str
    project: str
    run_dir: Path
    inputs_dir: Path
    submit_dir: Path
    raw_results_dir: Path
    parsed_dir: Path
    figures_dir: Path
    report_dir: Path
    input_file_name: str
    input_file_path: Path
    context_path: Path
    task_spec_snapshot_path: Path
    launcher_script_name: str
    launcher_script_path: Path
    main_output_file_name: str
    main_output_path: Path
    scheduler: str
    target_name: str | None = None


@dataclass(frozen=True)
class MetricEvaluation:
    metric_id: str
    what: str
    parser: str
    status: str
    source_files: list[str]
    values: dict[str, Any] = field(default_factory=dict)
    reasons: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class MonitorReport:
    task_id: str
    status: str
    reasons: list[str]
    metric_results: list[MetricEvaluation]
    files_snapshot: dict[str, Any] = field(default_factory=dict)
    output_files: dict[str, list[str]] = field(default_factory=dict)


@dataclass(frozen=True)
class ResumePlan:
    task_id: str
    resume_level: str
    resume_mode: str
    can_resume: bool
    startup_capability: str = "rerun_fresh"
    stitch_capability: str = "no_stitch"
    analysis_capability: str = "unavailable"
    diagnostic_capability: str = "unavailable"
    file_availability: dict[str, Any] = field(default_factory=dict)
    missing_required_files: dict[str, list[str]] = field(default_factory=dict)
    missing_preferred_files: dict[str, list[str]] = field(default_factory=dict)
    candidate_restart_files: list[str] = field(default_factory=list)
    candidate_restart_points: list[dict[str, Any]] = field(default_factory=list)
    candidate_wfn_files: list[str] = field(default_factory=list)
    candidate_trajectory_files: list[str] = field(default_factory=list)
    selected_restart_file: str | None = None
    selected_resume_step: int | None = None
    selected_wfn_file: str | None = None
    selected_trajectory_file: str | None = None
    notes: list[str] = field(default_factory=list)
    files_used: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class AnalysisBundle:
    task_id: str
    summary_path: Path
    table_paths: dict[str, Path]
    plot_paths: dict[str, Path]
    summary: dict[str, Any] = field(default_factory=dict)
