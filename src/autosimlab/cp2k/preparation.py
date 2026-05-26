from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

import yaml

from ..job_templates import render_generated_script
from .context import default_poisson_solver_for_periodicity
from .launcher import render_pack_string
from .models import (
    BundleRequirement,
    BuilderAlternative,
    BuilderResolution,
    DerivedProfile,
    ExpectedOutput,
    HandoffBundle,
    OutputArtifactSpec,
    OutputBundles,
    OutputFileGroup,
    PreparedStructure,
    PrintBundlePlan,
    TaskOutputBundle,
    WorkflowPlan,
    WorkflowStepPlan,
)
from .policy import Cp2kPolicyService, PolicyInput, build_route_decision
from .rendering import Cp2kRenderService
from .repository import Cp2kTaskRepository


@dataclass(frozen=True)
class Cp2kTaskPreview:
    task_id: str
    task_selection: dict[str, Any]
    project: str
    job_name: str
    queue: str
    ppn: int
    walltime: str | None
    context_text: str
    rendered_input: str
    script_name: str
    script_content: str
    parameter_values: dict[str, Any]
    warnings: list[str]
    structure_summary: dict[str, Any]
    periodicity_recommendation: dict[str, Any]
    material_profile: dict[str, Any]
    precision_policy: dict[str, Any]
    task_advice: dict[str, Any]
    required_confirmation: list[str]
    applicability: dict[str, Any]
    parameter_references: list[dict[str, str]]
    assembly: dict[str, Any] = field(default_factory=dict)
    parameter_provenance: dict[str, str] = field(default_factory=dict)
    derived_profile_summary: dict[str, Any] = field(default_factory=dict)
    workflow_plan: dict[str, Any] = field(default_factory=dict)
    output_bundles: dict[str, Any] = field(default_factory=dict)
    recommended_params_summary: dict[str, Any] = field(default_factory=dict)
    policy_output: dict[str, Any] = field(default_factory=dict)
    route_decision: dict[str, Any] = field(default_factory=dict)


class Cp2kTaskPreparationService:
    def __init__(self, repository: Cp2kTaskRepository) -> None:
        self.repository = repository
        self.renderer = Cp2kRenderService(repository)
        self.policy = Cp2kPolicyService(repository)

    def _build_policy_input(
        self,
        *,
        task_id: str,
        project: str,
        prepared_structure: PreparedStructure | None,
        derived_profile: DerivedProfile | dict[str, Any] | None,
        material_profile: dict[str, Any],
        motherboard: str,
        task_blueprint: str,
        abstract_contract_family: str,
        workflow_plan: Mapping[str, Any],
        structure_summary: Mapping[str, Any],
        parameter_overrides: Mapping[str, Any] | None,
        override_sources: Mapping[str, str] | None,
        patch_ids: list[str] | None,
    ) -> PolicyInput:
        return PolicyInput(
            task_id=task_id,
            project=project,
            prepared_structure=prepared_structure,
            derived_profile=derived_profile,
            material_profile=dict(material_profile),
            motherboard=motherboard,
            task_blueprint=task_blueprint,
            abstract_contract_family=abstract_contract_family,
            workflow_plan=dict(workflow_plan),
            structure_summary=dict(structure_summary),
            parameter_overrides=dict(parameter_overrides or {}),
            override_sources=dict(override_sources or {}),
            patch_ids=list(patch_ids or []),
        )

    def _resolve_policy_output(
        self,
        *,
        policy_input: PolicyInput,
        parameters: Mapping[str, Any],
        recommended_params_summary: Mapping[str, Any],
        parameter_provenance: Mapping[str, str],
        warnings: list[str],
    ) -> dict[str, Any]:
        return self.policy.resolve(
            policy_input,
            legacy_payload={
                "parameters": dict(parameters),
                "render_payload": dict(parameters),
                "recommended_params_summary": dict(recommended_params_summary),
                "parameter_provenance": dict(parameter_provenance),
                "warnings": list(warnings),
            },
        ).as_dict()

    def _route_policy_input(
        self,
        *,
        task_id: str,
        project: str,
        derived_profile: DerivedProfile | dict[str, Any] | None,
        material_profile: Mapping[str, Any],
        motherboard: str,
        task_blueprint: str,
        structure_summary: Mapping[str, Any] | None = None,
    ) -> PolicyInput:
        return self._build_policy_input(
            task_id=task_id,
            project=project,
            prepared_structure=None,
            derived_profile=derived_profile,
            material_profile=dict(material_profile),
            motherboard=motherboard,
            task_blueprint=task_blueprint,
            abstract_contract_family=_abstract_contract_family_for_blueprint(task_blueprint),
            workflow_plan={},
            structure_summary=dict(structure_summary or {}),
            parameter_overrides={},
            override_sources={},
            patch_ids=[],
        )

    def builder_catalog(self) -> dict[str, Any]:
        raw = _load_builder_catalog(self.repository.root)
        system_profiles = [
            {
                **dict(item),
                "motherboard_id": _SYSTEM_PROFILE_TO_MOTHERBOARD.get(str(item.get("id") or ""), ""),
            }
            for item in raw.get("system_profiles") or []
            if isinstance(item, dict)
        ]
        task_blueprints = [
            {
                **dict(item),
                **_TASK_BLUEPRINT_REGISTRY.get(str(item.get("id") or ""), {}),
            }
            for item in raw.get("task_blueprints") or []
            if isinstance(item, dict)
        ]
        return {
            "schema_version": raw.get("schema_version", 1),
            "system_profiles": system_profiles,
            "motherboards": [
                {"id": key, "label": value}
                for key, value in _MOTHERBOARD_LABELS.items()
            ],
            "task_blueprints": task_blueprints,
            "task_blueprint_registry": [
                {"id": key, **value}
                for key, value in _TASK_BLUEPRINT_REGISTRY.items()
            ],
            "patches": list(raw.get("patches") or []),
            "recipes": list(raw.get("recipes") or []),
            "matrix": dict(raw.get("matrix") or {}),
            "status_labels": dict(_BUILDER_STATUS_LABELS),
            "support_status_labels": dict(_SUPPORT_STATUS_LABELS),
            "abstract_contract_families": [
                {"id": key, "label": value}
                for key, value in _ABSTRACT_CONTRACT_FAMILY_LABELS.items()
            ],
            "downstream_goals": [
                {"id": key, "label": value}
                for key, value in _DOWNSTREAM_GOAL_LABELS.items()
            ],
        }

    def preview_from_builder(
        self,
        *,
        cif_path: str | Path,
        target_name: str,
        queue: str,
        ppn: int,
        walltime: str | None,
        project_name: str | None = None,
        job_name: str | None = None,
        material_profile_override: str | None = None,
        task_intent_override: str | None = None,
        parameter_overrides: dict[str, Any] | None = None,
        system_profile: str | None = None,
        task_blueprint: str | None = None,
        patch_ids: list[str] | None = None,
        recipe_id: str | None = None,
        previous_task_blueprint: str | None = None,
        downstream_goal: str | None = None,
    ) -> Cp2kTaskPreview:
        upload = _load_uploaded_structure(cif_path)
        derived_profile = _derive_structure_profile(upload)
        inferred_material_profile = _resolve_material_profile(
            upload,
            task_id="",
            override=material_profile_override,
            structure_summary={},
            derived_profile=derived_profile,
        )
        inferred_system = _infer_builder_system_profile(upload, material_profile=inferred_material_profile["profile"])
        assembly = resolve_builder_selection(
            _load_builder_catalog(self.repository.root),
            requested_system_profile=system_profile,
            requested_task_blueprint=task_blueprint,
            requested_patch_ids=patch_ids or [],
            recipe_id=recipe_id,
            inferred_system_profile=inferred_system,
            task_intent=task_intent_override,
            material_profile=inferred_material_profile["profile"],
            upload=upload,
        )
        resolved_task_id = str(assembly.resolved_task_id or "").strip()
        if not resolved_task_id:
            status = str(assembly.status_label or assembly.status or "Unsupported")
            reason = " ".join(str(item) for item in assembly.reasons).strip()
            detail = f" ({reason})" if reason else ""
            raise RuntimeError(f"Builder combination is {status.lower()} and cannot be previewed right now{detail}.")

        patch_overrides, patch_warnings, patch_provenance = _builder_patch_overrides(
            patch_ids=list(assembly.patch_ids),
            system_profile=assembly.system_profile,
            task_blueprint=assembly.task_blueprint,
            resolved_task_id=resolved_task_id,
            upload=upload,
        )
        combined_overrides = dict(patch_overrides)
        parameter_provenance = dict(patch_provenance)
        for key, value in (parameter_overrides or {}).items():
            combined_overrides[str(key)] = value
            parameter_provenance[str(key).upper()] = "manual"

        preview = self.preview_from_cif(
            resolved_task_id,
            cif_path=cif_path,
            target_name=target_name,
            queue=queue,
            ppn=ppn,
            walltime=walltime,
            project_name=project_name,
            job_name=job_name,
            material_profile_override=material_profile_override,
            task_intent_override=None,
            parameter_overrides=combined_overrides,
            parameter_override_sources={
                **{str(key).upper(): str(value) for key, value in patch_provenance.items()},
                **{str(key).upper(): "user_form_overrides:user.override" for key in (parameter_overrides or {})},
            },
            previous_task_blueprint=previous_task_blueprint,
            downstream_goal=downstream_goal,
        )
        assembly_payload = assembly.as_dict()
        merged_parameter_provenance = {
            key: value
            for key, value in {**preview.parameter_provenance, **parameter_provenance}.items()
            if key in preview.parameter_values or key in _INTERNAL_PARAMETER_OVERRIDE_KINDS or key in preview.parameter_provenance
        }
        merged_summary = _merge_external_provenance_into_summary(
            preview.recommended_params_summary,
            {
                key: value
                for key, value in parameter_provenance.items()
                if key in preview.parameter_values or key in _INTERNAL_PARAMETER_OVERRIDE_KINDS
            },
        )
        builder_policy_input = self._build_policy_input(
            task_id=preview.task_id,
            project=preview.project,
            prepared_structure=None,
            derived_profile=derived_profile,
            material_profile=preview.material_profile,
            motherboard=str(assembly_payload.get("effective_motherboard") or assembly.effective_motherboard or ""),
            task_blueprint=str(assembly_payload.get("task_blueprint") or assembly.task_blueprint or ""),
            abstract_contract_family=str(assembly_payload.get("abstract_contract_family") or assembly.abstract_contract_family or ""),
            workflow_plan=preview.workflow_plan,
            structure_summary=preview.structure_summary,
            parameter_overrides=combined_overrides,
            override_sources={
                **{str(key).upper(): str(value) for key, value in patch_provenance.items()},
                **{str(key).upper(): "user_form_overrides:user.override" for key in (parameter_overrides or {})},
            },
            patch_ids=list(assembly.patch_ids),
        )
        merged_policy_output = self._resolve_policy_output(
            policy_input=builder_policy_input,
            parameters=preview.policy_output.get("parameters") or preview.parameter_values,
            recommended_params_summary=merged_summary,
            parameter_provenance=merged_parameter_provenance,
            warnings=list(preview.warnings) + patch_warnings + list(assembly.warnings),
        )
        merged_summary = dict(merged_policy_output.get("legacy_summary") or merged_summary)
        return replace(
            preview,
            warnings=list(preview.warnings) + patch_warnings + list(assembly.warnings),
            assembly=assembly_payload,
            parameter_provenance=merged_parameter_provenance,
            derived_profile_summary=derived_profile.as_summary(),
            recommended_params_summary=merged_summary,
            policy_output=merged_policy_output,
            route_decision=dict(merged_policy_output.get("route_decision") or preview.route_decision),
        )

    def preview_from_cif(
        self,
        task_id: str | None,
        *,
        cif_path: str | Path,
        target_name: str,
        queue: str,
        ppn: int,
        walltime: str | None,
        project_name: str | None = None,
        job_name: str | None = None,
        material_profile_override: str | None = None,
        task_intent_override: str | None = None,
        parameter_overrides: dict[str, Any] | None = None,
        parameter_override_sources: dict[str, str] | None = None,
        previous_task_blueprint: str | None = None,
        downstream_goal: str | None = None,
    ) -> Cp2kTaskPreview:
        raw_task_id = str(task_id or "").strip()
        upload = _load_uploaded_structure(cif_path)
        derived_profile = _derive_structure_profile(upload)
        material_profile = _resolve_material_profile(
            upload,
            task_id="",
            override=material_profile_override,
            structure_summary={},
            derived_profile=derived_profile,
        )
        route_task_blueprint = _preview_task_blueprint_for_route(
            requested_task_id=raw_task_id,
            task_intent=task_intent_override,
        )
        initial_route_project = _sanitize_project_name(
            project_name or Path(cif_path).stem or route_task_blueprint,
            default=route_task_blueprint or "cp2k",
        )
        initial_route_decision = build_route_decision(
            self._route_policy_input(
                task_id=raw_task_id if raw_task_id not in {"auto", "__auto__"} else "",
                project=initial_route_project,
                derived_profile=derived_profile,
                material_profile=material_profile,
                motherboard=_motherboard_for_derived_profile(derived_profile),
                task_blueprint=route_task_blueprint,
            )
        )
        task_selection = _resolve_task_selection(
            self.repository,
            upload,
            requested_task_id=raw_task_id,
            material_profile=material_profile["profile"],
            task_intent=task_intent_override,
            route_decision=initial_route_decision,
        )
        selected_task_id = str(task_selection["task_id"])
        task_spec = self.repository.get_task_spec(selected_task_id)
        project = _sanitize_project_name(project_name or Path(cif_path).stem or selected_task_id, default=selected_task_id)
        prepared, structure_summary, warnings = _prepare_structure_for_task(selected_task_id, upload)
        material_profile = _resolve_material_profile(
            upload,
            task_id=selected_task_id,
            override=material_profile_override,
            structure_summary=structure_summary,
            derived_profile=derived_profile,
        )
        precision_policy = _build_precision_policy(material_profile["profile"], task_id=selected_task_id)
        task_advice = _build_task_advice(
            self.repository,
            upload,
            task_id=selected_task_id,
            material_profile=material_profile["profile"],
        )
        periodicity_recommendation = _build_periodicity_recommendation(
            upload,
            applied_periodicity=str(prepared.periodicity or ""),
            derived_profile=derived_profile,
        )
        structure_summary["material_profile"] = material_profile["profile"]
        structure_summary["precision_label"] = precision_policy["label"]
        structure_summary["recommended_periodicity"] = periodicity_recommendation["recommended_periodicity"]
        structure_summary["recommended_periodicity_reasons"] = list(periodicity_recommendation["reasons"])
        current_task_blueprint = _task_blueprint_for_task_id(selected_task_id)
        abstract_contract_family = _abstract_contract_family_for_blueprint(current_task_blueprint)
        effective_motherboard = _motherboard_for_derived_profile(derived_profile)
        workflow_plan = build_workflow_plan(
            self.repository,
            task_id=selected_task_id,
            current_task_blueprint=current_task_blueprint,
            previous_task_blueprint=previous_task_blueprint,
            downstream_goal=downstream_goal,
            system_profile=_infer_builder_system_profile(upload, material_profile=material_profile["profile"]),
            material_profile=material_profile["profile"],
        )
        effective_override_sources = {
            str(key).upper(): str(value)
            for key, value in (parameter_override_sources or {}).items()
            if str(key).strip()
        }
        if not effective_override_sources and parameter_overrides:
            effective_override_sources = {
                str(key).upper(): "user_form_overrides:user.override"
                for key in parameter_overrides
                if str(key).strip()
            }
        policy_input = self._build_policy_input(
            task_id=selected_task_id,
            project=project,
            prepared_structure=prepared,
            derived_profile=derived_profile,
            material_profile=material_profile,
            motherboard=effective_motherboard,
            task_blueprint=current_task_blueprint,
            abstract_contract_family=abstract_contract_family,
            workflow_plan=workflow_plan.as_dict(),
            structure_summary=structure_summary,
            parameter_overrides=parameter_overrides,
            override_sources=effective_override_sources,
            patch_ids=[],
        )
        precision_scf_defaults = self.policy.build_precision_scf_defaults(policy_input)
        sampling_defaults = self.policy.build_sampling_defaults(policy_input)
        output_parameter_defaults = self.policy.build_output_parameter_defaults(policy_input)
        motion_defaults = self.policy.build_motion_defaults(policy_input)
        parameters, policy_state = _recommended_parameters_for_task(
            selected_task_id,
            project=project,
            upload=upload,
            material_profile=material_profile,
            derived_profile=derived_profile,
            motherboard=effective_motherboard,
            abstract_contract_family=abstract_contract_family,
            workflow_plan=workflow_plan.as_dict(),
            precision_policy=precision_policy,
            structure_summary=structure_summary,
            warnings=warnings,
            precision_scf_defaults=precision_scf_defaults,
            sampling_defaults=sampling_defaults,
            output_parameter_defaults=output_parameter_defaults,
            motion_defaults=motion_defaults,
        )
        parameters, policy_state = _apply_parameter_overrides_with_trace(parameters, parameter_overrides, policy_state)
        context_payload = _preview_context_payload(prepared, parameters)
        context_text = _dump_preview_context(context_payload)
        recommended_params_summary = _build_recommended_params_summary(
            task_id=selected_task_id,
            parameters=parameters,
            precision_policy=precision_policy,
            structure_summary=structure_summary,
            workflow_plan=workflow_plan.as_dict(),
            derived_profile=derived_profile,
            policy_state=policy_state,
            route_decision=initial_route_decision,
        )
        policy_output = self._resolve_policy_output(
            policy_input=policy_input,
            parameters=parameters,
            recommended_params_summary=recommended_params_summary,
            parameter_provenance=_flatten_parameter_provenance(policy_state),
            warnings=warnings,
        )
        flattened_parameter_provenance = {
            **_flatten_parameter_provenance(policy_state),
            **_flatten_policy_output_provenance(policy_output),
        }
        recommended_params_summary = dict(policy_output.get("legacy_summary") or recommended_params_summary)
        route_decision = dict(
            policy_output.get("route_decision")
            or recommended_params_summary.get("route_decision")
            or initial_route_decision
        )
        context = self.renderer.build_context(selected_task_id, prepared, policy_output=policy_output)
        rendered_input = self.renderer.render(selected_task_id, context)
        output_bundles = build_output_bundles(
            self.repository,
            task_id=selected_task_id,
            payload=context.as_template_context(),
            current_task_blueprint=current_task_blueprint,
            workflow_plan=workflow_plan.as_dict(),
            policy_output=policy_output,
        )
        resolved_job_name = _sanitize_project_name(job_name or project, default=project)
        script_name, script_content = render_generated_script(
            target_name,
            software="cp2k",
            job_name=resolved_job_name,
            queue=queue,
            ppn=ppn,
            walltime=walltime,
            input_file="input.inp",
            output_file=f"{project}.out",
        )
        applicability = {
            "periodicity": task_spec.applicability.periodicity,
            "gamma_only": task_spec.applicability.gamma_only,
            "metal_ok": task_spec.applicability.metal_ok,
            "charged_periodic_ok": task_spec.applicability.charged_periodic_ok,
            "default_spin_assumption": task_spec.applicability.default_spin_assumption,
            "not_suitable_for": list(task_spec.applicability.not_suitable_for),
        }
        return Cp2kTaskPreview(
            task_id=selected_task_id,
            task_selection=task_selection,
            project=project,
            job_name=resolved_job_name,
            queue=queue,
            ppn=ppn,
            walltime=walltime,
            context_text=context_text,
            rendered_input=rendered_input,
            script_name=script_name,
            script_content=script_content,
            parameter_values=_extract_parameter_values(parameters),
            warnings=warnings,
            structure_summary=structure_summary,
            periodicity_recommendation=periodicity_recommendation,
            material_profile=material_profile,
            precision_policy=precision_policy,
            task_advice=task_advice,
            required_confirmation=list(task_spec.required_human_confirmation),
            applicability=applicability,
            parameter_references=list(_PARAMETER_REFERENCE_NOTES),
            parameter_provenance=flattened_parameter_provenance,
            derived_profile_summary=derived_profile.as_summary(),
            workflow_plan=workflow_plan.as_dict(),
            output_bundles=output_bundles.as_dict(),
            recommended_params_summary=recommended_params_summary,
            policy_output=policy_output,
            route_decision=route_decision,
        )


@dataclass(frozen=True)
class _UploadedStructure:
    path: Path
    source_format: str
    atoms: Any
    periodic: bool
    formula: str
    symbols: list[str]
    unique_symbols: list[str]
    positions: list[tuple[float, float, float]]
    cell_vectors: list[tuple[float, float, float]]
    cell_lengths: list[float]
    reciprocal_lengths: list[float]
    pymatgen_structure: Any | None


@dataclass(frozen=True)
class _ContractBinding:
    abstract_contract_family: str
    support_status: str
    resolved_task_id: str | None = None
    structural_contract_mode: str = ""
    sampling_contract_mode: str = ""
    electronic_route: str = ""
    execution_model: str = "direct"
    bridge_task_blueprint: str | None = None
    bridge_task_id: str | None = None
    reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class _ParameterPolicyState:
    params: dict[str, Any] = field(default_factory=dict)
    hidden_params: dict[str, Any] = field(default_factory=dict)
    provenance: dict[str, dict[str, Any]] = field(default_factory=dict)
    warnings: list[dict[str, str]] = field(default_factory=list)
    blocked_requirements: list[dict[str, str]] = field(default_factory=list)


_MATERIAL_PROFILE_LABELS: dict[str, str] = {
    "molecule_isolated": "Molecule / Cluster",
    "slab_2d": "Slab / 2D",
    "bulk_small_cell_crystal": "Bulk Small Cell",
    "bulk_large_cell_supercell": "Bulk Large Cell / Supercell",
    "metallic_risk": "Metallic Risk",
    "f_element_correlated": "f-Element Correlated",
}

_MATERIAL_PROFILE_CHOICES: tuple[str, ...] = tuple(_MATERIAL_PROFILE_LABELS)

_BUILDER_SYSTEM_PROFILE_LABELS: dict[str, str] = {
    "molecule_0d": "0D 分子",
    "bulk_3d_nonmetal": "3D 非金属体相",
    "bulk_3d_metal": "3D 金属体相",
    "slab_nonmetal": "slab 非金属",
    "slab_metal": "slab 金属",
    "interface_nonmetal": "界面非金属",
    "interface_metal": "界面金属",
    "liquid_amorphous": "液体 / 非晶",
}

_MOTHERBOARD_LABELS: dict[str, str] = {
    "molecule_cluster": "Molecule / Cluster",
    "bulk_3d_nonmetal": "3D Bulk Nonmetal",
    "bulk_3d_metal": "3D Bulk Metal",
    "slab_nonmetal": "Slab Nonmetal",
    "slab_metal": "Slab Metal",
    "interface_nonmetal": "Interface Nonmetal",
    "interface_metal": "Interface Metal",
    "liquid_amorphous": "Liquid / Amorphous",
}

_SYSTEM_PROFILE_TO_MOTHERBOARD: dict[str, str] = {
    "molecule_0d": "molecule_cluster",
    "bulk_3d_nonmetal": "bulk_3d_nonmetal",
    "bulk_3d_metal": "bulk_3d_metal",
    "slab_nonmetal": "slab_nonmetal",
    "slab_metal": "slab_metal",
    "interface_nonmetal": "interface_nonmetal",
    "interface_metal": "interface_metal",
    "liquid_amorphous": "liquid_amorphous",
}

_TASK_BLUEPRINT_REGISTRY: dict[str, dict[str, str]] = {
    "energy": {"role": "source", "abstract_contract_family": "static_single_point", "execution_model": "direct"},
    "energy_force": {"role": "source", "abstract_contract_family": "static_single_point", "execution_model": "direct"},
    "geo_opt": {"role": "source", "abstract_contract_family": "geometry_optimization", "execution_model": "direct"},
    "cell_opt_bulk": {"role": "source", "abstract_contract_family": "cell_optimization", "execution_model": "direct"},
    "cell_opt_slab": {"role": "source", "abstract_contract_family": "cell_optimization", "execution_model": "direct"},
    "md_nve": {"role": "source", "abstract_contract_family": "molecular_dynamics_nve", "execution_model": "direct"},
    "md_nvt": {"role": "source", "abstract_contract_family": "molecular_dynamics_nvt", "execution_model": "direct"},
    "md_npt_i": {"role": "source", "abstract_contract_family": "molecular_dynamics_npt_i", "execution_model": "direct"},
    "md_npt_f": {"role": "source", "abstract_contract_family": "molecular_dynamics_npt_f", "execution_model": "direct"},
    "vib": {"role": "sink", "abstract_contract_family": "vibrational_analysis", "execution_model": "direct"},
    "dos_pdos": {"role": "sink", "abstract_contract_family": "dos_pdos", "execution_model": "direct"},
    "band_path": {"role": "sink", "abstract_contract_family": "band_path", "execution_model": "direct"},
    "charges_cubes": {"role": "analysis_bundle", "abstract_contract_family": "charges_cubes_bundle", "execution_model": "bridge_static_plus_bundle"},
    "mo_molden": {"role": "analysis_bundle", "abstract_contract_family": "mo_molden_bundle", "execution_model": "bridge_static_plus_bundle"},
}

