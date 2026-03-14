from pathlib import Path

import yaml

from netbroker.config import load_config


def test_load_config_expands_home(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))

    profiles_path = tmp_path / "profiles.yaml"
    profiles_path.write_text(
        yaml.safe_dump(
            {
                "profiles": {
                    "clash": {
                        "kind": "clash",
                        "backend": "clash_api",
                        "controller_socket": "/tmp/example.sock",
                        "source_config_path": "~/source.yaml",
                        "managed_config_path": "~/managed.yaml",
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
                        "submit_root": "~/netbroker-runs/clusterA",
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

    config = load_config(profiles_path=profiles_path, targets_path=targets_path)
    clash = config.profile("clash")
    target = config.target("clusterA")
    assert clash.source_config_path == home / "source.yaml"
    assert clash.managed_config_path == home / "managed.yaml"
    assert target.scheduler == "pbs"
    assert target.submit_root == "~/netbroker-runs/clusterA"
    assert target.task_profiles["default"] == "any"
    assert target.task_profiles["cp2k"] == "cpu_fullnode_flexible"
    assert target.task_profiles["gpumd"] == "gpu_fullnode"
