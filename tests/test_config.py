import json
import sqlite3
import threading
import time
from pathlib import Path

import yaml

from autosimlab.automation import RunRepository
from autosimlab.config import load_config, rewrite_machine_local_config_file
from autosimlab.runtime import StateStore
from autosimlab.system import (
    migrated_app_support_file,
    remap_machine_local_text,
    remap_persisted_app_data_path,
    remap_persisted_app_data_payload,
    rewrite_machine_local_text_file,
)


def test_load_config_expands_home(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))

    profiles_path = tmp_path / "profiles.yaml"
    profiles_path.write_text(
        yaml.safe_dump(
            {
                "profiles": {
                    "easyconnect": {
                        "kind": "vpn",
                        "backend": "gui_app",
                        "app_path": "~/Applications/EasyConnect.app",
                    }
                }
            }
        ),
        encoding="utf-8",
    )

    targets_path = tmp_path / "targets.yaml"
    targets_path.write_text(
        yaml.safe_dump(
            {
                "targets": {
                    "clusterA": {
                        "kind": "hpc",
                        "vpn_profile": "easyconnect",
                        "scheduler": "pbs",
                        "submit_root": "~/autosimlab-runs/clusterA",
                        "ssh_alias": "zstu",
                        "submit_command": "qsub",
                        "task_profiles": {
                            "cp2k": "cpu_fullnode_flexible",
                            "gpumd": "gpu_fullnode",
                        },
                    }
                }
            }
        ),
        encoding="utf-8",
    )

    monitoring_path = tmp_path / "monitoring.yaml"
    monitoring_path.write_text(
        yaml.safe_dump(
            {
                "profiles": {
                    "cp2k_aimd_default": {
                        "polling": {"interval_seconds": 45},
                        "progress": {"step_slow_warn_ratio": 2.5},
                        "physics": {"use_total_energy_drift_for_alerts_when": "nve_only"},
                        "cost": {"eta_warn_hours": 12},
                        "fatal_patterns": ["abort"],
                    }
                }
            }
        ),
        encoding="utf-8",
    )

    config = load_config(profiles_path=profiles_path, targets_path=targets_path, monitoring_path=monitoring_path)
    profile = config.profile("easyconnect")
    target = config.target("clusterA")
    monitor = config.monitoring_profile("cp2k_aimd_default")
    assert profile.app_path == home / "Applications" / "EasyConnect.app"
    assert target.scheduler == "pbs"
    assert target.submit_root == "~/autosimlab-runs/clusterA"
    assert target.task_profiles["default"] == "any"
    assert target.task_profiles["cp2k"] == "cpu_fullnode_flexible"
    assert target.task_profiles["gpumd"] == "gpu_fullnode"
    assert monitor.polling["interval_seconds"] == 45
    assert monitor.physics["use_total_energy_drift_for_alerts_when"] == "nve_only"
    assert monitor.fatal_patterns == ["abort"]


def test_load_config_parses_easyconnect_socks_compose_backend(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))

    profiles_path = tmp_path / "profiles.yaml"
    profiles_path.write_text(
        yaml.safe_dump(
            {
                "profiles": {
                    "easyconnect": {
                        "kind": "vpn",
                        "backend": "docker_compose",
                        "docker_bin": "~/Applications/DockerBin/docker",
                        "compose_project_dir": "~/easyconnect-docker",
                        "compose_file": "~/easyconnect-docker/compose.yaml",
                        "compose_env_file": "~/easyconnect-docker/.env",
                        "compose_service": "easyconnect",
                        "connect": {
                            "socks_proxy_host": "127.0.0.1",
                            "socks_proxy_port": 1080,
                        },
                    }
                }
            }
        ),
        encoding="utf-8",
    )

    targets_path = tmp_path / "targets.yaml"
    targets_path.write_text(yaml.safe_dump({"targets": {}}), encoding="utf-8")
    monitoring_path = tmp_path / "monitoring.yaml"
    monitoring_path.write_text(yaml.safe_dump({"profiles": {}}), encoding="utf-8")

    config = load_config(profiles_path=profiles_path, targets_path=targets_path, monitoring_path=monitoring_path)
    profile = config.profile("easyconnect")

    assert profile.backend == "docker_compose"
    assert profile.docker_bin == home / "Applications" / "DockerBin" / "docker"
    assert profile.compose_project_dir == home / "easyconnect-docker"
    assert profile.compose_file == home / "easyconnect-docker" / "compose.yaml"
    assert profile.compose_env_file == home / "easyconnect-docker" / ".env"
    assert profile.compose_service == "easyconnect"
    assert profile.connect["socks_proxy_host"] == "127.0.0.1"
    assert profile.connect["socks_proxy_port"] == 1080


