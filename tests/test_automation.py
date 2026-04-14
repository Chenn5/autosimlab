import os
import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from autosimlab import automation as automation_module
from autosimlab.automation import AutomationService, DuplicateRunError, ImportedRunSpec, RunRepository, RunSpec
from autosimlab.cp2k import Cp2kLaunchService, Cp2kTaskRepository, PreparedStructure
from autosimlab.cp2k.context import build_render_context
from autosimlab.cp2k.models import MetricEvaluation, MonitorReport
from autosimlab.monitoring import detect_cp2k_monitor_context, monitor_schema
from autosimlab.models import AppConfig, CommandResult, EnsureResult, Profile, SubmissionResult, Target
from autosimlab.scheduler import QueueInfo, QueueRecommendation, SchedulerSnapshot

PACK_ROOT = ROOT / "autosimlab_cp2k_codex_pack"
FIXTURES = ROOT / "tests" / "fixtures" / "cp2k"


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
        self.fetch_calls = 0
        self.monitor_files: dict[str, dict[str, int]] = {}
        self.final_sync_probe_manifests: list[dict[str, dict[str, int]]] = []
        self.cancelled_job_ids: list[str] = []
        self.scheduler_missing_responses = 0

    def run(self, args, *, check=False, input_text=None, timeout=None):
        command = list(args)
        if command[:1] == ["fetch"]:
            self.fetch_calls += 1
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
            if self.scheduler_missing_responses > 0:
                self.scheduler_missing_responses -= 1
                stdout = "__AUTOSIMLAB_JOB_STATE__:MISSING\n"
                return CommandResult(returncode=0, stdout=stdout, stderr="")
            payload = json.dumps({"Jobs": {"12345.node200": {"job_state": self.job_state}}})
            stdout = "__AUTOSIMLAB_JOB_STATE__:PBS_JSON\n" + payload + "\n"
            return CommandResult(returncode=0, stdout=stdout, stderr="")
        if command[:1] == ["ssh"] and "qdel" in command[-1]:
            self.cancelled_job_ids.append("12345.node200")
            self.job_state = "X"
            return CommandResult(returncode=0, stdout="", stderr="")
        if command[:1] == ["ssh"] and "python3 -c" in command[-1] and "os.walk" in command[-1]:
            if self.final_sync_probe_manifests:
                manifest = self.final_sync_probe_manifests.pop(0)
            else:
                manifest = {
                    name: {"size": len(content.encode("utf-8")), "mtime": 1}
                    for name, content in sorted(self.fetch_payloads.items())
                }
            lines = [
                f"{name}|{meta['size']}|{meta['mtime']}"
                for name, meta in sorted(manifest.items())
            ]
            return CommandResult(returncode=0, stdout="\n".join(lines) + ("\n" if lines else ""), stderr="")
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
                    submit_root="~/autosimlab-runs/zstu_grjin",
                    ssh_alias="zstu",
                    submit_command="qsub",
                    sync_command="rsync -avz",
                    task_profiles={"default": "any", "cp2k": "cpu_fullnode_flexible"},
                )
            },
        )
        self.tmp_path = tmp_path

    def ensure(self, target_name: str, *, timeout: float = 15.0):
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
            remote_dir="~/autosimlab-runs/zstu_grjin/20260314-120000-sic",
            submit_command="ssh zstu qsub -q sugon job.pbs",
        )

    def build_fetch_command(self, target_name: str, *, remote_path: str, local_path: str, account: str = "default", includes=None):
        return ["fetch", remote_path, local_path]

    def build_login_command(self, target_name: str, account: str = "default", extra=None):
        return ["ssh", target_name, *(extra or [])]


