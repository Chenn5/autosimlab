import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from netbroker import automation as automation_module
from netbroker.automation import AutomationService, RunRepository, RunSpec
from netbroker.models import AppConfig, CommandResult, EnsureResult, Profile, SubmissionResult, Target
from netbroker.scheduler import QueueInfo, QueueRecommendation, SchedulerSnapshot


CP2K_OUTPUT = """
 CP2K| version string: CP2K version 2026.1
 ENERGY| Total FORCE_EVAL ( QS ) energy [a.u.]:    -12.100000000000
 ENERGY| Total FORCE_EVAL ( QS ) energy [a.u.]:    -12.200000000000
 PROGRAM ENDED AT
"""


class FakeRunner:
    def __init__(self) -> None:
        self.job_state = "Q"
        self.fetch_output = True
        self.fetch_payloads: dict[str, str] = {}
        self.monitor_files: dict[str, dict[str, int]] = {}

    def run(self, args, *, check=False, input_text=None, timeout=None):
        command = list(args)
        if command[:1] == ["fetch"]:
            local_root = Path(command[2].rstrip("/"))
            local_root.mkdir(parents=True, exist_ok=True)
            if self.fetch_payloads:
                for name, content in self.fetch_payloads.items():
                    target = local_root / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(content, encoding="utf-8")
            else:
                (local_root / "job.pbs").write_text("#!/bin/bash\n", encoding="utf-8")
                (local_root / "SiC.inp").write_text("&GLOBAL\n", encoding="utf-8")
                if self.fetch_output:
                    (local_root / "SiC.out").write_text(CP2K_OUTPUT, encoding="utf-8")
            return CommandResult(returncode=0, stdout="", stderr="")
        if command[:1] == ["ssh"] and "qstat -xf" in command[-1]:
            payload = json.dumps({"Jobs": {"12345.node200": {"job_state": self.job_state}}})
            stdout = "__NETBROKER_JOB_STATE__:PBS_JSON\n" + payload + "\n"
            return CommandResult(returncode=0, stdout=stdout, stderr="")
        if command[:1] == ["ssh"] and "python3 -c" in command[-1]:
            lines = [
                f"{name}|{meta['size']}|{meta['mtime']}"
                for name, meta in sorted(self.monitor_files.items())
            ]
            return CommandResult(returncode=0, stdout="\n".join(lines) + ("\n" if lines else ""), stderr="")
        raise AssertionError(f"Unexpected command: {command}")


class FakeBroker:
    def __init__(self, tmp_path: Path) -> None:
        self.runner = FakeRunner()
        self.config = AppConfig(
            profiles={"easyconnect": Profile(name="easyconnect", kind="vpn", backend="gui_app")},
            targets={
                "zstu_grjin": Target(
                    name="zstu_grjin",
                    kind="hpc",
                    vpn_profile="easyconnect",
                    scheduler="pbs",
                    submit_root="~/netbroker-runs/zstu_grjin",
                    ssh_alias="zstu",
                    submit_command="qsub",
                    sync_command="rsync -avz",
                    task_profiles={"default": "any", "cp2k": "cpu_fullnode_flexible"},
                )
            },
        )
        self.tmp_path = tmp_path

    def ensure(self, target_name: str, *, timeout: float = 15.0, apply_reload: bool = True):
        return EnsureResult(ok=True, target=target_name, profile="easyconnect", actions=["ok"])

    def scheduler_snapshot(self, target_name: str, *, account: str = "default", timeout: float = 30.0):
        return SchedulerSnapshot(
            target=target_name,
            scheduler="pbs",
            queues=[
                QueueInfo(
                    name="sugon",
                    state="up",
                    time_limit="120:00:00",
                    cpu_nodes=8,
                    cpu_only_nodes=8,
                    max_node_cpus=64,
                    fullnode_total_nodes=8,
                    fullnode_idle_nodes=2,
                    supports_cpu=True,
                )
            ],
            nodes=[],
            recommendations=[
                QueueRecommendation(resource="any", queue="sugon", reason="ok"),
                QueueRecommendation(resource="cpu", queue="sugon", reason="ok"),
                QueueRecommendation(resource="gpu", queue=None, reason="none"),
                QueueRecommendation(resource="hybrid", queue=None, reason="none"),
            ],
            fallbacks=[
                QueueRecommendation(resource="any", queue="sugon", reason="ok"),
                QueueRecommendation(resource="cpu", queue="sugon", reason="ok"),
                QueueRecommendation(resource="gpu", queue=None, reason="none"),
                QueueRecommendation(resource="hybrid", queue=None, reason="none"),
            ],
        )

    def submit_task_directory(self, target_name, local_dir, *, queue=None, job_name=None, account="default", timestamp=None):
        assert (Path(local_dir) / "job.pbs").exists()
        return SubmissionResult(
            target=target_name,
            scheduler="pbs",
            queue=queue or "sugon",
            job_name=job_name or Path(local_dir).name,
            job_id="12345.node200",
            remote_dir="~/netbroker-runs/zstu_grjin/20260314-120000-sic",
            submit_command="ssh zstu qsub -q sugon job.pbs",
        )

    def build_fetch_command(self, target_name: str, *, remote_path: str, local_path: str, account: str = "default", includes=None):
        return ["fetch", remote_path, local_path]

    def build_login_command(self, target_name: str, account: str = "default", extra=None):
        return ["ssh", target_name, *(extra or [])]


