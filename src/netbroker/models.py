from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class Probe:
    host: str
    port: int = 443
    timeout: float = 3.0
    kind: str = "tcp"


@dataclass(slots=True)
class Profile:
    name: str
    kind: str
    backend: str
    app_name: str | None = None
    app_path: Path | None = None
    allow_isolation: bool = False
    process_names: list[str] = field(default_factory=list)
    portal_domains: list[str] = field(default_factory=list)
    database_domains: list[str] = field(default_factory=list)
    sso_domains: list[str] = field(default_factory=list)
    download_domains: list[str] = field(default_factory=list)
    resource_domains: list[str] = field(default_factory=list)
    resource_ips: list[str] = field(default_factory=list)
    resource_cidrs: list[str] = field(default_factory=list)
    keychain_service: str | None = None
    keychain_account: str | None = None
    connect: dict[str, Any] = field(default_factory=dict)
    probes: list[Probe] = field(default_factory=list)
    test_host: str | None = None
    test_port: int | None = None
    controller_socket: Path | None = None
    source_config_path: Path | None = None
    managed_config_path: Path | None = None

    def all_rule_identities(self) -> list[str]:
        values = [
            *self.portal_domains,
            *self.database_domains,
            *self.sso_domains,
            *self.download_domains,
            *self.resource_domains,
            *self.resource_ips,
            *self.resource_cidrs,
            self.test_host or "",
        ]
        return [value for value in values if value]


@dataclass(slots=True)
class TargetAccount:
    name: str
    username: str


@dataclass(slots=True)
class Target:
    name: str
    kind: str
    vpn_profile: str
    scheduler: str | None = None
    submit_root: str | None = None
    description: str | None = None
    ssh_alias: str | None = None
    login_host: str | None = None
    login_port: int | None = None
    resource_domains: list[str] = field(default_factory=list)
    resource_ips: list[str] = field(default_factory=list)
    resource_cidrs: list[str] = field(default_factory=list)
    accounts: dict[str, TargetAccount] = field(default_factory=dict)
    submit_command: str | None = None
    sync_command: str | None = None
    test_host: str | None = None
    test_port: int | None = None

    def all_rule_identities(self) -> list[str]:
        values = [
            self.login_host or "",
            *self.resource_domains,
            *self.resource_ips,
            *self.resource_cidrs,
            self.test_host or "",
        ]
        return [value for value in values if value]


@dataclass(slots=True)
class AppConfig:
    profiles: dict[str, Profile]
    targets: dict[str, Target]

    def profile(self, name: str) -> Profile:
        return self.profiles[name]

    def target(self, name: str) -> Target:
        return self.targets[name]


@dataclass(slots=True)
class CommandResult:
    returncode: int
    stdout: str
    stderr: str


@dataclass(slots=True)
class ReachabilityResult:
    host: str
    port: int
    reachable: bool
    error: str | None = None


@dataclass(slots=True)
class ProfileStatus:
    profile: str
    backend: str
    app_running: bool
    stored_credentials: bool
    reachable: list[ReachabilityResult]
    tunnel_ready: bool
    candidate_utuns: list[str]
    route_summary: list[str]
    notes: list[str] = field(default_factory=list)


@dataclass(slots=True)
class EnsureResult:
    ok: bool
    target: str
    profile: str
    actions: list[str]
    route_repairs: list[str] = field(default_factory=list)
    message: str | None = None


@dataclass(slots=True)
class SubmissionResult:
    target: str
    scheduler: str
    queue: str
    job_name: str
    job_id: str
    remote_dir: str
    submit_command: str