def _write_input_dir(tmp_path: Path, name: str = "cp2k-case") -> Path:
    input_dir = tmp_path / name
    input_dir.mkdir()
    (input_dir / "SiC.inp").write_text(
        "\n".join(
            [
                "&GLOBAL",
                "  PROJECT SiC",
                "&END GLOBAL",
                "&MOTION",
                "  &MD",
                "    TIMESTEP [fs] 0.5",
                "    STEPS 10",
                "  &END MD",
                "&END MOTION",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    return input_dir


def _load_cp2k_case(name: str) -> dict[str, object]:
    path = FIXTURES / "render_contexts" / f"{name}.yaml"
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(payload, dict)
    return payload


def _build_structure_from_case(payload: dict[str, object]) -> PreparedStructure:
    structure = payload["structure"]
    assert isinstance(structure, dict)
    return PreparedStructure(
        cell_block=structure.get("cell_block"),
        coord_block=structure.get("coord_block"),
        kind_blocks=structure.get("kind_blocks"),
        periodicity=structure.get("periodicity"),
        is_slab=bool(structure.get("is_slab", False)),
        needs_kpoints=bool(structure.get("needs_kpoints", False)),
        is_supercell=bool(structure.get("is_supercell", False)),
        band_path_block=structure.get("band_path_block"),
        cell_block_with_vacuum=structure.get("cell_block_with_vacuum"),
        cell_block_supercell=structure.get("cell_block_supercell"),
        coord_block_supercell=structure.get("coord_block_supercell"),
        coord_block_or_xyz=structure.get("coord_block_or_xyz"),
    )


def _prepare_cp2k_inputs(tmp_path: Path, case_name: str):
    repo = Cp2kTaskRepository(PACK_ROOT)
    launch = Cp2kLaunchService(repo)
    if case_name == "vibrational_analysis_molecule":
        task_id = case_name
        context = build_render_context(
            repo.get_task_spec(task_id),
            PreparedStructure(
                coord_block_or_xyz="H 0 0 0\nH 0.7 0 0",
                kind_blocks="&KIND H\n  BASIS_SET DZVP-MOLOPT-SR-GTH\n  POTENTIAL GTH-PBE-q1\n&END KIND",
            ),
            {
                "PROJECT": task_id,
                "CHARGE": 0,
                "MULTIPLICITY": 1,
                "UKS": False,
                "SCF_GUESS": "RESTART",
                "NGRIDS": 5,
                "EPS_DEFAULT": "1.0E-10",
                "CUTOFF_RY": 600,
                "REL_CUTOFF_RY": 60,
                "EPS_SCF": "1.0E-6",
                "MAX_SCF": 80,
                "DX_ANG": 0.01,
                "NPROC_REP": 4,
                "BOX_A": 20,
                "BOX_B": 20,
                "BOX_C": 20,
            },
            restart=None,
        )
    else:
        payload = _load_cp2k_case(case_name)
        task_id = str(payload["task_id"])
        structure = _build_structure_from_case(payload)
        policy_output = payload.get("policy_output")
        if isinstance(policy_output, dict):
            context = launch.renderer.build_context(
                task_id,
                structure,
                payload["parameters"],
                restart=None,
                policy_output=policy_output,
            )
        else:
            context = build_render_context(
                repo.get_task_spec(task_id),
                structure,
                payload["parameters"],
                restart=None,
            )
        
    layout = launch.prepare_run_dir(task_id, context, run_dir=tmp_path / f"prepared-{case_name}")
    return layout, context


def _run_table_count(repo: RunRepository, table: str, run_id: str) -> int:
    with repo._connect() as conn:
        row = conn.execute(f"SELECT COUNT(*) FROM {table} WHERE run_id = ?", (run_id,)).fetchone()
    assert row is not None
    return int(row[0])


def test_parse_cp2k_aimd_metadata_extracts_temperature_and_ensemble() -> None:
    nvt = automation_module._parse_cp2k_aimd_metadata(
        "\n".join(
            [
                "&SUBSYS",
                "  &COORD",
                "    H 0.0 0.0 0.0",
                "    H 0.7 0.0 0.0",
                "  &END COORD",
                "&END SUBSYS",
                "&MOTION",
                "  &MD",
                "    STEPS 100",
                "    TIMESTEP [fs] 0.5",
                "    TEMPERATURE [K] 450",
                "    &THERMOSTAT",
                "    &END THERMOSTAT",
                "  &END MD",
                "&END MOTION",
            ]
        )
    )
    npt = automation_module._parse_cp2k_aimd_metadata(
        "\n".join(
            [
                "&MOTION",
                "  &MD",
                "    ENSEMBLE NPT_I",
                "    PRESSURE 1.0",
                "  &END MD",
                "&END MOTION",
            ]
        )
    )
    nve = automation_module._parse_cp2k_aimd_metadata(
        "\n".join(
            [
                "&MOTION",
                "  &MD",
                "    STEPS 20",
                "  &END MD",
                "&END MOTION",
            ]
        )
    )
    unknown = automation_module._parse_cp2k_aimd_metadata("&GLOBAL\n  PROJECT SiC\n&END GLOBAL\n")

    assert nvt["is_aimd"] is True
    assert nvt["target_steps"] == 100
    assert nvt["temperature_target_k"] == 450.0
    assert nvt["atom_count"] == 2
    assert nvt["timestep_fs"] == 0.5
    assert nvt["ensemble"] == "nvt"
    assert npt["ensemble"] == "npt"
    assert npt["pressure_target_bar"] == 1.0
    assert nve["ensemble"] == "nve"
    assert unknown["is_aimd"] is False
    assert unknown["ensemble"] == "unknown"


def test_detect_cp2k_monitor_context_classifies_non_aimd_families() -> None:
    geoopt = detect_cp2k_monitor_context(
        "\n".join(
            [
                "&GLOBAL",
                "  RUN_TYPE GEO_OPT",
                "&END GLOBAL",
            ]
        )
    )
    single_point = detect_cp2k_monitor_context(
        "\n".join(
            [
                "&GLOBAL",
                "  RUN_TYPE ENERGY",
                "&END GLOBAL",
            ]
        )
    )
    dos = detect_cp2k_monitor_context(
        "\n".join(
            [
                "&GLOBAL",
                "  RUN_TYPE ENERGY",
                "&END GLOBAL",
                "&PRINT",
                "  &DOS",
                "  &END DOS",
                "&END PRINT",
            ]
        )
    )
    band = detect_cp2k_monitor_context(
        "\n".join(
            [
                "&GLOBAL",
                "  RUN_TYPE ENERGY",
                "&END GLOBAL",
                "&PRINT",
                "  &BAND_STRUCTURE",
                "  &END BAND_STRUCTURE",
                "&END PRINT",
            ]
        )
    )
    vib = detect_cp2k_monitor_context(
        "\n".join(
            [
                "&GLOBAL",
                "  RUN_TYPE VIBRATIONAL_ANALYSIS",
                "&END GLOBAL",
                "&VIBRATIONAL_ANALYSIS",
                "  DX [angstrom] 0.01",
                "&END VIBRATIONAL_ANALYSIS",
            ]
        )
    )

    assert geoopt["monitor_kind"] == "cp2k_geometry_optimization"
    assert single_point["monitor_kind"] == "cp2k_single_point"
    assert dos["monitor_kind"] == "cp2k_dos"
    assert band["monitor_kind"] == "cp2k_band_structure"
    assert vib["monitor_kind"] == "cp2k_vibrational_analysis"


def test_geometry_progress_falls_back_to_artifact_readiness_with_file_units() -> None:
    live = automation_module._initial_live_monitor(
        scheduler_state="running",
        is_aimd=False,
        target_steps=None,
        health_state="healthy",
        health_message="ok",
        monitor_kind="cp2k_geometry_optimization",
        task_family="geometry_optimization",
    )
    live["artifact_readiness"] = {
        "available": True,
        "required_ready_count": 2,
        "required_count": 3,
    }

    progress = automation_module._monitor_progress_for_run(
        live,
        monitor_schema("cp2k_geometry_optimization"),
        [],
    )

    assert progress["kind"] == "artifacts"
    assert progress["label"] == "Artifact Readiness"
    assert progress["unit"] == "file"
    assert progress["current"] == 2
    assert progress["total"] == 3


def test_create_run_populates_monitor_schema_contract_for_single_point(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    input_dir = tmp_path / "cp2k-sp"
    input_dir.mkdir()
    (input_dir / "SiC.inp").write_text("&GLOBAL\n  RUN_TYPE ENERGY\n&END GLOBAL\n", encoding="utf-8")

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(input_dir),
            task_profile="cp2k",
        )
    )

    assert run.live_monitor["monitor_kind"] == "cp2k_single_point"
    assert run.live_monitor["task_family"] == "single_point"
    assert run.live_monitor["phase"] == "awaiting_approval"
    assert run.live_monitor["supports_live_curves"] is True
    assert run.live_monitor["supports_step_metrics"] is False
    assert any(item["kind"] == "main_output" for item in run.live_monitor["artifacts"])
    assert any(item["label"] == "Run Type" for item in run.live_monitor["key_metrics"])


def test_create_run_records_cp2k_task_metadata_and_context_files(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, _ = _prepare_cp2k_inputs(tmp_path, "band_structure_kpath")

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )

    assert run.manifest["cp2k"]["task_id"] == "band_structure_kpath"
    assert run.manifest["cp2k"]["context_file"] == "context.json"
    assert run.manifest["cp2k"]["task_spec_snapshot_file"] == "task_spec_snapshot.json"
    assert Path(run.run_dir).parent == tmp_path / "runs"
    assert run.manifest["current_attempt_index"] == 0
    assert Path(run.inputs_dir).parent.name == "0000"
    assert Path(run.inputs_dir).parent.parent.name == "attempts"
    assert Path(run.inputs_dir, "context.json").exists()
    assert Path(run.inputs_dir, "task_spec_snapshot.json").exists()

    script_name, script_content = automation_module.CP2KWorkflowAdapter().render_submission_bundle(run)
    assert script_name == "job.pbs"
    assert 'OUTPUT_FILE="band_structure_kpath.out"' in script_content


def test_evaluate_cp2k_aimd_health_handles_fatal_and_no_output_grace() -> None:
    rules = automation_module._default_cp2k_aimd_monitoring_rules()
    fatal_live = automation_module._initial_live_monitor(
        scheduler_state="running",
        is_aimd=True,
        target_steps=20,
        health_state="running",
        health_message="running",
        monitor_profile="cp2k_aimd_default",
        ensemble="nve",
    )
    fatal_live["current_step"] = 4
    fatal_live["average_step_duration_seconds"] = 60.0
    fatal_live["last_step_duration_seconds"] = 60.0
    fatal_live["last_progress_at"] = "2026-03-15T00:04:00+00:00"
    fatal = automation_module.evaluate_cp2k_aimd_health(
        fatal_live,
        [],
        {
            "current_step": 4,
            "has_parseable_output": True,
            "fatal_reasons": ["CP2K reported an abort."],
            "ppn": 64,
        },
        rules,
        now_iso="2026-03-15T00:05:00+00:00",
    )

    no_output_live = automation_module._initial_live_monitor(
        scheduler_state="running",
        is_aimd=True,
        target_steps=20,
        health_state="running",
        health_message="running",
        monitor_profile="cp2k_aimd_default",
        ensemble="nve",
    )
    no_output_live["running_started_at"] = "2026-03-15T00:00:00+00:00"
    early = automation_module.evaluate_cp2k_aimd_health(
        no_output_live,
        [],
        {"current_step": None, "has_parseable_output": False, "fatal_reasons": [], "ppn": 64},
        rules,
        now_iso="2026-03-15T00:05:00+00:00",
    )
    late = automation_module.evaluate_cp2k_aimd_health(
        no_output_live,
        [],
        {"current_step": None, "has_parseable_output": False, "fatal_reasons": [], "ppn": 64},
        rules,
        now_iso="2026-03-15T00:20:30+00:00",
    )

    assert fatal["health_state"] == "failed"
    assert fatal["recommendation"] == "stop_and_debug"
    assert fatal["reasons"][0] == "CP2K reported an abort."
    assert early["health_state"] == "no_output_yet"
    assert early["recommendation"] == "continue_watch"
    assert late["health_state"] == "warning"
    assert late["recommendation"] == "inspect_or_stop"


def test_evaluate_cp2k_aimd_health_uses_cost_only_warning_and_nve_drift() -> None:
    rules = automation_module._default_cp2k_aimd_monitoring_rules()
    live = automation_module._initial_live_monitor(
        scheduler_state="running",
        is_aimd=True,
        target_steps=100,
        health_state="running",
        health_message="running",
        monitor_profile="cp2k_aimd_default",
        ensemble="nve",
    )
    live["current_step"] = 10
    live["average_step_duration_seconds"] = 3600.0
    live["last_step_duration_seconds"] = 3600.0
    live["last_progress_at"] = "2026-03-15T00:10:00+00:00"
    cost_only = automation_module.evaluate_cp2k_aimd_health(
        live,
        [],
        {
            "current_step": 10,
            "has_parseable_output": True,
            "fatal_reasons": [],
            "temperature_current_k": None,
            "scf_warning_count_warn_window": 0,
            "scf_warning_count_severe_window": 0,
            "scf_warning_count_recent": 0,
            "ppn": 64,
        },
        rules,
        now_iso="2026-03-15T00:11:00+00:00",
    )

    live["average_step_duration_seconds"] = 60.0
    live["last_step_duration_seconds"] = 60.0
    nve_drift = automation_module.evaluate_cp2k_aimd_health(
        live,
        [],
        {
            "current_step": 20,
            "has_parseable_output": True,
            "fatal_reasons": [],
            "temperature_current_k": None,
            "scf_warning_count_warn_window": 0,
            "scf_warning_count_severe_window": 0,
            "scf_warning_count_recent": 0,
            "total_energy_drift_recent": 0.2,
            "total_energy_drift_window_steps": 20,
            "ppn": 64,
        },
        rules,
        now_iso="2026-03-15T00:11:00+00:00",
    )
    live["ensemble"] = "nvt"
    nvt_same_drift = automation_module.evaluate_cp2k_aimd_health(
        live,
        [],
        {
            "current_step": 20,
            "has_parseable_output": True,
            "fatal_reasons": [],
            "temperature_current_k": None,
            "scf_warning_count_warn_window": 0,
            "scf_warning_count_severe_window": 0,
            "scf_warning_count_recent": 0,
            "total_energy_drift_recent": 0.2,
            "total_energy_drift_window_steps": 20,
            "ppn": 64,
        },
        rules,
        now_iso="2026-03-15T00:11:00+00:00",
    )

    assert cost_only["health_state"] == "warning"
    assert cost_only["recommendation"] == "consider_adjust"
    assert nve_drift["health_state"] == "warning"
    assert nve_drift["recommendation"] == "inspect_or_stop"
    assert nvt_same_drift["health_state"] == "healthy"


def test_evaluate_cp2k_aimd_health_records_actionable_temperature_adjustment_hint() -> None:
    rules = automation_module._default_cp2k_aimd_monitoring_rules()
    live = automation_module._initial_live_monitor(
        scheduler_state="running",
        is_aimd=True,
        target_steps=100,
        health_state="running",
        health_message="running",
        monitor_profile="cp2k_aimd_default",
        ensemble="nvt",
        temperature_target_k=300.0,
        timestep_fs=0.5,
        thermo_timecon_fs=100.0,
    )
    live["current_step"] = 40
    live["average_step_duration_seconds"] = 60.0
    live["last_step_duration_seconds"] = 60.0
    live["last_progress_at"] = "2026-03-15T00:10:00+00:00"

    decision = automation_module.evaluate_cp2k_aimd_health(
        live,
        [],
        {
            "current_step": 40,
            "has_parseable_output": True,
            "fatal_reasons": [],
            "temperature_current_k": 360.0,
            "scf_warning_count_warn_window": 0,
            "scf_warning_count_severe_window": 0,
            "scf_warning_count_recent": 0,
            "ppn": 64,
        },
        rules,
        now_iso="2026-03-15T00:11:00+00:00",
    )

    temp_item = next(item for item in decision["why_items"] if item["title"] == "Temperature Drift")
    assert decision["health_state"] == "warning"
    assert "THERMO_TIMECON_FS 100.0 -> 50.0 fs" in temp_item["suggestion"]
    assert "TIMESTEP_FS 0.50 -> 0.25 fs" in temp_item["suggestion"]


def test_parse_cp2k_live_snapshot_normalizes_cumulative_used_time(tmp_path: Path) -> None:
    (tmp_path / "SiC.ener").write_text(
        "\n".join(
            [
                "# header",
                "1 1.0 0.1 300.0 -10.0 0.0 60.0",
                "2 2.0 0.1 301.0 -10.1 0.0 120.0",
                "3 3.0 0.1 302.0 -10.2 0.0 180.0",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    snapshot = automation_module._parse_cp2k_live_snapshot(
        tmp_path,
        ensemble="nve",
        timestep_fs=1.0,
        atom_count=8,
        scf_warn_window_steps=10,
        scf_severe_window_steps=10,
        fatal_patterns=[],
    )

    assert snapshot["current_step"] == 3
    assert snapshot["cpu_time_per_step"] == 60.0
    assert snapshot["cpu_time_per_step_median_recent"] == 60.0
    assert "walltime" not in snapshot["diagnostics"]


def test_evaluate_cp2k_aimd_health_prioritizes_scf_before_late_energy_signals() -> None:
    rules = automation_module._default_cp2k_aimd_monitoring_rules()
    live = automation_module._initial_live_monitor(
        scheduler_state="running",
        is_aimd=True,
        target_steps=100,
        health_state="running",
        health_message="running",
        monitor_profile="cp2k_aimd_default",
        ensemble="nvt",
        temperature_target_k=300.0,
        timestep_fs=0.5,
        atom_count=64,
    )
    live["current_step"] = 50
    live["average_step_duration_seconds"] = 60.0
    live["last_step_duration_seconds"] = 60.0
    live["last_progress_at"] = "2026-03-15T00:10:00+00:00"

    decision = automation_module.evaluate_cp2k_aimd_health(
        live,
        [],
        {
            "current_step": 50,
            "has_parseable_output": True,
            "fatal_reasons": [],
            "temperature_current_k": 420.0,
            "scf_warning_count_warn_window": 3,
            "scf_warning_count_severe_window": 3,
            "scf_warning_count_recent": 3,
            "ppn": 64,
            "diagnostics": {
                "atom_count": 64,
                "ensemble": "nvt",
                "temperature": {
                    "reference_k": 300.0,
                    "theoretical_sigma_k": 26.516504294495533,
                    "average_delta_k": 95.0,
                    "std_k": 100.0,
                    "drift_k_per_ps": 18.0,
                    "spike_k": 320.0,
                    "spike_step": 48,
                },
                "energy": {
                    "potential_sigma_au": 0.01,
                    "potential_spike_au": 0.25,
                    "potential_spike_step": 48,
                    "potential_early_late_delta_au": 0.0,
                    "conserved_energy_total_drift_au": 0.0,
                    "nve_energy_drift_mev_atom_ps": None,
                },
                "scf": {
                    "points": 50,
                    "not_converged_count": 0,
                    "not_converged_steps": [],
                    "iteration_mean": 10.0,
                    "iteration_std": 2.0,
                    "iteration_trend_per_step": 0.25,
                    "iteration_outlier_steps": [47, 48],
                    "outer_scf_total": 8,
                    "outer_scf_fraction": 0.16,
                    "last_scf_iterations": 22,
                },
                "pressure": {},
                "cell": {},
                "trajectory": {},
            },
        },
        rules,
        now_iso="2026-03-15T00:11:00+00:00",
    )

    assert decision["health_state"] == "warning"
    assert "SCF iterations are becoming irregular" in decision["reasons"][0]
    assert any("Potential-energy and temperature spikes coincide" in item for item in decision["reasons"][1:])
    why_titles = [item["title"] for item in decision["why_items"]]
    assert why_titles.index("SCF Iterations") < why_titles.index("Temperature Mean")
    assert why_titles.index("Potential Energy Spike") < why_titles.index("Temperature Spike")


def test_evaluate_cp2k_aimd_health_does_not_raise_standalone_nve_temperature_drift() -> None:
    rules = automation_module._default_cp2k_aimd_monitoring_rules()
    live = automation_module._initial_live_monitor(
        scheduler_state="running",
        is_aimd=True,
        target_steps=100,
        health_state="running",
        health_message="running",
        monitor_profile="cp2k_aimd_default",
        ensemble="nve",
        timestep_fs=0.5,
        atom_count=64,
    )
    live["current_step"] = 40
    live["average_step_duration_seconds"] = 60.0
    live["last_step_duration_seconds"] = 60.0
    live["last_progress_at"] = "2026-03-15T00:10:00+00:00"

    decision = automation_module.evaluate_cp2k_aimd_health(
        live,
        [],
        {
            "current_step": 40,
            "has_parseable_output": True,
            "fatal_reasons": [],
            "ppn": 64,
            "diagnostics": {
                "atom_count": 64,
                "ensemble": "nve",
                "temperature": {
                    "reference_k": 300.0,
                    "theoretical_sigma_k": 26.5,
                    "drift_k_per_ps": 18.0,
                },
                "energy": {
                    "nve_energy_drift_mev_atom_ps": None,
                },
                "walltime": {},
                "scf": {},
                "pressure": {},
                "cell": {},
                "trajectory": {},
            },
        },
        rules,
        now_iso="2026-03-15T00:11:00+00:00",
    )

    assert decision["health_state"] == "healthy"
    assert all(item["title"] != "Temperature Drift" for item in decision["why_items"])


def test_analyze_cp2k_scf_output_detects_inner_loop_max_hit_without_hard_failure() -> None:
    text = "\n".join(
        [
            "MD| Step number 1",
            "Leaving inner SCF loop after reaching   180 steps.",
            "outer SCF iter =    1 RMS gradient =   0.19E-04 energy =      -3501.0146901763",
            "SCF run converged in 12 steps",
        ]
    )

    summary = automation_module._analyze_cp2k_scf_output(text)

    assert summary["not_converged_count"] == 0
    assert summary["inner_max_hit_count"] == 1
    assert summary["inner_max_hit_steps"] == [1]


def test_parse_cp2k_main_out_marks_inner_loop_max_hit_status() -> None:
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "case.out"
        path.write_text(
            "\n".join(
                [
                    "Leaving inner SCF loop after reaching   180 steps.",
                    "outer SCF iter =    1 RMS gradient =   0.19E-04 energy =      -3501.0146901763",
                ]
            )
            + "\n",
            encoding="utf-8",
        )

        from autosimlab.cp2k.parsers import parse_cp2k_main_out

        payload = parse_cp2k_main_out([path], max_scf=180)
        assert payload["last_scf_status"] == "inner_loop_max_hit"
        assert payload["last_scf_steps"] == 180
        assert payload["inner_loop_max_hit_count"] == 1


def test_parse_cp2k_main_out_counts_not_converged_without_reported_steps() -> None:
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "case.out"
        path.write_text(
            "\n".join(
                [
                    "SCF WAVEFUNCTION OPTIMIZATION",
                    "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.0000000",
                    "  *** SCF run NOT converged ***",
                ]
            )
            + "\n",
            encoding="utf-8",
        )

        from autosimlab.cp2k.parsers import parse_cp2k_main_out

        payload = parse_cp2k_main_out([path], max_scf=80)
        assert payload["last_scf_status"] == "not_converged"
        assert payload["last_scf_steps"] == 1
        assert payload["scf_not_converged_count"] == 1
        assert payload["scf_cycles"][0]["converged"] is False
        assert payload["scf_cycles"][0]["iterations_count"] == 1


def test_parse_cp2k_main_out_marks_active_oscillatory_cycle_as_running() -> None:
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "case.out"
        path.write_text(
            "\n".join(
                [
                    " --------  Informations at step =     4 ------------",
                    "SCF WAVEFUNCTION OPTIMIZATION",
                    "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.0000000",
                    "  2 OT DIIS     0.80E-01    0.4     0.02000000   -9.8000000",
                    "  3 OT DIIS     0.80E-01    0.5     0.01500000  -10.1000000",
                ]
            )
            + "\n",
            encoding="utf-8",
        )

        from autosimlab.cp2k.parsers import parse_cp2k_main_out

        payload = parse_cp2k_main_out([path], max_scf=180, eps_scf=1.0e-6)
        assert payload["last_scf_status"] == "running"
        assert payload["last_scf_steps"] == 3
        assert payload["scf_not_converged_count"] == 0
        assert payload["last_scf_mode"] == "oscillatory_in_progress"
        assert payload["last_scf_diagnostic_mode"] == "ot_in_progress"


def test_parse_cp2k_main_out_extracts_optimization_steps_from_alternative_headers() -> None:
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "case.out"
        path.write_text(
            "\n".join(
                [
                    " OPTIMIZATION STEP:     1",
                    "  Total Energy         =       -10.100000000",
                    "  Real energy change   =        -0.100000000",
                    "  Max. step size       =         0.0020000000",
                    "  Conv. limit for step =         0.0030000000",
                    "  Convergence in step  =                   YES",
                    " STEP NUMBER 2",
                    "  Total Energy         =       -10.200000000",
                    "  Real energy change   =        -0.100000000",
                    "  Max. gradient        =         0.0003000000",
                    "  Conv. limit for grad =         0.0004500000",
                    "  Convergence in grad  =                   YES",
                ]
            )
            + "\n",
            encoding="utf-8",
        )

        from autosimlab.cp2k.parsers import parse_cp2k_main_out

        payload = parse_cp2k_main_out([path], max_scf=80)
        assert payload["optimization_step_count"] == 2
        assert payload["optimization_latest_step"] == 2
        assert payload["geo_step_if_detectable"] == 2


def test_parse_cp2k_main_out_extracts_opt_block_convergence_bundle() -> None:
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "case.out"
        path.write_text(
            "\n".join(
                [
                    "OPTIMIZATION STEP:      12",
                    "OPT| **************************************************************************",
                    "OPT| Step number                                                             12",
                    "OPT| Optimization method                                                  LBFGS",
                    "OPT| Total energy [hartree]                                    -3501.0258571334",
                    "OPT| Effective energy change [hartree]                            -0.0001989588",
                    "OPT| Decrease in energy                                                     YES",
                    "OPT| Used time [s]                                                       98.206",
                    "OPT| Maximum step size                                             0.0284084430",
                    "OPT| Convergence limit for maximum step size                       0.0012000000",
                    "OPT| Maximum step size is converged                                          NO",
                    "OPT| RMS step size                                                 0.0039486633",
                    "OPT| Convergence limit for RMS step size                           0.0008000000",
                    "OPT| RMS step size is converged                                              NO",
                    "OPT| Maximum gradient                                              0.0011883960",
                    "OPT| Convergence limit for maximum gradient                        0.0004500000",
                    "OPT| Maximum gradient is converged                                           NO",
                    "OPT| RMS gradient                                                  0.0002532811",
                    "OPT| Convergence limit for RMS gradient                            0.0003000000",
                    "OPT| RMS gradient is converged                                              YES",
                ]
            )
            + "\n",
            encoding="utf-8",
        )

        from autosimlab.cp2k.parsers import parse_cp2k_main_out

        payload = parse_cp2k_main_out([path], max_scf=80)
        [step] = payload["optimization_steps"]
        assert payload["optimization_step_count"] == 1
        assert payload["optimization_latest_step"] == 12
        assert payload["optimization_latest_opt_method"] == "LBFGS"
        assert payload["optimization_latest_energy_decrease"] is True
        assert step["convergence"]["max_step"]["limit"] == 0.0012
        assert step["convergence"]["max_grad"]["value"] == 0.001188396
        assert step["convergence"]["rms_grad"]["converged"] is True
        assert step["all_converged"] is False


def test_parse_cp2k_main_out_extracts_per_step_geoopt_cost_features() -> None:
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "case.out"
        path.write_text(
            "\n".join(
                [
                    "SCF WAVEFUNCTION OPTIMIZATION",
                    "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.0000000",
                    "  *** SCF run converged in    2 steps ***",
                    "SCF WAVEFUNCTION OPTIMIZATION",
                    "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.0500000",
                    "  *** SCF run converged in    3 steps ***",
                    " --------  Informations at step =     1 ------------",
                    "  Optimization Method   = LBFGS",
                    "  Total Energy         =       -10.100000000",
                    "  Used time            =               20.000",
                    "  Max. step size       =         0.0040000000",
                    "  Conv. limit for step =         0.0030000000",
                    "  RMS step size        =         0.0020000000",
                    "  Conv. limit for RMS  =         0.0015000000",
                    "  Max. gradient        =         0.0012000000",
                    "  Conv. limit for grad =         0.0004500000",
                    "  RMS gradient         =         0.0006000000",
                    "  Conv. limit for RMS  =         0.0003000000",
                    "SCF WAVEFUNCTION OPTIMIZATION",
                    "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.0800000",
                    " outer SCF loop converged in 2 iterations or 8 steps",
                    " --------  Informations at step =     2 ------------",
                    "  Optimization Method   = LBFGS",
                    "  Total Energy         =       -10.150000000",
                    "  Used time            =               18.000",
                    "  Max. step size       =         0.0035000000",
                    "  Conv. limit for step =         0.0030000000",
                    "  RMS step size        =         0.0018000000",
                    "  Conv. limit for RMS  =         0.0015000000",
                    "  Max. gradient        =         0.0009000000",
                    "  Conv. limit for grad =         0.0004500000",
                    "  RMS gradient         =         0.0004500000",
                    "  Conv. limit for RMS  =         0.0003000000",
                ]
            )
            + "\n",
            encoding="utf-8",
        )

        from autosimlab.cp2k.parsers import parse_cp2k_main_out

        payload = parse_cp2k_main_out([path], max_scf=80)
        first, second = payload["optimization_steps"]
        assert first["force_evals"] == 2
        assert first["scf_inner_steps"] == 5
        assert first["outer_scf_iters"] == 0
        assert second["force_evals"] == 1
        assert second["scf_inner_steps"] == 8
        assert second["outer_scf_iters"] == 2


def test_parse_cp2k_main_out_detects_ot_energy_rise_mode() -> None:
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "case.out"
        path.write_text(
            "\n".join(
                [
                    "&OT",
                    "  MINIMIZER DIIS",
                    "  PRECONDITIONER FULL_ALL",
                    "SCF WAVEFUNCTION OPTIMIZATION",
                    "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.0000000",
                    "  2 OT DIIS     0.80E-01    0.4     0.02000000   -9.8000000",
                    "  3 OT DIIS     0.80E-01    0.5     0.01500000  -10.1000000",
                    "  *** SCF run converged in    35 steps ***",
                ]
            )
            + "\n",
            encoding="utf-8",
        )

        from autosimlab.cp2k.parsers import parse_cp2k_main_out

        payload = parse_cp2k_main_out([path], max_scf=80, eps_scf=1.0e-6)
        assert payload["scf_method"] == "ot"
        assert payload["last_scf_diagnostic_mode"] == "ot_energy_rise"
        assert payload["ot_minimizer"] == "DIIS"


def test_parse_cp2k_ot_iteration_line_uses_total_energy_not_delta_e() -> None:
    from autosimlab.cp2k.parsers import _parse_cp2k_scf_iteration_line

    row = _parse_cp2k_scf_iteration_line(
        "    26 OT CG       0.22E-01    2.7     0.00000103     -3501.0306867097 -3.20E-08"
    )

    assert row is not None
    assert row["density_change"] == 0.00000103
    assert row["energy"] == -3501.0306867097
    assert row["energy_change"] == -3.20e-08


def test_parse_cp2k_main_out_detects_diag_charge_sloshing_and_settings() -> None:
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "case.out"
        path.write_text(
            "\n".join(
                [
                    "&DIAGONALIZATION",
                    "&SMEAR",
                    "  ELECTRONIC_TEMPERATURE 300",
                    "ADDED_MOS 8",
                    "METHOD BROYDEN_MIXING",
                    "ALPHA 0.30",
                    "NBROYDEN 8",
                    "SCF WAVEFUNCTION OPTIMIZATION",
                    "  1 P_Mix/Diag. 0.30E+00    0.5     -10.0000000    -1.00E-01",
                    "  2 P_Mix/Diag. 0.30E+00    0.4      -9.8000000     2.00E-01",
                    "  3 P_Mix/Diag. 0.30E+00    0.5     -10.0500000    -2.50E-01",
                    "  4 P_Mix/Diag. 0.30E+00    0.4      -9.8200000     2.30E-01",
                    "  *** SCF run converged in    60 steps ***",
                ]
            )
            + "\n",
            encoding="utf-8",
        )

        from autosimlab.cp2k.parsers import parse_cp2k_main_out

        payload = parse_cp2k_main_out([path], max_scf=120, eps_scf=1.0e-6)
        assert payload["scf_method"] == "diag"
        assert payload["last_scf_diagnostic_mode"] == "diag_charge_sloshing"
        assert payload["scf_smearing_enabled"] is True
        assert payload["scf_added_mos"] == 8
        assert payload["diag_alpha"] == 0.3


def test_parse_cp2k_main_out_flags_late_scf_rehardening() -> None:
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "case.out"
        lines = []
        for step, steps in enumerate((8, 6, 4, 4, 7, 10), start=1):
            lines.extend(
                [
                    f" --------  Informations at step =     {step} ------------",
                    "SCF WAVEFUNCTION OPTIMIZATION",
                    "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.0000000",
                    f"  *** SCF run converged in    {steps} steps ***",
                ]
            )
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        from autosimlab.cp2k.parsers import parse_cp2k_main_out

        payload = parse_cp2k_main_out([path], max_scf=80)
        assert payload["scf_late_rise_detected"] is True
        assert payload["scf_late_rise_start_step"] == 5


def test_evaluate_non_aimd_health_uses_geopt_in_progress_scf_wording() -> None:
    report = MonitorReport(
        task_id="geo_opt_periodic_gamma_ot",
        status="RUNNING_WARN",
        reasons=[],
        metric_results=[],
    )
    metric_map = {
        "shared_scf_diagnostics": MetricEvaluation(
            metric_id="shared_scf_diagnostics",
            what="SCF 收敛健康检查",
            parser="cp2k_main_out",
            status="warn",
            source_files=[],
            values={
                "last_scf_status": "running",
                "last_scf_mode": "oscillatory_in_progress",
                "last_scf_steps": 83,
                "scf_not_converged_count": 0,
                "scf_iteration_outlier_count": 0,
                "scf_iteration_mean": 83.0,
                "scf_iteration_std": 0.0,
                "scf_late_rise_detected": False,
            },
        )
    }

    decision = automation_module._evaluate_non_aimd_spec_health(
        "geo_opt_periodic_gamma_ot",
        report,
        metric_map,
        run_status="running",
    )

    assert decision["health_state"] == "watch"
    assert decision["reasons"][0] == "The current ionic step is still inside SCF, so keep watching until this step finishes."
    [item] = decision["why_items"]
    assert item["title"] == "SCF Convergence Pattern"
    assert item["measured"] == "pattern=oscillatory (current cycle still running) · current=83 iter"
    assert item.get("suggestion") is None
    assert item["detail"] == "The current ionic step is still inside SCF, so keep watching until this step finishes."


def test_evaluate_non_aimd_health_flags_diag_sloshing_smearing_and_added_mos() -> None:
    report = MonitorReport(
        task_id="sp_periodic_kpoints_smearing",
        status="RUNNING_WARN",
        reasons=[],
        metric_results=[],
    )
    metric_map = {
        "shared_scf_diagnostics": MetricEvaluation(
            metric_id="shared_scf_diagnostics",
            what="SCF 收敛健康检查",
            parser="cp2k_main_out",
            status="warn",
            source_files=[],
            values={
                "scf_method": "diag",
                "last_scf_status": "converged",
                "last_scf_mode": "oscillatory_converged",
                "last_scf_diagnostic_mode": "diag_charge_sloshing",
                "scf_not_converged_count": 0,
                "scf_iteration_outlier_count": 0,
                "scf_iteration_mean": 60.0,
                "scf_iteration_std": 0.0,
                "scf_late_rise_detected": False,
                "scf_smearing_enabled": False,
                "scf_added_mos": 8,
                "diag_alpha": 0.3,
                "diag_mixing_method": "BROYDEN_MIXING",
            },
        )
    }

    decision = automation_module._evaluate_non_aimd_spec_health(
        "sp_periodic_kpoints_smearing",
        report,
        metric_map,
        run_status="running",
    )

    why_titles = {item["title"] for item in decision["why_items"]}
    diag_ids = {item["id"] for item in decision["diagnostics"]["entries"]}
    assert "Charge Sloshing" in why_titles
    assert "SMEARING Setup" in why_titles
    assert "ADDED_MOS Buffer" in why_titles
    assert {"diag_charge_sloshing", "smearing_missing", "added_mos_low"} <= diag_ids


def test_evaluate_cp2k_aimd_health_flags_inner_loop_max_hit_as_early_warning() -> None:
    rules = automation_module._default_cp2k_aimd_monitoring_rules()
    live = automation_module._initial_live_monitor(
        scheduler_state="running",
        is_aimd=True,
        target_steps=100,
        health_state="running",
        health_message="running",
        monitor_profile="cp2k_aimd_default",
        ensemble="nvt",
        temperature_target_k=300.0,
        timestep_fs=0.5,
        max_scf=180,
    )
    live["current_step"] = 40
    live["average_step_duration_seconds"] = 60.0
    live["last_step_duration_seconds"] = 60.0
    live["last_progress_at"] = "2026-03-15T00:10:00+00:00"

    decision = automation_module.evaluate_cp2k_aimd_health(
        live,
        [],
        {
            "current_step": 40,
            "has_parseable_output": True,
            "fatal_reasons": [],
            "ppn": 64,
            "diagnostics": {
                "atom_count": 64,
                "ensemble": "nvt",
                "temperature": {},
                "energy": {},
                "scf": {
                    "points": 10,
                    "not_converged_count": 0,
                    "not_converged_steps": [],
                    "inner_max_hit_count": 3,
                    "inner_max_hit_steps": [4, 5, 6],
                    "inner_max_hit_fraction": 0.3,
                    "iteration_mean": 90.0,
                    "iteration_std": 10.0,
                    "iteration_trend_per_step": 0.0,
                    "iteration_outlier_steps": [],
                    "outer_scf_total": 3,
                    "outer_scf_fraction": 0.3,
                    "last_scf_iterations": 180,
                },
                "pressure": {},
                "cell": {},
                "trajectory": {},
            },
        },
        rules,
        now_iso="2026-03-15T00:11:00+00:00",
    )

    assert decision["health_state"] == "warning"
    assert any(item["title"] == "Inner SCF hit MAX_SCF" for item in decision["why_items"])
    assert "scf" not in decision["diagnostics"]


def test_evaluate_cp2k_aimd_health_builds_grouped_non_scf_diagnostics() -> None:
    rules = automation_module._default_cp2k_aimd_monitoring_rules()
    live = automation_module._initial_live_monitor(
        scheduler_state="running",
        is_aimd=True,
        target_steps=100,
        health_state="running",
        health_message="running",
        monitor_profile="cp2k_aimd_default",
        ensemble="nvt",
        temperature_target_k=300.0,
        timestep_fs=0.5,
        max_scf=180,
    )
    live["current_step"] = 40
    live["average_step_duration_seconds"] = 60.0
    live["last_step_duration_seconds"] = 90.0
    live["last_progress_at"] = "2026-03-15T00:10:00+00:00"

    decision = automation_module.evaluate_cp2k_aimd_health(
        live,
        [],
        {
            "current_step": 40,
            "temperature_current_k": 360.0,
            "has_parseable_output": True,
            "fatal_reasons": [],
            "ppn": 64,
            "diagnostics": {
                "atom_count": 64,
                "ensemble": "nvt",
                "temperature": {
                    "reference_k": 300.0,
                    "theoretical_sigma_k": 10.0,
                    "average_delta_k": 40.0,
                    "std_k": 35.0,
                    "drift_k_per_ps": 12.0,
                    "spike_k": 120.0,
                    "spike_step": 22,
                },
                "energy": {
                    "potential_sigma_au": 0.001,
                    "potential_spike_au": 0.02,
                    "potential_spike_step": 21,
                },
                "scf": {
                    "points": 10,
                    "not_converged_count": 0,
                    "not_converged_steps": [],
                    "inner_max_hit_count": 0,
                    "inner_max_hit_steps": [],
                    "inner_max_hit_fraction": 0.0,
                    "iteration_mean": 30.0,
                    "iteration_std": 2.0,
                    "iteration_trend_per_step": 0.0,
                    "iteration_outlier_steps": [],
                    "outer_scf_total": 0,
                    "outer_scf_fraction": 0.0,
                    "last_scf_iterations": 28,
                },
                "pressure": {},
                "cell": {},
                "trajectory": {
                    "window_frame_count": 20,
                    "check_interval": 1,
                    "distance_anomaly_count": 1,
                    "worst_distance_pair": "Si-H",
                    "worst_distance_anomaly_angstrom": 0.8,
                    "worst_distance_threshold_angstrom": 1.2,
                    "worst_distance_hard_floor_angstrom": 1.0,
                    "worst_distance_step": 20,
                    "worst_distance_atoms": [1, 2],
                },
            },
        },
        rules,
        now_iso="2026-03-15T00:11:00+00:00",
    )

    diag = decision["diagnostics"]
    diag_ids = {item["id"] for item in diag["entries"]}
    assert "scf" not in diag
    assert {"temperature_mean", "temperature_fluctuation", "temperature_drift", "temperature_spike"} <= diag_ids
    assert {"energy_potential_spike", "trajectory_min_distance"} <= diag_ids
    assert set(diag["sections"]) >= {"temperature", "energy", "trajectory"}
    assert "pressure" in {item["section"] for item in diag["registry"]}


def test_pressure_comparison_is_disabled_when_stress_unit_is_unknown(tmp_path: Path) -> None:
    (tmp_path / "SiC-stress.dat").write_text("1 1.5\n2 1.2\n3 1.1\n4 1.0\n", encoding="utf-8")

    summary = automation_module._analyze_cp2k_pressure_summary(tmp_path / "SiC-stress.dat", target_pressure_bar=1.0)

    assert summary["comparison_ready"] is False
    assert summary["target_delta"] is None


def test_build_distance_thresholds_uses_adaptive_pair_thresholds() -> None:
    rules = automation_module._default_cp2k_aimd_monitoring_rules()
    frames = []
    for index in range(60):
        distance = 1.95 + (0.01 if index % 2 else -0.01)
        frames.append(
            {
                "frame_index": index + 1,
                "step_index": index + 1,
                "atom_count": 2,
                "elements": ["Li", "O"],
                "positions": [(0.0, 0.0, 0.0), (distance, 0.0, 0.0)],
                "cell_matrix": None,
            }
        )

    payload = automation_module._build_distance_thresholds(frames, cell_rows=[], atom_count_hint=2, rules=rules)
    pair = ("Li", "O")

    assert payload["thresholds"][pair] > automation_module._hard_floor_distance(pair, factor=0.5)
    assert payload["meta"][pair]["source"] == "adaptive"


def test_analyze_cp2k_trajectory_summary_flags_pair_specific_distance_anomaly(tmp_path: Path) -> None:
    lines = []
    for index in range(70):
        distance = 1.95 + (0.01 if index % 2 else -0.01)
        if index >= 68:
            distance = 0.80
        lines.extend(
            [
                "2",
                f"step {index + 1}",
                "Li 0.0 0.0 0.0",
                f"O {distance:.3f} 0.0 0.0",
            ]
        )
    path = tmp_path / "traj.extxyz"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    rules = automation_module._default_cp2k_aimd_monitoring_rules()
    summary = automation_module._analyze_cp2k_trajectory_summary(
        path,
        cell_rows=[],
        atom_count_hint=2,
        rules=rules,
    )

    assert summary["adaptive_threshold_count"] >= 1
    assert summary["distance_anomaly_count"] >= 1
    assert summary["worst_distance_pair"] == "Li-O"
    assert summary["worst_distance_anomaly_angstrom"] == 0.8
    assert summary["worst_distance_threshold_angstrom"] > 0.8


def test_cp2k_spec_aimd_monitor_uses_advanced_health_reasoning(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, context = _prepare_cp2k_inputs(tmp_path, "aimd_nvt_gamma")
    project = str(context.as_template_context()["PROJECT"])

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )
    run = service.approve(run.run_id, action="submit")
    broker.runner.job_state = "R"
    [run] = service.poll_runs(run.run_id)

    broker.runner.fetch_payloads = {
        f"{project}.out": "\n".join(
            [
                "MD| Step number 1",
                "SCF run converged in 8 steps",
                "MD| Step number 2",
                "SCF run converged in 11 steps",
                "MD| Step number 3",
                "SCF run NOT converged after 80 steps",
            ]
        )
        + "\n",
        f"{project}.ener": "# header\n1 0.5 0.1 300.0 -10.0 0.0 60.0\n2 1.0 0.1 301.0 -10.1 0.0 62.0\n3 1.5 0.1 420.0 -8.5 0.0 140.0\n",
        f"{project}.restart": "restart\n",
        f"{project}-pos.extxyz": "\n".join(
            [
                "2",
                "step 1",
                "H 0.0 0.0 0.0",
                "H 0.7 0.0 0.0",
                "2",
                "step 2",
                "H 0.0 0.0 0.0",
                "H 0.7 0.0 0.0",
                "2",
                "step 3",
                "H 0.0 0.0 0.0",
                "H 0.6 0.0 0.0",
            ]
        )
        + "\n",
        "job.pbs": "#!/bin/bash\n",
    }
    broker.runner.monitor_files = {
        f"{project}.out": {"size": 240, "mtime": 10},
        f"{project}.ener": {"size": 180, "mtime": 10},
        f"{project}.restart": {"size": 20, "mtime": 10},
        f"{project}-pos.extxyz": {"size": 180, "mtime": 10},
    }

    [run] = service.monitor_live_runs(run.run_id)

    assert run.live_monitor["cp2k_task_id"] == "aimd_nvt_gamma"
    assert run.live_monitor["health_state"] == "failed"
    assert "unconverged SCF" in run.live_monitor["reasons"][0]
    assert run.live_monitor["health_decision"]["why_items"]


def test_parse_cp2k_live_snapshot_ignores_pressure_for_nvt(tmp_path: Path) -> None:
    (tmp_path / "test212.out").write_text("MD| Step number 2\nPROGRAM ENDED AT\n", encoding="utf-8")
    (tmp_path / "test212.ener").write_text(
        "# header\n1 0.5 0.1 300.0 -10.0 0.0 60.0\n2 1.0 0.1 301.0 -10.1 0.0 61.0\n",
        encoding="utf-8",
    )
    (tmp_path / "test212-stress.dat").write_text(
        "1 1.5 1.5 1.5 0 0 0\n2 1.2 1.2 1.2 0 0 0\n",
        encoding="utf-8",
    )

    snapshot = automation_module._parse_cp2k_live_snapshot(
        tmp_path,
        ensemble="nvt",
        temperature_target_k=300.0,
        timestep_fs=0.5,
        scf_warn_window_steps=10,
        scf_severe_window_steps=20,
        fatal_patterns=[],
    )

    assert snapshot["stress_file_path"] is None
    assert snapshot["latest_stress_norm_or_pressure"] is None
    assert snapshot["diagnostics"]["pressure"] == {}


def test_get_run_detail_backfills_completed_cp2k_aimd_monitor_from_local_outputs(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, context = _prepare_cp2k_inputs(tmp_path, "aimd_nvt_gamma")
    project = str(context.as_template_context()["PROJECT"])

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )
    raw_dir = Path(run.raw_results_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / f"{project}.out").write_text("MD| Step number 3\nSCF run converged in 9 steps\nPROGRAM ENDED AT\n", encoding="utf-8")
    (raw_dir / f"{project}.ener").write_text(
        "# header\n1 0.5 0.1 300.0 -10.0 0.0 60.0\n2 1.0 0.1 301.0 -10.1 0.0 62.0\n3 1.5 0.1 302.0 -10.2 0.0 61.0\n",
        encoding="utf-8",
    )
    (raw_dir / f"{project}.restart").write_text("restart\n", encoding="utf-8")
    (raw_dir / f"{project}-pos.extxyz").write_text(
        "2\nstep 1\nH 0 0 0\nH 0.7 0 0\n2\nstep 2\nH 0 0 0\nH 0.71 0 0\n2\nstep 3\nH 0 0 0\nH 0.72 0 0\n",
        encoding="utf-8",
    )
    run.status = "completed"
    run.live_monitor = {
        "monitor_kind": "cp2k_aimd",
        "task_family": "aimd",
        "is_aimd": True,
        "ensemble": "nvt",
    }
    repo.update_run(run)

    detail = service.get_run_detail(run.run_id)

    assert detail["live_monitor"]["temperature_target_k"] == 300.0
    assert detail["live_monitor"]["health_decision"]["available"] is True
    assert detail["live_monitor"]["aimd_diagnostics"]["temperature"]["reference_k"] == 300.0
    assert isinstance(detail["live_monitor"]["aimd_diagnostics"]["entries"], list)
    assert "scf" not in detail["live_monitor"]["aimd_diagnostics"]
    assert detail["live_monitor"]["current_step"] == 3


def test_get_run_detail_backfills_temperature_target_from_cp2k_output_when_inputs_are_missing(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, context = _prepare_cp2k_inputs(tmp_path, "aimd_nvt_gamma")
    project = str(context.as_template_context()["PROJECT"])

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )
    raw_dir = Path(run.raw_results_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / f"{project}.out").write_text(
        "\n".join(
            [
                " MD_PAR| Ensemble type                                                       NVT",
                " MD_PAR| Temperature [K]                                              300.000000",
                " MD_PAR| Time step [fs]                                                 0.500000",
                " MD| Step number 3",
                " SCF run converged in 9 steps",
                " PROGRAM ENDED AT",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (raw_dir / f"{project}.ener").write_text(
        "# header\n1 0.5 0.1 300.0 -10.0 0.0 60.0\n2 1.0 0.1 301.0 -10.1 0.0 62.0\n3 1.5 0.1 302.0 -10.2 0.0 61.0\n",
        encoding="utf-8",
    )
    inputs_dir = Path(run.inputs_dir)
    if inputs_dir.exists():
        for child in sorted(inputs_dir.rglob("*"), reverse=True):
            if child.is_file():
                child.unlink()
            elif child.is_dir():
                child.rmdir()
        inputs_dir.rmdir()
    run.status = "completed"
    run.live_monitor = {
        "monitor_kind": "cp2k_aimd",
        "task_family": "aimd",
        "is_aimd": True,
        "ensemble": "nvt",
    }
    repo.update_run(run)

    detail = service.get_run_detail(run.run_id)

    assert detail["live_monitor"]["temperature_target_k"] == 300.0
    assert detail["live_monitor"]["timestep_fs"] == 0.5


def test_get_run_detail_keeps_completed_geo_opt_from_showing_stalled_when_outputs_are_old(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, context = _prepare_cp2k_inputs(tmp_path, "geo_opt_periodic_gamma_ot")
    project = str(context.as_template_context()["PROJECT"])

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )
    raw_dir = Path(run.raw_results_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / f"{project}.out").write_text(
        "\n".join(
            [
                "SCF WAVEFUNCTION OPTIMIZATION",
                "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.0000000",
                "  *** SCF run converged in    2 steps ***",
                " --------  Informations at step =     1 ------------",
                "  Optimization Method   = LBFGS",
                "  Total Energy         =       -10.100000000",
                "  Real energy change   =        -0.100000000",
                "  Used time            =               12.000",
                "  Convergence check :",
                "  Max. step size       =         0.0010000000",
                "  Conv. limit for step =         0.0012000000",
                "  Convergence in step  =                   YES",
                "  RMS step size        =         0.0005000000",
                "  Conv. limit for RMS  =         0.0008000000",
                "  Convergence in RMS   =                   YES",
                "  Max. gradient        =         0.0003000000",
                "  Conv. limit for grad =         0.0004500000",
                "  Convergence in grad  =                   YES",
                "  RMS gradient         =         0.0002000000",
                "  Conv. limit for RMS  =         0.0003000000",
                "  Convergence in RMS   =                   YES",
                "PROGRAM ENDED AT",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (raw_dir / f"{project}-geo.extxyz").write_text("1\nstep 1\nH 0.0 0.0 0.0\n", encoding="utf-8")
    (raw_dir / f"{project}-forces.xyz").write_text("1\nstep 1\nH 0.0 0.0 0.0002\n", encoding="utf-8")
    (raw_dir / f"{project}.restart").write_text("restart\n", encoding="utf-8")
    for path in raw_dir.iterdir():
        os.utime(path, (1, 1))
    run.status = "completed"
    run.live_monitor = {
        "monitor_kind": "cp2k_geometry_optimization",
        "task_family": "geometry_optimization",
    }
    repo.update_run(run)

    detail = service.get_run_detail(run.run_id)

    assert detail["run"]["status"] == "completed"
    assert detail["live_monitor"]["health_state"] == "healthy"
    assert detail["live_monitor"]["health_decision"]["health_state"] == "healthy"


def test_cp2k_automation_flow_completes_without_postprocessing(tmp_path: Path) -> None:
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
    assert run.status == "completed"


def test_cancel_remote_cp2k_run_cancels_scheduler_job(tmp_path: Path) -> None:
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
    assert len(run.manifest["submission_history"]) == 1
    assert run.manifest["submission_history"][0]["action"] == "submit"
    assert run.manifest["submission_history"][0]["remote_dir"] == run.remote_dir
    broker.runner.job_state = "R"
    [run] = service.poll_runs(run.run_id)

    run = service.cancel(run.run_id)

    assert run.status == "cancelled"
    assert run.live_monitor["scheduler_state"] == "cancelled"
    assert broker.runner.cancelled_job_ids == ["12345.node200"]


def test_cancel_shows_cancelling_until_scheduler_confirms_stop(tmp_path: Path) -> None:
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
    [run] = service.poll_runs(run.run_id)

    original_run = broker.runner.run

    def delayed_cancel(args, *, check=False, input_text=None, timeout=None):
        command = list(args)
        if command[:1] == ["ssh"] and "qdel" in command[-1]:
            broker.runner.cancelled_job_ids.append("12345.node200")
            return CommandResult(returncode=0, stdout="", stderr="")
        return original_run(args, check=check, input_text=input_text, timeout=timeout)

    broker.runner.run = delayed_cancel

    run = service.cancel(run.run_id)

    assert run.status == "cancelling"
    assert run.live_monitor["health_message"] == "Cancel requested; scheduler still shows the job running."

    broker.runner.job_state = "X"
    [run] = service.poll_runs(run.run_id)
    assert run.status == "cancelled"


def test_import_remote_cp2k_run_registers_existing_job(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    broker.runner.job_state = "R"

    run = service.import_remote_run(
        ImportedRunSpec(
            software="cp2k",
            target="zstu_grjin",
            job_id="12345.node200",
            remote_dir="~/autosimlab-runs/zstu_grjin/20260314-120000-sic",
            input_file="SiC.inp",
        )
    )

    assert run.job_id == "12345.node200"
    assert run.remote_dir == "~/autosimlab-runs/zstu_grjin/20260314-120000-sic"
    assert run.status == "running"
    assert run.input_file == "SiC.inp"
    assert "remote:" in run.manifest["input_source"]
    assert Path(run.run_dir).exists()
    assert Path(run.run_dir).parent == tmp_path / "imported_runs"
    assert Path(run.inputs_dir, "SiC.inp").exists()


def test_import_remote_cp2k_duplicate_is_rejected_deterministically(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)

    run = service.import_remote_run(
        ImportedRunSpec(
            software="cp2k",
            target="zstu_grjin",
            job_id="12345.node200",
            remote_dir="~/autosimlab-runs/zstu_grjin/20260314-120000-sic",
            input_file="SiC.inp",
        )
    )

    with pytest.raises(DuplicateRunError) as exc_info:
        service.import_remote_run(
            ImportedRunSpec(
                software="cp2k",
                target="zstu_grjin",
                job_id="12345.node200",
                remote_dir="~/autosimlab-runs/zstu_grjin/20260314-120000-sic",
                input_file="SiC.inp",
            )
        )

    assert exc_info.value.existing_run.run_id == run.run_id


def test_delete_run_removes_local_rows_and_keeps_external_input_dir(tmp_path: Path) -> None:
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
            job_name="sic-delete-me",
        )
    )
    sibling = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(input_dir),
            task_profile="cp2k",
            job_name="sic-keep-me",
        )
    )
    repo.upsert_step_metric(
        run.run_id,
        step_index=1,
        observed_at="2026-03-15T00:00:00+00:00",
        duration_seconds=30.0,
        source="test",
        step_energy=-10.0,
        step_temperature=300.0,
    )

    result = service.delete_run(run.run_id)

    assert result["deleted_run_ids"] == [run.run_id]
    with pytest.raises(RuntimeError, match=f"Unknown run: {run.run_id}"):
        repo.get_run(run.run_id)
    assert repo.get_run(sibling.run_id).run_id == sibling.run_id
    assert _run_table_count(repo, "run_events", run.run_id) == 0
    assert _run_table_count(repo, "approval_requests", run.run_id) == 0
    assert _run_table_count(repo, "run_step_metrics", run.run_id) == 0
    assert not Path(run.run_dir).exists()
    assert Path(sibling.run_dir).exists()
    assert input_dir.exists()


def test_delete_task_group_removes_all_member_runs_and_workspaces(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    input_dir = _write_input_dir(tmp_path)
    other_input_dir = _write_input_dir(tmp_path, "cp2k-other")

    first = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(input_dir),
            task_profile="cp2k",
            job_name="sic-group",
        )
    )
    second = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(input_dir),
            task_profile="cp2k",
            job_name="sic-group",
        )
    )
    other = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(other_input_dir),
            task_profile="cp2k",
            job_name="sic-other",
        )
    )
    runs = service.list_runs()
    group_id = next(item["task_group_id"] for item in runs if item["run_id"] == first.run_id)

    result = service.delete_task_group(group_id)

    assert set(result["deleted_run_ids"]) == {first.run_id, second.run_id}
    assert result["deleted_group_id"] == group_id
    remaining = service.list_runs()
    assert [item["run_id"] for item in remaining] == [other.run_id]
    assert not Path(first.run_dir).exists()
    assert not Path(second.run_dir).exists()
    assert Path(other.run_dir).exists()


def test_create_run_reuses_project_id_for_matching_project_name(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    first_input = _write_input_dir(tmp_path, "sic-nvt-300k")
    second_input = _write_input_dir(tmp_path, "sic-nvt-500k")

    first = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(first_input),
            task_profile="cp2k",
            job_name="sic-nvt-300k",
            project_name="nengliang",
            project_source="upload/nengliang",
            input_source="upload/sic-nvt-300k",
        )
    )
    second = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(second_input),
            task_profile="cp2k",
            job_name="sic-nvt-500k",
            project_name="nengliang",
            project_source="upload/nengliang",
            input_source="upload/sic-nvt-500k",
        )
    )

    runs = {item["run_id"]: item for item in service.list_runs()}
    assert runs[first.run_id]["project_name"] == "nengliang"
    assert runs[second.run_id]["project_name"] == "nengliang"
    assert runs[first.run_id]["project_id"] == runs[second.run_id]["project_id"]
    assert runs[first.run_id]["project_source"] == "upload/nengliang"
    assert runs[second.run_id]["project_source"] == "upload/nengliang"


