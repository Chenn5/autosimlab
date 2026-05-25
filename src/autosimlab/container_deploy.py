from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Any
from urllib.error import URLError
from urllib.request import urlopen

import yaml

from .config import app_support_config_root, load_config
from .models import AppConfig, Target
from .sshconfig import resolve_ssh_alias
from .system import CommandRunner, app_data_root
from .vpn import build_backend


REPO_ROOT = Path(__file__).resolve().parents[2]
RUNTIME_ROOT = REPO_ROOT / "runtime"
CONTAINER_CONFIG_ROOT = RUNTIME_ROOT / "container-config" / "net"
CONTAINER_SSH_CONFIG_PATH = RUNTIME_ROOT / "container-ssh" / "config"
CONTAINER_ROUTER_CONFIG_PATH = RUNTIME_ROOT / "container-router" / "sing-box.json"
CONTAINER_DATA_ROOT = RUNTIME_ROOT / "container-data"
CONTAINER_SSH_SOURCE_DIR = Path("/home/autosimlab/.ssh-host")
DEFAULT_DASHBOARD_PORT = 8878
DEFAULT_BASE_IMAGE = "ghcr.io/astral-sh/uv:python3.12-trixie-slim"
FALLBACK_BASE_IMAGES = ("python:3.12-slim-bookworm",)
DEFAULT_MANIFEST_INSPECT_TIMEOUT_SECONDS = 30.0
DEFAULT_IDLE_TIMEOUT_SECONDS = 600.0
SESSION_WATCHER_PID_PATH = RUNTIME_ROOT / "container-session-watcher.pid"
SESSION_WATCHER_LOG_PATH = RUNTIME_ROOT / "container-session-watcher.log"
SUPPORTED_PROXY_PROFILES = frozenset({"easyconnect", "hillstone"})


@dataclass
class GeneratedDeploymentAssets:
    config_root: Path
    ssh_config_path: Path
    router_config_path: Path
    switched_targets: list[str]
    router_rule_count: int


def repo_root() -> Path:
    return REPO_ROOT


def _script_path(relative_path: str) -> Path:
    return REPO_ROOT / relative_path


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Missing config file: {path}")
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def _dump_yaml(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(payload, sort_keys=False, allow_unicode=True), encoding="utf-8")


def _rewrite_container_ssh_path(value: str) -> str:
    expanded = Path(os.path.expanduser(value))
    home_ssh_dir = (Path.home() / ".ssh").resolve()

    if value.startswith("~/.ssh/"):
        return str(CONTAINER_SSH_SOURCE_DIR / value[len("~/.ssh/"):])
    if value == "~/.ssh":
        return str(CONTAINER_SSH_SOURCE_DIR)

    try:
        resolved = expanded.resolve()
    except OSError:
        resolved = expanded

    try:
        relative = resolved.relative_to(home_ssh_dir)
    except ValueError:
        return value
    return str(CONTAINER_SSH_SOURCE_DIR / relative)


def sanitize_ssh_config(text: str) -> str:
    blocked_directives = ("usekeychain", "proxycommand", "proxyjump", "proxyusefdpass")
    filtered: list[str] = []
    host_block_has_known_hosts = False
    in_host_block = False

    def flush_host_block() -> None:
        nonlocal host_block_has_known_hosts, in_host_block
        if in_host_block and not host_block_has_known_hosts:
            filtered.append(f"    UserKnownHostsFile {CONTAINER_SSH_SOURCE_DIR / 'known_hosts'}")
        host_block_has_known_hosts = False
        in_host_block = False

    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped and not stripped.startswith("#"):
            parts = stripped.split(None, 1)
            directive = parts[0].lower()
            if directive == "host":
                flush_host_block()
                filtered.append(line)
                in_host_block = True
                continue
            if directive in blocked_directives:
                continue
            if directive in {"identityfile", "userknownhostsfile", "globalknownhostsfile"} and len(parts) > 1:
                indent = line[: len(line) - len(stripped)]
                rendered = _rewrite_container_ssh_path(parts[1].strip())
                filtered.append(f"{indent}{parts[0]} {rendered}")
                if directive == "userknownhostsfile":
                    host_block_has_known_hosts = True
                continue
        filtered.append(line)
    flush_host_block()
    return ("\n".join(filtered)).rstrip() + "\n"


