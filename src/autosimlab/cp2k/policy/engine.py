from __future__ import annotations

import math
from copy import deepcopy
from typing import Any, Mapping

from ..launcher import render_pack_string
from ..models import BundleRequirement, OutputArtifactSpec, OutputBundles, OutputFileGroup, PrintBundlePlan, TaskOutputBundle, HandoffBundle, ExpectedOutput
from .compat import legacy_hidden_parameters, legacy_parameters, legacy_provenance_entries, legacy_render_payload, legacy_summary, legacy_validations
from .models import ParameterRegistryEntry, PolicyInput, PolicyOutput, PolicyParameterValue, ProvenanceEntry, Validation
from .registry import DEFAULT_PARAMETER_REGISTRY, registry_entry_for

_PRECISION_SCF_PARAMETER_NAMES = {
    "NGRIDS",
    "CUTOFF_RY",
    "REL_CUTOFF_RY",
    "EPS_DEFAULT",
    "EPS_SCF",
    "MAX_SCF",
    "ADDED_MOS",
    "BAND_ADDED_MOS",
    "SCF_GUESS",
    "QS_EXTRAPOLATION",
    "QS_EXTRAPOLATION_ORDER",
}

_SAMPLING_PARAMETER_NAMES = {
    "KX",
    "KY",
    "KZ",
    "KPOINT_SPACING_ANG_INV",
    "SAMPLING_MODE",
    "SAMPLING_SEED_CLASS",
}

_OUTPUT_PARAMETER_NAMES = {
    "BAND_ADDED_MOS",
    "NLUMO_FOR_DOS",
}

_MOTION_PARAMETER_NAMES = {
    "TIMESTEP_FS",
    "THERMO_TIMECON_FS",
    "BARO_TIMECON_FS",
    "PRESSURE_BAR",
    "MAX_GEO_ITER",
    "MAX_CELL_ITER",
    "KEEP_SYMMETRY",
    "KEEP_SPACE_GROUP",
}

_EXPLICIT_KPOINT_TASK_IDS = {
    "sp_periodic_kpoints_smearing",
    "geo_opt_slab_xy",
    "band_structure_kpath",
    "geo_opt_crystal_kpoints",
    "cell_opt_crystal_kpoints",
}

_MD_TASK_IDS = {
    "aimd_nve_gamma",
    "aimd_nvt_gamma",
    "aimd_npt_i_gamma",
}

_THERMOSTATTED_MD_TASK_IDS = {
    "aimd_nvt_gamma",
    "aimd_npt_i_gamma",
}

_NPT_MD_TASK_IDS = {
    "aimd_npt_i_gamma",
}

_GEO_OPT_TASK_IDS = {
    "geo_opt_periodic_gamma_ot",
    "geo_opt_crystal_kpoints",
    "geo_opt_slab_xy",
}

_CELL_OPT_TASK_IDS = {
    "cell_opt_crystal_kpoints",
}


class PolicyMergeEngine:
    def __init__(self, registry: Mapping[str, ParameterRegistryEntry] | None = None) -> None:
        self.registry = dict(registry or DEFAULT_PARAMETER_REGISTRY)
        self.parameters: dict[str, Any] = {}
        self.hidden_parameters: dict[str, Any] = {}
        self.provenance: dict[str, ProvenanceEntry] = {}
        self.validations: list[Validation] = []
        self.parameter_entries: dict[str, PolicyParameterValue] = {}

    def registry_entry(self, name: str, *, hidden: bool = False) -> ParameterRegistryEntry:
        return registry_entry_for(name, registry=self.registry, hidden=hidden)

    def register_value(self, name: str, value: Any, *, hidden: bool | None = None) -> None:
        entry = self.registry_entry(name, hidden=bool(hidden))
        hidden_value = entry.hidden if hidden is None else hidden
        target = self.hidden_parameters if hidden_value else self.parameters
        target[name] = value
        self.parameter_entries[name] = PolicyParameterValue(
            name=name,
            value=value,
            owner_class=entry.owner_class,
            merge_mode=entry.merge_mode,
            render_slot=entry.render_slot,
            hidden=hidden_value,
            editable=entry.editable,
            registered=entry.owner_class != "unregistered_compat",
        )

    def append_provenance(self, entry: ProvenanceEntry) -> None:
        self.provenance[entry.parameter] = entry

    def append_validation(self, validation: Validation) -> None:
        self.validations.append(validation)

    def snapshot(
        self,
        *,
        task_id: str,
        render_payload: Mapping[str, Any],
        legacy_summary_payload: Mapping[str, Any] | None = None,
        route_decision: Mapping[str, Any] | None = None,
        output_bundles: Mapping[str, Any] | None = None,
    ) -> PolicyOutput:
        return PolicyOutput(
            task_id=task_id,
            parameters=dict(self.parameters),
            hidden_parameters=dict(self.hidden_parameters),
            provenance=dict(self.provenance),
            validations=list(self.validations),
            render_payload=dict(render_payload),
            legacy_summary=deepcopy(dict(legacy_summary_payload or {})),
            route_decision=deepcopy(dict(route_decision or {})),
            parameter_entries=dict(self.parameter_entries),
            output_bundles=deepcopy(dict(output_bundles or {})),
        )


class Cp2kPolicyService:
    def __init__(
        self,
        repository: Any,
        *,
        registry: Mapping[str, ParameterRegistryEntry] | None = None,
    ) -> None:
        self.repository = repository
        self.registry = dict(registry or DEFAULT_PARAMETER_REGISTRY)

    def build_precision_scf_defaults(self, policy_input: PolicyInput) -> dict[str, Any]:
        values, _ = _resolve_precision_scf_scope(policy_input)
        return values

    def build_sampling_defaults(self, policy_input: PolicyInput) -> dict[str, Any]:
        values, _, _ = _resolve_sampling_scope(policy_input)
        return values

    def build_output_parameter_defaults(self, policy_input: PolicyInput) -> dict[str, Any]:
        values, _, _, _ = _resolve_output_scope(policy_input)
        return values

    def build_motion_defaults(self, policy_input: PolicyInput) -> dict[str, Any]:
        values, _, _, _ = _resolve_motion_scope(policy_input)
        return values

    def build_output_bundle_plan(self, policy_input: PolicyInput) -> dict[str, Any]:
        _, _, bundle_plan, _ = _resolve_output_scope(policy_input)
        return bundle_plan

    def resolve(self, policy_input: PolicyInput, *, legacy_payload: Mapping[str, Any]) -> PolicyOutput:
        engine = PolicyMergeEngine(self.registry)
        legacy_final_values = legacy_parameters(legacy_payload)
        route_decision = build_route_decision(policy_input)
        route_validations = _resolve_route_validations(
            policy_input,
            route_decision=route_decision,
            final_values=legacy_final_values,
        )

        for name, value in legacy_final_values.items():
            engine.register_value(name, value, hidden=False)
        for name, value in legacy_hidden_parameters(legacy_payload).items():
            engine.register_value(name, value, hidden=True)
        for entry in legacy_provenance_entries(legacy_payload).values():
            engine.append_provenance(entry)
        for validation in legacy_validations(legacy_payload):
            engine.append_validation(validation)

        scope_values, scope_provenance = _resolve_precision_scf_scope(
            policy_input,
            final_values=legacy_final_values,
        )
        sampling_values, sampling_provenance, sampling_validations = _resolve_sampling_scope(
            policy_input,
            final_values=legacy_final_values,
        )
        output_values, output_provenance, output_bundle_plan, output_validations = _resolve_output_scope(
            policy_input,
            final_values=legacy_final_values,
        )
        motion_values, motion_hidden_values, motion_provenance, motion_validations = _resolve_motion_scope(
            policy_input,
            final_values=legacy_final_values,
        )
        for name, value in scope_values.items():
            engine.register_value(name, value, hidden=False)
        for name, value in sampling_values.items():
            engine.register_value(name, value, hidden=name in _SAMPLING_PARAMETER_NAMES and name in {"SAMPLING_MODE", "SAMPLING_SEED_CLASS", "KPOINT_SPACING_ANG_INV"})
        for name, value in output_values.items():
            engine.register_value(name, value, hidden=False)
        for name, value in motion_values.items():
            engine.register_value(name, value, hidden=False)
        for name, value in motion_hidden_values.items():
            engine.register_value(name, value, hidden=True)
        for entry in scope_provenance.values():
            engine.append_provenance(entry)
        for entry in sampling_provenance.values():
            engine.append_provenance(entry)
        for entry in output_provenance.values():
            engine.append_provenance(entry)
        for entry in motion_provenance.values():
            engine.append_provenance(entry)
        for validation in sampling_validations:
            engine.append_validation(validation)
        for validation in output_validations:
            engine.append_validation(validation)
        for validation in motion_validations:
            engine.append_validation(validation)
        for validation in route_validations:
            engine.append_validation(validation)

        render_payload = legacy_render_payload(legacy_payload)
        render_payload.update(scope_values)
        render_payload.update(
            {
                key: value
                for key, value in {**sampling_values, **output_values}.items()
                if key not in {"SAMPLING_MODE", "SAMPLING_SEED_CLASS", "KPOINT_SPACING_ANG_INV"}
            }
        )
        render_payload.update(motion_values)
        merged_summary = _merge_scope_into_legacy_summary(
            legacy_summary(legacy_payload),
            scope_values=scope_values,
            scope_provenance=scope_provenance,
            sampling_values=sampling_values,
            sampling_provenance=sampling_provenance,
            output_values=output_values,
            output_provenance=output_provenance,
            motion_values=motion_values,
            motion_hidden_values=motion_hidden_values,
            motion_provenance=motion_provenance,
            validations=[*sampling_validations, *output_validations, *motion_validations, *route_validations],
            route_decision=route_decision,
        )
        merged_summary["validations"] = [item.as_dict() for item in engine.validations]
        return engine.snapshot(
            task_id=policy_input.task_id,
            render_payload=render_payload,
            legacy_summary_payload=merged_summary,
            route_decision=route_decision,
            output_bundles=output_bundle_plan,
        )


