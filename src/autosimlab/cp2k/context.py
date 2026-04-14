from __future__ import annotations

from typing import Any, Mapping

from .models import PreparedStructure, RenderContext, RestartRenderOptions, TaskSpec


_EXPLICIT_KPOINT_TASK_IDS = {
    "sp_periodic_kpoints_smearing",
    "geo_opt_slab_xy",
    "band_structure_kpath",
    "geo_opt_crystal_kpoints",
    "cell_opt_crystal_kpoints",
}
_SMEAR_TASK_IDS = {
    "sp_periodic_kpoints_smearing",
    "geo_opt_slab_xy",
    "pdos_gamma_supercell",
}


def default_qs_extrapolation_settings(
    task_id: str,
    *,
    structure: PreparedStructure | None = None,
) -> tuple[str, int | str]:
    uses_explicit_kpoints = bool(structure and structure.needs_kpoints) or str(task_id or "").strip() in _EXPLICIT_KPOINT_TASK_IDS
    if uses_explicit_kpoints:
        return "USE_GUESS", ""
    return "ASPC", 3


def build_render_context(
    task_spec: TaskSpec,
    structure: PreparedStructure,
    params: Mapping[str, Any] | None = None,
    *,
    restart: RestartRenderOptions | None = None,
    extra_context: Mapping[str, Any] | None = None,
) -> RenderContext:
    normalized_params = {str(key).upper(): _normalize_template_value(value) for key, value in (params or {}).items()}
    normalized_extra = {str(key).upper(): _normalize_template_value(value) for key, value in (extra_context or {}).items()}
    project = _normalize_project_name(normalized_params.get("PROJECT"), default=task_spec.task_id)
    periodicity = str(
        normalized_params.get("PERIODICITY")
        or structure.periodicity
        or task_spec.applicability.periodicity
        or "XYZ"
    ).strip().upper() or "XYZ"
    merged_params: dict[str, Any] = {
        "PROJECT": project,
        "PRINT_LEVEL": normalized_params.get("PRINT_LEVEL", "LOW"),
        "FLUSH_SHOULD_FLUSH": normalized_params.get("FLUSH_SHOULD_FLUSH", "T"),
        "BASIS_SET_FILE_LINES": normalized_params.get("BASIS_SET_FILE_LINES", "BASIS_SET_FILE_NAME BASIS_MOLOPT"),
        "POTENTIAL_FILE_LINES": normalized_params.get("POTENTIAL_FILE_LINES", "POTENTIAL_FILE_NAME GTH_POTENTIALS"),
        "VDW_BLOCK_OPTIONAL": normalized_params.get("VDW_BLOCK_OPTIONAL", ""),
        "SURFACE_DIPOLE_BLOCK_OPTIONAL": normalized_params.get("SURFACE_DIPOLE_BLOCK_OPTIONAL", ""),
        "MOTION_CONSTRAINT_BLOCK_OPTIONAL": normalized_params.get("MOTION_CONSTRAINT_BLOCK_OPTIONAL", ""),
        "DFT_ANALYSIS_PRINT_BLOCK_OPTIONAL": normalized_params.get("DFT_ANALYSIS_PRINT_BLOCK_OPTIONAL", ""),
        "PERIODICITY": periodicity,
        "POISSON_SOLVER": normalized_params.get("POISSON_SOLVER", default_poisson_solver_for_periodicity(periodicity)),
        "NGRIDS": normalized_params.get("NGRIDS"),
        "EPS_DEFAULT": normalized_params.get("EPS_DEFAULT"),
        "QS_EXTRAPOLATION": normalized_params.get("QS_EXTRAPOLATION", ""),
        "QS_EXTRAPOLATION_ORDER": normalized_params.get("QS_EXTRAPOLATION_ORDER", ""),
        "WFN_RESTART_FILE_NAME": normalized_params.get("WFN_RESTART_FILE_NAME", f"{project}.wfn"),
        "WFN_RESTART_LINE_OPTIONAL": normalized_params.get(
            "WFN_RESTART_LINE_OPTIONAL",
            f"WFN_RESTART_FILE_NAME {normalized_params.get('WFN_RESTART_FILE_NAME', f'{project}.wfn')}",
        ),
        "OT_PRECONDITIONER": normalized_params.get("OT_PRECONDITIONER", "FULL_ALL"),
        "OT_MINIMIZER": normalized_params.get("OT_MINIMIZER", "DIIS"),
        "OT_LINESEARCH": normalized_params.get("OT_LINESEARCH", "2PNT"),
        "OPTIMIZER": normalized_params.get("OPTIMIZER"),
        "SCF_SMEAR_METHOD": normalized_params.get(
            "SCF_SMEAR_METHOD",
            "FERMI_DIRAC" if task_spec.task_id in _SMEAR_TASK_IDS else "",
        ),
        "MIXING_METHOD": normalized_params.get("MIXING_METHOD", "BROYDEN_MIXING"),
        "MIXING_ALPHA": normalized_params.get("MIXING_ALPHA", "0.20"),
        "MIXING_BETA": normalized_params.get("MIXING_BETA", "1.50"),
        "MIXING_NBROYDEN": normalized_params.get("MIXING_NBROYDEN", 8),
        **normalized_params,
    }
    if "EPS_SCF" in merged_params and "OUTER_EPS_SCF" not in merged_params:
        merged_params["OUTER_EPS_SCF"] = merged_params["EPS_SCF"]
    if "OUTER_MAX_SCF" not in merged_params:
        merged_params["OUTER_MAX_SCF"] = 10
    restart_options = restart or RestartRenderOptions(
        scf_guess=str(merged_params.get("SCF_GUESS") or ""),
        wfn_restart_file_name=str(merged_params.get("WFN_RESTART_FILE_NAME") or f"{project}.wfn"),
    )
    if not str(restart_options.wfn_restart_file_name or "").strip():
        restart_options = RestartRenderOptions(
            scf_guess=restart_options.scf_guess,
            ext_restart_file_name=restart_options.ext_restart_file_name,
            wfn_restart_file_name=str(merged_params.get("WFN_RESTART_FILE_NAME") or f"{project}.wfn"),
        )
    return RenderContext(
        task_id=task_spec.task_id,
        structure=structure,
        parameters=merged_params,
        restart=restart_options,
        extra_context=normalized_extra,
    )


def _normalize_template_value(value: Any) -> Any:
    if isinstance(value, bool):
        return "T" if value else "F"
    return value


def _normalize_project_name(value: Any, *, default: str) -> str:
    text = str(value or "").strip()
    return text or default


def default_poisson_solver_for_periodicity(periodicity: Any) -> str:
    normalized = str(periodicity or "").strip().upper()
    if normalized == "XYZ":
        return "PERIODIC"
    if normalized in {"XY", "X", "Y", "Z"}:
        return "MT"
    return "WAVELET"
