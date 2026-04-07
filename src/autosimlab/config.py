from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

from .models import AppConfig, MonitoringProfile, Probe, Profile, Target, TargetAccount, normalize_task_profiles
from . import system


PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROJECT_CONFIG_ROOT = PROJECT_ROOT / "config" / "net"
DEFAULT_PROFILES_PATH = PROJECT_CONFIG_ROOT / "profiles.yaml"
DEFAULT_TARGETS_PATH = PROJECT_CONFIG_ROOT / "targets.yaml"
DEFAULT_MONITORING_PATH = PROJECT_CONFIG_ROOT / "monitoring.yaml"
RELOCATABLE_PROFILE_PATH_KEYS = frozenset({"compose_project_dir", "compose_file", "compose_env_file"})
RELOCATABLE_HOME_DIRS = frozenset({"easyconnect-docker", "hillstone-docker"})


def explicit_config_root() -> Path | None:
    value = os.environ.get("AUTOSIMLAB_CONFIG_ROOT", "").strip()
    if not value:
        return None
    return Path(value).expanduser()


def app_support_config_root() -> Path:
    explicit_root = explicit_config_root()
    if explicit_root is not None:
        return explicit_root
    return system.app_data_root() / "config" / "net"


def default_profiles_path() -> Path:
    local_path = app_support_config_root() / "profiles.yaml"
    return local_path if local_path.exists() else DEFAULT_PROFILES_PATH


def default_targets_path() -> Path:
    local_path = app_support_config_root() / "targets.yaml"
    return local_path if local_path.exists() else DEFAULT_TARGETS_PATH


def default_monitoring_path() -> Path:
    local_path = app_support_config_root() / "monitoring.yaml"
    return local_path if local_path.exists() else DEFAULT_MONITORING_PATH


def _expand_value(value: Any, *, preserve_keys: set[str] | None = None) -> Any:
    if isinstance(value, str):
        return os.path.expandvars(os.path.expanduser(value))
    if isinstance(value, list):
        return [_expand_value(item, preserve_keys=preserve_keys) for item in value]
    if isinstance(value, dict):
        expanded: dict[str, Any] = {}
        for key, item in value.items():
            if preserve_keys and key in preserve_keys and isinstance(item, str):
                expanded[key] = item
            else:
                expanded[key] = _expand_value(item, preserve_keys=preserve_keys)
        return expanded
    return value


def _load_yaml(path: Path, *, preserve_keys: set[str] | None = None) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Missing config file: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    return _expand_value(data, preserve_keys=preserve_keys)


def _remap_machine_local_profile_path(value: Any, *, prefer_tilde: bool = False) -> Any:
    if not isinstance(value, str):
        return value
    path = Path(value)
    current_home = Path.home()

    try:
        relative_to_current_home = path.relative_to(current_home)
    except ValueError:
        relative_to_current_home = None
    if relative_to_current_home is not None and relative_to_current_home.parts:
        home_local_dir = relative_to_current_home.parts[0]
        if home_local_dir in RELOCATABLE_HOME_DIRS:
            relocated = Path("~") / relative_to_current_home if prefer_tilde else current_home / relative_to_current_home
            return str(relocated)

    parts = path.parts
    if len(parts) < 4 or parts[0] != "/" or parts[1] != "Users":
        return value
    home_local_dir = parts[3]
    if home_local_dir not in RELOCATABLE_HOME_DIRS:
        return value
    relocated = Path("~") / home_local_dir if prefer_tilde else current_home / home_local_dir
    if len(parts) > 4:
        relocated = relocated / Path(*parts[4:])
    return str(relocated)


def remap_machine_local_profile_paths(raw: dict[str, Any], *, prefer_tilde: bool = False) -> dict[str, Any]:
    remapped = dict(raw)
    for key in RELOCATABLE_PROFILE_PATH_KEYS:
        if key in remapped:
            remapped[key] = _remap_machine_local_profile_path(remapped[key], prefer_tilde=prefer_tilde)
    return remapped


def remap_machine_local_config_payload(payload: dict[str, Any], *, prefer_tilde: bool = False) -> dict[str, Any]:
    remapped = dict(payload)
    profiles = payload.get("profiles")
    if not isinstance(profiles, dict):
        return remapped
    remapped_profiles: dict[str, Any] = {}
    for name, raw in profiles.items():
        if isinstance(raw, dict):
            remapped_profiles[name] = remap_machine_local_profile_paths(raw, prefer_tilde=prefer_tilde)
        else:
            remapped_profiles[name] = raw
    remapped["profiles"] = remapped_profiles
    return remapped


