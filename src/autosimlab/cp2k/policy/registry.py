from __future__ import annotations

from typing import Mapping

from .models import ParameterRegistryEntry


def _entry(
    name: str,
    *,
    owner_class: str,
    merge_mode: str,
    render_slot: str,
    value_kind: str,
    hidden: bool = False,
    editable: bool = False,
) -> ParameterRegistryEntry:
    return ParameterRegistryEntry(
        name=name,
        owner_class=owner_class,
        merge_mode=merge_mode,
        render_slot=render_slot,
        value_kind=value_kind,
        hidden=hidden,
        editable=editable,
    )


DEFAULT_PARAMETER_REGISTRY: dict[str, ParameterRegistryEntry] = {
    "NGRIDS": _entry(
        "NGRIDS",
        owner_class="numerical_precision",
        merge_mode="set",
        render_slot="MGRID",
        value_kind="int",
    ),
    "CUTOFF_RY": _entry(
        "CUTOFF_RY",
        owner_class="numerical_precision",
        merge_mode="max",
        render_slot="MGRID",
        value_kind="int",
        editable=True,
    ),
    "REL_CUTOFF_RY": _entry(
        "REL_CUTOFF_RY",
        owner_class="numerical_precision",
        merge_mode="max",
        render_slot="MGRID",
        value_kind="int",
        editable=True,
    ),
    "EPS_DEFAULT": _entry(
        "EPS_DEFAULT",
        owner_class="numerical_precision",
        merge_mode="set",
        render_slot="QS",
        value_kind="float",
    ),
    "EPS_SCF": _entry(
        "EPS_SCF",
        owner_class="scf_stability",
        merge_mode="set",
        render_slot="SCF",
        value_kind="float",
        editable=True,
    ),
    "MAX_SCF": _entry(
        "MAX_SCF",
        owner_class="scf_stability",
        merge_mode="set",
        render_slot="SCF",
        value_kind="int",
        editable=True,
    ),
    "ADDED_MOS": _entry(
        "ADDED_MOS",
        owner_class="scf_stability",
        merge_mode="set",
        render_slot="SCF",
        value_kind="int",
        editable=True,
    ),
    "BAND_ADDED_MOS": _entry(
        "BAND_ADDED_MOS",
        owner_class="output_property",
        merge_mode="set",
        render_slot="PRINT_PROPERTY",
        value_kind="int",
        editable=True,
    ),
    "NLUMO_FOR_DOS": _entry(
        "NLUMO_FOR_DOS",
        owner_class="output_property",
        merge_mode="set",
        render_slot="PRINT_PROPERTY",
        value_kind="int",
    ),
    "SCF_GUESS": _entry(
        "SCF_GUESS",
        owner_class="scf_stability",
        merge_mode="set",
        render_slot="SCF",
        value_kind="text",
        editable=True,
    ),
    "QS_EXTRAPOLATION": _entry(
        "QS_EXTRAPOLATION",
        owner_class="scf_stability",
        merge_mode="set",
        render_slot="QS",
        value_kind="text",
    ),
    "QS_EXTRAPOLATION_ORDER": _entry(
        "QS_EXTRAPOLATION_ORDER",
        owner_class="scf_stability",
        merge_mode="set",
        render_slot="QS",
        value_kind="int",
    ),
    "KX": _entry(
        "KX",
        owner_class="kspace_sampling",
        merge_mode="set",
        render_slot="KPOINTS",
        value_kind="int",
        editable=True,
    ),
    "KY": _entry(
        "KY",
        owner_class="kspace_sampling",
        merge_mode="set",
        render_slot="KPOINTS",
        value_kind="int",
        editable=True,
    ),
    "KZ": _entry(
        "KZ",
        owner_class="kspace_sampling",
        merge_mode="set",
        render_slot="KPOINTS",
        value_kind="int",
        editable=True,
    ),
    "TIMESTEP_FS": _entry(
        "TIMESTEP_FS",
        owner_class="task_workflow",
        merge_mode="set",
        render_slot="MOTION_MD",
        value_kind="float",
        editable=True,
    ),
    "THERMO_TIMECON_FS": _entry(
        "THERMO_TIMECON_FS",
        owner_class="task_workflow",
        merge_mode="set",
        render_slot="MOTION_MD",
        value_kind="float",
        editable=True,
    ),
    "BARO_TIMECON_FS": _entry(
        "BARO_TIMECON_FS",
        owner_class="task_workflow",
        merge_mode="set",
        render_slot="MOTION_MD",
        value_kind="float",
        editable=True,
    ),
    "PRESSURE_BAR": _entry(
        "PRESSURE_BAR",
        owner_class="task_workflow",
        merge_mode="set",
        render_slot="MOTION_MD",
        value_kind="float",
        editable=True,
    ),
    "MAX_GEO_ITER": _entry(
        "MAX_GEO_ITER",
        owner_class="task_workflow",
        merge_mode="set",
        render_slot="MOTION_GEO",
        value_kind="int",
        editable=True,
    ),
    "MAX_CELL_ITER": _entry(
        "MAX_CELL_ITER",
        owner_class="task_workflow",
        merge_mode="set",
        render_slot="MOTION_CELL",
        value_kind="int",
        editable=True,
    ),
    "KEEP_SYMMETRY": _entry(
        "KEEP_SYMMETRY",
        owner_class="task_workflow",
        merge_mode="set",
        render_slot="MOTION_CELL",
        value_kind="bool",
        editable=True,
    ),
    "POISSON_SOLVER": _entry(
        "POISSON_SOLVER",
        owner_class="system_boundary",
        merge_mode="set",
        render_slot="BOUNDARY",
        value_kind="text",
    ),
    "WFN_RESTART_FILE_NAME": _entry(
        "WFN_RESTART_FILE_NAME",
        owner_class="task_workflow",
        merge_mode="set",
        render_slot="TASK_TOP_LEVEL",
        value_kind="text",
    ),
    "WFN_RESTART_LINE_OPTIONAL": _entry(
        "WFN_RESTART_LINE_OPTIONAL",
        owner_class="task_workflow",
        merge_mode="set",
        render_slot="TASK_TOP_LEVEL",
        value_kind="text",
    ),
    "SAMPLING_MODE": _entry(
        "SAMPLING_MODE",
        owner_class="kspace_sampling",
        merge_mode="set",
        render_slot="KPOINTS",
        value_kind="text",
        hidden=True,
    ),
    "SAMPLING_SEED_CLASS": _entry(
        "SAMPLING_SEED_CLASS",
        owner_class="kspace_sampling",
        merge_mode="set",
        render_slot="KPOINTS",
        value_kind="text",
        hidden=True,
    ),
    "KPOINT_SPACING_ANG_INV": _entry(
        "KPOINT_SPACING_ANG_INV",
        owner_class="kspace_sampling",
        merge_mode="derive",
        render_slot="KPOINTS",
        value_kind="float",
        hidden=True,
    ),
    "KEEP_SPACE_GROUP": _entry(
        "KEEP_SPACE_GROUP",
        owner_class="task_workflow",
        merge_mode="set",
        render_slot="MOTION_CELL",
        value_kind="bool",
        hidden=True,
    ),
}


def get_parameter_registry() -> dict[str, ParameterRegistryEntry]:
    return dict(DEFAULT_PARAMETER_REGISTRY)


def registry_entry_for(
    name: str,
    *,
    registry: Mapping[str, ParameterRegistryEntry] | None = None,
    hidden: bool = False,
) -> ParameterRegistryEntry:
    selected = registry or DEFAULT_PARAMETER_REGISTRY
    entry = selected.get(name)
    if entry is not None:
        return entry
    return ParameterRegistryEntry(
        name=name,
        owner_class="unregistered_compat",
        merge_mode="compat_passthrough",
        render_slot="LEGACY_RENDER_PAYLOAD",
        value_kind="text",
        hidden=hidden,
        editable=False,
    )