def _default_alias_resolver(alias: str) -> tuple[str | None, str | None, int | None]:
    resolution = resolve_ssh_alias(CommandRunner(), alias)
    return resolution.hostname, resolution.user, resolution.port


def _ip_or_cidr(value: str) -> str:
    if ":" in value:
        return f"{value}/128"
    return f"{value}/32"


def _is_ip_literal(value: str) -> bool:
    import ipaddress

    try:
        ipaddress.ip_address(value)
    except ValueError:
        return False
    return True


def _rule_entries_for_target(
    target: dict[str, Any],
    *,
    resolved_login_host: str | None,
) -> tuple[list[str], list[str]]:
    domains: list[str] = []
    cidrs: list[str] = []

    def add_host(value: str | None) -> None:
        if not value:
            return
        if _is_ip_literal(value):
            cidr = _ip_or_cidr(value)
            if cidr not in cidrs:
                cidrs.append(cidr)
            return
        if value not in domains:
            domains.append(value)

    add_host(resolved_login_host)
    add_host(target.get("login_host"))
    for value in target.get("resource_ips", []) or []:
        add_host(str(value))
    for value in target.get("resource_domains", []) or []:
        add_host(str(value))
    for value in target.get("resource_cidrs", []) or []:
        rendered = str(value)
        if rendered not in cidrs:
            cidrs.append(rendered)
    return domains, cidrs


def _build_router_rules(
    targets_payload: dict[str, Any],
    *,
    alias_resolver: Callable[[str], tuple[str | None, str | None, int | None]],
) -> list[dict[str, Any]]:
    grouped: dict[str, dict[str, list[str]]] = {
        "easyconnect": {"domains": [], "cidrs": []},
        "hillstone": {"domains": [], "cidrs": []},
    }
    for target in (targets_payload.get("targets") or {}).values():
        if not isinstance(target, dict):
            continue
        profile_name = str(target.get("vpn_profile") or "").strip()
        if profile_name not in SUPPORTED_PROXY_PROFILES:
            continue
        resolved_login_host = None
        ssh_alias = str(target.get("ssh_alias") or "").strip()
        if ssh_alias:
            resolved_login_host, _user, _port = alias_resolver(ssh_alias)
        domains, cidrs = _rule_entries_for_target(target, resolved_login_host=resolved_login_host)
        for domain in domains:
            if domain not in grouped[profile_name]["domains"]:
                grouped[profile_name]["domains"].append(domain)
        for cidr in cidrs:
            if cidr not in grouped[profile_name]["cidrs"]:
                grouped[profile_name]["cidrs"].append(cidr)

    rules: list[dict[str, Any]] = []
    for outbound in ("easyconnect", "hillstone"):
        domains = grouped[outbound]["domains"]
        cidrs = grouped[outbound]["cidrs"]
        if domains:
            rules.append({"domain": domains, "outbound": outbound})
        if cidrs:
            rules.append({"ip_cidr": cidrs, "outbound": outbound})
    return rules


def _router_config_payload(rules: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "log": {"level": "info"},
        "inbounds": [
            {
                "type": "socks",
                "tag": "autosimlab-in",
                "listen": "0.0.0.0",
                "listen_port": 1080,
            }
        ],
        "outbounds": [
            {"type": "direct", "tag": "direct"},
            {"type": "socks", "tag": "easyconnect", "server": "host.docker.internal", "server_port": 1080},
            {"type": "socks", "tag": "hillstone", "server": "host.docker.internal", "server_port": 1081},
            {"type": "block", "tag": "block"},
        ],
        "route": {
            "final": "direct",
            "rules": rules,
        },
    }


