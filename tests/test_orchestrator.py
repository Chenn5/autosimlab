import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from autosimlab.models import AppConfig, CommandResult, EnsureResult, Profile, Target
from autosimlab.orchestrator import AutoSimLabBroker


PBS_SNAPSHOT = "\n".join(
    [
        "__AUTOSIMLAB_SECTION__:QUEUES",
        json.dumps(
            {
                "Queue": {
                    "cpuq": {
                        "queue_type": "Execution",
                        "enabled": True,
                        "started": True,
                        "state_count": "Queued:3 Running:2",
                    },
                    "gpuq": {
                        "queue_type": "Execution",
                        "enabled": True,
                        "started": True,
                        "state_count": "Queued:5 Running:4",
                        "resources_max": {"ngpus": 4},
                    },
                }
            }
        ),
        "__AUTOSIMLAB_SECTION__:NODES",
        json.dumps(
            {
                "nodes": {
                    "cpu01": {
                        "state": "free",
                        "resources_available": {"ncpus": 32, "Qlist": "cpuq"},
                        "resources_assigned": {"ncpus": 0},
                    },
                    "cpu02": {
                        "state": "job-exclusive",
                        "resources_available": {"ncpus": 32, "Qlist": "cpuq"},
                        "resources_assigned": {"ncpus": 32},
                    },
                    "gpu01": {
                        "state": "job-exclusive",
                        "resources_available": {"ncpus": 64, "ngpus": 4, "Qlist": "gpuq"},
                        "resources_assigned": {"ncpus": 64, "ngpus": 4},
                    },
                    "gpu02": {
                        "state": "free",
                        "resources_available": {"ncpus": 64, "ngpus": 4, "Qlist": "gpuq"},
                        "resources_assigned": {"ncpus": 0, "ngpus": 0},
                    },
                }
            }
        ),
    ]
)


class FakeRunner:
    def __init__(self) -> None:
        self.commands: list[list[str]] = []

    def run(self, args, *, check=False, input_text=None, timeout=None):
        command = list(args)
        self.commands.append(command)
        if command[:2] == ["ssh", "-G"] and command[-1] == "zstu":
            return CommandResult(
                returncode=0,
                stdout="host zstu\nuser alice\nhostname 10.11.101.29\nport 22\n",
                stderr="",
            )
        if command[:2] == ["ssh", "-G"] and command[-1] == "zstu2":
            return CommandResult(
                returncode=0,
                stdout="host zstu2\nuser bob\nhostname 10.11.101.30\nport 22\n",
                stderr="",
            )
        if command[:2] == ["ssh", "-G"] and command[-1] == "gengzi":
            return CommandResult(
                returncode=0,
                stdout="host gengzi\nuser carol\nhostname 192.168.173.1\nport 22\n",
                stderr="",
            )
        if command[:1] == ["ssh-keyscan"]:
            host = command[-1]
            if host in {"10.11.101.29", "10.11.101.30", "192.168.173.1"}:
                return CommandResult(
                    returncode=1,
                    stdout="",
                    stderr=f"{host}: Connection closed by remote host",
                )
            return CommandResult(returncode=1, stdout="", stderr=f"{host}: no route")
        if command[:2] == ["ifconfig", "-l"]:
            return CommandResult(returncode=0, stdout="lo0 en0 utun6 utun7\n", stderr="")
        if command[:3] == ["netstat", "-rn", "-f"]:
            return CommandResult(
                returncode=0,
                stdout="Routing tables\n\nInternet:\nDestination Gateway Flags Netif Expire\n10.11.101.29 198.18.0.1 UGSc utun7\n",
                stderr="",
            )
        if command[:2] == ["pgrep", "-if"]:
            return CommandResult(returncode=1, stdout="", stderr="")
        if command[:2] == ["open", "-a"]:
            return CommandResult(returncode=0, stdout="", stderr="")
        if command[:2] == ["osascript", "-e"]:
            return CommandResult(returncode=0, stdout="", stderr="")
        if command[:4] == ["ssh", "-l", "alice", "zstu"] and len(command) == 5 and "qstat -Qf -F json" in command[-1]:
            return CommandResult(returncode=0, stdout=PBS_SNAPSHOT, stderr="")
        if command[:4] == ["ssh", "-l", "alice", "zstu"] and len(command) == 5 and command[-1].startswith("mkdir -p "):
            return CommandResult(returncode=0, stdout="", stderr="")
        if command[:2] == ["rsync", "-avz"]:
            return CommandResult(returncode=0, stdout="", stderr="")
        if command[:4] == ["ssh", "-l", "alice", "zstu"] and len(command) == 5 and "qsub -q " in command[-1]:
            return CommandResult(returncode=0, stdout="12345.node200\n", stderr="")
        raise AssertionError(f"Unexpected command: {command}")


class FakeState:
    def __init__(self) -> None:
        self.payload = {}

    def load(self):
        return dict(self.payload)

    def save(self, payload):
        self.payload = dict(payload)


