from __future__ import annotations

from dataclasses import dataclass

from .system import CommandRunner


@dataclass(slots=True)
class SSHAliasResolution:
    alias: str
    hostname: str
    user: str | None = None
    port: int | None = None


def resolve_ssh_alias(runner: CommandRunner, alias: str) -> SSHAliasResolution:
    result = runner.run(["ssh", "-G", alias], check=True)
    values: dict[str, str] = {}
    for raw_line in result.stdout.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        key, _, value = line.partition(" ")
        if not value:
            continue
        values[key.lower()] = value.strip()

    hostname = values.get("hostname")
    if not hostname:
        raise RuntimeError(f"ssh -G {alias!r} did not return a hostname")

    port_value = values.get("port")
    port = int(port_value) if port_value and port_value.isdigit() else None
    return SSHAliasResolution(
        alias=alias,
        hostname=hostname,
        user=values.get("user"),
        port=port,
    )
