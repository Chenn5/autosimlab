import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from netbroker.automation import RunRecord
from netbroker.hpcctl import build_parser, main
from netbroker.models import AppConfig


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
        return {"submitted": ["run-1"], "polled": [], "monitored": [], "downloaded": [], "analyzed": [], "reported": []}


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


def test_main_run_list_json_uses_automation(monkeypatch, capsys) -> None:
    monkeypatch.setattr("netbroker.hpcctl.load_config", lambda profiles_path=None, targets_path=None: AppConfig(profiles={}, targets={}))
    monkeypatch.setattr("netbroker.hpcctl.NetBroker", DummyBroker)
    monkeypatch.setattr("netbroker.hpcctl.AutomationService", DummyAutomation)

    assert main(["run", "list", "--json"]) == 0
    captured = capsys.readouterr().out
    assert '"run_id": "run-1"' in captured
    assert '"status": "queued"' in captured


def test_main_worker_once_prints_summary(monkeypatch, capsys) -> None:
    monkeypatch.setattr("netbroker.hpcctl.load_config", lambda profiles_path=None, targets_path=None: AppConfig(profiles={}, targets={}))
    monkeypatch.setattr("netbroker.hpcctl.NetBroker", DummyBroker)
    monkeypatch.setattr("netbroker.hpcctl.AutomationService", DummyAutomation)

    assert main(["worker", "--once"]) == 0
    captured = capsys.readouterr().out
    assert "Worker completed one automation pass." in captured
    assert "submitted" in captured
