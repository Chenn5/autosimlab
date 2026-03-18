from __future__ import annotations

from pathlib import Path
from typing import Any

try:
    from jsonschema import Draft202012Validator
except Exception:  # pragma: no cover - import error is surfaced as a validation issue
    Draft202012Validator = None  # type: ignore[assignment]

from .errors import SpecValidationIssue


def validate_pack_payload(
    *,
    pack_root: Path,
    task_catalog_raw: dict[str, Any],
    task_specs_raw: dict[str, dict[str, Any]],
    parser_catalog_raw: dict[str, Any],
    decision_rules_raw: dict[str, Any],
    task_spec_schema: dict[str, Any],
) -> list[SpecValidationIssue]:
    issues: list[SpecValidationIssue] = []
    parser_ids = {
        str(name).strip()
        for name in (parser_catalog_raw.get("parsers") or {})
        if str(name).strip()
    }

    if Draft202012Validator is None:
        issues.append(
            SpecValidationIssue(
                code="missing_dependency",
                message="jsonschema is required to validate task specs.",
                location="schemas/task_spec.schema.json",
                source_path=str(pack_root / "schemas" / "task_spec.schema.json"),
            )
        )
        return issues

    validator = Draft202012Validator(task_spec_schema)
    catalog_tasks = task_catalog_raw.get("tasks") or []
    catalog_ids: set[str] = set()
    catalog_templates: dict[str, str] = {}
    seen_task_spec_ids: dict[str, str] = {}

    for index, raw_entry in enumerate(catalog_tasks):
        task_id = str((raw_entry or {}).get("task_id") or "").strip()
        location = f"tasks[{index}]"
        if not task_id:
            issues.append(
                SpecValidationIssue(
                    code="missing_task_id",
                    message="Task catalog entry is missing task_id.",
                    location=location,
                    source_path=str(pack_root / "catalog" / "task_catalog.yaml"),
                )
            )
            continue
        if task_id in catalog_ids:
            issues.append(
                SpecValidationIssue(
                    code="duplicate_task_id",
                    message=f"Duplicate task_id {task_id!r} in task catalog.",
                    location=location,
                    source_path=str(pack_root / "catalog" / "task_catalog.yaml"),
                    task_id=task_id,
                )
            )
        catalog_ids.add(task_id)
        template = str((raw_entry or {}).get("template") or "").strip()
        catalog_templates[task_id] = template
        if not template:
            issues.append(
                SpecValidationIssue(
                    code="missing_template",
                    message=f"Task catalog entry {task_id!r} is missing template.",
                    location=f"{location}.template",
                    source_path=str(pack_root / "catalog" / "task_catalog.yaml"),
                    task_id=task_id,
                )
            )
        elif not (pack_root / template).exists():
            issues.append(
                SpecValidationIssue(
                    code="missing_template_file",
                    message=f"Template {template!r} does not exist.",
                    location=f"{location}.template",
                    source_path=str(pack_root / "catalog" / "task_catalog.yaml"),
                    task_id=task_id,
                )
            )

    for file_name, raw_spec in sorted(task_specs_raw.items()):
        task_id = str((raw_spec or {}).get("task_id") or "").strip() or file_name
        source_path = str(pack_root / "task_specs" / f"{file_name}.yaml")
        previous_source = seen_task_spec_ids.get(task_id)
        if previous_source is not None:
            issues.append(
                SpecValidationIssue(
                    code="duplicate_task_id",
                    message=f"Duplicate task_id {task_id!r} across task spec files.",
                    location="task_id",
                    source_path=source_path,
                    task_id=task_id,
                )
            )
        else:
            seen_task_spec_ids[task_id] = source_path
        for error in validator.iter_errors(raw_spec):
            issues.append(
                SpecValidationIssue(
                    code="schema_validation_error",
                    message=error.message,
                    location=_format_json_path(error.absolute_path),
                    source_path=source_path,
                    task_id=task_id,
                )
            )
        if task_id != file_name:
            issues.append(
                SpecValidationIssue(
                    code="task_id_filename_mismatch",
                    message=f"task_id {task_id!r} does not match file name {file_name!r}.",
                    location="task_id",
                    source_path=source_path,
                    task_id=task_id,
                )
            )
        template = str((raw_spec or {}).get("template") or "").strip()
        if template and not (pack_root / template).exists():
            issues.append(
                SpecValidationIssue(
                    code="missing_template_file",
                    message=f"Template {template!r} does not exist.",
                    location="template",
                    source_path=source_path,
                    task_id=task_id,
                )
            )
        catalog_template = catalog_templates.get(task_id)
        if catalog_template is None:
            issues.append(
                SpecValidationIssue(
                    code="task_missing_from_catalog",
                    message=f"Task spec {task_id!r} is not present in catalog/task_catalog.yaml.",
                    location="task_id",
                    source_path=source_path,
                    task_id=task_id,
                )
            )
        elif template and catalog_template != template:
            issues.append(
                SpecValidationIssue(
                    code="template_mismatch",
                    message=(
                        f"Task spec template {template!r} does not match catalog template "
                        f"{catalog_template!r}."
                    ),
                    location="template",
                    source_path=source_path,
                    task_id=task_id,
                )
            )
        issues.extend(_validate_parser_references(raw_spec, parser_ids=parser_ids, source_path=source_path, task_id=task_id))

    task_spec_ids = set(task_specs_raw)
    for missing in sorted(catalog_ids - task_spec_ids):
        issues.append(
            SpecValidationIssue(
                code="task_missing_spec",
                message=f"Catalog task {missing!r} has no matching task_specs/{missing}.yaml.",
                location="tasks",
                source_path=str(pack_root / "catalog" / "task_catalog.yaml"),
                task_id=missing,
            )
        )
    for extra in sorted(task_spec_ids - catalog_ids):
        issues.append(
            SpecValidationIssue(
                code="task_missing_from_catalog",
                message=f"Task spec {extra!r} has no matching catalog entry.",
                location="task_specs",
                source_path=str(pack_root / "task_specs" / f"{extra}.yaml"),
                task_id=extra,
            )
        )

    if not isinstance(decision_rules_raw.get("status_priority"), list):
        issues.append(
            SpecValidationIssue(
                code="invalid_decision_rules",
                message="decision_rules.yaml is missing status_priority list.",
                location="status_priority",
                source_path=str(pack_root / "catalog" / "decision_rules.yaml"),
            )
        )
    if not isinstance(decision_rules_raw.get("aggregation_logic"), list):
        issues.append(
            SpecValidationIssue(
                code="invalid_decision_rules",
                message="decision_rules.yaml is missing aggregation_logic list.",
                location="aggregation_logic",
                source_path=str(pack_root / "catalog" / "decision_rules.yaml"),
            )
        )
    return issues


