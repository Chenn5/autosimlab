from __future__ import annotations

from typing import Any, Mapping

from .models import PreparedStructure, RenderContext, RestartRenderOptions, TaskSpec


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
    merged_params: dict[str, Any] = {
        "PROJECT": project,
        "FLUSH_SHOULD_FLUSH": normalized_params.get("FLUSH_SHOULD_FLUSH", "T"),
        "BASIS_SET_FILE_LINES": normalized_params.get("BASIS_SET_FILE_LINES", "BASIS_SET_FILE_NAME BASIS_MOLOPT"),
        "POTENTIAL_FILE_LINES": normalized_params.get("POTENTIAL_FILE_LINES", "POTENTIAL_FILE_NAME GTH_POTENTIALS"),
        "VDW_BLOCK_OPTIONAL": normalized_params.get("VDW_BLOCK_OPTIONAL", ""),
        "EPS_DEFAULT": normalized_params.get("EPS_DEFAULT", "1.0E-10"),
        **normalized_params,
    }
    if "EPS_SCF" in merged_params and "OUTER_EPS_SCF" not in merged_params:
        merged_params["OUTER_EPS_SCF"] = merged_params["EPS_SCF"]
    if "OUTER_MAX_SCF" not in merged_params:
        merged_params["OUTER_MAX_SCF"] = 10
    return RenderContext(
        task_id=task_spec.task_id,
        structure=structure,
        parameters=merged_params,
        restart=restart or RestartRenderOptions(
            scf_guess=str(merged_params.get("SCF_GUESS") or "ATOMIC"),
        ),
        extra_context=normalized_extra,
    )


def _normalize_template_value(value: Any) -> Any:
    if isinstance(value, bool):
        return "T" if value else "F"
    return value


def _normalize_project_name(value: Any, *, default: str) -> str:
    text = str(value or "").strip()
    return text or default