def _resolve_precision_scf_scope(
    policy_input: PolicyInput,
    *,
    final_values: Mapping[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, ProvenanceEntry]]:
    task_id = str(policy_input.task_id or "").strip()
    material_profile = _material_profile_name(policy_input.material_profile)
    precision_policy = build_precision_policy(material_profile, task_id=task_id)
    values: dict[str, Any] = {}
    provenance: dict[str, ProvenanceEntry] = {}

    final_value_map = dict(final_values or {})
    override_sources = {str(key).upper(): str(value) for key, value in policy_input.override_sources.items()}

    values["NGRIDS"] = 5
    provenance["NGRIDS"] = _single_origin_entry(
        "NGRIDS",
        value=values["NGRIDS"],
        layer="task_base",
        rule_id="tb.ngrids",
    )

    values["SCF_GUESS"] = "RESTART"
    provenance["SCF_GUESS"] = _single_origin_entry(
        "SCF_GUESS",
        value=values["SCF_GUESS"],
        layer="task_base",
        rule_id="tb.default_scf_guess",
    )

    qs_extrapolation, qs_extrapolation_order = _default_qs_extrapolation_settings(
        task_id,
        prepared_structure=policy_input.prepared_structure,
    )
    values["QS_EXTRAPOLATION"] = qs_extrapolation
    provenance["QS_EXTRAPOLATION"] = _single_origin_entry(
        "QS_EXTRAPOLATION",
        value=qs_extrapolation,
        layer="task_base",
        rule_id="tb.qs_extrapolation",
    )
    if qs_extrapolation_order != "":
        values["QS_EXTRAPOLATION_ORDER"] = qs_extrapolation_order
        provenance["QS_EXTRAPOLATION_ORDER"] = _single_origin_entry(
            "QS_EXTRAPOLATION_ORDER",
            value=qs_extrapolation_order,
            layer="task_base",
            rule_id="tb.qs_extrapolation_order",
        )

    cutoff_value = int(max(600, int(precision_policy["cutoff_ry"])))
    values["CUTOFF_RY"] = cutoff_value
    provenance["CUTOFF_RY"] = _multi_origin_entry(
        "CUTOFF_RY",
        final_value=cutoff_value,
        steps=[
            ("motherboard_defaults", "mb.global_cutoff", None, 600),
            ("derived_profile_modifiers", "dp.cutoff_floor", 600, cutoff_value),
        ],
    )

    rel_cutoff_value = int(max(60, int(precision_policy["rel_cutoff_ry"])))
    values["REL_CUTOFF_RY"] = rel_cutoff_value
    provenance["REL_CUTOFF_RY"] = _multi_origin_entry(
        "REL_CUTOFF_RY",
        final_value=rel_cutoff_value,
        steps=[
            ("motherboard_defaults", "mb.global_rel_cutoff", None, 60),
            ("derived_profile_modifiers", "dp.rel_cutoff_floor", 60, rel_cutoff_value),
        ],
    )

    eps_default_value = str(precision_policy["eps_default"])
    values["EPS_DEFAULT"] = eps_default_value
    provenance["EPS_DEFAULT"] = _multi_origin_entry(
        "EPS_DEFAULT",
        final_value=eps_default_value,
        steps=[
            ("motherboard_defaults", "mb.global_eps_default", None, "1.0E-10"),
            ("task_family_modifiers", "tf.eps_default", "1.0E-10", eps_default_value),
        ],
    )

    eps_scf_value = str(precision_policy["eps_scf"])
    values["EPS_SCF"] = eps_scf_value
    provenance["EPS_SCF"] = _single_origin_entry(
        "EPS_SCF",
        value=eps_scf_value,
        layer="task_family_modifiers",
        rule_id="tf.eps_scf",
    )

    max_scf_value = int(precision_policy["max_scf"])
    values["MAX_SCF"] = max_scf_value
    provenance["MAX_SCF"] = _single_origin_entry(
        "MAX_SCF",
        value=max_scf_value,
        layer="derived_profile_modifiers",
        rule_id="dp.max_scf",
    )

    added_mos_value, added_mos_rule = _added_mos_value(task_id, precision_policy)
    if added_mos_value is not None:
        values["ADDED_MOS"] = added_mos_value
        provenance["ADDED_MOS"] = _single_origin_entry(
            "ADDED_MOS",
            value=added_mos_value,
            layer="task_family_modifiers",
            rule_id=added_mos_rule,
        )

    band_added_mos_value = _band_added_mos_value(task_id, precision_policy)
    if band_added_mos_value is not None:
        values["BAND_ADDED_MOS"] = band_added_mos_value
        provenance["BAND_ADDED_MOS"] = _single_origin_entry(
            "BAND_ADDED_MOS",
            value=band_added_mos_value,
            layer="task_family_modifiers",
            rule_id="tf.band_added_mos",
        )

    for name, source in override_sources.items():
        if name not in _PRECISION_SCF_PARAMETER_NAMES:
            continue
        if name not in final_value_map:
            continue
        values[name] = final_value_map[name]
        provenance[name] = _append_override_entry(
            provenance.get(name),
            name=name,
            value=final_value_map[name],
            source=source,
        )

    return values, provenance


