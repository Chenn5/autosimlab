from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from ..job_templates import render_generated_script
from .context import build_render_context, default_poisson_solver_for_periodicity, default_qs_extrapolation_settings
from .models import PreparedStructure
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


class Cp2kTaskPreparationService:
    def __init__(self, repository: Cp2kTaskRepository) -> None:
        self.repository = repository
        self.renderer = Cp2kRenderService(repository)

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
    ) -> Cp2kTaskPreview:
        raw_task_id = str(task_id or "").strip()
        upload = _load_uploaded_structure(cif_path)
        material_profile = _resolve_material_profile(
            upload,
            task_id="",
            override=material_profile_override,
            structure_summary={},
        )
        task_selection = _resolve_task_selection(
            self.repository,
            upload,
            requested_task_id=raw_task_id,
            material_profile=material_profile["profile"],
            task_intent=task_intent_override,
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
        )
        structure_summary["material_profile"] = material_profile["profile"]
        structure_summary["precision_label"] = precision_policy["label"]
        structure_summary["recommended_periodicity"] = periodicity_recommendation["recommended_periodicity"]
        structure_summary["recommended_periodicity_reasons"] = list(periodicity_recommendation["reasons"])
        parameters = _recommended_parameters_for_task(
            selected_task_id,
            project=project,
            upload=upload,
            material_profile=material_profile,
            precision_policy=precision_policy,
            structure_summary=structure_summary,
            warnings=warnings,
        )
        parameters = _apply_parameter_overrides(parameters, parameter_overrides)
        context_payload = _preview_context_payload(prepared, parameters)
        context_text = _dump_preview_context(context_payload)
        context = build_render_context(task_spec, prepared, parameters)
        rendered_input = self.renderer.render(selected_task_id, context)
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
        )


@dataclass(frozen=True)
class _UploadedStructure:
    path: Path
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


_MATERIAL_PROFILE_LABELS: dict[str, str] = {
    "molecule_isolated": "Molecule / Cluster",
    "slab_2d": "Slab / 2D",
    "bulk_small_cell_crystal": "Bulk Small Cell",
    "bulk_large_cell_supercell": "Bulk Large Cell / Supercell",
    "metallic_risk": "Metallic Risk",
    "f_element_correlated": "f-Element Correlated",
}

_MATERIAL_PROFILE_CHOICES: tuple[str, ...] = tuple(_MATERIAL_PROFILE_LABELS)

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
    "MAX_GEO_ITER": "int",
    "MAX_CELL_ITER": "int",
}

_F_ELEMENT_SET = {
    "La", "Ce", "Pr", "Nd", "Pm", "Sm", "Eu", "Gd", "Tb", "Dy", "Ho", "Er", "Tm", "Yb", "Lu",
    "Ac", "Th", "Pa", "U", "Np", "Pu", "Am", "Cm", "Bk", "Cf", "Es", "Fm", "Md", "No", "Lr",
}