def test_build_remote_job_status_command_for_slurm_is_shell_safe(tmp_path: Path) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "squeue").write_text("#!/bin/bash\necho 'RUNNING|4050228'\n", encoding="utf-8")
    (bin_dir / "sacct").write_text("#!/bin/bash\necho 'RUNNING|4050228'\n", encoding="utf-8")
    (bin_dir / "squeue").chmod(0o755)
    (bin_dir / "sacct").chmod(0o755)

    command = automation_module.build_remote_job_status_command("slurm", "4050228")
    completed = subprocess.run(
        ["/bin/bash", "-lc", f"PATH={bin_dir}:$PATH {command}"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0
    status = automation_module.parse_remote_job_status("slurm", "4050228", completed.stdout)
    assert status.state == "running"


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
        "SiC.ener": "# header\n1 1.0 0.1 300.0 -10.0 0.0 60.0\n2 2.0 0.1 301.0 -10.5 0.0 60.0\n3 3.0 0.1 302.0 -11.0 0.0 60.0\n",
        "job.pbs": "#!/bin/bash\n",
    }
    broker.runner.monitor_files = {"SiC.ener": {"size": 120, "mtime": 10}}
    [run] = service.monitor_live_runs(run.run_id)
    assert run.live_monitor["current_step"] == 3
    assert run.live_monitor["health_state"] == "healthy"
    assert run.live_monitor["recommendation"] == "continue"
    assert run.live_monitor["ensemble"] == "nve"
    assert run.live_monitor["timestep_fs"] == 0.5
    assert run.live_monitor["simulated_time_current_fs"] == 1.5
    assert run.live_monitor["simulated_time_target_fs"] == 5.0
    assert run.live_monitor["progress_percent"] == 30.0
    assert run.live_monitor["health_decision"]["health_state"] == "healthy"
    assert run.live_monitor["health_decision"]["recommendation"] == "continue"
    assert run.live_monitor["ionic_progress"]["current_step"] == 3
    assert run.live_monitor["ionic_progress"]["target_steps"] == 10
    assert run.live_monitor["ionic_progress"]["temperature_current_k"] == 302.0
    assert run.live_monitor["electronic_progress"]["energy_current_au"] == -11.0
    assert run.live_monitor["cpu_time_per_step"] == 60.0
    assert run.live_monitor["cpu_time_per_step_median_recent"] == 60.0

    run.live_monitor["last_progress_at"] = "2026-03-15T00:01:00+00:00"
    repo.update_run(run)
    monkeypatch.setattr(automation_module, "_utcnow", lambda: "2026-03-15T00:03:00+00:00")
    broker.runner.fetch_payloads["SiC.ener"] = "# header\n1 1.0 0.1 300.0 -10.0 0.0 60.0\n2 2.0 0.1 301.0 -10.5 0.0 60.0\n3 3.0 0.1 302.0 -11.0 0.0 60.0\n4 4.0 0.1 303.0 -11.5 0.0 60.0\n5 5.0 0.1 304.0 -12.0 0.0 60.0\n"
    broker.runner.monitor_files = {"SiC.ener": {"size": 220, "mtime": 20}}
    [run] = service.monitor_live_runs(run.run_id)
    assert run.live_monitor["current_step"] == 5
    assert run.live_monitor["average_step_duration_seconds"] == 60.0
    assert run.live_monitor["last_step_duration_seconds"] == 60.0
    assert run.live_monitor["estimated_remaining_seconds"] == 300.0
    assert run.live_monitor["estimated_total_runtime_seconds"] == 600.0
    assert run.live_monitor["estimated_core_hours"] == 10.666666666666666
    assert (Path(run.parsed_dir) / "live_curves.json").exists()
    monkeypatch.setattr(
        automation_module,
        "_load_cp2k_live_curves",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("live curves should come from cache")),
    )
    detail = service.get_run_detail(run.run_id)
    assert detail["live_curves"]["energy_points"][-1]["value"] == -12.0
    assert detail["live_curves"]["temperature_points"][-1]["value"] == 304.0
    assert detail["step_metrics"][0]["step_index"] == 5
    assert detail["step_metrics"][1]["step_index"] == 4
    assert detail["live_monitor"]["recommendation"] == "continue"
    assert detail["live_monitor"]["reasons"] == ["AIMD ionic steps are progressing normally."]
    assert detail["live_monitor"]["health_decision"]["health_state"] == "healthy"
    why_titles = {item["title"] for item in detail["live_monitor"]["health_decision"]["why_items"]}
    assert "Program ETA" in why_titles
    assert "Step Duration" not in why_titles
    assert detail["live_monitor"]["ionic_progress"]["average_step_duration_seconds"] == 60.0
    assert detail["live_monitor"]["electronic_progress"]["energy_current_au"] == -12.0


