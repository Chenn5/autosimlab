import socket
import threading
from pathlib import Path

from autosimlab.models import AppConfig, CommandResult, Probe, Profile
from autosimlab.vpn import DockerComposeBackend, ExternalProxyBackend, RouterProxyBackend, build_backend


class ComposeRunner:
    def __init__(
        self,
        *,
        running_services: tuple[str, ...] = (),
        named_container_state: str | None = None,
        conflict_on_up: bool = False,
    ) -> None:
        self.commands: list[list[str]] = []
        self.running_services = running_services
        self.named_container_state = named_container_state
        self.conflict_on_up = conflict_on_up

    def run(self, args, *, check=False, input_text=None, timeout=None):
        command = list(args)
        self.commands.append(command)
        if command[:2] == ["ifconfig", "-l"]:
            result = CommandResult(returncode=0, stdout="lo0 en0 utun6\n", stderr="")
        elif command[:3] == ["netstat", "-rn", "-f"]:
            result = CommandResult(returncode=0, stdout="Routing tables\n\nInternet:\n", stderr="")
        elif command[:2] == ["/opt/docker/bin/docker", "compose"] and command[-3:] == ["running", "--services", "easyconnect"]:
            stdout = "\n".join(self.running_services)
            result = CommandResult(returncode=0, stdout=f"{stdout}\n" if stdout else "", stderr="")
        elif command[:2] == ["/opt/docker/bin/docker", "inspect"] and command[-1:] == ["easyconnect"]:
            if self.named_container_state is None:
                result = CommandResult(returncode=1, stdout="", stderr="Error: No such object: easyconnect")
            else:
                result = CommandResult(returncode=0, stdout=f"{self.named_container_state}\n", stderr="")
        elif command[:2] == ["/opt/docker/bin/docker", "start"] and command[-1:] == ["easyconnect"]:
            if self.named_container_state is None:
                result = CommandResult(returncode=1, stdout="", stderr="Error: No such container: easyconnect")
            else:
                self.named_container_state = "running"
                result = CommandResult(returncode=0, stdout="easyconnect\n", stderr="")
        elif command[:2] == ["/opt/docker/bin/docker", "compose"] and command[-2:] == ["up", "-d"]:
            if self.conflict_on_up:
                result = CommandResult(
                    returncode=1,
                    stdout="",
                    stderr=(
                        'Network easyconnect-docker_default Error response from daemon: network with name '
                        "easyconnect-docker_default already exists\n"
                        'Container easyconnect Error response from daemon: Conflict. The container name "/easyconnect" '
                        'is already in use by container "abc123".'
                    ),
                )
            else:
                result = CommandResult(returncode=0, stdout="", stderr="")
        elif command[:2] == ["/opt/docker/bin/docker", "compose"] and "stop" in command:
            result = CommandResult(returncode=0, stdout="", stderr="")
        elif command[:2] == ["/bin/echo", "ok"]:
            result = CommandResult(returncode=0, stdout="ok\n", stderr="")
        elif command[:1] == ["open"]:
            result = CommandResult(returncode=0, stdout="", stderr="")
        else:
            raise AssertionError(f"Unexpected command: {command}")
        if check and result.returncode != 0:
            raise RuntimeError(f"Command failed ({result.returncode}): {' '.join(command)}\n{result.stderr.strip()}")
        return result


def _profile(*, backend: str = "docker_compose", **connect):
    return Profile(
        name="easyconnect",
        kind="vpn",
        backend=backend,
        docker_bin=Path("/opt/docker/bin/docker"),
        compose_project_dir=Path("/tmp/easyconnect-docker"),
        compose_file=Path("/tmp/easyconnect-docker/compose.yaml"),
        compose_env_file=Path("/tmp/easyconnect-docker/.env"),
        compose_service="easyconnect",
        connect=connect,
    )


