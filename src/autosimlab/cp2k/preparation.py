from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from ..job_templates import render_generated_script
from .context import build_render_context
from .models import PreparedStructure
from .rendering import Cp2kRenderService
from .repository import Cp2kTaskRepository


@dataclass(frozen=True)
class Cp2kTaskPreview:
    task_id: str
    project: str
    job_name: str
    queue: str
    ppn: int
    walltime: str | None
    context_text: str
    rendered_input: str
    script_name: str
    script_content: str
    warnings: list[str]
    structure_summary: dict[str, Any]
    required_confirmation: list[str]
    applicability: dict[str, Any]
    parameter_references: list[dict[str, str]]


class Cp2kTaskPreparationService:
    def __init__(self, repository: Cp2kTaskRepository) -> None:
        self.repository = repository
        self.renderer = Cp2kRenderService(repository)

    def preview_from_cif(
        self,
        task_id: str,
        *,
        cif_path: str | Path,
        target_name: str,
        queue: str,
        ppn: int,
        walltime: str | None,
        project_name: str | None = None,
        job_name: str | None = None,
    ) -> Cp2kTaskPreview:
        task_spec = self.repository.get_task_spec(task_id)
        project = _sanitize_project_name(project_name or Path(cif_path).stem or task_id, default=task_id)
        upload = _load_uploaded_structure(cif_path)
        prepared, structure_summary, warnings = _prepare_structure_for_task(task_id, upload)
        parameters = _recommended_parameters_for_task(
            task_id,
            project=project,
            upload=upload,
            structure_summary=structure_summary,
            warnings=warnings,
        )
        context_payload = _preview_context_payload(prepared, parameters)
        context_text = _dump_preview_context(context_payload)
        context = build_render_context(task_spec, prepared, parameters)
        rendered_input = self.renderer.render(task_id, context)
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
            task_id=task_id,
            project=project,
            job_name=resolved_job_name,
            queue=queue,
            ppn=ppn,
            walltime=walltime,
            context_text=context_text,
            rendered_input=rendered_input,
            script_name=script_name,
            script_content=script_content,
            warnings=warnings,
            structure_summary=structure_summary,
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
    structure_summary: dict[str, Any],
    warnings: list[str],
) -> dict[str, Any]:
    params: dict[str, Any] = {
        "PROJECT": project,
        "CHARGE": 0,
        "MULTIPLICITY": 1,
        "UKS": "F",
        "BASIS_SET_FILE_LINES": _basis_file_lines(structure_summary.get("basis_files")),
        "POTENTIAL_FILE_LINES": _potential_file_lines(structure_summary.get("potential_files")),
        "VDW_BLOCK_OPTIONAL": "",
        "EPS_DEFAULT": "1.0E-10",
    }

    if task_id in {"sp_periodic_gamma_ot", "geo_opt_periodic_gamma_ot"}:
        params.update(_scf_defaults(cutoff=600, rel_cutoff=60, eps_scf="1.0E-6", max_scf=100))
    elif task_id in {"aimd_nvt_gamma", "aimd_npt_i_gamma"}:
        params.update(_scf_defaults(cutoff=500, rel_cutoff=50, eps_scf="1.0E-6", max_scf=80))
    else:
        params.update(_scf_defaults(cutoff=700, rel_cutoff=70, eps_scf="1.0E-6", max_scf=120))

    if task_id == "sp_periodic_gamma_ot":
        suggested = _suggested_kmesh(upload)
        structure_summary["suggested_k_mesh"] = f"{suggested[0]} x {suggested[1]} x {suggested[2]}"
        if max(suggested) > 1:
            warnings.append(
                f"The uploaded cell size suggests an explicit Monkhorst-Pack mesh around {suggested[0]}x{suggested[1]}x{suggested[2]}. Gamma-only OT is usually safer for large insulating cells and supercells."
            )

    if task_id == "geo_opt_periodic_gamma_ot":
        params.update(_geometry_defaults(prefix="GEO", max_iter=80))
        suggested = _suggested_kmesh(upload)
        structure_summary["suggested_k_mesh"] = f"{suggested[0]} x {suggested[1]} x {suggested[2]}"
        if max(suggested) > 1:
            warnings.append(
                f"The current cell dimensions suggest a reciprocal sampling near {suggested[0]}x{suggested[1]}x{suggested[2]}. Keep the Gamma-only geometry optimization only if this is really a large-cell insulating case."
            )
    elif task_id == "geo_opt_crystal_kpoints":
        params.update(_geometry_defaults(prefix="GEO", max_iter=80))
        params.update({"ADDED_MOS": 12, **_kmesh_parameters(upload)})
        structure_summary["suggested_k_mesh"] = f"{params['KX']} x {params['KY']} x {params['KZ']}"
    elif task_id == "cell_opt_crystal_kpoints":
        params.update(_geometry_defaults(prefix="CELL", max_iter=100))
        params.update(
            {
                "ADDED_MOS": 12,
                **_kmesh_parameters(upload),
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
        kx, ky, _ = _suggested_kmesh(upload, periodic_axes=(0, 1))
        params.update({"ADDED_MOS": 12, "ELEC_TEMP_K": 300, "KX": kx, "KY": ky})
        structure_summary["suggested_k_mesh"] = f"{kx} x {ky} x 1"
    elif task_id == "sp_periodic_kpoints_smearing":
        params.update({"ADDED_MOS": 12, "ELEC_TEMP_K": 300, **_kmesh_parameters(upload)})
        structure_summary["suggested_k_mesh"] = f"{params['KX']} x {params['KY']} x {params['KZ']}"
    elif task_id == "band_structure_kpath":
        params.update({"ADDED_MOS": 12, "BAND_ADDED_MOS": 12, **_kmesh_parameters(upload)})
        structure_summary["suggested_k_mesh"] = f"{params['KX']} x {params['KY']} x {params['KZ']}"
    elif task_id == "pdos_gamma_supercell":
        params.update({"ADDED_MOS": 16, "ELEC_TEMP_K": 300, "NLUMO_FOR_DOS": 80})
        structure_summary["suggested_k_mesh"] = "Gamma only"
    elif task_id == "aimd_nvt_gamma":
        params.update(_aimd_defaults())
        structure_summary["suggested_k_mesh"] = "Gamma only"
    elif task_id == "aimd_npt_i_gamma":
        params.update(_aimd_defaults())
        params.update({"PRESSURE_BAR": 1.0, "BARO_TIMECON_FS": 1000.0, "STRESS_EVERY": 10})
        structure_summary["suggested_k_mesh"] = "Gamma only"
    elif task_id == "vibrational_analysis_molecule":
        params.update({"DX_ANG": 0.01, "NPROC_REP": 4})
        box = (
            structure_summary.get("box_a"),
            structure_summary.get("box_b"),
            structure_summary.get("box_c"),
        )
        params.update({"BOX_A": box[0], "BOX_B": box[1], "BOX_C": box[2]})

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
                "RESTART_HISTORY_EVERY_GEO": 5,
                "WFN_HISTORY_EVERY_GEO": 5,
                "WFN_RESTART_EVERY_GEO": 1,
            }
        )
    else:
        params.update(
            {
                "MAX_CELL_ITER": max_iter,
                "RESTART_HISTORY_EVERY_CELL": 5,
                "WFN_HISTORY_EVERY_CELL": 5,
                "WFN_RESTART_EVERY_CELL": 1,
            }
        )
    return params