def _resolve_sampling_scope(
    policy_input: PolicyInput,
    *,
    final_values: Mapping[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, ProvenanceEntry], list[Validation]]:
    values: dict[str, Any] = {}
    provenance: dict[str, ProvenanceEntry] = {}
    validations: list[Validation] = []
    final_value_map = dict(final_values or {})
    override_sources = {str(key).upper(): str(value) for key, value in policy_input.override_sources.items()}
    derived_profile = _derived_profile_map(policy_input.derived_profile)
    material_profile = _material_profile_name(policy_input.material_profile)
    precision_policy = build_precision_policy(material_profile, task_id=policy_input.task_id)
    motherboard = str(policy_input.motherboard or "")

    seed_class = _sampling_seed_class_for_motherboard(motherboard)
    values["SAMPLING_SEED_CLASS"] = seed_class
    provenance["SAMPLING_SEED_CLASS"] = _single_origin_entry(
        "SAMPLING_SEED_CLASS",
        value=seed_class,
        layer="motherboard_defaults",
        rule_id="mb.sampling_seed",
    )

    sampling_mode = _sampling_mode_for_task(policy_input.task_id, derived_profile=derived_profile)
    values["SAMPLING_MODE"] = sampling_mode
    provenance["SAMPLING_MODE"] = _single_origin_entry(
        "SAMPLING_MODE",
        value=sampling_mode,
        layer="cif_computed_values",
        rule_id="cf.sampling_mode",
    )

    recommended_periodicity = str(derived_profile.get("recommended_periodicity") or "").upper()
    if recommended_periodicity == "NONE":
        values["KPOINT_SPACING_ANG_INV"] = None
        provenance["KPOINT_SPACING_ANG_INV"] = _single_origin_entry(
            "KPOINT_SPACING_ANG_INV",
            value=None,
            layer="cif_computed_values",
            rule_id="cf.clear_nonperiodic_kmesh",
        )
        return values, provenance, validations

    if sampling_mode == "gamma_like":
        default_mesh = {"KX": 1, "KY": 1, "KZ": 1}
        rule_map = {"KX": "cf.gamma_kx", "KY": "cf.gamma_ky", "KZ": "cf.gamma_kz"}
    else:
        periodic_axes = (0, 1) if policy_input.task_id == "geo_opt_slab_xy" else (0, 1, 2)
        default_mesh = _suggested_kmesh_from_policy_input(
            policy_input,
            target_spacing_ang_inv=float(precision_policy["kpoint_spacing_ang_inv"] or 0.20),
            periodic_axes=periodic_axes,
        )
        if policy_input.task_id == "geo_opt_slab_xy":
            default_mesh["KZ"] = 1
            rule_map = {"KX": "cf.slab_kx", "KY": "cf.slab_ky", "KZ": "cf.slab_kz_one"}
        else:
            rule_map = {"KX": "cf.kmesh_kx", "KY": "cf.kmesh_ky", "KZ": "cf.kmesh_kz"}

    for key in ("KX", "KY", "KZ"):
        if key in override_sources and key in final_value_map:
            values[key] = int(final_value_map[key])
            provenance[key] = _append_override_entry(
                provenance.get(key),
                name=key,
                value=values[key],
                source=override_sources[key],
            )
        elif key in default_mesh:
            values[key] = int(default_mesh[key])
            provenance[key] = _single_origin_entry(
                key,
                value=values[key],
                layer="cif_computed_values",
                rule_id=rule_map[key],
            )

    if all(key in values for key in ("KX", "KY", "KZ")):
        spacing = _effective_kpoint_spacing_from_mesh(
            reciprocal_lengths=_reciprocal_lengths(policy_input),
            kx=int(values["KX"]),
            ky=int(values["KY"]),
            kz=int(values["KZ"]),
            periodic_axes=(0, 1) if recommended_periodicity == "XY" else (0, 1, 2),
        )
        values["KPOINT_SPACING_ANG_INV"] = round(spacing, 4) if spacing is not None else None
        provenance["KPOINT_SPACING_ANG_INV"] = _single_origin_entry(
            "KPOINT_SPACING_ANG_INV",
            value=values["KPOINT_SPACING_ANG_INV"],
            layer="cif_computed_values",
            rule_id="cf.effective_spacing",
        )

    return values, provenance, validations


def _resolve_output_scope(
    policy_input: PolicyInput,
    *,
    final_values: Mapping[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, ProvenanceEntry], dict[str, Any], list[Validation]]:
    values: dict[str, Any] = {}
    provenance: dict[str, ProvenanceEntry] = {}
    validations: list[Validation] = []
    final_value_map = dict(final_values or {})
    override_sources = {str(key).upper(): str(value) for key, value in policy_input.override_sources.items()}
    precision_policy = build_precision_policy(_material_profile_name(policy_input.material_profile), task_id=policy_input.task_id)
    workflow_plan = dict(policy_input.workflow_plan)
    task_id = str(policy_input.task_id or "")

    if task_id == "pdos_gamma_supercell":
        default_nlumo = 80
        if "NLUMO_FOR_DOS" in override_sources and "NLUMO_FOR_DOS" in final_value_map:
            values["NLUMO_FOR_DOS"] = int(final_value_map["NLUMO_FOR_DOS"])
            provenance["NLUMO_FOR_DOS"] = _append_override_entry(
                provenance.get("NLUMO_FOR_DOS"),
                name="NLUMO_FOR_DOS",
                value=values["NLUMO_FOR_DOS"],
                source=override_sources["NLUMO_FOR_DOS"],
            )
        else:
            values["NLUMO_FOR_DOS"] = default_nlumo
            provenance["NLUMO_FOR_DOS"] = _single_origin_entry(
                "NLUMO_FOR_DOS",
                value=default_nlumo,
                layer="output_bundle_modifiers",
                rule_id="ob.dos_nlumo",
            )

    analysis_bundle = _analysis_bundle_plan_for_context(
        task_id=task_id,
        workflow_plan=workflow_plan,
        precision_policy=precision_policy,
        prepared_structure=policy_input.prepared_structure,
    )
    for item in analysis_bundle["validations"]:
        validations.append(item)

    return values, provenance, {"analysis_print_bundle": analysis_bundle["plan"]}, validations


