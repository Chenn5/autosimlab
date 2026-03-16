from __future__ import annotations

import json
import shlex
import shutil
import subprocess
from dataclasses import asdict
from pathlib import Path
from typing import Sequence

from .models import CommandResult


APP_SUPPORT_ROOT = Path.home() / "Library" / "Application Support"
CURRENT_APP_SLUG = "autosimlab"
LEGACY_APP_SLUG = "netbroker"


class CommandRunner:
    def run(
        self,
        args: Sequence[str],
        *,
        check: bool = False,
        input_text: str | None = None,
        timeout: float | None = None,
    ) -> CommandResult:
        completed = subprocess.run(
            list(args),
            input=input_text,
            text=True,
            capture_output=True,
            check=False,
            timeout=timeout,
        )
        result = CommandResult(
            returncode=completed.returncode,
            stdout=completed.stdout,
            stderr=completed.stderr,
        )
        if check and result.returncode != 0:
            rendered = shlex.join(args)
            raise RuntimeError(
                f"Command failed ({result.returncode}): {rendered}\n{result.stderr.strip()}"
            )
        return result

    def run_shell_text(self, command: str, *, check: bool = False) -> CommandResult:
        return self.run(["/bin/zsh", "-lc", command], check=check)


def ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def migrated_app_support_file(name: str, *, current_slug: str = CURRENT_APP_SLUG, legacy_slug: str = LEGACY_APP_SLUG) -> Path:
    current_path = APP_SUPPORT_ROOT / current_slug / name
    legacy_path = APP_SUPPORT_ROOT / legacy_slug / name
    if current_path.exists():
        return current_path
    if legacy_path.exists():
        ensure_parent(current_path)
        shutil.copy2(legacy_path, current_path)
    return current_path


def dumps_pretty(payload: object) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False, default=_json_default)


def _json_default(value: object) -> object:
    if isinstance(value, Path):
        return str(value)
    if hasattr(value, "__dataclass_fields__"):
        return asdict(value)
    raise TypeError(f"Object of type {type(value)!r} is not JSON serializable")
