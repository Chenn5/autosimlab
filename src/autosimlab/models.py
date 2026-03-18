from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

TASK_PROFILE_POLICIES = frozenset({"any", "cpu_fullnode_flexible", "gpu_fullnode", "hybrid_fullnode"})
MONITOR_TASK_FAMILIES = frozenset(
    {
        "generic",
        "aimd",
        "geometry_optimization",
        "single_point",
        "dos",
        "band_structure",
    }
)
MONITOR_PROGRESS_KINDS = frozenset({"steps", "iterations", "stages", "artifacts", "none"})


def normalize_task_profiles(value: dict[str, Any] | None) -> dict[str, str]:
    normalized: dict[str, str] = {}
    for raw_name, raw_policy in (value or {}).items():
        name = str(raw_name).strip()
        policy = str(raw_policy).strip()
        if not name:
            continue
        if not policy:
            raise ValueError(f"Task profile {name!r} is missing a policy")
        if policy not in TASK_PROFILE_POLICIES:
            choices = ", ".join(sorted(TASK_PROFILE_POLICIES))
            raise ValueError(f"Unsupported task profile policy {policy!r} for {name!r}; expected one of {choices}")
        normalized[name] = policy
    if "default" not in normalized:
        normalized["default"] = "any"
    return normalized


@dataclass
class Probe:
    host: str
    port: int = 443
    timeout: float = 3.0
    kind: str = "tcp"


@dataclass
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


@dataclass
class TargetAccount:
    name: str
    username: str


@dataclass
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
    task_profiles: dict[str, str] = field(default_factory=dict)

    def all_rule_identities(self) -> list[str]:
        values = [
            self.login_host or "",
            *self.resource_domains,
            *self.resource_ips,
            *self.resource_cidrs,
            self.test_host or "",
        ]
        return [value for value in values if value]

    def resolved_task_profiles(self) -> dict[str, str]:
        return normalize_task_profiles(self.task_profiles)


@dataclass
class MonitoringProfile:
    name: str
    polling: dict[str, Any] = field(default_factory=dict)
    progress: dict[str, Any] = field(default_factory=dict)
    physics: dict[str, Any] = field(default_factory=dict)
    cost: dict[str, Any] = field(default_factory=dict)
    fatal_patterns: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class MonitorMetricSpec:
    key: str
    label: str
    unit: str | None = None


@dataclass(frozen=True)
class MonitorArtifactSpec:
    kind: str
    label: str
    optional: bool = False
    previewable: bool = False


@dataclass(frozen=True)
class MonitorSchema:
    kind: str
    software: str
    task_family: str
    title: str
    priority: int = 0
    input_matchers: dict[str, Any] = field(default_factory=dict)
    extraction: dict[str, Any] = field(default_factory=dict)
    health_rules: dict[str, Any] = field(default_factory=dict)
    progress_kind: str = "none"
    progress_label: str = "Progress"
    progress_unit: str | None = None
    running_phase: str = "running"
    running_phase_label: str = "Running"
    key_metrics: list[MonitorMetricSpec] = field(default_factory=list)
    artifacts: list[MonitorArtifactSpec] = field(default_factory=list)
    supports_live_curves: bool = False
    supports_step_metrics: bool = False


@dataclass
class AppConfig:
    profiles: dict[str, Profile]
    targets: dict[str, Target]
    monitoring_profiles: dict[str, MonitoringProfile] = field(default_factory=dict)

    def profile(self, name: str) -> Profile:
        return self.profiles[name]

    def target(self, name: str) -> Target:
        return self.targets[name]

    def monitoring_profile(self, name: str) -> MonitoringProfile:
        return self.monitoring_profiles[name]


@dataclass
class CommandResult:
    returncode: int
    stdout: str
    stderr: str


@dataclass
class ReachabilityResult:
    host: str
    port: int
    reachable: bool
    error: str | None = None


@dataclass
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


@dataclass
class EnsureResult:
    ok: bool
    target: str
    profile: str
    actions: list[str]
    route_repairs: list[str] = field(default_factory=list)
    message: str | None = None


@dataclass
class SubmissionResult:
    target: str
    scheduler: str
    queue: str
    job_name: str
    job_id: str
    remote_dir: str
    submit_command: str