def _resolve_motion_scope(
    policy_input: PolicyInput,
    *,
    final_values: Mapping[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, ProvenanceEntry], list[Validation]]:
    task_id = str(policy_input.task_id or "").strip()
    values: dict[str, Any] = {}
    hidden_values: dict[str, Any] = {}
    provenance: dict[str, ProvenanceEntry] = {}
    validations: list[Validation] = []
    final_value_map = dict(final_values or {})
    override_sources = {str(key).upper(): str(value) for key, value in policy_input.override_sources.items()}

    motion_defaults: dict[str, tuple[Any, str, str]] = {}
    if task_id in _MD_TASK_IDS:
        motion_defaults["TIMESTEP_FS"] = (0.5, "task_family_modifiers", "tf.md_timestep")
        validations.append(
            _motion_validation(
                code="motion.md.timestep.required",
                kind="require",
                parameter="TIMESTEP_FS",
                message="TIMESTEP_FS is required for molecular-dynamics workflows and is supplied by the policy layer.",
                condition="Triggered when the current workflow is molecular dynamics.",
                scenarios=["molecular_dynamics"],
            )
        )
    if task_id in _THERMOSTATTED_MD_TASK_IDS:
        motion_defaults["THERMO_TIMECON_FS"] = (100.0, "task_family_modifiers", "tf.md_thermo_timecon")
        validations.append(
            _motion_validation(
                code="motion.md.thermo_timecon.required",
                kind="require",
                parameter="THERMO_TIMECON_FS",
                message="THERMO_TIMECON_FS is required for thermostatted MD workflows and is supplied by the policy layer.",
                condition="Triggered when the workflow uses an explicit thermostat.",
                scenarios=["thermostatted_md"],
            )
        )
    if task_id in _NPT_MD_TASK_IDS:
        motion_defaults["PRESSURE_BAR"] = (1.0, "task_family_modifiers", "tf.md_pressure")
        motion_defaults["BARO_TIMECON_FS"] = (1000.0, "task_family_modifiers", "tf.md_baro_timecon")
        validations.extend(
            [
                _motion_validation(
                    code="motion.md.pressure.required",
                    kind="require",
                    parameter="PRESSURE_BAR",
                    message="PRESSURE_BAR is required for NPT MD workflows and is supplied by the policy layer.",
                    condition="Triggered when the workflow uses isotropic NPT pressure control.",
                    scenarios=["npt_md"],
                ),
                _motion_validation(
                    code="motion.md.baro_timecon.required",
                    kind="require",
                    parameter="BARO_TIMECON_FS",
                    message="BARO_TIMECON_FS is required for NPT MD workflows and is supplied by the policy layer.",
                    condition="Triggered when the workflow uses isotropic NPT pressure control.",
                    scenarios=["npt_md"],
                ),
            ]
        )
    if task_id in _GEO_OPT_TASK_IDS:
        max_geo_iter = 100 if task_id == "geo_opt_slab_xy" else 80
        motion_defaults["MAX_GEO_ITER"] = (max_geo_iter, "task_base", "tb.max_geo_iter")
        validations.append(
            _motion_validation(
                code="motion.geo.max_iter.required",
                kind="require",
                parameter="MAX_GEO_ITER",
                message="MAX_GEO_ITER is required for GEO_OPT workflows and is supplied by the policy layer.",
                condition="Triggered when the workflow is a geometry optimization.",
                scenarios=["geometry_optimization"],
            )
        )
    if task_id in _CELL_OPT_TASK_IDS:
        motion_defaults["MAX_CELL_ITER"] = (100, "task_base", "tb.max_cell_iter")
        motion_defaults["KEEP_SYMMETRY"] = ("F", "task_family_modifiers", "tf.cell_keep_symmetry")
        validations.extend(
            [
                _motion_validation(
                    code="motion.cell.max_iter.required",
                    kind="require",
                    parameter="MAX_CELL_ITER",
                    message="MAX_CELL_ITER is required for CELL_OPT workflows and is supplied by the policy layer.",
                    condition="Triggered when the workflow is a cell optimization.",
                    scenarios=["cell_optimization"],
                ),
                _motion_validation(
                    code="motion.cell.keep_space_group.alias",
                    kind="warn",
                    parameter="KEEP_SPACE_GROUP",
                    message="KEEP_SPACE_GROUP is derived from KEEP_SYMMETRY for CELL_OPT compatibility and provenance tracking.",
                    condition="Triggered when CELL_OPT mirrors KEEP_SYMMETRY into the hidden KEEP_SPACE_GROUP compatibility alias.",
                    scenarios=["cell_optimization"],
                ),
            ]
        )

    for name, (default_value, layer, rule_id) in motion_defaults.items():
        resolved_value = default_value
        if name in override_sources and name in final_value_map and _has_policy_value(final_value_map[name]):
            resolved_value = final_value_map[name]
        values[name] = resolved_value
        provenance_entry = _single_origin_entry(
            name,
            value=resolved_value,
            layer=layer,
            rule_id=rule_id,
        )
        if name in override_sources and name in final_value_map and _has_policy_value(final_value_map[name]):
            provenance_entry = _append_override_entry(
                provenance_entry,
                name=name,
                value=resolved_value,
                source=override_sources[name],
            )
        provenance[name] = provenance_entry

    if "KEEP_SYMMETRY" in values and task_id in _CELL_OPT_TASK_IDS:
        hidden_values["KEEP_SPACE_GROUP"] = values["KEEP_SYMMETRY"]
        provenance["KEEP_SPACE_GROUP"] = _single_origin_entry(
            "KEEP_SPACE_GROUP",
            value=hidden_values["KEEP_SPACE_GROUP"],
            layer="task_family_modifiers",
            rule_id="tf.cell_keep_space_group_alias",
        )

    if task_id not in _MD_TASK_IDS and _has_policy_value(final_value_map.get("TIMESTEP_FS")):
        validations.append(
            _motion_validation(
                code="motion.md.timestep.forbid_non_md",
                kind="forbid",
                parameter="TIMESTEP_FS",
                message="TIMESTEP_FS is only valid for MD workflows.",
                condition="Triggered when TIMESTEP_FS is supplied outside molecular dynamics.",
                scenarios=["non_molecular_dynamics"],
                blocking=True,
            )
        )
    if task_id not in _THERMOSTATTED_MD_TASK_IDS and _has_policy_value(final_value_map.get("THERMO_TIMECON_FS")):
        validations.append(
            _motion_validation(
                code="motion.md.thermo_timecon.forbid_non_thermostatted_md",
                kind="forbid",
                parameter="THERMO_TIMECON_FS",
                message="THERMO_TIMECON_FS is only valid for thermostatted MD workflows.",
                condition="Triggered when THERMO_TIMECON_FS is supplied outside NVT/NPT MD.",
                scenarios=["non_thermostatted_md"],
                blocking=True,
            )
        )
    if task_id not in _NPT_MD_TASK_IDS and _has_policy_value(final_value_map.get("PRESSURE_BAR")):
        validations.append(
            _motion_validation(
                code="motion.md.pressure.forbid_non_npt",
                kind="forbid",
                parameter="PRESSURE_BAR",
                message="PRESSURE_BAR is only valid for NPT MD workflows.",
                condition="Triggered when PRESSURE_BAR is supplied outside NPT MD.",
                scenarios=["non_npt_workflow"],
                blocking=True,
            )
        )
    if task_id not in _NPT_MD_TASK_IDS and _has_policy_value(final_value_map.get("BARO_TIMECON_FS")):
        validations.append(
            _motion_validation(
                code="motion.md.baro_timecon.forbid_non_npt",
                kind="forbid",
                parameter="BARO_TIMECON_FS",
                message="BARO_TIMECON_FS is only valid for NPT MD workflows.",
                condition="Triggered when BARO_TIMECON_FS is supplied outside NPT MD.",
                scenarios=["non_npt_workflow"],
                blocking=True,
            )
        )
    if task_id not in _GEO_OPT_TASK_IDS and _has_policy_value(final_value_map.get("MAX_GEO_ITER")):
        validations.append(
            _motion_validation(
                code="motion.geo.max_iter.forbid_non_geo_opt",
                kind="forbid",
                parameter="MAX_GEO_ITER",
                message="MAX_GEO_ITER is only valid for GEO_OPT workflows.",
                condition="Triggered when MAX_GEO_ITER is supplied outside geometry optimization.",
                scenarios=["non_geometry_optimization"],
                blocking=True,
            )
        )
    if task_id not in _CELL_OPT_TASK_IDS and _has_policy_value(final_value_map.get("MAX_CELL_ITER")):
        validations.append(
            _motion_validation(
                code="motion.cell.max_iter.forbid_non_cell_opt",
                kind="forbid",
                parameter="MAX_CELL_ITER",
                message="MAX_CELL_ITER is only valid for CELL_OPT workflows.",
                condition="Triggered when MAX_CELL_ITER is supplied outside cell optimization.",
                scenarios=["non_cell_optimization"],
                blocking=True,
            )
        )
    if task_id not in _CELL_OPT_TASK_IDS and _has_policy_value(final_value_map.get("KEEP_SYMMETRY")):
        validations.append(
            _motion_validation(
                code="motion.cell.keep_space_group.forbid_non_cell_opt",
                kind="forbid",
                parameter="KEEP_SPACE_GROUP",
                message="KEEP_SPACE_GROUP/KEEP_SYMMETRY is only valid for CELL_OPT workflows.",
                condition="Triggered when KEEP_SYMMETRY is supplied outside cell optimization.",
                scenarios=["non_cell_optimization"],
                blocking=True,
            )
        )

    return values, hidden_values, provenance, validations


def build_precision_policy(material_profile: str, *, task_id: str) -> dict[str, Any]:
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
        "notes": [],
    }


def _material_profile_name(payload: Mapping[str, Any]) -> str:
    return str(payload.get("profile") or payload.get("material_profile") or "bulk_small_cell_crystal")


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


def _default_qs_extrapolation_settings(task_id: str, *, prepared_structure: Any | None = None) -> tuple[str, int | str]:
    uses_explicit_kpoints = bool(prepared_structure and getattr(prepared_structure, "needs_kpoints", False)) or task_id in _EXPLICIT_KPOINT_TASK_IDS
    if uses_explicit_kpoints:
        return "USE_GUESS", ""
    return "ASPC", 3


def _added_mos_value(task_id: str, precision_policy: Mapping[str, Any]) -> tuple[int | None, str]:
    added_mos = int(precision_policy["added_mos"])
    if task_id in {"sp_periodic_kpoints_smearing", "geo_opt_crystal_kpoints", "cell_opt_crystal_kpoints", "geo_opt_slab_xy"}:
        return added_mos, "tf.added_mos_explicit_k"
    if task_id == "band_structure_kpath":
        return added_mos, "tf.band_added_mos_seed"
    if task_id == "pdos_gamma_supercell":
        return max(added_mos, 16), "tf.dos_added_mos"
    return None, ""


def _band_added_mos_value(task_id: str, precision_policy: Mapping[str, Any]) -> int | None:
    if task_id != "band_structure_kpath":
        return None
    return max(int(precision_policy["added_mos"]), 16)


