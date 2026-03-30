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
PROXY_ENDPOINT_BACKENDS = frozenset({"docker_compose", "external_proxy", "router_proxy"})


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


SOCKS5_REPLY_MESSAGES = {
    0x01: "general SOCKS5 server failure",
    0x02: "SOCKS5 connection not allowed by ruleset",
    0x03: "SOCKS5 network unreachable",
    0x04: "SOCKS5 host unreachable",
    0x05: "SOCKS5 connection refused by destination host",
    0x06: "SOCKS5 TTL expired",
    0x07: "SOCKS5 command not supported",
    0x08: "SOCKS5 address type not supported",
}


def _recv_exact(sock: socket.socket, size: int) -> bytes:
    chunks: list[bytes] = []
    remaining = size
    while remaining > 0:
        chunk = sock.recv(remaining)
        if not chunk:
            raise OSError("unexpected EOF from SOCKS5 proxy")
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def _socks5_address(host: str) -> bytes:
    try:
        parsed = ipaddress.ip_address(host)
    except ValueError:
        encoded = host.encode("idna")
        if len(encoded) > 255:
            raise OSError(f"SOCKS5 target host is too long: {host}")
        return bytes((0x03, len(encoded))) + encoded
    if parsed.version == 4:
        return b"\x01" + parsed.packed
    return b"\x04" + parsed.packed


def _read_socks5_bound_address(sock: socket.socket, atyp: int) -> None:
    if atyp == 0x01:
        _recv_exact(sock, 4)
    elif atyp == 0x04:
        _recv_exact(sock, 16)
    elif atyp == 0x03:
        domain_length = _recv_exact(sock, 1)[0]
        _recv_exact(sock, domain_length)
    else:
        raise OSError(f"unsupported SOCKS5 bound address type: {atyp}")
    _recv_exact(sock, 2)