def test_build_login_command() -> None:
    config = AppConfig(
        profiles={
            "easyconnect": Profile(name="easyconnect", kind="vpn", backend="gui_app"),
        },
        targets={
            "clusterA": Target(
                name="clusterA",
                kind="hpc",
                vpn_profile="easyconnect",
                scheduler="pbs",
                ssh_alias="zstu",
                submit_command="qsub",
                sync_command="rsync -avz",
            )
        },
    )
    broker = AutoSimLabBroker(config=config, runner=FakeRunner(), state=FakeState())
    command = broker.build_login_command("clusterA")
    assert command == ["ssh", "-l", "alice", "zstu"]


def test_build_sync_command_uses_alias_not_literal_host() -> None:
    config = AppConfig(
        profiles={
            "easyconnect": Profile(name="easyconnect", kind="vpn", backend="gui_app"),
        },
        targets={
            "clusterA": Target(
                name="clusterA",
                kind="hpc",
                vpn_profile="easyconnect",
                scheduler="pbs",
                ssh_alias="zstu2",
                sync_command="rsync -avz",
            )
        },
    )
    broker = AutoSimLabBroker(config=config, runner=FakeRunner(), state=FakeState())
    command = broker.build_sync_command("clusterA", "local/", "/remote/")
    assert command == ["rsync", "-avz", "local/", "bob@zstu2:/remote/"]


def test_build_login_command_injects_router_proxy_command() -> None:
    config = AppConfig(
        profiles={
            "router_proxy": Profile(
                name="router_proxy",
                kind="vpn",
                backend="router_proxy",
                connect={"socks_proxy_host": "router-proxy", "socks_proxy_port": 1080},
            ),
        },
        targets={
            "clusterA": Target(
                name="clusterA",
                kind="hpc",
                vpn_profile="router_proxy",
                scheduler="slurm",
                ssh_alias="gengzi",
                submit_command="sbatch",
                sync_command="rsync -avz",
            )
        },
    )
    broker = AutoSimLabBroker(config=config, runner=FakeRunner(), state=FakeState())
    command = broker.build_login_command("clusterA")
    assert command == [
        "ssh",
        "-o",
        "ProxyCommand=nc -x router-proxy:1080 -X 5 %h %p",
        "-l",
        "carol",
        "gengzi",
    ]


def test_build_sync_command_injects_router_proxy_rsh() -> None:
    config = AppConfig(
        profiles={
            "router_proxy": Profile(
                name="router_proxy",
                kind="vpn",
                backend="router_proxy",
                connect={"socks_proxy_host": "router-proxy", "socks_proxy_port": 1080},
            ),
        },
        targets={
            "clusterA": Target(
                name="clusterA",
                kind="hpc",
                vpn_profile="router_proxy",
                scheduler="pbs",
                ssh_alias="zstu2",
                sync_command="rsync -avz",
            )
        },
    )
    broker = AutoSimLabBroker(config=config, runner=FakeRunner(), state=FakeState())
    command = broker.build_sync_command("clusterA", "local/", "/remote/")
    assert command[:2] == ["rsync", "-avz"]
    assert "-e" in command
    assert "ProxyCommand=nc -x router-proxy:1080 -X 5 %h %p" in command[command.index("-e") + 1]
    assert command[-2:] == ["local/", "bob@zstu2:/remote/"]


def test_build_fetch_command_reverses_rsync_and_supports_includes() -> None:
    config = AppConfig(
        profiles={
            "easyconnect": Profile(name="easyconnect", kind="vpn", backend="gui_app"),
        },
        targets={
            "clusterA": Target(
                name="clusterA",
                kind="hpc",
                vpn_profile="easyconnect",
                scheduler="pbs",
                ssh_alias="zstu2",
                sync_command="rsync -avz",
            )
        },
    )
    broker = AutoSimLabBroker(config=config, runner=FakeRunner(), state=FakeState())
    command = broker.build_fetch_command(
        "clusterA",
        remote_path="/remote/",
        local_path="local/",
        includes=["*.out", "*.inp"],
    )
    assert command[:2] == ["rsync", "-avz"]
    assert "--include" in command
    assert command[-2:] == ["bob@zstu2:/remote/", "local/"]


def test_runtime_target_uses_resolved_alias_host_and_ip_rule() -> None:
    config = AppConfig(
        profiles={
            "easyconnect": Profile(name="easyconnect", kind="vpn", backend="gui_app"),
        },
        targets={
            "clusterA": Target(
                name="clusterA",
                kind="hpc",
                vpn_profile="easyconnect",
                scheduler="pbs",
                ssh_alias="zstu",
                resource_cidrs=["10.11.0.0/16"],
            )
        },
    )
    broker = AutoSimLabBroker(config=config, runner=FakeRunner(), state=FakeState())
    runtime_target = broker._runtime_target(config.target("clusterA"))
    assert runtime_target is not None
    assert runtime_target.login_host == "10.11.101.29"
    assert "10.11.101.29" in runtime_target.resource_ips
    assert "10.11.0.0/16" in runtime_target.all_rule_identities()