def test_cp2k_live_monitor_prefers_spec_monitor_when_task_metadata_is_present(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, context = _prepare_cp2k_inputs(tmp_path, "band_structure_kpath")
    project = str(context.as_template_context()["PROJECT"])

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )
    run = service.approve(run.run_id, action="submit")
    broker.runner.job_state = "R"
    [run] = service.poll_runs(run.run_id)

    broker.runner.fetch_payloads = {
        f"{project}.out": "SCF run converged in 12 steps\nPROGRAM ENDED AT\n",
        f"{project}.bs": "band data\n",
        "job.pbs": "#!/bin/bash\n",
    }
    broker.runner.monitor_files = {
        f"{project}.out": {"size": 80, "mtime": 10},
        f"{project}.bs": {"size": 12, "mtime": 10},
    }
    [run] = service.monitor_live_runs(run.run_id)

    assert run.live_monitor["cp2k_task_id"] == "band_structure_kpath"
    assert run.live_monitor["health_state"] == "healthy"
    assert run.live_monitor["recommendation"] == "continue"
    assert str(run.live_monitor["main_output_path"]).endswith(f"{project}.out")
    assert str(run.live_monitor["band_path"]).endswith(f"{project}.bs")
    assert run.live_monitor["cp2k_monitor_status"] == "FINISHED_OK"
    assert run.live_monitor["health_decision"]["health_state"] == "healthy"
    assert run.live_monitor["health_decision"]["recommendation"] == "continue"
    assert run.live_monitor["health_decision"]["why_items"] == []
    assert run.live_monitor["electronic_progress"]["scf_iteration"] == 12
    assert run.live_monitor["artifact_readiness"]["required_ready_count"] == run.live_monitor["progress_current"]
    assert run.live_monitor["artifact_readiness"]["required_count"] == run.live_monitor["progress_total"]
    event_types = [item.event_type for item in repo.list_events(run.run_id)]
    assert "run.monitor_status" in event_types