def test_load_config_parses_hillstone_socks_compose_backend(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))

    profiles_path = tmp_path / "profiles.yaml"
    profiles_path.write_text(
        yaml.safe_dump(
            {
                "profiles": {
                    "hillstone": {
                        "kind": "vpn",
                        "backend": "docker_compose",
                        "docker_bin": "~/Applications/DockerBin/docker",
                        "compose_project_dir": "~/hillstone-docker",
                        "compose_file": "~/hillstone-docker/compose.yaml",
                        "compose_env_file": "~/hillstone-docker/.env",
                        "compose_service": "scvpn",
                        "connect": {
                            "socks_proxy_host": "127.0.0.1",
                            "socks_proxy_port": 1080,
                        },
                    }
                }
            }
        ),
        encoding="utf-8",
    )

    targets_path = tmp_path / "targets.yaml"
    targets_path.write_text(yaml.safe_dump({"targets": {}}), encoding="utf-8")
    monitoring_path = tmp_path / "monitoring.yaml"
    monitoring_path.write_text(yaml.safe_dump({"profiles": {}}), encoding="utf-8")

    config = load_config(profiles_path=profiles_path, targets_path=targets_path, monitoring_path=monitoring_path)
    profile = config.profile("hillstone")

    assert profile.backend == "docker_compose"
    assert profile.docker_bin == home / "Applications" / "DockerBin" / "docker"
    assert profile.compose_project_dir == home / "hillstone-docker"
    assert profile.compose_file == home / "hillstone-docker" / "compose.yaml"
    assert profile.compose_env_file == home / "hillstone-docker" / ".env"
    assert profile.compose_service == "scvpn"
    assert profile.connect["socks_proxy_host"] == "127.0.0.1"
    assert profile.connect["socks_proxy_port"] == 1080


