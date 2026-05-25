from pathlib import Path

import yaml

from autosimlab import container_deploy


def test_sanitize_ssh_config_removes_host_only_directives() -> None:
    text = (
        "Host zstu\n"
        "  UseKeychain yes\n"
        "  ProxyCommand /usr/bin/nc -x 127.0.0.1:1082 -X 5 %h %p\n"
        "  ProxyJump jumpbox\n"
        "  ProxyUseFdpass yes\n"
        "  IdentityFile ~/.ssh/key\n"
        "  UserKnownHostsFile ~/.ssh/known_hosts\n"
    )
    assert container_deploy.sanitize_ssh_config(text) == (
        "Host zstu\n"
        "  IdentityFile /home/autosimlab/.ssh-host/key\n"
        "  UserKnownHostsFile /home/autosimlab/.ssh-host/known_hosts\n"
    )


def test_prepare_container_assets_generates_router_proxy_files(tmp_path: Path, monkeypatch) -> None:
    source_root = tmp_path / "source"
    source_root.mkdir(parents=True, exist_ok=True)
    (source_root / "profiles.yaml").write_text(
        yaml.safe_dump(
            {
                "profiles": {
                    "easyconnect": {
                        "kind": "vpn",
                        "backend": "docker_compose",
                        "portal_domains": ["sslvpn.example.edu"],
                    },
                    "hillstone": {
                        "kind": "vpn",
                        "backend": "docker_compose",
                        "portal_domains": ["hpc.example.org"],
                    },
                }
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (source_root / "targets.yaml").write_text(
        yaml.safe_dump(
            {
                "targets": {
                    "zstu": {
                        "kind": "hpc",
                        "vpn_profile": "easyconnect",
                        "ssh_alias": "zstu",
                        "resource_cidrs": ["10.11.0.0/16"],
                    },
                    "gengzi": {
                        "kind": "hpc",
                        "vpn_profile": "hillstone",
                        "ssh_alias": "gengzi",
                    },
                }
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (source_root / "monitoring.yaml").write_text("profiles: {}\n", encoding="utf-8")
    ssh_config = tmp_path / "ssh_config"
    ssh_config.write_text(
        "Host zstu\n"
        "  UseKeychain yes\n"
        "  ProxyCommand /usr/bin/nc -x 127.0.0.1:1082 -X 5 %h %p\n"
        "Host gengzi\n"
        "  ProxyJump login-proxy\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(container_deploy, "CONTAINER_CONFIG_ROOT", tmp_path / "generated" / "net")
    monkeypatch.setattr(container_deploy, "CONTAINER_SSH_CONFIG_PATH", tmp_path / "generated" / "ssh" / "config")
    monkeypatch.setattr(container_deploy, "CONTAINER_ROUTER_CONFIG_PATH", tmp_path / "generated" / "router" / "sing-box.json")
    monkeypatch.setattr(container_deploy, "CONTAINER_DATA_ROOT", tmp_path / "generated" / "data")

    def resolver(alias: str) -> tuple[str | None, str | None, int | None]:
        mapping = {
            "zstu": ("10.11.101.29", "alice", 22),
            "gengzi": ("192.168.173.1", "bob", 22),
        }
        return mapping[alias]

    assets = container_deploy.prepare_container_assets(
        source_config_root=source_root,
        source_ssh_config=ssh_config,
        alias_resolver=resolver,
    )

    profiles = yaml.safe_load((assets.config_root / "profiles.yaml").read_text(encoding="utf-8"))
    targets = yaml.safe_load((assets.config_root / "targets.yaml").read_text(encoding="utf-8"))
    router = yaml.safe_load((assets.router_config_path).read_text(encoding="utf-8"))

    assert profiles["profiles"]["router_proxy"]["backend"] == "router_proxy"
    assert profiles["profiles"]["router_proxy"]["connect"]["socks_proxy_host"] == "autosimlab-router"
    assert targets["targets"]["zstu"]["vpn_profile"] == "router_proxy"
    assert targets["targets"]["gengzi"]["vpn_profile"] == "router_proxy"
    sanitized_ssh = assets.ssh_config_path.read_text(encoding="utf-8")
    assert "UseKeychain" not in sanitized_ssh
    assert "ProxyCommand" not in sanitized_ssh
    assert "ProxyJump" not in sanitized_ssh
    assert "/home/autosimlab/.ssh-host/known_hosts" in sanitized_ssh
    rules = router["route"]["rules"]
    assert {"ip_cidr": ["10.11.101.29/32", "10.11.0.0/16"], "outbound": "easyconnect"} in rules
    assert {"ip_cidr": ["192.168.173.1/32"], "outbound": "hillstone"} in rules
    assert assets.switched_targets == ["gengzi", "zstu"]


def test_sanitize_ssh_config_rewrites_absolute_home_ssh_paths(monkeypatch) -> None:
    monkeypatch.setenv("HOME", "/Users/tester")
    text = "Host azure\n  IdentityFile /Users/tester/.ssh/id_rsa.pem\n"
    assert container_deploy.sanitize_ssh_config(text) == (
        "Host azure\n"
        "  IdentityFile /home/autosimlab/.ssh-host/id_rsa.pem\n"
        "    UserKnownHostsFile /home/autosimlab/.ssh-host/known_hosts\n"
    )


def test_compose_env_uses_default_base_image(monkeypatch) -> None:
    monkeypatch.delenv("AUTOSIMLAB_BASE_IMAGE", raising=False)
    env = container_deploy._compose_env(dashboard_port=8878)
    assert env["AUTOSIMLAB_BASE_IMAGE"] == container_deploy.DEFAULT_BASE_IMAGE
    assert env["AUTOSIMLAB_HOST_DATA_ROOT"] == str(container_deploy.app_data_root().expanduser().resolve())


def test_compose_env_keeps_explicit_base_image(monkeypatch) -> None:
    monkeypatch.setenv("AUTOSIMLAB_BASE_IMAGE", "env-image")
    env = container_deploy._compose_env(dashboard_port=8878, base_image="arg-image")
    assert env["AUTOSIMLAB_BASE_IMAGE"] == "arg-image"


def test_resolve_build_base_image_prefers_default_when_available(monkeypatch) -> None:
    calls: list[str] = []

    def fake_manifest(image: str, *, env, attempts: int = 3, timeout_seconds: float | None = None) -> tuple[bool, str]:
        calls.append(image)
        return True, ""

    monkeypatch.setattr(container_deploy, "_docker_image_available_locally", lambda image, *, env=None: False)
    monkeypatch.setattr(container_deploy, "_docker_manifest_available", fake_manifest)

    resolved = container_deploy._resolve_build_base_image(requested_base_image=None, env={"TEST": "1"})

    assert resolved == container_deploy.DEFAULT_BASE_IMAGE
    assert calls == [container_deploy.DEFAULT_BASE_IMAGE]


def test_resolve_build_base_image_falls_back_when_default_unavailable(monkeypatch) -> None:
    calls: list[str] = []

    def fake_manifest(image: str, *, env, attempts: int = 3, timeout_seconds: float | None = None) -> tuple[bool, str]:
        calls.append(image)
        if image == container_deploy.DEFAULT_BASE_IMAGE:
            return False, "EOF"
        return True, ""

    monkeypatch.setattr(container_deploy, "_docker_image_available_locally", lambda image, *, env=None: False)
    monkeypatch.setattr(container_deploy, "_docker_manifest_available", fake_manifest)

    resolved = container_deploy._resolve_build_base_image(requested_base_image=None, env={"TEST": "1"})

    assert resolved == container_deploy.FALLBACK_BASE_IMAGES[0]
    assert calls == [container_deploy.DEFAULT_BASE_IMAGE, container_deploy.FALLBACK_BASE_IMAGES[0]]


def test_resolve_build_base_image_prefers_local_image_without_remote_probe(monkeypatch) -> None:
    calls: list[str] = []

    monkeypatch.setattr(
        container_deploy,
        "_docker_image_available_locally",
        lambda image, *, env=None: image == container_deploy.DEFAULT_BASE_IMAGE,
    )
    monkeypatch.setattr(
        container_deploy,
        "_docker_manifest_available",
        lambda image, **kwargs: calls.append(image) or (True, ""),
    )

    resolved = container_deploy._resolve_build_base_image(requested_base_image=None, env={"TEST": "1"})

    assert resolved == container_deploy.DEFAULT_BASE_IMAGE
    assert calls == []


def test_resolve_build_base_image_prefers_local_fallback_before_remote_default(monkeypatch) -> None:
    calls: list[str] = []

    monkeypatch.setattr(
        container_deploy,
        "_docker_image_available_locally",
        lambda image, *, env=None: image == container_deploy.FALLBACK_BASE_IMAGES[0],
    )
    monkeypatch.setattr(
        container_deploy,
        "_docker_manifest_available",
        lambda image, **kwargs: calls.append(image) or (True, ""),
    )

    resolved = container_deploy._resolve_build_base_image(requested_base_image=None, env={"TEST": "1"})

    assert resolved == container_deploy.FALLBACK_BASE_IMAGES[0]
    assert calls == []


def test_manifest_inspect_default_timeout_allows_slow_registry_response() -> None:
    assert container_deploy._manifest_inspect_timeout_seconds({}) == 30.0


def test_docker_manifest_available_times_out_and_returns_reason(monkeypatch) -> None:
    attempts: list[float] = []

    def fake_run(*args, **kwargs):
        attempts.append(kwargs["timeout"])
        raise container_deploy.subprocess.TimeoutExpired(cmd=kwargs["args"] if "args" in kwargs else args[0], timeout=kwargs["timeout"])

    monkeypatch.setattr(container_deploy.subprocess, "run", fake_run)
    monkeypatch.setattr(container_deploy.time, "sleep", lambda _: None)

    ok, reason = container_deploy._docker_manifest_available(
        container_deploy.DEFAULT_BASE_IMAGE,
        env={"TEST": "1"},
        attempts=2,
        timeout_seconds=1.5,
    )

    assert ok is False
    assert reason == "timed out after 1.5s"
    assert attempts == [1.5, 1.5]


def test_managed_host_vpn_profiles_reads_only_supported_hpc_profiles(tmp_path: Path) -> None:
    source_root = tmp_path / "source"
    source_root.mkdir(parents=True, exist_ok=True)
    (source_root / "profiles.yaml").write_text(
        yaml.safe_dump(
            {
                "profiles": {
                    "easyconnect": {"kind": "vpn", "backend": "docker_compose"},
                    "hillstone": {"kind": "vpn", "backend": "docker_compose"},
                    "router_proxy": {"kind": "vpn", "backend": "router_proxy"},
                }
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (source_root / "targets.yaml").write_text(
        yaml.safe_dump(
            {
                "targets": {
                    "zstu": {"kind": "hpc", "vpn_profile": "easyconnect"},
                    "gengzi": {"kind": "hpc", "vpn_profile": "hillstone"},
                    "router_only": {"kind": "hpc", "vpn_profile": "router_proxy"},
                    "not_hpc": {"kind": "db", "vpn_profile": "easyconnect"},
                }
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (source_root / "monitoring.yaml").write_text("profiles: {}\n", encoding="utf-8")

    managed = container_deploy.managed_host_vpn_profiles(source_config_root=source_root)

    assert managed == ["easyconnect", "hillstone"]


def test_compose_up_starts_host_vpn_profiles(monkeypatch) -> None:
    events: list[tuple[str, object]] = []

    monkeypatch.setattr(container_deploy, "_compose_env", lambda **kwargs: {"TEST": "1"})
    monkeypatch.setattr(
        container_deploy,
        "_run",
        lambda cmd, **kwargs: events.append(("run", tuple(cmd))),
    )
    monkeypatch.setattr(
        container_deploy,
        "start_host_vpn_profiles",
        lambda **kwargs: events.append(("start-vpn", None)) or [],
    )
    monkeypatch.setattr(
        container_deploy,
        "start_session_watcher",
        lambda **kwargs: events.append(("watcher", kwargs.get("dashboard_port"))) or True,
    )

    container_deploy.compose_up(
        build=False,
        dashboard_port=8878,
        include_worker=True,
        include_router=True,
        base_image=None,
    )

    assert ("start-vpn", None) in events
    assert ("watcher", 8878) in events


def test_compose_build_only_runs_docker_build(monkeypatch) -> None:
    events: list[tuple[str, object]] = []

    monkeypatch.setattr(container_deploy, "_compose_env", lambda **kwargs: {"TEST": "1"})
    monkeypatch.setattr(
        container_deploy,
        "_resolve_build_base_image",
        lambda **kwargs: "resolved-image",
    )
    monkeypatch.setattr(
        container_deploy,
        "_run",
        lambda cmd, **kwargs: events.append(("run", tuple(cmd), kwargs.get("env", {}).get("AUTOSIMLAB_BASE_IMAGE"))),
    )
    monkeypatch.setattr(
        container_deploy,
        "start_host_vpn_profiles",
        lambda **kwargs: events.append(("start-vpn", None)) or [],
    )
    monkeypatch.setattr(
        container_deploy,
        "start_session_watcher",
        lambda **kwargs: events.append(("watcher", kwargs.get("dashboard_port"))) or True,
    )

    container_deploy.compose_build(dashboard_port=8878, base_image="custom-image")

    assert events == [("run", ("docker", "compose", "build", "autosimlab-core"), "resolved-image")]


def test_build_parser_accepts_build_command() -> None:
    parser = container_deploy.build_parser()

    args = parser.parse_args(["build", "--dashboard-port", "9999", "--base-image", "custom-image"])

    assert args.command == "build"
    assert args.dashboard_port == 9999
    assert args.base_image == "custom-image"


def test_safe_start_host_vpn_profiles_handles_errors(monkeypatch, capsys) -> None:
    monkeypatch.setattr(
        container_deploy,
        "start_host_vpn_profiles",
        lambda **kwargs: (_ for _ in ()).throw(RuntimeError("boom")),
    )

    ok = container_deploy._safe_start_host_vpn_profiles()

    assert ok is False
    captured = capsys.readouterr()
    assert "Could not start host VPN profiles" in captured.out


def test_start_session_watcher_detaches_stdin(tmp_path: Path, monkeypatch) -> None:
    launched: dict[str, object] = {}

    class DummyProcess:
        pid = 4321

    def fake_popen(*args, **kwargs):
        launched["stdin"] = kwargs.get("stdin")
        launched["stdout"] = kwargs.get("stdout")
        launched["stderr"] = kwargs.get("stderr")
        return DummyProcess()

    monkeypatch.setattr(container_deploy, "SESSION_WATCHER_PID_PATH", tmp_path / "watcher.pid")
    monkeypatch.setattr(container_deploy, "SESSION_WATCHER_LOG_PATH", tmp_path / "watcher.log")
    monkeypatch.setattr(container_deploy, "_watcher_alive", lambda: False)
    monkeypatch.setattr(container_deploy.subprocess, "Popen", fake_popen)

    started = container_deploy.start_session_watcher(dashboard_port=8878)

    assert started is True
    assert launched["stdin"] is container_deploy.subprocess.DEVNULL
    assert (tmp_path / "watcher.pid").read_text(encoding="utf-8") == "4321"


def test_watch_session_stops_vpn_after_timeout_when_restart_check_recovers_running_state(monkeypatch) -> None:
    core_states = iter([True, True, False])
    session_states = iter(
        [
            {"seen_heartbeat": True, "timeout_consumed": False},
            {"seen_heartbeat": False, "timeout_consumed": True},
        ]
    )
    running_states = iter([False, True])
    events: list[str] = []

    monkeypatch.setattr(container_deploy, "_core_running", lambda: next(core_states))
    monkeypatch.setattr(
        container_deploy,
        "_session_state",
        lambda **kwargs: next(session_states),
    )
    monkeypatch.setattr(container_deploy, "_safe_start_host_vpn_profiles", lambda: False)
    monkeypatch.setattr(
        container_deploy,
        "_safe_host_vpn_profiles_running",
        lambda **kwargs: next(running_states, False),
    )
    monkeypatch.setattr(
        container_deploy,
        "_safe_stop_host_vpn_profiles",
        lambda: events.append("stop") or True,
    )
    monkeypatch.setattr(container_deploy.time, "sleep", lambda _: None)

    result = container_deploy.watch_session(dashboard_port=8878, poll_interval_seconds=0.01)

    assert result == 0
    assert events == ["stop"]