def test_cp2k_single_point_detail_exposes_scf_live_curves(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    cp2k_repo = Cp2kTaskRepository(PACK_ROOT)
    launch = Cp2kLaunchService(cp2k_repo)
    base_payload = _load_cp2k_case("geo_opt_periodic_gamma_ot")
    task_id = "sp_periodic_gamma_ot"
    context = build_render_context(
        cp2k_repo.get_task_spec(task_id),
        _build_structure_from_case(base_payload),
        {**dict(base_payload["parameters"]), "PROJECT": task_id},
        restart=None,
    )
    layout = launch.prepare_run_dir(task_id, context, run_dir=tmp_path / f"prepared-{task_id}")
    project = str(context.as_template_context()["PROJECT"])

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )
    run = service.approve(run.run_id, action="submit")
    broker.runner.job_state = "R"
    [run] = service.poll_runs(run.run_id)

    broker.runner.fetch_payloads = {
        f"{project}.out": "\n".join(
            [
                "SCF WAVEFUNCTION OPTIMIZATION",
                "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.0000000",
                "  2 OT DIIS     0.80E-01    0.4     0.00010000  -10.1000000",
                "  *** SCF run converged in    2 steps ***",
                "PROGRAM ENDED AT",
            ]
        )
        + "\n",
        f"{project}.wfn": "wfn\n",
        "job.pbs": "#!/bin/bash\n",
    }
    broker.runner.monitor_files = {
        f"{project}.out": {"size": 180, "mtime": 10},
        f"{project}.wfn": {"size": 4, "mtime": 10},
    }
    [run] = service.monitor_live_runs(run.run_id)

    detail = service.get_run_detail(run.run_id)
    assert detail["live_monitor"]["supports_live_curves"] is True
    assert detail["live_curves"]["latest_scf_energy_points"][-1]["value"] == -10.1
    assert detail["live_curves"]["latest_scf_density_change_points"][-1]["value"] == 0.0001


def test_cp2k_live_monitor_populates_non_aimd_why_items_and_progress(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, context = _prepare_cp2k_inputs(tmp_path, "geo_opt_periodic_gamma_ot")
    project = str(context.as_template_context()["PROJECT"])

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )
    run = service.approve(run.run_id, action="submit")
    broker.runner.job_state = "R"
    [run] = service.poll_runs(run.run_id)

    broker.runner.fetch_payloads = {
        f"{project}.out": "\n".join(
            [
                "SCF WAVEFUNCTION OPTIMIZATION",
                "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.0000000",
                "  2 OT DIIS     0.80E-01    0.4     0.00010000  -10.1000000",
                "  *** SCF run converged in    2 steps ***",
                " --------  Informations at step =     1 ------------",
                "  Total Energy         =       -10.100000000",
                "  Real energy change   =        -0.100000000",
                "  Used time            =               12.000",
                "  Convergence check :",
                "  Max. step size       =         0.0020000000",
                "  Conv. limit for step =         0.0030000000",
                "  Convergence in step  =                   YES",
                "  RMS step size        =         0.0010000000",
                "  Conv. limit for RMS  =         0.0015000000",
                "  Convergence in RMS   =                   YES",
                "  Max. gradient        =         0.0006000000",
                "  Conv. limit for grad =         0.0004500000",
                "  Convergence in grad  =                   NO",
                "  RMS gradient         =         0.0002000000",
                "  Conv. limit for RMS  =         0.0003000000",
                "  Convergence in RMS   =                   YES",
                " --------  Informations at step =     2 ------------",
                "  Total Energy         =       -10.089000000",
                "  Real energy change   =         0.011000000",
                "  Used time            =               13.000",
                "  Convergence check :",
                "  Max. step size       =         0.0025000000",
                "  Conv. limit for step =         0.0030000000",
                "  Convergence in step  =                   YES",
                "  RMS step size        =         0.0011000000",
                "  Conv. limit for RMS  =         0.0015000000",
                "  Convergence in RMS   =                   YES",
                "  Max. gradient        =         0.0005500000",
                "  Conv. limit for grad =         0.0004500000",
                "  Convergence in grad  =                   NO",
                "  RMS gradient         =         0.0001900000",
                "  Conv. limit for RMS  =         0.0003000000",
                "  Convergence in RMS   =                   YES",
                "PROGRAM ENDED AT",
            ]
        )
        + "\n",
        f"{project}-geo.extxyz": "1\nstep 1\nH 0.0 0.0 0.0\n1\nstep 2\nH 0.1 0.0 0.0\n",
        f"{project}-forces.xyz": "1\nstep 1\nH 0.0 0.0 0.15\n1\nstep 2\nH 0.0 0.0 0.12\n",
        f"{project}.restart": "restart\n",
        "job.pbs": "#!/bin/bash\n",
    }
    broker.runner.monitor_files = {
        f"{project}.out": {"size": 500, "mtime": 10},
        f"{project}-geo.extxyz": {"size": 80, "mtime": 10},
        f"{project}-forces.xyz": {"size": 80, "mtime": 10},
        f"{project}.restart": {"size": 10, "mtime": 10},
    }
    [run] = service.monitor_live_runs(run.run_id)

    why_titles = {item["title"] for item in run.live_monitor["health_decision"]["why_items"]}
    assert run.live_monitor["health_state"] == "watch"
    assert run.live_monitor["supports_live_curves"] is True
    assert "Energy Spike" in why_titles
    assert run.live_monitor["electronic_progress"]["scf_cycle_count"] == 1
    assert run.live_monitor["electronic_progress"]["last_scf_mode"] == "monotonic_slow"
    assert run.live_monitor["ionic_progress"]["max_gradient"] == 0.00055
    assert run.live_monitor["ionic_progress"]["max_gradient_limit"] == 0.00045
    assert run.live_monitor["ionic_progress"]["max_gradient_converged"] is False
    assert "max_force" not in run.live_monitor["ionic_progress"]
    assert "rms_force" not in run.live_monitor["ionic_progress"]
    checks = {item["metric_id"]: item for item in run.live_monitor["ionic_progress"]["convergence_checks"]}
    assert checks["max_step"]["limit"] == 0.003
    assert checks["max_grad"]["value"] == 0.00055
    assert checks["max_grad"]["converged"] is False
    assert run.live_monitor["ionic_progress"]["max_displacement_limit"] == 0.003
    assert run.live_monitor["ionic_progress"]["max_displacement_converged"] is True
    assert run.live_monitor["ionic_progress"]["latest_energy_change_au"] == 0.011
    diag_ids = {item["id"] for item in run.live_monitor["non_aimd_diagnostics"]["entries"]}
    assert "geo_energy_spike_step" in diag_ids
    detail = service.get_run_detail(run.run_id)
    assert detail["live_curves"]["energy_points"][-1]["value"] == -10.089
    assert detail["live_curves"]["opt_steps"][-1]["step_number"] == 2
    assert detail["live_curves"]["opt_steps"][-1]["convergence"]["max_grad"]["value"] == 0.00055
    assert detail["live_curves"]["opt_steps"][-1]["convergence"]["max_grad"]["limit"] == 0.00045
    assert detail["live_curves"]["opt_steps"][-1]["convergence"]["max_grad"]["converged"] is False
    assert detail["live_curves"]["latest_scf_energy_points"][-1]["value"] == -10.1


def test_cp2k_live_monitor_uses_main_output_step_when_trajectory_lags(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, context = _prepare_cp2k_inputs(tmp_path, "geo_opt_periodic_gamma_ot")
    project = str(context.as_template_context()["PROJECT"])

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )
    run = service.approve(run.run_id, action="submit")
    broker.runner.job_state = "R"
    [run] = service.poll_runs(run.run_id)

    broker.runner.fetch_payloads = {
        f"{project}.out": "\n".join(
            [
                "SCF WAVEFUNCTION OPTIMIZATION",
                "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.0000000",
                "  2 OT DIIS     0.80E-01    0.4     0.00010000  -10.1000000",
                "  *** SCF run converged in    2 steps ***",
                " OPTIMIZATION STEP:     1",
                "  Total Energy         =       -10.100000000",
                "  Real energy change   =        -0.100000000",
                "  Used time            =               12.000",
                "  Max. step size       =         0.0020000000",
                "  Conv. limit for step =         0.0030000000",
                "  Convergence in step  =                   YES",
                "SCF WAVEFUNCTION OPTIMIZATION",
                "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.0500000",
                "  2 OT DIIS     0.80E-01    0.4     0.00010000  -10.1500000",
                "  *** SCF run converged in    2 steps ***",
                " STEP NUMBER 2",
                "  Total Energy         =       -10.150000000",
                "  Real energy change   =        -0.050000000",
                "  Used time            =               11.000",
                "  Max. step size       =         0.0018000000",
                "  Conv. limit for step =         0.0030000000",
                "  Convergence in step  =                   YES",
                "SCF WAVEFUNCTION OPTIMIZATION",
                "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.1200000",
                "  2 OT DIIS     0.80E-01    0.4     0.00010000  -10.2000000",
                "  *** SCF run converged in    2 steps ***",
                " OPTIMIZATION STEP:     3",
                "  Total Energy         =       -10.200000000",
                "  Real energy change   =        -0.050000000",
                "  Used time            =               10.000",
                "  Max. step size       =         0.0015000000",
                "  Conv. limit for step =         0.0030000000",
                "  Convergence in step  =                   YES",
            ]
        )
        + "\n",
        f"{project}-geo.extxyz": "1\nstep 1\nH 0.0 0.0 0.0\n",
        f"{project}-forces.xyz": "1\nstep 1\nH 0.0 0.0 0.15\n",
        f"{project}.restart": "restart\n",
        "job.pbs": "#!/bin/bash\n",
    }
    broker.runner.monitor_files = {
        f"{project}.out": {"size": 1200, "mtime": 10},
        f"{project}-geo.extxyz": {"size": 40, "mtime": 10},
        f"{project}-forces.xyz": {"size": 40, "mtime": 10},
        f"{project}.restart": {"size": 10, "mtime": 10},
    }
    [run] = service.monitor_live_runs(run.run_id)

    assert run.live_monitor["current_step"] == 3
    assert run.live_monitor["ionic_progress"]["current_step"] == 3
    assert run.live_monitor["progress_source"] == "geo_opt_diagnostics.current_step"