def _write_input_dir(tmp_path: Path) -> Path:
    input_dir = tmp_path / "cp2k-case"
    input_dir.mkdir()
    (input_dir / "SiC.inp").write_text(
        "\n".join(
            [
                "&GLOBAL",
                "  PROJECT SiC",
                "&END GLOBAL",
                "&MOTION",
                "  &MD",
                "    STEPS 10",
                "  &END MD",
                "&END MOTION",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    return input_dir


def test_cp2k_automation_flow_creates_report_and_completes(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    input_dir = _write_input_dir(tmp_path)

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(input_dir),
            task_profile="cp2k",
        )
    )
    assert run.status == "awaiting_submit_approval"
    assert run.queue == "sugon"
    assert run.ppn == 64

    run = service.approve(run.run_id, action="submit")
    assert run.status == "queued"
    assert run.job_id == "12345.node200"

    broker.runner.job_state = "F"
    [run] = service.poll_runs(run.run_id)
    assert run.status == "postprocessing"

    [run] = service.download_runs(run.run_id)
    assert "SiC.out" in run.manifest["raw_results"]

    [run] = service.analyze_runs(run.run_id)
    assert run.analysis["success"] is True
    assert run.analysis["final_energy"] == -12.2

    [run] = service.draft_reports(run.run_id)
    assert run.status == "awaiting_report_approval"
    report_path = Path(run.report_dir) / "report.md"
    assert report_path.exists()
    assert "Run Summary" in report_path.read_text(encoding="utf-8")

    run = service.approve(run.run_id, action="finalize-report")
    assert run.status == "completed"


def test_download_failure_moves_run_into_download_failed(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    broker.runner.fetch_output = False
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    input_dir = _write_input_dir(tmp_path)

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(input_dir),
            task_profile="cp2k",
        )
    )
    run = service.approve(run.run_id, action="submit")
    broker.runner.job_state = "F"
    service.poll_runs(run.run_id)

    try:
        service.download_runs(run.run_id)
    except RuntimeError:
        failed = repo.get_run(run.run_id)
        assert failed.status == "download_failed"
        assert "does not contain any CP2K output-like file" in (failed.last_error or "")
    else:
        raise AssertionError("Expected download failure")


def test_worker_lease_prevents_double_acquire(tmp_path: Path) -> None:
    repo = RunRepository(tmp_path / "runs.sqlite3")
    assert repo.acquire_worker_lease(lease_name="default-worker", owner_id="worker-a", ttl_seconds=60) is True
    assert repo.acquire_worker_lease(lease_name="default-worker", owner_id="worker-b", ttl_seconds=60) is False


def test_cp2k_live_monitor_tracks_steps_and_eta(tmp_path: Path, monkeypatch) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    input_dir = _write_input_dir(tmp_path)
    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(input_dir),
            task_profile="cp2k",
        )
    )
    assert run.live_monitor["target_steps"] == 10
    run = service.approve(run.run_id, action="submit")
    broker.runner.job_state = "R"
    [run] = service.poll_runs(run.run_id)
    broker.runner.fetch_payloads = {
        "SiC.ener": "# header\n1 1.0 0.1 300.0 -10.0 0.0 0.0\n2 2.0 0.1 301.0 -10.5 0.0 0.0\n3 3.0 0.1 302.0 -11.0 0.0 0.0\n",
        "job.pbs": "#!/bin/bash\n",
    }
    broker.runner.monitor_files = {"SiC.ener": {"size": 120, "mtime": 10}}
    [run] = service.monitor_live_runs(run.run_id)
    assert run.live_monitor["current_step"] == 3
    assert run.live_monitor["health_state"] == "healthy"
    assert run.live_monitor["progress_percent"] == 30.0

    run.live_monitor["last_progress_at"] = "2026-03-15T00:01:00+00:00"
    repo.update_run(run)
    monkeypatch.setattr(automation_module, "_utcnow", lambda: "2026-03-15T00:03:00+00:00")
    broker.runner.fetch_payloads["SiC.ener"] = "# header\n1 1.0 0.1 300.0 -10.0 0.0 0.0\n2 2.0 0.1 301.0 -10.5 0.0 0.0\n3 3.0 0.1 302.0 -11.0 0.0 0.0\n4 4.0 0.1 303.0 -11.5 0.0 0.0\n5 5.0 0.1 304.0 -12.0 0.0 0.0\n"
    broker.runner.monitor_files = {"SiC.ener": {"size": 220, "mtime": 20}}
    [run] = service.monitor_live_runs(run.run_id)
    assert run.live_monitor["current_step"] == 5
    assert run.live_monitor["average_step_duration_seconds"] == 60.0
    assert run.live_monitor["last_step_duration_seconds"] == 60.0
    assert run.live_monitor["estimated_remaining_seconds"] == 300.0
    detail = service.get_run_detail(run.run_id)
    assert detail["live_curves"]["energy_points"][-1]["value"] == -12.0
    assert detail["live_curves"]["temperature_points"][-1]["value"] == 304.0
    assert detail["step_metrics"][0]["step_index"] == 5
    assert detail["step_metrics"][1]["step_index"] == 4