_ABSTRACT_CONTRACT_FAMILY_LABELS: dict[str, str] = {
    "static_single_point": "Static Single Point",
    "geometry_optimization": "Geometry Optimization",
    "cell_optimization": "Cell Optimization",
    "molecular_dynamics_nve": "Molecular Dynamics NVE",
    "molecular_dynamics_nvt": "Molecular Dynamics NVT",
    "molecular_dynamics_npt_i": "Molecular Dynamics NPT_I",
    "molecular_dynamics_npt_f": "Molecular Dynamics NPT_F",
    "vibrational_analysis": "Vibrational Analysis",
    "dos_pdos": "DOS / PDOS",
    "band_path": "Band Path",
    "charges_cubes_bundle": "Charges / Cubes Bundle",
    "mo_molden_bundle": "MO / Molden Bundle",
}

_SUPPORT_STATUS_LABELS: dict[str, str] = {
    "supported_now": "Supported Now",
    "compat_reuse": "Compat Reuse",
    "planned_future": "Planned Future",
    "invalid_combo": "Invalid Combination",
}

_TASK_INTENT_LABELS: dict[str, str] = {
    "auto": "Auto",
    "relax": "Geometry Optimization",
    "cell_opt": "Cell Optimization",
    "static": "Single Point / Static",
    "band": "Band Structure",
    "dos_pdos": "DOS / PDOS",
    "aimd": "AIMD",
    "vibration": "Vibration",
}

_TASK_INTENT_CHOICES: tuple[str, ...] = tuple(_TASK_INTENT_LABELS)

_DOWNSTREAM_GOAL_LABELS: dict[str, str] = {
    "none": "No downstream step",
    "final_static": "Final static checkpoint",
    "dos_pdos": "DOS / PDOS",
    "band_path": "Band path",
    "charges": "Charges / Cubes",
    "mo_molden": "MO / Molden",
    "ml_labels": "ML labeling snapshots",
}

_WORKFLOW_RESTART_LABELS: dict[str, str] = {
    "independent": "Independent task",
    "exact_resume": "Exact resume",
    "structure_only_restart": "Structure-only restart",
    "warm_electronic_restart": "Warm electronic restart",
    "snapshot_export": "Snapshot export",
    "final_static_checkpoint": "Final static checkpoint",
}

_BUILDER_STATUS_LABELS: dict[str, str] = {
    "supported": "Supported",
    "risky": "Use With Care",
    "planned": "Planned",
    "blocked": "Blocked",
}

_INTERNAL_PARAMETER_OVERRIDE_KINDS: dict[str, str] = {
    "VDW_BLOCK_OPTIONAL": "text",
    "SURFACE_DIPOLE_BLOCK_OPTIONAL": "text",
    "MOTION_CONSTRAINT_BLOCK_OPTIONAL": "text",
    "SCF_GUESS": "text",
    "WFN_RESTART_FILE_NAME": "text",
    "WFN_RESTART_LINE_OPTIONAL": "text",
    "KEEP_SYMMETRY": "bool",
}


@lru_cache(maxsize=4)
def _load_builder_catalog_cached(catalog_path: str) -> dict[str, Any]:
    path = Path(catalog_path)
    payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(payload, dict):
        raise RuntimeError(f"CP2K builder catalog must decode to a mapping: {path}")
    return payload


def _load_builder_catalog(pack_root: Path) -> dict[str, Any]:
    return _load_builder_catalog_cached(str(pack_root / "catalog" / "input_builder_matrix.yaml"))


def derive_structure_profile(cif_path: str | Path) -> DerivedProfile:
    return _derive_structure_profile(_load_uploaded_structure(cif_path))


def _make_judgement(
    value: Any,
    confidence: str,
    reasons: list[str],
    *,
    warnings: list[str] | None = None,
    source: str = "heuristic",
) -> dict[str, Any]:
    return {
        "value": value,
        "confidence": confidence,
        "reasons": list(reasons),
        "warnings": list(warnings or []),
        "source": source,
    }


def _dedupe_texts(items: list[str]) -> list[str]:
    return list(dict.fromkeys(str(item) for item in items if str(item).strip()))


def _axis_gap_statistics(upload: "_UploadedStructure") -> list[dict[str, Any]]:
    if not upload.periodic or len(upload.cell_lengths) != 3:
        return []
    scaled_positions = upload.atoms.get_scaled_positions(wrap=True)
    if len(scaled_positions) == 0:
        return []
    stats: list[dict[str, Any]] = []
    for axis, axis_label in enumerate(_AXIS_LABELS):
        values = sorted(float(vector[axis]) % 1.0 for vector in scaled_positions)
        if not values:
            max_gap_frac = 0.0
        else:
            gaps = [values[index + 1] - values[index] for index in range(len(values) - 1)]
            gaps.append(values[0] + 1.0 - values[-1])
            max_gap_frac = max(gaps)
        length_ang = float(upload.cell_lengths[axis])
        stats.append(
            {
                "axis": axis,
                "axis_label": axis_label,
                "length_ang": length_ang,
                "max_gap_frac": max_gap_frac,
                "max_gap_ang": max_gap_frac * length_ang,
                "occupied_span_frac": max(0.0, 1.0 - max_gap_frac),
            }
        )
    return stats


def _slab_geometry_diagnostics(upload: "_UploadedStructure") -> dict[str, Any]:
    if not upload.periodic:
        slab_like = _make_judgement(
            False,
            "high",
            ["CIF does not define a 3D periodic cell, so slab/vacuum detection is not applicable."],
        )
        vacuum_axis = _make_judgement(
            None,
            "high",
            ["No vacuum axis is inferred for a non-periodic structure."],
        )
        return {
            "slab_like": slab_like,
            "vacuum_axis": vacuum_axis,
            "candidate_axis": None,
            "anisotropy_ratio": 0.0,
        }

    axis_stats = _axis_gap_statistics(upload)
    if not axis_stats:
        slab_like = _make_judgement(
            False,
            "low",
            ["Cell geometry could not be analyzed well enough to support slab detection."],
            warnings=["Falling back to conservative bulk treatment because slab diagnostics were unavailable."],
        )
        vacuum_axis = _make_judgement(
            None,
            "low",
            ["No vacuum axis is reported because slab diagnostics were unavailable."],
        )
        return {
            "slab_like": slab_like,
            "vacuum_axis": vacuum_axis,
            "candidate_axis": None,
            "anisotropy_ratio": 0.0,
        }

    candidate = max(axis_stats, key=lambda item: (float(item["length_ang"]), float(item["max_gap_ang"])))
    other_lengths = [float(item["length_ang"]) for item in axis_stats if int(item["axis"]) != int(candidate["axis"])]
    reference_length = max(other_lengths, default=float(candidate["length_ang"]) or 1.0)
    anisotropy_ratio = (float(candidate["length_ang"]) / reference_length) if reference_length > 0.0 else 1.0
    max_gap_ang = float(candidate["max_gap_ang"])
    max_gap_frac = float(candidate["max_gap_frac"])
    occupied_span_frac = float(candidate["occupied_span_frac"])
    axis_label = str(candidate["axis_label"])

    strong_vacuum = max_gap_ang >= 8.0 and max_gap_frac >= 0.38
    moderate_vacuum = max_gap_ang >= 6.0 and max_gap_frac >= 0.32
    pronounced_anisotropy = anisotropy_ratio >= 1.40

    reasons: list[str] = []
    warnings: list[str] = []
    if strong_vacuum and pronounced_anisotropy:
        slab_value = True
        confidence = "high"
        reasons.append(
            f"Axis {axis_label} is much longer ({float(candidate['length_ang']):.2f} A, anisotropy {anisotropy_ratio:.2f}x) "
            f"and shows a large periodic gap ({max_gap_ang:.2f} A, {max_gap_frac:.0%} of the cell), which is consistent with slab vacuum."
        )
        if max_gap_ang < 10.0:
            warnings.append("Vacuum signal is present but not especially generous; verify slab thickness/vacuum separation for surface-sensitive work.")
    elif moderate_vacuum and anisotropy_ratio >= 2.00:
        slab_value = True
        confidence = "medium"
        reasons.append(
            f"Axis {axis_label} shows a moderate vacuum-like gap ({max_gap_ang:.2f} A, {max_gap_frac:.0%} of the cell) "
            f"together with strong anisotropy ({anisotropy_ratio:.2f}x), so the builder treats it as slab-like."
        )
        warnings.append("Slab detection is still heuristic here; layered bulk can resemble a slab when the vacuum margin is modest.")
    else:
        slab_value = False
        confidence = "medium" if anisotropy_ratio >= 1.25 else "high"
        if anisotropy_ratio >= 1.25:
            reasons.append(
                f"Axis {axis_label} is elongated ({float(candidate['length_ang']):.2f} A, anisotropy {anisotropy_ratio:.2f}x), "
                f"but the largest periodic gap is only {max_gap_ang:.2f} A ({max_gap_frac:.0%} of the cell), so elongated axis alone is not enough to call this a slab."
            )
        else:
            reasons.append("No axis shows both strong elongation and a convincing vacuum gap, so the structure is treated as 3D periodic bulk.")

    vacuum_reasons = [
        f"Axis {axis_label} carries the strongest vacuum-like signal ({max_gap_ang:.2f} A periodic gap, occupied span {occupied_span_frac:.0%} of the cell)."
    ] if slab_value else [
        f"No axis shows enough vacuum evidence to promote a slab normal; {axis_label} is tracked only as the longest cell direction."
    ]
    vacuum_warnings = [] if slab_value else (
        ["The longest cell vector is kept for context only and is not treated as a physical vacuum axis."] if anisotropy_ratio >= 1.25 else []
    )

    return {
        "slab_like": _make_judgement(slab_value, confidence, reasons, warnings=warnings),
        "vacuum_axis": _make_judgement(
            axis_label if slab_value else None,
            confidence if slab_value else ("medium" if anisotropy_ratio >= 1.25 else "high"),
            vacuum_reasons,
            warnings=vacuum_warnings,
        ),
        "candidate_axis": axis_label,
        "anisotropy_ratio": round(anisotropy_ratio, 3),
    }


def _large_cell_diagnostics(*, periodic: bool, natoms: int, min_len: float) -> dict[str, Any]:
    if not periodic:
        return _make_judgement(
            False,
            "high",
            ["Large-cell classification is not applied because the CIF is non-periodic."],
        )

    triggers: list[str] = []
    if natoms >= 24:
        triggers.append(f"natoms={natoms}")
    if min_len >= 8.5:
        triggers.append(f"min cell length={min_len:.2f} A")
    if triggers:
        confidence = "high" if len(triggers) >= 2 or natoms >= 32 or min_len >= 10.0 else "medium"
        return _make_judgement(
            True,
            confidence,
            [f"Periodic cell is large enough to behave like a supercell for builder defaults ({', '.join(triggers)})."],
        )

    confidence = "medium" if natoms >= 16 or min_len >= 7.5 else "high"
    warnings = ["Large-cell detection is conservative near the threshold; confirm Gamma-only assumptions for borderline cases."] if confidence == "medium" else []
    return _make_judgement(
        False,
        confidence,
        [f"Cell stays in the compact-bulk bucket for builder defaults (natoms={natoms}, min cell length={min_len:.2f} A)."],
        warnings=warnings,
    )


def _looks_ionic_oxide_like(symbols: set[str], transition_metals: list[str]) -> bool:
    if not transition_metals:
        return False
    if "O" not in symbols:
        return False
    if not set(transition_metals).issubset(_LOW_METALLIC_RISK_TRANSITION_METAL_SET):
        return False
    if symbols & _IONIC_COUNTERCATION_SET:
        return True
    return len(symbols) >= 4


def _metallic_risk_diagnostics(
    symbols: set[str],
    *,
    transition_metals: list[str],
    correlated_f_elements: list[str],
) -> dict[str, Any]:
    if correlated_f_elements:
        return _make_judgement(
            "high",
            "high",
            [f"Detected potentially correlated f-block element(s): {', '.join(correlated_f_elements)}."],
            warnings=["f-electron systems still need explicit human confirmation for spin / correlation treatment."],
        )
    if not transition_metals:
        return _make_judgement(
            "low",
            "high",
            ["No transition-metal species were detected, so no strong metallic warning is inferred from composition alone."],
        )
    if _looks_ionic_oxide_like(symbols, transition_metals):
        support_species = ", ".join(sorted(symbols & (_IONIC_COUNTERCATION_SET | {"O"})))
        return _make_judgement(
            "possible",
            "medium",
            [
                f"Contains transition-metal species ({', '.join(transition_metals)}), but the composition also looks ionic-oxide-like ({support_species}), so the builder does not auto-promote it to a metallic profile."
            ],
            warnings=["Electronic character can still change with disorder, doping, or defects; confirm smearing manually if that physics matters."],
        )
    return _make_judgement(
        "high",
        "medium",
        [
            f"Contains transition-metal species ({', '.join(transition_metals)}) without a strong ionic-oxide counter-signal, so metallic-risk handling remains the safer builder default."
        ],
        warnings=["This is a conservative composition-based heuristic, not a band-structure result."],
    )


def _interface_diagnostics(*, periodic: bool) -> dict[str, Any]:
    if not periodic:
        return _make_judgement(
            False,
            "high",
            ["Interface detection is not relevant for a non-periodic structure."],
        )
    return _make_judgement(
        False,
        "low",
        ["No explicit two-phase/topology signal is extracted in Phase 1, so interface_like stays conservatively false by default."],
        warnings=["Interface detection remains conservative in Phase 1 and is not yet a hard builder fact."],
    )


def _derive_structure_profile(upload: "_UploadedStructure") -> DerivedProfile:
    symbols = set(upload.unique_symbols)
    natoms = len(upload.positions)
    positive_lengths = [float(value) for value in upload.cell_lengths if float(value) > 0.0]
    min_len = min(positive_lengths, default=0.0)
    max_len = max(positive_lengths, default=0.0)
    transition_metals = sorted(symbols & _TRANSITION_METAL_SET)
    f_elements = sorted(symbols & _F_ELEMENT_SET)
    periodic_from_cif = "XYZ" if upload.periodic else "NONE"
    correlated_f_elements = sorted(symbols & _CORRELATED_F_ELEMENT_SET)
    slab_info = _slab_geometry_diagnostics(upload)
    slab_judgement = slab_info["slab_like"]
    vacuum_judgement = slab_info["vacuum_axis"]
    slab_like = bool(slab_judgement["value"])
    vacuum_axis = str(vacuum_judgement["value"]) if vacuum_judgement["value"] else None
    large_cell_judgement = _large_cell_diagnostics(periodic=upload.periodic, natoms=natoms, min_len=min_len)
    large_cell = bool(large_cell_judgement["value"])
    metallic_risk_judgement = _metallic_risk_diagnostics(
        symbols,
        transition_metals=transition_metals,
        correlated_f_elements=correlated_f_elements,
    )
    metallic_risk_level = str(metallic_risk_judgement["value"])
    recommended_periodicity = "NONE"

    builder_warning = (
        "This is a builder-side recommendation for CP2K boundary conditions, not a raw CIF fact; see periodic_from_cif for the original CIF periodicity."
    )
    if not upload.periodic:
        recommended_periodicity_judgement = _make_judgement(
            "NONE",
            "high",
            ["CIF does not define a 3D periodic cell, so the builder recommends non-periodic CP2K boundary conditions."],
            warnings=[builder_warning],
            source="builder_recommendation",
        )
        material_profile = "molecule_isolated"
        system_profile = "molecule_0d"
    elif slab_like:
        recommended_periodicity_judgement = _make_judgement(
            "XY",
            str(slab_judgement["confidence"]),
            [
                "Builder recommends PERIODIC XY because the cell shows both elongation and a vacuum-like gap along one axis."
            ],
            warnings=_dedupe_texts([builder_warning, *slab_judgement["warnings"]]),
            source="builder_recommendation",
        )
        if correlated_f_elements:
            material_profile = "f_element_correlated"
            system_profile = "slab_metal"
        else:
            material_profile = "slab_2d"
            system_profile = "slab_metal" if metallic_risk_level == "high" else "slab_nonmetal"
    else:
        periodicity_confidence = "medium" if str(slab_judgement["confidence"]) == "medium" else "high"
        periodicity_reasons = ["Builder keeps full XYZ periodicity because no convincing slab-vacuum direction was found."]
        if slab_judgement["reasons"]:
            periodicity_reasons.append(str(slab_judgement["reasons"][0]))
        recommended_periodicity_judgement = _make_judgement(
            "XYZ",
            periodicity_confidence,
            periodicity_reasons,
            warnings=[builder_warning],
            source="builder_recommendation",
        )
        if correlated_f_elements:
            material_profile = "f_element_correlated"
            system_profile = "bulk_3d_metal"
        elif metallic_risk_level == "high":
            material_profile = "metallic_risk"
            system_profile = "bulk_3d_metal"
        elif large_cell:
            material_profile = "bulk_large_cell_supercell"
            system_profile = "bulk_3d_nonmetal"
        else:
            material_profile = "bulk_small_cell_crystal"
            system_profile = "bulk_3d_nonmetal"

    recommended_periodicity = str(recommended_periodicity_judgement["value"])

    material_profile_compat: list[str] = []
    if recommended_periodicity == "NONE":
        material_profile_compat.append("molecule_isolated")
    elif recommended_periodicity == "XY":
        material_profile_compat.append("slab_2d")
    elif large_cell:
        material_profile_compat.append("bulk_large_cell_supercell")
    else:
        material_profile_compat.append("bulk_small_cell_crystal")
    if metallic_risk_level in {"possible", "high", "declared_metal"}:
        material_profile_compat.append("metallic_risk")
    if f_elements:
        material_profile_compat.append("f_element_correlated")
    f_element_level = "declared" if correlated_f_elements else ("possible" if f_elements else "none")

    judgements = {
        "recommended_periodicity": recommended_periodicity_judgement,
        "slab_like": slab_judgement,
        "vacuum_axis": vacuum_judgement,
        "large_cell": large_cell_judgement,
        "interface_like": _interface_diagnostics(periodic=upload.periodic),
        "metallic_risk": metallic_risk_judgement,
    }
    reasons = _dedupe_texts(
        [
            *judgements["recommended_periodicity"]["reasons"],
            *judgements["slab_like"]["reasons"],
            *judgements["large_cell"]["reasons"],
            *judgements["metallic_risk"]["reasons"],
        ]
    )
    warnings = _dedupe_texts(
        [
            *judgements["recommended_periodicity"]["warnings"],
            *judgements["slab_like"]["warnings"],
            *judgements["vacuum_axis"]["warnings"],
            *judgements["large_cell"]["warnings"],
            *judgements["interface_like"]["warnings"],
            *judgements["metallic_risk"]["warnings"],
        ]
    )

    return DerivedProfile(
        material_profile=material_profile,
        material_profile_label=_MATERIAL_PROFILE_LABELS[material_profile],
        system_profile=system_profile,
        system_profile_label=_BUILDER_SYSTEM_PROFILE_LABELS.get(system_profile, system_profile),
        periodic=upload.periodic,
        periodic_from_cif=periodic_from_cif,
        recommended_periodicity=recommended_periodicity,
        slab_like=slab_like,
        formula=upload.formula,
        natoms=natoms,
        interface_like=False,
        unique_symbols=list(upload.unique_symbols),
        cell_lengths_ang=[round(value, 4) for value in upload.cell_lengths],
        reciprocal_lengths_ang_inv=[round(value, 4) for value in upload.reciprocal_lengths],
        vacuum_axis=vacuum_axis,
        min_cell_length_ang=round(min_len, 4) if positive_lengths else None,
        max_cell_length_ang=round(max_len, 4) if positive_lengths else None,
        large_cell=large_cell,
        metallic_risk=metallic_risk_level in {"high", "declared_metal"},
        f_element_correlated=material_profile == "f_element_correlated",
        material_profile_compat=list(dict.fromkeys(material_profile_compat)),
        electronic_risk_profile={
            "metallic_risk": metallic_risk_level,
            "f_element_correlated": f_element_level,
        },
        transition_metal_species=transition_metals,
        f_element_species=f_elements,
        reasons=reasons,
        warnings=warnings,
        hard_structural_facts={
            "formula": upload.formula,
            "natoms": natoms,
            "periodic_from_cif": periodic_from_cif,
            "unique_symbols": list(upload.unique_symbols),
            "cell_lengths_ang": [round(value, 4) for value in upload.cell_lengths],
            "reciprocal_lengths_ang_inv": [round(value, 4) for value in upload.reciprocal_lengths],
        },
        judgements=judgements,
        compat_projection={
            "material_profile": material_profile,
            "system_profile": system_profile,
            "material_profile_compat": list(dict.fromkeys(material_profile_compat)),
            "recommended_periodicity": recommended_periodicity,
        },
    )


def _infer_builder_system_profile(upload: "_UploadedStructure", *, material_profile: str) -> str:
    derived = _derive_structure_profile(upload)
    if material_profile and material_profile != derived.material_profile and upload.periodic:
        if derived.slab_like:
            return "slab_metal" if material_profile in {"metallic_risk", "f_element_correlated"} else "slab_nonmetal"
        if material_profile in {"metallic_risk", "f_element_correlated"}:
            return "bulk_3d_metal"
    return derived.system_profile


def _motherboard_for_system_profile(system_profile: str) -> str:
    return _SYSTEM_PROFILE_TO_MOTHERBOARD.get(system_profile, system_profile or "bulk_3d_nonmetal")


def _motherboard_for_derived_profile(derived_profile: DerivedProfile) -> str:
    return _motherboard_for_system_profile(derived_profile.system_profile)


def _effective_motherboard(
    selected_motherboard: str,
    *,
    derived_profile: DerivedProfile,
) -> tuple[str, list[str]]:
    selected = str(selected_motherboard or "").strip() or _motherboard_for_derived_profile(derived_profile)
    warnings: list[str] = []
    if derived_profile.recommended_periodicity == "NONE":
        effective = "molecule_cluster"
    elif derived_profile.recommended_periodicity == "XY":
        if selected in {"slab_nonmetal", "slab_metal", "interface_nonmetal", "interface_metal"}:
            effective = selected
        elif selected in {"bulk_3d_metal"}:
            effective = "slab_metal"
        else:
            effective = "slab_metal" if selected.endswith("_metal") or derived_profile.metallic_risk else "slab_nonmetal"
    else:
        if selected == "molecule_cluster":
            effective = _motherboard_for_derived_profile(derived_profile)
        elif selected in {"slab_nonmetal", "slab_metal"}:
            effective = _motherboard_for_derived_profile(derived_profile)
        else:
            effective = selected
    if effective != selected:
        warnings.append(
            f"Structural facts from the uploaded CIF overrode motherboard {selected} to {effective}."
        )
    return effective, warnings


def _abstract_contract_family_for_blueprint(task_blueprint: str) -> str:
    return str(_TASK_BLUEPRINT_REGISTRY.get(task_blueprint, {}).get("abstract_contract_family") or "static_single_point")


def _execution_model_for_blueprint(task_blueprint: str) -> str:
    return str(_TASK_BLUEPRINT_REGISTRY.get(task_blueprint, {}).get("execution_model") or "direct")


def _structural_contract_mode_for_profile(derived_profile: DerivedProfile) -> str:
    if derived_profile.recommended_periodicity == "NONE":
        return "nonperiodic"
    if derived_profile.recommended_periodicity == "XY" and derived_profile.vacuum_axis in {"A", "B", "C"}:
        return "slab_xy_periodic"
    if derived_profile.recommended_periodicity == "XYZ":
        return "bulk_periodic"
    return "unresolved"


def _electronic_route_for_context(*, motherboard: str, derived_profile: DerivedProfile) -> str:
    if motherboard in {"bulk_3d_metal", "slab_metal", "interface_metal"}:
        return "metal_route"
    if str(derived_profile.electronic_risk_profile.get("metallic_risk") or "") in {"high", "declared_metal"}:
        return "metal_route"
    return "nonmetal_route"


def _sampling_contract_mode_for_context(
    *,
    structural_contract_mode: str,
    electronic_route: str,
    derived_profile: DerivedProfile,
) -> str:
    if structural_contract_mode == "nonperiodic":
        return "none"
    if electronic_route == "metal_route":
        return "kspace"
    if structural_contract_mode in {"bulk_periodic", "slab_xy_periodic"} and not derived_profile.large_cell:
        return "kspace"
    if structural_contract_mode in {"bulk_periodic", "slab_xy_periodic"} and derived_profile.large_cell:
        return "gamma"
    return "kspace"