def test_cp2k_live_monitor_uses_scf_cycle_count_for_in_progress_ionic_step(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, context = _prepare_cp2k_inputs(tmp_path, "geo_opt_periodic_gamma_ot")
    project = str(context.as_template_context()["PROJECT"])

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )
    run = service.approve(run.run_id, action="submit")
    broker.runner.job_state = "R"
    [run] = service.poll_runs(run.run_id)

    broker.runner.fetch_payloads = {
        f"{project}.out": "\n".join(
            [
                "SCF WAVEFUNCTION OPTIMIZATION",
                "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.0000000",
                "  2 OT DIIS     0.80E-01    0.4     0.00010000  -10.1000000",
                "  *** SCF run converged in    2 steps ***",
                " --------  Informations at step =     1 ------------",
                "  Total Energy         =       -10.100000000",
                "  Real energy change   =        -0.100000000",
                "SCF WAVEFUNCTION OPTIMIZATION",
                "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.0500000",
                "  2 OT DIIS     0.80E-01    0.4     0.00010000  -10.1500000",
                "  *** SCF run converged in    2 steps ***",
                " --------  Informations at step =     2 ------------",
                "  Total Energy         =       -10.150000000",
                "  Real energy change   =        -0.050000000",
                "SCF WAVEFUNCTION OPTIMIZATION",
                "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.1200000",
                "  2 OT DIIS     0.80E-01    0.4     0.00010000  -10.2000000",
                "  *** SCF run converged in    2 steps ***",
                " --------  Informations at step =     3 ------------",
                "  Total Energy         =       -10.200000000",
                "  Real energy change   =        -0.050000000",
                "SCF WAVEFUNCTION OPTIMIZATION",
                "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.1800000",
                "  2 OT DIIS     0.80E-01    0.4     0.00010000  -10.2500000",
            ]
        )
        + "\n",
        f"{project}-geo.extxyz": "1\nstep 1\nH 0.0 0.0 0.0\n",
        f"{project}-forces.xyz": "1\nstep 1\nH 0.0 0.0 0.15\n",
        f"{project}.restart": "restart\n",
        "job.pbs": "#!/bin/bash\n",
    }
    broker.runner.monitor_files = {
        f"{project}.out": {"size": 1200, "mtime": 10},
        f"{project}-geo.extxyz": {"size": 40, "mtime": 10},
        f"{project}-forces.xyz": {"size": 40, "mtime": 10},
        f"{project}.restart": {"size": 10, "mtime": 10},
    }
    [run] = service.monitor_live_runs(run.run_id)

    assert run.live_monitor["electronic_progress"]["scf_cycle_count"] == 4
    assert run.live_monitor["current_step"] == 4
    assert run.live_monitor["ionic_progress"]["current_step"] == 4
    assert run.live_monitor["progress_source"] == "shared_scf_diagnostics.scf_cycle_count"


def test_cp2k_live_monitor_exposes_dual_layer_geo_opt_eta_fields(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, context = _prepare_cp2k_inputs(tmp_path, "geo_opt_periodic_gamma_ot")
    project = str(context.as_template_context()["PROJECT"])

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )
    run = service.approve(run.run_id, action="submit")
    broker.runner.job_state = "R"
    [run] = service.poll_runs(run.run_id)

    broker.runner.fetch_payloads = {
        f"{project}.out": "\n".join(
            [
                "SCF WAVEFUNCTION OPTIMIZATION",
                "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.0000000",
                "  *** SCF run converged in    6 steps ***",
                "SCF WAVEFUNCTION OPTIMIZATION",
                "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.0100000",
                "  *** SCF run converged in    5 steps ***",
                " --------  Informations at step =     1 ------------",
                "  Optimization Method   = LBFGS",
                "  Total Energy         =       -10.100000000",
                "  Real energy change   =        -0.100000000",
                "  Used time            =               30.000",
                "  Convergence check :",
                "  Max. step size       =         0.0100000000",
                "  Conv. limit for step =         0.0012000000",
                "  RMS step size        =         0.0050000000",
                "  Conv. limit for RMS  =         0.0008000000",
                "  Max. gradient        =         0.0050000000",
                "  Conv. limit for grad =         0.0004500000",
                "  RMS gradient         =         0.0020000000",
                "  Conv. limit for RMS  =         0.0003000000",
                "SCF WAVEFUNCTION OPTIMIZATION",
                "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.0800000",
                " outer SCF loop converged in 2 iterations or 12 steps",
                " --------  Informations at step =     2 ------------",
                "  Optimization Method   = LBFGS",
                "  Total Energy         =       -10.180000000",
                "  Real energy change   =        -0.080000000",
                "  Used time            =               24.000",
                "  Convergence check :",
                "  Max. step size       =         0.0060000000",
                "  Conv. limit for step =         0.0012000000",
                "  RMS step size        =         0.0030000000",
                "  Conv. limit for RMS  =         0.0008000000",
                "  Max. gradient        =         0.0025000000",
                "  Conv. limit for grad =         0.0004500000",
                "  RMS gradient         =         0.0010000000",
                "  Conv. limit for RMS  =         0.0003000000",
                "SCF WAVEFUNCTION OPTIMIZATION",
                "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.2000000",
                "  *** SCF run converged in    6 steps ***",
                " --------  Informations at step =     3 ------------",
                "  Optimization Method   = LBFGS",
                "  Total Energy         =       -10.240000000",
                "  Real energy change   =        -0.060000000",
                "  Used time            =               18.000",
                "  Convergence check :",
                "  Max. step size       =         0.0032000000",
                "  Conv. limit for step =         0.0012000000",
                "  RMS step size        =         0.0016000000",
                "  Conv. limit for RMS  =         0.0008000000",
                "  Max. gradient        =         0.0012000000",
                "  Conv. limit for grad =         0.0004500000",
                "  RMS gradient         =         0.0005500000",
                "  Conv. limit for RMS  =         0.0003000000",
                "SCF WAVEFUNCTION OPTIMIZATION",
                "  1 OT DIIS     0.80E-01    0.3     0.01000000  -10.2600000",
                "  *** SCF run converged in    4 steps ***",
                " --------  Informations at step =     4 ------------",
                "  Optimization Method   = LBFGS",
                "  Total Energy         =       -10.285000000",
                "  Real energy change   =        -0.045000000",
                "  Used time            =               13.000",
                "  Convergence check :",
                "  Max. step size       =         0.0019000000",
                "  Conv. limit for step =         0.0012000000",
                "  RMS step size        =         0.0009000000",
                "  Conv. limit for RMS  =         0.0008000000",
                "  Max. gradient        =         0.0007500000",
                "  Conv. limit for grad =         0.0004500000",
                "  RMS gradient         =         0.0003400000",
                "  Conv. limit for RMS  =         0.0003000000",
            ]
        )
        + "\n",
        f"{project}-geo.extxyz": "1\nstep 1\nH 0.0 0.0 0.0\n",
        f"{project}-forces.xyz": "1\nstep 1\nH 0.0 0.0 0.10\n",
        f"{project}.restart": "restart\n",
        "job.pbs": "#!/bin/bash\n",
    }
    broker.runner.monitor_files = {
        f"{project}.out": {"size": 3200, "mtime": 10},
        f"{project}-geo.extxyz": {"size": 40, "mtime": 10},
        f"{project}-forces.xyz": {"size": 40, "mtime": 10},
        f"{project}.restart": {"size": 10, "mtime": 10},
    }
    [run] = service.monitor_live_runs(run.run_id)

    assert run.live_monitor["remaining_force_evals_estimate"] is not None
    assert run.live_monitor["remaining_scf_steps_estimate"] is not None
    assert str(run.live_monitor["eta_model"]).startswith("geoopt_dual_layer_")
    assert run.live_monitor["estimated_total_runtime_seconds"] is not None
    assert run.live_monitor["estimated_core_hours"] is not None
    assert run.live_monitor["ionic_progress"]["remaining_force_evals_estimate"] == run.live_monitor["remaining_force_evals_estimate"]
    assert run.live_monitor["ionic_progress"]["remaining_scf_steps_estimate"] == run.live_monitor["remaining_scf_steps_estimate"]
    assert run.live_monitor["electronic_progress"]["remaining_scf_steps_estimate"] == run.live_monitor["remaining_scf_steps_estimate"]


def test_cp2k_live_monitor_recovers_spec_monitor_when_inputs_context_is_missing(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, context = _prepare_cp2k_inputs(tmp_path, "geo_opt_periodic_gamma_ot")
    project = str(context.as_template_context()["PROJECT"])

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )
    run = service.approve(run.run_id, action="submit")
    broker.runner.job_state = "R"
    [run] = service.poll_runs(run.run_id)

    shutil.rmtree(Path(run.inputs_dir))

    broker.runner.fetch_payloads = {
        f"{project}.out": "SCF run converged in 12 steps\nPROGRAM ENDED AT\n",
        f"{project}-geo.extxyz": "1\nstep 1\nH 0.0 0.0 0.0\n1\nstep 2\nH 0.1 0.0 0.0\n",
        f"{project}-forces.xyz": "1\nstep 1\nH 0.0 0.0 0.0003\n1\nstep 2\nH 0.0 0.0 0.0001\n",
        f"{project}.restart": "restart\n",
        "job.pbs": "#!/bin/bash\n",
    }
    broker.runner.monitor_files = {
        f"{project}.out": {"size": 120, "mtime": 10},
        f"{project}-geo.extxyz": {"size": 80, "mtime": 10},
        f"{project}-forces.xyz": {"size": 80, "mtime": 10},
        f"{project}.restart": {"size": 20, "mtime": 10},
    }
    [run] = service.monitor_live_runs(run.run_id)

    assert run.live_monitor["cp2k_task_id"] == "geo_opt_periodic_gamma_ot"
    assert run.live_monitor["cp2k_monitor_status"] == "FINISHED_OK"
    assert run.live_monitor["progress_kind"] == "steps"
    assert run.live_monitor["current_step"] == 2
    assert str(run.live_monitor["optimized_structure_path"]).endswith(f"{project}-geo.extxyz")


def test_cp2k_live_monitor_populates_vibrational_diagnostics(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, context = _prepare_cp2k_inputs(tmp_path, "vibrational_analysis_molecule")
    project = str(context.as_template_context()["PROJECT"])

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )
    run = service.approve(run.run_id, action="submit")
    broker.runner.job_state = "R"
    [run] = service.poll_runs(run.run_id)

    broker.runner.fetch_payloads = {
        f"{project}.out": "\n".join(
            [
                " ENERGY| Total FORCE_EVAL ( QS ) energy [a.u.]:    -1.000000000000",
                " Max. gradient = 0.0008000000",
                " VIB| REPLICA Nr.     1 ATOM      1 DIR  1 DISPLACEMENT  +0.01000 bohr",
                " SCF WAVEFUNCTION OPTIMIZATION",
                "   1 OT DIIS     0.80E-01    0.3     0.01000000  -0.9500000",
                "   2 OT DIIS     0.80E-01    0.4     0.00010000  -0.9501000",
                " *** SCF run converged in    12 steps ***",
                " ENERGY| Total FORCE_EVAL ( QS ) energy [a.u.]:    -0.950000000000",
                " VIB| REPLICA Nr.     2 ATOM      1 DIR  1 DISPLACEMENT  -0.01000 bohr",
                " SCF WAVEFUNCTION OPTIMIZATION",
                "   1 OT DIIS     0.80E-01    0.3     0.01000000  -0.8000000",
                "   2 OT DIIS     0.80E-01    0.4     0.00010000  -0.8001000",
                " *** SCF run converged in    13 steps ***",
                " ENERGY| Total FORCE_EVAL ( QS ) energy [a.u.]:    -0.800000000000",
                " VIB| Frequency (cm^-1)   IR int (KM/Mole)   Raman (A^4/amu)",
                " VIB|       1      -120.000          0.000          0.000",
                " VIB|       2         0.000          2.000          0.000",
                " VIB|       3       100.000          0.100          0.200",
                " VIB|       4      4200.000          0.200          0.300",
                " VIB| Zero point energy (kJ/mol) =      10.000",
                " VIB| Entropy (J/mol/K)          =      50.000",
                " VIB| Enthalpy (kJ/mol)          =      12.000",
                " VIB| Gibbs free energy (kJ/mol) =       8.000",
                " PROGRAM ENDED AT",
            ]
        )
        + "\n",
        f"{project}.eig": "1 -120.0 0.0 0.0\n2 0.0 2.0 0.0\n3 100.0 0.1 0.2\n4 4200.0 0.2 0.3\n",
        f"{project}.molden": "[Molden Format]\n[Vibrations]\nvibration 1\nvibration 2\n",
        f"{project}.Hessian": "binary\n",
        "job.pbs": "#!/bin/bash\n",
    }
    broker.runner.monitor_files = {
        f"{project}.out": {"size": 1200, "mtime": 10},
        f"{project}.eig": {"size": 80, "mtime": 10},
        f"{project}.molden": {"size": 80, "mtime": 10},
        f"{project}.Hessian": {"size": 80, "mtime": 10},
    }
    [run] = service.monitor_live_runs(run.run_id)

    why_titles = {item["title"] for item in run.live_monitor["health_decision"]["why_items"]}
    assert run.live_monitor["monitor_kind"] == "cp2k_vibrational_analysis"
    assert run.live_monitor["health_state"] == "warning"
    assert run.live_monitor["current_step"] == 2
    assert run.live_monitor["target_steps"] == 12
    assert run.live_monitor["ionic_progress"]["imaginary_mode_count"] == 1
    assert run.live_monitor["ionic_progress"]["quasi_zero_mode_count"] == 1
    assert run.live_monitor["zero_point_energy_kj_mol"] == 10.0
    assert "Incomplete Vibrational Run" in why_titles
    assert "Displacement Energy Asymmetry" in why_titles
    assert "Imaginary Frequencies" in why_titles


def test_cp2k_live_monitor_no_output_after_grace_becomes_warning(tmp_path: Path, monkeypatch) -> None:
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
    monkeypatch.setattr(automation_module, "_utcnow", lambda: "2026-03-15T00:00:00+00:00")
    service.poll_runs(run.run_id)
    monkeypatch.setattr(automation_module, "_utcnow", lambda: "2026-03-15T00:20:30+00:00")
    [run] = service.monitor_live_runs(run.run_id)

    assert run.live_monitor["health_state"] == "warning"
    assert run.live_monitor["recommendation"] == "inspect_or_stop"
    assert "grace window" in run.live_monitor["reasons"][0]


def test_cp2k_retry_prepares_restart_context_before_resubmit(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, context = _prepare_cp2k_inputs(tmp_path, "aimd_nvt_gamma")
    project = str(context.as_template_context()["PROJECT"])

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )
    run = service.approve(run.run_id, action="submit")
    broker.runner.job_state = "R"
    [run] = service.poll_runs(run.run_id)
    broker.runner.monitor_files = {
        f"{project}.restart": {"size": 32, "mtime": 20},
        f"{project}.wfn": {"size": 64, "mtime": 21},
    }
    broker.runner.fetch_payloads = {
        f"{project}.out": "PROGRAM ENDED AT\n",
        f"{project}.ener": "# step time temp energy\n1 0.5 300.0 -10.0\n",
        f"{project}-pos.extxyz": "1\nstep 1\nH 0.0 0.0 0.0\n",
        f"{project}.restart": "restart\n",
        f"{project}.wfn": "wfn\n",
        "job.pbs": "#!/bin/bash\n",
    }
    [run] = service.monitor_live_runs(run.run_id)
    run.status = "stalled"
    repo.update_run(run)

    run = service.request_retry(run.run_id, note="retry with restart")
    assert run.status == "awaiting_retry_approval"
    old_inputs_dir = Path(run.inputs_dir)

    run = service.approve(run.run_id, action="retry", note="approved")

    context_payload = json.loads(Path(run.inputs_dir, "context.json").read_text(encoding="utf-8"))
    assert context_payload["SCF_GUESS"] == "RESTART"
    assert "RESTART_FILE_NAME aimd_nvt_gamma.restart" in context_payload["EXT_RESTART_BLOCK_OPTIONAL"]
    assert context_payload["WFN_RESTART_LINE_OPTIONAL"] == "WFN_RESTART_FILE_NAME aimd_nvt_gamma.wfn"
    assert Path(run.inputs_dir, "aimd_nvt_gamma.restart").read_text(encoding="utf-8") == "restart\n"
    assert Path(run.inputs_dir, "aimd_nvt_gamma.wfn").read_text(encoding="utf-8") == "wfn\n"
    assert run.manifest["cp2k"]["restart_generation"] == 1
    assert run.manifest["cp2k"]["resume_mode"] == "exact_resume"
    assert "aimd_nvt_gamma.restart" in run.manifest["cp2k"]["staged_resume_files"]
    assert "aimd_nvt_gamma.wfn" in run.manifest["cp2k"]["staged_resume_files"]
    assert run.manifest["current_attempt_index"] == 1
    assert Path(run.inputs_dir).parent.name == "0001"
    assert old_inputs_dir.exists()
    assert len(run.manifest["submission_history"]) == 2
    assert run.manifest["submission_history"][1]["attempt_index"] == 1
    assert run.manifest["submission_history"][1]["action"] == "retry"
    assert run.manifest["submission_history"][1]["source_remote_dir"] == "~/autosimlab-runs/zstu_grjin/20260314-120000-sic"
    assert run.manifest["submission_history"][1]["resume_mode"] == "exact_resume"
    assert "run.retry_prepared" in [item.event_type for item in repo.list_events(run.run_id)]


