from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Mapping

from .launcher import render_pack_string
from .models import RenderContext, ResumePlan, RestartRenderOptions, TaskFileRoleSpec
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
        selection: Mapping[str, Any] | None = None,
    ) -> ResumePlan:
        task_spec = self.repository.get_task_spec(task_id)
        payload = context.as_template_context() if isinstance(context, RenderContext) else dict(context)
        root = Path(work_dir).expanduser().resolve()
        restart_spec = task_spec.restart
        selection_payload = dict(selection or {})
        requested_restart_name = str(selection_payload.get("selected_restart_file") or "").strip()
        requested_wfn_name = str(selection_payload.get("selected_wfn_file") or "").strip()
        requested_resume_step = self._safe_int(selection_payload.get("selected_resume_step"))

        restart_primary_candidates = self._candidate_files(root, restart_spec.primary_files[:1], payload)
        restart_history_candidates = self._candidate_files(root, restart_spec.fallback_files, payload)
        restart_candidates = self._dedupe_candidates(restart_primary_candidates + restart_history_candidates)
        restart_candidate_paths = {item.name: item for item in restart_candidates}
        restart_history_interval = self._restart_history_interval(payload)
        restart_point_index = self._restart_point_index(
            restart_primary_candidates=restart_primary_candidates,
            restart_history_candidates=restart_history_candidates,
            history_interval=restart_history_interval,
        )
        wfn_patterns = [item for item in restart_spec.primary_files if item.endswith(".wfn")] or restart_spec.fallback_files
        wfn_candidates = self._candidate_files(root, wfn_patterns, payload)
        trajectory_candidates = self._candidate_files(
            root,
            [
                item.path
                for item in task_spec.outputs.files
                if any(token in item.path for token in (".extxyz", ".xyz"))
            ],
            payload,
        )

        selected_restart = None
        if requested_restart_name:
            selected_restart = self._requested_or_latest(requested_restart_name, restart_candidates)
        elif requested_resume_step is not None:
            selected_restart = self._restart_candidate_for_step(
                requested_step=requested_resume_step,
                restart_point_index=restart_point_index,
                restart_candidate_paths=restart_candidate_paths,
            )
        else:
            selected_restart = self._requested_or_latest(None, restart_primary_candidates) or self._requested_or_latest(
                None,
                restart_history_candidates,
            )
        selected_wfn = self._requested_or_latest(requested_wfn_name, wfn_candidates)
        selected_trajectory = self._requested_or_latest(selection_payload.get("selected_trajectory_file"), trajectory_candidates)
        requested_action_type = str(selection_payload.get("retry_action_type") or "").strip()
        force_fresh = requested_action_type == "rerun_fresh"
        force_warm = requested_action_type == "resume_warm"

        notes: list[str] = []
        resume_level = restart_spec.resume_level
        resume_mode = resume_level
        can_resume = False
        startup_capability = "rerun_fresh"

        if force_fresh:
            resume_mode = "rerun_fresh"
            startup_capability = "rerun_fresh"
            notes.append("User requested a fresh rerun without restart injection.")
        elif resume_level == "exact_resume":
            if force_warm:
                selected_restart = None
            if (
                selected_restart is None
                and not requested_restart_name
                and requested_resume_step is None
            ):
                selected_restart = self._requested_or_latest(None, restart_history_candidates)
            if selected_restart is not None:
                selected_restart_meta = restart_point_index.get(selected_restart.name) or {}
                if str(selected_restart_meta.get("kind") or "") == "history_backup":
                    selected_wfn = None
                    if selected_restart_meta.get("step") is not None:
                        notes.append(
                            f"Using historical restart backup from step {selected_restart_meta['step']} without WFN injection."
                        )
                    else:
                        notes.append("Using historical restart backup without WFN injection.")
                can_resume = True
                startup_capability = "resume_exact"
                if requested_resume_step is not None:
                    notes.append(f"Using CP2K restart state for exact resume from step {requested_resume_step}.")
                else:
                    notes.append("Using CP2K restart state for exact resume.")
            elif selected_wfn is not None:
                can_resume = True
                resume_mode = "warm_restart_fallback"
                startup_capability = "resume_warm"
                notes.append("Primary restart file is missing; falling back to warm restart with wavefunction only.")
            else:
                resume_mode = "fresh_retry"
                notes.append("No restart or wavefunction file is available for resume.")
        elif resume_level == "warm_restart_only":
            if force_warm and selected_wfn is None:
                selected_wfn = self._requested_or_latest(selection_payload.get("selected_wfn_file"), wfn_candidates)
            if selected_wfn is None:
                selected_wfn = self._requested_or_latest(selection_payload.get("selected_wfn_file"), self._candidate_files(root, restart_spec.fallback_files, payload))
            if selected_wfn is not None:
                can_resume = True
                startup_capability = "resume_warm"
                notes.append("Using wavefunction warm restart.")
            else:
                resume_mode = "fresh_retry"
                notes.append("No wavefunction restart file is available.")
        elif resume_level == "rerun_only":
            if selected_wfn is None:
                selected_wfn = self._requested_or_latest(selection_payload.get("selected_wfn_file"), self._candidate_files(root, restart_spec.fallback_files, payload))
            can_resume = True
            startup_capability = "rerun_fresh"
            if selected_wfn is not None:
                notes.append("Rerunning task from scratch geometry with a warm-start wavefunction.")
            else:
                resume_mode = "rerun_fresh"
                notes.append("Rerunning task from scratch without restart artifacts.")
        else:
            notes.append(f"Unknown resume level {resume_level!r}.")

        files_used: list[str] = []
        if selected_restart:
            files_used.append(selected_restart.name)
        if selected_wfn and selected_wfn.name not in files_used:
            files_used.append(selected_wfn.name)
        if selected_trajectory and selected_trajectory.name not in files_used:
            files_used.append(selected_trajectory.name)

        file_availability = self._evaluate_file_roles(task_id, root=root, context=payload)
        missing_required_files = {
            role: list(values.get("missing_required") or [])
            for role, values in file_availability.items()
            if values.get("missing_required")
        }
        missing_preferred_files = {
            role: list(values.get("missing_preferred") or [])
            for role, values in file_availability.items()
            if values.get("missing_preferred")
        }
        stitch_capability = self._stitch_capability_for_plan(
            startup_capability=startup_capability,
            resume_level=resume_level,
            continuity=file_availability.get("continuity_files") or {},
        )
        analysis_capability = self._completeness_capability(file_availability.get("analysis_files") or {})
        diagnostic_capability = self._completeness_capability(file_availability.get("diagnostic_files") or {})

        return ResumePlan(
            task_id=task_id,
            resume_level=resume_level,
            resume_mode=resume_mode,
            can_resume=can_resume,
            startup_capability=startup_capability,
            stitch_capability=stitch_capability,
            analysis_capability=analysis_capability,
            diagnostic_capability=diagnostic_capability,
            file_availability=file_availability,
            missing_required_files=missing_required_files,
            missing_preferred_files=missing_preferred_files,
            candidate_restart_files=[item.name for item in restart_candidates],
            candidate_restart_points=list(restart_point_index.values()),
            candidate_wfn_files=[item.name for item in wfn_candidates],
            candidate_trajectory_files=[item.name for item in trajectory_candidates],
            selected_restart_file=selected_restart.name if selected_restart else None,
            selected_resume_step=(restart_point_index.get(selected_restart.name) or {}).get("step") if selected_restart else None,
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
        selection: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload = base_context.as_template_context() if isinstance(base_context, RenderContext) else dict(base_context)
        task_spec = self.repository.get_task_spec(task_id)
        plan = self.plan_resume(task_id, work_dir=work_dir, context=payload, selection=selection)
        if not plan.can_resume and plan.resume_level != "rerun_only":
            return dict(payload)
        updates = self._render_options_for_plan(task_spec.restart.how_to_render, plan)
        merged = dict(payload)
        merged.update(updates.as_template_context())
        merged["SCF_GUESS"] = updates.scf_guess
        return merged

    def _render_options_for_plan(self, how_to_render: Any, plan: ResumePlan) -> RestartRenderOptions:
        scf_guess = "RESTART"
        ext_restart_file_name = None
        wfn_restart_file_name = None

        if plan.resume_mode in {"exact_resume", "warm_restart_fallback", "warm_restart_only", "rerun_only"}:
            scf_guess = str(how_to_render.set_scf_guess or "RESTART")
        if plan.resume_mode == "exact_resume" and plan.selected_restart_file:
            ext_restart_file_name = plan.selected_restart_file
        if plan.selected_wfn_file and plan.resume_mode in {"exact_resume", "warm_restart_fallback", "warm_restart_only", "rerun_only"}:
            wfn_restart_file_name = plan.selected_wfn_file
        return RestartRenderOptions(
            scf_guess=scf_guess,
            ext_restart_file_name=ext_restart_file_name,
            wfn_restart_file_name=wfn_restart_file_name,
        )

    def _candidate_files(
        self,
        root: Path,
        patterns: list[str],
        context: Mapping[str, Any],
    ) -> list[Path]:
        candidates: list[Path] = []
        for pattern in patterns:
            rendered = render_pack_string(pattern, dict(context))
            if any(token in rendered for token in "*?["):
                candidates.extend(path for path in root.glob(rendered) if path.is_file())
            else:
                direct = root / rendered
                if direct.is_file():
                    candidates.append(direct)
        return self._dedupe_candidates(candidates)

    def _dedupe_candidates(self, candidates: list[Path]) -> list[Path]:
        return sorted({path.resolve() for path in candidates}, key=lambda item: (item.stat().st_mtime, item.name))

    def _requested_or_latest(self, requested: Any, candidates: list[Path]) -> Path | None:
        requested_name = str(requested or "").strip()
        if requested_name:
            for path in candidates:
                if path.name == requested_name:
                    return path
        if not candidates:
            return None
        return candidates[-1]

    def _restart_history_interval(self, context: Mapping[str, Any]) -> int | None:
        for key in ("RESTART_HISTORY_EVERY", "RESTART_HISTORY_EVERY_GEO", "RESTART_HISTORY_EVERY_CELL"):
            value = self._safe_int(context.get(key))
            if value and value > 0:
                return value
        return None

    def _restart_point_index(
        self,
        *,
        restart_primary_candidates: list[Path],
        restart_history_candidates: list[Path],
        history_interval: int | None,
    ) -> dict[str, dict[str, Any]]:
        ordered = self._dedupe_candidates(restart_primary_candidates + restart_history_candidates)
        index: dict[str, dict[str, Any]] = {}
        primary_names = {item.name for item in restart_primary_candidates}
        history_names = {item.name for item in restart_history_candidates}
        for path in ordered:
            kind = "main_restart" if path.name in primary_names else "history_backup" if path.name in history_names else "restart"
            sequence = self._candidate_sequence_number(path.name)
            step = sequence * history_interval if kind == "history_backup" and sequence is not None and history_interval else None
            label = path.name
            if step is not None:
                label = f"{path.name} (backup step {step})"
            elif kind == "main_restart":
                label = f"{path.name} (latest main restart)"
            elif sequence is not None:
                label = f"{path.name} (backup #{sequence})"
            index[path.name] = {
                "name": path.name,
                "kind": kind,
                "step": step,
                "sequence": sequence,
                "label": label,
            }
        return index

    def _restart_candidate_for_step(
        self,
        *,
        requested_step: int,
        restart_point_index: Mapping[str, Mapping[str, Any]],
        restart_candidate_paths: Mapping[str, Path],
    ) -> Path | None:
        if requested_step <= 0:
            return None
        for name, payload in restart_point_index.items():
            if str(payload.get("kind") or "") != "history_backup":
                continue
            if self._safe_int(payload.get("step")) == requested_step:
                return restart_candidate_paths.get(name)
        return None

    def _candidate_sequence_number(self, file_name: str) -> int | None:
        match = re.search(r"(\d+)(?:\.[^.]+)?$", file_name)
        if match is None:
            return None
        return self._safe_int(match.group(1))

    def _safe_int(self, value: Any) -> int | None:
        try:
            parsed = int(str(value).strip())
        except (TypeError, ValueError):
            return None
        return parsed

    def _evaluate_file_roles(
        self,
        task_id: str,
        *,
        root: Path,
        context: Mapping[str, Any],
    ) -> dict[str, dict[str, Any]]:
        task_spec = self.repository.get_task_spec(task_id)
        roles = task_spec.file_roles
        return {
            "startup_files": self._role_availability(root, roles.startup_files, context),
            "continuity_files": self._role_availability(root, roles.continuity_files, context),
            "analysis_files": self._role_availability(root, roles.analysis_files, context),
            "diagnostic_files": self._role_availability(root, roles.diagnostic_files, context),
        }

    def _role_availability(
        self,
        root: Path,
        role: TaskFileRoleSpec,
        context: Mapping[str, Any],
    ) -> dict[str, Any]:
        required_found = self._resolve_patterns(root, role.required, context)
        preferred_found = self._resolve_patterns(root, role.preferred, context)
        required_flat = [item for values in required_found.values() for item in values]
        preferred_flat = [item for values in preferred_found.values() for item in values]
        return {
            "required": list(role.required),
            "preferred": list(role.preferred),
            "available_required": required_found,
            "available_preferred": preferred_found,
            "missing_required": [pattern for pattern in role.required if not required_found.get(pattern)],
            "missing_preferred": [pattern for pattern in role.preferred if not preferred_found.get(pattern)],
            "required_ready": len(required_flat) == len(role.required),
            "preferred_ready": len(preferred_flat) == len(role.preferred),
        }

    def _resolve_patterns(
        self,
        root: Path,
        patterns: list[str],
        context: Mapping[str, Any],
    ) -> dict[str, list[str]]:
        resolved: dict[str, list[str]] = {}
        for pattern in patterns:
            rendered = render_pack_string(pattern, dict(context))
            matches: list[str] = []
            if any(token in rendered for token in "*?["):
                matches = sorted(path.name for path in root.glob(rendered) if path.is_file())
            else:
                direct = root / rendered
                if direct.is_file():
                    matches = [direct.name]
            if matches:
                resolved[pattern] = matches
        return resolved

    def _stitch_capability_for_plan(
        self,
        *,
        startup_capability: str,
        resume_level: str,
        continuity: dict[str, Any],
    ) -> str:
        if resume_level == "rerun_only":
            return "no_stitch"
        if not bool(continuity.get("required")):
            return "warm_stitch" if startup_capability == "resume_warm" else "no_stitch"
        required_ready = bool(continuity.get("required_ready"))
        if startup_capability == "resume_exact" and required_ready:
            return "strict_stitch"
        if startup_capability in {"resume_exact", "resume_warm"} and (
            required_ready or bool(continuity.get("available_required"))
        ):
            return "warm_stitch"
        return "no_stitch"

    def _completeness_capability(self, availability: dict[str, Any]) -> str:
        required = list(availability.get("required") or [])
        if not required:
            return "complete"
        if bool(availability.get("required_ready")):
            return "complete"
        if bool(availability.get("available_required")):
            return "partial"
        return "unavailable"