def _derived_profile_map(derived_profile: Any) -> dict[str, Any]:
    if isinstance(derived_profile, Mapping):
        return dict(derived_profile)
    if hasattr(derived_profile, "as_summary"):
        return dict(derived_profile.as_summary())
    return {}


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


def _sampling_mode_for_task(task_id: str, *, derived_profile: Mapping[str, Any]) -> str:
    if str(derived_profile.get("recommended_periodicity") or "").upper() == "NONE":
        return "none"
    if task_id in {"sp_periodic_gamma_ot", "geo_opt_periodic_gamma_ot", "aimd_nve_gamma", "aimd_nvt_gamma", "aimd_npt_i_gamma", "pdos_gamma_supercell"}:
        return "gamma_like"
    return "explicit_k_like"


def _suggested_kmesh_from_policy_input(
    policy_input: PolicyInput,
    *,
    target_spacing_ang_inv: float,
    periodic_axes: tuple[int, ...],
) -> dict[str, int]:
    reciprocal_lengths = _reciprocal_lengths(policy_input)
    counts = {"KX": 1, "KY": 1, "KZ": 1}
    for axis in periodic_axes:
        reciprocal_length = reciprocal_lengths[axis] if axis < len(reciprocal_lengths) else 0.0
        if reciprocal_length <= 0.0:
            count = 1
        else:
            count = max(1, math.ceil(reciprocal_length / max(target_spacing_ang_inv, 1.0e-6) - 1.0e-9))
        counts[("KX", "KY", "KZ")[axis]] = int(count)
    return counts


def _reciprocal_lengths(policy_input: PolicyInput) -> list[float]:
    derived = _derived_profile_map(policy_input.derived_profile)
    values = derived.get("reciprocal_lengths_ang_inv") or []
    return [float(item) for item in values]


def build_route_decision(policy_input: PolicyInput) -> dict[str, Any]:
    derived = _derived_profile_map(policy_input.derived_profile)
    judgements = derived.get("judgements") or {}
    metallic_judgement = dict(judgements.get("metallic_risk") or {})
    recommended_periodicity = str(derived.get("recommended_periodicity") or "XYZ").upper() or "XYZ"
    vacuum_axis = derived.get("vacuum_axis")
    motherboard = str(policy_input.motherboard or "").strip()
    material_profile = _material_profile_name(policy_input.material_profile)
    route_family = _route_task_family(policy_input)
    sister_task_id = _explicit_k_sister_task_id(route_family)
    target_spacing_ang_inv = float(
        build_precision_policy(material_profile, task_id=sister_task_id)["kpoint_spacing_ang_inv"] or 0.20
    )

    slab_like = bool(derived.get("slab_like"))
    interface_like = bool(derived.get("interface_like")) or motherboard.startswith("interface")
    liquid_like = motherboard == "liquid_amorphous" or str(derived.get("system_profile") or "") == "liquid_amorphous"
    large_cell = bool(derived.get("large_cell"))
    metallic_risk_level = str(
        (derived.get("electronic_risk_profile") or {}).get("metallic_risk")
        or metallic_judgement.get("value")
        or ""
    ).strip()
    metallicity_confidence = str(metallic_judgement.get("confidence") or "medium")
    metal_family_signal = motherboard in {"bulk_3d_metal", "slab_metal", "interface_metal"}
    metallic_risk = bool(derived.get("metallic_risk")) or material_profile in {
        "metallic_risk",
        "f_element_correlated",
    }

    periodic_axes: tuple[int, ...]
    if recommended_periodicity == "NONE":
        periodic_axes = ()
    elif recommended_periodicity == "XY":
        periodic_axes = (0, 1)
    else:
        periodic_axes = (0, 1, 2)

    estimated_counts = {"KX": 1, "KY": 1, "KZ": 1}
    if periodic_axes:
        estimated_counts = _capped_suggested_kmesh_from_policy_input(
            policy_input,
            target_spacing_ang_inv=target_spacing_ang_inv,
            periodic_axes=periodic_axes,
        )
    if recommended_periodicity == "XY":
        estimated_counts["KZ"] = 1

    estimated_kmesh = {
        "kx": int(estimated_counts["KX"]),
        "ky": int(estimated_counts["KY"]),
        "kz": int(estimated_counts["KZ"]),
        "label": f"{estimated_counts['KX']} x {estimated_counts['KY']} x {estimated_counts['KZ']}",
        "target_spacing_ang_inv": round(target_spacing_ang_inv, 4) if periodic_axes else None,
    }
    gamma_mesh_only = (
        estimated_counts["KX"] == 1
        and estimated_counts["KY"] == 1
        and estimated_counts["KZ"] == 1
    )
    bulk_xyz_candidate = (
        recommended_periodicity == "XYZ"
        and not slab_like
        and not interface_like
        and not liquid_like
    )

    if recommended_periodicity == "NONE":
        sampling_mode = "none"
    elif not bulk_xyz_candidate:
        sampling_mode = "explicit_k_like"
    elif not gamma_mesh_only:
        sampling_mode = "explicit_k_like"
    elif large_cell:
        sampling_mode = "gamma_like"
    else:
        sampling_mode = "explicit_k_like"

    if metallic_risk or metal_family_signal:
        scf_route = "diag_smearing_like"
    elif sampling_mode == "gamma_like":
        scf_route = "ot_like"
    elif sampling_mode == "none":
        scf_route = "diag_like"
    else:
        scf_route = "diag_like"

    route_reasoning: list[str] = []
    if recommended_periodicity == "NONE":
        route_reasoning.append(
            "Recommended PERIODIC NONE makes reciprocal-space sampling optional, so the route stays non-periodic."
        )
    elif slab_like:
        axis_text = f" with vacuum axis {vacuum_axis}" if vacuum_axis else ""
        route_reasoning.append(
            f"Recommended PERIODIC XY{axis_text} keeps the structure on the slab/2D side of the routing logic."
        )
    elif interface_like:
        route_reasoning.append(
            "Interface-like topology or motherboard signals keep this case on the explicit-k side instead of treating it as a bulk Gamma case."
        )
    elif liquid_like:
        route_reasoning.append(
            "Liquid/amorphous routing is treated conservatively and stays off the Gamma-only bulk shortcut."
        )
    else:
        route_reasoning.append(
            f"Recommended PERIODIC {recommended_periodicity} with no slab/interface/liquid signal keeps the structure eligible for bulk routing."
        )

    route_reasoning.append(
        f"Reciprocal-space cell metrics imply an explicit-k sister mesh around {estimated_kmesh['label']} using {sister_task_id} spacing {target_spacing_ang_inv:.2f} 1/Å."
    )

    if scf_route == "diag_smearing_like":
        route_reasoning.append(
            "Metallic risk or metal-family motherboard signals keep the SCF route on diagonalization with smearing headroom instead of OT."
        )
    elif scf_route == "ot_like":
        route_reasoning.append(
            "Only the large-cell, non-metal bulk path with an estimated 1 x 1 x 1 mesh is allowed to stay on the OT-like SCF route."
        )
    else:
        route_reasoning.append(
            "The route keeps diagonalization-style SCF because explicit k-point sampling is still needed even without a forced metallic signal."
        )

    if sampling_mode != "gamma_like":
        if not bulk_xyz_candidate:
            route_reasoning.append(
                "Gamma-only routing was rejected because this case is not a plain XYZ bulk system after structural classification."
            )
        elif not gamma_mesh_only:
            route_reasoning.append(
                f"Gamma-only routing was rejected because the estimated explicit-k mesh is {estimated_kmesh['label']}, not 1 x 1 x 1."
            )
        else:
            route_reasoning.append(
                "Gamma-only routing was rejected because the structure is still below the large-cell threshold even though the reciprocal mesh is minimal."
            )
    elif scf_route != "ot_like":
        route_reasoning.append(
            "OT was rejected because metallic-risk or metal-family routing takes precedence over Gamma-only SCF shortcuts."
        )

    route_inputs = {
        "recommended_periodicity": recommended_periodicity,
        "slab_like": slab_like,
        "interface_like": interface_like,
        "liquid_like": liquid_like,
        "vacuum_axis": vacuum_axis,
        "large_cell": large_cell,
        "metallic_risk": metallic_risk,
        "metallic_risk_level": metallic_risk_level,
        "motherboard": motherboard,
    }
    return {
        "sampling_mode": sampling_mode,
        "estimated_kmesh": estimated_kmesh,
        "scf_route": scf_route,
        "metallicity_confidence": metallicity_confidence,
        "route_reasoning": route_reasoning,
        "route_inputs": route_inputs,
    }


