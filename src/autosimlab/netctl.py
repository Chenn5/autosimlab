from __future__ import annotations

import argparse
from pathlib import Path

from .config import load_config
from .orchestrator import AutoSimLabBroker
from .system import dumps_pretty


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="autosimlab-net")
    parser.add_argument("--profiles", type=Path, default=None)
    parser.add_argument("--targets", type=Path, default=None)
    parser.add_argument("--json", action="store_true", help="Print JSON output")

    subparsers = parser.add_subparsers(dest="command", required=True)

    doctor_parser = subparsers.add_parser("doctor")
    doctor_parser.add_argument("--json", action="store_true", help="Print JSON output")

    sync_parser = subparsers.add_parser("sync-rules")
    sync_parser.add_argument("--json", action="store_true", help="Print JSON output")
    sync_parser.add_argument("--no-apply", action="store_true", help="Render managed config but do not reload Clash")

    ensure_parser = subparsers.add_parser("ensure")
    ensure_parser.add_argument("--json", action="store_true", help="Print JSON output")
    ensure_parser.add_argument("target")
    ensure_parser.add_argument("--timeout", type=float, default=15.0)
    ensure_parser.add_argument("--no-apply", action="store_true", help="Skip Clash reload")

    down_parser = subparsers.add_parser("down")
    down_parser.add_argument("--json", action="store_true", help="Print JSON output")
    down_parser.add_argument("name", nargs="?")
    down_parser.add_argument("--force", action="store_true")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    json_output = bool(getattr(args, "json", False))
    config = load_config(profiles_path=args.profiles, targets_path=args.targets)
    broker = AutoSimLabBroker(config=config)

    if args.command == "doctor":
        payload = broker.doctor()
        if json_output:
            print(dumps_pretty(payload))
        else:
            _print_doctor(payload)
        return 0

    if args.command == "sync-rules":
        path, count, response = broker.sync_rules(apply_reload=not args.no_apply)
        payload = {"managed_path": path, "managed_rule_count": count, "reload_response": response}
        if json_output:
            print(dumps_pretty(payload))
        else:
            print(f"Managed config: {path}")
            print(f"Managed DIRECT rules: {count}")
            if response is not None:
                print("Clash reload: ok")
        return 0

    if args.command == "ensure":
        result = broker.ensure(args.target, timeout=args.timeout, apply_reload=not args.no_apply)
        if json_output:
            print(dumps_pretty(result))
        else:
            for action in result.actions:
                print(action)
            if result.route_repairs:
                for line in result.route_repairs:
                    print(line)
            if result.message:
                print(result.message)
        return 0 if result.ok else 1

    if args.command == "down":
        actions = broker.down(args.name, force=args.force)
        if json_output:
            print(dumps_pretty(actions))
        else:
            for action in actions:
                print(action)
        return 0

    parser.error(f"Unknown command: {args.command}")
    return 2


def _print_doctor(payload: dict[str, object]) -> None:
    print("Clash:")
    clash = payload.get("clash", {})
    if isinstance(clash, dict) and "error" in clash:
        print(f"  error: {clash['error']}")
    else:
        configs = clash.get("configs", {}) if isinstance(clash, dict) else {}
        tun = configs.get("tun", {}) if isinstance(configs, dict) else {}
        print(f"  tun enabled: {tun.get('enable')}")
        print(f"  tun device: {tun.get('device')}")
        print(f"  mixed-port: {configs.get('mixed-port')}")

    print("Profiles:")
    profiles = payload.get("profiles", {})
    if isinstance(profiles, dict):
        for name, status in profiles.items():
            print(f"  {name}:")
            print(f"    app_running: {status.app_running}")
            print(f"    stored_credentials: {status.stored_credentials}")
            print(f"    tunnel_ready: {status.tunnel_ready}")
            print(f"    candidate_utuns: {', '.join(status.candidate_utuns) or '-'}")
            for probe in status.reachable:
                outcome = "ok" if probe.reachable else f"fail ({probe.error})"
                print(f"    probe {probe.host}:{probe.port} -> {outcome}")

    print(f"Managed DIRECT rules: {payload.get('managed_rule_count', 0)}")
