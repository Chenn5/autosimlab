from __future__ import annotations

import copy
import http.client
import ipaddress
import json
import socket
from pathlib import Path
from typing import Any

import yaml

from .models import AppConfig, Profile, Target
from .system import ensure_parent


class UnixSocketHTTPConnection(http.client.HTTPConnection):
    def __init__(self, socket_path: str) -> None:
        super().__init__("localhost")
        self.socket_path = socket_path

    def connect(self) -> None:
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.connect(self.socket_path)


class ClashClient:
    def __init__(self, profile: Profile) -> None:
        if not profile.controller_socket:
            raise ValueError("Clash profile missing controller_socket")
        self.profile = profile
        self.socket_path = str(profile.controller_socket)

    def request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        conn = UnixSocketHTTPConnection(self.socket_path)
        body = None
        headers = {}
        if payload is not None:
            body = json.dumps(payload)
            headers["Content-Type"] = "application/json"
        conn.request(method, path, body=body, headers=headers)
        response = conn.getresponse()
        raw = response.read().decode("utf-8")
        if response.status >= 400:
            raise RuntimeError(f"Clash API error {response.status}: {raw}")
        return json.loads(raw) if raw else {}

    def version(self) -> dict[str, Any]:
        return self.request("GET", "/version")

    def configs(self) -> dict[str, Any]:
        return self.request("GET", "/configs")

    def reload_config(self, path: Path) -> dict[str, Any]:
        return self.request("PATCH", "/configs?force=true", {"path": str(path)})


def load_clash_source_config(profile: Profile) -> dict[str, Any]:
    if not profile.source_config_path:
        raise ValueError("Clash profile missing source_config_path")
    with profile.source_config_path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def _rule_for_identity(identity: str) -> str:
    try:
        network = ipaddress.ip_network(identity, strict=False)
    except ValueError:
        if identity.startswith("*."):
            return f"DOMAIN-SUFFIX,{identity[2:]},DIRECT"
        return f"DOMAIN,{identity},DIRECT"
    if network.prefixlen == network.max_prefixlen:
        return f"IP-CIDR,{network.network_address}/32,DIRECT,no-resolve"
    return f"IP-CIDR,{network.with_prefixlen},DIRECT,no-resolve"


def build_managed_direct_rules(
    config: AppConfig,
    extra_target_identities: dict[str, list[str]] | None = None,
) -> list[str]:
    rules: list[str] = []
    seen: set[str] = set()

    def add(identity: str) -> None:
        if not identity:
            return
        rule = _rule_for_identity(identity)
        if rule not in seen:
            seen.add(rule)
            rules.append(rule)

    for profile in config.profiles.values():
        if profile.name == "clash":
            continue
        for identity in profile.all_rule_identities():
            add(identity)

    for target in config.targets.values():
        for identity in target.all_rule_identities():
            add(identity)
        for identity in (extra_target_identities or {}).get(target.name, []):
            add(identity)

    return rules


def render_managed_config(
    config: AppConfig,
    extra_target_identities: dict[str, list[str]] | None = None,
) -> tuple[Path, int]:
    clash_profile = config.profile("clash")
    source = load_clash_source_config(clash_profile)
    managed = copy.deepcopy(source)
    base_rules = list(managed.get("rules", []))
    direct_rules = build_managed_direct_rules(config, extra_target_identities=extra_target_identities)
    managed["rules"] = [*direct_rules, *base_rules]

    if clash_profile.managed_config_path is None:
        raise ValueError("Clash profile missing managed_config_path")

    ensure_parent(clash_profile.managed_config_path)
    with clash_profile.managed_config_path.open("w", encoding="utf-8") as handle:
        yaml.safe_dump(managed, handle, allow_unicode=True, sort_keys=False)
    return clash_profile.managed_config_path, len(direct_rules)


def sync_rules(
    config: AppConfig,
    apply_reload: bool = True,
    extra_target_identities: dict[str, list[str]] | None = None,
) -> tuple[Path, int, dict[str, Any] | None]:
    path, count = render_managed_config(config, extra_target_identities=extra_target_identities)
    payload = None
    if apply_reload:
        client = ClashClient(config.profile("clash"))
        payload = client.reload_config(path)
    return path, count, payload


def clash_state(config: AppConfig) -> dict[str, Any]:
    client = ClashClient(config.profile("clash"))
    return {
        "version": client.version(),
        "configs": client.configs(),
    }
