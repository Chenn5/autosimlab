from pathlib import Path

from autosimlab.models import AppConfig, CommandResult, Profile
from autosimlab.vpn import DockerComposeBackend, build_backend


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
        elif command[:2] == ["/opt/docker/bin/docker", "compose"] and command[-1:] == ["down"]:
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


def _profile(**connect):
    return Profile(
        name="easyconnect",
        kind="vpn",
        backend="docker_compose",
        docker_bin=Path("/opt/docker/bin/docker"),
        compose_project_dir=Path("/tmp/easyconnect-docker"),
        compose_file=Path("/tmp/easyconnect-docker/compose.yaml"),
        compose_env_file=Path("/tmp/easyconnect-docker/.env"),
        compose_service="easyconnect",
        connect=connect,
    )


def test_build_backend_returns_docker_compose_backend() -> None:
    config = AppConfig(profiles={"easyconnect": _profile()}, targets={})
    backend = build_backend(config, ComposeRunner(), "easyconnect")
    assert isinstance(backend, DockerComposeBackend)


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


def test_docker_compose_backend_down_stops_stack() -> None:
    runner = ComposeRunner()
    profile = _profile()

    backend = DockerComposeBackend(runner)
    actions = backend.down(profile)

    assert any(command[-1:] == ["down"] for command in runner.commands)
    assert actions == ["Stopped docker compose backend for easyconnect"]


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
