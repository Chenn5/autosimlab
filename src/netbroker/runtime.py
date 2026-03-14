from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .system import ensure_parent


DEFAULT_STATE_PATH = Path.home() / "Library" / "Application Support" / "netbroker" / "state.json"


class StateStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or DEFAULT_STATE_PATH

    def load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {}
        with self.path.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def save(self, payload: dict[str, Any]) -> None:
        ensure_parent(self.path)
        with self.path.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
