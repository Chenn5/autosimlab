from __future__ import annotations

import ipaddress
import socket
import time
from abc import ABC, abstractmethod

from .keychain import has_secret
from .models import AppConfig, Probe, Profile, ProfileStatus, ReachabilityResult, Target
from .system import CommandRunner


PLACEHOLDER_MARKERS = (
    "example.com",
    "example.org",
    "example.edu",
    "YOUR_ACCOUNT",
    "YOUR_",
    "FILL_ME",
)


def _is_placeholder(value: str) -> bool:
    return any(marker in value for marker in PLACEHOLDER_MARKERS)


def tcp_probe(host: str, port: int, timeout: float) -> ReachabilityResult:
    if _is_placeholder(host):
        return ReachabilityResult(
            host=host,
            port=port,
            reachable=False,
            error="placeholder host; update config/net/targets.yaml or profiles.yaml",
        )
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return ReachabilityResult(host=host, port=port, reachable=True)
    except OSError as exc:
        return ReachabilityResult(host=host, port=port, reachable=False, error=str(exc))


def ssh_service_probe(runner: CommandRunner, host: str, port: int, timeout: float) -> ReachabilityResult:
    if _is_placeholder(host):
        return ReachabilityResult(
            host=host,
            port=port,
            reachable=False,
            error="placeholder host; update config/net/targets.yaml or profiles.yaml",
        )

    command = ["ssh-keyscan", "-T", str(max(1, int(timeout))), "-p", str(port), host]
    result = runner.run(command, timeout=timeout + 1)
    output = (result.stdout or "").strip()
    error = (result.stderr or "").strip()
    if result.returncode == 0 and output:
        return ReachabilityResult(host=host, port=port, reachable=True)

    message = error or output or f"ssh-keyscan exited with code {result.returncode}"
    return ReachabilityResult(host=host, port=port, reachable=False, error=message)


def _list_interfaces(runner: CommandRunner) -> list[str]:
    result = runner.run(["ifconfig", "-l"])
    if result.returncode != 0:
        return []
    return result.stdout.strip().split()


def _routes_by_utun(runner: CommandRunner) -> dict[str, list[str]]:
    result = runner.run(["netstat", "-rn", "-f", "inet"])
    if result.returncode != 0:
        return {}

    routes: dict[str, list[str]] = {}
    for raw_line in result.stdout.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("Routing tables") or line.startswith("Internet:"):
            continue
        parts = line.split()
        if len(parts) < 4:
            continue
        netif = parts[-1]
        if not netif.startswith("utun"):
            continue
        routes.setdefault(netif, []).append(line)
    return routes


def _process_running(runner: CommandRunner, process_name: str, *, exact: bool = False) -> bool:
    args = ["pgrep", "-if", process_name]
    if exact:
        args = ["pgrep", "-ix", process_name]
    result = runner.run(args)
    return result.returncode == 0


def _merge_probes(profile: Profile, target: Target | None) -> list[Probe]:
    probes = list(profile.probes)
    if profile.test_host:
        probes.append(Probe(host=profile.test_host, port=profile.test_port or 443, timeout=3.0))
    if target is not None:
        if target.login_host:
            probe_port = target.login_port or 22
            probe_kind = "ssh" if target.kind == "hpc" else "tcp"
            probes.append(Probe(host=target.login_host, port=probe_port, timeout=3.0, kind=probe_kind))
        if target.test_host and target.test_port:
            probes.append(Probe(host=target.test_host, port=target.test_port, timeout=3.0))
        for host in target.resource_domains:
            if "*" in host:
                continue
            probes.append(Probe(host=host, port=443, timeout=3.0))
    dedup: list[Probe] = []
    seen: set[tuple[str, int]] = set()
    for probe in probes:
        key = (probe.host, probe.port)
        if key not in seen:
            seen.add(key)
            dedup.append(probe)
    return dedup