def test_hpc_profile_status_uses_ssh_probe_and_reports_unreachable() -> None:
    config = AppConfig(
        profiles={
            "easyconnect": Profile(name="easyconnect", kind="vpn", backend="gui_app"),
        },
        targets={
            "clusterA": Target(
                name="clusterA",
                kind="hpc",
                vpn_profile="easyconnect",
                scheduler="pbs",
                ssh_alias="zstu",
            )
        },
    )
    broker = AutoSimLabBroker(config=config, runner=FakeRunner(), state=FakeState())
    status = broker.profile_status("easyconnect", target=config.target("clusterA"))
    assert status.tunnel_ready is False
    assert status.reachable[0].host == "10.11.101.29"
    assert "Connection closed by remote host" in (status.reachable[0].error or "")


def test_ensure_blocks_placeholder_config() -> None:
    config = AppConfig(
        profiles={
            "easyconnect": Profile(name="easyconnect", kind="vpn", backend="gui_app"),
        },
        targets={
            "clusterA": Target(
                name="clusterA",
                kind="hpc",
                vpn_profile="easyconnect",
                scheduler="pbs",
                ssh_alias="YOUR_CLUSTER_ALIAS",
            )
        },
    )
    broker = AutoSimLabBroker(config=config, runner=FakeRunner(), state=FakeState())
    result = broker.ensure("clusterA")
    assert result.ok is False
    assert result.actions == ["Configuration placeholders detected"]


def test_build_scheduler_probe_command_for_pbs_target() -> None:
    config = AppConfig(
        profiles={
            "easyconnect": Profile(name="easyconnect", kind="vpn", backend="gui_app"),
        },
        targets={
            "clusterA": Target(
                name="clusterA",
                kind="hpc",
                vpn_profile="easyconnect",
                scheduler="pbs",
                submit_root="~/autosimlab-runs/clusterA",
                ssh_alias="zstu",
                submit_command="qsub",
            )
        },
    )
    broker = AutoSimLabBroker(config=config, runner=FakeRunner(), state=FakeState())
    command = broker.build_scheduler_probe_command("clusterA")
    assert command[:4] == ["ssh", "-l", "alice", "zstu"]
    assert "qstat -Qf -F json" in command[-1]
    assert "pbsnodes -av -F json" in command[-1]


def test_scheduler_snapshot_parses_remote_pbs_output() -> None:
    config = AppConfig(
        profiles={
            "easyconnect": Profile(name="easyconnect", kind="vpn", backend="gui_app"),
        },
        targets={
            "clusterA": Target(
                name="clusterA",
                kind="hpc",
                vpn_profile="easyconnect",
                scheduler="pbs",
                submit_root="~/autosimlab-runs/clusterA",
                ssh_alias="zstu",
                submit_command="qsub",
            )
        },
    )
    broker = AutoSimLabBroker(config=config, runner=FakeRunner(), state=FakeState())
    snapshot = broker.scheduler_snapshot("clusterA")
    queues = {queue.name: queue for queue in snapshot.queues}

    assert snapshot.scheduler == "pbs"
    assert [node.name for node in snapshot.nodes if node.idle] == ["cpu01", "gpu02"]
    assert queues["cpuq"].queued_jobs == 3
    assert queues["cpuq"].idle_nodes == 1
    assert queues["gpuq"].gpu_nodes == 2
    assert queues["gpuq"].idle_nodes == 1
    recommendations = {item.resource: item.queue for item in snapshot.recommendations}
    assert recommendations["cpu"] == "cpuq"
    assert recommendations["gpu"] == "gpuq"


def test_submit_task_directory_uploads_then_submits_with_selected_queue(tmp_path: Path) -> None:
    local_dir = tmp_path / "case1"
    local_dir.mkdir()
    (local_dir / "job.pbs").write_text("#!/bin/bash\n", encoding="utf-8")
    (local_dir / "input.inp").write_text("&GLOBAL\n", encoding="utf-8")

    config = AppConfig(
        profiles={
            "easyconnect": Profile(name="easyconnect", kind="vpn", backend="gui_app"),
        },
        targets={
            "clusterA": Target(
                name="clusterA",
                kind="hpc",
                vpn_profile="easyconnect",
                scheduler="pbs",
                submit_root="~/autosimlab-runs/clusterA",
                ssh_alias="zstu",
                submit_command="qsub",
                sync_command="rsync -avz",
            )
        },
    )
    class Broker(AutoSimLabBroker):
        def ensure(self, target_name: str, *, timeout: float = 15.0):
            return EnsureResult(ok=True, target=target_name, profile="easyconnect", actions=["ok"])

    runner = FakeRunner()
    broker = Broker(config=config, runner=runner, state=FakeState())

    result = broker.submit_task_directory(
        "clusterA",
        local_dir,
        queue="cpuq",
        job_name="aimd-test",
        timestamp="20260314-120000",
    )

    assert result.job_id == "12345.node200"
    assert result.remote_dir == "~/autosimlab-runs/clusterA/20260314-120000-aimd-test"
    assert result.queue == "cpuq"
    assert "qsub -q cpuq" in result.submit_command
    assert "cd ~/autosimlab-runs/clusterA/20260314-120000-aimd-test" in result.submit_command
    assert "job.pbs" in result.submit_command