_TRANSITION_METAL_SET = {
    "Sc", "Ti", "V", "Cr", "Mn", "Fe", "Co", "Ni", "Cu", "Zn",
    "Y", "Zr", "Nb", "Mo", "Tc", "Ru", "Rh", "Pd", "Ag", "Cd",
    "Hf", "Ta", "W", "Re", "Os", "Ir", "Pt", "Au", "Hg",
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
            "ase is required for CIF-driven CP2K input generation. Install ase>=3.23 to enable this workflow."
        ) from exc

    raw = ase_read(str(cif_path))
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
                "pymatgen is required for CIF-driven CP2K task preparation. Install pymatgen>=2024.10 to enable this workflow."
            ) from exc
    return _UploadedStructure(
        path=Path(cif_path).expanduser().resolve(),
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
            f"{task_id} expects a periodic CIF structure, but the uploaded file does not define a 3D periodic cell."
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
        if not _looks_like_slab(upload.cell_lengths):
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
    precision_policy: dict[str, Any],
    structure_summary: dict[str, Any],
    warnings: list[str],
) -> dict[str, Any]:
    natoms = len(upload.positions)
    periodicity = str(structure_summary.get("periodicity") or "XYZ").strip().upper() or "XYZ"
    qs_extrapolation, qs_extrapolation_order = default_qs_extrapolation_settings(task_id)
    params: dict[str, Any] = {
        "PROJECT": project,
        "PRINT_LEVEL": "LOW",
        "CHARGE": 0,
        "MULTIPLICITY": 1,
        "UKS": "F",
        "BASIS_SET_FILE_LINES": _basis_file_lines(structure_summary.get("basis_files")),
        "POTENTIAL_FILE_LINES": _potential_file_lines(structure_summary.get("potential_files")),
        "VDW_BLOCK_OPTIONAL": "",
        "EPS_DEFAULT": precision_policy["eps_default"],
        "WFN_RESTART_FILE_NAME": f"{project}.wfn",
        "WFN_RESTART_LINE_OPTIONAL": f"WFN_RESTART_FILE_NAME {project}.wfn",
        "POISSON_SOLVER": default_poisson_solver_for_periodicity(periodicity),
    }
    if qs_extrapolation:
        params["QS_EXTRAPOLATION"] = qs_extrapolation
    if qs_extrapolation_order != "":
        params["QS_EXTRAPOLATION_ORDER"] = qs_extrapolation_order
    params.update(
        _scf_defaults(
            cutoff=precision_policy["cutoff_ry"],
            rel_cutoff=precision_policy["rel_cutoff_ry"],
            eps_scf=precision_policy["eps_scf"],
            max_scf=precision_policy["max_scf"],
        )
    )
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
        params.update(_geometry_defaults(prefix="GEO", max_iter=80))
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
        params.update(_geometry_defaults(prefix="GEO", max_iter=80))
        params.update({"ADDED_MOS": precision_policy["added_mos"], **_kmesh_parameters(upload, task_id=task_id, material_profile=material_profile["profile"])})
        structure_summary["suggested_k_mesh"] = f"{params['KX']} x {params['KY']} x {params['KZ']}"
    elif task_id == "cell_opt_crystal_kpoints":
        params.update(_geometry_defaults(prefix="CELL", max_iter=100))
        params.update(
            {
                "ADDED_MOS": precision_policy["added_mos"],
                **_kmesh_parameters(upload, task_id=task_id, material_profile=material_profile["profile"]),
                "MAX_CELL_ITER": 100,
                "EXTERNAL_PRESSURE_BAR": 0.0,
                "PRESSURE_TOLERANCE_BAR": 100.0,
                "KEEP_ANGLES": "F",
                "KEEP_SYMMETRY": "F",
            }
        )
        structure_summary["suggested_k_mesh"] = f"{params['KX']} x {params['KY']} x {params['KZ']}"
    elif task_id == "geo_opt_slab_xy":
        params.update(_geometry_defaults(prefix="GEO", max_iter=100))
        kx, ky, _ = _suggested_kmesh(
            upload,
            target_spacing_ang_inv=_kpoint_spacing_for_task(task_id, material_profile["profile"]),
            periodic_axes=(0, 1),
        )
        params.update({"ADDED_MOS": precision_policy["added_mos"], "ELEC_TEMP_K": precision_policy["electronic_temperature_k"], "KX": kx, "KY": ky})
        structure_summary["suggested_k_mesh"] = f"{kx} x {ky} x 1"
    elif task_id == "sp_periodic_kpoints_smearing":
        params.update(
            {
                "ADDED_MOS": precision_policy["added_mos"],
                "ELEC_TEMP_K": precision_policy["electronic_temperature_k"],
                **_kmesh_parameters(upload, task_id=task_id, material_profile=material_profile["profile"]),
            }
        )
        structure_summary["suggested_k_mesh"] = f"{params['KX']} x {params['KY']} x {params['KZ']}"
    elif task_id == "band_structure_kpath":
        params.update(
            {
                "ADDED_MOS": precision_policy["added_mos"],
                "BAND_ADDED_MOS": max(precision_policy["added_mos"], 16),
                **_kmesh_parameters(upload, task_id=task_id, material_profile=material_profile["profile"]),
            }
        )
        structure_summary["suggested_k_mesh"] = f"{params['KX']} x {params['KY']} x {params['KZ']}"
    elif task_id == "pdos_gamma_supercell":
        params.update(
            {
                "ADDED_MOS": max(precision_policy["added_mos"], 16),
                "ELEC_TEMP_K": precision_policy["electronic_temperature_k"],
                "NLUMO_FOR_DOS": 80,
            }
        )
        structure_summary["suggested_k_mesh"] = "Gamma only"
    elif task_id == "aimd_nvt_gamma":
        params.update(_ot_defaults(natoms))
        params.update(_aimd_defaults())
        params.pop("CELL_EVERY", None)
        structure_summary["suggested_k_mesh"] = "Gamma only"
    elif task_id == "aimd_npt_i_gamma":
        params.update(_ot_defaults(natoms))
        params.update(_aimd_defaults())
        params.update({"PRESSURE_BAR": 1.0, "BARO_TIMECON_FS": 1000.0, "STRESS_EVERY": 10})
        structure_summary["suggested_k_mesh"] = "Gamma only"
    elif task_id == "aimd_nve_gamma":
        params.update(_ot_defaults(natoms))
        params.update(_aimd_defaults())
        params.pop("THERMO_TIMECON_FS", None)
        params.pop("THERMOSTAT_TYPE", None)
        params.pop("NOSE_LENGTH", None)
        params.pop("NOSE_MTS", None)
        params.pop("NOSE_YOSHIDA", None)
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

    return params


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