class Socks5ProbeServer:
    def __init__(self) -> None:
        self._ready = threading.Event()
        self._stop = threading.Event()
        self.request: tuple[str, int] | None = None
        self.port = 0
        self._thread = threading.Thread(target=self._serve, daemon=True)

    def _recv_exact(self, conn: socket.socket, size: int) -> bytes:
        chunks: list[bytes] = []
        remaining = size
        while remaining > 0:
            chunk = conn.recv(remaining)
            if not chunk:
                raise OSError("unexpected EOF")
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    def _serve(self) -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server.bind(("127.0.0.1", 0))
            server.listen(1)
            self.port = server.getsockname()[1]
            self._ready.set()
            server.settimeout(0.1)
            while not self._stop.is_set():
                try:
                    conn, _addr = server.accept()
                except TimeoutError:
                    continue
                with conn:
                    conn.settimeout(1.0)
                    try:
                        first = conn.recv(1)
                    except TimeoutError:
                        continue
                    if not first:
                        continue
                    self._recv_exact(conn, 2)
                    conn.sendall(b"\x05\x00")
                    header = self._recv_exact(conn, 4)
                    atyp = header[3]
                    if atyp == 0x01:
                        host = socket.inet_ntoa(self._recv_exact(conn, 4))
                    elif atyp == 0x03:
                        length = self._recv_exact(conn, 1)[0]
                        host = self._recv_exact(conn, length).decode("idna")
                    elif atyp == 0x04:
                        host = socket.inet_ntop(socket.AF_INET6, self._recv_exact(conn, 16))
                    else:
                        raise AssertionError(f"Unexpected SOCKS5 address type: {atyp}")
                    port = int.from_bytes(self._recv_exact(conn, 2), "big")
                    self.request = (host, port)
                    conn.sendall(b"\x05\x00\x00\x01" + socket.inet_aton("127.0.0.1") + (0).to_bytes(2, "big"))
                    continue

    def __enter__(self) -> "Socks5ProbeServer":
        self._thread.start()
        self._ready.wait(timeout=1.0)
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self._stop.set()
        self._thread.join(timeout=1.0)


def test_build_backend_returns_docker_compose_backend() -> None:
    config = AppConfig(profiles={"easyconnect": _profile()}, targets={})
    backend = build_backend(config, ComposeRunner(), "easyconnect")
    assert isinstance(backend, DockerComposeBackend)


def test_build_backend_returns_external_proxy_backend() -> None:
    config = AppConfig(profiles={"easyconnect": _profile(backend="external_proxy")}, targets={})
    backend = build_backend(config, ComposeRunner(), "easyconnect")
    assert isinstance(backend, ExternalProxyBackend)


def test_build_backend_returns_router_proxy_backend() -> None:
    config = AppConfig(profiles={"easyconnect": _profile(backend="router_proxy")}, targets={})
    backend = build_backend(config, ComposeRunner(), "easyconnect")
    assert isinstance(backend, RouterProxyBackend)


def test_docker_compose_backend_up_starts_stack_and_opens_login_url() -> None:
    runner = ComposeRunner()
    profile = _profile(login_url="https://127.0.0.1:54530")

    backend = DockerComposeBackend(runner)
    actions = backend.up(profile)

    assert any(command[-2:] == ["up", "-d"] for command in runner.commands)
    assert ["open", "https://127.0.0.1:54530"] in runner.commands
    assert "Started docker compose backend for easyconnect" in actions
    assert "Opened login portal in the default browser" in actions


def test_docker_compose_backend_status_reports_running_service() -> None:
    runner = ComposeRunner(running_services=("easyconnect",))
    profile = _profile(login_url="https://127.0.0.1:54530")

    backend = DockerComposeBackend(runner)
    status = backend.status(profile)

    assert status.app_running is True
    assert status.backend == "docker_compose"
    assert "Login portal: https://127.0.0.1:54530" in status.notes


def test_docker_compose_backend_status_falls_back_to_named_container() -> None:
    runner = ComposeRunner(running_services=(), named_container_state="running")
    profile = _profile(login_url="https://127.0.0.1:54530")

    backend = DockerComposeBackend(runner)
    status = backend.status(profile)

    assert status.app_running is True
    assert ["/opt/docker/bin/docker", "inspect", "-f", "{{.State.Status}}", "easyconnect"] in runner.commands