def _route_task_family(policy_input: PolicyInput) -> str:
    blueprint = str(policy_input.task_blueprint or "").strip()
    if blueprint in {"geo_opt", "cell_opt_bulk", "cell_opt_slab"}:
        return "relax"
    if blueprint in {"energy", "energy_force", "band_path", "dos_pdos"}:
        return "static"
    task_id = str(policy_input.task_id or "").strip()
    if task_id in _GEO_OPT_TASK_IDS or task_id in _CELL_OPT_TASK_IDS:
        return "relax"
    if task_id in {"sp_periodic_gamma_ot", "sp_periodic_kpoints_smearing", "band_structure_kpath", "pdos_gamma_supercell"}:
        return "static"
    return "static"


def _explicit_k_sister_task_id(route_family: str) -> str:
    if route_family == "relax":
        return "geo_opt_crystal_kpoints"
    return "sp_periodic_kpoints_smearing"


def _capped_suggested_kmesh_from_policy_input(
    policy_input: PolicyInput,
    *,
    target_spacing_ang_inv: float,
    periodic_axes: tuple[int, ...],
) -> dict[str, int]:
    counts = _suggested_kmesh_from_policy_input(
        policy_input,
        target_spacing_ang_inv=target_spacing_ang_inv,
        periodic_axes=periodic_axes,
    )
    return {
        key: max(1, min(12, int(value)))
        for key, value in counts.items()
    }


def _effective_kpoint_spacing_from_mesh(
    *,
    reciprocal_lengths: list[float],
    kx: int,
    ky: int,
    kz: int,
    periodic_axes: tuple[int, ...],
) -> float | None:
    values: list[float] = []
    counts = {0: kx, 1: ky, 2: kz}
    for axis in periodic_axes:
        reciprocal_length = reciprocal_lengths[axis] if axis < len(reciprocal_lengths) else 0.0
        count = max(1, int(counts[axis]))
        if reciprocal_length > 0.0:
            values.append(reciprocal_length / count)
    return max(values) if values else None


def _analysis_bundle_plan_for_context(
    *,
    task_id: str,
    workflow_plan: Mapping[str, Any],
    precision_policy: Mapping[str, Any],
    prepared_structure: Any | None,
) -> dict[str, Any]:
    goal = str(workflow_plan.get("downstream_goal") or "none")
    validations: list[Validation] = []
    plan = {
        "bundle_id": "analysis_print_bundle",
        "label": "Analysis print bundle",
        "settings": [],
        "files": [],
        "reasons": [],
        "requirements": [],
        "apply_now": False,
    }

    if task_id == "band_structure_kpath":
        plan["settings"] = ["FORCE_EVAL/DFT/PRINT/BAND_STRUCTURE"]
        plan["reasons"] = ["Band structure output for the current canonical task is rendered from the policy analysis bundle."]
        plan["requirements"] = [
            _bundle_requirement(
                code="bundle.band.requires_explicit_kpoints",
                kind="parameter",
                message="Band structure requires explicit Monkhorst-Pack sampling.",
                parameter="KX/KY/KZ",
                requested_value="explicit_kpoints",
            ),
            _bundle_requirement(
                code="bundle.band.requires_added_mos",
                kind="parameter",
                message="Band structure output needs extra unoccupied states.",
                parameter="BAND_ADDED_MOS",
                requested_value=max(int(precision_policy["added_mos"]), 16),
            ),
        ]
        plan["apply_now"] = True
        if not getattr(prepared_structure, "band_path_block", None):
            validation = Validation(
                code="wf.band_path_requires_source",
                severity="error",
                message="Band-path workflows require a traceable path source.",
                parameter="BAND_PATH_BLOCK",
                source_layer="output_bundle_modifiers",
                blocking=True,
            )
            validations.append(validation)
            plan["requirements"].append(
                _bundle_requirement(
                    code=validation.code,
                    kind="validation",
                    message=validation.message,
                    parameter="BAND_PATH_BLOCK",
                    blocking=True,
                )
            )
    elif task_id == "pdos_gamma_supercell":
        plan["settings"] = ["FORCE_EVAL/DFT/PRINT/DOS", "FORCE_EVAL/DFT/PRINT/PDOS"]
        plan["reasons"] = ["DOS / PDOS output for the current canonical task is rendered from the policy analysis bundle."]
        plan["requirements"] = [
            _bundle_requirement(
                code="bundle.dos.requires_added_mos",
                kind="parameter",
                message="DOS / PDOS output needs extra unoccupied states.",
                parameter="ADDED_MOS",
                requested_value=max(int(precision_policy["added_mos"]), 16),
            ),
            _bundle_requirement(
                code="bundle.dos.requires_nlumo",
                kind="parameter",
                message="PDOS output needs an explicit NLUMO window.",
                parameter="NLUMO_FOR_DOS",
                requested_value=80,
            ),
        ]
        plan["apply_now"] = True
    elif goal == "dos_pdos":
        plan["settings"] = ["FORCE_EVAL/DFT/PRINT/DOS", "FORCE_EVAL/DFT/PRINT/PDOS"]
        plan["reasons"] = ["Downstream DOS / PDOS stays in an output bundle instead of rewriting the current task."]
        plan["requirements"] = [
            _bundle_requirement(
                code="bundle.dos.requires_bridge_static",
                kind="workflow",
                message="DOS / PDOS should be emitted from a downstream bridge-static step.",
                parameter="FOLLOWON_BRIDGE_STATIC_REQUIRED",
                requested_value=True,
            ),
            _bundle_requirement(
                code="bundle.dos.requires_added_mos",
                kind="parameter",
                message="Downstream DOS / PDOS needs extra virtual states.",
                parameter="ADDED_MOS",
                requested_value=max(int(precision_policy["added_mos"]), 16),
            ),
            _bundle_requirement(
                code="bundle.dos.requires_nlumo",
                kind="parameter",
                message="Downstream PDOS needs an explicit NLUMO window.",
                parameter="NLUMO_FOR_DOS",
                requested_value=80,
            ),
        ]
    elif goal == "band_path":
        plan["settings"] = ["FORCE_EVAL/DFT/PRINT/BAND_STRUCTURE"]
        plan["reasons"] = ["Band output is represented as a downstream analysis bundle."]
        plan["requirements"] = [
            _bundle_requirement(
                code="bundle.band.requires_bridge_static",
                kind="workflow",
                message="Band structure should be emitted from a downstream bridge-static step.",
                parameter="FOLLOWON_BRIDGE_STATIC_REQUIRED",
                requested_value=True,
            ),
            _bundle_requirement(
                code="bundle.band.requires_explicit_kpoints",
                kind="parameter",
                message="Band structure requires explicit Monkhorst-Pack sampling.",
                parameter="KX/KY/KZ",
                requested_value="explicit_kpoints",
            ),
            _bundle_requirement(
                code="bundle.band.requires_added_mos",
                kind="parameter",
                message="Band structure output needs extra unoccupied states.",
                parameter="BAND_ADDED_MOS",
                requested_value=max(int(precision_policy["added_mos"]), 16),
            ),
        ]
        if not getattr(prepared_structure, "band_path_block", None):
            validation = Validation(
                code="wf.band_path_requires_source",
                severity="error",
                message="Band-path workflows require a traceable path source.",
                parameter="BAND_PATH_BLOCK",
                source_layer="output_bundle_modifiers",
                blocking=True,
            )
            validations.append(validation)
            plan["requirements"].append(
                _bundle_requirement(
                    code=validation.code,
                    kind="validation",
                    message=validation.message,
                    parameter="BAND_PATH_BLOCK",
                    blocking=True,
                )
            )
    elif goal == "charges":
        plan["settings"] = [
            "FORCE_EVAL/DFT/PRINT/HIRSHFELD",
            "FORCE_EVAL/DFT/PRINT/MULLIKEN",
            "FORCE_EVAL/DFT/PRINT/LOWDIN",
            "FORCE_EVAL/DFT/PRINT/TOT_DENSITY_CUBE",
            "FORCE_EVAL/DFT/PRINT/ELF_CUBE",
            "FORCE_EVAL/DFT/PRINT/MO_CUBES",
        ]
        plan["reasons"] = ["Charge / cube exports stay as downstream bundles rather than mutating the current task."]
        plan["requirements"] = [
            _bundle_requirement(
                code="bundle.charges.requires_bridge_static",
                kind="workflow",
                message="Charge and cube outputs should be emitted from a downstream bridge-static step.",
                parameter="FOLLOWON_BRIDGE_STATIC_REQUIRED",
                requested_value=True,
            ),
        ]
    elif goal == "mo_molden":
        plan["settings"] = ["FORCE_EVAL/DFT/PRINT/MO_MOLDEN"]
        plan["reasons"] = ["MO / Molden export stays as a downstream bundle."]
        plan["requirements"] = [
            _bundle_requirement(
                code="bundle.mo.requires_bridge_static",
                kind="workflow",
                message="MO / Molden output should be emitted from a downstream bridge-static step.",
                parameter="FOLLOWON_BRIDGE_STATIC_REQUIRED",
                requested_value=True,
            ),
            _bundle_requirement(
                code="bundle.mo.requires_added_mos",
                kind="parameter",
                message="MO / Molden export usually needs extra virtual states.",
                parameter="ADDED_MOS",
                requested_value=max(int(precision_policy["added_mos"]), 16),
            ),
        ]

    return {"plan": plan, "validations": validations}


