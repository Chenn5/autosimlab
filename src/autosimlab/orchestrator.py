from __future__ import annotations

import datetime as dt
import re
import shlex
from dataclasses import replace
from pathlib import Path

from .config import load_config
from .models import AppConfig, EnsureResult, ProfileStatus, SubmissionResult, Target
from .runtime import StateStore
from .scheduler import SchedulerSnapshot, build_remote_probe_command, infer_scheduler, parse_snapshot
from .sshconfig import SSHAliasResolution, resolve_ssh_alias
from .system import CommandRunner
from .vpn import build_backend, is_ip_literal, proxy_ssh_options


class AutoSimLabBroker:
    def __init__(
        self,
        *,
        config: AppConfig | None = None,
        runner: CommandRunner | None = None,
        state: StateStore | None = None,
    ) -> None:
        self.config = config or load_config()
        self.runner = runner or CommandRunner()
        self.state = state or StateStore()
        self._ssh_resolution_cache: dict[str, SSHAliasResolution] = {}

    def hpc_target_names(self) -> list[str]:
        return sorted(
            target.name
            for target in self.config.targets.values()
            if target.kind == "hpc"
        )

    def doctor(self) -> dict[str, object]:
        report: dict[str, object] = {
            "profiles": {},
            "targets": {},
        }

        for name, profile in self.config.profiles.items():
            if profile.kind != "vpn":
                continue
            backend = build_backend(self.config, self.runner, name)
            report["profiles"][name] = backend.status(profile)

        for name, target in self.config.targets.items():
            runtime_target = self._runtime_target(target)
            backend = build_backend(self.config, self.runner, target.vpn_profile)
            target_status = backend.status(self.config.profile(target.vpn_profile), target=runtime_target)
            report["targets"][name] = {
                "vpn_profile": target.vpn_profile,
                "ssh_alias": target.ssh_alias,
                "resolved_login_host": runtime_target.login_host,
                "resolved_login_port": runtime_target.login_port,
                "identities": runtime_target.all_rule_identities(),
                "tunnel_ready": target_status.tunnel_ready,
                "reachable": target_status.reachable,
            }

        return report

    def profile_status(self, profile_name: str, *, target: Target | None = None) -> ProfileStatus:
        profile = self.config.profile(profile_name)
        backend = build_backend(self.config, self.runner, profile_name)
        return backend.status(profile, target=self._runtime_target(target) if target else None)

    def ensure(self, target_name: str, *, timeout: float = 15.0) -> EnsureResult:
        target = self._runtime_target(self.config.target(target_name))
        profile = self.config.profile(target.vpn_profile)
        backend = build_backend(self.config, self.runner, profile.name)
        actions: list[str] = []

        placeholders = self._placeholder_values(target_name)
        if placeholders:
            return EnsureResult(
                ok=False,
                target=target_name,
                profile=profile.name,
                actions=["Configuration placeholders detected"],
                message="Update these values before using ensure: " + ", ".join(placeholders),
            )

        status = backend.status(profile, target=target)
        if status.tunnel_ready:
            actions.append(f"{profile.name} already reaches {target_name}")
            self._save_last_target(target_name, profile.name, status)
            return EnsureResult(ok=True, target=target_name, profile=profile.name, actions=actions)

        actions.extend(backend.up(profile))
        status = backend.wait_until_ready(profile, target=target, timeout=timeout)
        if status.tunnel_ready:
            actions.append(f"{profile.name} is ready for {target_name}")
            self._save_last_target(target_name, profile.name, status)
            return EnsureResult(ok=True, target=target_name, profile=profile.name, actions=actions)

        repairs = self._repair_routes(target, status)
        actions.extend(repairs)
        status = backend.wait_until_ready(profile, target=target, timeout=5.0)
        if status.tunnel_ready:
            actions.append(f"{profile.name} became reachable after route repair")
            self._save_last_target(target_name, profile.name, status)
            return EnsureResult(
                ok=True,
                target=target_name,
                profile=profile.name,
                actions=actions,
                route_repairs=repairs,
            )

        message = (
            f"{profile.name} did not become ready for {target_name}. "
            "Check the VPN session/container state or fill resource_ips for route repair."
        )
        return EnsureResult(
            ok=False,
            target=target_name,
            profile=profile.name,
            actions=actions,
            route_repairs=repairs,
            message=message,
        )

    def down(self, name: str | None = None, *, force: bool = False) -> list[str]:
        targets = self.config.targets
        profile_name = name
        if name in targets:
            profile_name = targets[name].vpn_profile
        actions: list[str] = []
        profile_names = [profile_name] if profile_name else [p.name for p in self.config.profiles.values() if p.kind == "vpn"]
        for current_name in profile_names:
            if current_name is None:
                continue
            profile = self.config.profile(current_name)
            backend = build_backend(self.config, self.runner, current_name)
            actions.extend(backend.down(profile, force=force))
        return actions

    def build_login_command(self, target_name: str, account: str = "default", extra: list[str] | None = None) -> list[str]:
        target = self.config.target(target_name)
        if target.kind != "hpc":
            raise RuntimeError(f"Target {target_name} is not an HPC target")
        runtime_target = self._runtime_target(target)
        username = self._resolved_username(target, account=account)
        command = ["ssh"]
        command.extend(self._proxy_ssh_options(target))
        if target.ssh_alias:
            if username:
                command.extend(["-l", username])
            command.append(target.ssh_alias)
        else:
            if not runtime_target.login_host:
                raise RuntimeError(f"Target {target_name} missing login_host")
            if username:
                command.extend(["-l", username])
            if runtime_target.login_port:
                command.extend(["-p", str(runtime_target.login_port)])
            command.append(runtime_target.login_host)
        if extra:
            command.extend(extra)
        return command

    def build_submit_command(self, target_name: str, scheduler_args: list[str], account: str = "default") -> list[str]:
        target = self.config.target(target_name)
        if not target.submit_command:
            raise RuntimeError(f"Target {target_name} missing submit_command")
        remote_command = " ".join(shlex.quote(arg) for arg in [target.submit_command, *scheduler_args])
        return self.build_login_command(target_name, account=account, extra=[remote_command])

    def submit_task_directory(
        self,
        target_name: str,
        local_dir: Path,
        *,
        queue: str | None = None,
        job_name: str | None = None,
        account: str = "default",
        timestamp: str | None = None,
    ) -> SubmissionResult:
        target = self.config.target(target_name)
        if target.kind != "hpc":
            raise RuntimeError(f"Target {target_name} is not an HPC target")
        if not target.submit_root:
            raise RuntimeError(f"Target {target_name} missing submit_root")
        self._validate_remote_root(target.submit_root)

        local_dir = Path(local_dir)
        if not local_dir.exists() or not local_dir.is_dir():
            raise RuntimeError(f"Local task directory not found: {local_dir}")

        scheduler = infer_scheduler(target.submit_command, target.scheduler)
        script_name = _expected_submit_script_name(scheduler)
        script_path = local_dir / script_name
        if not script_path.exists():
            raise RuntimeError(
                f"Task directory missing expected submit script {script_name} for target {target_name}"
            )

        ensured = self.ensure(target_name)
        if not ensured.ok:
            raise RuntimeError(ensured.message or f"Could not prepare {target_name}")

        snapshot = self.scheduler_snapshot(target_name, account=account)
        queue_names = {item.name for item in snapshot.queues}
        selected_queue = queue or _recommended_queue_name(snapshot)
        if not selected_queue:
            raise RuntimeError(f"Could not determine a submission queue for {target_name}")
        if selected_queue not in queue_names:
            raise RuntimeError(f"Queue {selected_queue!r} is not available on {target_name}")

        normalized_job_name = _normalize_job_name(job_name or local_dir.name)
        stamp = timestamp or dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        remote_dir = _join_remote_path(target.submit_root, f"{stamp}-{normalized_job_name}")
        remote_script = _join_remote_path(remote_dir, script_name)

        mkdir_command = self.build_login_command(
            target_name,
            account=account,
            extra=[f"mkdir -p {remote_dir}"],
        )
        mkdir_result = self.runner.run(mkdir_command)
        if mkdir_result.returncode != 0:
            detail = (mkdir_result.stderr or mkdir_result.stdout).strip() or f"exit {mkdir_result.returncode}"
            raise RuntimeError(f"Could not create remote directory {remote_dir}: {detail}")

        sync_command = self.build_sync_command(
            target_name,
            local_path=_sync_source_path(local_dir),
            remote_path=_sync_dest_path(remote_dir),
            account=account,
        )
        sync_result = self.runner.run(sync_command)
        if sync_result.returncode != 0:
            detail = (sync_result.stderr or sync_result.stdout).strip() or f"exit {sync_result.returncode}"
            raise RuntimeError(f"Could not upload task directory to {remote_dir}: {detail}")

        remote_submit = (
            f"cd {_shell_remote_arg(remote_dir)} && "
            + " ".join(
                _shell_remote_arg(arg)
                for arg in [target.submit_command, *_queue_submit_args(scheduler, selected_queue), script_name]
            )
        )
        submit_command = self.build_login_command(target_name, account=account, extra=[remote_submit])
        submit_result = self.runner.run(submit_command)
        if submit_result.returncode != 0:
            detail = (submit_result.stderr or submit_result.stdout).strip() or f"exit {submit_result.returncode}"
            raise RuntimeError(f"Scheduler submit failed for {target_name}: {detail}")

        job_id = _parse_submit_job_id(scheduler, submit_result.stdout or submit_result.stderr)
        return SubmissionResult(
            target=target_name,
            scheduler=scheduler,
            queue=selected_queue,
            job_name=normalized_job_name,
            job_id=job_id,
            remote_dir=remote_dir,
            submit_command=shlex.join(submit_command),
        )

    def build_scheduler_probe_command(self, target_name: str, account: str = "default") -> list[str]:
        target = self.config.target(target_name)
        if target.kind != "hpc":
            raise RuntimeError(f"Target {target_name} is not an HPC target")
        scheduler = infer_scheduler(target.submit_command, target.scheduler)
        remote_command = build_remote_probe_command(scheduler)
        return self.build_login_command(target_name, account=account, extra=[remote_command])

    def scheduler_snapshot(
        self,
        target_name: str,
        *,
        account: str = "default",
        timeout: float = 30.0,
    ) -> SchedulerSnapshot:
        target = self.config.target(target_name)
        if target.kind != "hpc":
            raise RuntimeError(f"Target {target_name} is not an HPC target")
        scheduler = infer_scheduler(target.submit_command, target.scheduler)
        command = self.build_scheduler_probe_command(target_name, account=account)
        result = self.runner.run(command, timeout=timeout)
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip() or f"exit {result.returncode}"
            raise RuntimeError(f"Remote scheduler probe failed: {detail}")
        return parse_snapshot(target_name, scheduler, result.stdout)

    def build_sync_command(
        self,
        target_name: str,
        local_path: str,
        remote_path: str,
        account: str = "default",
    ) -> list[str]:
        target = self.config.target(target_name)
        if not target.sync_command:
            raise RuntimeError(f"Target {target_name} missing sync_command")
        runtime_target = self._runtime_target(target)
        username = self._resolved_username(target, account=account)
        remote_host = target.ssh_alias or runtime_target.login_host
        if not remote_host:
            raise RuntimeError(f"Target {target_name} missing ssh_alias or login_host")
        remote_spec = f"{remote_host}:{remote_path}"
        if username:
            remote_spec = f"{username}@{remote_spec}"
        command = shlex.split(target.sync_command)
        command = self._inject_sync_proxy_command(command, target=target, runtime_target=runtime_target)
        return command + [
            local_path,
            remote_spec,
        ]

    def build_fetch_command(
        self,
        target_name: str,
        *,
        remote_path: str,
        local_path: str,
        account: str = "default",
        includes: list[str] | None = None,
    ) -> list[str]:
        target = self.config.target(target_name)
        if not target.sync_command:
            raise RuntimeError(f"Target {target_name} missing sync_command")
        runtime_target = self._runtime_target(target)
        username = self._resolved_username(target, account=account)
        remote_host = target.ssh_alias or runtime_target.login_host
        if not remote_host:
            raise RuntimeError(f"Target {target_name} missing ssh_alias or login_host")
        remote_spec = f"{remote_host}:{remote_path}"
        if username:
            remote_spec = f"{username}@{remote_spec}"
        command = shlex.split(target.sync_command)
        command = self._inject_sync_proxy_command(command, target=target, runtime_target=runtime_target)
        if includes:
            if not command or Path(command[0]).name != "rsync":
                raise RuntimeError("Selective fetch patterns currently require rsync as sync_command")
            command.extend(["--include", "*/"])
            for pattern in includes:
                command.extend(["--include", pattern])
            command.extend(["--exclude", "*"])
        command.extend([remote_spec, local_path])
        return command

    def _proxy_ssh_options(self, target: Target) -> list[str]:
        profile = self.config.profile(target.vpn_profile)
        return proxy_ssh_options(profile)

    def _inject_sync_proxy_command(self, command: list[str], *, target: Target, runtime_target: Target) -> list[str]:
        if not command or Path(command[0]).name != "rsync":
            return command
        if any(
            token == "-e" or token == "--rsh" or token.startswith("--rsh=")
            for token in command
        ):
            return command
        proxy_options = self._proxy_ssh_options(target)
        if not proxy_options:
            return command
        ssh_command = ["ssh"]
        if runtime_target.login_port and not target.ssh_alias:
            ssh_command.extend(["-p", str(runtime_target.login_port)])
        ssh_command.extend(proxy_options)
        return [*command, "-e", shlex.join(ssh_command)]

    def _repair_routes(self, target: Target, status: ProfileStatus) -> list[str]:
        if not status.candidate_utuns or not target.resource_ips:
            return []
        utun = status.candidate_utuns[0]
        actions: list[str] = []
        for ip in target.resource_ips:
            command = ["sudo", "-n", "route", "-n", "add", "-host", ip, "-interface", utun]
            result = self.runner.run(command)
            if result.returncode == 0:
                actions.append(f"Added host route {ip} via {utun}")
            else:
                actions.append(f"Failed host route {ip} via {utun}: {result.stderr.strip() or result.stdout.strip()}")
        return actions

    def _save_last_target(self, target_name: str, profile_name: str, status: ProfileStatus) -> None:
        payload = self.state.load()
        payload["last_target"] = {
            "target": target_name,
            "profile": profile_name,
            "candidate_utuns": status.candidate_utuns,
        }
        self.state.save(payload)

    def _placeholder_values(self, target_name: str) -> list[str]:
        target = self._runtime_target(self.config.target(target_name))
        profile = self.config.profile(target.vpn_profile)
        raw_values = [
            profile.keychain_service or "",
            profile.keychain_account or "",
            profile.connect.get("username", ""),
            profile.connect.get("host", ""),
            profile.connect.get("openconnect_path", ""),
            *(profile.portal_domains or []),
            *(profile.database_domains or []),
            *(profile.sso_domains or []),
            *(profile.download_domains or []),
            *(profile.resource_domains or []),
            profile.test_host or "",
            target.ssh_alias or "",
            target.login_host or "",
            target.test_host or "",
            *(target.resource_domains or []),
        ]
        values = [str(value) for value in raw_values if value is not None]
        markers = ("example.com", "example.org", "example.edu", "YOUR_ACCOUNT", "YOUR_", "FILL_ME")
        return [value for value in values if value and any(marker in value for marker in markers)]

    def _runtime_target(self, target: Target | None) -> Target | None:
        if target is None or target.kind != "hpc" or not target.ssh_alias:
            return target
        if any(marker in target.ssh_alias for marker in ("YOUR_", "example.", "placeholder")):
            return target

        ssh = self._resolve_ssh_alias(target.ssh_alias)
        login_host = target.login_host or ssh.hostname
        login_port = target.login_port or ssh.port or 22
        resource_domains = list(target.resource_domains)
        resource_ips = list(target.resource_ips)

        if login_host:
            if is_ip_literal(login_host):
                if login_host not in resource_ips:
                    resource_ips.append(login_host)
            elif login_host not in resource_domains:
                resource_domains.append(login_host)

        return replace(
            target,
            login_host=login_host,
            login_port=login_port,
            resource_domains=resource_domains,
            resource_ips=resource_ips,
        )

    def _resolve_ssh_alias(self, alias: str) -> SSHAliasResolution:
        if alias not in self._ssh_resolution_cache:
            self._ssh_resolution_cache[alias] = resolve_ssh_alias(self.runner, alias)
        return self._ssh_resolution_cache[alias]

    def _resolved_username(self, target: Target, *, account: str) -> str | None:
        if account in target.accounts:
            return target.accounts[account].username
        if account != "default":
            raise RuntimeError(f"Target {target.name} missing account {account}")
        if target.ssh_alias:
            return self._resolve_ssh_alias(target.ssh_alias).user
        return None

    def _validate_remote_root(self, remote_root: str) -> None:
        if not re.fullmatch(r"[A-Za-z0-9_./~+-]+", remote_root):
            raise RuntimeError(
                "submit_root may only contain letters, numbers, /, ., _, +, -, and ~ in this v1"
            )


