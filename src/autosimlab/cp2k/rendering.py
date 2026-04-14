from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from .context import build_render_context
from .errors import RenderContextError
from .models import PreparedStructure, RenderContext, RestartRenderOptions
from .repository import Cp2kTaskRepository


class Cp2kRenderService:
    def __init__(self, repository: Cp2kTaskRepository) -> None:
        self.repository = repository
        self.environment = None

    def build_context(
        self,
        task_id: str,
        structure: PreparedStructure,
        params: Mapping[str, Any] | None = None,
        *,
        restart: RestartRenderOptions | None = None,
        extra_context: Mapping[str, Any] | None = None,
        policy_output: Mapping[str, Any] | None = None,
    ) -> RenderContext:
        task_spec = self.repository.get_task_spec(task_id)
        resolved_params = _policy_render_params(structure, policy_output)
        if params:
            resolved_params.update(dict(params))
        analysis_block = _analysis_print_block(
            structure=structure,
            payload=resolved_params,
            analysis_bundle=_policy_analysis_bundle(policy_output or {}),
        )
        if analysis_block:
            resolved_params["DFT_ANALYSIS_PRINT_BLOCK_OPTIONAL"] = analysis_block
        return build_render_context(
            task_spec,
            structure,
            resolved_params or None,
            restart=restart,
            extra_context=extra_context,
        )

    def validate_required_params(self, task_id: str, context: RenderContext | Mapping[str, Any]) -> None:
        task_spec = self.repository.get_task_spec(task_id)
        payload = _context_payload(context)
        missing_required = [
            name
            for name in task_spec.required_human_confirmation
            if _is_missing_value(payload.get(name))
        ]
        if missing_required:
            raise RenderContextError(task_id, missing_required_params=missing_required)

    def render(self, task_id: str, context: RenderContext | Mapping[str, Any]) -> str:
        environment = _jinja_environment()
        task_spec = self.repository.get_task_spec(task_id)
        template_path = self.repository.get_template_path(task_id)
        payload = _context_payload(context)
        missing_required = [
            name
            for name in task_spec.required_human_confirmation
            if _is_missing_value(payload.get(name))
        ]
        missing_placeholders = self._missing_placeholders(template_path, payload)
        if missing_required or missing_placeholders:
            raise RenderContextError(
                task_id,
                missing_required_params=missing_required,
                missing_placeholders=missing_placeholders,
            )
        template = environment.from_string(template_path.read_text(encoding="utf-8"))
        rendered = template.render(**payload)
        return rendered if rendered.endswith("\n") else rendered + "\n"

    def _missing_placeholders(self, template_path: Path, payload: Mapping[str, Any]) -> list[str]:
        environment = _jinja_environment()
        parsed = environment.parse(template_path.read_text(encoding="utf-8"))
        _, _, meta = _jinja_parts()
        placeholders = sorted(meta.find_undeclared_variables(parsed))
        return [name for name in placeholders if name not in payload or payload[name] is None]


def _context_payload(context: RenderContext | Mapping[str, Any]) -> dict[str, Any]:
    if isinstance(context, RenderContext):
        return context.as_template_context()
    payload: dict[str, Any] = {}
    for key, value in context.items():
        normalized_key = str(key).upper()
        if isinstance(value, bool):
            payload[normalized_key] = "T" if value else "F"
        else:
            payload[normalized_key] = value
    return payload


def _is_missing_value(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    return False


def _policy_render_params(structure: PreparedStructure, policy_output: Mapping[str, Any] | None) -> dict[str, Any]:
    if not policy_output:
        return {}
    raw = policy_output.get("render_payload")
    if not isinstance(raw, Mapping):
        raw = policy_output.get("parameters")
    payload = dict(raw) if isinstance(raw, Mapping) else {}
    analysis_block = _analysis_print_block(
        structure=structure,
        payload=payload,
        analysis_bundle=_policy_analysis_bundle(policy_output),
    )
    if analysis_block:
        payload["DFT_ANALYSIS_PRINT_BLOCK_OPTIONAL"] = analysis_block
    return payload


def _policy_analysis_bundle(policy_output: Mapping[str, Any]) -> dict[str, Any]:
    raw = policy_output.get("output_bundles")
    if not isinstance(raw, Mapping):
        return {}
    bundle = raw.get("analysis_print_bundle")
    return dict(bundle) if isinstance(bundle, Mapping) else {}


def _analysis_print_block(
    *,
    structure: PreparedStructure,
    payload: Mapping[str, Any],
    analysis_bundle: Mapping[str, Any],
) -> str:
    effective_bundle = dict(analysis_bundle) if analysis_bundle else {}
    if not effective_bundle or not effective_bundle.get("apply_now"):
        return ""
    settings = {str(item) for item in effective_bundle.get("settings") or []}
    if "FORCE_EVAL/DFT/PRINT/BAND_STRUCTURE" in settings:
        band_path_block = str(structure.band_path_block or payload.get("BAND_PATH_BLOCK") or "").rstrip()
        if not band_path_block:
            return ""
        return "\n".join(
            [
                "&PRINT",
                "  &BAND_STRUCTURE ON",
                f"    FILE_NAME {payload.get('PROJECT')}.bs",
                f"    ADDED_MOS {payload.get('BAND_ADDED_MOS')}",
                *(f"    {line}" if line else "" for line in band_path_block.splitlines()),
                "",
                "  &END BAND_STRUCTURE",
                "&END PRINT",
            ]
        )
    if {
        "FORCE_EVAL/DFT/PRINT/DOS",
        "FORCE_EVAL/DFT/PRINT/PDOS",
    }.issubset(settings):
        return "\n".join(
            [
                "&PRINT",
                "  &DOS ON",
                "    FILENAME DOS",
                "    LOG_PRINT_KEY T",
                "    NDIGITS 8",
                "  &END DOS",
                "",
                "  &PDOS ON",
                "    FILENAME PDOS",
                "    LOG_PRINT_KEY T",
                f"    NLUMO {payload.get('NLUMO_FOR_DOS')}",
                "    COMPONENTS",
                "  &END PDOS",
                "&END PRINT",
            ]
        )
    return ""


def _jinja_parts():
    try:
        from jinja2 import Environment, StrictUndefined, meta
    except ModuleNotFoundError as exc:  # pragma: no cover - depends on local env
        raise RuntimeError(
            "jinja2 is required for CP2K template rendering. Run pip install -e . or install Jinja2>=3.1."
        ) from exc
    return Environment, StrictUndefined, meta


def _jinja_environment():
    Environment, StrictUndefined, _ = _jinja_parts()
    return Environment(
        autoescape=False,
        keep_trailing_newline=True,
        lstrip_blocks=False,
        trim_blocks=False,
        undefined=StrictUndefined,
    )