def test_geo_opt_retry_uses_manually_confirmed_input_override(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, context = _prepare_cp2k_inputs(tmp_path, "geo_opt_periodic_gamma_ot")
    project = str(context.as_template_context()["PROJECT"])

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )
    Path(run.raw_results_dir).mkdir(parents=True, exist_ok=True)
    Path(run.raw_results_dir, f"{project}.restart").write_text("restart\n", encoding="utf-8")
    Path(run.raw_results_dir, f"{project}.wfn").write_text("wfn\n", encoding="utf-8")
    run.status = "completed"
    run.live_monitor["task_family"] = "geometry_optimization"
    run.live_monitor["current_step"] = 50
    run.live_monitor["target_steps"] = 50
    run.live_monitor["all_converged"] = False
    repo.update_run(run)

    manual_input = Path(run.inputs_dir, "input.inp").read_text(encoding="utf-8").replace("MAX_ITER 50", "MAX_ITER 120")

    run = service.request_retry(run.run_id, note="need more geo steps", edited_input_text=manual_input)
    assert run.manifest["current_retry_reason"] == "ionic_step_budget_exhausted"

    run = service.approve(run.run_id, action="retry", note="approved")

    context_payload = json.loads(Path(run.inputs_dir, "context.json").read_text(encoding="utf-8"))
    input_text = Path(run.inputs_dir, "input.inp").read_text(encoding="utf-8")
    assert context_payload["MAX_GEO_ITER"] == 50
    assert "MAX_ITER 120" in input_text
    assert run.manifest["cp2k"]["manual_input_override"] is True
    assert run.live_monitor["current_step"] is None
    assert run.live_monitor["ionic_progress"]["current_step"] is None
    assert run.live_monitor["target_steps"] == 120
    assert run.live_monitor["ionic_progress"]["target_steps"] == 120
    current_attempt = next(item for item in run.manifest["attempts"] if item["attempt_index"] == 1)
    assert current_attempt["manual_input_override"] is True
    assert any("manually confirmed retry input overrides" in note for note in current_attempt["resume_notes"])


def test_retry_freezes_source_attempt_and_reseeds_new_attempt_monitor_from_new_input(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, _ = _prepare_cp2k_inputs(tmp_path, "geo_opt_periodic_gamma_ot")

    custom_input_dir = tmp_path / "geo-opt-custom-input"
    shutil.copytree(layout.inputs_dir, custom_input_dir)
    custom_input = custom_input_dir / "llztobulkgeo.inp"
    custom_input.write_text((custom_input_dir / "input.inp").read_text(encoding="utf-8"), encoding="utf-8")
    (custom_input_dir / "input.inp").unlink()

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(custom_input_dir),
            input_file="llztobulkgeo.inp",
            task_profile="cp2k",
        )
    )
    run.status = "completed"
    run.live_monitor["task_family"] = "geometry_optimization"
    run.live_monitor["current_step"] = 48
    run.live_monitor["target_steps"] = 50
    run.live_monitor["all_converged"] = False
    repo.update_run(run)

    manual_input = Path(run.inputs_dir, "llztobulkgeo.inp").read_text(encoding="utf-8").replace("MAX_ITER 50", "MAX_ITER 120")

    run = service.request_retry(run.run_id, note="need more geo steps", edited_input_text=manual_input)
    run = service.approve(run.run_id, action="retry", note="approved")

    assert run.manifest["current_attempt_index"] == 1
    assert run.input_file == "input.inp"
    assert Path(run.inputs_dir, "input.inp").exists()
    assert run.live_monitor["target_steps"] == 120

    source_attempt = next(item for item in run.manifest["attempts"] if item["attempt_index"] == 0)
    assert source_attempt["status"] == "completed"
    assert source_attempt["restore_status"] == "completed"
    assert source_attempt["input_file"] == "llztobulkgeo.inp"
    assert source_attempt["live_monitor"]["target_steps"] == 50
    assert source_attempt["live_monitor"]["current_step"] == 48

    run.live_monitor["current_step"] = 3
    repo.update_run(run)

    current_detail = service.get_run_detail(run.run_id)
    previous_detail = service.get_run_detail(run.run_id, attempt_index=0)

    assert current_detail["run"]["input_file"] == "input.inp"
    assert current_detail["live_monitor"]["target_steps"] == 120
    assert previous_detail["current_attempt_index"] == 0
    assert previous_detail["run"]["status"] == "completed"
    assert previous_detail["run"]["input_file"] == "llztobulkgeo.inp"
    assert previous_detail["live_monitor"]["target_steps"] == 50
    assert previous_detail["live_monitor"]["current_step"] == 48


def test_manual_rebuild_retry_request_is_allowed_for_manual_input_adjustment(tmp_path: Path) -> None:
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
    run.status = "stalled"
    run.last_error = "SCF not converged after repeated retries"
    repo.update_run(run)

    run = service.request_retry(run.run_id, note="tune SCF settings", edited_input_text="&GLOBAL\n  PROJECT SiC\n&END GLOBAL\n")

    assert run.status == "awaiting_retry_approval"
    assert run.manifest["current_retry_reason"] == "electronic_divergence_or_trajectory_unstable"
    assert run.manifest["current_retry_action_type"] == "rerun_fresh"


def test_retry_can_resume_from_selected_backup_step(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, context = _prepare_cp2k_inputs(tmp_path, "aimd_nvt_gamma")
    project = str(context.as_template_context()["PROJECT"])

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )
    raw_dir = Path(run.raw_results_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / f"{project}.restart").write_text("restart-main\n", encoding="utf-8")
    (raw_dir / f"{project}.wfn").write_text("wfn-latest\n", encoding="utf-8")
    (raw_dir / f"{project}-restart-history-1.restart").write_text("history-1\n", encoding="utf-8")
    (raw_dir / f"{project}-restart-history-2.restart").write_text("history-2\n", encoding="utf-8")
    run.status = "stalled"
    repo.update_run(run)

    preview = service.preview_retry_request(
        run.run_id,
        retry_action_type="resume_exact",
        selected_resume_step=1000,
    )
    assert preview["selected_restart_file"] == f"{project}-restart-history-2.restart"
    assert preview["selected_resume_step"] == 1000
    assert preview["selected_wfn_file"] is None

    run = service.request_retry(
        run.run_id,
        note="resume from backup step",
        retry_action_type="resume_exact",
        selected_resume_step=1000,
    )
    run = service.approve(run.run_id, action="retry", note="approved")

    context_payload = json.loads(Path(run.inputs_dir, "context.json").read_text(encoding="utf-8"))
    current_attempt = next(item for item in run.manifest["attempts"] if item["attempt_index"] == 1)
    assert current_attempt["selected_resume_step"] == 1000
    assert current_attempt["selected_restart_file"] == f"{project}-restart-history-2.restart"
    assert current_attempt["selected_wfn_file"] is None
    assert "RESTART_FILE_NAME aimd_nvt_gamma-restart-history-2.restart" in context_payload["EXT_RESTART_BLOCK_OPTIONAL"]
    assert context_payload["WFN_RESTART_LINE_OPTIONAL"] == ""
    assert Path(run.inputs_dir, f"{project}-restart-history-2.restart").read_text(encoding="utf-8") == "history-2\n"


def test_delete_run_attempt_only_moves_selected_attempt_to_trash_and_can_restore(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, context = _prepare_cp2k_inputs(tmp_path, "aimd_nvt_gamma")
    project = str(context.as_template_context()["PROJECT"])

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )
    run = service.approve(run.run_id, action="submit")
    broker.runner.job_state = "R"
    [run] = service.poll_runs(run.run_id)
    broker.runner.monitor_files = {
        f"{project}.restart": {"size": 32, "mtime": 20},
        f"{project}.wfn": {"size": 64, "mtime": 21},
    }
    broker.runner.fetch_payloads = {
        f"{project}.out": "PROGRAM ENDED AT\n",
        f"{project}.ener": "# step time temp energy\n1 0.5 300.0 -10.0\n",
        f"{project}-pos.extxyz": "1\nstep 1\nH 0.0 0.0 0.0\n",
        f"{project}.restart": "restart\n",
        f"{project}.wfn": "wfn\n",
        "job.pbs": "#!/bin/bash\n",
    }
    [run] = service.monitor_live_runs(run.run_id)
    run.status = "stalled"
    repo.update_run(run)
    run = service.request_retry(run.run_id, note="retry with restart")
    run = service.approve(run.run_id, action="retry", note="approved")

    first_attempt_dir = Path(run.run_dir) / "attempts" / "0000"
    second_attempt_dir = Path(run.run_dir) / "attempts" / "0001"
    assert first_attempt_dir.exists()
    assert second_attempt_dir.exists()

    deleted = service.delete_run_attempt(run.run_id, attempt_index=0)

    assert deleted["deleted_attempt_index"] == 0
    assert repo.get_run(run.run_id).run_id == run.run_id
    assert not first_attempt_dir.exists()
    assert second_attempt_dir.exists()
    detail_after_delete = service.get_run_detail(run.run_id)
    assert [item["attempt_index"] for item in detail_after_delete["attempts"]] == [1]
    assert [item["attempt_index"] for item in detail_after_delete["deleted_attempts"]] == [0]

    restored = service.restore_run_attempt(run.run_id, attempt_index=0)

    assert restored["restored_attempt_index"] == 0
    assert first_attempt_dir.exists()
    detail_after_restore = service.get_run_detail(run.run_id)
    assert [item["attempt_index"] for item in detail_after_restore["attempts"]] == [0, 1]
    assert detail_after_restore["deleted_attempts"] == []


def test_delete_current_attempt_switches_back_to_previous_attempt_snapshot(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, context = _prepare_cp2k_inputs(tmp_path, "geo_opt_periodic_gamma_ot")

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )
    run.status = "completed"
    run.live_monitor["task_family"] = "geometry_optimization"
    run.live_monitor["current_step"] = 48
    run.live_monitor["target_steps"] = 50
    run.live_monitor["all_converged"] = False
    repo.update_run(run)

    manual_input = Path(run.inputs_dir, "input.inp").read_text(encoding="utf-8").replace("MAX_ITER 50", "MAX_ITER 120")
    run = service.request_retry(run.run_id, note="need more geo steps", edited_input_text=manual_input)
    run = service.approve(run.run_id, action="retry", note="approved")
    run.status = "completed"
    run.live_monitor["current_step"] = 7
    run.live_monitor["target_steps"] = 120
    repo.update_run(run)

    deleted = service.delete_run_attempt(run.run_id, attempt_index=1)

    assert deleted["deleted_attempt_index"] == 1
    assert deleted["current_attempt_index"] == 0
    reloaded = repo.get_run(run.run_id)
    assert reloaded.manifest["current_attempt_index"] == 0
    assert reloaded.live_monitor["target_steps"] == 50
    assert reloaded.live_monitor["current_step"] == 48

    detail = service.get_run_detail(run.run_id)
    assert detail["current_attempt_index"] == 0
    assert detail["run"]["status"] == "completed"
    assert detail["live_monitor"]["target_steps"] == 50
    assert detail["live_monitor"]["current_step"] == 48


def test_request_retry_can_start_from_previous_attempt_snapshot(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, _ = _prepare_cp2k_inputs(tmp_path, "geo_opt_periodic_gamma_ot")

    custom_input_dir = tmp_path / "geo-opt-retry-any-attempt"
    shutil.copytree(layout.inputs_dir, custom_input_dir)
    custom_input = custom_input_dir / "llztobulkgeo.inp"
    custom_input.write_text((custom_input_dir / "input.inp").read_text(encoding="utf-8"), encoding="utf-8")
    (custom_input_dir / "input.inp").unlink()

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(custom_input_dir),
            input_file="llztobulkgeo.inp",
            task_profile="cp2k",
        )
    )
    run.status = "completed"
    run.live_monitor["task_family"] = "geometry_optimization"
    run.live_monitor["current_step"] = 48
    run.live_monitor["target_steps"] = 50
    run.live_monitor["all_converged"] = False
    repo.update_run(run)

    manual_input_a1 = Path(run.inputs_dir, "llztobulkgeo.inp").read_text(encoding="utf-8").replace("MAX_ITER 50", "MAX_ITER 120")
    run = service.request_retry(run.run_id, note="retry from A0", edited_input_text=manual_input_a1)
    run = service.approve(run.run_id, action="retry", note="approved")
    run.status = "completed"
    run.live_monitor["current_step"] = 9
    run.live_monitor["target_steps"] = 120
    repo.update_run(run)

    reretry_input = Path(run.run_dir, "attempts", "0000", "inputs", "llztobulkgeo.inp").read_text(encoding="utf-8").replace("MAX_ITER 50", "MAX_ITER 80")
    run = service.request_retry(run.run_id, attempt_index=0, note="retry from old A0 again", edited_input_text=reretry_input)

    assert run.manifest["current_attempt_index"] == 0
    assert run.status == "awaiting_retry_approval"
    approval = repo.get_latest_approval(run.run_id, "retry")
    assert approval is not None
    assert approval.payload["source_attempt_index"] == 0

    run = service.approve(run.run_id, action="retry", note="approved again")

    assert run.manifest["current_attempt_index"] == 2
    third_attempt = next(item for item in run.manifest["attempts"] if item["attempt_index"] == 2)
    assert third_attempt["source_attempt_index"] == 0
    assert run.input_file == "input.inp"
    assert run.live_monitor["target_steps"] == 80


def test_poll_completed_attempt_freezes_final_raw_results(tmp_path: Path) -> None:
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
    broker.runner.fetch_payloads = {
        "SiC.out": CP2K_OUTPUT,
        "SiC.restart": "restart\n",
        "job.pbs": "#!/bin/bash\n",
    }
    broker.runner.job_state = "F"

    [run] = service.poll_runs(run.run_id)

    current_attempt = next(item for item in run.manifest["attempts"] if item["attempt_index"] == 0)
    assert current_attempt["final_sync_state"] == "succeeded"
    freeze_path = Path(run.raw_results_dir, ".autosimlab-freeze.json")
    assert freeze_path.exists()
    freeze_payload = json.loads(freeze_path.read_text(encoding="utf-8"))
    assert freeze_payload["attempt_index"] == 0
    assert Path(run.raw_results_dir, "SiC.out").exists()


def test_stalled_attempt_final_sync_retries_until_remote_snapshot_is_stable(tmp_path: Path) -> None:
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
    run.status = "stalled"
    repo.update_run(run)

    broker.runner.fetch_payloads = {
        "SiC.out": CP2K_OUTPUT,
        "SiC.restart": "restart\n",
        "job.pbs": "#!/bin/bash\n",
    }
    latest_manifest = {
        name: {"size": len(content.encode("utf-8")), "mtime": 20}
        for name, content in broker.runner.fetch_payloads.items()
    }
    broker.runner.final_sync_probe_manifests = [
        {
            "SiC.out": {"size": 12, "mtime": 10},
            "job.pbs": {"size": len("#!/bin/bash\n".encode("utf-8")), "mtime": 10},
        },
        latest_manifest,
        latest_manifest,
        latest_manifest,
    ]

    run = service.ensure_frozen_raw_results(run.run_id)

    current_attempt = next(item for item in run.manifest["attempts"] if item["attempt_index"] == 0)
    assert current_attempt["final_sync_state"] == "succeeded"
    assert broker.runner.fetch_calls == 2
    assert Path(run.raw_results_dir, "SiC.restart").read_text(encoding="utf-8") == "restart\n"