def _scf_defaults(*, cutoff: int, rel_cutoff: int, eps_scf: str, max_scf: int) -> dict[str, Any]:
    return {
        "CUTOFF_RY": cutoff,
        "REL_CUTOFF_RY": rel_cutoff,
        "EPS_SCF": eps_scf,
        "MAX_SCF": max_scf,
        "OUTER_EPS_SCF": eps_scf,
        "OUTER_MAX_SCF": 10,
    }


def _geometry_defaults(*, prefix: str, max_iter: int) -> dict[str, Any]:
    params = {
        "MAX_FORCE": "4.5E-4",
        "RMS_FORCE": "3.0E-4",
        "MAX_DR": "1.2E-3",
        "RMS_DR": "8.0E-4",
    }
    if prefix == "GEO":
        params.update(
            {
                "MAX_GEO_ITER": max_iter,
                "RESTART_EVERY_GEO": 5,
                "WFN_RESTART_EVERY_GEO": 5,
            }
        )
    else:
        params.update(
            {
                "MAX_CELL_ITER": max_iter,
                "RESTART_EVERY_CELL": 5,
                "WFN_RESTART_EVERY_CELL": 5,
            }
        )
    return params


def _aimd_defaults() -> dict[str, Any]:
    return {
        "MD_STEPS": 1000,
        "TIMESTEP_FS": 0.5,
        "TEMPERATURE_K": 300,
        "THERMO_TIMECON_FS": 100.0,
        "THERMOSTAT_TYPE": "CSVR",
        "NOSE_LENGTH": 3,
        "NOSE_MTS": 2,
        "NOSE_YOSHIDA": 3,
        "ENERGY_EVERY": 1,
        "TRAJ_EVERY": 1,
        "CELL_EVERY": 1,
        "RESTART_EVERY": 20,
        "RESTART_HISTORY_EVERY": 500,
        "WFN_RESTART_EVERY_MD": 20,
    }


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
) -> dict[str, Any]:
    requested = str(override or "").strip()
    if requested and requested != "auto":
        if requested not in _MATERIAL_PROFILE_CHOICES:
            raise RuntimeError(f"Unsupported material profile override: {requested}")
        profile = requested
        reasons = [f"Manually overridden to {_MATERIAL_PROFILE_LABELS[profile]}."]
        auto_selected = False
    else:
        profile, reasons = _infer_material_profile(upload, task_id=task_id)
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
) -> dict[str, Any]:
    if not upload.periodic:
        recommended = "NONE"
        reasons = ["The uploaded structure does not define a periodic cell, so non-periodic boundary conditions are recommended."]
    elif _looks_like_slab(upload.cell_lengths):
        vacuum_axis = _AXIS_LABELS[max(range(3), key=lambda index: upload.cell_lengths[index])]
        recommended = "XY"
        reasons = [
            f"Detected a slab-like geometry with the longest cell vector along {vacuum_axis}; recommend in-plane periodicity with one non-periodic direction."
        ]
    else:
        recommended = "XYZ"
        reasons = ["The uploaded structure looks like a 3D periodic crystal, so full XYZ periodicity is recommended."]

    normalized_applied = str(applied_periodicity or "").strip().upper() or recommended
    return {
        "recommended_periodicity": recommended,
        "applied_periodicity": normalized_applied,
        "matches_applied": normalized_applied == recommended,
        "reasons": reasons,
    }