def _validate_parser_references(
    raw_spec: dict[str, Any],
    *,
    parser_ids: set[str],
    source_path: str,
    task_id: str,
) -> list[SpecValidationIssue]:
    issues: list[SpecValidationIssue] = []
    output_files = ((raw_spec.get("outputs") or {}).get("files") or [])
    for index, item in enumerate(output_files):
        parser_name = str((item or {}).get("parser") or "").strip()
        if parser_name and parser_name not in parser_ids:
            issues.append(
                SpecValidationIssue(
                    code="unknown_parser",
                    message=f"Unknown parser {parser_name!r} in outputs.files[{index}].",
                    location=f"outputs.files[{index}].parser",
                    source_path=source_path,
                    task_id=task_id,
                )
            )
    metrics = ((raw_spec.get("monitoring") or {}).get("metrics") or [])
    for index, item in enumerate(metrics):
        parser_name = str((item or {}).get("parser") or "").strip()
        if parser_name and parser_name not in parser_ids:
            issues.append(
                SpecValidationIssue(
                    code="unknown_parser",
                    message=f"Unknown parser {parser_name!r} in monitoring.metrics[{index}].",
                    location=f"monitoring.metrics[{index}].parser",
                    source_path=source_path,
                    task_id=task_id,
                )
            )
    return issues


def _format_json_path(parts: Any) -> str:
    tokens = list(parts)
    if not tokens:
        return "$"
    formatted = "$"
    for item in tokens:
        if isinstance(item, int):
            formatted += f"[{item}]"
        else:
            formatted += f".{item}"
    return formatted
