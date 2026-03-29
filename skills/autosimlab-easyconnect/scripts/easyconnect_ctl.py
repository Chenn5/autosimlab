#!/usr/bin/env python3
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def _find_repo_root(start: Path) -> Path:
    for candidate in (start, *start.parents):
        if (candidate / "scripts" / "autosimlab-net").exists() and (candidate / "Stop AutoSimLab.command").exists():
            return candidate
    raise RuntimeError("Could not find AutoSimLab repo root from current directory; pass --repo-root")


def _python_bin(repo_root: Path) -> str:
    venv_python = repo_root / ".venv" / "bin" / "python"
    if venv_python.exists():
        return str(venv_python)
    return "python3"


def _bootstrap_repo_src(repo_root: Path) -> None:
    src_root = repo_root / "src"
    if str(src_root) not in sys.path:
        sys.path.insert(0, str(src_root))


def _build_command(args: argparse.Namespace, repo_root: Path) -> list[str]:
    python_bin = _python_bin(repo_root)
    net_cli = repo_root / "scripts" / "autosimlab-net"

    if args.action == "up":
        if args.target:
            return [python_bin, str(net_cli), "ensure", args.target]
        return []

    if args.action == "down":
        command = [python_bin, str(net_cli), "down", args.profile]
        if args.force:
            command.append("--force")
        return command

    if args.action == "doctor":
        command = [python_bin, str(net_cli), "doctor"]
        if args.json:
            command.append("--json")
        return command

    if args.action == "stop-all":
        return [str(repo_root / "Stop AutoSimLab.command")]

    raise RuntimeError(f"Unsupported action: {args.action}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="easyconnect_ctl")
    parser.add_argument("action", choices=["up", "down", "doctor", "stop-all"])
    parser.add_argument("--target", default=None)
    parser.add_argument("--profile", default="easyconnect")
    parser.add_argument("--repo-root", type=Path, default=None)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    return parser


def _run_profile_up(repo_root: Path, profile_name: str) -> int:
    _bootstrap_repo_src(repo_root)
    from autosimlab.config import load_config
    from autosimlab.system import CommandRunner
    from autosimlab.vpn import build_backend

    config = load_config()
    profile = config.profile(profile_name)
    backend = build_backend(config, CommandRunner(), profile_name)

    actions = backend.up(profile)
    for action in actions:
        print(action)

    status = backend.status(profile)
    if status.tunnel_ready:
        print(f"{profile_name} tunnel is reachable")
    else:
        print(f"{profile_name} started without target-specific readiness check")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    repo_root = args.repo_root.resolve() if args.repo_root else _find_repo_root(Path.cwd().resolve())
    command = _build_command(args, repo_root)

    if args.dry_run:
        if args.action == "up" and not args.target:
            print(f"internal profile-up {args.profile}")
        else:
            print(" ".join(command))
        return 0

    if args.action == "up" and not args.target:
        try:
            return _run_profile_up(repo_root, args.profile)
        except Exception as exc:
            print(str(exc), file=sys.stderr)
            return 1

    result = subprocess.run(command, cwd=repo_root)
    return int(result.returncode)


if __name__ == "__main__":
    raise SystemExit(main())