def test_cancelled_attempt_can_retry_after_final_sync(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, context = _prepare_cp2k_inputs(tmp_path, "aimd_nvt_gamma")
    project = str(context.as_template_context()["PROJECT"])

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )
    run = service.approve(run.run_id, action="submit")
    broker.runner.job_state = "R"
    [run] = service.poll_runs(run.run_id)
    broker.runner.fetch_payloads = {
        f"{project}.out": "PROGRAM ENDED AT\n",
        f"{project}.ener": "# step time temp energy\n1 0.5 300.0 -10.0\n",
        f"{project}-pos.extxyz": "1\nstep 1\nH 0.0 0.0 0.0\n",
        f"{project}.restart": "restart\n",
        f"{project}.wfn": "wfn\n",
        "job.pbs": "#!/bin/bash\n",
    }

    run = service.cancel(run.run_id)

    current_attempt = next(item for item in run.manifest["attempts"] if item["attempt_index"] == 0)
    assert current_attempt["final_sync_state"] == "succeeded"

    run = service.request_retry(run.run_id, note="resume after cancel")

    assert run.status == "awaiting_retry_approval"
    assert run.manifest["current_retry_action_type"] == "resume_exact"

    run = service.approve(run.run_id, action="retry", note="approved")

    assert run.manifest["current_attempt_index"] == 1
    next_attempt = next(item for item in run.manifest["attempts"] if item["attempt_index"] == 1)
    assert next_attempt["source_attempt_index"] == 0


def test_cancelled_queued_attempt_can_retry_fresh_without_runtime_outputs(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, _ = _prepare_cp2k_inputs(tmp_path, "aimd_nvt_gamma")

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )
    run = service.approve(run.run_id, action="submit")
    broker.runner.fetch_output = False
    broker.runner.fetch_payloads = {
        "job.pbs": "#!/bin/bash\n",
        "input.inp": "&GLOBAL\n  PROJECT aimd_nvt_gamma\n&END GLOBAL\n",
    }

    run = service.cancel(run.run_id)

    current_attempt = next(item for item in run.manifest["attempts"] if item["attempt_index"] == 0)
    assert current_attempt["final_sync_state"] == "succeeded"

    run = service.request_retry(run.run_id, note="retry queued cancel")

    assert run.status == "awaiting_retry_approval"
    assert run.manifest["current_retry_action_type"] == "rerun_fresh"

    run = service.approve(run.run_id, action="retry", note="approved")
    assert run.manifest["current_attempt_index"] == 1


def test_cancelled_queued_attempt_with_failed_final_sync_can_still_retry_fresh(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, _ = _prepare_cp2k_inputs(tmp_path, "geo_opt_periodic_gamma_ot")

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )
    run = service.approve(run.run_id, action="submit")
    run.status = "cancelled"
    run.live_monitor["health_state"] = "cancelled"
    run.live_monitor["health_message"] = "Run was cancelled."
    run.live_monitor["recommendation"] = None
    run.live_monitor["reasons"] = []
    current_attempt = next(item for item in run.manifest["attempts"] if item["attempt_index"] == 0)
    current_attempt["final_sync_state"] = "failed"
    current_attempt["final_sync_error"] = "missing outputs"
    run.manifest["attempts"] = [current_attempt]
    repo.update_run(run)

    run = service.request_retry(run.run_id, note="retry cancelled queued geoopt")

    assert run.status == "awaiting_retry_approval"
    assert run.manifest["current_retry_action_type"] == "rerun_fresh"


def test_cancelled_partial_run_with_failed_final_sync_can_still_retry_fresh(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, _ = _prepare_cp2k_inputs(tmp_path, "aimd_nvt_gamma")

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )
    run = service.approve(run.run_id, action="submit")
    Path(run.raw_results_dir).mkdir(parents=True, exist_ok=True)
    Path(run.raw_results_dir, "aimd_nvt_gamma.out").write_text("PROGRAM STARTED\n", encoding="utf-8")
    run.status = "cancelled"
    run.live_monitor["health_state"] = "cancelled"
    run.live_monitor["health_message"] = "Run was cancelled."
    run.live_monitor["recommendation"] = None
    run.live_monitor["reasons"] = []
    run.live_monitor["current_step"] = 1
    current_attempt = next(item for item in run.manifest["attempts"] if item["attempt_index"] == 0)
    current_attempt["final_sync_state"] = "failed"
    current_attempt["final_sync_error"] = "missing restart/wfn"
    run.manifest["attempts"] = [current_attempt]
    repo.update_run(run)

    run = service.request_retry(run.run_id, note="retry cancelled partial aimd")

    assert run.status == "awaiting_retry_approval"
    assert run.manifest["current_retry_action_type"] == "rerun_fresh"


def test_cancelled_run_detail_preserves_cancelled_health_banner(tmp_path: Path) -> None:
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
    run.status = "cancelled"
    run.live_monitor["health_state"] = "cancelled"
    run.live_monitor["health_message"] = "Run was cancelled."
    run.live_monitor["recommendation"] = None
    run.live_monitor["reasons"] = []
    repo.update_run(run)

    detail = service.get_run_detail(run.run_id)

    assert detail["run"]["status"] == "cancelled"
    assert detail["live_monitor"]["health_state"] == "cancelled"
    assert detail["live_monitor"]["health_message"] == "Run was cancelled."


def test_analyze_run_fetches_and_freezes_remote_results_before_analysis(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, context = _prepare_cp2k_inputs(tmp_path, "band_structure_kpath")
    project = str(context.as_template_context()["PROJECT"])

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )
    run = service.approve(run.run_id, action="submit")
    run.status = "completed"
    repo.update_run(run)
    broker.runner.fetch_payloads = {
        f"{project}.out": "PROGRAM ENDED AT\n",
        f"{project}.bs": "# LABEL GAMMA 0.0\n0.0 1 -1.0\n1.0 1 -0.1\n0.0 2 0.2\n1.0 2 0.8\n",
        f"{project}.wfn": "wfn\n",
        "job.pbs": "#!/bin/bash\n",
    }

    run = service.analyze_run(run.run_id)

    current_attempt = next(item for item in run.manifest["attempts"] if item["attempt_index"] == 0)
    assert current_attempt["final_sync_state"] == "succeeded"
    assert Path(run.raw_results_dir, ".autosimlab-freeze.json").exists()
    assert Path(run.analysis["summary_path"]).exists()


def test_completed_frozen_cp2k_task_can_retry_even_without_task_specific_completion_reason(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, context = _prepare_cp2k_inputs(tmp_path, "band_structure_kpath")
    project = str(context.as_template_context()["PROJECT"])

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )
    run = service.approve(run.run_id, action="submit")
    run.status = "completed"
    repo.update_run(run)
    broker.runner.fetch_payloads = {
        f"{project}.out": "PROGRAM ENDED AT\n",
        f"{project}.bs": "# LABEL GAMMA 0.0\n0.0 1 -1.0\n1.0 1 -0.1\n0.0 2 0.2\n1.0 2 0.8\n",
        f"{project}.wfn": "wfn\n",
        "job.pbs": "#!/bin/bash\n",
    }

    run = service.ensure_frozen_raw_results(run.run_id)
    run = service.request_retry(run.run_id, note="retry completed band task")

    assert run.status == "awaiting_retry_approval"
    assert run.manifest["current_retry_reason"] == "operator_requested_retry"


def test_final_sync_fails_when_required_outputs_are_missing(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, context = _prepare_cp2k_inputs(tmp_path, "band_structure_kpath")
    project = str(context.as_template_context()["PROJECT"])

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )
    run = service.approve(run.run_id, action="submit")
    run.status = "completed"
    repo.update_run(run)
    broker.runner.fetch_payloads = {
        f"{project}.out": "PROGRAM ENDED AT\n",
        "job.pbs": "#!/bin/bash\n",
    }

    with pytest.raises(RuntimeError, match="Final raw results are incomplete"):
        service.ensure_frozen_raw_results(run.run_id)

    refreshed = repo.get_run(run.run_id)
    current_attempt = next(item for item in refreshed.manifest["attempts"] if item["attempt_index"] == 0)
    assert current_attempt["final_sync_state"] == "failed"
    assert not Path(refreshed.raw_results_dir, ".autosimlab-freeze.json").exists()


def test_completed_geometry_optimization_with_unconverged_steps_is_retryable(tmp_path: Path) -> None:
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
    run.status = "completed"
    run.live_monitor["task_family"] = "geometry_optimization"
    run.live_monitor["current_step"] = 85
    run.live_monitor["target_steps"] = 80
    run.live_monitor["all_converged"] = False
    repo.update_run(run)

    run = service.request_retry(run.run_id, note="need more ionic steps")

    assert run.status == "awaiting_retry_approval"
    assert run.manifest["current_retry_reason"] == "ionic_step_budget_exhausted"


def test_withdraw_retry_request_restores_previous_status(tmp_path: Path) -> None:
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
    run.status = "completed"
    run.live_monitor["task_family"] = "geometry_optimization"
    run.live_monitor["current_step"] = 85
    run.live_monitor["target_steps"] = 80
    run.live_monitor["all_converged"] = False
    repo.update_run(run)

    run = service.request_retry(run.run_id, walltime="48:00:00")
    assert run.status == "awaiting_retry_approval"
    assert run.walltime == "48:00:00"

    run = service.withdraw_retry_request(run.run_id)

    assert run.status == "completed"
    assert run.manifest["current_retry_reason"] is None
    approval = repo.get_latest_approval(run.run_id, "retry")
    assert approval is not None
    assert approval.status == "rejected"


def test_edit_retry_request_updates_pending_payload_without_new_approval(tmp_path: Path) -> None:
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
    run.status = "completed"
    run.live_monitor["task_family"] = "geometry_optimization"
    run.live_monitor["current_step"] = 85
    run.live_monitor["target_steps"] = 80
    run.live_monitor["all_converged"] = False
    repo.update_run(run)

    run = service.request_retry(run.run_id, walltime="48:00:00")
    approval = repo.get_latest_approval(run.run_id, "retry")
    assert approval is not None
    first_approval_id = approval.approval_id

    run = service.request_retry(
        run.run_id,
        walltime="72:00:00",
        retry_action_type="rerun_fresh",
    )
    updated = repo.get_latest_approval(run.run_id, "retry")
    assert updated is not None
    assert updated.approval_id == first_approval_id
    assert updated.status == "pending"
    assert updated.payload["walltime"] == "72:00:00"
    assert updated.payload["retry_action_type"] == "rerun_fresh"


def test_get_run_detail_can_switch_to_previous_attempt(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, context = _prepare_cp2k_inputs(tmp_path, "aimd_nvt_gamma")
    project = str(context.as_template_context()["PROJECT"])

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )
    first_inputs_dir = Path(run.inputs_dir)
    run = service.approve(run.run_id, action="submit")
    broker.runner.job_state = "R"
    [run] = service.poll_runs(run.run_id)
    broker.runner.monitor_files = {
        f"{project}.restart": {"size": 32, "mtime": 20},
        f"{project}.wfn": {"size": 64, "mtime": 21},
    }
    broker.runner.fetch_payloads = {
        f"{project}.out": "PROGRAM ENDED AT\n",
        f"{project}.ener": "# step time temp energy\n1 0.5 300.0 -10.0\n",
        f"{project}-pos.extxyz": "1\nstep 1\nH 0.0 0.0 0.0\n",
        f"{project}.restart": "restart\n",
        f"{project}.wfn": "wfn\n",
        "job.pbs": "#!/bin/bash\n",
    }
    [run] = service.monitor_live_runs(run.run_id)
    run.status = "stalled"
    repo.update_run(run)
    run = service.request_retry(run.run_id, note="retry with restart")
    run = service.approve(run.run_id, action="retry", note="approved")

    detail = service.get_run_detail(run.run_id, attempt_index=0)

    assert detail["current_attempt_index"] == 0
    assert Path(detail["run"]["inputs_dir"]) == first_inputs_dir


def test_analyze_run_persists_summary_tables_and_plots(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, context = _prepare_cp2k_inputs(tmp_path, "band_structure_kpath")
    project = str(context.as_template_context()["PROJECT"])

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )
    raw_dir = Path(run.raw_results_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / f"{project}.out").write_text("PROGRAM ENDED AT\n", encoding="utf-8")
    (raw_dir / f"{project}.bs").write_text(
        "# LABEL GAMMA 0.0\n0.0 1 -1.0\n1.0 1 -0.1\n0.0 2 0.2\n1.0 2 0.8\n",
        encoding="utf-8",
    )

    run = service.analyze_run(run.run_id)

    assert Path(run.analysis["summary_path"]).exists()
    assert Path(run.analysis["plot_paths"]["band_structure"]).exists()
    assert Path(run.analysis["table_paths"]["bands_by_kpath_distance"]).exists()
    assert "run.analysis_completed" in [item.event_type for item in repo.list_events(run.run_id)]


def test_worker_once_auto_analyzes_completed_cp2k_run_with_metadata(tmp_path: Path) -> None:
    broker = FakeBroker(tmp_path)
    repo = RunRepository(tmp_path / "runs.sqlite3")
    service = AutomationService(broker, repo=repo)
    layout, context = _prepare_cp2k_inputs(tmp_path, "band_structure_kpath")
    project = str(context.as_template_context()["PROJECT"])

    run = service.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(layout.inputs_dir),
            input_file="input.inp",
            task_profile="cp2k",
        )
    )
    raw_dir = Path(run.raw_results_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / f"{project}.out").write_text("PROGRAM ENDED AT\n", encoding="utf-8")
    (raw_dir / f"{project}.bs").write_text(
        "# LABEL GAMMA 0.0\n0.0 1 -1.0\n1.0 1 -0.1\n0.0 2 0.2\n1.0 2 0.8\n",
        encoding="utf-8",
    )
    run.status = "completed"
    repo.update_run(run)

    result = service.worker_once()
    refreshed = repo.get_run(run.run_id)

    assert set(result) == {"submitted", "polled", "monitored"}
    assert Path(refreshed.analysis["summary_path"]).exists()
    assert Path(refreshed.analysis["plot_paths"]["band_structure"]).exists()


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


def test_worker_once_leaves_completed_run_completed(tmp_path: Path) -> None:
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
    assert refreshed.status == "completed"
    assert set(result) == {"submitted", "polled", "monitored"}


def test_poll_runs_retries_once_before_marking_scheduler_unknown(tmp_path: Path, monkeypatch) -> None:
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
    [run] = service.poll_runs(run.run_id)
    broker.runner.scheduler_missing_responses = 1
    monkeypatch.setattr(automation_module.time, "sleep", lambda _: None)
    [run] = service.poll_runs(run.run_id)

    assert run.status == "running"
    assert run.live_monitor["scheduler_state"] == "running"
    assert run.live_monitor["scheduler_unknown_count"] == 0
    assert run.last_error is None


def test_poll_runs_keeps_running_on_first_transient_unknown_scheduler_status(tmp_path: Path, monkeypatch) -> None:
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
    [run] = service.poll_runs(run.run_id)
    broker.runner.scheduler_missing_responses = 2
    monkeypatch.setattr(automation_module.time, "sleep", lambda _: None)
    [run] = service.poll_runs(run.run_id)

    assert run.status == "running"
    assert run.live_monitor["scheduler_state"] == "unknown"
    assert run.live_monitor["health_state"] == "watch"
    assert run.live_monitor["scheduler_unknown_count"] == 1
    assert "temporarily lost" in str(run.live_monitor["health_message"])


def test_poll_runs_marks_stalled_after_repeated_unknown_scheduler_status(tmp_path: Path, monkeypatch) -> None:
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
    [run] = service.poll_runs(run.run_id)
    monkeypatch.setattr(automation_module.time, "sleep", lambda _: None)

    broker.runner.scheduler_missing_responses = 2
    [run] = service.poll_runs(run.run_id)
    assert run.status == "running"

    broker.runner.scheduler_missing_responses = 2
    [run] = service.poll_runs(run.run_id)

    assert run.status == "stalled"
    assert run.live_monitor["health_state"] == "stalled"
    assert run.live_monitor["scheduler_unknown_count"] == 2
