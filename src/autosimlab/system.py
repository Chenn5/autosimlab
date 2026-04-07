from __future__ import annotations

import json
import math
import os
import shlex
import shutil
import subprocess
from dataclasses import asdict
from pathlib import Path
from typing import Any, Sequence

from .models import CommandResult


DEFAULT_APP_SUPPORT_ROOT = Path.home() / "Library" / "Application Support"
APP_SUPPORT_ROOT = DEFAULT_APP_SUPPORT_ROOT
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


def app_support_root() -> Path:
    explicit_root = os.environ.get("AUTOSIMLAB_APP_SUPPORT_ROOT")
    if explicit_root:
        return Path(explicit_root).expanduser()
    return APP_SUPPORT_ROOT


def app_data_root(*, current_slug: str = CURRENT_APP_SLUG) -> Path:
    explicit_root = os.environ.get("AUTOSIMLAB_DATA_ROOT")
    if explicit_root:
        return Path(explicit_root).expanduser()
    return app_support_root() / current_slug


def migrated_app_support_file(name: str, *, current_slug: str = CURRENT_APP_SLUG, legacy_slug: str = LEGACY_APP_SLUG) -> Path:
    current_path = app_data_root(current_slug=current_slug) / name
    if current_path.exists():
        return current_path
    if os.environ.get("AUTOSIMLAB_DATA_ROOT"):
        return current_path
    legacy_path = app_support_root() / legacy_slug / name
    if legacy_path.exists():
        ensure_parent(current_path)
        shutil.copy2(legacy_path, current_path)
    return current_path


def remap_persisted_app_data_path(
    value: str,
    *,
    current_slug: str = CURRENT_APP_SLUG,
    legacy_slug: str = LEGACY_APP_SLUG,
) -> str:
    current_root = app_data_root(current_slug=current_slug)
    markers = (
        f"/Library/Application Support/{current_slug}",
        f"/Library/Application Support/{legacy_slug}",
    )
    for marker in markers:
        index = value.find(marker)
        if index < 0:
            continue
        suffix = value[index + len(marker):].lstrip("/")
        return str(current_root / suffix) if suffix else str(current_root)
    return value


def remap_persisted_app_data_payload(
    value: object,
    *,
    current_slug: str = CURRENT_APP_SLUG,
    legacy_slug: str = LEGACY_APP_SLUG,
) -> object:
    if isinstance(value, str):
        return remap_persisted_app_data_path(value, current_slug=current_slug, legacy_slug=legacy_slug)
    if isinstance(value, dict):
        return {
            key: remap_persisted_app_data_payload(item, current_slug=current_slug, legacy_slug=legacy_slug)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [remap_persisted_app_data_payload(item, current_slug=current_slug, legacy_slug=legacy_slug) for item in value]
    return value


def remap_machine_local_text(
    text: str,
    *,
    source_home: str | Path | None = None,
    prefer_tilde: bool = False,
) -> str:
    current_home_path = str(Path.home())
    home_candidates: list[str] = []
    if source_home is not None:
        source_home_path = str(Path(source_home).expanduser())
        home_candidates.append(source_home_path)
    if current_home_path not in home_candidates:
        home_candidates.append(current_home_path)

    updated = text
    replacement = "~/" if prefer_tilde else f"{current_home_path}/"
    for home_path in home_candidates:
        updated = updated.replace(f"{home_path}/", replacement)
        if updated == home_path:
            return "~" if prefer_tilde else current_home_path
    return updated


def rewrite_machine_local_text_file(
    path: Path,
    *,
    source_home: str | Path | None = None,
    prefer_tilde: bool = False,
) -> bool:
    original = path.read_text(encoding="utf-8")
    updated = remap_machine_local_text(original, source_home=source_home, prefer_tilde=prefer_tilde)
    if updated == original:
        return False
    path.write_text(updated, encoding="utf-8")
    return True


def dumps_pretty(payload: object) -> str:
    return json.dumps(json_safe_payload(payload), indent=2, ensure_ascii=False, allow_nan=False)


def dumps_json(
    payload: object,
    *,
    pretty: bool = False,
    sort_keys: bool = False,
    separators: tuple[str, str] | None = None,
) -> str:
    kwargs: dict[str, Any] = {
        "ensure_ascii": False,
        "allow_nan": False,
        "sort_keys": sort_keys,
    }
    if pretty:
        kwargs["indent"] = 2
    if separators is not None:
        kwargs["separators"] = separators
    return json.dumps(json_safe_payload(payload), **kwargs)


def json_safe_payload(value: object) -> object:
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, Path):
        return str(value)
    if hasattr(value, "__dataclass_fields__"):
        return json_safe_payload(asdict(value))
    if isinstance(value, dict):
        return {str(key): json_safe_payload(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [json_safe_payload(item) for item in value]
    return value


def _json_default(value: object) -> object:
    if isinstance(value, Path):
        return str(value)
    if hasattr(value, "__dataclass_fields__"):
        return asdict(value)
    raise TypeError(f"Object of type {type(value)!r} is not JSON serializable")
