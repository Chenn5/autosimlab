from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from .launcher import render_pack_string
from .models import RenderContext, ResumePlan, RestartRenderOptions
from .repository import Cp2kTaskRepository


class Cp2kRestartService:
    def __init__(self, repository: Cp2kTaskRepository) -> None:
        self.repository = repository

    def can_resume(
        self,
        task_id: str,
        *,
        work_dir: str | Path,
        context: RenderContext | Mapping[str, Any],
    ) -> bool:
        return self.plan_resume(task_id, work_dir=work_dir, context=context).can_resume

    def plan_resume(
        self,
        task_id: str,
        *,
        work_dir: str | Path,
        context: RenderContext | Mapping[str, Any],
    ) -> ResumePlan:
        task_spec = self.repository.get_task_spec(task_id)
        payload = context.as_template_context() if isinstance(context, RenderContext) else dict(context)
        root = Path(work_dir).expanduser().resolve()
        restart_spec = task_spec.restart

        selected_restart = self._select_file(root, restart_spec.primary_files[:1], payload)
        selected_wfn = self._select_file(root, [item for item in restart_spec.primary_files if item.endswith(".wfn")] or restart_spec.fallback_files, payload)
        selected_trajectory = self._select_file(
            root,
            [
                item.path
                for item in task_spec.outputs.files
                if any(token in item.path for token in (".extxyz", ".xyz"))
            ],
            payload,
        )

        notes: list[str] = []
        files_used: list[str] = []
        if selected_restart:
            files_used.append(selected_restart.name)
        if selected_wfn and selected_wfn.name not in files_used:
            files_used.append(selected_wfn.name)
        if selected_trajectory and selected_trajectory.name not in files_used:
            files_used.append(selected_trajectory.name)

        resume_level = restart_spec.resume_level
        resume_mode = resume_level
        can_resume = False

        if resume_level == "exact_resume":
            if selected_restart is None:
                selected_restart = self._select_file(root, restart_spec.fallback_files, payload, prefer_restart=True)
            if selected_restart is not None:
                can_resume = True
                notes.append("Using CP2K restart state for exact resume.")
            elif selected_wfn is not None:
                can_resume = True
                resume_mode = "warm_restart_fallback"
                notes.append("Primary restart file is missing; falling back to warm restart with wavefunction only.")
            else:
                resume_mode = "fresh_retry"
                notes.append("No restart or wavefunction file is available for resume.")
        elif resume_level == "warm_restart_only":
            if selected_wfn is None:
                selected_wfn = self._select_file(root, restart_spec.fallback_files, payload)
            if selected_wfn is not None:
                can_resume = True
                notes.append("Using wavefunction warm restart.")
            else:
                resume_mode = "fresh_retry"
                notes.append("No wavefunction restart file is available.")
        elif resume_level == "rerun_only":
            if selected_wfn is None:
                selected_wfn = self._select_file(root, restart_spec.fallback_files, payload)
            can_resume = True
            if selected_wfn is not None:
                notes.append("Rerunning task from scratch geometry with a warm-start wavefunction.")
            else:
                resume_mode = "rerun_fresh"
                notes.append("Rerunning task from scratch without restart artifacts.")
        else:
            notes.append(f"Unknown resume level {resume_level!r}.")

        return ResumePlan(
            task_id=task_id,
            resume_level=resume_level,
            resume_mode=resume_mode,
            can_resume=can_resume,
            selected_restart_file=selected_restart.name if selected_restart else None,
            selected_wfn_file=selected_wfn.name if selected_wfn else None,
            selected_trajectory_file=selected_trajectory.name if selected_trajectory else None,
            notes=notes,
            files_used=files_used,
        )

    def build_resume_context(
        self,
        task_id: str,
        *,
        base_context: RenderContext | Mapping[str, Any],
        work_dir: str | Path,
    ) -> dict[str, Any]:
        payload = base_context.as_template_context() if isinstance(base_context, RenderContext) else dict(base_context)
        task_spec = self.repository.get_task_spec(task_id)
        plan = self.plan_resume(task_id, work_dir=work_dir, context=payload)
        if not plan.can_resume and plan.resume_level != "rerun_only":
            return dict(payload)
        updates = self._render_options_for_plan(task_spec.restart.how_to_render, plan)
        merged = dict(payload)
        merged.update(updates.as_template_context())
        merged["SCF_GUESS"] = updates.scf_guess
        return merged

    def _render_options_for_plan(self, how_to_render: Any, plan: ResumePlan) -> RestartRenderOptions:
        scf_guess = "ATOMIC"
        ext_restart_file_name = None
        wfn_restart_file_name = None

        if plan.resume_mode in {"exact_resume", "warm_restart_fallback", "warm_restart_only", "rerun_only"}:
            scf_guess = str(how_to_render.set_scf_guess or "RESTART")
        if plan.resume_mode == "exact_resume" and plan.selected_restart_file:
            ext_restart_file_name = plan.selected_restart_file
        if plan.selected_wfn_file and plan.resume_mode in {"exact_resume", "warm_restart_fallback", "warm_restart_only", "rerun_only"}:
            wfn_restart_file_name = plan.selected_wfn_file
        if plan.resume_mode == "rerun_fresh":
            scf_guess = "ATOMIC"

        return RestartRenderOptions(
            scf_guess=scf_guess,
            ext_restart_file_name=ext_restart_file_name,
            wfn_restart_file_name=wfn_restart_file_name,
        )

    def _select_file(
        self,
        root: Path,
        patterns: list[str],
        context: Mapping[str, Any],
        *,
        prefer_restart: bool = False,
    ) -> Path | None:
        candidates: list[Path] = []
        for pattern in patterns:
            rendered = render_pack_string(pattern, dict(context))
            if any(token in rendered for token in "*?["):
                candidates.extend(path for path in root.glob(rendered) if path.is_file())
            else:
                direct = root / rendered
                if direct.is_file():
                    candidates.append(direct)
        if not candidates:
            return None
        unique = sorted({path.resolve() for path in candidates}, key=lambda item: (item.stat().st_mtime, item.name))
        return unique[-1]