class VPNBackend(ABC):
    def __init__(self, runner: CommandRunner, clash_utun: str | None) -> None:
        self.runner = runner
        self.clash_utun = clash_utun

    def status(self, profile: Profile, target: Target | None = None) -> ProfileStatus:
        routes = _routes_by_utun(self.runner)
        candidate_utuns = [name for name in routes if name != self.clash_utun]
        probes = [self._run_probe(probe) for probe in _merge_probes(profile, target)]
        app_running = any(_process_running(self.runner, name) for name in profile.process_names)
        stored_credentials = has_secret(self.runner, profile.keychain_service, profile.keychain_account)
        tunnel_ready = any(item.reachable for item in probes)
        notes: list[str] = []
        if self.clash_utun:
            notes.append(f"Clash TUN device: {self.clash_utun}")
        if any(_is_placeholder(probe.host) for probe in probes):
            notes.append("Placeholder hosts detected; edit config/net/*.yaml before trusting readiness")
        return ProfileStatus(
            profile=profile.name,
            backend=profile.backend,
            app_running=app_running,
            stored_credentials=stored_credentials,
            reachable=probes,
            tunnel_ready=tunnel_ready,
            candidate_utuns=candidate_utuns,
            route_summary=routes.get(candidate_utuns[0], []) if candidate_utuns else [],
            notes=notes,
        )

    def _run_probe(self, probe: Probe) -> ReachabilityResult:
        if probe.kind == "ssh":
            return ssh_service_probe(self.runner, probe.host, probe.port, probe.timeout)
        return tcp_probe(probe.host, probe.port, probe.timeout)

    @abstractmethod
    def up(self, profile: Profile) -> list[str]:
        raise NotImplementedError

    @abstractmethod
    def down(self, profile: Profile, force: bool = False) -> list[str]:
        raise NotImplementedError

    def wait_until_ready(self, profile: Profile, target: Target | None, timeout: float = 15.0) -> ProfileStatus:
        deadline = time.time() + timeout
        latest = self.status(profile, target=target)
        while time.time() < deadline:
            if latest.tunnel_ready:
                return latest
            time.sleep(1.0)
            latest = self.status(profile, target=target)
        return latest


def is_ip_literal(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
    except ValueError:
        return False
    return True


class GuiAppBackend(VPNBackend):
    def up(self, profile: Profile) -> list[str]:
        actions: list[str] = []
        app_ref = str(profile.app_path) if profile.app_path else profile.app_name
        if not app_ref:
            raise RuntimeError(f"Profile {profile.name} missing app name/path")
        self.runner.run(["open", "-a", app_ref], check=True)
        actions.append(f"Launched {profile.app_name or profile.name}")
        login_url = profile.connect.get("login_url")
        if login_url:
            actions.append(f"Login portal: {login_url}")
        if has_secret(self.runner, profile.keychain_service, profile.keychain_account):
            actions.append("Credentials found in Keychain")
        else:
            actions.append("No Keychain credentials found")
        return actions

    def down(self, profile: Profile, force: bool = False) -> list[str]:
        actions: list[str] = []
        app_name = profile.app_name or profile.name
        self.runner.run(["osascript", "-e", f'tell application "{app_name}" to quit'])
        actions.append(f"Requested {app_name} to quit")
        if force:
            for process_name in profile.process_names:
                self.runner.run(["pkill", "-if", process_name])
            actions.append("Forced matching VPN processes to exit")
        return actions


def build_backend(config: AppConfig, runner: CommandRunner, profile_name: str) -> VPNBackend:
    clash_utun = None
    clash_profile = config.profiles.get("clash")
    if clash_profile and clash_profile.controller_socket and clash_profile.controller_socket.exists():
        from .clash import clash_state

        try:
            state = clash_state(config)
            clash_utun = state["configs"].get("tun", {}).get("device")
        except Exception:
            clash_utun = None

    profile = config.profile(profile_name)
    if profile.backend == "gui_app":
        return GuiAppBackend(runner, clash_utun=clash_utun)
    raise ValueError(f"Unsupported VPN backend: {profile.backend}")