def socks5_tcp_probe(
    proxy_host: str,
    proxy_port: int,
    host: str,
    port: int,
    timeout: float,
) -> ReachabilityResult:
    if _is_placeholder(host) or _is_placeholder(proxy_host):
        return ReachabilityResult(
            host=host,
            port=port,
            reachable=False,
            error="placeholder host; update config/net/targets.yaml or profiles.yaml",
        )

    try:
        with socket.create_connection((proxy_host, proxy_port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            sock.sendall(b"\x05\x01\x00")
            greeting = _recv_exact(sock, 2)
            if greeting != b"\x05\x00":
                if len(greeting) == 2 and greeting[0] == 0x05:
                    raise OSError(f"SOCKS5 proxy does not support auth method 0x{greeting[1]:02x}")
                raise OSError("invalid SOCKS5 greeting response")

            request = b"\x05\x01\x00" + _socks5_address(host) + int(port).to_bytes(2, "big")
            sock.sendall(request)
            header = _recv_exact(sock, 4)
            version, reply_code, _reserved, atyp = header
            if version != 0x05:
                raise OSError(f"invalid SOCKS5 reply version: {version}")
            if reply_code != 0x00:
                message = SOCKS5_REPLY_MESSAGES.get(reply_code, f"SOCKS5 proxy reply 0x{reply_code:02x}")
                raise OSError(message)
            _read_socks5_bound_address(sock, atyp)
            return ReachabilityResult(host=host, port=port, reachable=True)
    except OSError as exc:
        return ReachabilityResult(host=host, port=port, reachable=False, error=str(exc))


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


def proxy_endpoint(profile: Profile) -> tuple[str, int] | None:
    proxy_host = str(profile.connect.get("socks_proxy_host") or "").strip()
    proxy_port = profile.connect.get("socks_proxy_port")
    if not proxy_host or proxy_port in (None, ""):
        return None
    return proxy_host, int(proxy_port)


def proxy_ssh_options(profile: Profile) -> list[str]:
    if profile.backend not in {"external_proxy", "router_proxy"}:
        return []
    proxy_command = str(profile.connect.get("ssh_proxy_command") or "").strip()
    if proxy_command:
        return ["-o", f"ProxyCommand={proxy_command}"]
    proxy = proxy_endpoint(profile)
    if proxy is None:
        return []
    proxy_host, proxy_port = proxy
    return ["-o", f"ProxyCommand=nc -x {proxy_host}:{proxy_port} -X 5 %h %p"]


def _run_probe_with_profile_proxy(runner: CommandRunner, profile: Profile, probe: Probe) -> ReachabilityResult:
    proxy = proxy_endpoint(profile)
    if proxy is None:
        if probe.kind == "ssh":
            return ssh_service_probe(runner, probe.host, probe.port, probe.timeout)
        return tcp_probe(probe.host, probe.port, probe.timeout)
    proxy_host, proxy_port = proxy
    return socks5_tcp_probe(proxy_host, proxy_port, probe.host, probe.port, probe.timeout)


class VPNBackend(ABC):
    def __init__(self, runner: CommandRunner) -> None:
        self.runner = runner

    def status(self, profile: Profile, target: Target | None = None) -> ProfileStatus:
        routes = _routes_by_utun(self.runner)
        candidate_utuns = list(routes)
        probes = [self._run_probe(probe) for probe in _merge_probes(profile, target)]
        app_running = any(_process_running(self.runner, name) for name in profile.process_names)
        stored_credentials = has_secret(self.runner, profile.keychain_service, profile.keychain_account)
        tunnel_ready = any(item.reachable for item in probes)
        notes: list[str] = []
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


class DockerComposeBackend(VPNBackend):
    def _run_probe_with_profile(self, profile: Profile, probe: Probe) -> ReachabilityResult:
        return _run_probe_with_profile_proxy(self.runner, profile, probe)

    def _launch_login(self, profile: Profile) -> list[str]:
        actions: list[str] = []
        login_command = profile.connect.get("login_command")
        if isinstance(login_command, str) and login_command.strip():
            self.runner.run_shell_text(login_command, check=True)
            actions.append("Opened login portal via configured login command")
            return actions
        if isinstance(login_command, list) and login_command:
            rendered = [str(item) for item in login_command if str(item).strip()]
            if rendered:
                self.runner.run(rendered, check=True)
                actions.append("Opened login portal via configured login command")
                return actions

        login_url = str(profile.connect.get("login_url") or "").strip()
        auto_open = profile.connect.get("auto_open_login_url", True) is not False
        if login_url:
            actions.append(f"Login portal: {login_url}")
            if auto_open:
                result = self.runner.run(["open", login_url])
                if result.returncode == 0:
                    actions.append("Opened login portal in the default browser")
                else:
                    actions.append("Could not open login portal automatically; open it manually")
        return actions

    def _docker_command(self, profile: Profile, *subcommand: str) -> list[str]:
        docker_bin = str(profile.docker_bin) if profile.docker_bin else "docker"
        return [docker_bin, *subcommand]

    def _compose_command(self, profile: Profile, *subcommand: str) -> list[str]:
        command = self._docker_command(profile, "compose")
        if profile.compose_project_dir:
            command.extend(["--project-directory", str(profile.compose_project_dir)])
        if profile.compose_env_file:
            command.extend(["--env-file", str(profile.compose_env_file)])
        if profile.compose_file:
            command.extend(["-f", str(profile.compose_file)])
        elif not profile.compose_project_dir:
            raise RuntimeError(
                f"Profile {profile.name} with backend docker_compose needs compose_file or compose_project_dir"
            )
        command.extend(subcommand)
        return command

    def _service_name(self, profile: Profile) -> str | None:
        return profile.compose_service or str(profile.connect.get("service_name") or "").strip() or None

    def _named_container_state(self, profile: Profile) -> str | None:
        service_name = self._service_name(profile)
        if not service_name:
            return None
        result = self.runner.run(self._docker_command(profile, "inspect", "-f", "{{.State.Status}}", service_name))
        if result.returncode != 0:
            return None
        lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
        return lines[0] if lines else None

    def _service_running(self, profile: Profile) -> bool:
        command = self._compose_command(profile, "ps", "--status", "running", "--services")
        service_name = self._service_name(profile)
        if service_name:
            command.append(service_name)
        result = self.runner.run(command)
        if result.returncode != 0:
            return False
        running_services = {line.strip() for line in result.stdout.splitlines() if line.strip()}
        if service_name:
            if service_name in running_services:
                return True
            return self._named_container_state(profile) == "running"
        return bool(running_services)

    def _recover_existing_named_container(self, profile: Profile, exc: RuntimeError) -> str | None:
        message = str(exc).lower()
        is_existing_resource_conflict = (
            "already in use by container" in message
            or ("network with name" in message and "already exists" in message)
        )
        if not is_existing_resource_conflict:
            return None
        service_name = self._service_name(profile)
        if not service_name:
            return None
        state = self._named_container_state(profile)
        if state == "running":
            return f"Reused existing docker container {service_name}"
        if state:
            result = self.runner.run(self._docker_command(profile, "start", service_name))
            if result.returncode == 0 and self._named_container_state(profile) == "running":
                return f"Started existing docker container {service_name}"
        return None

    def status(self, profile: Profile, target: Target | None = None) -> ProfileStatus:
        routes = _routes_by_utun(self.runner)
        candidate_utuns = list(routes)
        probes = [self._run_probe_with_profile(profile, probe) for probe in _merge_probes(profile, target)]
        backend_running = self._service_running(profile)
        stored_credentials = has_secret(self.runner, profile.keychain_service, profile.keychain_account)
        tunnel_ready = any(item.reachable for item in probes)
        notes: list[str] = []
        login_url = str(profile.connect.get("login_url") or "").strip()
        proxy = proxy_endpoint(profile)
        if any(_is_placeholder(probe.host) for probe in probes):
            notes.append("Placeholder hosts detected; edit config/net/*.yaml before trusting readiness")
        if login_url:
            notes.append(f"Login portal: {login_url}")
        if proxy is not None:
            notes.append(f"Target probes run through SOCKS5 proxy {proxy[0]}:{proxy[1]}")
        if backend_running:
            notes.append(
                "Compose backend is running; rerun the configured login flow or inspect the container if you need to reauthenticate"
            )
        return ProfileStatus(
            profile=profile.name,
            backend=profile.backend,
            app_running=backend_running,
            stored_credentials=stored_credentials,
            reachable=probes,
            tunnel_ready=tunnel_ready,
            candidate_utuns=candidate_utuns,
            route_summary=routes.get(candidate_utuns[0], []) if candidate_utuns else [],
            notes=notes,
        )

    def up(self, profile: Profile) -> list[str]:
        actions: list[str] = []
        if self._service_running(profile):
            actions.append(f"Docker compose backend already running for {profile.name}")
        else:
            try:
                self.runner.run(self._compose_command(profile, "up", "-d"), check=True)
                actions.append(f"Started docker compose backend for {profile.name}")
            except RuntimeError as exc:
                recovered_action = self._recover_existing_named_container(profile, exc)
                if recovered_action is None:
                    raise
                actions.append(recovered_action)
        actions.extend(self._launch_login(profile))
        return actions

    def down(self, profile: Profile, force: bool = False) -> list[str]:
        command = self._compose_command(profile, "stop")
        if force:
            command.extend(["-t", "0"])
        self.runner.run(command, check=True)
        return [f"Stopped docker compose containers for {profile.name}"]


class ExternalProxyBackend(VPNBackend):
    def _proxy_listener_ready(self, profile: Profile) -> ReachabilityResult | None:
        proxy = proxy_endpoint(profile)
        if proxy is None:
            return None
        proxy_host, proxy_port = proxy
        return tcp_probe(proxy_host, proxy_port, timeout=1.5)

    def status(self, profile: Profile, target: Target | None = None) -> ProfileStatus:
        routes = _routes_by_utun(self.runner)
        candidate_utuns = list(routes)
        probes = [_run_probe_with_profile_proxy(self.runner, profile, probe) for probe in _merge_probes(profile, target)]
        proxy = proxy_endpoint(profile)
        listener = self._proxy_listener_ready(profile)
        notes: list[str] = []
        if any(_is_placeholder(probe.host) for probe in probes):
            notes.append("Placeholder hosts detected; edit config/net/*.yaml before trusting readiness")
        if proxy is not None:
            notes.append(f"Target probes run through SOCKS5 proxy {proxy[0]}:{proxy[1]}")
        if listener is not None and not listener.reachable:
            notes.append(f"Proxy listener is not reachable yet: {listener.error}")
        notes.append(
            "External proxy backend is managed outside AutoSimLab; ensure only verifies reachability and does not start or stop the proxy service."
        )
        return ProfileStatus(
            profile=profile.name,
            backend=profile.backend,
            app_running=bool(listener and listener.reachable),
            stored_credentials=has_secret(self.runner, profile.keychain_service, profile.keychain_account),
            reachable=probes,
            tunnel_ready=any(item.reachable for item in probes),
            candidate_utuns=candidate_utuns,
            route_summary=routes.get(candidate_utuns[0], []) if candidate_utuns else [],
            notes=notes,
        )

    def up(self, profile: Profile) -> list[str]:
        proxy = proxy_endpoint(profile)
        if proxy is None:
            return [f"Proxy endpoint is not configured for externally managed profile {profile.name}"]
        return [f"Waiting for externally managed proxy backend for {profile.name} at {proxy[0]}:{proxy[1]}"]

    def down(self, profile: Profile, force: bool = False) -> list[str]:
        return [f"Left externally managed proxy backend running for {profile.name}"]


class RouterProxyBackend(ExternalProxyBackend):
    def status(self, profile: Profile, target: Target | None = None) -> ProfileStatus:
        status = super().status(profile, target=target)
        status.notes = [
            note.replace("External proxy backend", "Router proxy backend")
            for note in status.notes
        ]
        status.notes.append(
            "Router proxy rules are expected to choose between direct, EasyConnect, and Hillstone paths outside the AutoSimLab process."
        )
        return status

    def up(self, profile: Profile) -> list[str]:
        proxy = proxy_endpoint(profile)
        if proxy is None:
            return [f"Router proxy endpoint is not configured for profile {profile.name}"]
        return [f"Waiting for externally managed router proxy for {profile.name} at {proxy[0]}:{proxy[1]}"]

    def down(self, profile: Profile, force: bool = False) -> list[str]:
        return [f"Left externally managed router proxy running for {profile.name}"]


def build_backend(config: AppConfig, runner: CommandRunner, profile_name: str) -> VPNBackend:
    profile = config.profile(profile_name)
    if profile.backend == "gui_app":
        return GuiAppBackend(runner)
    if profile.backend == "docker_compose":
        return DockerComposeBackend(runner)
    if profile.backend == "external_proxy":
        return ExternalProxyBackend(runner)
    if profile.backend == "router_proxy":
        return RouterProxyBackend(runner)
    raise ValueError(f"Unsupported VPN backend: {profile.backend}")
