from pathlib import Path

import yaml

from autosimlab.clash import build_managed_direct_rules, render_managed_config
from autosimlab.config import load_config


def _make_config(tmp_path: Path):
    source = tmp_path / "source.yaml"
    source.write_text(
        yaml.safe_dump(
            {
                "mixed-port": 7890,
                "rules": ["MATCH,noop"],
            }
        ),
        encoding="utf-8",
    )
    profiles = tmp_path / "profiles.yaml"
    profiles.write_text(
        yaml.safe_dump(
            {
                "profiles": {
                    "clash": {
                        "kind": "clash",
                        "backend": "clash_api",
                        "controller_socket": "/tmp/example.sock",
                        "source_config_path": str(source),
                        "managed_config_path": str(tmp_path / "managed.yaml"),
                    },
                    "easyconnect": {
                        "kind": "vpn",
                        "backend": "gui_app",
                        "portal_domains": ["sslvpn.example.org"],
                        "sso_domains": ["sso.example.org"],
                        "resource_domains": ["cluster.example.org"],
                        "resource_ips": ["1.2.3.4"],
                        "test_host": "cluster-probe.example.org",
                        "test_port": 22,
                    },
                }
            }
        ),
        encoding="utf-8",
    )
    targets = tmp_path / "targets.yaml"
    targets.write_text(
        yaml.safe_dump(
            {
                "targets": {
                    "clusterA": {
                        "kind": "hpc",
                        "vpn_profile": "easyconnect",
                        "scheduler": "pbs",
                        "login_host": "cluster.example.org",
                        "resource_cidrs": ["10.0.0.0/8"],
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    return load_config(profiles_path=profiles, targets_path=targets)


def test_build_managed_direct_rules(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    rules = build_managed_direct_rules(config)
    assert "DOMAIN,sslvpn.example.org,DIRECT" in rules
    assert "DOMAIN,sso.example.org,DIRECT" in rules
    assert "DOMAIN,cluster.example.org,DIRECT" in rules
    assert "IP-CIDR,1.2.3.4/32,DIRECT,no-resolve" in rules
    assert "IP-CIDR,10.0.0.0/8,DIRECT,no-resolve" in rules


def test_render_managed_config_prepends_direct_rules(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    path, count = render_managed_config(config)
    rendered = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert count >= 3
    assert rendered["rules"][0].endswith("DIRECT")
    assert rendered["rules"][-1] == "MATCH,noop"


def test_extra_target_identities_are_included(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    rules = build_managed_direct_rules(
        config,
        extra_target_identities={"clusterA": ["192.168.1.9", "internal.example.org"]},
    )
    assert "IP-CIDR,192.168.1.9/32,DIRECT,no-resolve" in rules
    assert "DOMAIN,internal.example.org,DIRECT" in rules