def _resolve_task_selection(
    repository: Cp2kTaskRepository,
    upload: _UploadedStructure,
    *,
    requested_task_id: str,
    material_profile: str,
    task_intent: str | None,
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
        selected = _select_task_for_intent(upload, material_profile=material_profile, task_intent=requested_intent)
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

    slab_like = upload.periodic and _looks_like_slab(upload.cell_lengths)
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
        recommended = "geo_opt_periodic_gamma_ot"
        reasons = ["The structure looks like a relatively large periodic supercell, so Gamma-only OT geometry optimization is the most natural automatic starter task."]
        confidence = "high"
        alternatives = [
            {"task_id": "sp_periodic_gamma_ot", "reason": "Use this if you only want a static electronic/force evaluation before any relaxation."},
            {"task_id": "pdos_gamma_supercell", "reason": "Use this if the uploaded structure is already the supercell intended for Gamma-point DOS/PDOS."},
        ]
    else:
        recommended = "geo_opt_crystal_kpoints"
        reasons = ["The structure looks like a compact bulk crystal cell, so a k-point geometry optimization is the default automatic starter task."]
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
) -> dict[str, Any]:
    slab_like = upload.periodic and _looks_like_slab(upload.cell_lengths)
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
                "reasons": ["Static intent on a slab-like structure maps best to the explicit-k smearing workflow."],
                "alternatives": [{"task_id": "geo_opt_slab_xy", "reason": "Use this if you actually want a structural relaxation instead of a static electronic step."}],
            }
        if material_profile == "bulk_large_cell_supercell":
            return {
                "task_id": "sp_periodic_gamma_ot",
                "confidence": "high",
                "reasons": ["Static intent on a large supercell maps naturally to the Gamma-only OT single-point workflow."],
                "alternatives": [{"task_id": "sp_periodic_kpoints_smearing", "reason": "Choose this if the system turns out to be metallic or if explicit k-point sampling is still needed."}],
            }
        return {
            "task_id": "sp_periodic_kpoints_smearing",
            "confidence": "high" if material_profile in {"metallic_risk", "f_element_correlated"} else "medium",
            "reasons": ["Static intent on a compact or electronically nontrivial bulk structure maps to the explicit-k single-point workflow."],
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
                "reasons": ["Relax intent on a slab-like structure maps to the dedicated slab geometry-optimization workflow."],
                "alternatives": [{"task_id": "sp_periodic_kpoints_smearing", "reason": "Use this if you only want a static electronic step on the slab."}],
            }
        if material_profile == "bulk_large_cell_supercell":
            return {
                "task_id": "geo_opt_periodic_gamma_ot",
                "confidence": "high",
                "reasons": ["Relax intent on a large supercell maps to the Gamma-only OT geometry optimization."],
                "alternatives": [{"task_id": "geo_opt_crystal_kpoints", "reason": "Use explicit k-points instead if the cell is not actually large or if the system is electronically tricky."}],
            }
        return {
            "task_id": "geo_opt_crystal_kpoints",
            "confidence": "high" if material_profile == "bulk_small_cell_crystal" else "medium",
            "reasons": ["Relax intent on a compact periodic crystal maps to the explicit-k geometry optimization workflow."],
            "alternatives": [{"task_id": "geo_opt_periodic_gamma_ot", "reason": "Choose Gamma/OT only when the cell is large and the system is clearly insulating."}],
        }
    raise RuntimeError(f"Unsupported task intent: {task_intent}")


def _infer_material_profile(upload: _UploadedStructure, *, task_id: str) -> tuple[str, list[str]]:
    reasons: list[str] = []
    symbols = set(upload.unique_symbols)
    natoms = len(upload.positions)
    min_len = min((value for value in upload.cell_lengths if value > 0), default=0.0)
    if task_id == "vibrational_analysis_molecule" or not upload.periodic:
        return "molecule_isolated", ["Non-periodic molecule/cluster workflow."]
    if symbols & _F_ELEMENT_SET:
        f_text = ", ".join(sorted(symbols & _F_ELEMENT_SET))
        return "f_element_correlated", [f"Detected f-block element(s): {f_text}."]
    if task_id == "geo_opt_slab_xy" or _looks_like_slab(upload.cell_lengths):
        reasons.append("Detected slab-like cell geometry or slab-specific task selection.")
        if symbols & _TRANSITION_METAL_SET:
            reasons.append("Contains transition-metal species, so smearing/denser k-mesh may still be needed.")
        return "slab_2d", reasons
    if symbols & _TRANSITION_METAL_SET:
        tm_text = ", ".join(sorted(symbols & _TRANSITION_METAL_SET))
        return "metallic_risk", [f"Contains transition-metal species ({tm_text}); treat as metallic-risk until proven otherwise."]
    if natoms >= 24 or min_len >= 8.5:
        return "bulk_large_cell_supercell", [f"Periodic bulk cell is relatively large (natoms={natoms}, min cell length={min_len:.2f} A)."]
    return "bulk_small_cell_crystal", [f"Periodic crystalline cell is compact (natoms={natoms}, min cell length={min_len:.2f} A)."]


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
        if not name or name not in _EDITABLE_PARAMETER_KINDS:
            continue
        text = str(raw_value or "").strip()
        if not text:
            continue
        updated[name] = _coerce_parameter_override(name, text)
    return updated


def _coerce_parameter_override(name: str, raw_value: str) -> Any:
    kind = _EDITABLE_PARAMETER_KINDS[name]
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
