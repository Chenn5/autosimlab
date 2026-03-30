from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path
from typing import Any

from .system import ensure_parent, migrated_app_support_file


DEFAULT_STATE_PATH = migrated_app_support_file("state.json")


def default_state_path() -> Path:
    if os.environ.get("AUTOSIMLAB_DATA_ROOT") or os.environ.get("AUTOSIMLAB_APP_SUPPORT_ROOT"):
        return migrated_app_support_file("state.json")
    return DEFAULT_STATE_PATH


class StateStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or default_state_path()
        self._lock = threading.Lock()

    def load(self) -> dict[str, Any]:
        with self._lock:
            if not self.path.exists():
                return {}
            try:
                with self.path.open("r", encoding="utf-8") as handle:
                    return json.load(handle)
            except json.JSONDecodeError as exc:
                backup = self._quarantine_corrupt_file()
                detail = f"[autosimlab] Corrupt state file detected at {self.path}"
                if backup is not None:
                    detail += f"; moved to {backup}"
                print(detail, file=sys.stderr)
                traceback.print_exception(type(exc), exc, exc.__traceback__, file=sys.stderr)
                sys.stderr.flush()
                return {}

    def save(self, payload: dict[str, Any]) -> None:
        ensure_parent(self.path)
        with self._lock:
            tmp_handle = tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                dir=self.path.parent,
                prefix=f".{self.path.name}.",
                suffix=".tmp",
                delete=False,
            )
            tmp_path = Path(tmp_handle.name)
            try:
                with tmp_handle as handle:
                    json.dump(payload, handle, indent=2, ensure_ascii=False)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(tmp_path, self.path)
            finally:
                if tmp_path.exists():
                    tmp_path.unlink(missing_ok=True)

    def _quarantine_corrupt_file(self) -> Path | None:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        backup = self.path.with_name(f"{self.path.name}.corrupt-{stamp}")
        counter = 1
        while backup.exists():
            backup = self.path.with_name(f"{self.path.name}.corrupt-{stamp}-{counter}")
            counter += 1
        try:
            os.replace(self.path, backup)
            return backup
        except FileNotFoundError:
            return None
