from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Mapping

if TYPE_CHECKING:
    from ..models import DerivedProfile, PreparedStructure


@dataclass(frozen=True)
class ParameterRegistryEntry:
    name: str
    owner_class: str
    merge_mode: str
    render_slot: str
    value_kind: str = "text"
    hidden: bool = False
    editable: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "owner_class": self.owner_class,
            "merge_mode": self.merge_mode,
            "render_slot": self.render_slot,
            "value_kind": self.value_kind,
            "hidden": self.hidden,
            "editable": self.editable,
        }


@dataclass(frozen=True)
class PolicyParameterValue:
    name: str
    value: Any
    owner_class: str
    merge_mode: str
    render_slot: str
    hidden: bool = False
    editable: bool = False
    registered: bool = True

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "value": self.value,
            "owner_class": self.owner_class,
            "merge_mode": self.merge_mode,
            "render_slot": self.render_slot,
            "hidden": self.hidden,
            "editable": self.editable,
            "registered": self.registered,
        }


@dataclass(frozen=True)
class ProvenanceEntry:
    parameter: str
    owner_class: str
    merge_mode: str
    render_slot: str
    final_value: Any
    final_origin: dict[str, Any] = field(default_factory=dict)
    history: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "parameter": self.parameter,
            "owner_class": self.owner_class,
            "merge_mode": self.merge_mode,
            "render_slot": self.render_slot,
            "final_value": self.final_value,
            "final_origin": dict(self.final_origin),
            "history": [dict(item) for item in self.history],
        }


@dataclass(frozen=True)
class Validation:
    code: str
    severity: str
    message: str
    parameter: str | None = None
    source_layer: str = ""
    blocking: bool = False
    kind: str = ""
    condition: str = ""
    scenarios: list[str] = field(default_factory=list)

    def resolved_kind(self) -> str:
        if self.kind:
            return self.kind
        if self.severity == "warning" and not self.blocking:
            return "warn"
        return "require"

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "kind": self.resolved_kind(),
            "severity": self.severity,
            "message": self.message,
            "parameter": self.parameter,
            "source_layer": self.source_layer,
            "blocking": self.blocking,
            "condition": self.condition,
            "scenarios": list(self.scenarios),
        }


@dataclass(frozen=True)
class PolicyInput:
    task_id: str
    project: str
    prepared_structure: PreparedStructure | None = None
    derived_profile: DerivedProfile | Mapping[str, Any] | None = None
    material_profile: Mapping[str, Any] = field(default_factory=dict)
    motherboard: str = ""
    task_blueprint: str = ""
    abstract_contract_family: str = ""
    workflow_plan: Mapping[str, Any] = field(default_factory=dict)
    structure_summary: Mapping[str, Any] = field(default_factory=dict)
    parameter_overrides: Mapping[str, Any] = field(default_factory=dict)
    override_sources: Mapping[str, str] = field(default_factory=dict)
    patch_ids: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        derived_profile = self.derived_profile
        if hasattr(derived_profile, "as_summary"):
            derived_payload = getattr(derived_profile, "as_summary")()
        elif isinstance(derived_profile, Mapping):
            derived_payload = dict(derived_profile)
        else:
            derived_payload = {}
        return {
            "task_id": self.task_id,
            "project": self.project,
            "material_profile": dict(self.material_profile),
            "motherboard": self.motherboard,
            "task_blueprint": self.task_blueprint,
            "abstract_contract_family": self.abstract_contract_family,
            "workflow_plan": dict(self.workflow_plan),
            "structure_summary": dict(self.structure_summary),
            "parameter_overrides": dict(self.parameter_overrides),
            "override_sources": dict(self.override_sources),
            "patch_ids": list(self.patch_ids),
            "derived_profile": derived_payload,
        }


@dataclass(frozen=True)
class PolicyOutput:
    task_id: str
    parameters: dict[str, Any] = field(default_factory=dict)
    hidden_parameters: dict[str, Any] = field(default_factory=dict)
    provenance: dict[str, ProvenanceEntry] = field(default_factory=dict)
    validations: list[Validation] = field(default_factory=list)
    render_payload: dict[str, Any] = field(default_factory=dict)
    legacy_summary: dict[str, Any] = field(default_factory=dict)
    route_decision: dict[str, Any] = field(default_factory=dict)
    parameter_entries: dict[str, PolicyParameterValue] = field(default_factory=dict)
    output_bundles: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "parameters": dict(self.parameters),
            "hidden_parameters": dict(self.hidden_parameters),
            "provenance": {key: value.as_dict() for key, value in self.provenance.items()},
            "validations": [item.as_dict() for item in self.validations],
            "render_payload": dict(self.render_payload),
            "legacy_summary": dict(self.legacy_summary),
            "route_decision": dict(self.route_decision),
            "parameter_entries": {key: value.as_dict() for key, value in self.parameter_entries.items()},
            "output_bundles": dict(self.output_bundles),
        }
