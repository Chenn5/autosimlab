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
class DerivedProfile:
    material_profile: str
    material_profile_label: str
    system_profile: str
    system_profile_label: str
    periodic: bool
    recommended_periodicity: str
    slab_like: bool
    formula: str
    natoms: int
    periodic_from_cif: str = "unknown"
    interface_like: bool = False
    unique_symbols: list[str] = field(default_factory=list)
    cell_lengths_ang: list[float] = field(default_factory=list)
    reciprocal_lengths_ang_inv: list[float] = field(default_factory=list)
    vacuum_axis: str | None = None
    min_cell_length_ang: float | None = None
    max_cell_length_ang: float | None = None
    large_cell: bool = False
    metallic_risk: bool = False
    f_element_correlated: bool = False
    material_profile_compat: list[str] = field(default_factory=list)
    electronic_risk_profile: dict[str, str] = field(default_factory=dict)
    transition_metal_species: list[str] = field(default_factory=list)
    f_element_species: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    hard_structural_facts: dict[str, Any] = field(default_factory=dict)
    judgements: dict[str, dict[str, Any]] = field(default_factory=dict)
    compat_projection: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "material_profile": self.material_profile,
            "material_profile_label": self.material_profile_label,
            "system_profile": self.system_profile,
            "system_profile_label": self.system_profile_label,
            "periodic": self.periodic,
            "periodic_from_cif": self.periodic_from_cif,
            "recommended_periodicity": self.recommended_periodicity,
            "slab_like": self.slab_like,
            "formula": self.formula,
            "natoms": self.natoms,
            "interface_like": self.interface_like,
            "unique_symbols": list(self.unique_symbols),
            "cell_lengths_ang": list(self.cell_lengths_ang),
            "reciprocal_lengths_ang_inv": list(self.reciprocal_lengths_ang_inv),
            "vacuum_axis": self.vacuum_axis,
            "min_cell_length_ang": self.min_cell_length_ang,
            "max_cell_length_ang": self.max_cell_length_ang,
            "large_cell": self.large_cell,
            "metallic_risk": self.metallic_risk,
            "f_element_correlated": self.f_element_correlated,
            "material_profile_compat": list(self.material_profile_compat),
            "electronic_risk_profile": dict(self.electronic_risk_profile),
            "transition_metal_species": list(self.transition_metal_species),
            "f_element_species": list(self.f_element_species),
            "reasons": list(self.reasons),
            "warnings": list(self.warnings),
            "hard_structural_facts": dict(self.hard_structural_facts),
            "judgements": {str(key): dict(value) for key, value in self.judgements.items()},
            "compat_projection": dict(self.compat_projection),
        }

    def as_summary(self) -> dict[str, Any]:
        return self.as_dict()


@dataclass(frozen=True)
class BuilderAlternative:
    task_blueprint: str
    reason: str

    def as_dict(self) -> dict[str, str]:
        return {
            "task_blueprint": self.task_blueprint,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class BuilderResolution:
    mode: str
    recipe_id: str
    recipe_label: str
    system_profile: str
    task_blueprint: str
    patch_ids: list[str] = field(default_factory=list)
    status: str = "planned"
    status_label: str = "Planned"
    resolved_task_id: str | None = None
    selected_motherboard: str = ""
    effective_motherboard: str = ""
    abstract_contract_family: str = ""
    structural_contract_mode: str = ""
    sampling_contract_mode: str = ""
    electronic_route: str = ""
    support_status: str = "planned_future"
    support_status_label: str = "Planned Future"
    resolution_status: str = "needs_future_task"
    execution_model: str = "direct"
    bridge_task_blueprint: str | None = None
    bridge_task_id: str | None = None
    reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    alternatives: list[BuilderAlternative] = field(default_factory=list)
    inferred_system_profile: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "recipe_id": self.recipe_id,
            "recipe_label": self.recipe_label,
            "system_profile": self.system_profile,
            "task_blueprint": self.task_blueprint,
            "patch_ids": list(self.patch_ids),
            "status": self.status,
            "status_label": self.status_label,
            "resolved_task_id": self.resolved_task_id,
            "concrete_canonical_task_id": self.resolved_task_id,
            "selected_motherboard": self.selected_motherboard,
            "effective_motherboard": self.effective_motherboard,
            "abstract_contract_family": self.abstract_contract_family,
            "structural_contract_mode": self.structural_contract_mode,
            "sampling_contract_mode": self.sampling_contract_mode,
            "electronic_route": self.electronic_route,
            "support_status": self.support_status,
            "support_status_label": self.support_status_label,
            "resolution_status": self.resolution_status,
            "execution_model": self.execution_model,
            "bridge_task_blueprint": self.bridge_task_blueprint,
            "bridge_task_id": self.bridge_task_id,
            "reasons": list(self.reasons),
            "warnings": list(self.warnings),
            "alternatives": [item.as_dict() for item in self.alternatives],
            "inferred_system_profile": self.inferred_system_profile,
        }