def test_docker_compose_backend_down_stops_containers() -> None:
    runner = ComposeRunner()
    profile = _profile()

    backend = DockerComposeBackend(runner)
    actions = backend.down(profile)

    assert any("stop" in command for command in runner.commands)
    assert not any(command[-1:] == ["down"] for command in runner.commands)
    assert actions == ["Stopped docker compose containers for easyconnect"]


def test_docker_compose_backend_down_force_uses_zero_timeout() -> None:
    runner = ComposeRunner()
    profile = _profile()

    backend = DockerComposeBackend(runner)
    backend.down(profile, force=True)

    assert any(command[-3:] == ["stop", "-t", "0"] for command in runner.commands)


def test_docker_compose_backend_up_prefers_login_command() -> None:
    runner = ComposeRunner()
    profile = _profile(login_url="https://127.0.0.1:54530", login_command=["/bin/echo", "ok"])

    backend = DockerComposeBackend(runner)
    actions = backend.up(profile)

    assert ["/bin/echo", "ok"] in runner.commands
    assert ["open", "https://127.0.0.1:54530"] not in runner.commands
    assert "Opened login portal via configured login command" in actions


def test_docker_compose_backend_up_reuses_running_named_container() -> None:
    runner = ComposeRunner(running_services=(), named_container_state="running")
    profile = _profile(login_url="https://127.0.0.1:54530")

    backend = DockerComposeBackend(runner)
    actions = backend.up(profile)

    assert any(command[:2] == ["/opt/docker/bin/docker", "inspect"] for command in runner.commands)
    assert not any(command[-2:] == ["up", "-d"] for command in runner.commands)
    assert "Docker compose backend already running for easyconnect" in actions


def test_docker_compose_backend_up_recovers_from_compose_conflict_by_starting_named_container() -> None:
    runner = ComposeRunner(running_services=(), named_container_state="exited", conflict_on_up=True)
    profile = _profile(login_url="https://127.0.0.1:54530")

    backend = DockerComposeBackend(runner)
    actions = backend.up(profile)

    assert any(command[-2:] == ["up", "-d"] for command in runner.commands)
    assert ["/opt/docker/bin/docker", "start", "easyconnect"] in runner.commands
    assert "Started existing docker container easyconnect" in actions


def test_docker_compose_backend_status_can_probe_target_via_socks5_proxy() -> None:
    runner = ComposeRunner(running_services=("easyconnect",))
    with Socks5ProbeServer() as proxy:
        profile = _profile(
            socks_proxy_host="127.0.0.1",
            socks_proxy_port=proxy.port,
        )
        profile.probes = [Probe(host="login.cluster.internal", port=22, kind="ssh")]

        backend = DockerComposeBackend(runner)
        status = backend.status(profile)

    assert status.app_running is True
    assert status.tunnel_ready is True
    assert proxy.request == ("login.cluster.internal", 22)
    assert f"Target probes run through SOCKS5 proxy 127.0.0.1:{proxy.port}" in status.notes


def test_external_proxy_backend_status_can_probe_target_via_socks5_proxy() -> None:
    runner = ComposeRunner()
    with Socks5ProbeServer() as proxy:
        profile = _profile(
            backend="external_proxy",
            socks_proxy_host="127.0.0.1",
            socks_proxy_port=proxy.port,
        )
        profile.probes = [Probe(host="login.cluster.internal", port=22, kind="ssh")]

        backend = ExternalProxyBackend(runner)
        status = backend.status(profile)

    assert status.app_running is True
    assert status.tunnel_ready is True
    assert proxy.request == ("login.cluster.internal", 22)
    assert any("External proxy backend is managed outside AutoSimLab" in note for note in status.notes)


def test_router_proxy_backend_down_is_noop() -> None:
    backend = RouterProxyBackend(ComposeRunner())
    actions = backend.down(_profile(backend="router_proxy", socks_proxy_host="router-proxy", socks_proxy_port=1080))
    assert actions == ["Left externally managed router proxy running for easyconnect"]
