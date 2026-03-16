from __future__ import annotations

from .system import CommandRunner


def has_secret(runner: CommandRunner, service: str | None, account: str | None) -> bool:
    if not service or not account:
        return False
    service = str(service)
    account = str(account)
    result = runner.run(
        ["/usr/bin/security", "find-generic-password", "-a", account, "-s", service, "-w"]
    )
    return result.returncode == 0


def read_secret(runner: CommandRunner, service: str | None, account: str | None) -> str | None:
    if not service or not account:
        return None
    service = str(service)
    account = str(account)
    result = runner.run(
        ["/usr/bin/security", "find-generic-password", "-a", account, "-s", service, "-w"]
    )
    if result.returncode != 0:
        return None
    return result.stdout.strip()