@dataclass(frozen=True)
class WorkflowStepPlan:
    task_blueprint: str
    reason: str

    def as_dict(self) -> dict[str, str]:
        return {
            "task_blueprint": self.task_blueprint,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class WorkflowPlan:
    previous_task_blueprint: str
    previous_task_label: str
    current_task_blueprint: str
    current_task_label: str
    downstream_goal: str
    downstream_goal_label: str
    restart_mode: str
    restart_mode_label: str
    inheritance: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    todos: list[str] = field(default_factory=list)
    recommended_patch_ids: list[str] = field(default_factory=list)
    planned_patch_ids: list[str] = field(default_factory=list)
    next_steps: list[WorkflowStepPlan] = field(default_factory=list)
    resume_level: str = ""
    system_profile: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "previous_task_blueprint": self.previous_task_blueprint,
            "previous_task_label": self.previous_task_label,
            "current_task_blueprint": self.current_task_blueprint,
            "current_task_label": self.current_task_label,
            "downstream_goal": self.downstream_goal,
            "downstream_goal_label": self.downstream_goal_label,
            "restart_mode": self.restart_mode,
            "restart_mode_label": self.restart_mode_label,
            "inheritance": list(self.inheritance),
            "reasons": list(self.reasons),
            "warnings": list(self.warnings),
            "todos": list(self.todos),
            "recommended_patch_ids": list(self.recommended_patch_ids),
            "planned_patch_ids": list(self.planned_patch_ids),
            "next_steps": [item.as_dict() for item in self.next_steps],
            "resume_level": self.resume_level,
            "system_profile": self.system_profile,
        }


@dataclass(frozen=True)
class OutputArtifactSpec:
    path: str
    required: bool
    glob: bool
    produced_by: str
    parser: str
    purpose: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "required": self.required,
            "glob": self.glob,
            "produced_by": self.produced_by,
            "parser": self.parser,
            "purpose": self.purpose,
        }


@dataclass(frozen=True)
class OutputFileGroup:
    required: list[str] = field(default_factory=list)
    preferred: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "required": list(self.required),
            "preferred": list(self.preferred),
        }


@dataclass(frozen=True)
class TaskOutputBundle:
    task_id: str
    outputs: list[OutputArtifactSpec] = field(default_factory=list)
    continuity_files: OutputFileGroup = field(default_factory=OutputFileGroup)
    analysis_files: OutputFileGroup = field(default_factory=OutputFileGroup)

    def as_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "outputs": [item.as_dict() for item in self.outputs],
            "continuity_files": self.continuity_files.as_dict(),
            "analysis_files": self.analysis_files.as_dict(),
        }


@dataclass(frozen=True)
class HandoffBundle:
    restart_mode: str | None = None
    inheritance: list[str] = field(default_factory=list)
    required_from_current_step: list[str] = field(default_factory=list)
    preferred_from_current_step: list[str] = field(default_factory=list)
    recommended_current_task_bundle: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "restart_mode": self.restart_mode,
            "inheritance": list(self.inheritance),
            "required_from_current_step": list(self.required_from_current_step),
            "preferred_from_current_step": list(self.preferred_from_current_step),
            "recommended_current_task_bundle": self.recommended_current_task_bundle,
        }


@dataclass(frozen=True)
class ExpectedOutput:
    kind: str
    artifact: str
    reason: str

    def as_dict(self) -> dict[str, str]:
        return {
            "kind": self.kind,
            "artifact": self.artifact,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class BundleRequirement:
    code: str
    kind: str
    message: str
    parameter: str | None = None
    requested_value: Any | None = None
    blocking: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "kind": self.kind,
            "message": self.message,
            "parameter": self.parameter,
            "requested_value": self.requested_value,
            "blocking": self.blocking,
        }


@dataclass(frozen=True)
class PrintBundlePlan:
    bundle_id: str
    label: str
    settings: list[str] = field(default_factory=list)
    files: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    requirements: list[BundleRequirement] = field(default_factory=list)
    apply_now: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "bundle_id": self.bundle_id,
            "label": self.label,
            "settings": list(self.settings),
            "files": list(self.files),
            "reasons": list(self.reasons),
            "requirements": [item.as_dict() for item in self.requirements],
            "apply_now": self.apply_now,
        }


@dataclass(frozen=True)
class OutputBundles:
    current_task: TaskOutputBundle
    handoff: HandoffBundle
    next_task_expected_outputs: list[ExpectedOutput] = field(default_factory=list)
    required_print_bundle: PrintBundlePlan = field(
        default_factory=lambda: PrintBundlePlan(bundle_id="required", label="Required print bundle")
    )
    continuation_print_bundle: PrintBundlePlan = field(
        default_factory=lambda: PrintBundlePlan(bundle_id="continuation", label="Continuation print bundle")
    )
    analysis_print_bundle: PrintBundlePlan = field(
        default_factory=lambda: PrintBundlePlan(bundle_id="analysis", label="Analysis print bundle")
    )

    def as_dict(self) -> dict[str, Any]:
        return {
            "current_task": self.current_task.as_dict(),
            "handoff": self.handoff.as_dict(),
            "next_task_expected_outputs": [item.as_dict() for item in self.next_task_expected_outputs],
            "required_print_bundle": self.required_print_bundle.as_dict(),
            "continuation_print_bundle": self.continuation_print_bundle.as_dict(),
            "analysis_print_bundle": self.analysis_print_bundle.as_dict(),
        }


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
    scf_guess: str = ""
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
        context = {
            "EXT_RESTART_BLOCK_OPTIONAL": ext_restart,
            "WFN_RESTART_LINE_OPTIONAL": wfn_restart,
        }
        if str(self.scf_guess or "").strip():
            context["SCF_GUESS"] = self.scf_guess
        return context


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