def _aimd_defaults() -> dict[str, Any]:
    return {
        "MD_STEPS": 1000,
        "TIMESTEP_FS": 0.5,
        "TEMPERATURE_K": 300,
        "THERMO_TIMECON_FS": 100.0,
        "ENERGY_EVERY": 1,
        "TRAJ_EVERY": 10,
        "CELL_EVERY": 10,
        "RESTART_EVERY": 50,
        "RESTART_HISTORY_EVERY": 200,
        "WFN_RESTART_EVERY_MD": 50,
        "WFN_HISTORY_EVERY_MD": 200,
    }


def _kmesh_parameters(upload: _UploadedStructure) -> dict[str, int]:
    kx, ky, kz = _suggested_kmesh(upload)
    return {"KX": kx, "KY": ky, "KZ": kz}


def _suggested_kmesh(
    upload: _UploadedStructure,
    *,
    periodic_axes: tuple[int, ...] = (0, 1, 2),
) -> tuple[int, int, int]:
    counts = [1, 1, 1]
    for index in periodic_axes:
        reciprocal_length = float(upload.reciprocal_lengths[index] or 0.0)
        suggested = int(round(reciprocal_length / 0.35))
        counts[index] = max(1, min(12, suggested if suggested > 0 else 1))
    return counts[0], counts[1], counts[2]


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
    lines = []
    for label, vector in zip(labels, vectors):
        lines.append(
            f"{label} {_format_decimal(vector[0])} {_format_decimal(vector[1])} {_format_decimal(vector[2])}"
        )
    return "\n".join(lines)


def _format_coord_block(symbols: list[str], positions: list[tuple[float, float, float]]) -> str:
    lines = []
    for symbol, vector in zip(symbols, positions, strict=True):
        lines.append(
            f"{symbol} {_format_decimal(vector[0])} {_format_decimal(vector[1])} {_format_decimal(vector[2])}"
        )
    return "\n".join(lines)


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


def _format_decimal(value: float) -> str:
    text = f"{float(value):.10f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


_AXIS_LABELS = ("A", "B", "C")
_KPOINT_TASK_IDS = {
    "sp_periodic_kpoints_smearing",
    "geo_opt_crystal_kpoints",
    "cell_opt_crystal_kpoints",
    "geo_opt_slab_xy",
    "band_structure_kpath",
}
