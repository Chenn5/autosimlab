from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SpecValidationIssue:
    code: str
    message: str
    location: str
    source_path: str | None = None
    task_id: str | None = None

    def display_location(self) -> str:
        if self.source_path:
            return f"{self.source_path}:{self.location}"
        return self.location


class Cp2kPackError(RuntimeError):
    """Base error for CP2K task-pack operations."""


class TaskSpecNotFoundError(Cp2kPackError):
    def __init__(self, task_id: str) -> None:
        self.task_id = task_id
        super().__init__(f"Unknown CP2K task_id {task_id!r}")


class Cp2kPackValidationError(Cp2kPackError):
    def __init__(self, issues: list[SpecValidationIssue]) -> None:
        self.issues = issues
        preview = "; ".join(
            f"{item.display_location()} [{item.code}] {item.message}"
            for item in issues[:5]
        )
        more = "" if len(issues) <= 5 else f" ... (+{len(issues) - 5} more)"
        super().__init__(f"CP2K pack validation failed: {preview}{more}")


class RenderContextError(Cp2kPackError):
    def __init__(
        self,
        task_id: str,
        *,
        missing_required_params: list[str] | None = None,
        missing_placeholders: list[str] | None = None,
    ) -> None:
        self.task_id = task_id
        self.missing_required_params = list(missing_required_params or [])
        self.missing_placeholders = list(missing_placeholders or [])
        problems: list[str] = []
        if self.missing_required_params:
            problems.append(
                "missing required_human_confirmation fields: "
                + ", ".join(self.missing_required_params)
            )
        if self.missing_placeholders:
            problems.append("missing template placeholders: " + ", ".join(self.missing_placeholders))
        detail = "; ".join(problems) if problems else "invalid render context"
        super().__init__(f"Could not render {task_id!r}: {detail}")