def prepare_container_assets(
    *,
    source_config_root: Path | None = None,
    source_ssh_config: Path | None = None,
    alias_resolver: Callable[[str], tuple[str | None, str | None, int | None]] | None = None,
) -> GeneratedDeploymentAssets:
    config_root = (source_config_root or app_support_config_root()).expanduser().resolve()
    ssh_config_path = (source_ssh_config or (Path.home() / ".ssh" / "config")).expanduser().resolve()
    resolver = alias_resolver or _default_alias_resolver

    profiles_payload = _load_yaml(config_root / "profiles.yaml")
    targets_payload = _load_yaml(config_root / "targets.yaml")
    monitoring_payload = _load_yaml(config_root / "monitoring.yaml")

    router_rules = _build_router_rules(targets_payload, alias_resolver=resolver)

    profiles = profiles_payload.setdefault("profiles", {})
    portal_domains: list[str] = []
    for name in ("easyconnect", "hillstone"):
        current = profiles.get(name) or {}
        for domain in current.get("portal_domains", []) or []:
            rendered = str(domain)
            if rendered not in portal_domains:
                portal_domains.append(rendered)
    profiles["router_proxy"] = {
        "kind": "vpn",
        "backend": "router_proxy",
        "allow_isolation": True,
        "process_names": [],
        "portal_domains": portal_domains,
        "resource_ips": [],
        "resource_cidrs": [],
        "keychain_service": None,
        "keychain_account": None,
        "connect": {
            "socks_proxy_host": "autosimlab-router",
            "socks_proxy_port": 1080,
        },
    }

    switched_targets: list[str] = []
    for name, target in (targets_payload.get("targets") or {}).items():
        if not isinstance(target, dict):
            continue
        if str(target.get("kind") or "").strip() != "hpc":
            continue
        current_profile = str(target.get("vpn_profile") or "").strip()
        if current_profile not in SUPPORTED_PROXY_PROFILES:
            continue
        target["vpn_profile"] = "router_proxy"
        switched_targets.append(str(name))

    _dump_yaml(CONTAINER_CONFIG_ROOT / "profiles.yaml", profiles_payload)
    _dump_yaml(CONTAINER_CONFIG_ROOT / "targets.yaml", targets_payload)
    _dump_yaml(CONTAINER_CONFIG_ROOT / "monitoring.yaml", monitoring_payload)

    mirrored_config_root = CONTAINER_DATA_ROOT / "config" / "net"
    _dump_yaml(mirrored_config_root / "profiles.yaml", profiles_payload)
    _dump_yaml(mirrored_config_root / "targets.yaml", targets_payload)
    _dump_yaml(mirrored_config_root / "monitoring.yaml", monitoring_payload)

    CONTAINER_SSH_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONTAINER_SSH_CONFIG_PATH.write_text(sanitize_ssh_config(ssh_config_path.read_text(encoding="utf-8")), encoding="utf-8")

    CONTAINER_ROUTER_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONTAINER_ROUTER_CONFIG_PATH.write_text(
        json.dumps(_router_config_payload(router_rules), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    (CONTAINER_DATA_ROOT / "config").mkdir(parents=True, exist_ok=True)

    return GeneratedDeploymentAssets(
        config_root=CONTAINER_CONFIG_ROOT,
        ssh_config_path=CONTAINER_SSH_CONFIG_PATH,
        router_config_path=CONTAINER_ROUTER_CONFIG_PATH,
        switched_targets=sorted(switched_targets),
        router_rule_count=len(router_rules),
    )


def _compose_env(*, dashboard_port: int, base_image: str | None = None) -> dict[str, str]:
    env = dict(os.environ)
    env["AUTOSIMLAB_CONTAINER_CONFIG_DIR"] = str(CONTAINER_CONFIG_ROOT.resolve())
    env["AUTOSIMLAB_CONFIG_ROOT"] = "/etc/autosimlab-config/net"
    env["AUTOSIMLAB_CONTAINER_SSH_CONFIG"] = str(CONTAINER_SSH_CONFIG_PATH.resolve())
    env["AUTOSIMLAB_ROUTER_CONFIG"] = str(CONTAINER_ROUTER_CONFIG_PATH.resolve())
    env["AUTOSIMLAB_HOST_DATA_ROOT"] = str(app_data_root().expanduser().resolve())
    env["AUTOSIMLAB_DASHBOARD_PORT"] = str(dashboard_port)
    env["AUTOSIMLAB_CONTAINER_IDLE_TIMEOUT"] = env.get(
        "AUTOSIMLAB_CONTAINER_IDLE_TIMEOUT",
        str(int(DEFAULT_IDLE_TIMEOUT_SECONDS)),
    )
    env["AUTOSIMLAB_BASE_IMAGE"] = base_image or env.get("AUTOSIMLAB_BASE_IMAGE") or DEFAULT_BASE_IMAGE
    for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "all_proxy", "no_proxy"):
        if key in os.environ:
            env[key] = os.environ[key]
    if "AUTOSIMLAB_PIP_INDEX_URL" not in env and env.get("PIP_INDEX_URL"):
        env["AUTOSIMLAB_PIP_INDEX_URL"] = env["PIP_INDEX_URL"]
    if "AUTOSIMLAB_PIP_EXTRA_INDEX_URL" not in env and env.get("PIP_EXTRA_INDEX_URL"):
        env["AUTOSIMLAB_PIP_EXTRA_INDEX_URL"] = env["PIP_EXTRA_INDEX_URL"]
    if "AUTOSIMLAB_PIP_TRUSTED_HOST" not in env and env.get("PIP_TRUSTED_HOST"):
        env["AUTOSIMLAB_PIP_TRUSTED_HOST"] = env["PIP_TRUSTED_HOST"]
    env["AUTOSIMLAB_PIP_DEFAULT_TIMEOUT"] = str(
        env.get("AUTOSIMLAB_PIP_DEFAULT_TIMEOUT")
        or env.get("PIP_DEFAULT_TIMEOUT")
        or "180"
    )
    env["AUTOSIMLAB_PIP_RETRIES"] = str(
        env.get("AUTOSIMLAB_PIP_RETRIES")
        or env.get("PIP_RETRIES")
        or "10"
    )
    return env


def _run(cmd: list[str], *, env: dict[str, str] | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=REPO_ROOT, env=env, stdin=subprocess.DEVNULL, text=True, check=check)


def _manifest_inspect_timeout_seconds(env: dict[str, str] | None = None) -> float:
    raw_value = str((env or {}).get("AUTOSIMLAB_MANIFEST_INSPECT_TIMEOUT") or "").strip()
    if raw_value:
        try:
            timeout = float(raw_value)
        except ValueError:
            timeout = DEFAULT_MANIFEST_INSPECT_TIMEOUT_SECONDS
        else:
            if timeout > 0:
                return timeout
    return DEFAULT_MANIFEST_INSPECT_TIMEOUT_SECONDS


def _docker_image_available_locally(image: str, *, env: dict[str, str] | None = None) -> bool:
    result = subprocess.run(
        ["docker", "image", "inspect", image],
        cwd=REPO_ROOT,
        env=env,
        stdin=subprocess.DEVNULL,
        text=True,
        capture_output=True,
        check=False,
    )
    return result.returncode == 0


def _docker_manifest_available(
    image: str,
    *,
    env: dict[str, str] | None = None,
    attempts: int = 3,
    timeout_seconds: float | None = None,
) -> tuple[bool, str]:
    last_error = ""
    timeout = timeout_seconds if timeout_seconds is not None else _manifest_inspect_timeout_seconds(env)
    for attempt in range(1, attempts + 1):
        try:
            result = subprocess.run(
                ["docker", "manifest", "inspect", image],
                cwd=REPO_ROOT,
                env=env,
                stdin=subprocess.DEVNULL,
                text=True,
                capture_output=True,
                check=False,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            last_error = f"timed out after {timeout:g}s"
            if attempt < attempts:
                time.sleep(float(attempt))
            continue
        if result.returncode == 0:
            return True, ""
        last_error = (result.stderr or result.stdout or f"docker manifest inspect exited {result.returncode}").strip()
        if attempt < attempts:
            time.sleep(float(attempt))
    return False, last_error


def _resolve_build_base_image(*, requested_base_image: str | None, env: dict[str, str]) -> str:
    explicit_request = str(requested_base_image or "").strip()
    candidates = [explicit_request] if explicit_request else [DEFAULT_BASE_IMAGE, *FALLBACK_BASE_IMAGES]
    failures: list[str] = []
    timeout = _manifest_inspect_timeout_seconds(env)
    local_candidates = [image for image in candidates if _docker_image_available_locally(image, env=env)]
    if local_candidates:
        chosen = local_candidates[0]
        print(
            f"[autosimlab-container] Using locally available base image {chosen}.",
            flush=True,
        )
        return chosen
    for index, image in enumerate(candidates):
        print(
            f"[autosimlab-container] Checking container base image availability: {image} "
            f"(timeout {timeout:g}s, up to 3 attempts).",
            flush=True,
        )
        ok, reason = _docker_manifest_available(image, env=env, timeout_seconds=timeout)
        if ok:
            if not explicit_request and index > 0:
                print(
                    f"[autosimlab-container] Default base image {DEFAULT_BASE_IMAGE} is currently unavailable; "
                    f"falling back to {image}.",
                    flush=True,
                )
            return image
        failures.append(f"{image}: {reason or 'unavailable'}")
    if explicit_request:
        raise RuntimeError(
            "Could not reach the requested container base image "
            f"{explicit_request}. Try again, set HTTP_PROXY/HTTPS_PROXY/ALL_PROXY, or choose a different --base-image."
        )
    tried = "; ".join(failures)
    raise RuntimeError(
        "Could not reach any supported container base image. "
        f"Tried {tried}. Set HTTP_PROXY/HTTPS_PROXY/ALL_PROXY or pass --base-image <image>."
    )


def _safe_start_host_vpn_profiles() -> bool:
    try:
        actions = start_host_vpn_profiles()
    except Exception as exc:
        print(f"[autosimlab-container] Could not start host VPN profiles: {exc}", flush=True)
        return False
    for action in actions:
        print(action, flush=True)
    return True


def _safe_stop_host_vpn_profiles() -> bool:
    try:
        actions = stop_host_vpn_profiles()
    except Exception as exc:
        print(f"[autosimlab-container] Could not stop host VPN profiles: {exc}", flush=True)
        return False
    for action in actions:
        print(action, flush=True)
    return True


def managed_host_vpn_profiles(*, source_config_root: Path | None = None) -> list[str]:
    config_root = (source_config_root or app_support_config_root()).expanduser().resolve()
    profiles_payload = _load_yaml(config_root / "profiles.yaml").get("profiles", {})
    targets_payload = _load_yaml(config_root / "targets.yaml").get("targets", {})
    managed: list[str] = []
    for payload in targets_payload.values():
        if not isinstance(payload, dict):
            continue
        if str(payload.get("kind") or "").strip() != "hpc":
            continue
        profile_name = str(payload.get("vpn_profile") or "").strip()
        if profile_name in SUPPORTED_PROXY_PROFILES and profile_name in profiles_payload and profile_name not in managed:
            managed.append(profile_name)
    return managed


def _python_entry() -> str:
    return sys.executable


def _vpn_up_command(profile_name: str) -> list[str]:
    if profile_name == "easyconnect":
        return [
            _python_entry(),
            str(_script_path("skills/autosimlab-easyconnect/scripts/easyconnect_ctl.py")),
            "up",
            "--repo-root",
            str(REPO_ROOT),
        ]
    if profile_name == "hillstone":
        return [
            _python_entry(),
            str(_script_path("skills/autosimlab-hillstone/scripts/hillstone_ctl.py")),
            "up",
            "--repo-root",
            str(REPO_ROOT),
        ]
    raise ValueError(f"Unsupported managed VPN profile: {profile_name}")


def _vpn_down_command(profile_name: str) -> list[str]:
    return [_python_entry(), str(_script_path("scripts/autosimlab-net")), "down", profile_name]


def start_host_vpn_profiles(*, source_config_root: Path | None = None) -> list[str]:
    actions: list[str] = []
    for profile_name in managed_host_vpn_profiles(source_config_root=source_config_root):
        _run(_vpn_up_command(profile_name))
        actions.append(f"Started host VPN profile {profile_name}")
    return actions


def stop_host_vpn_profiles(*, source_config_root: Path | None = None) -> list[str]:
    actions: list[str] = []
    for profile_name in managed_host_vpn_profiles(source_config_root=source_config_root):
        _run(_vpn_down_command(profile_name), check=False)
        actions.append(f"Stopped host VPN profile {profile_name}")
    return actions


def host_vpn_profiles_running(*, source_config_root: Path | None = None) -> bool:
    config_root = (source_config_root or app_support_config_root()).expanduser().resolve()
    config = load_config(
        profiles_path=config_root / "profiles.yaml",
        targets_path=config_root / "targets.yaml",
        monitoring_path=config_root / "monitoring.yaml",
    )
    runner = CommandRunner()
    for profile_name in managed_host_vpn_profiles(source_config_root=source_config_root):
        profile = config.profile(profile_name)
        backend = build_backend(config, runner, profile_name)
        if backend.status(profile).app_running:
            return True
    return False


def _safe_host_vpn_profiles_running(*, source_config_root: Path | None = None) -> bool:
    try:
        return host_vpn_profiles_running(source_config_root=source_config_root)
    except Exception:
        return False


def _watcher_alive() -> bool:
    if not SESSION_WATCHER_PID_PATH.exists():
        return False
    try:
        pid = int(SESSION_WATCHER_PID_PATH.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def start_session_watcher(*, dashboard_port: int) -> bool:
    if _watcher_alive():
        return False
    SESSION_WATCHER_PID_PATH.parent.mkdir(parents=True, exist_ok=True)
    SESSION_WATCHER_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with SESSION_WATCHER_LOG_PATH.open("a", encoding="utf-8") as handle:
        process = subprocess.Popen(
            [
                _python_entry(),
                str(_script_path("scripts/autosimlab-container")),
                "watch-session",
                "--dashboard-port",
                str(dashboard_port),
            ],
            cwd=REPO_ROOT,
            stdin=subprocess.DEVNULL,
            stdout=handle,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            text=True,
        )
    SESSION_WATCHER_PID_PATH.write_text(str(process.pid), encoding="utf-8")
    return True


def stop_session_watcher() -> bool:
    if not SESSION_WATCHER_PID_PATH.exists():
        return False
    try:
        pid = int(SESSION_WATCHER_PID_PATH.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        SESSION_WATCHER_PID_PATH.unlink(missing_ok=True)
        return False
    try:
        os.kill(pid, 15)
    except OSError:
        pass
    SESSION_WATCHER_PID_PATH.unlink(missing_ok=True)
    return True


def _core_running() -> bool:
    result = subprocess.run(
        ["docker", "ps", "--format", "{{.Names}}"],
        cwd=REPO_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        return False
    return "autosimlab-core" in {line.strip() for line in result.stdout.splitlines() if line.strip()}


def _session_state(*, dashboard_port: int) -> dict[str, Any] | None:
    try:
        with urlopen(f"http://127.0.0.1:{dashboard_port}/api/session/state", timeout=2.0) as response:
            return json.loads(response.read().decode("utf-8"))
    except (URLError, TimeoutError, OSError, json.JSONDecodeError):
        return None


def watch_session(*, dashboard_port: int, poll_interval_seconds: float = 5.0) -> int:
    vpn_running = _safe_host_vpn_profiles_running()
    while True:
        if not _core_running():
            if vpn_running:
                _safe_stop_host_vpn_profiles()
            return 0
        state = _session_state(dashboard_port=dashboard_port)
        if state is None:
            time.sleep(poll_interval_seconds)
            continue
        active = bool(state.get("seen_heartbeat")) and not bool(state.get("timeout_consumed"))
        timed_out = bool(state.get("timeout_consumed"))
        if active and not vpn_running:
            vpn_running = _safe_start_host_vpn_profiles() or _safe_host_vpn_profiles_running()
        if timed_out:
            if vpn_running or _safe_host_vpn_profiles_running():
                _safe_stop_host_vpn_profiles()
            vpn_running = False
        time.sleep(poll_interval_seconds)


def compose_up(*, build: bool, dashboard_port: int, include_worker: bool, include_router: bool, base_image: str | None = None) -> None:
    env = _compose_env(dashboard_port=dashboard_port, base_image=base_image)
    if build:
        compose_build(dashboard_port=dashboard_port, base_image=base_image)
    cmd = ["docker", "compose"]
    if include_router:
        cmd.extend(["--profile", "router"])
    cmd.extend(["up", "-d", "autosimlab-core"])
    if include_worker:
        cmd.append("autosimlab-worker")
    if include_router:
        cmd.append("autosimlab-router")
    _run(cmd, env=env)
    start_host_vpn_profiles()
    start_session_watcher(dashboard_port=dashboard_port)


def compose_build(*, dashboard_port: int, base_image: str | None = None) -> None:
    explicit_base_image = str(base_image or os.environ.get("AUTOSIMLAB_BASE_IMAGE") or "").strip() or None
    env = _compose_env(dashboard_port=dashboard_port, base_image=explicit_base_image)
    print("[autosimlab-container] Preparing Docker build environment.", flush=True)
    env["AUTOSIMLAB_BASE_IMAGE"] = _resolve_build_base_image(
        requested_base_image=explicit_base_image,
        env=env,
    )
    print(
        f"[autosimlab-container] Building autosimlab-core with base image {env['AUTOSIMLAB_BASE_IMAGE']}.",
        flush=True,
    )
    _run(["docker", "compose", "build", "autosimlab-core"], env=env)


def compose_down(*, dashboard_port: int) -> None:
    env = _compose_env(dashboard_port=dashboard_port)
    stop_session_watcher()
    _run(["docker", "compose", "--profile", "router", "down"], env=env)
    stop_host_vpn_profiles()


def compose_ps(*, dashboard_port: int) -> None:
    env = _compose_env(dashboard_port=dashboard_port)
    _run(["docker", "compose", "--profile", "router", "ps"], env=env)


def smoke_test(*, targets: list[str], timeout: float) -> int:
    payload_targets = targets or []
    quoted_targets = ", ".join(repr(item) for item in payload_targets)
    script = f"""
set -e
apk add --no-cache python3 py3-pip py3-yaml openssh-client rsync netcat-openbsd net-tools >/tmp/apk.log 2>&1
cd /app
python3 - <<'PY'
import shlex
import subprocess
import sys
sys.path.insert(0, "/app/src")
from autosimlab.config import load_config
from autosimlab.orchestrator import AutoSimLabBroker

config = load_config()
broker = AutoSimLabBroker(config=config)
targets = [{quoted_targets}] or broker.hpc_target_names()
overall_ok = True
for name in targets:
    print(f"=== {{name}} ===")
    result = broker.ensure(name, timeout={timeout!r})
    print("ensure_ok:", result.ok)
    print("ensure_actions:", result.actions)
    if result.message:
        print("ensure_message:", result.message)
    login_cmd = broker.build_login_command(name, extra=["echo __CONTAINER_SSH_OK__"])
    print("login_dry_run:", shlex.join(login_cmd))
    ssh_ok = False
    try:
        completed = subprocess.run(login_cmd, text=True, capture_output=True, timeout=max(15.0, {timeout!r}))
        print("ssh_returncode:", completed.returncode)
        print("ssh_stdout:", (completed.stdout or "").strip())
        print("ssh_stderr:", (completed.stderr or "").strip())
        ssh_ok = completed.returncode == 0
    except Exception as exc:
        print("ssh_error:", exc)
    snapshot_ok = False
    try:
        snapshot = broker.scheduler_snapshot(name, timeout=max(30.0, {timeout!r}))
        print("scheduler_snapshot_ok:", True)
        print("queues:", len(snapshot.queues))
        print("nodes:", len(snapshot.nodes))
        snapshot_ok = True
    except Exception as exc:
        print("scheduler_snapshot_ok:", False)
        print("scheduler_error:", exc)
    overall_ok = overall_ok and result.ok and ssh_ok and snapshot_ok
raise SystemExit(0 if overall_ok else 1)
PY
"""
    cmd = [
        "docker",
        "run",
        "--rm",
        "--network",
        "autosimlab_mesh",
        "-e",
        "AUTOSIMLAB_DATA_ROOT=/var/lib/autosimlab",
        "-v",
        f"{REPO_ROOT}:/app:ro",
        "-v",
        f"{CONTAINER_DATA_ROOT}:/var/lib/autosimlab",
        "-v",
        f"{Path.home() / '.ssh'}:/root/.ssh:ro",
        "-v",
        f"{CONTAINER_SSH_CONFIG_PATH}:/root/.ssh/config:ro",
        "--entrypoint",
        "sh",
        "ghcr.io/sagernet/sing-box:latest",
        "-lc",
        script,
    ]
    return subprocess.run(cmd, cwd=REPO_ROOT).returncode


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="autosimlab-container")
    subparsers = parser.add_subparsers(dest="command", required=True)

    prepare = subparsers.add_parser("prepare")
    prepare.add_argument("--source-config-root", type=Path, default=None)
    prepare.add_argument("--source-ssh-config", type=Path, default=None)

    build = subparsers.add_parser("build")
    build.add_argument("--source-config-root", type=Path, default=None)
    build.add_argument("--source-ssh-config", type=Path, default=None)
    build.add_argument("--dashboard-port", type=int, default=DEFAULT_DASHBOARD_PORT)
    build.add_argument("--base-image", default=None)

    up = subparsers.add_parser("up")
    up.add_argument("--source-config-root", type=Path, default=None)
    up.add_argument("--source-ssh-config", type=Path, default=None)
    up.add_argument("--dashboard-port", type=int, default=DEFAULT_DASHBOARD_PORT)
    up.add_argument("--build", action="store_true")
    up.add_argument("--base-image", default=None)
    up.add_argument("--no-worker", action="store_true")
    up.add_argument("--no-router", action="store_true")

    down = subparsers.add_parser("down")
    down.add_argument("--dashboard-port", type=int, default=DEFAULT_DASHBOARD_PORT)

    ps = subparsers.add_parser("ps")
    ps.add_argument("--dashboard-port", type=int, default=DEFAULT_DASHBOARD_PORT)

    smoke = subparsers.add_parser("smoke")
    smoke.add_argument("targets", nargs="*")
    smoke.add_argument("--timeout", type=float, default=20.0)

    watch = subparsers.add_parser("watch-session")
    watch.add_argument("--dashboard-port", type=int, default=DEFAULT_DASHBOARD_PORT)
    watch.add_argument("--poll-interval", type=float, default=5.0)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "prepare":
        assets = prepare_container_assets(
            source_config_root=args.source_config_root,
            source_ssh_config=args.source_ssh_config,
        )
        print(f"Generated container config under {assets.config_root}", flush=True)
        print(f"Generated container SSH config {assets.ssh_config_path}", flush=True)
        print(f"Generated router config {assets.router_config_path}", flush=True)
        print(f"Switched targets: {', '.join(assets.switched_targets) or '-'}", flush=True)
        print(f"Router rule count: {assets.router_rule_count}", flush=True)
        return 0

    if args.command == "up":
        assets = prepare_container_assets(
            source_config_root=args.source_config_root,
            source_ssh_config=args.source_ssh_config,
        )
        print(f"Prepared container deployment assets for: {', '.join(assets.switched_targets) or '-'}", flush=True)
        compose_up(
            build=bool(args.build),
            dashboard_port=args.dashboard_port,
            include_worker=not args.no_worker,
            include_router=not args.no_router,
            base_image=args.base_image,
        )
        return 0

    if args.command == "build":
        assets = prepare_container_assets(
            source_config_root=args.source_config_root,
            source_ssh_config=args.source_ssh_config,
        )
        print(f"Prepared container deployment assets for: {', '.join(assets.switched_targets) or '-'}", flush=True)
        compose_build(
            dashboard_port=args.dashboard_port,
            base_image=args.base_image,
        )
        return 0

    if args.command == "down":
        compose_down(dashboard_port=args.dashboard_port)
        return 0

    if args.command == "ps":
        compose_ps(dashboard_port=args.dashboard_port)
        return 0

    if args.command == "smoke":
        return smoke_test(targets=list(args.targets), timeout=args.timeout)

    if args.command == "watch-session":
        return watch_session(dashboard_port=args.dashboard_port, poll_interval_seconds=args.poll_interval)

    parser.error(f"Unknown command: {args.command}")
    return 2
