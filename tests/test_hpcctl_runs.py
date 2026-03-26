import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from autosimlab.automation import RunRecord
from autosimlab.hpcctl import _default_worker_interval, build_parser, main
from autosimlab.models import AppConfig, MonitoringProfile


def _run_record(run_id: str = "run-1") -> RunRecord:
    return RunRecord(
        run_id=run_id,
        software="cp2k",
        target="zstu_grjin",
        scheduler="pbs",
        task_profile="cp2k",
        analysis_recipe="default",
        report_mode="markdown",
        status="queued",
        job_name="case",
        account="default",
        input_dir="/tmp/input",
        run_dir="/tmp/runs/run-1",
        inputs_dir="/tmp/runs/run-1/inputs",
        submit_dir="/tmp/runs/run-1/submit",
        raw_results_dir="/tmp/runs/run-1/raw_results",
        parsed_dir="/tmp/runs/run-1/parsed",
        figures_dir="/tmp/runs/run-1/figures",
        report_dir="/tmp/runs/run-1/report",
        queue="sugon",
        ppn=64,
        created_at="2026-03-14T00:00:00+00:00",
        updated_at="2026-03-14T00:00:00+00:00",
    )


class DummyBroker:
    def __init__(self, config: AppConfig) -> None:
        self.config = config


class DummyAutomation:
    def __init__(self, broker) -> None:
        self.broker = broker

    def list_runs(self, *, statuses=None, software=None):
        return [{"run_id": "run-1", "status": "queued", "software": "cp2k", "target": "zstu_grjin", "job_id": "123"}]

    def worker_once(self):
        return {"submitted": ["run-1"], "polled": [], "monitored": []}

    def get_run_detail(self, run_id: str, attempt_index: int | None = None):
        return {
            "run": {
                "run_id": run_id,
                "status": "running",
                "software": "cp2k",
                "target": "zstu_grjin",
                "queue": "sugon",
                "ppn": 64,
                "job_id": "123",
                "remote_dir": "/remote/run-1",
            },
            "approvals": [],
            "step_metrics": [{"step_index": 3, "duration_seconds": 60.0, "step_energy": -10.0, "step_temperature": 300.0, "observed_at": "2026-03-14T00:00:00+00:00"}],
            "live_monitor": {
                "monitor_kind": "cp2k_aimd",
                "task_family": "aimd",
                "scheduler_state": "running",
                "phase": "sampling",
                "phase_label": "Sampling trajectory",
                "health_state": "warning",
                "health_message": "inspect or stop · Temperature drift detected.",
                "recommendation": "inspect_or_stop",
                "reasons": ["Temperature drift detected."],
                "progress_kind": "steps",
                "progress_current": 3,
                "progress_total": 10,
                "progress_unit": "step",
                "ensemble": "nvt",
                "current_step": 3,
                "target_steps": 10,
                "progress_percent": 30.0,
                "last_step_duration_seconds": 60.0,
                "average_step_duration_seconds": 55.0,
                "last_progress_at": "2026-03-14T00:00:00+00:00",
                "estimated_remaining_seconds": 385.0,
                "temperature_current_k": 355.0,
                "temperature_target_k": 300.0,
                "estimated_total_runtime_seconds": 550.0,
                "estimated_core_hours": 9.8,
                "artifacts": [{"kind": "main_output", "label": "Main Output", "ready": True, "path": "/remote/run-1/main.out"}],
                "key_metrics": [{"key": "ensemble", "label": "Ensemble", "value": "NVT"}],
            },
        }

    def analyze_run(self, run_id: str, *, attempt_index: int | None = None):
        return _run_record(run_id)

    def import_remote_run(self, spec):
        run = _run_record("run-imported")
        run.job_id = spec.job_id
        run.remote_dir = spec.remote_dir
        run.status = "running"
        return run


def test_parser_accepts_run_create_command() -> None:
    parser = build_parser()
    args = parser.parse_args(
        [
            "run",
            "create",
            "--software",
            "cp2k",
            "--target",
            "zstu_grjin",
            "--input-dir",
            "/tmp/case",
        ]
    )
    assert args.command == "run"
    assert args.run_command == "create"
    assert args.software == "cp2k"


