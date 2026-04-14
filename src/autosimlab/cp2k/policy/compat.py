from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping

from .models import ProvenanceEntry, Validation
from .registry import registry_entry_for


def legacy_parameters(payload: Mapping[str, Any]) -> dict[str, Any]:
    raw = payload.get("parameters") or payload.get("render_payload") or {}
    return dict(raw) if isinstance(raw, Mapping) else {}


def legacy_hidden_parameters(payload: Mapping[str, Any]) -> dict[str, Any]:
    summary = legacy_summary(payload)
    hidden = summary.get("hidden_params") or {}
    return dict(hidden) if isinstance(hidden, Mapping) else {}


def legacy_render_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    raw = payload.get("render_payload")
    if isinstance(raw, Mapping):
        return dict(raw)
    return legacy_parameters(payload)


def legacy_summary(payload: Mapping[str, Any]) -> dict[str, Any]:
    raw = payload.get("recommended_params_summary") or payload.get("legacy_summary") or {}
    return deepcopy(dict(raw)) if isinstance(raw, Mapping) else {}


def legacy_provenance_entries(payload: Mapping[str, Any]) -> dict[str, ProvenanceEntry]:
    summary = legacy_summary(payload)
    parameters = legacy_parameters(payload)
    hidden_parameters = legacy_hidden_parameters(payload)
    flat = payload.get("parameter_provenance") or {}
    provenance_detail = summary.get("provenance_detail") or {}
    entries: dict[str, ProvenanceEntry] = {}

    all_names = list(dict.fromkeys([*parameters.keys(), *hidden_parameters.keys(), *provenance_detail.keys(), *flat.keys()]))
    for name in all_names:
        detail = provenance_detail.get(name) if isinstance(provenance_detail, Mapping) else None
        hidden = name in hidden_parameters
        registry_entry = registry_entry_for(name, hidden=hidden)
        if isinstance(detail, Mapping):
            final_origin = dict(detail.get("final_origin") or {})
            history = [dict(item) for item in (detail.get("history") or []) if isinstance(item, Mapping)]
            final_value = detail.get(
                "final_value",
                hidden_parameters.get(name, parameters.get(name)),
            )
        else:
            layer, _, rule_id = str(flat.get(name) or "").partition(":")
            final_origin = {
                "layer": layer or "legacy_compat",
                "rule_id": rule_id or "legacy.compat",
                "source_basis": ["legacy_preview_payload"],
                "is_cif_computed": False,
                "is_user_override": layer == "user_form_overrides",
                "is_hand_edited_override": False,
            }
            history = []
            final_value = hidden_parameters.get(name, parameters.get(name))
        entries[name] = ProvenanceEntry(
            parameter=name,
            owner_class=registry_entry.owner_class,
            merge_mode=registry_entry.merge_mode,
            render_slot=registry_entry.render_slot,
            final_value=final_value,
            final_origin=final_origin,
            history=history,
        )
    return entries


def legacy_validations(payload: Mapping[str, Any]) -> list[Validation]:
    summary = legacy_summary(payload)
    raw_warnings = payload.get("warnings") or []
    validations: list[Validation] = []
    seen: set[tuple[str, str, str | None, str]] = set()

    def append_validation(validation: Validation) -> None:
        key = (
            validation.code,
            validation.message,
            validation.parameter,
            validation.source_layer,
        )
        if key in seen:
            return
        seen.add(key)
        validations.append(validation)

    for item in summary.get("validations") or []:
        if not isinstance(item, Mapping):
            continue
        raw_scenarios = item.get("scenarios") or []
        if isinstance(raw_scenarios, (str, bytes)):
            scenario_values = [str(raw_scenarios)]
        else:
            scenario_values = [str(value) for value in raw_scenarios]
        append_validation(
            Validation(
                code=str(item.get("code") or "legacy.validation"),
                kind=str(item.get("kind") or ""),
                severity=str(item.get("severity") or "warning"),
                message=str(item.get("message") or "").strip(),
                parameter=item.get("parameter"),
                source_layer=str(item.get("source_layer") or "legacy_policy"),
                blocking=bool(item.get("blocking", False)),
                condition=str(item.get("condition") or ""),
                scenarios=scenario_values,
            )
        )

    for item in summary.get("policy_warnings") or []:
        if not isinstance(item, Mapping):
            continue
        append_validation(
            Validation(
                code=str(item.get("rule_id") or "legacy.policy_warning"),
                kind="warn",
                severity="warning",
                message=str(item.get("message") or "").strip(),
                source_layer=str(item.get("layer") or "legacy_policy"),
                blocking=False,
            )
        )
    for item in summary.get("blocked_requirements") or []:
        if not isinstance(item, Mapping):
            continue
        append_validation(
            Validation(
                code=str(item.get("rule_id") or "legacy.blocked_requirement"),
                kind="require",
                severity="error",
                message=str(item.get("message") or "").strip(),
                source_layer=str(item.get("layer") or "legacy_policy"),
                blocking=True,
            )
        )
    for index, warning in enumerate(raw_warnings, start=1):
        message = str(warning or "").strip()
        if not message:
            continue
        append_validation(
            Validation(
                code=f"legacy.preview_warning_{index}",
                kind="warn",
                severity="warning",
                message=message,
                source_layer="legacy_preview_warnings",
                blocking=False,
            )
        )
    return validations