def _bundle_requirement(
    *,
    code: str,
    kind: str,
    message: str,
    parameter: str | None = None,
    requested_value: Any | None = None,
    blocking: bool = False,
) -> dict[str, Any]:
    return BundleRequirement(
        code=code,
        kind=kind,
        message=message,
        parameter=parameter,
        requested_value=requested_value,
        blocking=blocking,
    ).as_dict()


def _route_validation(
    *,
    code: str,
    kind: str,
    parameter: str | None,
    message: str,
    condition: str,
    scenarios: list[str],
    blocking: bool = False,
) -> Validation:
    return Validation(
        code=code,
        kind=kind,
        severity="error" if blocking else "warning",
        message=message,
        parameter=parameter,
        source_layer="route_policy",
        blocking=blocking,
        condition=condition,
        scenarios=scenarios,
    )


def _motion_validation(
    *,
    code: str,
    kind: str,
    parameter: str | None,
    message: str,
    condition: str,
    scenarios: list[str],
    blocking: bool = False,
) -> Validation:
    return Validation(
        code=code,
        kind=kind,
        severity="error" if blocking else "info",
        message=message,
        parameter=parameter,
        source_layer="motion_policy",
        blocking=blocking,
        condition=condition,
        scenarios=scenarios,
    )


def _has_policy_value(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    return True


def _resolve_route_validations(
    policy_input: PolicyInput,
    *,
    route_decision: Mapping[str, Any],
    final_values: Mapping[str, Any],
) -> list[Validation]:
    validations: list[Validation] = []
    derived_profile = _derived_profile_map(policy_input.derived_profile)
    route_inputs = dict(route_decision.get("route_inputs") or {})
    estimated_kmesh = dict(route_decision.get("estimated_kmesh") or {})
    estimated_label = str(estimated_kmesh.get("label") or "").strip() or "1 x 1 x 1"
    recommended_periodicity = str(route_inputs.get("recommended_periodicity") or derived_profile.get("recommended_periodicity") or "").upper()
    current_sampling_mode = _sampling_mode_for_task(str(policy_input.task_id or "").strip(), derived_profile=derived_profile)
    current_scf_route = _resolved_scf_route_for_payload(str(policy_input.task_id or "").strip(), final_values)

    if (
        recommended_periodicity == "XYZ"
        and current_sampling_mode == "gamma_like"
        and estimated_label != "1 x 1 x 1"
    ):
        validations.append(
            _route_validation(
                code="route.sampling.gamma_bulk_mesh.warn",
                kind="warn",
                parameter="SAMPLING_MODE",
                message=f"The current task stays Gamma-oriented, but the estimated explicit-k mesh is {estimated_label} for this 3D periodic cell. Treat Gamma-only sampling as a manual shortcut, not a neutral default.",
                condition="Triggered when a Gamma-oriented task is selected for a 3D periodic bulk structure whose estimated explicit-k mesh is larger than 1 x 1 x 1.",
                scenarios=["gamma_task_with_explicit_kmesh"],
            )
        )

    if bool(route_inputs.get("metallic_risk")) and current_scf_route == "ot_like":
        validations.append(
            _route_validation(
                code="route.scf.ot_with_metallic_risk.require",
                kind="require",
                parameter="SCF_ROUTE",
                message="The structure carries metallic-risk signals, but the current task still resolves to an OT-oriented SCF route. Confirm that Gamma/OT is physically justified before using it as the starting point.",
                condition="Triggered when metallic-risk classification is true but the resolved task/input path remains OT-oriented.",
                scenarios=["metallic_risk_with_ot_route"],
            )
        )

    topology_like = bool(route_inputs.get("slab_like")) or bool(route_inputs.get("interface_like")) or bool(route_inputs.get("liquid_like"))
    if topology_like and current_sampling_mode == "gamma_like":
        scenario = (
            "slab_nonperiodic_axis_mismatch"
            if recommended_periodicity == "XY"
            else "topology_requires_explicit_k"
        )
        message = (
            "The structure looks slab-like with a non-periodic axis, but the current task still uses a Gamma-oriented bulk sampling route. Use an explicit-k slab-style route or confirm the mismatch manually."
            if recommended_periodicity == "XY"
            else "The structure carries slab/interface/liquid-like topology signals, but the current task still uses a Gamma-oriented bulk sampling route. Confirm that this mismatch is intentional."
        )
        condition = (
            "Triggered when slab-like routing recommends an explicit-k treatment for a structure with a non-periodic axis, but the resolved task remains Gamma-oriented."
            if recommended_periodicity == "XY"
            else "Triggered when slab/interface/liquid-like topology signals recommend explicit-k sampling, but the resolved task remains Gamma-oriented."
        )
        validations.append(
            _route_validation(
                code="route.sampling.topology_explicit_k.require",
                kind="require",
                parameter="SAMPLING_MODE",
                message=message,
                condition=condition,
                scenarios=[scenario],
            )
        )

    return validations


def _resolved_scf_route_for_payload(task_id: str, final_values: Mapping[str, Any]) -> str:
    if _has_policy_value(final_values.get("SCF_SMEAR_METHOD")):
        return "diag_smearing_like"
    if task_id in {"sp_periodic_gamma_ot", "geo_opt_periodic_gamma_ot", "aimd_nve_gamma", "aimd_nvt_gamma", "aimd_npt_i_gamma", "vibrational_analysis_molecule"}:
        return "ot_like"
    if any(_has_policy_value(final_values.get(key)) for key in ("OT_PRECONDITIONER", "OT_MINIMIZER", "OT_LINESEARCH")) and task_id.startswith(("sp_", "geo_opt_", "aimd_", "vibrational_")):
        return "ot_like"
    return "diag_like"


def _source_basis(layer: str) -> list[str]:
    if layer == "task_base":
        return ["policy_layer", "repo_current_behavior"]
    if layer == "motherboard_defaults":
        return ["policy_layer", "repo_current_behavior", "html_current_behavior"]
    if layer in {"derived_profile_modifiers", "task_family_modifiers"}:
        return ["policy_layer", "repo_current_behavior", "normalized_policy"]
    if layer == "patch":
        return ["policy_layer", "builder_patch"]
    return ["policy_layer", "normalized_policy"]


def _history_item(
    seq: int,
    layer: str,
    rule_id: str,
    before: Any,
    after: Any,
) -> dict[str, Any]:
    return {
        "seq": seq,
        "layer": layer,
        "rule_id": rule_id,
        "op": "set",
        "before": before,
        "after": after,
        "source_basis": _source_basis(layer),
        "computed_from": [],
        "overridden_later": False,
        "hidden": False,
    }


def _single_origin_entry(parameter: str, *, value: Any, layer: str, rule_id: str) -> ProvenanceEntry:
    return ProvenanceEntry(
        parameter=parameter,
        owner_class=registry_entry_for(parameter).owner_class,
        merge_mode=registry_entry_for(parameter).merge_mode,
        render_slot=registry_entry_for(parameter).render_slot,
        final_value=value,
        final_origin={
            "layer": layer,
            "rule_id": rule_id,
            "source_basis": _source_basis(layer),
            "is_cif_computed": False,
            "is_user_override": False,
            "is_hand_edited_override": False,
        },
        history=[_history_item(1, layer, rule_id, None, value)],
    )


def _multi_origin_entry(
    parameter: str,
    *,
    final_value: Any,
    steps: list[tuple[str, str, Any, Any]],
) -> ProvenanceEntry:
    history = [_history_item(index, layer, rule_id, before, after) for index, (layer, rule_id, before, after) in enumerate(steps, start=1)]
    layer, rule_id, _, _ = steps[-1]
    return ProvenanceEntry(
        parameter=parameter,
        owner_class=registry_entry_for(parameter).owner_class,
        merge_mode=registry_entry_for(parameter).merge_mode,
        render_slot=registry_entry_for(parameter).render_slot,
        final_value=final_value,
        final_origin={
            "layer": layer,
            "rule_id": rule_id,
            "source_basis": _source_basis(layer),
            "is_cif_computed": False,
            "is_user_override": False,
            "is_hand_edited_override": False,
        },
        history=history,
    )


def _override_entry(parameter: str, value: Any, source: str) -> ProvenanceEntry:
    raw = str(source or "").strip()
    if raw.startswith("patch:"):
        layer, _, rule_id = raw.partition(":")
    elif ":" in raw:
        layer, _, rule_id = raw.partition(":")
    else:
        layer, rule_id = "user_form_overrides", "user.override"
    return ProvenanceEntry(
        parameter=parameter,
        owner_class=registry_entry_for(parameter).owner_class,
        merge_mode=registry_entry_for(parameter).merge_mode,
        render_slot=registry_entry_for(parameter).render_slot,
        final_value=value,
        final_origin={
            "layer": layer,
            "rule_id": rule_id,
            "source_basis": _source_basis(layer),
            "is_cif_computed": False,
            "is_user_override": layer == "user_form_overrides",
            "is_hand_edited_override": False,
        },
        history=[_history_item(1, layer, rule_id, None, value)],
    )


def _append_override_entry(
    existing: ProvenanceEntry | None,
    *,
    name: str,
    value: Any,
    source: str,
) -> ProvenanceEntry:
    override_entry = _override_entry(name, value, source)
    if existing is None:
        return override_entry

    history = [dict(item) for item in existing.history]
    if history:
        history[-1]["overridden_later"] = True
    next_item = dict(override_entry.history[0])
    next_item["seq"] = len(history) + 1
    history.append(next_item)
    return ProvenanceEntry(
        parameter=name,
        owner_class=existing.owner_class,
        merge_mode=existing.merge_mode,
        render_slot=existing.render_slot,
        final_value=value,
        final_origin=dict(override_entry.final_origin),
        history=history,
    )


def _merge_scope_into_legacy_summary(
    summary: Mapping[str, Any],
    *,
    scope_values: Mapping[str, Any],
    scope_provenance: Mapping[str, ProvenanceEntry],
    sampling_values: Mapping[str, Any],
    sampling_provenance: Mapping[str, ProvenanceEntry],
    output_values: Mapping[str, Any],
    output_provenance: Mapping[str, ProvenanceEntry],
    motion_values: Mapping[str, Any],
    motion_hidden_values: Mapping[str, Any],
    motion_provenance: Mapping[str, ProvenanceEntry],
    validations: list[Validation],
    route_decision: Mapping[str, Any],
) -> dict[str, Any]:
    merged = deepcopy(dict(summary))
    scf = dict(merged.get("scf") or {})
    scf.update(
        {
            "cutoff_ry": scope_values.get("CUTOFF_RY"),
            "rel_cutoff_ry": scope_values.get("REL_CUTOFF_RY"),
            "eps_scf": scope_values.get("EPS_SCF"),
            "max_scf": scope_values.get("MAX_SCF"),
            "qs_extrapolation": scope_values.get("QS_EXTRAPOLATION"),
            "qs_extrapolation_order": scope_values.get("QS_EXTRAPOLATION_ORDER"),
            "scf_guess": scope_values.get("SCF_GUESS"),
            "added_mos": scope_values.get("ADDED_MOS"),
            "band_added_mos": scope_values.get("BAND_ADDED_MOS"),
            "ngrids": scope_values.get("NGRIDS"),
        }
    )
    merged["scf"] = scf
    kmesh = dict(merged.get("kmesh") or {})
    kmesh.update(
        {
            "kx": sampling_values.get("KX"),
            "ky": sampling_values.get("KY"),
            "kz": sampling_values.get("KZ"),
            "scheme": "gamma_only" if str(sampling_values.get("SAMPLING_MODE") or "") == "gamma_like" else kmesh.get("scheme"),
            "effective_kpoint_spacing_ang_inv": sampling_values.get("KPOINT_SPACING_ANG_INV"),
        }
    )
    merged["kmesh"] = kmesh
    hidden = dict(merged.get("hidden_params") or {})
    for key in ("SAMPLING_MODE", "SAMPLING_SEED_CLASS", "KPOINT_SPACING_ANG_INV"):
        if key in sampling_values:
            hidden[key] = sampling_values.get(key)
    for key, value in motion_hidden_values.items():
        hidden[key] = value
    merged["hidden_params"] = hidden
    md = dict(merged.get("md") or {})
    md.update(
        {
            "timestep_fs": motion_values.get("TIMESTEP_FS", md.get("timestep_fs")),
            "thermo_timecon_fs": motion_values.get("THERMO_TIMECON_FS", md.get("thermo_timecon_fs")),
            "pressure_bar": motion_values.get("PRESSURE_BAR", md.get("pressure_bar")),
            "baro_timecon_fs": motion_values.get("BARO_TIMECON_FS", md.get("baro_timecon_fs")),
        }
    )
    if any(value is not None for value in md.values()):
        merged["md"] = md
    geometry = dict(merged.get("geometry") or {})
    geometry.update(
        {
            "max_geo_iter": motion_values.get("MAX_GEO_ITER", geometry.get("max_geo_iter")),
            "max_cell_iter": motion_values.get("MAX_CELL_ITER", geometry.get("max_cell_iter")),
            "keep_symmetry": motion_values.get("KEEP_SYMMETRY", geometry.get("keep_symmetry")),
            "keep_space_group": motion_hidden_values.get("KEEP_SPACE_GROUP", geometry.get("keep_space_group")),
        }
    )
    if any(value is not None for value in geometry.values()):
        merged["geometry"] = geometry
    property_payload = dict(merged.get("property") or {})
    if "NLUMO_FOR_DOS" in output_values:
        property_payload["nlumo_for_dos"] = output_values.get("NLUMO_FOR_DOS")
    if property_payload:
        merged["property"] = property_payload
    detail = {
        str(key): dict(value)
        for key, value in (merged.get("provenance_detail") or {}).items()
        if isinstance(value, Mapping)
    }
    for name, entry in scope_provenance.items():
        detail[name] = entry.as_dict()
    for name, entry in sampling_provenance.items():
        detail[name] = entry.as_dict()
    for name, entry in output_provenance.items():
        detail[name] = entry.as_dict()
    for name, entry in motion_provenance.items():
        detail[name] = entry.as_dict()
    merged["provenance_detail"] = detail
    warning_payload = list(merged.get("policy_warnings") or [])
    blocked_payload = list(merged.get("blocked_requirements") or [])
    for item in validations:
        serialized = item.as_dict()
        if item.blocking:
            blocked_payload.append(serialized)
        elif item.severity == "warning":
            warning_payload.append(serialized)
    merged["policy_warnings"] = warning_payload
    merged["blocked_requirements"] = blocked_payload
    merged["route_decision"] = deepcopy(dict(route_decision))
    return merged