def _expected_submit_script_name(scheduler: str) -> str:
    if scheduler == "pbs":
        return "job.pbs"
    if scheduler == "slurm":
        return "job.slurm"
    raise RuntimeError(f"Unsupported scheduler: {scheduler}")


def _normalize_job_name(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", value.strip())
    cleaned = cleaned.strip(".-")
    return cleaned or "job"


def _join_remote_path(base: str, tail: str) -> str:
    left = base.rstrip("/")
    right = tail.lstrip("/")
    if not left:
        return right
    return f"{left}/{right}"


def _sync_source_path(local_dir: Path) -> str:
    return f"{local_dir}/"


def _sync_dest_path(remote_dir: str) -> str:
    return f"{remote_dir}/"


def _queue_submit_args(scheduler: str, queue: str) -> list[str]:
    if scheduler == "pbs":
        return ["-q", queue]
    if scheduler == "slurm":
        return ["-p", queue]
    raise RuntimeError(f"Unsupported scheduler: {scheduler}")


def _shell_remote_arg(value: str) -> str:
    text = str(value)
    if re.fullmatch(r"[A-Za-z0-9_./~+-]+", text):
        return text
    return shlex.quote(text)


def _recommended_queue_name(snapshot: SchedulerSnapshot) -> str | None:
    for recommendation in snapshot.recommendations:
        if recommendation.resource == "any" and recommendation.queue:
            return recommendation.queue
    return None


def _parse_submit_job_id(scheduler: str, output: str) -> str:
    text = output.strip()
    if not text:
        raise RuntimeError("Scheduler returned empty output; could not determine job id")
    if scheduler == "pbs":
        return text.splitlines()[-1].strip().split()[0]
    if scheduler == "slurm":
        match = re.search(r"Submitted batch job (\S+)", text)
        if not match:
            raise RuntimeError(f"Could not parse Slurm job id from output: {text}")
        return match.group(1)
    raise RuntimeError(f"Unsupported scheduler: {scheduler}")


# Legacy compatibility alias for netbroker-era imports.
NetBroker = AutoSimLabBroker