def test_parser_accepts_run_import_remote_command() -> None:
    parser = build_parser()
    args = parser.parse_args(
        [
            "run",
            "import-remote",
            "--software",
            "cp2k",
            "--target",
            "gengzi",
            "--job-id",
            "4050228",
            "--remote-dir",
            "/remote/cp2k_test",
        ]
    )
    assert args.command == "run"
    assert args.run_command == "import-remote"
    assert args.job_id == "4050228"


def test_parser_accepts_run_retry_resume_step() -> None:
    parser = build_parser()
    args = parser.parse_args(
        [
            "run",
            "retry",
            "run-1",
            "--retry-action-type",
            "resume_exact",
            "--resume-step",
            "500",
        ]
    )
    assert args.command == "run"
    assert args.run_command == "retry"
    assert args.resume_step == 500


def test_main_run_list_json_uses_automation(monkeypatch, capsys) -> None:
    monkeypatch.setattr("autosimlab.hpcctl.load_config", lambda profiles_path=None, targets_path=None: AppConfig(profiles={}, targets={}))
    monkeypatch.setattr("autosimlab.hpcctl.AutoSimLabBroker", DummyBroker)
    monkeypatch.setattr("autosimlab.hpcctl.AutomationService", DummyAutomation)

    assert main(["run", "list", "--json"]) == 0
    captured = capsys.readouterr().out
    assert '"run_id": "run-1"' in captured
    assert '"status": "queued"' in captured


def test_main_worker_once_prints_summary(monkeypatch, capsys) -> None:
    monkeypatch.setattr("autosimlab.hpcctl.load_config", lambda profiles_path=None, targets_path=None: AppConfig(profiles={}, targets={}))
    monkeypatch.setattr("autosimlab.hpcctl.AutoSimLabBroker", DummyBroker)
    monkeypatch.setattr("autosimlab.hpcctl.AutomationService", DummyAutomation)

    assert main(["worker", "--once"]) == 0
    captured = capsys.readouterr().out
    assert "Worker completed one automation pass." in captured
    assert "submitted" in captured


def test_main_run_show_prints_decision_summary(monkeypatch, capsys) -> None:
    monkeypatch.setattr("autosimlab.hpcctl.load_config", lambda profiles_path=None, targets_path=None: AppConfig(profiles={}, targets={}))
    monkeypatch.setattr("autosimlab.hpcctl.AutoSimLabBroker", DummyBroker)
    monkeypatch.setattr("autosimlab.hpcctl.AutomationService", DummyAutomation)

    assert main(["run", "show", "run-1"]) == 0
    captured = capsys.readouterr().out
    assert "Decision Summary" in captured
    assert "monitor_kind: cp2k_aimd" in captured
    assert "phase: Sampling trajectory" in captured
    assert "recommendation: inspect_or_stop" in captured
    assert "temperature_current_k: 355.0" in captured
    assert "Temperature drift detected." in captured


def test_main_run_import_remote_json_uses_automation(monkeypatch, capsys) -> None:
    monkeypatch.setattr("autosimlab.hpcctl.load_config", lambda profiles_path=None, targets_path=None: AppConfig(profiles={}, targets={}))
    monkeypatch.setattr("autosimlab.hpcctl.AutoSimLabBroker", DummyBroker)
    monkeypatch.setattr("autosimlab.hpcctl.AutomationService", DummyAutomation)

    assert main(
        [
            "run",
            "import-remote",
            "--json",
            "--software",
            "cp2k",
            "--target",
            "gengzi",
            "--job-id",
            "4050228",
            "--remote-dir",
            "/remote/cp2k_test",
        ]
    ) == 0
    captured = capsys.readouterr().out
    assert '"run_id": "run-imported"' in captured
    assert '"job_id": "4050228"' in captured


def test_default_worker_interval_reads_monitoring_config() -> None:
    config = AppConfig(
        profiles={},
        targets={},
        monitoring_profiles={
            "cp2k_aimd_default": MonitoringProfile(name="cp2k_aimd_default", polling={"interval_seconds": 45})
        },
    )

    assert _default_worker_interval(config) == 45.0
