from __future__ import annotations

from pathlib import Path

from .errors import SpecValidationIssue
from .errors import TaskSpecNotFoundError
from .models import Cp2kPack, TaskCatalogEntry, TaskSpec
from .pack import collect_pack_validation_issues, load_cp2k_pack


class Cp2kTaskRepository:
    def __init__(self, pack_root: str | Path | None = None, *, validate: bool = True) -> None:
        self._pack = load_cp2k_pack(pack_root, validate=validate)

    @property
    def pack(self) -> Cp2kPack:
        return self._pack

    @property
    def root(self) -> Path:
        return self._pack.root

    def list_tasks(self) -> list[str]:
        return self._pack.list_task_ids()

    def get_task_spec(self, task_id: str) -> TaskSpec:
        try:
            return self._pack.task_specs[task_id]
        except KeyError as exc:
            raise TaskSpecNotFoundError(task_id) from exc

    def get_catalog_entry(self, task_id: str) -> TaskCatalogEntry:
        try:
            return self._pack.task_catalog[task_id]
        except KeyError as exc:
            raise TaskSpecNotFoundError(task_id) from exc

    def get_template_path(self, task_id: str) -> Path:
        spec = self.get_task_spec(task_id)
        return self.root / spec.template

    def validate_pack(self) -> list[SpecValidationIssue]:
        return collect_pack_validation_issues(self.root)