def test_cp2k_live_monitor_marks_stalled_when_no_step_progress_for_too_long(tmp_path: Path, monkeypatch) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    input_dir = _write_input_dir(tmp_path)
    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(input_dir),
            task_profile="cp2k",
        )
    )
    run = service.approve(run.run_id, action="submit")
    broker.runner.job_state = "R"
    service.poll_runs(run.run_id)
    broker.runner.fetch_payloads = {
        "SiC.ener": "# header\n1 1.0 0.1 300.0 -10.0 0.0 0.0\n2 2.0 0.1 301.0 -10.5 0.0 0.0\n",
        "job.pbs": "#!/bin/bash\n",
    }
    broker.runner.monitor_files = {"SiC.ener": {"size": 120, "mtime": 10}}
    service.monitor_live_runs(run.run_id)
    run = repo.get_run(run.run_id)
    run.live_monitor["last_progress_at"] = "2026-03-15T00:01:00+00:00"
    run.live_monitor["average_step_duration_seconds"] = 60.0
    repo.update_run(run)
    monkeypatch.setattr(automation_module, "_utcnow", lambda: "2026-03-15T01:10:00+00:00")
    broker.runner.monitor_files = {"SiC.ener": {"size": 120, "mtime": 10}}
    [run] = service.monitor_live_runs(run.run_id)
    assert run.live_monitor["health_state"] == "stalled"


def test_worker_once_monitors_running_run_without_postprocessing(tmp_path: Path, monkeypatch) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    input_dir = _write_input_dir(tmp_path)
    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(input_dir),
            task_profile="cp2k",
        )
    )
    service.approve(run.run_id, action="submit")
    broker.runner.job_state = "R"
    broker.runner.fetch_payloads = {
        "SiC.ener": "# header\n1 1.0 0.1 300.0 -10.0 0.0 0.0\n",
        "job.pbs": "#!/bin/bash\n",
    }
    broker.runner.monitor_files = {"SiC.ener": {"size": 120, "mtime": 10}}
    monkeypatch.setattr(automation_module, "_utcnow", lambda: "2026-03-15T00:01:00+00:00")
    result = service.worker_once()
    refreshed = repo.get_run(run.run_id)
    assert refreshed.status == "running"
    assert result["monitored"] == [run.run_id]
    assert result["downloaded"] == []


def test_worker_once_does_not_auto_generate_report_for_completed_run(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    input_dir = _write_input_dir(tmp_path)

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(input_dir),
            task_profile="cp2k",
        )
    )
    run = service.approve(run.run_id, action="submit")
    broker.runner.job_state = "F"
    service.poll_runs(run.run_id)

    result = service.worker_once()
    refreshed = repo.get_run(run.run_id)
    assert refreshed.status == "postprocessing"
    assert result["downloaded"] == []
    assert result["analyzed"] == []
    assert result["reported"] == []
