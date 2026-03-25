from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from ..job_templates import render_generated_script
from .models import PreparedRunLayout, RenderContext
from .repository import Cp2kTaskRepository
from .rendering import Cp2kRenderService


class Cp2kLaunchService:
    def __init__(self, repository: Cp2kTaskRepository) -> None:
        self.repository = repository
        self.renderer = Cp2kRenderService(repository)

    def prepare_run_dir(
        self,
        task_id: str,
        context: RenderContext | Mapping[str, Any],
        *,
        run_dir: str | Path,
        rendered_input_text: str | None = None,
        target_name: str | None = None,
        job_name: str | None = None,
        queue: str | None = None,
        ppn: int | None = None,
        walltime: str | None = None,
        cp2k_executable: str = "cp2k.popt",
    ) -> PreparedRunLayout:
        payload = context.as_template_context() if isinstance(context, RenderContext) else dict(context)
        layout = self._layout(task_id, payload, run_dir=run_dir, target_name=target_name)
        rendered_input = rendered_input_text if rendered_input_text is not None else self.renderer.render(task_id, payload)
        if rendered_input and not rendered_input.endswith("\n"):
            rendered_input += "\n"
        self._ensure_layout_dirs(layout)
        layout.input_file_path.write_text(rendered_input, encoding="utf-8")
        layout.context_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True),
            encoding="utf-8",
        )
        task_spec = self.repository.get_task_spec(task_id)
        layout.task_spec_snapshot_path.write_text(
            json.dumps(_task_spec_snapshot(task_spec), indent=2, ensure_ascii=False, sort_keys=True),
            encoding="utf-8",
        )
        for source in (layout.input_file_path, layout.context_path, layout.task_spec_snapshot_path):
            destination = layout.submit_dir / source.name
            destination.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")

        if target_name:
            script_name, script_content = render_generated_script(
                target_name,
                software="cp2k",
                job_name=job_name or layout.project,
                queue=queue or "",
                ppn=int(ppn or 1),
                walltime=walltime,
                input_file=layout.input_file_name,
                output_file=layout.main_output_file_name,
                local_dir=layout.submit_dir,
            )
        else:
            script_name = "run.sh"
            script_content = _render_local_launcher(
                cp2k_executable=cp2k_executable,
                input_file=layout.input_file_name,
                output_file=layout.main_output_file_name,
            )
        launcher_path = layout.submit_dir / script_name
        launcher_path.write_text(script_content, encoding="utf-8")
        launcher_path.chmod(0o755)
        return PreparedRunLayout(
            **{**layout.__dict__, "launcher_script_name": script_name, "launcher_script_path": launcher_path}
        )

    def monitor_fetch_patterns(self, task_id: str, context: RenderContext | Mapping[str, Any]) -> list[str]:
        task_spec = self.repository.get_task_spec(task_id)
        payload = context.as_template_context() if isinstance(context, RenderContext) else dict(context)
        patterns: list[str] = []
        for item in task_spec.outputs.files:
            rendered = render_pack_string(item.path, payload)
            if item.glob:
                patterns.append(rendered)
            else:
                patterns.append(rendered)
        for item in task_spec.monitoring.sentinel_files:
            rendered = render_pack_string(item, payload)
            if rendered not in patterns:
                patterns.append(rendered)
        if "*.out" not in patterns:
            patterns.append("*.out")
        if "*.o*" not in patterns:
            patterns.append("*.o*")
        if "*.e*" not in patterns:
            patterns.append("*.e*")
        return patterns

    def _layout(
        self,
        task_id: str,
        context: Mapping[str, Any],
        *,
        run_dir: str | Path,
        target_name: str | None,
    ) -> PreparedRunLayout:
        project = str(context["PROJECT"])
        base = Path(run_dir).expanduser().resolve()
        inputs_dir = base / "inputs"
        submit_dir = base / "submit"
        raw_results_dir = base / "raw_results"
        parsed_dir = base / "parsed"
        figures_dir = base / "figures"
        report_dir = base / "report"
        scheduler = "local" if not target_name else "remote"
        return PreparedRunLayout(
            task_id=task_id,
            project=project,
            run_dir=base,
            inputs_dir=inputs_dir,
            submit_dir=submit_dir,
            raw_results_dir=raw_results_dir,
            parsed_dir=parsed_dir,
            figures_dir=figures_dir,
            report_dir=report_dir,
            input_file_name="input.inp",
            input_file_path=inputs_dir / "input.inp",
            context_path=inputs_dir / "context.json",
            task_spec_snapshot_path=inputs_dir / "task_spec_snapshot.json",
            launcher_script_name="",
            launcher_script_path=submit_dir / "run.sh",
            main_output_file_name=f"{project}.out",
            main_output_path=submit_dir / f"{project}.out",
            scheduler=scheduler,
            target_name=target_name,
        )

    def _ensure_layout_dirs(self, layout: PreparedRunLayout) -> None:
        for path in (
            layout.run_dir,
            layout.inputs_dir,
            layout.submit_dir,
            layout.raw_results_dir,
            layout.parsed_dir,
            layout.figures_dir,
            layout.report_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)