def _sampling_contract_mode_from_route_decision(route_decision: Mapping[str, Any]) -> str:
    sampling_mode = str(route_decision.get("sampling_mode") or "")
    if sampling_mode == "none":
        return "none"
    if sampling_mode == "gamma_like":
        return "gamma"
    return "kspace"


def _electronic_route_from_route_decision(route_decision: Mapping[str, Any]) -> str:
    if str(route_decision.get("scf_route") or "") == "diag_smearing_like":
        return "metal_route"
    return "nonmetal_route"


def _resolution_status_for_support(support_status: str, *, resolved_task_id: str | None, warnings: list[str]) -> str:
    if support_status == "invalid_combo":
        return "blocked"
    if support_status == "planned_future" and not resolved_task_id:
        return "needs_future_task"
    if support_status == "compat_reuse":
        return "compat_reuse"
    if warnings:
        return "resolved_with_warning"
    return "resolved"


def _resolve_contract_binding(
    *,
    motherboard: str,
    task_blueprint: str,
    derived_profile: DerivedProfile,
    material_profile: str,
) -> _ContractBinding:
    family = _abstract_contract_family_for_blueprint(task_blueprint)
    execution_model = _execution_model_for_blueprint(task_blueprint)
    structural_mode = _structural_contract_mode_for_profile(derived_profile)
    route_decision: Mapping[str, Any] | None = None
    if task_blueprint in {"geo_opt", "energy", "energy_force"}:
        route_decision = build_route_decision(
            PolicyInput(
                task_id="",
                project="builder_route",
                prepared_structure=None,
                derived_profile=derived_profile,
                material_profile={"profile": material_profile},
                motherboard=motherboard,
                task_blueprint=task_blueprint,
                abstract_contract_family=family,
            )
        )
        sampling_mode = _sampling_contract_mode_from_route_decision(route_decision)
        electronic_route = _electronic_route_from_route_decision(route_decision)
    else:
        electronic_route = _electronic_route_for_context(motherboard=motherboard, derived_profile=derived_profile)
        sampling_mode = _sampling_contract_mode_for_context(
            structural_contract_mode=structural_mode,
            electronic_route=electronic_route,
            derived_profile=derived_profile,
        )
    reasons: list[str] = [
        f"Blueprint {task_blueprint} maps to abstract contract family {family}.",
        f"Resolved structural mode {structural_mode}, sampling mode {sampling_mode}, and electronic route {electronic_route}.",
    ]
    if route_decision:
        reasons.extend(list(route_decision.get("route_reasoning") or []))
    warnings: list[str] = []

    if family == "charges_cubes_bundle":
        return _ContractBinding(
            abstract_contract_family=family,
            support_status="planned_future",
            resolved_task_id=None,
            structural_contract_mode=structural_mode,
            sampling_contract_mode=sampling_mode,
            electronic_route=electronic_route,
            execution_model=execution_model,
            bridge_task_blueprint="energy",
            reasons=reasons + ["Current builder catalog still treats charges/cubes output patches as planned-phase follow-ons."],
            warnings=warnings,
        )
    if family == "mo_molden_bundle":
        return _ContractBinding(
            abstract_contract_family=family,
            support_status="planned_future",
            resolved_task_id=None,
            structural_contract_mode=structural_mode,
            sampling_contract_mode=sampling_mode,
            electronic_route=electronic_route,
            execution_model=execution_model,
            bridge_task_blueprint="energy",
            reasons=reasons + ["MO / Molden is modeled as an analysis bundle and has no standalone concrete runtime key yet."],
            warnings=warnings,
        )

    if task_blueprint == "energy":
        if structural_mode == "nonperiodic":
            return _ContractBinding(family, "planned_future", None, structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
        if motherboard in {"bulk_3d_metal"}:
            return _ContractBinding(family, "supported_now", "sp_periodic_kpoints_smearing", structural_mode, "kspace", "metal_route", execution_model, reasons=reasons)
        if motherboard == "bulk_3d_nonmetal":
            resolved = _canonical_task_from_route_decision(task_kind="static", route_decision=route_decision)
            return _ContractBinding(family, "supported_now", resolved, structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
        if motherboard in {"slab_nonmetal", "interface_nonmetal", "liquid_amorphous"}:
            resolved = _canonical_task_from_route_decision(task_kind="static", route_decision=route_decision)
            return _ContractBinding(family, "compat_reuse", resolved, structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
        if motherboard in {"slab_metal", "interface_metal"}:
            return _ContractBinding(family, "compat_reuse", "sp_periodic_kpoints_smearing", structural_mode, "kspace", "metal_route", execution_model, reasons=reasons)

    if task_blueprint == "energy_force":
        if structural_mode == "nonperiodic":
            return _ContractBinding(family, "planned_future", None, structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
        if electronic_route == "metal_route":
            return _ContractBinding(family, "compat_reuse", "sp_periodic_kpoints_smearing", structural_mode, "kspace", electronic_route, execution_model, reasons=reasons + ["Existing periodic static contracts already emit final forces.dat."])
        resolved = _canonical_task_from_route_decision(task_kind="static", route_decision=route_decision)
        return _ContractBinding(family, "compat_reuse", resolved, structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons + ["Existing periodic static contracts already emit final forces.dat."])

    if task_blueprint == "geo_opt":
        if structural_mode == "nonperiodic":
            return _ContractBinding(family, "planned_future", None, structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
        if motherboard in {"slab_nonmetal", "slab_metal"}:
            return _ContractBinding(family, "supported_now", "geo_opt_slab_xy", structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
        if motherboard == "interface_nonmetal":
            resolved = _canonical_task_from_route_decision(task_kind="relax", route_decision=route_decision)
            return _ContractBinding(family, "compat_reuse", resolved, structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
        if motherboard in {"bulk_3d_nonmetal"}:
            resolved = _canonical_task_from_route_decision(task_kind="relax", route_decision=route_decision)
            return _ContractBinding(family, "supported_now", resolved, structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
        if motherboard in {"bulk_3d_metal", "interface_metal", "liquid_amorphous"}:
            return _ContractBinding(family, "planned_future", None, structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)

    if task_blueprint == "cell_opt_bulk":
        if motherboard in {"interface_nonmetal", "interface_metal"} or structural_mode in {"nonperiodic", "slab_xy_periodic"}:
            support = "invalid_combo" if motherboard in {"interface_nonmetal", "interface_metal"} or structural_mode != "bulk_periodic" else "planned_future"
            return _ContractBinding(family, support, None, structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
        if motherboard == "bulk_3d_nonmetal":
            support = "compat_reuse" if sampling_mode == "gamma" and electronic_route == "nonmetal_route" else "supported_now"
            return _ContractBinding(family, support, "cell_opt_crystal_kpoints", structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
        if motherboard == "liquid_amorphous":
            return _ContractBinding(family, "compat_reuse", "cell_opt_crystal_kpoints", structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
        return _ContractBinding(family, "planned_future", None, structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)

    if task_blueprint == "cell_opt_slab":
        if motherboard in {"slab_nonmetal", "slab_metal", "interface_nonmetal", "interface_metal"} and structural_mode == "slab_xy_periodic":
            return _ContractBinding(family, "planned_future", None, structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
        return _ContractBinding(family, "invalid_combo", None, structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)

    if task_blueprint in {"md_nve", "md_nvt"}:
        if structural_mode == "nonperiodic":
            return _ContractBinding(family, "planned_future", None, structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
        if sampling_mode != "gamma" or electronic_route != "nonmetal_route":
            return _ContractBinding(family, "planned_future", None, structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
        if task_blueprint == "md_nve":
            if motherboard in {"bulk_3d_nonmetal", "interface_nonmetal", "liquid_amorphous"}:
                return _ContractBinding(family, "supported_now", "aimd_nve_gamma", structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
            if motherboard == "slab_nonmetal":
                return _ContractBinding(family, "compat_reuse", "aimd_nve_gamma", structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
        if task_blueprint == "md_nvt":
            if motherboard in {"bulk_3d_nonmetal", "interface_nonmetal", "liquid_amorphous"}:
                return _ContractBinding(family, "supported_now", "aimd_nvt_gamma", structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
            if motherboard == "slab_nonmetal":
                return _ContractBinding(family, "compat_reuse", "aimd_nvt_gamma", structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
        return _ContractBinding(family, "planned_future", None, structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)

    if task_blueprint == "md_npt_i":
        if structural_mode in {"nonperiodic", "slab_xy_periodic"} or motherboard in {"interface_nonmetal", "interface_metal"}:
            return _ContractBinding(family, "invalid_combo", None, structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
        if sampling_mode == "gamma" and electronic_route == "nonmetal_route" and motherboard in {"bulk_3d_nonmetal", "liquid_amorphous"}:
            return _ContractBinding(family, "supported_now", "aimd_npt_i_gamma", structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
        return _ContractBinding(family, "planned_future", None, structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)

    if task_blueprint == "md_npt_f":
        if structural_mode == "bulk_periodic":
            return _ContractBinding(family, "planned_future", None, structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
        return _ContractBinding(family, "invalid_combo", None, structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)

    if task_blueprint == "vib":
        if structural_mode == "nonperiodic":
            return _ContractBinding(family, "supported_now", "vibrational_analysis_molecule", structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
        if motherboard in {"bulk_3d_nonmetal", "bulk_3d_metal", "slab_nonmetal", "slab_metal"}:
            return _ContractBinding(family, "planned_future", None, structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
        return _ContractBinding(family, "invalid_combo", None, structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)

    if task_blueprint == "dos_pdos":
        if structural_mode == "nonperiodic":
            return _ContractBinding(family, "planned_future", None, structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
        if sampling_mode == "gamma" and electronic_route == "nonmetal_route" and motherboard in {"bulk_3d_nonmetal", "liquid_amorphous"}:
            return _ContractBinding(family, "supported_now", "pdos_gamma_supercell", structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
        return _ContractBinding(family, "planned_future", None, structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)

    if task_blueprint == "band_path":
        if structural_mode == "nonperiodic" or motherboard == "liquid_amorphous":
            return _ContractBinding(family, "invalid_combo", None, structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
        if motherboard in {"bulk_3d_nonmetal", "bulk_3d_metal", "slab_nonmetal", "slab_metal"}:
            return _ContractBinding(family, "supported_now", "band_structure_kpath", structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
        if motherboard in {"interface_nonmetal", "interface_metal"}:
            return _ContractBinding(family, "compat_reuse", "band_structure_kpath", structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)
        return _ContractBinding(family, "invalid_combo", None, structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)

    return _ContractBinding(family, "planned_future", None, structural_mode, sampling_mode, electronic_route, execution_model, reasons=reasons)


def resolve_builder_selection(
    catalog: dict[str, Any],
    *,
    requested_system_profile: str | None,
    requested_task_blueprint: str | None,
    requested_patch_ids: list[str],
    recipe_id: str | None,
    inferred_system_profile: str,
    task_intent: str | None,
    material_profile: str,
    upload: "_UploadedStructure",
) -> BuilderResolution:
    derived_profile = _derive_structure_profile(upload)
    recipe_map = {str(item["id"]): item for item in catalog.get("recipes") or [] if isinstance(item, dict) and item.get("id")}
    recipe = recipe_map.get(str(recipe_id or "").strip())
    selected_system = str(requested_system_profile or "").strip()
    selected_task = str(requested_task_blueprint or "").strip()
    selected_patches = [str(item).strip() for item in requested_patch_ids if str(item).strip()]
    reasons: list[str] = []
    warnings: list[str] = []

    if recipe is not None:
        if not selected_system:
            selected_system = str(recipe.get("system_profile") or "").strip()
        if not selected_task:
            selected_task = str(recipe.get("task_blueprint") or "").strip()
        if not selected_patches:
            selected_patches = [str(item).strip() for item in recipe.get("patch_ids") or [] if str(item).strip()]
        reasons.append(f"Recipe {recipe.get('label') or recipe['id']} prefilled the builder selection.")

    if not selected_system or selected_system == "auto":
        selected_system = inferred_system_profile
        reasons.append(f"System profile auto-inferred as {selected_system}.")
    if not selected_task or selected_task == "auto":
        selected_task = _builder_task_from_intent(task_intent, system_profile=selected_system)
        reasons.append(f"Task blueprint defaulted to {selected_task}.")

    selected_motherboard = _motherboard_for_system_profile(selected_system)
    effective_motherboard, motherboard_warnings = _effective_motherboard(selected_motherboard, derived_profile=derived_profile)
    warnings.extend(motherboard_warnings)
    effective_system_profile = selected_system
    if effective_motherboard != selected_motherboard:
        effective_system_profile = next(
            (key for key, value in _SYSTEM_PROFILE_TO_MOTHERBOARD.items() if value == effective_motherboard),
            selected_system,
        )

    patch_order = {str(item.get("id")): index for index, item in enumerate(catalog.get("patches") or []) if isinstance(item, dict)}
    selected_patches = sorted(dict.fromkeys(selected_patches), key=lambda item: patch_order.get(item, 10_000))
    matrix = catalog.get("matrix") or {}
    raw_status = str(((matrix.get(selected_task) or {}).get(effective_system_profile) or "planned")).strip().lower()
    status = raw_status if raw_status in _BUILDER_STATUS_LABELS else "planned"
    if status == "planned":
        reasons.append("The matrix marks this combination as planned rather than currently implemented.")
    elif status == "blocked":
        reasons.append("The matrix marks this combination as blocked for the current product/runtime contract.")
    elif status == "risky":
        reasons.append("The matrix allows this combination with warnings because the current pack does not expose a dedicated workflow for it.")
    else:
        reasons.append("The matrix marks this combination as supported in the current phase.")

    binding = _resolve_contract_binding(
        motherboard=effective_motherboard,
        task_blueprint=selected_task,
        derived_profile=derived_profile,
        material_profile=material_profile,
    )
    resolved_task_id = binding.resolved_task_id
    if status in {"supported", "risky"} and not resolved_task_id and binding.support_status in {"planned_future", "invalid_combo"}:
        status = "planned" if binding.support_status == "planned_future" else "blocked"
        reasons.append("No concrete canonical task_id is currently available for this combination, so it cannot bind to the runtime layer yet.")
    if status == "risky" or binding.support_status == "compat_reuse":
        warnings.append("This builder combination currently reuses the closest existing CP2K workflow instead of a dedicated task pack entry.")
    reasons.extend(binding.reasons)
    warnings.extend(binding.warnings)

    alternatives = _builder_alternatives(
        effective_system_profile,
        selected_task,
        status=status,
        material_profile=material_profile,
    )
    support_status = binding.support_status
    if status == "blocked":
        support_status = "invalid_combo"
    elif status == "planned" and support_status == "supported_now":
        support_status = "planned_future"
    resolution_status = _resolution_status_for_support(support_status, resolved_task_id=resolved_task_id, warnings=warnings)
    return BuilderResolution(
        mode="builder",
        recipe_id=str(recipe.get("id")) if recipe is not None else "",
        recipe_label=str(recipe.get("label")) if recipe is not None else "",
        system_profile=effective_system_profile,
        task_blueprint=selected_task,
        patch_ids=selected_patches,
        status=status,
        status_label=_BUILDER_STATUS_LABELS[status],
        resolved_task_id=resolved_task_id,
        selected_motherboard=selected_motherboard,
        effective_motherboard=effective_motherboard,
        abstract_contract_family=binding.abstract_contract_family,
        structural_contract_mode=binding.structural_contract_mode,
        sampling_contract_mode=binding.sampling_contract_mode,
        electronic_route=binding.electronic_route,
        support_status=support_status,
        support_status_label=_SUPPORT_STATUS_LABELS[support_status],
        resolution_status=resolution_status,
        execution_model=binding.execution_model,
        bridge_task_blueprint=binding.bridge_task_blueprint,
        bridge_task_id=binding.bridge_task_id,
        reasons=reasons,
        warnings=warnings,
        alternatives=[BuilderAlternative(**item) for item in alternatives],
        inferred_system_profile=inferred_system_profile,
    )


def _resolve_builder_selection(
    catalog: dict[str, Any],
    *,
    requested_system_profile: str | None,
    requested_task_blueprint: str | None,
    requested_patch_ids: list[str],
    recipe_id: str | None,
    inferred_system_profile: str,
    task_intent: str | None,
    material_profile: str,
    upload: "_UploadedStructure",
) -> dict[str, Any]:
    return resolve_builder_selection(
        catalog,
        requested_system_profile=requested_system_profile,
        requested_task_blueprint=requested_task_blueprint,
        requested_patch_ids=requested_patch_ids,
        recipe_id=recipe_id,
        inferred_system_profile=inferred_system_profile,
        task_intent=task_intent,
        material_profile=material_profile,
        upload=upload,
    ).as_dict()


def _builder_task_from_intent(task_intent: str | None, *, system_profile: str) -> str:
    normalized = _normalize_task_intent(task_intent)
    if normalized == "band":
        return "band_path"
    if normalized == "dos_pdos":
        return "dos_pdos"
    if normalized == "vibration":
        return "vib"
    if normalized == "aimd":
        return "md_nvt"
    if normalized == "cell_opt":
        return "cell_opt_slab" if system_profile.startswith("slab") or system_profile.startswith("interface") else "cell_opt_bulk"
    if normalized == "static":
        return "energy_force"
    return "geo_opt"


def _resolve_builder_task_id(
    system_profile: str,
    task_blueprint: str,
    *,
    material_profile: str,
    upload: "_UploadedStructure",
) -> str | None:
    derived_profile = _derive_structure_profile(upload)
    is_large_cell = material_profile == "bulk_large_cell_supercell"
    is_metal = material_profile in {"metallic_risk", "f_element_correlated"} or system_profile.endswith("_metal")
    slab_like = derived_profile.slab_like or system_profile.startswith("slab")
    if task_blueprint in {"energy", "energy_force"}:
        if system_profile == "molecule_0d":
            return None
        if system_profile in {"bulk_3d_metal", "slab_nonmetal", "slab_metal", "interface_metal"}:
            return "sp_periodic_kpoints_smearing"
        if system_profile == "bulk_3d_nonmetal":
            return "sp_periodic_gamma_ot" if is_large_cell else "sp_periodic_kpoints_smearing"
        if system_profile == "interface_nonmetal":
            return "sp_periodic_gamma_ot" if is_large_cell and not is_metal else "sp_periodic_kpoints_smearing"
        if system_profile == "liquid_amorphous":
            return "sp_periodic_gamma_ot"
    if task_blueprint == "geo_opt":
        if system_profile == "bulk_3d_nonmetal":
            return "geo_opt_periodic_gamma_ot" if is_large_cell else "geo_opt_crystal_kpoints"
        if system_profile in {"slab_nonmetal", "slab_metal"}:
            return "geo_opt_slab_xy"
        if system_profile == "interface_nonmetal":
            return "geo_opt_slab_xy" if slab_like else "geo_opt_periodic_gamma_ot"
        return None
    if task_blueprint == "cell_opt_bulk":
        if system_profile == "bulk_3d_nonmetal":
            return "cell_opt_crystal_kpoints"
        if system_profile == "liquid_amorphous":
            return "cell_opt_crystal_kpoints"
        return None
    if task_blueprint == "md_nve":
        if system_profile in {"bulk_3d_nonmetal", "interface_nonmetal", "liquid_amorphous", "slab_nonmetal"}:
            return "aimd_nve_gamma"
        return None
    if task_blueprint == "md_nvt":
        if system_profile in {"bulk_3d_nonmetal", "interface_nonmetal", "liquid_amorphous", "slab_nonmetal"}:
            return "aimd_nvt_gamma"
        return None
    if task_blueprint == "md_npt_i":
        if system_profile in {"bulk_3d_nonmetal", "liquid_amorphous"}:
            return "aimd_npt_i_gamma"
        return None
    if task_blueprint == "vib":
        return "vibrational_analysis_molecule" if system_profile == "molecule_0d" else None
    if task_blueprint == "dos_pdos":
        if system_profile == "molecule_0d":
            return None
        return "pdos_gamma_supercell"
    if task_blueprint == "band_path":
        if system_profile in {"bulk_3d_nonmetal", "bulk_3d_metal", "slab_nonmetal", "slab_metal", "interface_nonmetal", "interface_metal"}:
            return "band_structure_kpath"
    return None


def _builder_alternatives(
    system_profile: str,
    task_blueprint: str,
    *,
    status: str,
    material_profile: str,
) -> list[dict[str, str]]:
    alternatives: list[dict[str, str]] = []
    if status == "blocked" and task_blueprint == "vib":
        alternatives.append({"task_blueprint": "geo_opt", "reason": "Periodic structures currently need a dedicated geometry/static workflow instead of the molecular vibration template."})
    if status == "risky" and task_blueprint == "dos_pdos":
        alternatives.append({"task_blueprint": "energy_force", "reason": "Run a converged static workflow first if the uploaded cell is still small or not yet a production supercell."})
    if status == "risky" and system_profile.startswith("interface"):
        alternatives.append({"task_blueprint": "geo_opt", "reason": "A structure-specific slab or large-cell relax is often a safer first step before the current reused workflow."})
    if material_profile in {"metallic_risk", "f_element_correlated"} and task_blueprint in {"energy", "energy_force"}:
        alternatives.append({"task_blueprint": "geo_opt", "reason": "If you need a relaxed structure first, switch to a geometry workflow and confirm the electronic treatment manually."})
    return alternatives


def _task_blueprint_for_task_id(task_id: str) -> str:
    if task_id in {"sp_periodic_gamma_ot", "sp_periodic_kpoints_smearing"}:
        return "energy_force"
    if task_id in {"geo_opt_periodic_gamma_ot", "geo_opt_crystal_kpoints", "geo_opt_slab_xy"}:
        return "geo_opt"
    if task_id == "cell_opt_crystal_kpoints":
        return "cell_opt_bulk"
    if task_id == "aimd_nve_gamma":
        return "md_nve"
    if task_id == "aimd_nvt_gamma":
        return "md_nvt"
    if task_id == "aimd_npt_i_gamma":
        return "md_npt_i"
    if task_id == "band_structure_kpath":
        return "band_path"
    if task_id == "pdos_gamma_supercell":
        return "dos_pdos"
    if task_id == "vibrational_analysis_molecule":
        return "vib"
    return "energy_force"


def _normalize_workflow_blueprint(value: str | None) -> str:
    raw = str(value or "").strip()
    if not raw or raw == "none":
        return "none"
    return raw


def _normalize_downstream_goal(value: str | None) -> str:
    raw = str(value or "").strip().lower()
    return raw if raw in _DOWNSTREAM_GOAL_LABELS else "none"


def build_workflow_plan(
    repository: Cp2kTaskRepository,
    *,
    task_id: str,
    current_task_blueprint: str,
    previous_task_blueprint: str | None,
    downstream_goal: str | None,
    system_profile: str,
    material_profile: str,
) -> WorkflowPlan:
    previous_step = _normalize_workflow_blueprint(previous_task_blueprint)
    goal = _normalize_downstream_goal(downstream_goal)
    previous_kind = previous_step
    current_kind = current_task_blueprint
    reasons: list[str] = []
    warnings: list[str] = []
    todos: list[str] = []
    inheritance: list[str] = []
    recommended_patch_ids: list[str] = []
    planned_patch_ids: list[str] = []
    next_steps: list[dict[str, str]] = []
    restart_mode = "independent"

    if previous_kind != "none":
        reasons.append(f"Previous workflow step recorded as {previous_kind}.")
    if previous_kind != "none" and previous_kind.startswith("md_") and current_kind.startswith("md_"):
        restart_mode = "exact_resume"
        inheritance = ["POS", "CELL", "VEL", "COUNTERS", "THERMOSTAT"]
        if current_kind == "md_npt_i" or previous_kind == "md_npt_i":
            inheritance.append("BAROSTAT")
        reasons.append("MD to MD continuation should preserve the full CP2K restart state.")
        recommended_patch_ids.extend(["ext_restart", "restart_history"])
    elif previous_kind != "none" and previous_kind.startswith("md_") and current_kind in {"energy", "energy_force", "dos_pdos", "band_path", "charges_cubes", "mo_molden", "vib"}:
        restart_mode = "snapshot_export"
        inheritance = ["POS", "CELL"]
        reasons.append("MD to static/property workflows should carry representative structures, not thermostat or counter state.")
        warnings.append("Do not propagate VEL / COUNTERS / THERMOSTAT / BAROSTAT into static post-processing.")
        recommended_patch_ids.append("md_output_pack")
        todos.append("Choose representative snapshot(s) before the static relabel / post-analysis step.")
    elif previous_kind in {"geo_opt", "cell_opt_bulk", "cell_opt_slab"} and current_kind in {"energy", "energy_force", "dos_pdos", "band_path", "charges_cubes", "mo_molden", "vib"}:
        restart_mode = "structure_only_restart"
        inheritance = ["POS", "CELL"]
        reasons.append("Optimization/property chains should restart from the converged geometry, and often from the final cell as well.")
        recommended_patch_ids.append("restart_wfn")
        if current_kind in {"dos_pdos", "band_path", "charges_cubes", "mo_molden"}:
            warnings.append("A final static checkpoint is usually safer than adding analysis PRINT blocks directly onto the optimization task.")
            next_steps.append({"task_blueprint": "energy_force", "reason": "Run a final static checkpoint before the property analysis step."})
    elif previous_kind != "none" and current_kind in {"energy", "energy_force", "dos_pdos", "band_path", "charges_cubes", "mo_molden"}:
        restart_mode = "warm_electronic_restart"
        inheritance = ["WFN"]
        reasons.append("Static-to-static chains can often reuse the wavefunction when the electronic settings remain compatible.")
        recommended_patch_ids.append("restart_wfn")
        todos.append("Re-check k-points, smearing, spin, and basis compatibility before reusing the wavefunction.")

    if goal == "final_static":
        next_steps.append({"task_blueprint": "energy_force", "reason": "Use a final static checkpoint as the stable bridge to later analysis tasks."})
    elif goal == "dos_pdos":
        if current_kind in {"geo_opt", "cell_opt_bulk", "cell_opt_slab"}:
            next_steps.append({"task_blueprint": "energy_force", "reason": "Stand up a final static checkpoint before DOS / PDOS."})
        next_steps.append({"task_blueprint": "dos_pdos", "reason": "Enable DOS / PDOS in a dedicated static workflow with enough virtual states."})
        recommended_patch_ids.append("extra_virtuals")
    elif goal == "band_path":
        if current_kind in {"geo_opt", "cell_opt_bulk", "cell_opt_slab"}:
            next_steps.append({"task_blueprint": "energy_force", "reason": "Use a final static checkpoint before band-structure output."})
        next_steps.append({"task_blueprint": "band_path", "reason": "Generate band structure from the optimized or standardized periodic cell."})
        recommended_patch_ids.append("extra_virtuals")
        todos.append("Confirm or regenerate the high-symmetry k-path for the actual lattice you want to report.")
    elif goal == "charges":
        if current_kind in {"geo_opt", "cell_opt_bulk", "cell_opt_slab"}:
            next_steps.append({"task_blueprint": "energy_force", "reason": "Use a final static checkpoint before charge or cube analysis."})
        next_steps.append({"task_blueprint": "charges_cubes", "reason": "Attach charge-analysis and cube PRINT blocks to a dedicated static step."})
        planned_patch_ids.extend(["charges_patch", "cubes"])
    elif goal == "mo_molden":
        if current_kind in {"geo_opt", "cell_opt_bulk", "cell_opt_slab"}:
            next_steps.append({"task_blueprint": "energy_force", "reason": "Use a final static checkpoint before MO / Molden output."})
        next_steps.append({"task_blueprint": "mo_molden", "reason": "Emit Molden / MO output from a dedicated converged static state."})
        planned_patch_ids.append("mo_molden_patch")
        recommended_patch_ids.append("extra_virtuals")
    elif goal == "ml_labels":
        if current_kind.startswith("md_"):
            reasons.append("Current AIMD output should preserve enough trajectory/restart information for later snapshot relabeling.")
            recommended_patch_ids.extend(["md_output_pack", "restart_history"])
            next_steps.append({"task_blueprint": "energy_force", "reason": "Relabel selected snapshots with a consistent static single-point workflow."})
        else:
            warnings.append("ML labels are usually generated from representative snapshots, not directly from the current non-MD task.")

    if material_profile in {"metallic_risk", "f_element_correlated"} and "restart_wfn" in recommended_patch_ids:
        warnings.append("Warm wavefunction restarts are more fragile if you later change smearing, spin, k-points, or correlated-electron settings.")
    if current_kind == "vib" and goal != "none":
        warnings.append("Vibrational analyses are usually sink tasks. Treat downstream workflows as new calculations from the same optimized structure.")

    task_spec = repository.get_task_spec(task_id)
    return WorkflowPlan(
        previous_task_blueprint=previous_kind,
        previous_task_label=previous_kind if previous_kind == "none" else previous_kind.upper(),
        current_task_blueprint=current_kind,
        current_task_label=current_kind.upper(),
        downstream_goal=goal,
        downstream_goal_label=_DOWNSTREAM_GOAL_LABELS[goal],
        restart_mode=restart_mode,
        restart_mode_label=_WORKFLOW_RESTART_LABELS[restart_mode],
        inheritance=inheritance,
        reasons=reasons,
        warnings=warnings,
        todos=todos,
        recommended_patch_ids=list(dict.fromkeys(recommended_patch_ids)),
        planned_patch_ids=list(dict.fromkeys(planned_patch_ids)),
        next_steps=[WorkflowStepPlan(**item) for item in next_steps],
        resume_level=task_spec.restart.resume_level,
        system_profile=system_profile,
    )


def _build_workflow_plan(
    repository: Cp2kTaskRepository,
    *,
    task_id: str,
    current_task_blueprint: str,
    previous_task_blueprint: str | None,
    downstream_goal: str | None,
    system_profile: str,
    material_profile: str,
) -> dict[str, Any]:
    return build_workflow_plan(
        repository,
        task_id=task_id,
        current_task_blueprint=current_task_blueprint,
        previous_task_blueprint=previous_task_blueprint,
        downstream_goal=downstream_goal,
        system_profile=system_profile,
        material_profile=material_profile,
    ).as_dict()


def build_output_bundles(
    repository: Cp2kTaskRepository,
    *,
    task_id: str,
    payload: Mapping[str, Any],
    current_task_blueprint: str,
    workflow_plan: Mapping[str, Any],
    policy_output: Mapping[str, Any] | None = None,
) -> OutputBundles:
    task_spec = repository.get_task_spec(task_id)
    current_outputs = [
        OutputArtifactSpec(
            path=render_pack_string(item.path, dict(payload)),
            required=item.required,
            glob=item.glob,
            produced_by=item.produced_by,
            parser=item.parser,
            purpose=item.purpose,
        )
        for item in task_spec.outputs.files
    ]
    current_continuity = OutputFileGroup(
        required=list(
            dict.fromkeys(
                [render_pack_string(item, dict(payload)) for item in task_spec.file_roles.continuity_files.required]
                + [render_pack_string(item, dict(payload)) for item in task_spec.restart.primary_files]
            )
        ),
        preferred=list(
            dict.fromkeys(
                [render_pack_string(item, dict(payload)) for item in task_spec.file_roles.continuity_files.preferred]
                + [render_pack_string(item, dict(payload)) for item in task_spec.restart.fallback_files]
            )
        ),
    )
    current_analysis = OutputFileGroup(
        required=[render_pack_string(item, dict(payload)) for item in task_spec.file_roles.analysis_files.required],
        preferred=[render_pack_string(item, dict(payload)) for item in task_spec.file_roles.analysis_files.preferred],
    )
    goal = str(workflow_plan.get("downstream_goal") or "none")
    next_task_outputs = _downstream_expected_outputs(goal, project=str(payload.get("PROJECT") or task_id))
    handoff = HandoffBundle(
        restart_mode=workflow_plan.get("restart_mode"),
        inheritance=list(workflow_plan.get("inheritance") or []),
        required_from_current_step=list(dict.fromkeys(current_continuity.required + current_analysis.required)),
        preferred_from_current_step=list(dict.fromkeys(current_continuity.preferred + current_analysis.preferred)),
    )
    if current_task_blueprint.startswith("md_"):
        handoff = HandoffBundle(
            restart_mode=handoff.restart_mode,
            inheritance=handoff.inheritance,
            required_from_current_step=handoff.required_from_current_step,
            preferred_from_current_step=handoff.preferred_from_current_step,
            recommended_current_task_bundle="md_output_pack",
        )
    elif current_task_blueprint in {"geo_opt", "cell_opt_bulk", "cell_opt_slab"}:
        handoff = HandoffBundle(
            restart_mode=handoff.restart_mode,
            inheritance=handoff.inheritance,
            required_from_current_step=handoff.required_from_current_step,
            preferred_from_current_step=handoff.preferred_from_current_step,
            recommended_current_task_bundle="optimization_checkpoint",
        )
    else:
        handoff = HandoffBundle(
            restart_mode=handoff.restart_mode,
            inheritance=handoff.inheritance,
            required_from_current_step=handoff.required_from_current_step,
            preferred_from_current_step=handoff.preferred_from_current_step,
            recommended_current_task_bundle="static_checkpoint",
        )

    required_bundle, continuation_bundle, analysis_bundle = _build_print_bundle_plans(
        task_spec=task_spec,
        current_outputs=current_outputs,
        continuity_files=current_continuity,
        analysis_files=current_analysis,
        workflow_plan=workflow_plan,
        next_task_outputs=next_task_outputs,
        policy_output=policy_output,
    )
    return OutputBundles(
        current_task=TaskOutputBundle(
            task_id=task_id,
            outputs=current_outputs,
            continuity_files=current_continuity,
            analysis_files=current_analysis,
        ),
        handoff=handoff,
        next_task_expected_outputs=next_task_outputs,
        required_print_bundle=required_bundle,
        continuation_print_bundle=continuation_bundle,
        analysis_print_bundle=analysis_bundle,
    )


def _build_output_bundles(
    repository: Cp2kTaskRepository,
    *,
    task_id: str,
    payload: Mapping[str, Any],
    current_task_blueprint: str,
    workflow_plan: Mapping[str, Any],
    policy_output: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    return build_output_bundles(
        repository,
        task_id=task_id,
        payload=payload,
        current_task_blueprint=current_task_blueprint,
        workflow_plan=workflow_plan,
        policy_output=policy_output,
    ).as_dict()


def _build_print_bundle_plans(
    *,
    task_spec: Any,
    current_outputs: list[OutputArtifactSpec],
    continuity_files: OutputFileGroup,
    analysis_files: OutputFileGroup,
    workflow_plan: Mapping[str, Any],
    next_task_outputs: list[ExpectedOutput],
    policy_output: Mapping[str, Any] | None,
) -> tuple[PrintBundlePlan, PrintBundlePlan, PrintBundlePlan]:
    all_settings = list(dict.fromkeys(task_spec.input_file_settings_that_enable_outputs))
    continuation_settings = _continuation_print_settings(all_settings)
    required_settings = [item for item in all_settings if item not in continuation_settings]
    goal = str(workflow_plan.get("downstream_goal") or "none")
    analysis_settings = _analysis_print_settings_for_goal(goal)
    policy_bundle = _policy_analysis_bundle_plan(policy_output)
    if policy_bundle.get("settings"):
        analysis_settings = list(policy_bundle["settings"])
    required_files = [item.path for item in current_outputs if item.required]
    continuation_files_list = list(dict.fromkeys(continuity_files.required + continuity_files.preferred))
    analysis_files_list = [item.artifact for item in next_task_outputs if item.kind == "print"]
    if not analysis_files_list:
        analysis_files_list = list(dict.fromkeys(analysis_files.required + analysis_files.preferred))
    required_bundle = PrintBundlePlan(
        bundle_id="required_print_bundle",
        label="Required print bundle",
        settings=required_settings,
        files=required_files,
        reasons=["Keeps the canonical task outputs and monitor-facing files enabled for the current task."],
    )
    continuation_bundle = PrintBundlePlan(
        bundle_id="continuation_print_bundle",
        label="Continuation print bundle",
        settings=continuation_settings,
        files=continuation_files_list,
        reasons=[
            "Preserves restart and handoff artifacts needed for retry, continuation, or workflow chaining.",
        ],
    )
    analysis_bundle = PrintBundlePlan(
        bundle_id="analysis_print_bundle",
        label="Analysis print bundle",
        settings=analysis_settings,
        files=analysis_files_list,
        reasons=list(policy_bundle.get("reasons") or _analysis_bundle_reasons(goal)),
        requirements=[
            BundleRequirement(
                code=str(item.get("code") or ""),
                kind=str(item.get("kind") or ""),
                message=str(item.get("message") or ""),
                parameter=item.get("parameter"),
                requested_value=item.get("requested_value"),
                blocking=bool(item.get("blocking", False)),
            )
            for item in (policy_bundle.get("requirements") or [])
            if isinstance(item, Mapping)
        ],
        apply_now=bool(policy_bundle.get("apply_now", False)),
    )
    return required_bundle, continuation_bundle, analysis_bundle


def _policy_analysis_bundle_plan(policy_output: Mapping[str, Any] | None) -> dict[str, Any]:
    if not isinstance(policy_output, Mapping):
        return {}
    bundles = policy_output.get("output_bundles")
    if not isinstance(bundles, Mapping):
        return {}
    bundle = bundles.get("analysis_print_bundle")
    return dict(bundle) if isinstance(bundle, Mapping) else {}


def _continuation_print_settings(settings: list[str]) -> list[str]:
    keywords = ("RESTART", "FORCE_LAST")
    return [item for item in settings if any(keyword in item for keyword in keywords)]


def _analysis_print_settings_for_goal(goal: str) -> list[str]:
    mapping = {
        "dos_pdos": ["FORCE_EVAL/DFT/PRINT/DOS", "FORCE_EVAL/DFT/PRINT/PDOS"],
        "band_path": ["FORCE_EVAL/DFT/PRINT/BAND_STRUCTURE"],
        "charges": [
            "FORCE_EVAL/DFT/PRINT/HIRSHFELD",
            "FORCE_EVAL/DFT/PRINT/MULLIKEN",
            "FORCE_EVAL/DFT/PRINT/LOWDIN",
            "FORCE_EVAL/DFT/PRINT/TOT_DENSITY_CUBE",
            "FORCE_EVAL/DFT/PRINT/ELF_CUBE",
            "FORCE_EVAL/DFT/PRINT/MO_CUBES",
        ],
        "mo_molden": ["FORCE_EVAL/DFT/PRINT/MO_MOLDEN"],
    }
    return list(mapping.get(goal, []))


def _analysis_bundle_reasons(goal: str) -> list[str]:
    if goal == "dos_pdos":
        return ["Enable DOS / PDOS only in the downstream static step where extra virtual states are already planned."]
    if goal == "band_path":
        return ["Keep band-path output isolated in a dedicated downstream task so the canonical current task stays minimal."]
    if goal == "charges":
        return ["Charge-analysis and cube exports are treated as downstream analysis bundles rather than default current-task output."]
    if goal == "mo_molden":
        return ["MO / Molden export is modeled as an analysis-only downstream bundle."]
    if goal == "ml_labels":
        return ["Snapshot relabeling should happen in later dedicated static tasks, not by bloating the current task with extra analysis output."]
    return ["No downstream analysis print bundle is requested."]


def _downstream_expected_outputs(goal: str, *, project: str) -> list[ExpectedOutput]:
    if goal == "final_static":
        return [
            ExpectedOutput(kind="output", artifact=f"{project}.out", reason="Static checkpoint main output."),
            ExpectedOutput(kind="output", artifact=f"{project}-forces.dat", reason="Static force export for downstream comparisons and validation."),
            ExpectedOutput(kind="restart", artifact=f"{project}.wfn", reason="Optional warm-start wavefunction for later static/property steps."),
        ]
    if goal == "dos_pdos":
        return [
            ExpectedOutput(kind="print", artifact="DOS / PDOS", reason="Dedicated DOS/PDOS print blocks should be enabled in the downstream static step."),
            ExpectedOutput(kind="parameter", artifact="ADDED_MOS / NLUMO", reason="Virtual states must be available for the conduction region."),
        ]
    if goal == "band_path":
        return [
            ExpectedOutput(kind="print", artifact="BAND_STRUCTURE", reason="Band-path output belongs in a dedicated static step."),
            ExpectedOutput(kind="parameter", artifact="BAND_ADDED_MOS", reason="Band output often needs extra unoccupied states."),
            ExpectedOutput(kind="todo", artifact="High-symmetry k-path", reason="Confirm the actual path for the reported cell."),
        ]
    if goal == "charges":
        return [
            ExpectedOutput(kind="print", artifact="HIRSHFELD / MULLIKEN / LOWDIN", reason="Charge-analysis blocks belong in the downstream static step."),
            ExpectedOutput(kind="print", artifact="TOT_DENSITY_CUBE / ELF_CUBE / MO_CUBES", reason="Cube outputs should be enabled only when needed for the downstream analysis."),
        ]
    if goal == "mo_molden":
        return [
            ExpectedOutput(kind="print", artifact="MO_MOLDEN", reason="Molden output belongs in the downstream static step."),
            ExpectedOutput(kind="parameter", artifact="ADDED_MOS or OT_NLUMO", reason="MO export often needs extra virtual orbitals."),
        ]
    if goal == "ml_labels":
        return [
            ExpectedOutput(kind="current_task", artifact="trajectory / forces / restart-history", reason="Current AIMD should preserve enough information for snapshot selection and recovery."),
            ExpectedOutput(kind="next_task", artifact="ENERGY_FORCE labels", reason="Representative snapshots should later be relabeled with a consistent static workflow."),
        ]
    return []


def _builder_patch_overrides(
    *,
    patch_ids: list[str],
    system_profile: str,
    task_blueprint: str,
    resolved_task_id: str,
    upload: "_UploadedStructure",
) -> tuple[dict[str, Any], list[str], dict[str, str]]:
    overrides: dict[str, Any] = {}
    warnings: list[str] = []
    provenance: dict[str, str] = {}

    def set_override(name: str, value: Any, source: str) -> None:
        overrides[name] = value
        provenance[name.upper()] = source

    patch_set = list(dict.fromkeys(patch_ids))
    if "d3bj" in patch_set and "d4" in patch_set:
        warnings.append("Both D3(BJ) and D4 were selected; D4 takes precedence in the rendered input.")
    if "tight_mgrid" in patch_set:
        set_override("CUTOFF_RY", max(int(overrides.get("CUTOFF_RY", 0) or 0), 800), "patch:tight_mgrid")
        set_override("REL_CUTOFF_RY", max(int(overrides.get("REL_CUTOFF_RY", 0) or 0), 80), "patch:tight_mgrid")
    if "d4" in patch_set:
        set_override("VDW_BLOCK_OPTIONAL", _vdw_patch_block("d4"), "patch:d4")
    elif "d3bj" in patch_set:
        set_override("VDW_BLOCK_OPTIONAL", _vdw_patch_block("d3bj"), "patch:d3bj")
    if "spin_uks" in patch_set:
        set_override("UKS", "T", "patch:spin_uks")
        warnings.append("UKS was enabled by the builder patch. Please confirm the physically correct multiplicity before submit.")
    if "restart_wfn" in patch_set:
        set_override("SCF_GUESS", "RESTART", "patch:restart_wfn")
    if "extra_virtuals" in patch_set:
        set_override("ADDED_MOS", 64, "patch:extra_virtuals")
        set_override("BAND_ADDED_MOS", 64, "patch:extra_virtuals")
    if "csvr_fast" in patch_set:
        if task_blueprint in {"md_nvt", "md_npt_i"}:
            set_override("THERMO_TIMECON_FS", 10.0, "patch:csvr_fast")
        else:
            warnings.append("CSVR-fast patch was ignored because the current task is not a thermostatted AIMD workflow.")
    if "keep_symmetry" in patch_set:
        if resolved_task_id == "cell_opt_crystal_kpoints":
            set_override("KEEP_SYMMETRY", "T", "patch:keep_symmetry")
        else:
            warnings.append("Keep-symmetry patch was ignored because the resolved task is not the bulk cell-optimization workflow.")
    if "dipole" in patch_set:
        if system_profile.startswith("slab") or system_profile.startswith("interface"):
            set_override("SURFACE_DIPOLE_BLOCK_OPTIONAL", "SURFACE_DIPOLE_CORRECTION T\nSURF_DIP_DIR Z", "patch:dipole")
        else:
            warnings.append("Dipole patch was ignored because the current builder system is not slab/interface-like.")
    if "fixed_atoms" in patch_set:
        if task_blueprint in {"geo_opt", "cell_opt_bulk", "cell_opt_slab", "md_nve", "md_nvt", "md_npt_i", "md_npt_f"} and (
            system_profile.startswith("slab") or system_profile.startswith("interface")
        ):
            indices = _fixed_atom_indices(upload)
            if indices:
                index_text = " ".join(str(item) for item in indices)
                set_override(
                    "MOTION_CONSTRAINT_BLOCK_OPTIONAL",
                    "&CONSTRAINT\n  &FIXED_ATOMS\n    COMPONENTS_TO_FIX XYZ\n    LIST " + index_text + "\n  &END FIXED_ATOMS\n&END CONSTRAINT",
                    "patch:fixed_atoms",
                )
                warnings.append(f"Fixed-atoms patch auto-selected the lowest {len(indices)} atom(s). Please confirm the constrained layer before submit.")
            else:
                warnings.append("Fixed-atoms patch was ignored because a stable bottom-layer heuristic could not be determined.")
        else:
            warnings.append("Fixed-atoms patch was ignored because the current combination is not a slab/interface motion workflow.")
    for patch_id in patch_set:
        if patch_id in {"charges_patch", "cubes"}:
            warnings.append(f"Patch {patch_id} is planned for a later phase and is not applied yet.")
    return overrides, warnings, provenance


def _vdw_patch_block(kind: str) -> str:
    if kind == "d4":
        return (
            "&VDW_POTENTIAL\n"
            "  POTENTIAL_TYPE PAIR_POTENTIAL\n"
            "  &PAIR_POTENTIAL\n"
            "    TYPE DFTD4\n"
            "    REFERENCE_FUNCTIONAL PBE\n"
            "    R_CUTOFF 15\n"
            "  &END PAIR_POTENTIAL\n"
            "&END VDW_POTENTIAL"
        )
    return (
        "&VDW_POTENTIAL\n"
        "  POTENTIAL_TYPE PAIR_POTENTIAL\n"
        "  &PAIR_POTENTIAL\n"
        "    TYPE DFTD3(BJ)\n"
        "    PARAMETER_FILE_NAME dftd3.dat\n"
        "    REFERENCE_FUNCTIONAL PBE\n"
        "    R_CUTOFF 15\n"
        "  &END PAIR_POTENTIAL\n"
        "&END VDW_POTENTIAL"
    )


def _fixed_atom_indices(upload: "_UploadedStructure") -> list[int]:
    if not upload.positions:
        return []
    z_values = [float(item[2]) for item in upload.positions]
    z_min = min(z_values)
    z_max = max(z_values)
    span = z_max - z_min
    if span <= 1.0e-8:
        return [1]
    threshold = z_min + max(0.6, span * 0.2)
    indices = [index + 1 for index, value in enumerate(z_values) if value <= threshold]
    if len(indices) == len(z_values):
        return indices[: max(1, min(4, len(indices) // 2 or 1))]
    return indices

_EDITABLE_PARAMETER_KINDS: dict[str, str] = {
    "CHARGE": "int",
    "MULTIPLICITY": "int",
    "UKS": "bool",
    "CUTOFF_RY": "int",
    "REL_CUTOFF_RY": "int",
    "EPS_SCF": "float",
    "MAX_SCF": "int",
    "KX": "int",
    "KY": "int",
    "KZ": "int",
    "ADDED_MOS": "int",
    "BAND_ADDED_MOS": "int",
    "ELEC_TEMP_K": "int",
    "MD_STEPS": "int",
    "TIMESTEP_FS": "float",
    "TEMPERATURE_K": "float",
    "THERMO_TIMECON_FS": "float",
    "THERMOSTAT_TYPE": "text",
    "BARO_TIMECON_FS": "float",
    "PRESSURE_BAR": "float",
    "OT_MINIMIZER": "text",
    "OT_LINESEARCH": "text",
    "OUTER_EPS_SCF": "float",
    "OUTER_MAX_SCF": "int",
    "MIXING_METHOD": "text",
    "MIXING_ALPHA": "float",
    "MIXING_BETA": "float",
    "MIXING_NBROYDEN": "int",
    "OPTIMIZER": "text",
    "SCF_SMEAR_METHOD": "text",
    "NOSE_LENGTH": "int",
    "NOSE_MTS": "int",
    "NOSE_YOSHIDA": "int",
    "MAX_GEO_ITER": "int",
    "MAX_CELL_ITER": "int",
}

_ALLOWED_PARAMETER_OVERRIDE_KINDS: dict[str, str] = {
    **_EDITABLE_PARAMETER_KINDS,
    **_INTERNAL_PARAMETER_OVERRIDE_KINDS,
}

_F_ELEMENT_SET = {
    "La", "Ce", "Pr", "Nd", "Pm", "Sm", "Eu", "Gd", "Tb", "Dy", "Ho", "Er", "Tm", "Yb", "Lu",
    "Ac", "Th", "Pa", "U", "Np", "Pu", "Am", "Cm", "Bk", "Cf", "Es", "Fm", "Md", "No", "Lr",
}

_CORRELATED_F_ELEMENT_SET = _F_ELEMENT_SET - {"La", "Lu"}

_TRANSITION_METAL_SET = {
    "Sc", "Ti", "V", "Cr", "Mn", "Fe", "Co", "Ni", "Cu", "Zn",
    "Y", "Zr", "Nb", "Mo", "Tc", "Ru", "Rh", "Pd", "Ag", "Cd",
    "Hf", "Ta", "W", "Re", "Os", "Ir", "Pt", "Au", "Hg",
}

_LOW_METALLIC_RISK_TRANSITION_METAL_SET = {"Sc", "Y", "Ti", "Zr", "Hf", "Nb", "Ta"}
_IONIC_COUNTERCATION_SET = {
    "Li", "Na", "K", "Rb", "Cs",
    "Be", "Mg", "Ca", "Sr", "Ba",
    "Al", "Ga", "In", "Tl",
    "La", "Ce", "Pr", "Nd", "Sm", "Gd", "Y",
}


_PARAMETER_REFERENCE_NOTES: tuple[dict[str, str], ...] = (
    {
        "label": "CP2K Quickstep review (2020)",
        "url": "https://doi.org/10.1063/5.0007045",
        "note": "General Quickstep/GPW workflow background used for the default PBE + GPW setup.",
    },
    {
        "label": "MOLOPT basis family",
        "url": "https://doi.org/10.1063/1.2770708",
        "note": "MOLOPT basis sets are a standard starting point for condensed-phase CP2K work.",
    },
    {
        "label": "GTH pseudopotentials",
        "url": "https://doi.org/10.1103/PhysRevB.54.1703",
        "note": "GTH pseudopotentials are the baseline pseudopotential family used by the generated KIND blocks.",
    },
    {
        "label": "CP2K OT manual",
        "url": "https://manual.cp2k.org/cp2k-2024_1-branch/CP2K_INPUT/FORCE_EVAL/DFT/SCF/OT.html",
        "note": "OT is efficient for well-behaved insulating large-cell cases and is not recommended for metallic smearing-style SCF.",
    },
    {
        "label": "CP2K KPOINTS manual",
        "url": "https://manual.cp2k.org/cp2k-2024_1-branch/CP2K_INPUT/FORCE_EVAL/DFT/KPOINTS.html",
        "note": "The automatic k-mesh and Monkhorst-Pack defaults are intended as editable starting points.",
    },
)


_DEFAULT_KIND_LIBRARY: dict[str, dict[str, str]] = {
    "Ag": {"basis_set": "DZVP-MOLOPT-SR-GTH-q11", "potential": "GTH-PBE-q11"},
    "Al": {"basis_set": "DZVP-MOLOPT-SR-GTH-q3", "potential": "GTH-PBE-q3"},
    "Ar": {"basis_set": "DZVP-MOLOPT-SR-GTH-q8", "potential": "GTH-PBE-q8"},
    "As": {"basis_set": "DZVP-MOLOPT-SR-GTH-q5", "potential": "GTH-PBE-q5"},
    "At": {"basis_set": "DZVP-MOLOPT-SR-GTH-q7", "potential": "GTH-PBE-q7"},
    "Au": {"basis_set": "DZVP-MOLOPT-SR-GTH-q11", "potential": "GTH-PBE-q11"},
    "B": {"basis_set": "DZVP-MOLOPT-SR-GTH-q3", "potential": "GTH-PBE-q3"},
    "Ba": {"basis_set": "DZVP-MOLOPT-SR-GTH-q10", "potential": "GTH-PBE-q10"},
    "Be": {"basis_set": "DZVP-MOLOPT-SR-GTH-q4", "potential": "GTH-PBE-q4"},
    "Br": {"basis_set": "DZVP-MOLOPT-SR-GTH-q7", "potential": "GTH-PBE-q7"},
    "C": {"basis_set": "DZVP-MOLOPT-SR-GTH-q4", "potential": "GTH-PBE-q4"},
    "Ca": {"basis_set": "DZVP-MOLOPT-SR-GTH-q10", "potential": "GTH-PBE-q10"},
    "Cd": {"basis_set": "DZVP-MOLOPT-SR-GTH-q12", "potential": "GTH-PBE-q12"},
    "Cl": {"basis_set": "DZVP-MOLOPT-SR-GTH-q7", "potential": "GTH-PBE-q7"},
    "Co": {"basis_set": "DZVP-MOLOPT-SR-GTH-q17", "potential": "GTH-PBE-q17"},
    "Cr": {"basis_set": "DZVP-MOLOPT-SR-GTH-q14", "potential": "GTH-PBE-q14"},
    "Cs": {"basis_set": "DZVP-MOLOPT-SR-GTH-q9", "potential": "GTH-PBE-q9"},
    "Cu": {"basis_set": "DZVP-MOLOPT-SR-GTH-q11", "potential": "GTH-PBE-q11"},
    "F": {"basis_set": "DZVP-MOLOPT-SR-GTH-q7", "potential": "GTH-PBE-q7"},
    "Fe": {"basis_set": "DZVP-MOLOPT-SR-GTH-q16", "potential": "GTH-PBE-q16"},
    "Ga": {"basis_set": "DZVP-MOLOPT-SR-GTH-q13", "potential": "GTH-PBE-q13"},
    "Ge": {"basis_set": "DZVP-MOLOPT-SR-GTH-q4", "potential": "GTH-PBE-q4"},
    "H": {"basis_set": "DZVP-MOLOPT-SR-GTH-q1", "potential": "GTH-PBE-q1"},
    "He": {"basis_set": "DZVP-MOLOPT-SR-GTH-q2", "potential": "GTH-PBE-q2"},
    "Hf": {"basis_set": "DZVP-MOLOPT-SR-GTH-q12", "potential": "GTH-PBE-q12"},
    "Hg": {"basis_set": "DZVP-MOLOPT-SR-GTH-q12", "potential": "GTH-PBE-q12"},
    "I": {"basis_set": "DZVP-MOLOPT-SR-GTH-q7", "potential": "GTH-PBE-q7"},
    "In": {"basis_set": "DZVP-MOLOPT-SR-GTH-q13", "potential": "GTH-PBE-q13"},
    "Ir": {"basis_set": "DZVP-MOLOPT-SR-GTH-q17", "potential": "GTH-PBE-q17"},
    "K": {"basis_set": "DZVP-MOLOPT-SR-GTH-q9", "potential": "GTH-PBE-q9"},
    "Kr": {"basis_set": "DZVP-MOLOPT-SR-GTH-q8", "potential": "GTH-PBE-q8"},
    "Li": {"basis_set": "DZVP-MOLOPT-SR-GTH-q3", "potential": "GTH-PBE-q3"},
    "Mg": {"basis_set": "DZVP-MOLOPT-SR-GTH-q10", "potential": "GTH-PBE-q10"},
    "Mn": {"basis_set": "DZVP-MOLOPT-SR-GTH-q15", "potential": "GTH-PBE-q15"},
    "Mo": {"basis_set": "DZVP-MOLOPT-SR-GTH-q14", "potential": "GTH-PBE-q14"},
    "N": {"basis_set": "DZVP-MOLOPT-SR-GTH-q5", "potential": "GTH-PBE-q5"},
    "Nb": {"basis_set": "DZVP-MOLOPT-SR-GTH-q13", "potential": "GTH-PBE-q13"},
    "Ne": {"basis_set": "DZVP-MOLOPT-SR-GTH-q8", "potential": "GTH-PBE-q8"},
    "Ni": {"basis_set": "DZVP-MOLOPT-SR-GTH-q18", "potential": "GTH-PBE-q18"},
    "O": {"basis_set": "DZVP-MOLOPT-SR-GTH-q6", "potential": "GTH-PBE-q6"},
    "Os": {"basis_set": "DZVP-MOLOPT-SR-GTH-q16", "potential": "GTH-PBE-q16"},
    "P": {"basis_set": "DZVP-MOLOPT-SR-GTH-q5", "potential": "GTH-PBE-q5"},
    "Po": {"basis_set": "DZVP-MOLOPT-SR-GTH-q6", "potential": "GTH-PBE-q6"},
    "Rb": {"basis_set": "DZVP-MOLOPT-SR-GTH-q9", "potential": "GTH-PBE-q9"},
    "Re": {"basis_set": "DZVP-MOLOPT-SR-GTH-q15", "potential": "GTH-PBE-q15"},
    "Rh": {"basis_set": "DZVP-MOLOPT-SR-GTH-q17", "potential": "GTH-PBE-q17"},
    "Rn": {"basis_set": "DZVP-MOLOPT-SR-GTH-q8", "potential": "GTH-PBE-q8"},
    "Ru": {"basis_set": "DZVP-MOLOPT-SR-GTH-q16", "potential": "GTH-PBE-q16"},
    "S": {"basis_set": "DZVP-MOLOPT-SR-GTH-q6", "potential": "GTH-PBE-q6"},
    "Sb": {"basis_set": "DZVP-MOLOPT-SR-GTH-q5", "potential": "GTH-PBE-q5"},
    "Sc": {"basis_set": "DZVP-MOLOPT-SR-GTH-q11", "potential": "GTH-PBE-q11"},
    "Se": {"basis_set": "DZVP-MOLOPT-SR-GTH-q6", "potential": "GTH-PBE-q6"},
    "Si": {"basis_set": "DZVP-MOLOPT-SR-GTH-q4", "potential": "GTH-PBE-q4"},
    "Sn": {"basis_set": "DZVP-MOLOPT-SR-GTH-q4", "potential": "GTH-PBE-q4"},
    "Sr": {"basis_set": "DZVP-MOLOPT-SR-GTH-q10", "potential": "GTH-PBE-q10"},
    "Ta": {"basis_set": "DZVP-MOLOPT-SR-GTH-q13", "potential": "GTH-PBE-q13"},
    "Tc": {"basis_set": "DZVP-MOLOPT-SR-GTH-q15", "potential": "GTH-PBE-q15"},
    "Te": {"basis_set": "DZVP-MOLOPT-SR-GTH-q6", "potential": "GTH-PBE-q6"},
    "Ti": {"basis_set": "DZVP-MOLOPT-SR-GTH-q12", "potential": "GTH-PBE-q12"},
    "Tl": {"basis_set": "DZVP-MOLOPT-SR-GTH-q13", "potential": "GTH-PBE-q13"},
    "U": {"basis_set": "DZVP-MOLOPT-GTH-q14", "potential": "GTH-PBE-q14"},
    "V": {"basis_set": "DZVP-MOLOPT-SR-GTH-q13", "potential": "GTH-PBE-q13"},
    "W": {"basis_set": "DZVP-MOLOPT-SR-GTH-q14", "potential": "GTH-PBE-q14"},
    "Xe": {"basis_set": "DZVP-MOLOPT-SR-GTH-q8", "potential": "GTH-PBE-q8"},
    "Y": {"basis_set": "DZVP-MOLOPT-SR-GTH-q11", "potential": "GTH-PBE-q11"},
    "Zn": {"basis_set": "DZVP-MOLOPT-SR-GTH-q12", "potential": "GTH-PBE-q12"},
    "Zr": {"basis_set": "DZVP-MOLOPT-SR-GTH-q12", "potential": "GTH-PBE-q12"},
}

_DEFAULT_KIND_LIBRARY.update(
    {
        "La": {"basis_set": "DZVP-MOLOPT-SR-GTH-q11", "basis_file": "BASIS_MOLOPT_UCL", "potential": "GTH-PBE-q11"},
        "Ce": {"basis_set": "DZVP-MOLOPT-SR-GTH-q12", "basis_file": "BASIS_MOLOPT_UCL", "potential": "GTH-PBE-q12"},
        "Pr": {"basis_set": "DZVP-MOLOPT-SR-GTH-q13", "basis_file": "BASIS_MOLOPT_UCL", "potential": "GTH-PBE-q13"},
        "Nd": {"basis_set": "DZVP-MOLOPT-SR-GTH-q14", "basis_file": "BASIS_MOLOPT_UCL", "potential": "GTH-PBE-q14"},
        "Pm": {"basis_set": "DZVP-MOLOPT-SR-GTH-q15", "basis_file": "BASIS_MOLOPT_UCL", "potential": "GTH-PBE-q15"},
        "Sm": {"basis_set": "DZVP-MOLOPT-SR-GTH-q16", "basis_file": "BASIS_MOLOPT_UCL", "potential": "GTH-PBE-q16"},
        "Eu": {"basis_set": "DZVP-MOLOPT-SR-GTH-q17", "basis_file": "BASIS_MOLOPT_UCL", "potential": "GTH-PBE-q17"},
        "Gd": {"basis_set": "DZVP-MOLOPT-SR-GTH-q18", "basis_file": "BASIS_MOLOPT_UCL", "potential": "GTH-PBE-q18"},
        "Tb": {"basis_set": "DZVP-MOLOPT-SR-GTH-q19", "basis_file": "BASIS_MOLOPT_UCL", "potential": "GTH-PBE-q19"},
        "Dy": {"basis_set": "DZVP-MOLOPT-SR-GTH-q20", "basis_file": "BASIS_MOLOPT_UCL", "potential": "GTH-PBE-q20"},
        "Ho": {"basis_set": "DZVP-MOLOPT-SR-GTH-q21", "basis_file": "BASIS_MOLOPT_UCL", "potential": "GTH-PBE-q21"},
        "Er": {"basis_set": "DZVP-MOLOPT-SR-GTH-q22", "basis_file": "BASIS_MOLOPT_UCL", "potential": "GTH-PBE-q22"},
        "Tm": {"basis_set": "DZVP-MOLOPT-SR-GTH-q23", "basis_file": "BASIS_MOLOPT_UCL", "potential": "GTH-PBE-q23"},
        "Yb": {"basis_set": "DZVP-MOLOPT-SR-GTH-q24", "basis_file": "BASIS_MOLOPT_UCL", "potential": "GTH-PBE-q24"},
        "Lu": {"basis_set": "DZVP-MOLOPT-SR-GTH-q25", "basis_file": "BASIS_MOLOPT_UCL", "potential": "GTH-PBE-q25"},
        "Ac": {"basis_set": "DZVP-MOLOPT-GTH-q11", "basis_file": "BASIS_MOLOPT_AcPP1", "potential": "GTH-PBE-q11", "potential_file": "AcPP1_POTENTIALS"},
        "Th": {"basis_set": "DZVP-MOLOPT-GTH-q12", "basis_file": "BASIS_MOLOPT_AcPP1", "potential": "GTH-PBE-q12", "potential_file": "AcPP1_POTENTIALS"},
        "Pa": {"basis_set": "DZVP-MOLOPT-GTH-q13", "basis_file": "BASIS_MOLOPT_AcPP1", "potential": "GTH-PBE-q13", "potential_file": "AcPP1_POTENTIALS"},
        "U": {"basis_set": "DZVP-MOLOPT-GTH-q14", "basis_file": "BASIS_MOLOPT_AcPP1", "potential": "GTH-PBE-q14", "potential_file": "AcPP1_POTENTIALS"},
        "Np": {"basis_set": "DZVP-MOLOPT-GTH-q15", "basis_file": "BASIS_MOLOPT_AcPP1", "potential": "GTH-PBE-q15", "potential_file": "AcPP1_POTENTIALS"},
        "Pu": {"basis_set": "DZVP-MOLOPT-GTH-q16", "basis_file": "BASIS_MOLOPT_AcPP1", "potential": "GTH-PBE-q16", "potential_file": "AcPP1_POTENTIALS"},
        "Am": {"basis_set": "DZVP-MOLOPT-GTH-q17", "basis_file": "BASIS_MOLOPT_AcPP1", "potential": "GTH-PBE-q17", "potential_file": "AcPP1_POTENTIALS"},
        "Cm": {"basis_set": "DZVP-MOLOPT-GTH-q18", "basis_file": "BASIS_MOLOPT_AcPP1", "potential": "GTH-PBE-q18", "potential_file": "AcPP1_POTENTIALS"},
        "Bk": {"basis_set": "DZVP-MOLOPT-GTH-q19", "basis_file": "BASIS_MOLOPT_AcPP1", "potential": "GTH-PBE-q19", "potential_file": "AcPP1_POTENTIALS"},
        "Cf": {"basis_set": "DZVP-MOLOPT-GTH-q20", "basis_file": "BASIS_MOLOPT_AcPP1", "potential": "GTH-PBE-q20", "potential_file": "AcPP1_POTENTIALS"},
        "Es": {"basis_set": "DZVP-MOLOPT-GTH-q21", "basis_file": "BASIS_MOLOPT_AcPP1", "potential": "GTH-PBE-q21", "potential_file": "AcPP1_POTENTIALS"},
        "Fm": {"basis_set": "DZVP-MOLOPT-GTH-q22", "basis_file": "BASIS_MOLOPT_AcPP1", "potential": "GTH-PBE-q22", "potential_file": "AcPP1_POTENTIALS"},
        "Md": {"basis_set": "DZVP-MOLOPT-GTH-q23", "basis_file": "BASIS_MOLOPT_AcPP1", "potential": "GTH-PBE-q23", "potential_file": "AcPP1_POTENTIALS"},
        "No": {"basis_set": "DZVP-MOLOPT-GTH-q24", "basis_file": "BASIS_MOLOPT_AcPP1", "potential": "GTH-PBE-q24", "potential_file": "AcPP1_POTENTIALS"},
        "Lr": {"basis_set": "DZVP-MOLOPT-GTH-q25", "basis_file": "BASIS_MOLOPT_AcPP1", "potential": "GTH-PBE-q25", "potential_file": "AcPP1_POTENTIALS"},
    }
)


class _LiteralYamlDumper(yaml.SafeDumper):
    pass


def _represent_multiline_str(dumper: yaml.SafeDumper, value: str):
    style = "|" if "\n" in value else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style=style)


_LiteralYamlDumper.add_representer(str, _represent_multiline_str)


def _load_uploaded_structure(cif_path: str | Path) -> _UploadedStructure:
    try:
        from ase.io import read as ase_read
    except ModuleNotFoundError as exc:  # pragma: no cover - depends on local env
        raise RuntimeError(
            "ase is required for structure-file-driven CP2K input generation. Install ase>=3.23 to enable this workflow."
        ) from exc

    path = Path(cif_path).expanduser().resolve()
    read_format = _ase_read_format_for_upload(path)
    raw = ase_read(str(path), format=read_format) if read_format else ase_read(str(path))
    atoms = raw[0] if isinstance(raw, list) else raw
    symbols = atoms.get_chemical_symbols()
    unique_symbols = list(dict.fromkeys(symbols))
    positions = [tuple(float(component) for component in vector) for vector in atoms.get_positions()]
    cell_vectors = [tuple(float(component) for component in vector) for vector in atoms.cell.array]
    cell_lengths = [math.sqrt(sum(component * component for component in vector)) for vector in cell_vectors]
    reciprocal_lengths = [0.0, 0.0, 0.0]
    periodic = bool(atoms.cell.rank == 3 and any(bool(flag) for flag in atoms.pbc))
    pymatgen_structure = None
    if periodic:
        try:
            from pymatgen.io.ase import AseAtomsAdaptor

            pymatgen_structure = AseAtomsAdaptor.get_structure(atoms)
            reciprocal_lengths = [float(value) for value in pymatgen_structure.lattice.reciprocal_lattice.abc]
        except ModuleNotFoundError as exc:  # pragma: no cover - depends on local env
            raise RuntimeError(
                "pymatgen is required for structure-file-driven CP2K task preparation. Install pymatgen>=2024.10 to enable this workflow."
            ) from exc
    return _UploadedStructure(
        path=path,
        source_format=_structure_source_format(path),
        atoms=atoms,
        periodic=periodic,
        formula=atoms.get_chemical_formula(),
        symbols=symbols,
        unique_symbols=unique_symbols,
        positions=positions,
        cell_vectors=cell_vectors,
        cell_lengths=cell_lengths,
        reciprocal_lengths=reciprocal_lengths,
        pymatgen_structure=pymatgen_structure,
    )


def _structure_source_format(path: Path) -> str:
    suffix = path.suffix.lower()
    name = path.name.lower()
    if suffix == ".cif":
        return "cif"
    if suffix in {".poscar", ".vasp"} or name in {"poscar", "contcar"}:
        return "poscar"
    return "structure"


def _ase_read_format_for_upload(path: Path) -> str | None:
    source_format = _structure_source_format(path)
    if source_format == "cif":
        return "cif"
    if source_format == "poscar":
        return "vasp"
    return None


def _prepare_structure_for_task(
    task_id: str,
    upload: _UploadedStructure,
) -> tuple[PreparedStructure, dict[str, Any], list[str]]:
    warnings: list[str] = []
    kind_blocks, basis_files, potential_files = _build_kind_blocks(upload.unique_symbols)
    coord_block = _format_coord_block(upload.symbols, upload.positions)
    summary: dict[str, Any] = {
        "formula": upload.formula,
        "natoms": len(upload.positions),
        "source_file": upload.path.name,
        "source_format": upload.source_format,
        "basis_files": list(basis_files),
        "potential_files": list(potential_files),
    }

    if task_id == "vibrational_analysis_molecule":
        box = _molecule_box_lengths(upload.positions)
        summary["periodicity"] = "NONE"
        summary["box_lengths_ang"] = [round(value, 4) for value in box]
        warnings.append(
            "The molecular vibration template ignores CIF periodicity and places the uploaded structure in a padded non-periodic box. Confirm the box size and molecular charge/spin before submit."
        )
        prepared = PreparedStructure(
            kind_blocks=kind_blocks,
            periodicity="NONE",
            coord_block_or_xyz=coord_block,
        )
        summary["box_a"] = box[0]
        summary["box_b"] = box[1]
        summary["box_c"] = box[2]
        return prepared, summary, warnings

    if not upload.periodic:
        raise RuntimeError(
            f"{task_id} expects a periodic structure, but the uploaded file does not define a 3D periodic cell."
        )

    cell_block = _format_cell_block(upload.cell_vectors)
    summary["periodicity"] = "XYZ"
    summary["cell_lengths_ang"] = [round(value, 4) for value in upload.cell_lengths]

    if task_id == "geo_opt_slab_xy":
        order, vacuum_axis = _slab_axis_order(upload.cell_lengths)
        reordered_cell = [upload.cell_vectors[index] for index in order]
        summary["periodicity"] = "XY"
        summary["vacuum_axis"] = _AXIS_LABELS[vacuum_axis]
        summary["cell_lengths_ang"] = [round(upload.cell_lengths[index], 4) for index in order]
        prepared = PreparedStructure(
            coord_block=coord_block,
            kind_blocks=kind_blocks,
            periodicity="XY",
            is_slab=True,
            needs_kpoints=True,
            cell_block_with_vacuum=_format_cell_block(reordered_cell),
        )
        if vacuum_axis != 2:
            warnings.append(
                f"Detected the longest cell vector along {_AXIS_LABELS[vacuum_axis]}; the slab preview reorders the cell so that the non-periodic axis becomes C/Z for CP2K PERIODIC XY."
            )
        if not _derive_structure_profile(upload).slab_like:
            warnings.append(
                "The uploaded cell does not show a very pronounced vacuum direction. Please verify that the slab template is the right choice and check the reordered CELL block before submit."
            )
        return prepared, summary, warnings

    prepared = PreparedStructure(
        cell_block=cell_block,
        coord_block=coord_block,
        kind_blocks=kind_blocks,
        periodicity="XYZ",
        needs_kpoints=task_id in _KPOINT_TASK_IDS,
        is_supercell=task_id == "pdos_gamma_supercell",
    )

    if task_id == "pdos_gamma_supercell":
        prepared = PreparedStructure(
            coord_block=coord_block,
            kind_blocks=kind_blocks,
            periodicity="XYZ",
            is_supercell=True,
            cell_block_supercell=cell_block,
            coord_block_supercell=coord_block,
        )
        warnings.append(
            "The PDOS gamma-supercell template uses the uploaded cell as-is. If you need a Gamma-point DOS workflow, make sure the uploaded CIF is already a sufficiently large supercell."
        )

    if task_id == "band_structure_kpath":
        band_path_block, segment_count = _build_band_path_block(upload)
        prepared = PreparedStructure(
            cell_block=cell_block,
            coord_block=coord_block,
            kind_blocks=kind_blocks,
            periodicity="XYZ",
            needs_kpoints=True,
            band_path_block=band_path_block,
        )
        summary["band_segments"] = segment_count
        warnings.append(
            "The band path was auto-generated from symmetry using pymatgen. Please confirm the k-path and k-mesh before submit, especially for non-standard conventional cells."
        )

    return prepared, summary, warnings


def _recommended_parameters_for_task(
    task_id: str,
    *,
    project: str,
    upload: _UploadedStructure,
    material_profile: dict[str, Any],
    derived_profile: DerivedProfile,
    motherboard: str,
    abstract_contract_family: str,
    workflow_plan: Mapping[str, Any],
    precision_policy: dict[str, Any],
    structure_summary: dict[str, Any],
    warnings: list[str],
    precision_scf_defaults: Mapping[str, Any],
    sampling_defaults: Mapping[str, Any],
    output_parameter_defaults: Mapping[str, Any],
    motion_defaults: Mapping[str, Any],
) -> tuple[dict[str, Any], _ParameterPolicyState]:
    natoms = len(upload.positions)
    periodicity = str(structure_summary.get("periodicity") or "XYZ").strip().upper() or "XYZ"
    params: dict[str, Any] = {
        "PROJECT": project,
        "PRINT_LEVEL": "LOW",
        "CHARGE": 0,
        "MULTIPLICITY": 1,
        "UKS": "F",
        "BASIS_SET_FILE_LINES": _basis_file_lines(structure_summary.get("basis_files")),
        "POTENTIAL_FILE_LINES": _potential_file_lines(structure_summary.get("potential_files")),
        "VDW_BLOCK_OPTIONAL": "",
        "WFN_RESTART_FILE_NAME": f"{project}.wfn",
        "WFN_RESTART_LINE_OPTIONAL": f"WFN_RESTART_FILE_NAME {project}.wfn",
        "POISSON_SOLVER": default_poisson_solver_for_periodicity(periodicity),
    }
    params.update(dict(precision_scf_defaults))
    params.update({key: value for key, value in dict(sampling_defaults).items() if key in {"KX", "KY", "KZ"}})
    params.update(dict(output_parameter_defaults))
    params.update(dict(motion_defaults))
    if "EPS_SCF" in params and "OUTER_EPS_SCF" not in params:
        params["OUTER_EPS_SCF"] = params["EPS_SCF"]
    params.setdefault("OUTER_MAX_SCF", 10)
    structure_summary["target_k_spacing_ang_inv"] = (
        f"{precision_policy['kpoint_spacing_ang_inv']:.2f}"
        if precision_policy["kpoint_spacing_ang_inv"] is not None
        else "Gamma only"
    )
    structure_summary["precision_notes"] = list(precision_policy["notes"])
    warnings.extend(_material_profile_warnings(material_profile, task_id=task_id))

    if task_id == "sp_periodic_gamma_ot":
        params.update(_ot_defaults(natoms))
        suggested = _suggested_kmesh(
            upload,
            target_spacing_ang_inv=_kpoint_spacing_for_task("sp_periodic_kpoints_smearing", material_profile["profile"]),
        )
        structure_summary["suggested_k_mesh"] = f"{suggested[0]} x {suggested[1]} x {suggested[2]}"
        if max(suggested) > 1:
            warnings.append(
                f"The uploaded cell size suggests an explicit Monkhorst-Pack mesh around {suggested[0]}x{suggested[1]}x{suggested[2]}. Gamma-only OT is usually safer for large insulating cells and supercells."
            )

    if task_id == "geo_opt_periodic_gamma_ot":
        params.update(_ot_defaults(natoms))
        params.update(_geometry_defaults(prefix="GEO"))
        suggested = _suggested_kmesh(
            upload,
            target_spacing_ang_inv=_kpoint_spacing_for_task("geo_opt_crystal_kpoints", material_profile["profile"]),
        )
        structure_summary["suggested_k_mesh"] = f"{suggested[0]} x {suggested[1]} x {suggested[2]}"
        if max(suggested) > 1:
            warnings.append(
                f"The current cell dimensions suggest a reciprocal sampling near {suggested[0]}x{suggested[1]}x{suggested[2]}. Keep the Gamma-only geometry optimization only if this is really a large-cell insulating case."
            )
    elif task_id == "geo_opt_crystal_kpoints":
        params.update(_geometry_defaults(prefix="GEO"))
        structure_summary["suggested_k_mesh"] = f"{params['KX']} x {params['KY']} x {params['KZ']}"
    elif task_id == "cell_opt_crystal_kpoints":
        params.update(_geometry_defaults(prefix="CELL"))
        params.update(
            {
                "EXTERNAL_PRESSURE_BAR": 0.0,
                "PRESSURE_TOLERANCE_BAR": 100.0,
                "KEEP_ANGLES": "F",
            }
        )
        structure_summary["suggested_k_mesh"] = f"{params['KX']} x {params['KY']} x {params['KZ']}"
    elif task_id == "geo_opt_slab_xy":
        params.update(_geometry_defaults(prefix="GEO"))
        params.update(
            {
                "ELEC_TEMP_K": precision_policy["electronic_temperature_k"],
                "SCF_SMEAR_METHOD": "FERMI_DIRAC",
            }
        )
        structure_summary["suggested_k_mesh"] = f"{params['KX']} x {params['KY']} x {params['KZ']}"
    elif task_id == "sp_periodic_kpoints_smearing":
        params.update(
            {
                "ELEC_TEMP_K": precision_policy["electronic_temperature_k"],
                "SCF_SMEAR_METHOD": "FERMI_DIRAC",
            }
        )
        structure_summary["suggested_k_mesh"] = f"{params['KX']} x {params['KY']} x {params['KZ']}"
    elif task_id == "band_structure_kpath":
        structure_summary["suggested_k_mesh"] = f"{params['KX']} x {params['KY']} x {params['KZ']}"
    elif task_id == "pdos_gamma_supercell":
        params.update(
            {
                "ELEC_TEMP_K": precision_policy["electronic_temperature_k"],
                "SCF_SMEAR_METHOD": "FERMI_DIRAC",
            }
        )
        structure_summary["suggested_k_mesh"] = "Gamma only"
    elif task_id == "aimd_nvt_gamma":
        params.update(_ot_defaults(natoms))
        params.update(_aimd_defaults(thermostatted=True))
        params.pop("CELL_EVERY", None)
        structure_summary["suggested_k_mesh"] = "Gamma only"
    elif task_id == "aimd_npt_i_gamma":
        params.update(_ot_defaults(natoms))
        params.update(_aimd_defaults(thermostatted=True))
        params.update({"STRESS_EVERY": 10})
        structure_summary["suggested_k_mesh"] = "Gamma only"
    elif task_id == "aimd_nve_gamma":
        params.update(_ot_defaults(natoms))
        params.update(_aimd_defaults(thermostatted=False))
        params.pop("CELL_EVERY", None)
        structure_summary["suggested_k_mesh"] = "Gamma only"
    elif task_id == "vibrational_analysis_molecule":
        params.update(_ot_defaults(natoms))
        params.update({"DX_ANG": 0.01, "NPROC_REP": 4})
        box = (
            structure_summary.get("box_a"),
            structure_summary.get("box_b"),
            structure_summary.get("box_c"),
        )
        params.update({"BOX_A": box[0], "BOX_B": box[1], "BOX_C": box[2]})
    if material_profile["profile"] == "f_element_correlated":
        warnings.append("f-element profile detected. The generated input is only a starting point; confirm spin state, DFT+U / +f treatment, smearing, and basis/potential choice manually before submit.")

    policy_state = _evaluate_minimum_parameter_policy(
        current_params=params,
        task_id=task_id,
        motherboard=motherboard,
        abstract_contract_family=abstract_contract_family,
        derived_profile=derived_profile,
        workflow_plan=workflow_plan,
        precision_policy=precision_policy,
        upload=upload,
    )
    merged = dict(params)
    merged.update(policy_state.params)
    return merged, policy_state


_POLICY_MISSING = object()


def _policy_write(
    state: _ParameterPolicyState,
    *,
    param: str,
    value: Any,
    layer: str,
    rule_id: str,
    source_basis: list[str],
    op: str = "set",
    hidden: bool = False,
    computed_from: list[str] | None = None,
) -> None:
    target = state.hidden_params if hidden else state.params
    before = target.get(param, _POLICY_MISSING)
    after = before
    status = "active"
    if op in {"set", "derive"}:
        after = value
    elif op == "set_if_absent":
        if before is _POLICY_MISSING:
            after = value
    elif op == "max":
        current = before if before is not _POLICY_MISSING else None
        after = value if current is None else max(current, value)
    elif op == "min":
        current = before if before is not _POLICY_MISSING else None
        after = value if current is None else min(current, value)
    elif op == "append_list":
        current_list = list(before) if isinstance(before, list) else []
        current_list.append(value)
        after = list(dict.fromkeys(current_list))
    elif op == "remove":
        if param in target:
            target.pop(param, None)
        after = None
        status = "removed"
    else:
        raise RuntimeError(f"Unsupported policy op: {op}")

    if op != "remove":
        if after is not _POLICY_MISSING:
            target[param] = after

    entry = state.provenance.setdefault(
        param,
        {
            "final_value": None,
            "status": "active",
            "final_origin": {},
            "history": [],
            "override_flags": {
                "overridden_by_higher_layer": False,
                "overridden_by_user_form": False,
                "overridden_by_hand_edit": False,
            },
            "derivation_meta": {
                "is_cif_computed": False,
                "cif_inputs": [],
                "workflow_inputs": [],
                "patch_inputs": [],
            },
        },
    )
    if entry["history"]:
        entry["override_flags"]["overridden_by_higher_layer"] = True
        entry["history"][-1]["overridden_later"] = True
    history_item = {
        "seq": len(entry["history"]) + 1,
        "layer": layer,
        "rule_id": rule_id,
        "op": op,
        "before": None if before is _POLICY_MISSING else before,
        "after": after,
        "source_basis": list(source_basis),
        "computed_from": list(computed_from or []),
        "overridden_later": False,
        "hidden": hidden,
    }
    entry["history"].append(history_item)
    entry["final_value"] = after
    entry["status"] = status
    entry["final_origin"] = {
        "layer": layer,
        "rule_id": rule_id,
        "source_basis": list(source_basis),
        "is_cif_computed": layer == "cif_computed_values",
        "is_user_override": False,
        "is_hand_edited_override": False,
    }
    if layer == "cif_computed_values":
        entry["derivation_meta"]["is_cif_computed"] = True
        entry["derivation_meta"]["cif_inputs"] = list(computed_from or [])


def _policy_warn(state: _ParameterPolicyState, *, layer: str, rule_id: str, message: str) -> None:
    state.warnings.append({"layer": layer, "rule_id": rule_id, "message": message})


def _policy_require(
    state: _ParameterPolicyState,
    *,
    condition: bool,
    layer: str,
    rule_id: str,
    message: str,
) -> bool:
    if condition:
        return True
    state.blocked_requirements.append({"layer": layer, "rule_id": rule_id, "message": message})
    return False


def _sampling_seed_class_for_motherboard(motherboard: str) -> str:
    return {
        "molecule_cluster": "no_kmesh",
        "bulk_3d_nonmetal": "bulk_nonmetal_6",
        "bulk_3d_metal": "bulk_metal_12",
        "slab_nonmetal": "slab_nonmetal_6",
        "slab_metal": "slab_metal_12",
        "interface_nonmetal": "interface_gamma_or_221",
        "interface_metal": "interface_gamma_or_221",
        "liquid_amorphous": "gamma_only",
    }.get(motherboard, "bulk_nonmetal_6")


def _sampling_mode_for_task(task_id: str, *, derived_profile: DerivedProfile) -> str:
    if derived_profile.recommended_periodicity == "NONE":
        return "none"
    if task_id in {"sp_periodic_gamma_ot", "geo_opt_periodic_gamma_ot", "aimd_nve_gamma", "aimd_nvt_gamma", "aimd_npt_i_gamma", "pdos_gamma_supercell"}:
        return "gamma_like"
    return "explicit_k_like"


def _effective_kpoint_spacing_from_mesh(
    upload: _UploadedStructure,
    *,
    kx: int,
    ky: int,
    kz: int,
    periodic_axes: tuple[int, ...],
) -> float | None:
    values: list[float] = []
    counts = {0: kx, 1: ky, 2: kz}
    for axis in periodic_axes:
        reciprocal_length = float(upload.reciprocal_lengths[axis] or 0.0)
        count = max(1, int(counts[axis]))
        if reciprocal_length > 0.0:
            values.append(reciprocal_length / count)
    return max(values) if values else None


def _evaluate_minimum_parameter_policy(
    *,
    current_params: Mapping[str, Any],
    task_id: str,
    motherboard: str,
    abstract_contract_family: str,
    derived_profile: DerivedProfile,
    workflow_plan: Mapping[str, Any],
    precision_policy: Mapping[str, Any],
    upload: _UploadedStructure,
) -> _ParameterPolicyState:
    state = _ParameterPolicyState()
    layer_sources = {
        "task_base": ["repo_current_behavior"],
        "task_family_modifiers": ["repo_current_behavior", "normalized_policy"],
        "motherboard_defaults": ["repo_current_behavior", "html_current_behavior"],
        "derived_profile_modifiers": ["repo_current_behavior", "normalized_policy"],
        "cif_computed_values": ["repo_current_behavior", "normalized_policy"],
        "workflow_downstream_modifiers": ["repo_current_behavior", "normalized_policy"],
    }

    for key, rule_id in {
        "POISSON_SOLVER": "tb.poisson_solver",
        "WFN_RESTART_FILE_NAME": "tb.wfn_restart_file_name",
        "WFN_RESTART_LINE_OPTIONAL": "tb.wfn_restart_line",
        "OT_PRECONDITIONER": "tb.ot_preconditioner",
        "OT_MINIMIZER": "tb.ot_minimizer",
        "OT_LINESEARCH": "tb.ot_linesearch",
        "OUTER_EPS_SCF": "tb.outer_eps_scf",
        "OUTER_MAX_SCF": "tb.outer_max_scf",
    }.items():
        if key in current_params:
            _policy_write(state, param=key, value=current_params[key], layer="task_base", rule_id=rule_id, source_basis=layer_sources["task_base"])
    for key, rule_id in {
        "MAX_FORCE": "tb.max_force",
        "RMS_FORCE": "tb.rms_force",
        "MAX_DR": "tb.max_dr",
        "RMS_DR": "tb.rms_dr",
        "EXTERNAL_PRESSURE_BAR": "tb.external_pressure",
        "PRESSURE_TOLERANCE_BAR": "tb.pressure_tolerance",
        "KEEP_ANGLES": "tb.keep_angles",
    }.items():
        if key in current_params:
            _policy_write(state, param=key, value=current_params[key], layer="task_base", rule_id=rule_id, source_basis=layer_sources["task_base"])

    _policy_write(state, param="SAMPLING_SEED_CLASS", value=_sampling_seed_class_for_motherboard(motherboard), layer="motherboard_defaults", rule_id="mb.sampling_seed", source_basis=layer_sources["motherboard_defaults"], hidden=True)

    _policy_write(state, param="ELEC_TEMP_SEED", value=int(precision_policy["electronic_temperature_k"]), layer="derived_profile_modifiers", rule_id="dp.elec_temp_seed", source_basis=layer_sources["derived_profile_modifiers"], hidden=True)

    if task_id in {"sp_periodic_kpoints_smearing", "geo_opt_crystal_kpoints", "cell_opt_crystal_kpoints", "geo_opt_slab_xy"}:
        _policy_write(state, param="MIXING_METHOD", value=str(current_params.get("MIXING_METHOD", "BROYDEN_MIXING")), layer="task_family_modifiers", rule_id="tf.mixing_method_explicit_k", source_basis=layer_sources["task_family_modifiers"])
        _policy_write(state, param="MIXING_ALPHA", value=str(current_params.get("MIXING_ALPHA", "0.20")), layer="task_family_modifiers", rule_id="tf.mixing_alpha_explicit_k", source_basis=layer_sources["task_family_modifiers"])
        _policy_write(state, param="MIXING_BETA", value=str(current_params.get("MIXING_BETA", "1.50")), layer="task_family_modifiers", rule_id="tf.mixing_beta_explicit_k", source_basis=layer_sources["task_family_modifiers"])
        _policy_write(state, param="MIXING_NBROYDEN", value=int(current_params.get("MIXING_NBROYDEN", 8)), layer="task_family_modifiers", rule_id="tf.mixing_nbroyden_explicit_k", source_basis=layer_sources["task_family_modifiers"])
    if task_id in {"sp_periodic_kpoints_smearing", "geo_opt_slab_xy"}:
        _policy_write(state, param="ELEC_TEMP_K", value=int(current_params.get("ELEC_TEMP_K", state.hidden_params["ELEC_TEMP_SEED"])), layer="task_family_modifiers", rule_id="tf.elec_temp_explicit_k", source_basis=layer_sources["task_family_modifiers"])
    if task_id == "pdos_gamma_supercell":
        if "ELEC_TEMP_K" in current_params:
            _policy_write(state, param="ELEC_TEMP_K", value=int(current_params["ELEC_TEMP_K"]), layer="task_family_modifiers", rule_id="tf.dos_elec_temp", source_basis=layer_sources["task_family_modifiers"])
        _policy_write(state, param="MIXING_METHOD", value=str(current_params.get("MIXING_METHOD", "BROYDEN_MIXING")), layer="task_family_modifiers", rule_id="tf.mixing_method_dos", source_basis=layer_sources["task_family_modifiers"])
        _policy_write(state, param="MIXING_ALPHA", value=str(current_params.get("MIXING_ALPHA", "0.20")), layer="task_family_modifiers", rule_id="tf.mixing_alpha_dos", source_basis=layer_sources["task_family_modifiers"])
        _policy_write(state, param="MIXING_BETA", value=str(current_params.get("MIXING_BETA", "1.50")), layer="task_family_modifiers", rule_id="tf.mixing_beta_dos", source_basis=layer_sources["task_family_modifiers"])
        _policy_write(state, param="MIXING_NBROYDEN", value=int(current_params.get("MIXING_NBROYDEN", 8)), layer="task_family_modifiers", rule_id="tf.mixing_nbroyden_dos", source_basis=layer_sources["task_family_modifiers"])
    if "SCF_SMEAR_METHOD" in current_params:
        _policy_write(state, param="SCF_SMEAR_METHOD", value=str(current_params["SCF_SMEAR_METHOD"]), layer="task_family_modifiers", rule_id="tf.scf_smear_method", source_basis=layer_sources["task_family_modifiers"])
    if "OPTIMIZER" in current_params:
        _policy_write(state, param="OPTIMIZER", value=str(current_params["OPTIMIZER"]), layer="task_family_modifiers", rule_id="tf.optimizer", source_basis=layer_sources["task_family_modifiers"])
    if abstract_contract_family in {"molecular_dynamics_nve", "molecular_dynamics_nvt", "molecular_dynamics_npt_i", "molecular_dynamics_npt_f"}:
        if "MD_STEPS" in current_params:
            _policy_write(state, param="MD_STEPS", value=int(current_params["MD_STEPS"]), layer="task_family_modifiers", rule_id="tf.md_steps", source_basis=layer_sources["task_family_modifiers"])
        if "TEMPERATURE_K" in current_params:
            _policy_write(state, param="TEMPERATURE_K", value=float(current_params["TEMPERATURE_K"]), layer="task_family_modifiers", rule_id="tf.md_temperature", source_basis=layer_sources["task_family_modifiers"])
    if abstract_contract_family in {"molecular_dynamics_nvt", "molecular_dynamics_npt_i", "molecular_dynamics_npt_f"}:
        if "THERMOSTAT_TYPE" in current_params:
            _policy_write(state, param="THERMOSTAT_TYPE", value=str(current_params["THERMOSTAT_TYPE"]), layer="task_family_modifiers", rule_id="tf.md_thermostat_type", source_basis=layer_sources["task_family_modifiers"])
        for key, rule_id in {
            "NOSE_LENGTH": "tf.md_nose_length",
            "NOSE_MTS": "tf.md_nose_mts",
            "NOSE_YOSHIDA": "tf.md_nose_yoshida",
        }.items():
            if key in current_params:
                _policy_write(state, param=key, value=int(current_params[key]), layer="task_family_modifiers", rule_id=rule_id, source_basis=layer_sources["task_family_modifiers"])

    _policy_write(state, param="RESTART_ARTIFACT_AVAILABLE", value=False, layer="workflow_downstream_modifiers", rule_id="wf.restart_artifact_default", source_basis=layer_sources["workflow_downstream_modifiers"], hidden=True)
    goal = str(workflow_plan.get("downstream_goal") or "none")
    current_blueprint = str(workflow_plan.get("current_task_blueprint") or "")
    if goal == "final_static" and current_blueprint in {"geo_opt", "cell_opt_bulk", "cell_opt_slab", "md_nve", "md_nvt", "md_npt_i", "md_npt_f"}:
        _policy_write(state, param="FOLLOWON_FINAL_STATIC_REQUIRED", value=True, layer="workflow_downstream_modifiers", rule_id="wf.final_static_required", source_basis=layer_sources["workflow_downstream_modifiers"], hidden=True)
    if goal == "dos_pdos":
        _policy_write(state, param="FOLLOWON_BRIDGE_STATIC_REQUIRED", value=True, layer="workflow_downstream_modifiers", rule_id="wf.dos_bridge_static", source_basis=layer_sources["workflow_downstream_modifiers"], hidden=True)
        _policy_write(state, param="FOLLOWON_ABSTRACT_FAMILY", value="dos_pdos", layer="workflow_downstream_modifiers", rule_id="wf.dos_followon_family", source_basis=layer_sources["workflow_downstream_modifiers"], hidden=True)
        _policy_write(state, param="WFN_RESTART_RECOMMENDED", value=True, layer="workflow_downstream_modifiers", rule_id="wf.dos_restart_recommended", source_basis=layer_sources["workflow_downstream_modifiers"], hidden=True)
    if goal == "band_path":
        _policy_write(state, param="FOLLOWON_BRIDGE_STATIC_REQUIRED", value=True, layer="workflow_downstream_modifiers", rule_id="wf.band_bridge_static", source_basis=layer_sources["workflow_downstream_modifiers"], hidden=True)
        _policy_write(state, param="FOLLOWON_ABSTRACT_FAMILY", value="band_path", layer="workflow_downstream_modifiers", rule_id="wf.band_followon_family", source_basis=layer_sources["workflow_downstream_modifiers"], hidden=True)
        _policy_write(state, param="FOLLOWON_BAND_ADDED_MOS", value=int(current_params.get("BAND_ADDED_MOS", max(int(precision_policy["added_mos"]), 16))), layer="workflow_downstream_modifiers", rule_id="wf.band_followon_added_mos", source_basis=layer_sources["workflow_downstream_modifiers"], hidden=True)
        _policy_write(state, param="WFN_RESTART_RECOMMENDED", value=True, layer="workflow_downstream_modifiers", rule_id="wf.band_restart_recommended", source_basis=layer_sources["workflow_downstream_modifiers"], hidden=True)
    if goal == "charges":
        _policy_write(state, param="FOLLOWON_BRIDGE_STATIC_REQUIRED", value=True, layer="workflow_downstream_modifiers", rule_id="wf.charges_bridge_static", source_basis=layer_sources["workflow_downstream_modifiers"], hidden=True)
        _policy_write(state, param="FOLLOWON_ENABLE_CHARGES_PATCH", value=True, layer="workflow_downstream_modifiers", rule_id="wf.charges_followon_patch", source_basis=layer_sources["workflow_downstream_modifiers"], hidden=True)
        _policy_write(state, param="FOLLOWON_ENABLE_CUBES", value=True, layer="workflow_downstream_modifiers", rule_id="wf.charges_followon_cubes", source_basis=layer_sources["workflow_downstream_modifiers"], hidden=True)
    if goal == "mo_molden":
        _policy_write(state, param="FOLLOWON_BRIDGE_STATIC_REQUIRED", value=True, layer="workflow_downstream_modifiers", rule_id="wf.mo_bridge_static", source_basis=layer_sources["workflow_downstream_modifiers"], hidden=True)
        _policy_write(state, param="FOLLOWON_ENABLE_MO_MOLDEN", value=True, layer="workflow_downstream_modifiers", rule_id="wf.mo_followon_bundle", source_basis=layer_sources["workflow_downstream_modifiers"], hidden=True)
    if goal == "ml_labels":
        _policy_warn(state, layer="workflow_downstream_modifiers", rule_id="wf.ml_labels_followon", message="ML labels remain a follow-on recommendation and do not rewrite the current input.")
    if str(workflow_plan.get("restart_mode") or "") in {"same_contract_restart", "inherit_structure_wfn", "warm_electronic_restart"}:
        _policy_write(state, param="WFN_RESTART_RECOMMENDED", value=True, layer="workflow_downstream_modifiers", rule_id="wf.restart_recommended", source_basis=layer_sources["workflow_downstream_modifiers"], hidden=True)
        _policy_warn(state, layer="workflow_downstream_modifiers", rule_id="wf.restart_recommended", message="Workflow recommends WFN restart, but current input will only switch to RESTART if the restart patch is explicitly enabled.")

    if task_id == "band_structure_kpath":
        source = "auto_generated_from_cif" if upload.pymatgen_structure is not None else "missing"
        _policy_write(state, param="BAND_PATH_SPEC_SOURCE", value=source, layer="workflow_downstream_modifiers", rule_id="wf.band_path_source", source_basis=layer_sources["workflow_downstream_modifiers"], hidden=True)
        _policy_require(
            state,
            condition=source != "missing",
            layer="workflow_downstream_modifiers",
            rule_id="wf.band_path_requires_source",
            message="Band-path workflows require a traceable path source.",
        )

    return state


def _apply_parameter_overrides_with_trace(
    parameters: dict[str, Any],
    overrides: dict[str, Any] | None,
    policy_state: _ParameterPolicyState,
) -> tuple[dict[str, Any], _ParameterPolicyState]:
    if not overrides:
        return parameters, policy_state
    updated = dict(parameters)
    for key, raw_value in overrides.items():
        name = str(key or "").strip().upper()
        if not name or name not in _ALLOWED_PARAMETER_OVERRIDE_KINDS:
            continue
        text = str(raw_value or "").strip()
        if not text and _ALLOWED_PARAMETER_OVERRIDE_KINDS[name] != "text":
            continue
        coerced = _coerce_parameter_override(name, text)
        updated[name] = coerced
        _policy_write(
            policy_state,
            param=name,
            value=coerced,
            layer="user_form_overrides",
            rule_id="user.override",
            source_basis=["normalized_policy"],
        )
        entry = policy_state.provenance[name]
        entry["final_origin"]["is_user_override"] = True
        entry["override_flags"]["overridden_by_user_form"] = True
    return updated, policy_state


def _flatten_parameter_provenance(policy_state: _ParameterPolicyState) -> dict[str, str]:
    flattened: dict[str, str] = {}
    for key, value in policy_state.provenance.items():
        origin = value.get("final_origin") or {}
        layer = str(origin.get("layer") or "").strip()
        rule_id = str(origin.get("rule_id") or "").strip()
        if layer and rule_id and not value.get("history", [{}])[-1].get("hidden"):
            flattened[key] = f"{layer}:{rule_id}"
    return flattened


def _flatten_policy_output_provenance(policy_output: Mapping[str, Any]) -> dict[str, str]:
    flattened: dict[str, str] = {}
    raw = policy_output.get("provenance")
    if not isinstance(raw, Mapping):
        return flattened
    for key, value in raw.items():
        if not isinstance(value, Mapping):
            continue
        origin = value.get("final_origin") or {}
        if not isinstance(origin, Mapping):
            continue
        layer = str(origin.get("layer") or "").strip()
        rule_id = str(origin.get("rule_id") or "").strip()
        if layer and rule_id:
            flattened[str(key)] = f"{layer}:{rule_id}"
    return flattened


def _merge_external_provenance_into_summary(
    summary: Mapping[str, Any],
    external_provenance: Mapping[str, str],
) -> dict[str, Any]:
    updated = dict(summary)
    detail = {
        str(key): dict(value)
        for key, value in (summary.get("provenance_detail") or {}).items()
        if isinstance(value, dict)
    }
    for key, source in external_provenance.items():
        layer, _, rule_id = str(source or "").partition(":")
        entry = detail.setdefault(
            str(key),
            {
                "final_value": None,
                "status": "active",
                "final_origin": {},
                "history": [],
                "override_flags": {
                    "overridden_by_higher_layer": True,
                    "overridden_by_user_form": layer == "user_form_overrides",
                    "overridden_by_hand_edit": False,
                },
                "derivation_meta": {
                    "is_cif_computed": False,
                    "cif_inputs": [],
                    "workflow_inputs": [],
                    "patch_inputs": [],
                },
            },
        )
        entry["final_origin"] = {
            "layer": layer,
            "rule_id": rule_id,
            "source_basis": ["normalized_policy"],
            "is_cif_computed": layer == "cif_computed_values",
            "is_user_override": layer == "user_form_overrides",
            "is_hand_edited_override": False,
        }
        entry.setdefault("override_flags", {})
        entry["override_flags"]["overridden_by_higher_layer"] = True
        if layer == "patch":
            entry.setdefault("derivation_meta", {}).setdefault("patch_inputs", [])
            entry["derivation_meta"]["patch_inputs"] = list(
                dict.fromkeys(entry["derivation_meta"].get("patch_inputs") or [] + [rule_id])
            )
    updated["provenance_detail"] = detail
    return updated


def _preview_context_payload(prepared: PreparedStructure, parameters: dict[str, Any]) -> dict[str, Any]:
    structure: dict[str, Any] = {
        "periodicity": prepared.periodicity,
        "is_slab": prepared.is_slab,
        "needs_kpoints": prepared.needs_kpoints,
        "is_supercell": prepared.is_supercell,
    }
    optional_fields = {
        "cell_block": prepared.cell_block,
        "coord_block": prepared.coord_block,
        "kind_blocks": prepared.kind_blocks,
        "band_path_block": prepared.band_path_block,
        "cell_block_with_vacuum": prepared.cell_block_with_vacuum,
        "cell_block_supercell": prepared.cell_block_supercell,
        "coord_block_supercell": prepared.coord_block_supercell,
        "coord_block_or_xyz": prepared.coord_block_or_xyz,
    }
    for key, value in optional_fields.items():
        if value is not None:
            structure[key] = value
    return {
        "structure": structure,
        "parameters": parameters,
    }


def _dump_preview_context(payload: dict[str, Any]) -> str:
    rendered = yaml.dump(
        payload,
        Dumper=_LiteralYamlDumper,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
    )
    return rendered if rendered.endswith("\n") else rendered + "\n"


def _sanitize_project_name(value: str, *, default: str) -> str:
    raw = re.sub(r"[^A-Za-z0-9._-]+", "_", str(value or "").strip()).strip("._-")
    return raw or default


def _geometry_defaults(*, prefix: str) -> dict[str, Any]:
    params = {
        "MAX_FORCE": "4.5E-4",
        "RMS_FORCE": "3.0E-4",
        "MAX_DR": "1.2E-3",
        "RMS_DR": "8.0E-4",
    }
    if prefix == "GEO":
        params.update(
            {
                "OPTIMIZER": "LBFGS",
                "RESTART_EVERY_GEO": 5,
                "WFN_RESTART_EVERY_GEO": 5,
            }
        )
    else:
        params.update(
            {
                "OPTIMIZER": "BFGS",
                "RESTART_EVERY_CELL": 5,
                "WFN_RESTART_EVERY_CELL": 5,
            }
        )
    return params


def _aimd_defaults(*, thermostatted: bool) -> dict[str, Any]:
    params = {
        "MD_STEPS": 1000,
        "TEMPERATURE_K": 300,
        "ENERGY_EVERY": 1,
        "TRAJ_EVERY": 1,
        "CELL_EVERY": 1,
        "RESTART_EVERY": 20,
        "RESTART_HISTORY_EVERY": 500,
        "WFN_RESTART_EVERY_MD": 20,
    }
    if thermostatted:
        params.update(
            {
                "THERMOSTAT_TYPE": "CSVR",
                "NOSE_LENGTH": 3,
                "NOSE_MTS": 2,
                "NOSE_YOSHIDA": 3,
            }
        )
    return params


def _ot_defaults(natoms: int) -> dict[str, Any]:
    return {
        "OT_PRECONDITIONER": _ot_preconditioner_for_natoms(natoms),
        "OT_MINIMIZER": "DIIS",
        "OT_LINESEARCH": "2PNT",
    }


def _ot_preconditioner_for_natoms(natoms: int) -> str:
    if natoms < 100:
        return "FULL_ALL"
    if natoms <= 500:
        return "FULL_SINGLE_INVERSE"
    return "FULL_KINETIC"


def _resolve_material_profile(
    upload: _UploadedStructure,
    *,
    task_id: str,
    override: str | None,
    structure_summary: dict[str, Any],
    derived_profile: DerivedProfile | None = None,
) -> dict[str, Any]:
    requested = str(override or "").strip()
    if requested and requested != "auto":
        if requested not in _MATERIAL_PROFILE_CHOICES:
            raise RuntimeError(f"Unsupported material profile override: {requested}")
        profile = requested
        reasons = [f"Manually overridden to {_MATERIAL_PROFILE_LABELS[profile]}."]
        auto_selected = False
    else:
        resolved_profile = derived_profile or _derive_structure_profile(upload)
        profile = resolved_profile.material_profile
        reasons = list(resolved_profile.reasons)
        auto_selected = True
    payload = {
        "profile": profile,
        "label": _MATERIAL_PROFILE_LABELS[profile],
        "auto_selected": auto_selected,
        "reasons": reasons,
    }
    structure_summary["material_reasons"] = list(reasons)
    return payload


def _build_periodicity_recommendation(
    upload: _UploadedStructure,
    *,
    applied_periodicity: str,
    derived_profile: DerivedProfile | None = None,
) -> dict[str, Any]:
    resolved_profile = derived_profile or _derive_structure_profile(upload)
    judgement = dict(resolved_profile.judgements.get("recommended_periodicity") or {})
    recommended = str(judgement.get("value") or resolved_profile.recommended_periodicity or "XYZ")
    reasons = list(judgement.get("reasons") or [])
    normalized_applied = str(applied_periodicity or "").strip().upper() or recommended
    return {
        "recommended_periodicity": recommended,
        "applied_periodicity": normalized_applied,
        "matches_applied": normalized_applied == recommended,
        "reasons": reasons,
        "confidence": judgement.get("confidence", "medium"),
        "warnings": list(judgement.get("warnings") or []),
        "source": judgement.get("source", "builder_recommendation"),
        "periodic_from_cif": resolved_profile.periodic_from_cif,
    }


def _preview_task_blueprint_for_route(*, requested_task_id: str, task_intent: str | None) -> str:
    normalized_task_id = str(requested_task_id or "").strip()
    if normalized_task_id and normalized_task_id not in {"auto", "__auto__"}:
        return _task_blueprint_for_task_id(normalized_task_id)
    normalized_intent = _normalize_task_intent(task_intent)
    return {
        "static": "energy_force",
        "relax": "geo_opt",
        "cell_opt": "cell_opt_bulk",
        "band": "band_path",
        "dos_pdos": "dos_pdos",
        "aimd": "md_nvt",
        "vibration": "vib",
        "auto": "geo_opt",
    }.get(normalized_intent, "geo_opt")


def _canonical_task_from_route_decision(*, task_kind: str, route_decision: Mapping[str, Any]) -> str:
    route_inputs = dict(route_decision.get("route_inputs") or {})
    recommended_periodicity = str(route_inputs.get("recommended_periodicity") or "").upper()
    slab_like = bool(route_inputs.get("slab_like"))
    sampling_mode = str(route_decision.get("sampling_mode") or "")
    scf_route = str(route_decision.get("scf_route") or "")
    if task_kind == "relax":
        if recommended_periodicity == "XY" or slab_like:
            return "geo_opt_slab_xy"
        if sampling_mode == "gamma_like" and scf_route == "ot_like":
            return "geo_opt_periodic_gamma_ot"
        return "geo_opt_crystal_kpoints"
    if recommended_periodicity == "XY" or slab_like:
        return "sp_periodic_kpoints_smearing"
    if sampling_mode == "gamma_like" and scf_route == "ot_like":
        return "sp_periodic_gamma_ot"
    return "sp_periodic_kpoints_smearing"


def _resolve_task_selection(
    repository: Cp2kTaskRepository,
    upload: _UploadedStructure,
    *,
    requested_task_id: str,
    material_profile: str,
    task_intent: str | None,
    route_decision: Mapping[str, Any],
) -> dict[str, Any]:
    normalized = requested_task_id.strip()
    requested_intent = _normalize_task_intent(task_intent)
    if normalized and normalized not in {"auto", "__auto__"}:
        spec = repository.get_task_spec(normalized)
        reasons = ["Task chosen manually by the user."]
        if requested_intent != "auto":
            reasons.append(f"Task intent {_TASK_INTENT_LABELS[requested_intent]!r} is recorded for context but does not override a manually chosen task.")
        return {
            "mode": "manual",
            "task_id": spec.task_id,
            "display_name": spec.display_name,
            "confidence": "user",
            "intent": requested_intent,
            "intent_label": _TASK_INTENT_LABELS[requested_intent],
            "reasons": reasons,
            "alternatives": [],
        }

    if requested_intent != "auto":
        selected = _select_task_for_intent(
            upload,
            material_profile=material_profile,
            task_intent=requested_intent,
            route_decision=route_decision,
        )
        spec = repository.get_task_spec(selected["task_id"])
        return {
            "mode": "auto",
            "task_id": spec.task_id,
            "display_name": spec.display_name,
            "confidence": selected["confidence"],
            "intent": requested_intent,
            "intent_label": _TASK_INTENT_LABELS[requested_intent],
            "reasons": selected["reasons"],
            "alternatives": selected["alternatives"],
        }

    slab_like = _derive_structure_profile(upload).slab_like
    if not upload.periodic:
        recommended = "vibrational_analysis_molecule"
        reasons = ["Detected a non-periodic structure. The current CP2K pack only exposes a molecular vibration workflow for isolated species."]
        confidence = "low"
        alternatives: list[dict[str, str]] = []
    elif slab_like:
        recommended = "geo_opt_slab_xy"
        reasons = ["Detected a slab-like cell with a clear non-periodic direction, so the dedicated XY-periodic slab geometry optimization is the safest default."]
        confidence = "high"
        alternatives = [{"task_id": "sp_periodic_kpoints_smearing", "reason": "Use this if you only want a single-point metallic/slab electronic check instead of a relaxation."}]
    elif material_profile == "f_element_correlated":
        recommended = "sp_periodic_kpoints_smearing"
        reasons = ["Detected f-block chemistry. A smearing-enabled static workflow is the most conservative automatic starting point before manually choosing spin / DFT+U / correlation settings."]
        confidence = "medium"
        alternatives = [
            {"task_id": "geo_opt_crystal_kpoints", "reason": "Use this only if you explicitly want a geometry optimization and have confirmed the electronic treatment."},
            {"task_id": "geo_opt_periodic_gamma_ot", "reason": "Only use Gamma/OT if the cell is large and you know the system is not metallic."},
        ]
    elif material_profile == "metallic_risk":
        recommended = "sp_periodic_kpoints_smearing"
        reasons = ["Detected metallic-risk chemistry, so a smearing-enabled explicit-k static workflow is a safer automatic first task than a Gamma/OT relaxation."]
        confidence = "medium"
        alternatives = [
            {"task_id": "geo_opt_crystal_kpoints", "reason": "Choose this if you still want a geometry optimization on a compact bulk cell."},
            {"task_id": "geo_opt_slab_xy", "reason": "Choose this for slab / 2D systems that also need smearing."},
        ]
    elif material_profile == "bulk_large_cell_supercell":
        recommended = _canonical_task_from_route_decision(task_kind="relax", route_decision=route_decision)
        if recommended == "geo_opt_periodic_gamma_ot":
            reasons = ["The structure looks like a relatively large periodic supercell and the explicit-k sister mesh collapses to 1 x 1 x 1, so Gamma-only OT geometry optimization remains the automatic starter task."]
        else:
            reasons = ["The structure lands in the large-cell bucket, but the estimated explicit-k sister mesh is still larger than 1 x 1 x 1, so the automatic starter task stays on the explicit-k relaxation path."]
        reasons.extend(list(route_decision.get("route_reasoning") or []))
        confidence = "high"
        alternatives = [
            {"task_id": "sp_periodic_gamma_ot", "reason": "Use this if you only want a static electronic/force evaluation before any relaxation."},
            {"task_id": "pdos_gamma_supercell", "reason": "Use this if the uploaded structure is already the supercell intended for Gamma-point DOS/PDOS."},
        ]
    else:
        recommended = _canonical_task_from_route_decision(task_kind="relax", route_decision=route_decision)
        reasons = ["The structure looks like a compact or reciprocal-space-demanding periodic crystal cell, so an explicit-k geometry optimization is the default automatic starter task."]
        reasons.extend(list(route_decision.get("route_reasoning") or []))
        confidence = "high"
        alternatives = [
            {"task_id": "sp_periodic_kpoints_smearing", "reason": "Use this if you only want a static single-point electronic check."},
            {"task_id": "band_structure_kpath", "reason": "Use this after a converged ground-state workflow when you explicitly want band structure."},
        ]

    spec = repository.get_task_spec(recommended)
    return {
        "mode": "auto",
        "task_id": spec.task_id,
        "display_name": spec.display_name,
        "confidence": confidence,
        "intent": requested_intent,
        "intent_label": _TASK_INTENT_LABELS[requested_intent],
        "reasons": reasons,
        "alternatives": alternatives,
    }


def _normalize_task_intent(value: str | None) -> str:
    raw = str(value or "").strip().lower()
    if not raw:
        return "auto"
    if raw not in _TASK_INTENT_CHOICES:
        raise RuntimeError(f"Unsupported task intent: {value}")
    return raw


def _select_task_for_intent(
    upload: _UploadedStructure,
    *,
    material_profile: str,
    task_intent: str,
    route_decision: Mapping[str, Any],
) -> dict[str, Any]:
    slab_like = _derive_structure_profile(upload).slab_like
    if task_intent == "vibration":
        return {
            "task_id": "vibrational_analysis_molecule",
            "confidence": "high" if (not upload.periodic) else "low",
            "reasons": [
                "Vibration intent explicitly requested.",
                "The current CP2K pack only exposes a molecular vibrational-analysis workflow."
                if not upload.periodic
                else "The current pack does not expose a periodic phonon workflow, so the molecular vibration template is only a placeholder and likely not appropriate for periodic crystals.",
            ],
            "alternatives": [],
        }
    if task_intent == "aimd":
        return {
            "task_id": "aimd_nvt_gamma",
            "confidence": "medium",
            "reasons": [
                "AIMD intent explicitly requested.",
                "NVT is used as the default MD starter workflow; switch to AIMD NPT_I for isotropic pressure control or AIMD NVE when you specifically want microcanonical drift checks / production.",
            ],
            "alternatives": [
                {"task_id": "aimd_npt_i_gamma", "reason": "Use NPT_I for bulk systems when isotropic pressure control is desired."},
                {"task_id": "aimd_nve_gamma", "reason": "Use NVE when you intentionally want a microcanonical run and total-energy drift to be the main quality metric."},
            ],
        }
    if task_intent == "band":
        return {
            "task_id": "band_structure_kpath",
            "confidence": "high" if (upload.periodic and not slab_like) else "low",
            "reasons": [
                "Band-structure intent explicitly requested.",
                "This workflow assumes a crystalline periodic phase with a meaningful high-symmetry path."
                if upload.periodic and not slab_like
                else "Band structure on a slab / non-periodic system may need a custom reciprocal-space path and extra manual care.",
            ],
            "alternatives": [{"task_id": "sp_periodic_kpoints_smearing", "reason": "Run a static k-point calculation first if you only need a converged ground-state electronic step."}],
        }
    if task_intent == "dos_pdos":
        return {
            "task_id": "pdos_gamma_supercell",
            "confidence": "high" if material_profile in {"bulk_large_cell_supercell", "f_element_correlated"} else "medium",
            "reasons": [
                "DOS / PDOS intent explicitly requested.",
                "The current pack provides a Gamma-supercell PDOS workflow, so the uploaded structure should already be a sufficiently large supercell for this to be publication-quality.",
            ],
            "alternatives": [{"task_id": "sp_periodic_kpoints_smearing", "reason": "Use a static k-point workflow first if the uploaded structure is still a primitive small cell."}],
        }
    if task_intent == "cell_opt":
        if not upload.periodic:
            return {
                "task_id": "vibrational_analysis_molecule",
                "confidence": "low",
                "reasons": ["Cell optimization was requested, but the uploaded structure is non-periodic and the current CP2K pack has no molecular cell-optimization workflow."],
                "alternatives": [],
            }
        if slab_like:
            return {
                "task_id": "geo_opt_slab_xy",
                "confidence": "low",
                "reasons": ["Cell optimization was requested, but the structure looks slab-like and the pack does not expose a slab cell-optimization workflow. Falling back to slab geometry optimization."],
                "alternatives": [{"task_id": "cell_opt_crystal_kpoints", "reason": "Only use this if the system is truly 3D bulk and not a slab with vacuum."}],
            }
        return {
            "task_id": "cell_opt_crystal_kpoints",
            "confidence": "high" if material_profile == "bulk_small_cell_crystal" else "medium",
            "reasons": ["Cell-optimization intent explicitly requested."],
            "alternatives": [{"task_id": "geo_opt_periodic_gamma_ot" if material_profile == "bulk_large_cell_supercell" else "geo_opt_crystal_kpoints", "reason": "Use a fixed-cell relaxation first if you want a cheaper pre-relax before cell optimization."}],
        }
    if task_intent == "static":
        if not upload.periodic:
            return {
                "task_id": "vibrational_analysis_molecule",
                "confidence": "low",
                "reasons": ["Static intent was requested, but the current pack does not expose a dedicated non-periodic single-point molecular workflow."],
                "alternatives": [],
            }
        if slab_like:
            return {
                "task_id": "sp_periodic_kpoints_smearing",
                "confidence": "medium",
                "reasons": [
                    "Static intent on a slab-like structure maps best to the explicit-k smearing workflow.",
                    *list(route_decision.get("route_reasoning") or []),
                ],
                "alternatives": [{"task_id": "geo_opt_slab_xy", "reason": "Use this if you actually want a structural relaxation instead of a static electronic step."}],
            }
        selected_task_id = _canonical_task_from_route_decision(task_kind="static", route_decision=route_decision)
        if selected_task_id == "sp_periodic_gamma_ot":
            return {
                "task_id": selected_task_id,
                "confidence": "high",
                "reasons": [
                    "Static intent stays on the Gamma-only OT single-point workflow because the explicit-k sister mesh collapses to 1 x 1 x 1.",
                    *list(route_decision.get("route_reasoning") or []),
                ],
                "alternatives": [{"task_id": "sp_periodic_kpoints_smearing", "reason": "Choose this if the system turns out to be metallic or if explicit k-point sampling is still needed."}],
            }
        return {
            "task_id": selected_task_id,
            "confidence": "high" if material_profile in {"metallic_risk", "f_element_correlated"} else "medium",
            "reasons": [
                "Static intent on a compact or electronically nontrivial bulk structure maps to the explicit-k single-point workflow.",
                *list(route_decision.get("route_reasoning") or []),
            ],
            "alternatives": [{"task_id": "sp_periodic_gamma_ot", "reason": "Use this only for large insulating cells and supercells."}],
        }
    if task_intent == "relax":
        if not upload.periodic:
            return {
                "task_id": "vibrational_analysis_molecule",
                "confidence": "low",
                "reasons": ["Relax intent was requested, but the current pack does not expose a non-periodic molecular geometry optimization workflow."],
                "alternatives": [],
            }
        if slab_like:
            return {
                "task_id": "geo_opt_slab_xy",
                "confidence": "high",
                "reasons": [
                    "Relax intent on a slab-like structure maps to the dedicated slab geometry-optimization workflow.",
                    *list(route_decision.get("route_reasoning") or []),
                ],
                "alternatives": [{"task_id": "sp_periodic_kpoints_smearing", "reason": "Use this if you only want a static electronic step on the slab."}],
            }
        selected_task_id = _canonical_task_from_route_decision(task_kind="relax", route_decision=route_decision)
        if selected_task_id == "geo_opt_periodic_gamma_ot":
            return {
                "task_id": selected_task_id,
                "confidence": "high",
                "reasons": [
                    "Relax intent stays on the Gamma-only OT geometry optimization because the explicit-k sister mesh collapses to 1 x 1 x 1.",
                    *list(route_decision.get("route_reasoning") or []),
                ],
                "alternatives": [{"task_id": "geo_opt_crystal_kpoints", "reason": "Use explicit k-points instead if the cell is not actually large or if the system is electronically tricky."}],
            }
        return {
            "task_id": selected_task_id,
            "confidence": "high" if material_profile == "bulk_small_cell_crystal" else "medium",
            "reasons": [
                "Relax intent on a compact or reciprocal-space-demanding periodic crystal maps to the explicit-k geometry optimization workflow.",
                *list(route_decision.get("route_reasoning") or []),
            ],
            "alternatives": [{"task_id": "geo_opt_periodic_gamma_ot", "reason": "Choose Gamma/OT only when the cell is large and the system is clearly insulating."}],
        }
    raise RuntimeError(f"Unsupported task intent: {task_intent}")


def _infer_material_profile(upload: _UploadedStructure, *, task_id: str) -> tuple[str, list[str]]:
    derived = _derive_structure_profile(upload)
    return derived.material_profile, list(derived.reasons)


def _build_precision_policy(material_profile: str, *, task_id: str) -> dict[str, Any]:
    family = _task_precision_family(task_id)
    profile_table = {
        "molecule_isolated": {
            "label": "Molecule baseline",
            "kspacing": None,
            "cutoff": 700,
            "rel_cutoff": 70,
            "eps_scf": "1.0E-6",
            "eps_default": "1.0E-10",
            "max_scf": 120,
            "added_mos": 8,
            "elec_temp": 300,
            "notes": ["No periodic k-mesh is used for isolated molecular workflows."],
        },
        "slab_2d": {
            "label": "2D/slab balanced",
            "kspacing": {"relax": 0.16, "cell_opt": 0.16, "static": 0.14, "electronic": 0.12, "aimd": 0.16},
            "cutoff": 700,
            "rel_cutoff": 70,
            "eps_scf": "1.0E-6",
            "eps_default": "1.0E-10",
            "max_scf": 120,
            "added_mos": 16,
            "elec_temp": 300,
            "notes": ["Use denser in-plane sampling while keeping kz=1 for slab tasks."],
        },
        "bulk_small_cell_crystal": {
            "label": "Bulk small-cell balanced",
            "kspacing": {"relax": 0.18, "cell_opt": 0.16, "static": 0.14, "electronic": 0.12, "aimd": 0.18},
            "cutoff": 700,
            "rel_cutoff": 70,
            "eps_scf": "1.0E-6",
            "eps_default": "1.0E-10",
            "max_scf": 120,
            "added_mos": 12,
            "elec_temp": 300,
            "notes": ["Compact bulk cells get denser reciprocal-space sampling by default."],
        },
        "bulk_large_cell_supercell": {
            "label": "Bulk large-cell / supercell",
            "kspacing": {"relax": 0.20, "cell_opt": 0.18, "static": 0.16, "electronic": 0.14, "aimd": 0.20},
            "cutoff": 650,
            "rel_cutoff": 70,
            "eps_scf": "1.0E-6",
            "eps_default": "1.0E-10",
            "max_scf": 110,
            "added_mos": 12,
            "elec_temp": 300,
            "notes": ["Large supercells can usually relax with slightly looser k-spacing than primitive small cells."],
        },
        "metallic_risk": {
            "label": "Metallic-risk conservative",
            "kspacing": {"relax": 0.15, "cell_opt": 0.14, "static": 0.12, "electronic": 0.10, "aimd": 0.15},
            "cutoff": 750,
            "rel_cutoff": 80,
            "eps_scf": "1.0E-6",
            "eps_default": "1.0E-10",
            "max_scf": 160,
            "added_mos": 24,
            "elec_temp": 400,
            "notes": ["Metallic-risk defaults tighten k-spacing and leave extra empty states plus smearing headroom."],
        },
        "f_element_correlated": {
            "label": "f-element cautious",
            "kspacing": {"relax": 0.16, "cell_opt": 0.15, "static": 0.12, "electronic": 0.10, "aimd": 0.16},
            "cutoff": 800,
            "rel_cutoff": 80,
            "eps_scf": "1.0E-6",
            "eps_default": "1.0E-10",
            "max_scf": 180,
            "added_mos": 28,
            "elec_temp": 500,
            "notes": ["f-element systems often need tighter grids and extra SCF headroom before any DFT+U tuning."],
        },
    }
    data = profile_table[material_profile]
    spacing = data["kspacing"]
    if isinstance(spacing, dict):
        resolved_spacing = float(spacing.get(family, spacing.get("static", 0.16)))
    else:
        resolved_spacing = spacing
    return {
        "material_profile": material_profile,
        "task_family": family,
        "label": data["label"],
        "kpoint_spacing_ang_inv": resolved_spacing,
        "cutoff_ry": int(data["cutoff"]),
        "rel_cutoff_ry": int(data["rel_cutoff"]),
        "eps_scf": str(data["eps_scf"]),
        "eps_default": "1.0E-12" if family == "aimd" else str(data["eps_default"]),
        "max_scf": int(data["max_scf"]),
        "added_mos": int(data["added_mos"]),
        "electronic_temperature_k": int(data["elec_temp"]),
        "notes": list(data["notes"]),
    }


def _material_profile_warnings(material_profile: dict[str, Any], *, task_id: str) -> list[str]:
    warnings: list[str] = []
    profile = material_profile["profile"]
    if profile == "metallic_risk" and task_id in {"sp_periodic_gamma_ot", "geo_opt_periodic_gamma_ot", "aimd_nvt_gamma", "aimd_npt_i_gamma", "aimd_nve_gamma"}:
        warnings.append("Material profile suggests metallic risk, but the selected task is Gamma/OT-oriented. Consider a smearing-enabled workflow if the system is actually metallic or very small-gap.")
    if profile == "slab_2d" and task_id not in {"geo_opt_slab_xy", "band_structure_kpath", "sp_periodic_kpoints_smearing"}:
        warnings.append("Material profile looks slab-like. For surface relaxations, the dedicated slab template is usually safer than 3D bulk templates.")
    return warnings


def _apply_parameter_overrides(parameters: dict[str, Any], overrides: dict[str, Any] | None) -> dict[str, Any]:
    if not overrides:
        return parameters
    updated = dict(parameters)
    for key, raw_value in overrides.items():
        name = str(key or "").strip().upper()
        if not name or name not in _ALLOWED_PARAMETER_OVERRIDE_KINDS:
            continue
        text = str(raw_value or "").strip()
        if not text and _ALLOWED_PARAMETER_OVERRIDE_KINDS[name] != "text":
            continue
        updated[name] = _coerce_parameter_override(name, text)
    return updated


def _coerce_parameter_override(name: str, raw_value: str) -> Any:
    kind = _ALLOWED_PARAMETER_OVERRIDE_KINDS[name]
    if kind == "bool":
        normalized = raw_value.strip().lower()
        if normalized in {"t", "true", "1", "yes", "on"}:
            return "T"
        if normalized in {"f", "false", "0", "no", "off"}:
            return "F"
        raise RuntimeError(f"Invalid boolean override for {name}: {raw_value}")
    if kind == "int":
        return int(float(raw_value))
    if kind == "float":
        return float(raw_value)
    return raw_value


def _extract_parameter_values(parameters: dict[str, Any]) -> dict[str, Any]:
    values: dict[str, Any] = {}
    for key in _EDITABLE_PARAMETER_KINDS:
        if key in parameters:
            values[key] = parameters[key]
    return values


def _build_recommended_params_summary(
    *,
    task_id: str,
    parameters: Mapping[str, Any],
    precision_policy: Mapping[str, Any],
    structure_summary: Mapping[str, Any],
    workflow_plan: Mapping[str, Any],
    derived_profile: DerivedProfile,
    policy_state: _ParameterPolicyState,
    route_decision: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    kmesh = {
        "suggested_k_mesh": structure_summary.get("suggested_k_mesh"),
        "target_k_spacing_ang_inv": structure_summary.get("target_k_spacing_ang_inv"),
        "kx": parameters.get("KX"),
        "ky": parameters.get("KY"),
        "kz": parameters.get("KZ"),
        "scheme": "gamma_only" if not any(parameters.get(key) for key in ("KX", "KY", "KZ")) else "monkhorst_pack",
        "effective_kpoint_spacing_ang_inv": policy_state.hidden_params.get("KPOINT_SPACING_ANG_INV"),
    }
    scf = {
        "cutoff_ry": parameters.get("CUTOFF_RY"),
        "rel_cutoff_ry": parameters.get("REL_CUTOFF_RY"),
        "eps_scf": parameters.get("EPS_SCF"),
        "max_scf": parameters.get("MAX_SCF"),
        "outer_eps_scf": parameters.get("OUTER_EPS_SCF"),
        "outer_max_scf": parameters.get("OUTER_MAX_SCF"),
        "qs_extrapolation": parameters.get("QS_EXTRAPOLATION"),
        "qs_extrapolation_order": parameters.get("QS_EXTRAPOLATION_ORDER"),
        "scf_guess": parameters.get("SCF_GUESS", "RESTART"),
        "added_mos": parameters.get("ADDED_MOS"),
        "band_added_mos": parameters.get("BAND_ADDED_MOS"),
        "electronic_temperature_k": parameters.get("ELEC_TEMP_K"),
    }
    summary = {
        "task_id": task_id,
        "derived_profile": {
            "material_profile": derived_profile.material_profile,
            "system_profile": derived_profile.system_profile,
            "recommended_periodicity": derived_profile.recommended_periodicity,
        },
        "route_decision": dict(route_decision or {}),
        "precision": {
            "label": precision_policy.get("label"),
            "task_family": precision_policy.get("task_family"),
            "notes": list(precision_policy.get("notes") or []),
        },
        "kmesh": kmesh,
        "scf": scf,
        "workflow": {
            "restart_mode": workflow_plan.get("restart_mode"),
            "downstream_goal": workflow_plan.get("downstream_goal"),
        },
        "hidden_params": dict(policy_state.hidden_params),
        "policy_warnings": list(policy_state.warnings),
        "blocked_requirements": list(policy_state.blocked_requirements),
        "provenance_detail": dict(policy_state.provenance),
    }
    if any(key in parameters for key in ("MD_STEPS", "TIMESTEP_FS", "TEMPERATURE_K", "THERMOSTAT_TYPE", "PRESSURE_BAR")):
        summary["md"] = {
            "md_steps": parameters.get("MD_STEPS"),
            "timestep_fs": parameters.get("TIMESTEP_FS"),
            "temperature_k": parameters.get("TEMPERATURE_K"),
            "thermostat_type": parameters.get("THERMOSTAT_TYPE"),
            "thermo_timecon_fs": parameters.get("THERMO_TIMECON_FS"),
            "pressure_bar": parameters.get("PRESSURE_BAR"),
            "baro_timecon_fs": parameters.get("BARO_TIMECON_FS"),
        }
    geometry_payload = {
        "max_geo_iter": parameters.get("MAX_GEO_ITER"),
        "max_cell_iter": parameters.get("MAX_CELL_ITER"),
        "max_force": parameters.get("MAX_FORCE"),
        "rms_force": parameters.get("RMS_FORCE"),
        "max_dr": parameters.get("MAX_DR"),
        "rms_dr": parameters.get("RMS_DR"),
        "external_pressure_bar": parameters.get("EXTERNAL_PRESSURE_BAR"),
        "pressure_tolerance_bar": parameters.get("PRESSURE_TOLERANCE_BAR"),
        "keep_angles": parameters.get("KEEP_ANGLES"),
        "keep_symmetry": parameters.get("KEEP_SYMMETRY"),
        "keep_space_group": policy_state.hidden_params.get("KEEP_SPACE_GROUP"),
    }
    if any(value is not None for value in geometry_payload.values()):
        summary["geometry"] = geometry_payload
    ot_payload = {
        "ot_preconditioner": parameters.get("OT_PRECONDITIONER"),
        "ot_minimizer": parameters.get("OT_MINIMIZER"),
        "ot_linesearch": parameters.get("OT_LINESEARCH"),
    }
    if any(value is not None for value in ot_payload.values()):
        summary["ot"] = ot_payload
    mixing_payload = {
        "mixing_method": parameters.get("MIXING_METHOD"),
        "mixing_alpha": parameters.get("MIXING_ALPHA"),
        "mixing_beta": parameters.get("MIXING_BETA"),
        "mixing_nbroyden": parameters.get("MIXING_NBROYDEN"),
    }
    if any(value is not None for value in mixing_payload.values()):
        summary["mixing"] = mixing_payload
    restart_payload = {
        "poisson_solver": parameters.get("POISSON_SOLVER"),
        "wfn_restart_file_name": parameters.get("WFN_RESTART_FILE_NAME"),
        "wfn_restart_line": parameters.get("WFN_RESTART_LINE_OPTIONAL"),
        "wfn_restart_recommended": policy_state.hidden_params.get("WFN_RESTART_RECOMMENDED"),
    }
    if any(value is not None and str(value).strip() != "" for value in restart_payload.values()):
        summary["restart"] = restart_payload
    thermostat_detail = {
        "nose_length": parameters.get("NOSE_LENGTH"),
        "nose_mts": parameters.get("NOSE_MTS"),
        "nose_yoshida": parameters.get("NOSE_YOSHIDA"),
        "scf_smear_method": parameters.get("SCF_SMEAR_METHOD"),
        "optimizer": parameters.get("OPTIMIZER"),
    }
    if any(value is not None for value in thermostat_detail.values()):
        summary["advanced_controls"] = thermostat_detail
    property_payload = {
        "nproc_rep": parameters.get("NPROC_REP"),
        "dx_ang": parameters.get("DX_ANG"),
        "nlumo_for_dos": parameters.get("NLUMO_FOR_DOS"),
    }
    if any(value is not None for value in property_payload.values()):
        summary["property"] = property_payload
    return summary


def _build_task_advice(
    repository: Cp2kTaskRepository,
    upload: _UploadedStructure,
    *,
    task_id: str,
    material_profile: str,
) -> dict[str, Any]:
    reasons: list[str] = []
    alternatives: list[dict[str, str]] = []
    fit = "good"
    spec = repository.get_task_spec(task_id)
    periodicity = spec.applicability.periodicity
    if material_profile == "slab_2d":
        if periodicity != "XY":
            fit = "mismatch"
            reasons.append("The uploaded structure looks slab-like, but the selected task is not the dedicated XY-periodic slab workflow.")
            alternatives.append({"task_id": "geo_opt_slab_xy", "reason": "Use the slab-specific template with PERIODIC XY and MT Poisson solver."})
        else:
            reasons.append("The slab-like structure matches the dedicated XY-periodic task.")
    elif material_profile == "molecule_isolated":
        if periodicity != "NONE":
            fit = "mismatch"
            reasons.append("The selected task expects a periodic structure, but the inferred material profile is molecular / non-periodic.")
            alternatives.append({"task_id": "vibrational_analysis_molecule", "reason": "Use the molecular template for isolated species or vibrational analysis."})
        else:
            reasons.append("The isolated molecular profile is consistent with the selected non-periodic task.")
    else:
        if periodicity == "NONE":
            fit = "mismatch"
            reasons.append("The selected task is non-periodic, but the uploaded structure is periodic.")
    if material_profile in {"metallic_risk", "f_element_correlated"}:
        if spec.applicability.gamma_only and not spec.applicability.metal_ok:
            fit = "risky" if fit == "good" else fit
            reasons.append("The selected task is Gamma/OT-oriented and not marked metal-friendly, while the material profile suggests metallic or strongly correlated behavior.")
            if task_id.startswith("sp_"):
                alternatives.append({"task_id": "sp_periodic_kpoints_smearing", "reason": "Smearing-enabled static workflow is safer for metallic-risk systems."})
            elif task_id.startswith("geo_opt_") or task_id == "cell_opt_crystal_kpoints":
                alternatives.append({"task_id": "geo_opt_slab_xy" if material_profile == "slab_2d" else "sp_periodic_kpoints_smearing", "reason": "Consider a smearing-enabled workflow or a more conservative pre-relax for metallic-risk systems."})
            elif task_id in {"aimd_nvt_gamma", "aimd_npt_i_gamma", "aimd_nve_gamma"}:
                reasons.append("Current AIMD templates are still Gamma-oriented; verify that Gamma-only BOMD is physically acceptable for this system.")
    if material_profile == "bulk_large_cell_supercell" and task_id in {"sp_periodic_kpoints_smearing", "geo_opt_crystal_kpoints", "cell_opt_crystal_kpoints"}:
        fit = "risky" if fit == "good" else fit
        reasons.append("The structure looks like a large supercell. Explicit k-point sampling may be overkill; Gamma-only large-cell workflows can be cheaper if the system is insulating.")
        if task_id.startswith("sp_"):
            alternatives.append({"task_id": "sp_periodic_gamma_ot", "reason": "Large insulating supercells often use Gamma-only OT static calculations."})
        if task_id.startswith("geo_opt_"):
            alternatives.append({"task_id": "geo_opt_periodic_gamma_ot", "reason": "Large insulating supercells often relax with Gamma-only OT geometry optimization."})
    if material_profile == "bulk_small_cell_crystal" and task_id in {"sp_periodic_gamma_ot", "geo_opt_periodic_gamma_ot"}:
        fit = "risky" if fit == "good" else fit
        reasons.append("The cell looks compact for a Gamma-only bulk workflow. Explicit Monkhorst-Pack sampling is usually safer for small primitive cells.")
        if task_id.startswith("sp_"):
            alternatives.append({"task_id": "sp_periodic_kpoints_smearing", "reason": "Use explicit k-points for small-cell static calculations."})
        if task_id.startswith("geo_opt_"):
            alternatives.append({"task_id": "geo_opt_crystal_kpoints", "reason": "Use explicit k-points for small-cell bulk relaxations."})
    if task_id == "band_structure_kpath":
        reasons.append("Band structure generation is only meaningful if the CIF represents a crystalline periodic phase with a sensible symmetry path.")
    if task_id == "pdos_gamma_supercell":
        reasons.append("PDOS gamma-supercell is most appropriate when the uploaded CIF is already a sufficiently large supercell.")

    deduped: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in alternatives:
        task_key = item["task_id"]
        if task_key == task_id or task_key in seen:
            continue
        seen.add(task_key)
        deduped.append(item)

    if not reasons:
        reasons.append("The selected task is broadly compatible with the inferred structure and material profile.")

    return {
        "fit": fit,
        "fit_label": {"good": "Good Fit", "risky": "Use With Care", "mismatch": "Likely Mismatch"}[fit],
        "reasons": reasons,
        "alternatives": deduped,
    }


def _task_precision_family(task_id: str) -> str:
    if task_id in {"geo_opt_periodic_gamma_ot", "geo_opt_crystal_kpoints", "geo_opt_slab_xy"}:
        return "relax"
    if task_id == "cell_opt_crystal_kpoints":
        return "cell_opt"
    if task_id in {"sp_periodic_gamma_ot", "sp_periodic_kpoints_smearing"}:
        return "static"
    if task_id in {"band_structure_kpath", "pdos_gamma_supercell"}:
        return "electronic"
    if task_id in {"aimd_nvt_gamma", "aimd_npt_i_gamma", "aimd_nve_gamma"}:
        return "aimd"
    return "static"


def _kmesh_parameters(upload: _UploadedStructure, *, task_id: str, material_profile: str) -> dict[str, int]:
    kx, ky, kz = _suggested_kmesh(
        upload,
        target_spacing_ang_inv=_kpoint_spacing_for_task(task_id, material_profile),
    )
    return {"KX": kx, "KY": ky, "KZ": kz}


def _suggested_kmesh(
    upload: _UploadedStructure,
    *,
    target_spacing_ang_inv: float,
    periodic_axes: tuple[int, ...] = (0, 1, 2),
) -> tuple[int, int, int]:
    counts = [1, 1, 1]
    for index in periodic_axes:
        reciprocal_length = float(upload.reciprocal_lengths[index] or 0.0)
        suggested = int(math.ceil((reciprocal_length / target_spacing_ang_inv) - 1.0e-9))
        counts[index] = max(1, min(12, suggested if suggested > 0 else 1))
    return counts[0], counts[1], counts[2]


def _kpoint_spacing_for_task(task_id: str, material_profile: str) -> float:
    return float(_build_precision_policy(material_profile, task_id=task_id)["kpoint_spacing_ang_inv"] or 0.20)


def _build_band_path_block(upload: _UploadedStructure) -> tuple[str, int]:
    try:
        from pymatgen.io.cp2k.inputs import KpointSet
        from pymatgen.symmetry.analyzer import SpacegroupAnalyzer
        from pymatgen.symmetry.bandstructure import HighSymmKpath
    except ModuleNotFoundError as exc:  # pragma: no cover - depends on local env
        raise RuntimeError(
            "pymatgen with spglib support is required to auto-build a band path from CIF. Install pymatgen>=2024.10."
        ) from exc

    structure = upload.pymatgen_structure
    if structure is None:
        raise RuntimeError("Band-path generation requires a periodic pymatgen Structure.")
    analyzer = SpacegroupAnalyzer(structure, symprec=0.01)
    standard = analyzer.get_primitive_standard_structure(international_monoclinic=False)
    kpath = HighSymmKpath(standard)
    segments: list[str] = []
    segment_count = 0
    for branch in kpath.kpath["path"]:
        for start_label, end_label in zip(branch[:-1], branch[1:]):
            kpoint_set = KpointSet(
                npoints=20,
                kpoints=[
                    (start_label, kpath.kpath["kpoints"][start_label]),
                    (end_label, kpath.kpath["kpoints"][end_label]),
                ],
                units="B_VECTOR",
            )
            segments.append(kpoint_set.get_str().rstrip())
            segment_count += 1
    if not segments:
        raise RuntimeError("Could not derive any band-path segments from the uploaded CIF.")
    return "\n".join(segments), segment_count


def _build_kind_blocks(unique_symbols: list[str]) -> tuple[str, list[str], list[str]]:
    missing = [symbol for symbol in unique_symbols if symbol not in _DEFAULT_KIND_LIBRARY]
    if missing:
        missing_text = ", ".join(missing)
        raise RuntimeError(
            "The bundled CP2K basis/potential defaults do not cover these elements yet: "
            f"{missing_text}. Please extend the kind library or edit KIND_BLOCKS manually."
        )
    lines: list[str] = []
    basis_files: list[str] = []
    potential_files: list[str] = []
    for symbol in unique_symbols:
        choice = _DEFAULT_KIND_LIBRARY[symbol]
        basis_file = choice.get("basis_file", "BASIS_MOLOPT")
        potential_file = choice.get("potential_file", "GTH_POTENTIALS")
        if basis_file not in basis_files:
            basis_files.append(basis_file)
        if potential_file not in potential_files:
            potential_files.append(potential_file)
        lines.extend(
            [
                f"&KIND {symbol}",
                f"  ELEMENT {symbol}",
                f"  BASIS_SET {choice['basis_set']}",
                f"  POTENTIAL {choice['potential']}",
                "&END KIND",
            ]
        )
    return "\n".join(lines), basis_files, potential_files


def _basis_file_lines(raw_files: Any) -> str:
    files = [str(item) for item in (raw_files or []) if str(item).strip()]
    if not files:
        files = ["BASIS_MOLOPT"]
    return "\n".join(f"BASIS_SET_FILE_NAME {item}" for item in files)


def _potential_file_lines(raw_files: Any) -> str:
    files = [str(item) for item in (raw_files or []) if str(item).strip()]
    if not files:
        files = ["GTH_POTENTIALS"]
    return "\n".join(f"POTENTIAL_FILE_NAME {item}" for item in files)


def _format_cell_block(vectors: list[tuple[float, float, float]]) -> str:
    labels = ("A", "B", "C")
    rows = list(zip(labels, vectors))
    return _format_labeled_vector_block(rows, label_width=2)


def _format_coord_block(symbols: list[str], positions: list[tuple[float, float, float]]) -> str:
    rows = list(zip(symbols, positions, strict=True))
    label_width = max(max((len(symbol) for symbol in symbols), default=2) + 6, 8)
    return _format_labeled_vector_block(rows, label_width=label_width)


def _molecule_box_lengths(positions: list[tuple[float, float, float]]) -> tuple[float, float, float]:
    axes = list(zip(*positions, strict=True)) if positions else [(0.0,), (0.0,), (0.0,)]
    spans = [max(axis) - min(axis) if axis else 0.0 for axis in axes]
    return tuple(max(span + 8.0, 15.0) for span in spans)


def _slab_axis_order(lengths: list[float]) -> tuple[list[int], int]:
    vacuum_axis = max(range(3), key=lambda index: lengths[index])
    periodic_axes = [index for index in range(3) if index != vacuum_axis]
    return periodic_axes + [vacuum_axis], vacuum_axis


def _looks_like_slab(lengths: list[float]) -> bool:
    if len(lengths) != 3:
        return False
    ordered = sorted(float(value) for value in lengths)
    return ordered[2] >= 1.25 * max(ordered[0], ordered[1])


def _format_labeled_vector_block(
    rows: list[tuple[str, tuple[float, float, float]]],
    *,
    label_width: int,
) -> str:
    if not rows:
        return ""
    formatted_vectors = [tuple(_format_decimal(value) for value in vector) for _, vector in rows]
    value_width = max(len(token) for vector in formatted_vectors for token in vector) + 3
    return "\n".join(
        f"{label:<{label_width}}"
        f"{vector[0]:>{value_width}}"
        f"{vector[1]:>{value_width}}"
        f"{vector[2]:>{value_width}}"
        for (label, _), vector in zip(rows, formatted_vectors, strict=True)
    )


def _format_decimal(value: float) -> str:
    text = f"{float(value):.8f}"
    if text == "-0.00000000":
        return "0.00000000"
    return text


_AXIS_LABELS = ("A", "B", "C")
_KPOINT_TASK_IDS = {
    "sp_periodic_kpoints_smearing",
    "geo_opt_crystal_kpoints",
    "cell_opt_crystal_kpoints",
    "geo_opt_slab_xy",
    "band_structure_kpath",
}