def rewrite_machine_local_config_file(path: Path, *, prefer_tilde: bool = False) -> bool:
    payload = _load_yaml(path)
    remapped = remap_machine_local_config_payload(payload, prefer_tilde=prefer_tilde)
    if remapped == payload:
        return False
    path.write_text(yaml.safe_dump(remapped, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return True


def _parse_probes(raw: list[dict[str, Any]] | None) -> list[Probe]:
    probes = []
    for item in raw or []:
        probes.append(
            Probe(
                host=item["host"],
                port=int(item.get("port", 443)),
                timeout=float(item.get("timeout", 3.0)),
                kind=str(item.get("kind", "tcp")),
            )
        )
    return probes


def load_config(
    profiles_path: Path | None = None,
    targets_path: Path | None = None,
    monitoring_path: Path | None = None,
) -> AppConfig:
    profiles_yaml = remap_machine_local_config_payload(_load_yaml(profiles_path or default_profiles_path()))
    targets_yaml = _load_yaml(targets_path or default_targets_path(), preserve_keys={"submit_root"})
    monitoring_yaml = _load_yaml(monitoring_path or default_monitoring_path())

    profiles: dict[str, Profile] = {}
    for name, raw in profiles_yaml.get("profiles", {}).items():
        profile = Profile(
            name=name,
            kind=raw["kind"],
            backend=raw["backend"],
            app_name=raw.get("app_name"),
            app_path=Path(raw["app_path"]) if raw.get("app_path") else None,
            docker_bin=Path(raw["docker_bin"]) if raw.get("docker_bin") else None,
            compose_file=Path(raw["compose_file"]) if raw.get("compose_file") else None,
            compose_env_file=Path(raw["compose_env_file"]) if raw.get("compose_env_file") else None,
            compose_project_dir=Path(raw["compose_project_dir"]) if raw.get("compose_project_dir") else None,
            compose_service=raw.get("compose_service"),
            allow_isolation=bool(raw.get("allow_isolation", False)),
            process_names=list(raw.get("process_names", [])),
            portal_domains=list(raw.get("portal_domains", [])),
            database_domains=list(raw.get("database_domains", [])),
            sso_domains=list(raw.get("sso_domains", [])),
            download_domains=list(raw.get("download_domains", [])),
            resource_domains=list(raw.get("resource_domains", [])),
            resource_ips=list(raw.get("resource_ips", [])),
            resource_cidrs=list(raw.get("resource_cidrs", [])),
            keychain_service=raw.get("keychain_service"),
            keychain_account=raw.get("keychain_account"),
            connect=dict(raw.get("connect", {})),
            probes=_parse_probes(raw.get("probes")),
            test_host=raw.get("test_host"),
            test_port=int(raw["test_port"]) if raw.get("test_port") else None,
        )
        profiles[name] = profile

    targets: dict[str, Target] = {}
    for name, raw in targets_yaml.get("targets", {}).items():
        accounts = {
            account_name: TargetAccount(name=account_name, username=payload["username"])
            for account_name, payload in raw.get("accounts", {}).items()
        }
        target = Target(
            name=name,
            kind=raw["kind"],
            vpn_profile=raw["vpn_profile"],
            scheduler=raw.get("scheduler"),
            submit_root=raw.get("submit_root"),
            description=raw.get("description"),
            ssh_alias=raw.get("ssh_alias"),
            login_host=raw.get("login_host"),
            login_port=int(raw["login_port"]) if raw.get("login_port") else None,
            resource_domains=list(raw.get("resource_domains", [])),
            resource_ips=list(raw.get("resource_ips", [])),
            resource_cidrs=list(raw.get("resource_cidrs", [])),
            accounts=accounts,
            submit_command=raw.get("submit_command"),
            sync_command=raw.get("sync_command"),
            test_host=raw.get("test_host"),
            test_port=int(raw["test_port"]) if raw.get("test_port") else None,
            task_profiles=normalize_task_profiles(raw.get("task_profiles")),
        )
        targets[name] = target

    monitoring_profiles: dict[str, MonitoringProfile] = {}
    for name, raw in monitoring_yaml.get("profiles", {}).items():
        monitoring_profiles[name] = MonitoringProfile(
            name=name,
            polling=dict(raw.get("polling", {})),
            progress=dict(raw.get("progress", {})),
            physics=dict(raw.get("physics", {})),
            cost=dict(raw.get("cost", {})),
            fatal_patterns=[str(item) for item in raw.get("fatal_patterns", [])],
        )

    return AppConfig(profiles=profiles, targets=targets, monitoring_profiles=monitoring_profiles)