def _render_local_launcher(*, cp2k_executable: str, input_file: str, output_file: str) -> str:
    lines = [
        "#!/bin/sh",
        "set -eu",
        'SCRIPT_DIR="$(CDPATH= cd -- "$(dirname "$0")" && pwd)"',
        'cd "$SCRIPT_DIR"',
        f'INPUT_FILE="{input_file}"',
        f'OUTPUT_FILE="{output_file}"',
        f'{cp2k_executable} -i "$INPUT_FILE" -o "$OUTPUT_FILE"',
        "",
    ]
    return "\n".join(lines)


def render_pack_string(template: str, context: dict[str, Any]) -> str:
    rendered = str(template)
    for key, value in context.items():
        rendered = rendered.replace(f"{{{{{key}}}}}", str(value))
        rendered = rendered.replace(f"{{{{ {key} }}}}", str(value))
    return rendered


def _task_spec_snapshot(task_spec) -> dict[str, Any]:
    return {
        "task_id": task_spec.task_id,
        "display_name": task_spec.display_name,
        "template": task_spec.template,
        "required_human_confirmation": list(task_spec.required_human_confirmation),
        "outputs": {
            "launcher_stdout": task_spec.outputs.launcher_stdout,
            "files": [
                {
                    "path": item.path,
                    "required": item.required,
                    "glob": item.glob,
                    "produced_by": item.produced_by,
                    "parser": item.parser,
                    "purpose": item.purpose,
                }
                for item in task_spec.outputs.files
            ],
        },
        "monitoring": {
            "poll_interval_seconds": task_spec.monitoring.poll_interval_seconds,
            "sentinel_files": list(task_spec.monitoring.sentinel_files),
            "metrics": [
                {
                    "id": item.metric_id,
                    "what": item.what,
                    "source_files": list(item.source_files),
                    "parser": item.parser,
                    "continue_if": dict(item.continue_if),
                    "warn_if": dict(item.warn_if),
                    "stop_if": dict(item.stop_if),
                    "notes": item.notes,
                }
                for item in task_spec.monitoring.metrics
            ],
        },
        "restart": {
            "resume_level": task_spec.restart.resume_level,
            "primary_files": list(task_spec.restart.primary_files),
            "fallback_files": list(task_spec.restart.fallback_files),
        },
        "file_roles": {
            "startup_files": {
                "required": list(task_spec.file_roles.startup_files.required),
                "preferred": list(task_spec.file_roles.startup_files.preferred),
            },
            "continuity_files": {
                "required": list(task_spec.file_roles.continuity_files.required),
                "preferred": list(task_spec.file_roles.continuity_files.preferred),
            },
            "analysis_files": {
                "required": list(task_spec.file_roles.analysis_files.required),
                "preferred": list(task_spec.file_roles.analysis_files.preferred),
            },
            "diagnostic_files": {
                "required": list(task_spec.file_roles.diagnostic_files.required),
                "preferred": list(task_spec.file_roles.diagnostic_files.preferred),
            },
        },
    }