def test_load_config_remaps_restored_absolute_vpn_compose_paths_into_current_home(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "restored-home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))

    profiles_path = tmp_path / "profiles.yaml"
    profiles_path.write_text(
        yaml.safe_dump(
            {
                "profiles": {
                    "easyconnect": {
                        "kind": "vpn",
                        "backend": "docker_compose",
                        "compose_project_dir": "/Users/chenn/easyconnect-docker",
                        "compose_file": "/Users/chenn/easyconnect-docker/compose.yaml",
                        "compose_env_file": "/Users/chenn/easyconnect-docker/.env",
                        "compose_service": "easyconnect",
                    },
                    "hillstone": {
                        "kind": "vpn",
                        "backend": "docker_compose",
                        "compose_project_dir": "/Users/chenn/hillstone-docker",
                        "compose_file": "/Users/chenn/hillstone-docker/compose.yaml",
                        "compose_env_file": "/Users/chenn/hillstone-docker/.env",
                        "compose_service": "scvpn",
                    },
                }
            }
        ),
        encoding="utf-8",
    )

    targets_path = tmp_path / "targets.yaml"
    targets_path.write_text(yaml.safe_dump({"targets": {}}), encoding="utf-8")
    monitoring_path = tmp_path / "monitoring.yaml"
    monitoring_path.write_text(yaml.safe_dump({"profiles": {}}), encoding="utf-8")

    config = load_config(profiles_path=profiles_path, targets_path=targets_path, monitoring_path=monitoring_path)

    easyconnect = config.profile("easyconnect")
    hillstone = config.profile("hillstone")
    assert easyconnect.compose_project_dir == home / "easyconnect-docker"
    assert easyconnect.compose_file == home / "easyconnect-docker" / "compose.yaml"
    assert easyconnect.compose_env_file == home / "easyconnect-docker" / ".env"
    assert hillstone.compose_project_dir == home / "hillstone-docker"
    assert hillstone.compose_file == home / "hillstone-docker" / "compose.yaml"
    assert hillstone.compose_env_file == home / "hillstone-docker" / ".env"


def test_rewrite_machine_local_config_file_updates_restored_vpn_compose_paths(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "restored-home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))

    profiles_path = tmp_path / "profiles.yaml"
    profiles_path.write_text(
        yaml.safe_dump(
            {
                "profiles": {
                    "easyconnect": {
                        "kind": "vpn",
                        "backend": "docker_compose",
                        "compose_project_dir": "/Users/chenn/easyconnect-docker",
                        "compose_file": "/Users/chenn/easyconnect-docker/compose.yaml",
                        "compose_env_file": "/Users/chenn/easyconnect-docker/.env",
                    }
                }
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    changed = rewrite_machine_local_config_file(profiles_path)

    assert changed is True
    payload = yaml.safe_load(profiles_path.read_text(encoding="utf-8"))
    assert payload["profiles"]["easyconnect"]["compose_project_dir"] == str(home / "easyconnect-docker")
    assert payload["profiles"]["easyconnect"]["compose_file"] == str(home / "easyconnect-docker" / "compose.yaml")
    assert payload["profiles"]["easyconnect"]["compose_env_file"] == str(home / "easyconnect-docker" / ".env")


def test_rewrite_machine_local_config_file_can_canonicalize_paths_to_tilde(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "restored-home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))

    profiles_path = tmp_path / "profiles.yaml"
    profiles_path.write_text(
        yaml.safe_dump(
            {
                "profiles": {
                    "easyconnect": {
                        "kind": "vpn",
                        "backend": "docker_compose",
                        "compose_project_dir": str(home / "easyconnect-docker"),
                        "compose_file": str(home / "easyconnect-docker" / "compose.yaml"),
                        "compose_env_file": str(home / "easyconnect-docker" / ".env"),
                    }
                }
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    changed = rewrite_machine_local_config_file(profiles_path, prefer_tilde=True)

    assert changed is True
    payload = yaml.safe_load(profiles_path.read_text(encoding="utf-8"))
    assert payload["profiles"]["easyconnect"]["compose_project_dir"] == "~/easyconnect-docker"
    assert payload["profiles"]["easyconnect"]["compose_file"] == "~/easyconnect-docker/compose.yaml"
    assert payload["profiles"]["easyconnect"]["compose_env_file"] == "~/easyconnect-docker/.env"


def test_remap_machine_local_text_rewrites_old_home_prefix_into_current_home(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "restored-home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))

    rendered = remap_machine_local_text(
        "EC_STATE_FILE=/Users/chenn/.easyconn\nCOMPOSE_DIR=/Users/chenn/easyconnect-docker\n",
        source_home="/Users/chenn",
    )

    assert rendered == (
        f"EC_STATE_FILE={home / '.easyconn'}\n"
        f"COMPOSE_DIR={home / 'easyconnect-docker'}\n"
    )


def test_remap_machine_local_text_can_canonicalize_home_prefix_to_tilde(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "restored-home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))

    rendered = remap_machine_local_text(
        f"EC_STATE_FILE={home / '.easyconn'}\nCOMPOSE_DIR={home / 'easyconnect-docker'}\n",
        prefer_tilde=True,
    )

    assert rendered == "EC_STATE_FILE=~/.easyconn\nCOMPOSE_DIR=~/easyconnect-docker\n"


def test_rewrite_machine_local_text_file_updates_restored_compose_env_paths(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "restored-home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))

    env_path = tmp_path / ".env"
    env_path.write_text(
        "EC_STATE_FILE=/Users/chenn/.easyconn\n"
        "EXTRA_STATE=/Users/chenn/.easyconn-test\n",
        encoding="utf-8",
    )

    changed = rewrite_machine_local_text_file(env_path, source_home="/Users/chenn")

    assert changed is True
    assert env_path.read_text(encoding="utf-8") == (
        f"EC_STATE_FILE={home / '.easyconn'}\n"
        f"EXTRA_STATE={home / '.easyconn-test'}\n"
    )


def test_rewrite_machine_local_text_file_can_canonicalize_paths_to_tilde(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "restored-home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))

    env_path = tmp_path / ".env"
    env_path.write_text(
        f"EC_STATE_FILE={home / '.easyconn'}\n"
        f"EXTRA_STATE={home / '.easyconn-test'}\n",
        encoding="utf-8",
    )

    changed = rewrite_machine_local_text_file(env_path, prefer_tilde=True)

    assert changed is True
    assert env_path.read_text(encoding="utf-8") == (
        "EC_STATE_FILE=~/.easyconn\n"
        "EXTRA_STATE=~/.easyconn-test\n"
    )


def test_load_config_parses_router_proxy_backend(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))

    profiles_path = tmp_path / "profiles.yaml"
    profiles_path.write_text(
        yaml.safe_dump(
            {
                "profiles": {
                    "router_proxy": {
                        "kind": "vpn",
                        "backend": "router_proxy",
                        "connect": {
                            "socks_proxy_host": "router-proxy",
                            "socks_proxy_port": 1080,
                        },
                    }
                }
            }
        ),
        encoding="utf-8",
    )

    targets_path = tmp_path / "targets.yaml"
    targets_path.write_text(yaml.safe_dump({"targets": {}}), encoding="utf-8")
    monitoring_path = tmp_path / "monitoring.yaml"
    monitoring_path.write_text(yaml.safe_dump({"profiles": {}}), encoding="utf-8")

    config = load_config(profiles_path=profiles_path, targets_path=targets_path, monitoring_path=monitoring_path)
    profile = config.profile("router_proxy")

    assert profile.backend == "router_proxy"
    assert profile.connect["socks_proxy_host"] == "router-proxy"
    assert profile.connect["socks_proxy_port"] == 1080


def test_app_support_config_root_prefers_explicit_config_root(tmp_path: Path, monkeypatch) -> None:
    explicit_root = tmp_path / "container-config" / "net"
    monkeypatch.setenv("AUTOSIMLAB_CONFIG_ROOT", str(explicit_root))

    from autosimlab.config import app_support_config_root

    assert app_support_config_root() == explicit_root


def test_state_store_migrates_legacy_app_support_file(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("autosimlab.system.APP_SUPPORT_ROOT", tmp_path)
    legacy_path = tmp_path / "netbroker" / "state.json"
    legacy_path.parent.mkdir(parents=True, exist_ok=True)
    legacy_path.write_text(json.dumps({"last_target": {"target": "alpha"}}), encoding="utf-8")

    migrated_path = migrated_app_support_file("state.json")
    store = StateStore(path=migrated_path)

    assert migrated_path == tmp_path / "autosimlab" / "state.json"
    assert migrated_path.exists()
    assert store.load()["last_target"]["target"] == "alpha"


def test_migrated_app_support_file_uses_autosimlab_data_root_env(tmp_path: Path, monkeypatch) -> None:
    data_root = tmp_path / "var" / "autosimlab"
    monkeypatch.setenv("AUTOSIMLAB_DATA_ROOT", str(data_root))

    migrated_path = migrated_app_support_file("runs.sqlite3")

    assert migrated_path == data_root / "runs.sqlite3"


def test_remap_persisted_app_data_path_maps_host_app_support_into_current_data_root(tmp_path: Path, monkeypatch) -> None:
    data_root = tmp_path / "var" / "autosimlab"
    monkeypatch.setenv("AUTOSIMLAB_DATA_ROOT", str(data_root))

    mapped = remap_persisted_app_data_path(
        "/Users/chenn/Library/Application Support/autosimlab/runs/run-1/attempts/0000/raw_results"
    )

    assert mapped == str(data_root / "runs" / "run-1" / "attempts" / "0000" / "raw_results")


def test_remap_persisted_app_data_payload_maps_nested_paths(tmp_path: Path, monkeypatch) -> None:
    data_root = tmp_path / "var" / "autosimlab"
    monkeypatch.setenv("AUTOSIMLAB_DATA_ROOT", str(data_root))

    payload = {
        "summary_path": "/Users/chenn/Library/Application Support/autosimlab/runs/run-1/report/summary.json",
        "attempts": [
            {
                "attempt_dir": "/Users/chenn/Library/Application Support/autosimlab/runs/run-1/attempts/0000",
                "raw_results_dir": "/Users/chenn/Library/Application Support/autosimlab/runs/run-1/attempts/0000/raw_results",
            }
        ],
    }

    mapped = remap_persisted_app_data_payload(payload)

    assert mapped == {
        "summary_path": str(data_root / "runs" / "run-1" / "report" / "summary.json"),
        "attempts": [
            {
                "attempt_dir": str(data_root / "runs" / "run-1" / "attempts" / "0000"),
                "raw_results_dir": str(data_root / "runs" / "run-1" / "attempts" / "0000" / "raw_results"),
            }
        ],
    }


def test_state_store_recovers_from_corrupt_json(tmp_path: Path, capsys) -> None:
    path = tmp_path / "state.json"
    path.write_text('{\n  "last_target": {\n    "target": "alpha"\n  }\n}\n}\n', encoding="utf-8")
    store = StateStore(path=path)

    assert store.load() == {}
    assert not path.exists()
    backups = list(tmp_path.glob("state.json.corrupt-*"))
    assert len(backups) == 1
    captured = capsys.readouterr()
    assert "Corrupt state file detected" in captured.err
    assert str(backups[0]) in captured.err

    store.save({"last_target": {"target": "beta"}})
    assert store.load()["last_target"]["target"] == "beta"


def test_state_store_save_stays_valid_under_concurrent_writes(tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "state.json"
    long_store = StateStore(path=path)
    short_store = StateStore(path=path)
    barrier = threading.Barrier(2)
    original_dump = json.dumps

    def slow_dump(payload, handle, *, indent=None, ensure_ascii=True, **kwargs):
        text = original_dump(payload, indent=indent, ensure_ascii=ensure_ascii, **kwargs)
        midpoint = max(1, len(text) // 2)
        handle.write(text[:midpoint])
        handle.flush()
        barrier.wait(timeout=2.0)
        if payload["last_target"]["target"] == "short":
            time.sleep(0.02)
        handle.write(text[midpoint:])

    monkeypatch.setattr("autosimlab.runtime.json.dump", slow_dump)

    long_payload = {
        "last_target": {
            "target": "a-much-longer-target-name",
            "profile": "easyconnect",
            "candidate_utuns": ["utun4", "utun6"],
        }
    }
    short_payload = {
        "last_target": {
            "target": "short",
            "profile": "vpn",
            "candidate_utuns": ["utun6"],
        }
    }

    errors: list[BaseException] = []

    def writer(store: StateStore, payload: dict[str, object]) -> None:
        try:
            store.save(payload)
        except BaseException as exc:  # pragma: no cover - defensive capture for thread failures
            errors.append(exc)

    first = threading.Thread(target=writer, args=(long_store, long_payload))
    second = threading.Thread(target=writer, args=(short_store, short_payload))
    first.start()
    second.start()
    first.join()
    second.join()

    assert not errors
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload == long_payload or payload == short_payload


def test_run_repository_migrates_legacy_database_file(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("autosimlab.system.APP_SUPPORT_ROOT", tmp_path)
    legacy_path = tmp_path / "netbroker" / "runs.sqlite3"
    legacy_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(legacy_path) as conn:
        conn.execute("CREATE TABLE sample (id INTEGER PRIMARY KEY)")
        conn.commit()

    migrated_path = migrated_app_support_file("runs.sqlite3")
    repo = RunRepository(path=migrated_path)

    assert migrated_path == tmp_path / "autosimlab" / "runs.sqlite3"
    assert migrated_path.exists()
    assert repo.path == migrated_path


def test_load_config_prefers_local_app_support_files(tmp_path: Path, monkeypatch) -> None:
    project_root = tmp_path / "project"
    project_config = project_root / "config" / "net"
    project_config.mkdir(parents=True)
    (project_config / "profiles.yaml").write_text(
        yaml.safe_dump(
            {
                "profiles": {
                    "easyconnect": {
                        "kind": "vpn",
                        "backend": "gui_app",
                        "app_path": "/Applications/Project EasyConnect.app",
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    (project_config / "targets.yaml").write_text(
        yaml.safe_dump(
            {
                "targets": {
                    "clusterA": {
                        "kind": "hpc",
                        "vpn_profile": "easyconnect",
                        "scheduler": "pbs",
                        "submit_root": "~/autosimlab-runs/project",
                        "ssh_alias": "project-cluster",
                        "submit_command": "qsub",
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    (project_config / "monitoring.yaml").write_text(
        yaml.safe_dump({"profiles": {"cp2k_aimd_default": {"polling": {"interval_seconds": 60}}}}),
        encoding="utf-8",
    )

    app_support_root = tmp_path / "app-support"
    local_config = app_support_root / "autosimlab" / "config" / "net"
    local_config.mkdir(parents=True)
    (local_config / "profiles.yaml").write_text(
        yaml.safe_dump(
            {
                "profiles": {
                    "easyconnect": {
                        "kind": "vpn",
                        "backend": "gui_app",
                        "app_path": "/Applications/Local EasyConnect.app",
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    (local_config / "targets.yaml").write_text(
        yaml.safe_dump(
            {
                "targets": {
                    "clusterA": {
                        "kind": "hpc",
                        "vpn_profile": "easyconnect",
                        "scheduler": "slurm",
                        "submit_root": "~/autosimlab-runs/local",
                        "ssh_alias": "local-cluster",
                        "submit_command": "sbatch",
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    (local_config / "monitoring.yaml").write_text(
        yaml.safe_dump({"profiles": {"cp2k_aimd_default": {"polling": {"interval_seconds": 15}}}}),
        encoding="utf-8",
    )

    monkeypatch.setattr("autosimlab.config.PROJECT_ROOT", project_root)
    monkeypatch.setattr("autosimlab.config.PROJECT_CONFIG_ROOT", project_config)
    monkeypatch.setattr("autosimlab.config.DEFAULT_PROFILES_PATH", project_config / "profiles.yaml")
    monkeypatch.setattr("autosimlab.config.DEFAULT_TARGETS_PATH", project_config / "targets.yaml")
    monkeypatch.setattr("autosimlab.config.DEFAULT_MONITORING_PATH", project_config / "monitoring.yaml")
    monkeypatch.setattr("autosimlab.system.APP_SUPPORT_ROOT", app_support_root)

    config = load_config()

    assert str(config.profile("easyconnect").app_path) == "/Applications/Local EasyConnect.app"
    assert config.target("clusterA").scheduler == "slurm"
    assert config.target("clusterA").submit_root == "~/autosimlab-runs/local"
    assert config.monitoring_profile("cp2k_aimd_default").polling["interval_seconds"] == 15
